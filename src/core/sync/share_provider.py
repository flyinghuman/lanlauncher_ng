"""Sync provider for ``llng-share``, the bundled distribution program (ADR-0007).

The program runs as a child process and is driven by JSON lines on stdin; it ends when
stdin closes. It keeps no list of channels, so this provider persists what LLNG asked for
and repeats it after every start.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, TypeVar

from src.core.sync import process_priority
from src.core.sync.provider import SyncMetrics, SyncStatus, is_below

PROVIDER = "llng-share"
TOKEN_PATTERN = re.compile(r"llng1:[0-9a-f]{128}")
# Status is asked for once per game and poll; one answer serves them all.
STATUS_CACHE_SECONDS = 1.0
RESTART_DELAY_SECONDS = 5.0
LOG_LIMIT_BYTES = 5 * 1024 * 1024
_Result = TypeVar("_Result")


class ShareError(RuntimeError):
    """A failed request; the text is a stable message key."""


def channel_name(folder: str | Path, *, publishing: bool = False) -> str:
    """The download or the publication of a folder, stable across restarts.

    A LAN server offers the very folder it downloads into, so both need their own name.
    """
    normalized = os.path.normcase(os.path.abspath(str(folder)))
    prefix = "p-" if publishing else "c-"
    return prefix + hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:20]


def _error_key(detail: str) -> str:
    known = {
        "channel_busy",
        "channel_incomplete",
        "install_interrupted",
        "invalid_name",
        "invalid_token",
        "no_source",
        "unknown_channel",
    }
    return f"share_{detail}" if detail in known else "share_request_failed"


class _Call:
    def __init__(self) -> None:
        self.done = threading.Event()
        self.reply: dict[str, Any] = {}


class ShareSyncProvider:
    """Drive one ``llng-share daemon`` process."""

    # Set while the user has stopped this provider (LLNG-643): nothing may start it.
    user_stopped = False

    def __init__(
        self,
        *,
        binary_path: str,
        state_dir: str,
        log_path: str,
        repo_root: str = ".",
        listen_port: int = 4433,
        network: str = "n0",
        request_timeout_seconds: float = 10.0,
        command: list[str] | None = None,
    ) -> None:
        root = Path(repo_root).expanduser().resolve(strict=False)

        def resolve(value: str) -> Path:
            path = Path(value).expanduser()
            return (path if path.is_absolute() else root / path).resolve(strict=False)

        self._binary_path = resolve(binary_path)
        self._state_dir = resolve(state_dir)
        self._log_path = resolve(log_path)
        self._command = command
        self._listen_port = listen_port
        self._default_network = network
        self._held: set[str] = set()
        self._answered = False
        # Publications the running program already offers.
        self._published: set[str] = set()
        self._timeout = max(0.1, float(request_timeout_seconds))
        self._lock = threading.RLock()
        self._write_lock = threading.Lock()
        self._poll_lock = threading.Lock()
        self._calls: dict[int, _Call] = {}
        self._next_id = 0
        self._process: subprocess.Popen | None = None
        self._log: Any = None
        self._desired_running = False
        self._network_paused = False
        self._last_error = ""
        self._last_start = 0.0
        self._seeds: list[dict[str, Any]] = []
        self._status_at = 0.0
        self._channels: dict[str, dict[str, Any]] = {}
        self._rate_sample: tuple[float, int, int] | None = None
        self._metrics = SyncMetrics(download_bps=0, upload_bps=0)
        self._wanted = self._load_wanted()
        self._start_held = False
        self._network = self._load_network()

    def _load_network(self) -> str:
        try:
            value = (self._state_dir / "network").read_text(encoding="ascii").strip()
        except (OSError, UnicodeError):
            return self._default_network
        return value if value in {"n0", "mdns"} else self._default_network

    # -- persisted wishes -------------------------------------------------

    def _wanted_path(self) -> Path:
        return self._state_dir / "subscriptions.json"

    def _load_wanted(self) -> dict[str, dict[str, Any]]:
        try:
            data = json.loads(self._wanted_path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(data, dict):
            return {}
        return {
            name: entry
            for name, entry in data.items()
            if isinstance(entry, dict) and entry.get("kind") in {"subscribe", "publish"}
        }

    def _save_wanted(self) -> None:
        path = self._wanted_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self._wanted, indent=1), encoding="utf-8")
        os.replace(temporary, path)

    # -- process ----------------------------------------------------------

    def _alive(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def hold_start(self) -> None:
        """Keep the program off until ``release_start``, e.g. while firewall rules are made:
        Windows asks about a program that listens before a rule names it."""
        with self._lock:
            self._start_held = True

    def release_start(self) -> None:
        with self._lock:
            self._start_held = False
            self._last_start = 0.0
        self._ensure_process()

    def _spawn(self) -> None:
        if self._start_held:
            raise ShareError("share_not_running")
        command = self._command
        if command is None:
            if not self._binary_path.is_file():
                raise ShareError("share_binary_missing")
            command = [str(self._binary_path), "daemon", str(self._state_dir)]
        self._state_dir.mkdir(parents=True, exist_ok=True)
        self._log_path.parent.mkdir(parents=True, exist_ok=True)
        # A file, not a pipe: an unread pipe would fill and block the program.
        if self._log is not None:
            self._log.close()
        if self._log_path.is_file() and self._log_path.stat().st_size > LOG_LIMIT_BYTES:
            os.replace(self._log_path, self._log_path.with_name(self._log_path.name + ".1"))
        self._log = self._log_path.open("ab")
        environment = {**os.environ, "NET": self._network, "PORT": str(self._listen_port)}
        self._last_start = time.monotonic()
        try:
            self._process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=self._log,
                env=environment,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | process_priority.creation_flags(),
            )
            # A fast download must not starve the launcher of the drive it shares (LLNG-542).
            process_priority.lower(self._process)
        except OSError as exc:
            logging.getLogger(__name__).warning("share_start_failed error=%s", exc)
            raise ShareError("share_start_failed") from exc
        threading.Thread(
            target=self._read_replies, args=(self._process,), daemon=True
        ).start()
        self._status_at = 0.0
        self._rate_sample = None
        self._published = set()

    def _read_replies(self, process: subprocess.Popen) -> None:
        assert process.stdout is not None
        for line in process.stdout:
            try:
                reply = json.loads(line)
                call = self._calls.pop(reply.get("id"), None)
            except (ValueError, AttributeError, TypeError):
                continue
            if call is not None:
                call.reply = reply
                call.done.set()
        process.stdout.close()
        # The program is gone: nobody will answer the open calls.
        if process is self._process:
            for call_id in list(self._calls):
                call = self._calls.pop(call_id, None)
                if call is not None:
                    call.done.set()

    def _send(self, command: str, **arguments: Any) -> _Call:
        call = _Call()
        with self._write_lock:
            process = self._process
            if process is None or process.stdin is None or process.poll() is not None:
                raise ShareError("share_not_running")
            self._next_id += 1
            self._calls[self._next_id] = call
            line = json.dumps({"id": self._next_id, "cmd": command, **arguments})
            try:
                process.stdin.write(line.encode("utf-8") + b"\n")
                process.stdin.flush()
            except OSError as exc:
                raise ShareError("share_not_running") from exc
        return call

    def _call(self, command: str, timeout: float | None = None, **arguments: Any) -> dict:
        call = self._send(command, **arguments)
        if not call.done.wait(self._timeout if timeout is None else timeout):
            raise ShareError("share_request_timeout")
        if not call.reply:
            raise ShareError("share_not_running")
        if not call.reply.get("ok"):
            detail = str(call.reply.get("error", ""))
            logging.getLogger(__name__).info(
                "share_request_failed command=%s error=%s", command, detail
            )
            raise ShareError(_error_key(detail))
        return call.reply

    def _request_for(self, entry: dict[str, Any], name: str) -> tuple[str, dict[str, Any]]:
        if entry["kind"] == "publish":
            return "publish", {
                "name": name,
                "folder": entry["folder"],
                "allow": entry.get("allow"),
                "exclude": entry.get("exclude", []),
            }
        return "subscribe", {
            "name": name,
            "token": entry["token"],
            "folder": entry["folder"],
        }

    def _replay(self) -> None:
        """Ask again for everything; the replies are not awaited, hashing may take long."""
        if self._seeds:
            self._send("seeds", seeds=self._seeds)
        if self._network_paused:
            return
        for name, entry in list(self._wanted.items()):
            if not entry.get("paused"):
                command, arguments = self._request_for(entry, name)
                self._send(command, **arguments)

    def _ensure_process(self) -> None:
        with self._lock:
            if self._start_held or not self._desired_running or self._alive():
                return
            if time.monotonic() - self._last_start < RESTART_DELAY_SECONDS:
                return
            logging.getLogger(__name__).warning("share_process_restarted")
            try:
                self._spawn()
                self._replay()
                self._last_error = ""
            except ShareError as exc:
                self._last_error = str(exc)

    # -- provider interface -----------------------------------------------

    def start(self) -> SyncStatus:
        if self.user_stopped:
            return self.status()
        with self._lock:
            self._desired_running = True
            if not self._alive():
                try:
                    self._spawn()
                    # Fails if the program cannot open its socket or state.
                    self._call("node")
                    self._replay()
                    self._last_error = ""
                except ShareError as exc:
                    self._last_error = str(exc)
        return self.status()

    def stop(self) -> SyncStatus:
        with self._lock:
            self._desired_running = False
            process, self._process = self._process, None
            if process is not None:
                try:
                    if process.stdin is not None:
                        process.stdin.close()
                    process.wait(timeout=5)
                except (OSError, subprocess.TimeoutExpired):
                    process.kill()
                    process.wait(timeout=5)
            if self._log is not None:
                self._log.close()
                self._log = None
            self._channels = {}
            self._metrics = SyncMetrics(download_bps=0, upload_bps=0)
        return self.status()

    def status(self) -> SyncStatus:
        self._ensure_process()
        running = self._alive()
        if running:
            state = "running"
        elif self._last_error:
            state = "failed"
        else:
            state = "stopped"
        return SyncStatus(
            provider=PROVIDER,
            running=running,
            state=state,
            pid=self._process.pid if running and self._process else None,
            last_error=self._last_error,
        )

    def _poll(self, fresh: bool = False) -> dict[str, dict[str, Any]]:
        """``fresh`` waits for a current answer; the check after an installation needs one."""
        if not fresh and time.monotonic() - self._status_at < STATUS_CACHE_SECONDS:
            return self._channels
        # One asker at a time. The others take the last answer at once instead of queueing up
        # behind a slow reply, each holding one of the browser's few connections (LLNG-542).
        # Only the very first asker waits; _status_at is also reset by every change of a channel.
        if not self._poll_lock.acquire(blocking=fresh or not self._answered):
            return self._channels
        try:
            now = time.monotonic()
            if not fresh and now - self._status_at < STATUS_CACHE_SECONDS:
                return self._channels
            self._ensure_process()
            try:
                reply = self._call("status")
            except ShareError:
                return self._channels
            self._channels = {item["name"]: item for item in reply.get("channels", [])}
            self._answered = True
            self._status_at = now
            downloaded = sum(int(c.get("downloaded", 0)) for c in self._channels.values())
            uploaded = sum(int(c.get("uploaded", 0)) for c in self._channels.values())
            if self._rate_sample is not None:
                then, old_down, old_up = self._rate_sample
                elapsed = now - then
                self._metrics = SyncMetrics(
                    download_bps=max(0, int((downloaded - old_down) / elapsed)),
                    upload_bps=max(0, int((uploaded - old_up) / elapsed)),
                )
            self._rate_sample = (now, downloaded, uploaded)
            return self._channels
        finally:
            self._poll_lock.release()

    def metrics(self) -> SyncMetrics:
        if not self._alive():
            return SyncMetrics(download_bps=0, upload_bps=0)
        self._poll()
        return self._metrics

    def channel_status(self, folder_path: str) -> dict[str, Any] | None:
        return self._poll().get(channel_name(folder_path))

    def download_ready(self, folder_path: str) -> bool:
        """Whether the folder holds a complete revision."""
        channel = self.channel_status(folder_path)
        return bool(channel) and channel.get("phase") == "complete"

    def _apply(self, name: str) -> None:
        """Bring the running program in line with the stored wish for one channel."""
        if not self._alive():
            return
        entry = self._wanted[name]
        if entry.get("paused") or self._network_paused:
            try:
                self._call("pause", name=name)
            except ShareError as exc:
                if str(exc) != "share_unknown_channel":
                    raise
        else:
            command, arguments = self._request_for(entry, name)
            self._call(command, **arguments)
        self._status_at = 0.0

    def _want(self, folder_path: str, **changes: Any) -> tuple[bool, str]:
        with self._lock:
            name = channel_name(folder_path)
            entry = {**self._wanted.get(name, {}), **changes}
            if "kind" not in entry:
                return False, "share_unknown_channel"
            self._wanted[name] = entry
            try:
                self._save_wanted()
                self._apply(name)
            except ShareError as exc:
                return False, str(exc)
            except OSError as exc:
                logging.getLogger(__name__).warning("share_state_write_failed: %s", exc)
                return False, "share_state_unwritable"
            return True, "ok"

    def ensure_folder_synced(self, folder_path: str, secret: str) -> tuple[bool, str]:
        token = str(secret or "").strip()
        if not TOKEN_PATTERN.fullmatch(token):
            return False, "share_invalid_token"
        return self._want(
            folder_path,
            kind="subscribe",
            token=token,
            folder=os.path.abspath(folder_path),
            paused=False,
        )

    def publish_folder(
        self, folder_path: str, allow: list[str] | None = None, exclude: tuple[str, ...] = ()
    ) -> str:
        """Offer a folder to others; returns its token. The first call reads every file."""
        with self._lock:
            name = channel_name(folder_path, publishing=True)
            entry = {
                "kind": "publish",
                "folder": os.path.abspath(folder_path),
                "allow": allow,
                "exclude": list(exclude),
                "paused": bool(self._wanted.get(name, {}).get("paused")),
            }
            previous = self._wanted.get(name, {})
            if previous.get("token"):
                unchanged = all(previous.get(k) == v for k, v in entry.items())
                if unchanged and (name in self._published or entry["paused"]):
                    return previous["token"]
                entry["token"] = previous["token"]
            self._wanted[name] = entry
            self._save_wanted()
            call_arguments = self._request_for(entry, name)[1]
        token = str(self._call("publish", timeout=3600.0, **call_arguments)["token"])
        with self._lock:
            if name in self._wanted:
                self._wanted[name]["token"] = token
                self._save_wanted()
                self._published.add(name)
                if self._wanted[name].get("paused"):
                    self._apply(name)
            self._status_at = 0.0
        return token

    def published_folders(self) -> list[str]:
        with self._lock:
            return [
                entry["folder"] for entry in self._wanted.values() if entry["kind"] == "publish"
            ]

    def unpublish(self, folder_path: str) -> None:
        self._remove(channel_name(folder_path, publishing=True))

    def wanted(self, folder_path: str) -> dict[str, Any] | None:
        """What was last asked for this folder: kind, token, paused."""
        for publishing in (False, True):
            entry = self._wanted.get(channel_name(folder_path, publishing=publishing))
            if entry:
                return dict(entry)
        return None

    def resume_publication(self, folder_path: str) -> None:
        """Offer a folder again after it was taken out of sync."""
        with self._lock:
            name = channel_name(folder_path, publishing=True)
            entry = self._wanted.get(name)
            if not entry or not entry.get("paused"):
                return
            self._wanted[name] = {**entry, "paused": False}
            try:
                self._save_wanted()
                self._apply(name)
            except (ShareError, OSError) as exc:
                logging.getLogger(__name__).warning("share_resume_failed: %s", exc)

    def pause_folder_sync(self, folder_path: str) -> tuple[bool, str]:
        if channel_name(folder_path) not in self._wanted:
            return True, "share_channel_not_found"
        return self._want(folder_path, paused=True)

    def set_folder_shared(self, folder_path: str, shared: bool) -> tuple[bool, str]:
        """Offer what this folder holds to others, or stop doing so."""
        results = []
        with self._lock:
            for publishing in (False, True):
                name = channel_name(folder_path, publishing=publishing)
                entry = self._wanted.get(name)
                if entry is None:
                    continue
                self._wanted[name] = {**entry, "paused": not shared}
                try:
                    self._save_wanted()
                    self._apply(name)
                    results.append((True, "ok"))
                except ShareError as exc:
                    results.append((False, str(exc)))
                except OSError:
                    results.append((False, "share_state_unwritable"))
        if not results:
            return True, "share_channel_not_found"
        return next((result for result in results if not result[0]), results[0])

    def remove_folder_sync(self, folder_path: str) -> tuple[bool, str]:
        results = [
            self._remove(channel_name(folder_path, publishing=publishing))
            for publishing in (True, False)
        ]
        for result in results:
            if not result[0]:
                return result
        removed = any(detail == "removed" for _, detail in results)
        return True, "removed" if removed else "share_channel_not_found"

    def _remove(self, name: str) -> tuple[bool, str]:
        with self._lock:
            known = self._wanted.pop(name, None) is not None
            self._published.discard(name)
            try:
                if known:
                    self._save_wanted()
                if self._alive():
                    # Also forgets the stored state of a channel that is not running.
                    self._call("remove", name=name)
            except ShareError as exc:
                return False, str(exc)
            except OSError as exc:
                logging.getLogger(__name__).warning("share_state_write_failed: %s", exc)
                return False, "share_state_unwritable"
            self._status_at = 0.0
            return True, "removed" if known else "share_channel_not_found"

    def keep_only_below(self, root: str) -> int:
        """Forget every channel outside the library; after it moved, the old ones would
        go on downloading there. The files stay. Returns how many were dropped."""
        with self._lock:
            outside = [name for name, entry in self._wanted.items() if not is_below(str(entry.get("folder", "")), root)]
        tokens = {self._wanted[name].get("token") for name in outside if name in self._wanted}
        for name in outside:
            self._remove(name)
        # A channel has one folder: a dropped one may have taken the place of one that stays.
        with self._lock:
            for name, entry in list(self._wanted.items()):
                if entry["kind"] == "subscribe" and entry.get("token") in tokens:
                    try:
                        self._apply(name)
                    except ShareError as exc:
                        logging.getLogger(__name__).warning("share_reapply_failed: %s", exc)
        return len(outside)

    def remove_folder_sync_by_secret(self, secret: str) -> tuple[bool, str]:
        with self._lock:
            folders = [
                entry["folder"]
                for entry in self._wanted.values()
                if entry.get("token") == secret
            ]
        if not folders:
            return True, "share_channel_not_found"
        results = [self.remove_folder_sync(folder) for folder in folders]
        return next((result for result in results if not result[0]), results[0])

    def run_with_held_folder(
        self, folder_path: str, callback: Callable[[Path], _Result]
    ) -> _Result:
        """Call ``callback`` with a complete folder that no update changes meanwhile.

        A restart of the program drops the hold without a word, so the revision is
        compared afterwards.
        """
        name = channel_name(folder_path)
        held = self._call("hold", name=name).get("revision")
        self._held.add(name)
        was_paused = self._network_paused
        try:
            result = callback(Path(folder_path))
            now = self._poll(fresh=True).get(name) or {}
            if now.get("revision") != held or not now.get("held"):
                raise ShareError("share_install_interrupted")
            return result
        finally:
            try:
                self._call("release", name=name)
            except ShareError as exc:
                logging.getLogger(__name__).warning("share_release_failed: %s", exc)
            with self._lock:
                self._held.discard(name)
                # The network may have been paused or resumed during the hold, which refused both.
                if name in self._wanted and (self._network_paused or was_paused):
                    try:
                        self._apply(name)
                    except ShareError as exc:
                        logging.getLogger(__name__).warning("share_pause_failed: %s", exc)

    def set_seeds(self, seeds: list[dict[str, Any]]) -> None:
        """Peers to ask besides the publisher, such as a paired LAN server."""
        with self._lock:
            if seeds == self._seeds:
                return
            self._seeds = list(seeds)
            try:
                if self._alive():
                    self._call("seeds", seeds=self._seeds)
            except ShareError as exc:
                logging.getLogger(__name__).warning("share_seeds_failed: %s", exc)

    def set_network_paused(self, paused: bool) -> None:
        with self._lock:
            self._network_paused = bool(paused)
            for name in list(self._wanted):
                if paused and name in self._held:
                    continue  # an installation reads the folder; paused once it ends
                try:
                    self._apply(name)
                except ShareError as exc:
                    logging.getLogger(__name__).warning("share_pause_failed: %s", exc)

    def check_for_update(self, folder_path: str) -> None:
        """Look for a new revision now instead of at the next regular check."""
        try:
            self._call("check", name=channel_name(folder_path))
        except ShareError as exc:
            logging.getLogger(__name__).debug("share_check_failed: %s", exc)

    def node_id(self) -> str:
        return str(self._call("node")["node"])

    def listen_port(self) -> int:
        """The UDP port actually in use; another program may hold the configured one."""
        return int(self._call("node").get("port", 0))

    def publishers_nearby(self) -> list[dict[str, Any]]:
        """Where the publishers of the wanted channels are on the local network."""
        wanted = {str(e.get("token", ""))[-64:] for e in list(self._wanted.values()) if e.get("kind") == "subscribe"}
        return [peer for peer in self._call("node").get("nearby", []) if peer.get("id") in wanted]

    def set_network(self, network: str) -> None:
        """"n0" for the internet, "mdns" to stay on the local network."""
        with self._lock:
            if network == self._network:
                return
            self._network = network
            try:
                self._state_dir.mkdir(parents=True, exist_ok=True)
                (self._state_dir / "network").write_text(network, encoding="ascii")
            except OSError as exc:
                logging.getLogger(__name__).warning("share_state_write_failed: %s", exc)
            if self._alive():
                self.stop()
                self.start()

    def folder_sync_status(self, folder_path: str) -> dict[str, int | bool | str]:
        entry = self._wanted.get(channel_name(folder_path))
        channel = self.channel_status(folder_path) or {}
        total = int(channel.get("total_bytes", 0))
        percent = int(channel.get("done_bytes", 0)) * 100 // total if total else 0
        if channel.get("phase") != "complete" and not channel.get("publishing"):
            percent = min(percent, 99)
        elif not total:
            percent = 100
        return {
            "active": bool(entry) and not entry.get("paused"),
            "progress_percent": percent,
        }

    def channels(self) -> list[dict[str, Any]]:
        """Everything wanted, with what the program currently says about it."""
        status = self._poll()
        result = []
        for name, entry in sorted(self._wanted.items(), key=lambda item: item[1]["folder"]):
            channel = status.get(name, {})
            result.append(
                {
                    "path": entry["folder"],
                    "publishing": entry["kind"] == "publish",
                    "paused": bool(entry.get("paused")),
                    "phase": channel.get("phase", ""),
                    "error": channel.get("error") or "",
                    "total_bytes": channel.get("total_bytes", 0),
                    "done_bytes": channel.get("done_bytes", 0),
                    "downloaded": channel.get("downloaded", 0),
                    "uploaded": channel.get("uploaded", 0),
                    "peers": sum(1 for peer in channel.get("peers", []) if peer.get("connected")),
                    "peer_list": channel.get("peers", []),
                }
            )
        return result

    def list_managed_folders(self) -> dict:
        channels = self._poll()
        folders = []
        for name, entry in self._wanted.items():
            channel = channels.get(name, {})
            folders.append(
                {
                    "path": entry["folder"],
                    "shared": not entry.get("paused"),
                    "phase": channel.get("phase", ""),
                    "total_bytes": channel.get("total_bytes", 0),
                    "done_bytes": channel.get("done_bytes", 0),
                    "peers": sum(1 for peer in channel.get("peers", []) if peer.get("connected")),
                }
            )
        return {"root_path": "", "folders": folders}

    def debug_logs(self, limit: int = 200) -> list[dict]:
        try:
            with self._log_path.open("rb") as handle:
                handle.seek(max(0, self._log_path.stat().st_size - 65536))
                lines = handle.read().decode("utf-8", "replace").splitlines()
        except OSError:
            return []
        entries, stamp = [], ""
        for line in lines:
            seconds, _, message = line.partition(" ")
            if seconds.isdigit() and message:
                stamp = datetime.fromtimestamp(int(seconds), timezone.utc).isoformat()
            else:
                # Output without a time, such as a crash report, stays with the line before.
                message = line
            entries.append({"ts": stamp, "level": "INFO", "msg": message})
        return [entry for entry in entries if entry["ts"]][-limit:]

    def set_peer_device_ids(self, device_ids: list[str]) -> None:
        _ = device_ids

    def web_ui_url(self) -> str:
        return ""
