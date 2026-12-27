"""What llng-share distributes (ADR-0007): catalog games, LAN sharing and the NG-Provider.

Mixed into ``Application``. A game's channel lives in ``<library>/<game>/.iroh``.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import os
import re
import shutil
from pathlib import Path
from threading import Thread

from src.core.launcher.game_manager import GameActionResult
from src.core.sync.share_assets import copy_channel_assets
from src.core.sync.share_provider import ShareError

SHARE_FOLDER = ".iroh"
# In the LAN catalog: where the server sees the publishers of its channels (LLNG-642).
NEARBY_FILE = "nearby.json"
# Hidden files never come from a channel: this one records which revision is installed.
INSTALLED_REVISION = ".installed-revision"
SHARE_INSTALL_INTERRUPTED = "share_install_interrupted"
# Trouble with the program, not with the download: the download stays wanted.
_PASSING = {
    "share_channel_busy",
    "share_channel_incomplete",
    "share_install_interrupted",
    "share_not_running",
    "share_request_timeout",
    "share_unknown_channel",
}


# A LAN server offers these parts of a game folder never: they are its own installation.
_NOT_OFFERED = ("local", "ouisyncmount")


def _failed(message: str) -> dict:
    return {"ok": False, "message": message, "active": False, "progress_percent": 0}


def _valid_peers(value: object) -> list[dict]:
    """Node ids with IPv4 addresses; what is anything else is left out."""
    peers = []
    for item in value[:32] if isinstance(value, list) else []:
        if not isinstance(item, dict) or not re.fullmatch(r"[0-9a-f]{64}", str(item.get("id", ""))):
            continue
        addrs = []
        for addr in item.get("addrs", [])[:8] if isinstance(item.get("addrs"), list) else []:
            host, _, port = str(addr).rpartition(":")
            try:
                ip = ipaddress.IPv4Address(host)
            except ValueError:
                continue
            if port.isdigit() and 0 < int(port) <= 65535 and not (ip.is_loopback or ip.is_unspecified):
                addrs.append(f"{ip}:{int(port)}")
        if addrs:
            peers.append({"id": item["id"], "addrs": addrs})
    return peers

class ShareGamesMixin:
    def _share_folder(self, game_id: str) -> Path:
        return Path(self._effective_library_path()) / game_id / SHARE_FOLDER

    def _share_provider(self):
        provider = self._sync_provider_for_type("iroh")
        return provider if hasattr(provider, "run_with_held_folder") else None

    def _share_access(self, game_id: str):
        if self._is_lan_catalog_game(game_id):
            lookup = getattr(self._state.repository, "lan_game_share_access", None)
            return lookup(game_id) if callable(lookup) else None
        store = self._state.game_index_store
        return store.share_access(game_id) if store is not None else None

    def _share_status_fields(self, game_id: str) -> dict:
        provider = self._share_provider()
        if provider is None:
            return {}
        folder = str(self._share_folder(game_id))
        fields = provider.folder_sync_status(folder)
        channel = provider.channel_status(folder) or {}
        phase = str(channel.get("phase", ""))
        if phase == "complete":
            fields["materialization_phase"] = "complete"
        elif fields.get("active"):
            fields["materialization_phase"] = "syncing"
        else:
            fields["materialization_phase"] = "idle"
        fields["materialization_error"] = str(channel.get("error") or "")
        fields["repository_present"] = self._share_folder(game_id).is_dir()
        return fields

    def _share_start(self, game_id: str, game: dict) -> dict:
        access = self._share_access(game_id)
        provider = self._share_provider()
        if access is None or provider is None:
            return _failed("share_catalog_access_unavailable")
        folder = self._share_folder(game_id)
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            return _failed("share_folder_unwritable")
        if provider.status().state != "running":
            provider.start()
        ok, detail = provider.ensure_folder_synced(str(folder), access.token)
        repo = self._state.repository
        if ok and repo.current_install_state(game_id) != "installed":
            repo.set_install_state(
                game_id, "downloading", str(game.get("installed_version", "") or "")
            )
        status = self._game_sync_status_payload(game_id)
        if ok:
            status.update(active=True, sync_state="downloading")
        return {**status, "ok": ok, "message": "started" if ok else detail}

    def _share_stop(self, game_id: str, *, installed: bool, version: str) -> dict:
        # "Not wanted" first: the automatic resume must not start the download again.
        self._state.repository.set_install_state(
            game_id, "installed" if installed else "missing", version if installed else ""
        )
        provider = self._share_provider()
        if provider is None:
            return _failed("sync_provider_unavailable")
        ok, detail = provider.pause_folder_sync(str(self._share_folder(game_id)))
        if not ok:
            return _failed(detail)
        status = self._game_sync_status_payload(game_id)
        status["active"] = False
        return {**status, "ok": True, "message": "stopped"}

    def _install_pending(self, game_id: str, game: dict, progress: int, active: bool) -> bool:
        """Whether a complete download is not installed yet. Asks, changes nothing."""
        folder = Path(self._effective_library_path()) / game_id
        installed = str(game.get("install_state", "") or "").lower() == "installed"
        installed = installed and self._installed_game_ready(folder)
        if installed and not game.get("needs_update"):
            return False
        if str(game.get("game_provider_type", "") or "").strip().lower() == "iroh":
            provider = self._share_provider()
            if (provider is None or not provider.download_ready(str(self._share_folder(game_id)))
                    or not self._share_archive_present(game_id)):
                return False
            return not installed or self._share_archive_signature(game_id) != self._share_installed_revision(game_id)
        archive_path = getattr(self._state.game_manager, "archive_path", None)
        archive = Path(archive_path(game_id)) if callable(archive_path) else folder / f"{game_id}.eti"
        return active and progress >= 100 and archive.is_file()

    def _will_install(self, game_id: str, game: dict) -> bool:
        """Whether the watchdog installs a pending download by itself."""
        key = game_id.casefold()
        settings = self._state.user_settings
        if (settings is not None and settings.sync_only_mode) or key in self._paused_games():
            return False
        if key in self._download_only_games() or self._is_game_disabled(game_id):
            return False
        failed = (self._state.install_failed_archive_signatures or {}).get(game_id)
        if failed is not None:
            return False
        if str(game.get("game_provider_type", "") or "").strip().lower() != "iroh":
            return True
        state = str(game.get("install_state", "") or "missing").lower()
        return state in {"downloading", "installing"} or (state == "installed" and bool(game.get("needs_update")))

    def _install_wait_fields(self, game_id: str, game: dict, install_state: str, progress: int, active: bool) -> dict:
        """For the window: does the game wait for its installation, and in which place."""
        manager = self._state.game_manager
        waiting_installs = getattr(manager, "waiting_installs", None)
        in_line = waiting_installs() if callable(waiting_installs) else []
        if install_state == "installing":
            self._install_queue.note(game_id, False)
            waiting = game_id.casefold() in {item.casefold() for item in in_line}
        else:
            waiting = self._install_pending(game_id, game, progress, active)
            self._install_queue.note(game_id, waiting and self._will_install(game_id, game))
        return {
            "install_waiting": waiting,
            "install_queue_position": self._install_queue.position(game_id, in_line) if waiting else None,
            "download_only": game_id.casefold() in self._download_only_games(),
        }

    def _share_download_ready(self, game_id: str, game: dict) -> bool:
        """Whether a wanted download is complete; a forgotten one is asked for again."""
        state = str(game.get("install_state", "") or "missing").lower()
        resumable = state in {"downloading", "installing"}
        if not (resumable or (state == "installed" and game.get("needs_update"))):
            return False
        provider = self._share_provider()
        if provider is None:
            return False
        folder = str(self._share_folder(game_id))
        if provider.download_ready(folder):
            if not self._share_archive_present(game_id):
                # Stays wanted: the installation starts as soon as the file is there.
                self._append_install_console_line_once(game_id, "download reported complete, archive not there yet")
                return False
            if state != "installed":
                return True
            # The catalog can announce a new version before its files have arrived.
            if self._share_archive_signature(game_id) != self._share_installed_revision(game_id):
                return True
            provider.check_for_update(folder)
            return False
        # Only a download is asked for again. An installed game joins the sync when the
        # user says so, for example after the library moved (LLNG-606).
        if resumable and provider.channel_status(folder) is None:
            access = self._share_access(game_id)
            if access is not None:
                provider.ensure_folder_synced(folder, access.token)
        elif resumable:
            percent = provider.folder_sync_status(folder)["progress_percent"]
            self._append_install_console_line_once(
                game_id, f"downloading archive: {percent}%"
            )
        return False

    def _share_archive_present(self, game_id: str) -> bool:
        check = getattr(self._state.game_manager, "channel_archive_exists", None)
        return bool(check(game_id, self._share_folder(game_id))) if callable(check) else True

    def _share_archive_signature(self, game_id: str) -> str | None:
        provider = self._share_provider()
        if provider is None:
            return None
        channel = provider.channel_status(str(self._share_folder(game_id)))
        return str(channel.get("revision", "")) if channel else None

    def _share_installed_revision(self, game_id: str) -> str:
        try:
            return (self._share_folder(game_id) / INSTALLED_REVISION).read_text().strip()
        except OSError:
            return ""

    def _share_run_install(
        self, game_id: str, operation: str, output
    ) -> GameActionResult:
        def failed(message: str) -> GameActionResult:
            return GameActionResult(False, operation, game_id, message, {})

        access = self._share_access(game_id)
        provider = self._share_provider()
        manager = self._state.game_manager
        if access is None or provider is None:
            return failed("share_catalog_access_unavailable")
        folder = self._share_folder(game_id)

        def install(channel_dir: Path) -> GameActionResult:
            copy_channel_assets(
                channel_dir,
                channel_dir.parent,
                game_id=game_id,
                editable_files=access.editable_files,
            )
            action = manager.update if operation == "update" else manager.install
            revision = self._share_archive_signature(game_id)
            result = action(game_id, output_callback=output, archive_source_root=channel_dir)
            if result.ok and revision:
                (channel_dir / INSTALLED_REVISION).write_text(revision)
            return result

        try:
            # No update touches the folder while it is being installed from.
            return provider.run_with_held_folder(str(folder), install)
        except ShareError as exc:
            message = str(exc)
            return failed(SHARE_INSTALL_INTERRUPTED if message in _PASSING else message)
        except (OSError, ValueError) as exc:
            logging.getLogger(__name__).warning(
                "share_install_failed game_id=%s", game_id, exc_info=exc
            )
            message = str(exc)
            return failed(message if message.startswith("share_") else "share_install_failed")

    def _share_remove_data(self, game_id: str) -> dict:
        """Delete the download of a game; an installed game stays."""

        def reply(ok: bool, message: str, **details) -> dict:
            return {
                "ok": ok,
                "action": "remove-sync-data",
                "game_id": game_id,
                "message": message,
                "details": details,
            }

        repo = self._state.repository
        game = repo.get_game(game_id, locale="en") if repo else None
        if game is None:
            return reply(False, "game_not_found")
        provider = self._share_provider()
        if provider is None:
            return reply(False, "sync_provider_unavailable")
        folder = self._share_folder(game_id)
        installed = str(game.get("install_state", "") or "").lower() == "installed"
        installed = installed and self._installed_game_ready(folder.parent)
        repo.set_install_state(
            game_id,
            "installed" if installed else "missing",
            str(game.get("installed_version", "") or "") if installed else "",
        )
        if self._state.install_failed_archive_signatures is not None:
            self._state.install_failed_archive_signatures.pop(game_id, None)
        ok, detail = provider.remove_folder_sync(str(folder))
        if not ok:
            return reply(False, detail)
        try:
            if folder.is_dir() and not folder.is_symlink():
                shutil.rmtree(folder)
        except OSError as exc:
            logging.getLogger(__name__).warning(
                "share_data_cleanup_failed game_id=%s error=%s", game_id, type(exc).__name__
            )
            return reply(False, "share_data_cleanup_failed")
        return reply(True, "share_data_removed", installed_game_kept=installed)

    # -- LAN server ---------------------------------------------------------

    def _share_publish_source(self, game_id: str) -> tuple[Path, tuple[str, ...]]:
        """The downloaded originals if there are any, else the game folder itself."""
        channel = self._share_folder(game_id)
        try:
            if any(not entry.name.startswith(".") for entry in channel.iterdir()):
                return channel, ()
        except OSError:
            pass
        return channel.parent, _NOT_OFFERED

    def _share_publish_game(self, game_id: str) -> str:
        provider = self._share_provider()
        if provider is None:
            raise ValueError("share_publisher_unavailable")
        source, exclude = self._share_publish_source(game_id)
        try:
            return provider.publish_folder(str(source), exclude=exclude)
        except (ShareError, OSError) as exc:
            raise ValueError(str(exc) if isinstance(exc, ShareError) else "share_state_unwritable")

    def _share_unpublish_except(self, game_ids: set[str]) -> None:
        provider = self._share_provider()
        if provider is None:
            return
        library = Path(self._effective_library_path()).expanduser().resolve(strict=False)
        keep = {str(library / "locallansync" / SHARE_FOLDER)}
        keep.update(str(self._share_publish_source(game_id)[0].resolve()) for game_id in game_ids)
        for folder in provider.published_folders():
            if folder not in keep:
                provider.unpublish(folder)

    def _share_write_nearby(self, folder: Path) -> None:
        provider = self._share_provider()
        try:
            peers = _valid_peers(provider.publishers_nearby())
            text = json.dumps(peers, sort_keys=True)
            target = folder / NEARBY_FILE
            # An empty view, right after a start, keeps what was known.
            if peers and (not target.is_file() or target.read_text(encoding="utf-8") != text):
                temporary = folder / ("." + NEARBY_FILE)
                temporary.write_text(text, encoding="utf-8")
                os.replace(temporary, target)
        except (ShareError, OSError, UnicodeError) as exc:
            logging.getLogger(__name__).debug("share_nearby_failed: %s", exc)

    def _share_publish_catalog(self) -> str:
        """Offer the LAN catalog; returns its token."""
        provider = self._share_provider()
        if provider is None:
            raise ValueError("share_publisher_unavailable")
        folder = Path(self._effective_library_path()) / "locallansync" / SHARE_FOLDER
        folder.mkdir(parents=True, exist_ok=True)
        self._share_write_nearby(folder)
        try:
            return provider.publish_folder(str(folder.resolve()))
        except ShareError as exc:
            raise ValueError(str(exc)) from exc

    def _share_lan_catalog_cycle(self) -> None:
        """A paired client keeps the server's catalog up to date."""
        access = self._lan_pair_access_read()
        provider = self._share_provider()
        if access is None or provider is None:
            return
        folder = Path(self._effective_library_path()) / "locallansync" / SHARE_FOLDER
        try:
            nearby = _valid_peers(json.loads((folder / NEARBY_FILE).read_text(encoding="utf-8")))
        except (OSError, ValueError):
            nearby = []
        provider.set_seeds([*access.get("seeds", []), *nearby])
        folder.mkdir(parents=True, exist_ok=True)
        wanted = provider.wanted(str(folder))
        if wanted is None or wanted.get("token") != access["catalog_token"]:
            provider.ensure_folder_synced(str(folder), access["catalog_token"])
        if provider.download_ready(str(folder)):
            self._try_import_lan_catalog()

    # -- the folder that brings the game index and LLNG updates ------------------

    def _share_watch_ng_provider(self) -> None:
        provider = self._share_provider()
        folder = self._provider_root_path()
        item = next(
            (
                entry
                for entry in self._extra_sync_items_read().get("items", [])
                if str(entry.get("game_id", "")).casefold() == "ng_provider"
            ),
            None,
        )
        if provider is None or item is None or not item.get("sync_enabled"):
            return
        token = str(item.get("game_key", "") or "").strip()
        wanted = provider.wanted(str(folder))
        if wanted is None or wanted.get("token") != token:
            self._extra_sync_apply_item(item)
        elif provider.download_ready(str(folder)):
            # LLNG-474: the catalog follows the index at once; the periodic pass only runs
            # every five minutes, which left a first start with an empty game list.
            try:
                self._refresh_game_index_if_changed()
            except Exception as exc:  # noqa: BLE001
                logging.getLogger(__name__).warning("game_index_refresh_failed: %s", exc)
            self._remove_ouisync_leftovers()

    def _remove_ouisync_leftovers(self) -> None:
        """Once llng-share works here; in the background, Windows asks for permission."""
        if self._ouisync_cleanup_thread is not None and self._ouisync_cleanup_thread.is_alive():
            return
        settings = self._state.user_settings
        roots = [getattr(settings, "ouisync_storage_path", "")]
        roots += list(getattr(settings, "ouisync_storage_fallback_paths", []) or [])
        library = Path(self._effective_library_path()).expanduser().resolve(strict=False)
        cleanup = self._ouisync_cleanup
        self._ouisync_cleanup_thread = Thread(
            target=cleanup.run,
            args=(library, [Path(root).expanduser() for root in roots if str(root or "").strip()]),
            daemon=True,
            name="ouisync-cleanup",
        )
        self._ouisync_cleanup_thread.start()

    # -- distribution of one game ---------------------------------------------

    def _share_set_distributed(self, game_id: str, shared: bool) -> None:
        provider = self._share_provider()
        if provider is None:
            return
        folder = self._share_folder(game_id)
        provider.set_folder_shared(str(folder), shared)
        provider.set_folder_shared(str(folder.parent), shared)
