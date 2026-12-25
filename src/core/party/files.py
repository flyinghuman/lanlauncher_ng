"""LAN party shared file storage on the server (LLNG-342).

Uploads and downloads are streamed, never held in memory. Files are stored under
random ids, so a client-supplied name never becomes part of a filesystem path;
the name is only metadata for the list and the download header.
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import shutil
import tempfile
import threading
import time
import unicodedata
from pathlib import Path
from typing import BinaryIO, Callable

from src.core.party.identity import CLIENT_ID_PATTERN, PartyClient
from src.core.party.service import PartyService

GIB = 1024**3
MIB = 1024**2
DEFAULT_QUOTA_BYTES = 20 * GIB
DEFAULT_MAX_FILE_BYTES = 4 * GIB
MAX_QUOTA_BYTES = 10 * 1024 * GIB
FREE_SPACE_MARGIN_BYTES = 512 * MIB
MAX_FILES = 1000
MAX_FOLDERS = 200
MAX_FOLDER_DEPTH = 5
MAX_FOLDER_NAME_LENGTH = 60
MAX_DELETE_IDS = 500
MAX_NAME_LENGTH = 200
MAX_STORAGE_PATH_LENGTH = 500
CHUNK_BYTES = 256 * 1024
FILE_ID_PATTERN = re.compile(r"[a-f0-9]{16}")
_PART_PREFIX = ".upload-"
EXECUTABLE_SUFFIXES = frozenset(
    {
        ".appimage", ".apk", ".app", ".bat", ".bin", ".cmd", ".com", ".cpl", ".deb", ".desktop", ".dll",
        ".exe", ".hta", ".jar", ".js", ".jse", ".lnk", ".msi", ".msp", ".ps1", ".py", ".reg", ".rpm",
        ".run", ".scr", ".sh", ".url", ".vbe", ".vbs", ".wsf",
    }
)


def clean_file_name(value: object) -> str:
    """Reduce a client-supplied name to a safe display and download name."""
    if not isinstance(value, str):
        raise ValueError("party_files_name_invalid")
    name = unicodedata.normalize("NFC", value).replace("\\", "/").rsplit("/", 1)[-1]
    # Format characters include the bidi overrides that can disguise "exe.txt".
    if any(unicodedata.category(char) in {"Cc", "Cf", "Cs", "Co", "Cn"} for char in name):
        raise ValueError("party_files_name_invalid")
    name = re.sub(r'[<>:"|?*]', "_", name).strip().rstrip(". ")
    if not name or not 1 <= len(name) <= MAX_NAME_LENGTH:
        raise ValueError("party_files_name_invalid")
    return name


def clean_folder_name(value: object) -> str:
    # Unlike a file name, a folder name with a separator is refused, not shortened.
    if not isinstance(value, str) or "/" in value or "\\" in value:
        raise ValueError("party_files_folder_name_invalid")
    try:
        name = clean_file_name(value)
    except ValueError:
        raise ValueError("party_files_folder_name_invalid") from None
    if len(name) > MAX_FOLDER_NAME_LENGTH:
        raise ValueError("party_files_folder_name_invalid")
    return name


def is_executable_name(name: str) -> bool:
    return os.path.splitext(name)[1].lower() in EXECUTABLE_SUFFIXES


class PartyFiles:
    """Shared files with uploader ownership, quota and per-file size limit."""

    def __init__(
        self,
        service: PartyService,
        state_dir: Path | None,
        *,
        clock: Callable[[], float] = time.time,
        disk_usage: Callable[[str], object] = shutil.disk_usage,
    ) -> None:
        if state_dir is None:
            raise ValueError("party_files_storage_unavailable")
        self._service = service
        self._clock = clock
        self._disk_usage = disk_usage
        self._storage = Path(state_dir) / "party-files.json"
        self._default_dir = (Path(state_dir) / "party-files").resolve(strict=False)
        self._lock = threading.RLock()
        # Bytes and file slots claimed by uploads that are still running.
        self._reserved_bytes = 0
        self._reserved_files = 0
        self._state = self._load()
        self._remove_partial_uploads()
        for name, handler, manager_only in (
            ("files.state", self._get_state, False),
            ("files.check", self._check, False),
            ("files.delete", self._delete, False),
            ("files.move", self._move, False),
            ("files.folder_create", self._create_folder, False),
            ("files.folder_rename", self._rename_folder, False),
            ("files.folder_delete", self._delete_folder, False),
            ("files.set_settings", self._set_settings, True),
        ):
            service.register_action(name, handler, manager_only=manager_only)
        service.shared_files = self

    # -- persistence --------------------------------------------------------
    def _load(self) -> dict:
        state = {
            "storage_dir": "",
            "quota_bytes": DEFAULT_QUOTA_BYTES,
            "max_file_bytes": DEFAULT_MAX_FILE_BYTES,
            "files": [],
            "folders": [],
            "revision": 0,
        }
        try:
            data = json.loads(self._storage.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return state
        if not isinstance(data, dict):
            return state
        if isinstance(data.get("storage_dir"), str):
            state["storage_dir"] = data["storage_dir"]
        for key in ("quota_bytes", "max_file_bytes"):
            if type(data.get(key)) is int and 0 < data[key] <= MAX_QUOTA_BYTES:
                state[key] = data[key]
        if type(data.get("revision")) is int:
            state["revision"] = data["revision"]
        files = data.get("files")
        if isinstance(files, list):
            state["files"] = [item for item in files if self._valid_record(item)]
        folders = data.get("folders")
        if isinstance(folders, list):
            state["folders"] = [item for item in folders[:MAX_FOLDERS] if self._valid_folder(item)]
        # Anything pointing at a missing folder reappears at the top level.
        known = {item["id"] for item in state["folders"]}
        for item in state["folders"]:
            if item.get("parent") not in known:
                item["parent"] = ""
        for item in state["files"]:
            if item.get("folder") not in known:
                item["folder"] = ""
        return state

    @staticmethod
    def _valid_folder(item: object) -> bool:
        return (
            isinstance(item, dict)
            and isinstance(item.get("id"), str)
            and FILE_ID_PATTERN.fullmatch(item["id"]) is not None
            and isinstance(item.get("name"), str)
            and isinstance(item.get("client_id"), str)
            and isinstance(item.get("creator"), str)
        )

    @staticmethod
    def _valid_record(item: object) -> bool:
        return (
            isinstance(item, dict)
            and isinstance(item.get("id"), str)
            and FILE_ID_PATTERN.fullmatch(item["id"]) is not None
            and isinstance(item.get("name"), str)
            and isinstance(item.get("dir"), str)
            and isinstance(item.get("client_id"), str)
            and CLIENT_ID_PATTERN.fullmatch(item["client_id"]) is not None
            and isinstance(item.get("uploader"), str)
            and type(item.get("size")) is int
            and type(item.get("created")) is int
        )

    def _save_locked(self) -> None:
        self._storage.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".party-files-", dir=self._storage.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(self._state, handle, ensure_ascii=False, separators=(",", ":"))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(name, self._storage)
        finally:
            Path(name).unlink(missing_ok=True)

    def _changed_locked(self) -> None:
        self._state["revision"] += 1
        self._save_locked()
        self._service.bus.publish("files.changed", {"revision": self._state["revision"]})

    def _storage_dir_locked(self) -> Path:
        return Path(self._state["storage_dir"]) if self._state["storage_dir"] else self._default_dir

    def _remove_partial_uploads(self) -> None:
        # A crash or power loss during an upload leaves a partial file behind.
        directories = {self._storage_dir_locked()} | {Path(item["dir"]) for item in self._state["files"]}
        for directory in directories:
            try:
                for part in directory.glob(f"{_PART_PREFIX}*.part"):
                    part.unlink(missing_ok=True)
            except OSError:
                continue

    @staticmethod
    def _path(record: dict) -> Path:
        return Path(record["dir"]) / f"{record['id']}.bin"

    # -- listing ------------------------------------------------------------
    def _public_state_locked(self, client: PartyClient) -> dict:
        manager = self._service.is_manager(client)
        files = [
            {
                "id": item["id"],
                "name": item["name"],
                "size": item["size"],
                "uploader": item["uploader"],
                "uploader_id": item["client_id"],
                "created": item["created"],
                "executable": is_executable_name(item["name"]),
                "mine": item["client_id"] == client.client_id,
                "can_delete": manager or item["client_id"] == client.client_id,
                "folder": item.get("folder", ""),
            }
            for item in self._state["files"]
        ]
        folders = [
            {
                "id": item["id"],
                "name": item["name"],
                "parent": item["parent"],
                "creator": item["creator"],
                "can_edit": manager or item["client_id"] == client.client_id,
            }
            for item in self._state["folders"]
        ]
        result = {
            "files": files,
            "folders": folders,
            "used_bytes": sum(item["size"] for item in self._state["files"]),
            "quota_bytes": self._state["quota_bytes"],
            "max_file_bytes": self._state["max_file_bytes"],
            "is_admin": self._service.is_server_admin(client),
            "revision": self._state["revision"],
        }
        if self._service.is_server_admin(client):
            # The server's local path is not shown to other participants.
            result["storage_dir"] = str(self._storage_dir_locked())
        return result

    def _get_state(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            return {"ok": True, "message": "ok", "files": self._public_state_locked(client)}

    # -- upload -------------------------------------------------------------
    def _admit_locked(self, size: int) -> Path:
        """Raise the reason a file of ``size`` bytes cannot be stored, else its folder."""
        if size > self._state["max_file_bytes"]:
            raise ValueError("party_files_too_large")
        if len(self._state["files"]) + self._reserved_files >= MAX_FILES:
            raise ValueError("party_files_limit_reached")
        used = sum(item["size"] for item in self._state["files"])
        if used + self._reserved_bytes + size > self._state["quota_bytes"]:
            raise ValueError("party_files_quota_exceeded")
        directory = self._storage_dir_locked()
        try:
            directory.mkdir(parents=True, exist_ok=True)
            free = self._disk_usage(str(directory)).free
        except OSError as exc:
            raise ValueError("party_files_storage_unavailable") from exc
        if size + self._reserved_bytes + FREE_SPACE_MARGIN_BYTES > free:
            raise ValueError("party_files_disk_full")
        return directory

    def _check(self, _client: PartyClient, payload: dict) -> dict:
        """Refuse an upload before any data is sent over the LAN."""
        clean_file_name(payload.get("name"))
        folder = payload.get("folder") or ""
        size = payload.get("size")
        if type(size) is not int or size < 0:
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            if folder:
                self._folder_locked(folder)
            self._admit_locked(size)
        return {"ok": True, "message": "ok"}

    def receive(self, client: PartyClient, name: object, size: int, source: BinaryIO, folder: str = "") -> dict:
        """Store ``size`` bytes read from ``source`` as a new file of ``client``."""
        try:
            file_name = clean_file_name(name)
            if size < 0:
                raise ValueError("party_action_invalid")
            with self._lock:
                directory = self._admit_locked(size)
                self._reserved_bytes += size
                self._reserved_files += 1
        except ValueError as exc:
            return {"ok": False, "message": str(exc)}
        try:
            return self._store(client, file_name, size, source, directory, folder)
        finally:
            with self._lock:
                self._reserved_bytes -= size
                self._reserved_files -= 1

    def _store(
        self, client: PartyClient, name: str, size: int, source: BinaryIO, directory: Path, folder: str
    ) -> dict:
        part: Path | None = None
        try:
            fd, part_name = tempfile.mkstemp(prefix=_PART_PREFIX, suffix=".part", dir=directory)
            part = Path(part_name)
            with os.fdopen(fd, "wb") as handle:
                remaining = size
                while remaining:
                    try:
                        chunk = source.read(min(CHUNK_BYTES, remaining))
                    except OSError:
                        chunk = b""
                    if not chunk:
                        return {"ok": False, "message": "party_files_upload_incomplete"}
                    handle.write(chunk)
                    remaining -= len(chunk)
            file_id = secrets.token_hex(8)
            record = {
                "id": file_id,
                "name": name,
                "size": size,
                "client_id": client.client_id,
                "uploader": client.nickname,
                "created": int(self._clock() * 1000),
                "dir": str(directory),
            }
            os.replace(part, self._path(record))
            with self._lock:
                # The folder may have been deleted while the data was arriving.
                record["folder"] = folder if any(item["id"] == folder for item in self._state["folders"]) else ""
                self._state["files"].append(record)
                self._changed_locked()
        except OSError as exc:
            logging.getLogger(__name__).warning("party_files_store_failed error=%s", exc)
            return {"ok": False, "message": "party_files_storage_unavailable"}
        finally:
            if part is not None:
                part.unlink(missing_ok=True)
        return {"ok": True, "message": "ok", "id": file_id}

    # -- download -----------------------------------------------------------
    def open_file(self, file_id: str) -> tuple[BinaryIO, int, str] | None:
        """Return (open handle, size, name); the caller closes the handle."""
        with self._lock:
            record = next((item for item in self._state["files"] if item["id"] == file_id), None)
        if record is None:
            return None
        try:
            handle = self._path(record).open("rb")
            size = os.fstat(handle.fileno()).st_size
        except OSError:
            return None
        return handle, size, record["name"]

    def name_of(self, file_id: str) -> str | None:
        with self._lock:
            return next((item["name"] for item in self._state["files"] if item["id"] == file_id), None)

    def names(self) -> list[tuple[str, str]]:
        with self._lock:
            return [(item["id"], item["name"]) for item in self._state["files"]]

    # -- folders ------------------------------------------------------------
    def _folder_locked(self, folder_id: object) -> dict:
        folder = next((item for item in self._state["folders"] if item["id"] == folder_id), None)
        if folder is None:
            raise ValueError("party_files_folder_unknown")
        return folder

    def _depth_locked(self, folder_id: str) -> int:
        depth = 0
        while folder_id and depth <= MAX_FOLDER_DEPTH:
            folder_id = self._folder_locked(folder_id)["parent"]
            depth += 1
        return depth

    def _require_free_name_locked(self, name: str, parent: str, own_id: str = "") -> None:
        if any(
            item["parent"] == parent and item["id"] != own_id and item["name"].casefold() == name.casefold()
            for item in self._state["folders"]
        ):
            raise ValueError("party_files_folder_exists")

    def _editable_folder_locked(self, client: PartyClient, folder_id: object) -> dict:
        folder = self._folder_locked(folder_id)
        if folder["client_id"] != client.client_id and not self._service.is_manager(client):
            raise ValueError("party_files_folder_forbidden")
        return folder

    def _create_folder(self, client: PartyClient, payload: dict) -> dict:
        name = clean_folder_name(payload.get("name"))
        parent = payload.get("parent") or ""
        with self._lock:
            if parent:
                self._folder_locked(parent)
            if len(self._state["folders"]) >= MAX_FOLDERS:
                return {"ok": False, "message": "party_files_folder_limit_reached"}
            if self._depth_locked(parent) >= MAX_FOLDER_DEPTH:
                return {"ok": False, "message": "party_files_folder_too_deep"}
            self._require_free_name_locked(name, parent)
            folder = {
                "id": secrets.token_hex(8),
                "name": name,
                "parent": parent,
                "client_id": client.client_id,
                "creator": client.nickname,
            }
            self._state["folders"].append(folder)
            self._changed_locked()
        return {"ok": True, "message": "ok", "id": folder["id"]}

    def _rename_folder(self, client: PartyClient, payload: dict) -> dict:
        name = clean_folder_name(payload.get("name"))
        with self._lock:
            folder = self._editable_folder_locked(client, payload.get("id"))
            self._require_free_name_locked(name, folder["parent"], folder["id"])
            folder["name"] = name
            self._changed_locked()
        return {"ok": True, "message": "ok"}

    def _delete_folder(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            folder = self._editable_folder_locked(client, payload.get("id"))
            # Only empty folders go, so nobody's files disappear along the way.
            if any(item.get("folder") == folder["id"] for item in self._state["files"]) or any(
                item["parent"] == folder["id"] for item in self._state["folders"]
            ):
                return {"ok": False, "message": "party_files_folder_not_empty"}
            self._state["folders"].remove(folder)
            self._changed_locked()
        return {"ok": True, "message": "ok"}

    def _move(self, client: PartyClient, payload: dict) -> dict:
        """Move own files (admins: any file) into a folder; only the listing changes."""
        ids, target = payload.get("ids"), payload.get("folder") or ""
        if not isinstance(ids, list) or not 1 <= len(ids) <= MAX_DELETE_IDS:
            return {"ok": False, "message": "party_action_invalid"}
        wanted = {item for item in ids if isinstance(item, str)}
        manager = self._service.is_manager(client)
        with self._lock:
            if target:
                self._folder_locked(target)
            chosen = [item for item in self._state["files"] if item["id"] in wanted]
            allowed = [item for item in chosen if manager or item["client_id"] == client.client_id]
            if chosen and not allowed:
                return {"ok": False, "message": "party_files_move_forbidden"}
            for record in allowed:
                record["folder"] = target
            if allowed:
                self._changed_locked()
        return {"ok": True, "message": "ok", "moved": len(allowed)}

    # -- delete and settings ------------------------------------------------
    def _delete(self, client: PartyClient, payload: dict) -> dict:
        ids = payload.get("ids")
        if (
            not isinstance(ids, list)
            or not 1 <= len(ids) <= MAX_DELETE_IDS
            or not all(isinstance(item, str) and FILE_ID_PATTERN.fullmatch(item) for item in ids)
        ):
            return {"ok": False, "message": "party_action_invalid"}
        wanted = set(ids)
        deleted, denied, failed = 0, 0, 0
        manager = self._service.is_manager(client)
        with self._lock:
            kept = []
            for record in self._state["files"]:
                if record["id"] not in wanted:
                    kept.append(record)
                    continue
                if not manager and record["client_id"] != client.client_id:
                    denied += 1
                    kept.append(record)
                    continue
                try:
                    self._path(record).unlink(missing_ok=True)
                    deleted += 1
                except OSError:
                    # Windows refuses to delete a file that is being downloaded.
                    failed += 1
                    kept.append(record)
            if deleted:
                self._state["files"] = kept
                self._changed_locked()
        if not deleted and denied:
            return {"ok": False, "message": "party_files_delete_forbidden"}
        if not deleted and failed:
            return {"ok": False, "message": "party_files_delete_failed"}
        return {"ok": True, "message": "ok", "deleted": deleted, "denied": denied, "failed": failed}

    def _set_settings(self, client: PartyClient, payload: dict) -> dict:
        quota, max_file, raw_dir = (
            payload.get("quota_bytes"),
            payload.get("max_file_bytes"),
            payload.get("storage_dir"),
        )
        # Only the server machine decides where it writes; admin logins change limits.
        server_admin = self._service.is_server_admin(client)
        if not server_admin and raw_dir is not None:
            return {"ok": False, "message": "party_admin_required"}
        if (
            type(quota) is not int
            or type(max_file) is not int
            or not MIB <= quota <= MAX_QUOTA_BYTES
            or not MIB <= max_file <= MAX_QUOTA_BYTES
            or (client.admin and not isinstance(raw_dir, str))
            or (raw_dir is not None and (not isinstance(raw_dir, str) or len(raw_dir) > MAX_STORAGE_PATH_LENGTH))
        ):
            return {"ok": False, "message": "party_files_settings_invalid"}
        storage_dir = ""
        if raw_dir and raw_dir.strip():
            candidate = Path(raw_dir.strip()).expanduser()
            if not candidate.is_absolute():
                return {"ok": False, "message": "party_files_storage_unavailable"}
            candidate = candidate.resolve(strict=False)
            try:
                candidate.mkdir(parents=True, exist_ok=True)
                with tempfile.TemporaryFile(dir=candidate):
                    pass
            except OSError:
                return {"ok": False, "message": "party_files_storage_unavailable"}
            if candidate != self._default_dir:
                storage_dir = str(candidate)
        with self._lock:
            # Existing files stay where they are; each record keeps its folder.
            if raw_dir is not None:  # a change of the limits alone keeps the folder
                self._state["storage_dir"] = storage_dir
            self._state.update(quota_bytes=quota, max_file_bytes=max_file)
            self._changed_locked()
            return {"ok": True, "message": "ok", "files": self._public_state_locked(client)}
