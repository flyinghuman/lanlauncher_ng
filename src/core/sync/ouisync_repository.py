"""Ouisync game repository setup, temporary mounts, and local file publication."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import tempfile
import threading
import uuid
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Awaitable, Callable


_ASSET_MANIFEST_NAME = ".llng-ouisync-assets.json"

# Ouisync 0.10.x can leave leaf nodes of a new snapshot flagged "missing" although
# their (unchanged) blocks are already stored locally: received leaves are always
# saved as missing, and the block offer is skipped because an older snapshot's leaf
# for the same block id reports it present. Those blocks are never requested again,
# so get_sync_progress() stalls below 100% (and the stale flags keep older
# snapshots alive as "fallback", inflating the total). When progress stops
# changing, verify the current snapshot by reading every file instead: reads use
# the block store directly and fail with BlockNotFound for genuinely absent data.
PROGRESS_STALL_SECONDS = 60.0
VERIFY_RETRY_MAX_SECONDS = 900.0
VERIFY_READ_CHUNK_BYTES = 1024 * 1024
_DIRECTORY_ENTRY_TYPE = 2
# A repository with no local block after this delay is treated as stuck: Ouisync
# has no "request again" command, so LLNG re-adds known peers, triggers a fresh
# DHT lookup and, from the second attempt on, re-registers the repository with
# the network (sync off/on), which rebuilds its peer links and pending requests.
EMPTY_REPOSITORY_NUDGE_SECONDS = 60.0
EMPTY_REPOSITORY_NUDGE_MAX_SECONDS = 900.0
# A read replica only requests blocks once its index is complete. If one part of
# the index never arrives (seen with 0.10.2: a single subtree of 120809 leaves
# missing, unchanged across restarts), no block is ever requested and nudging does
# not help. With no local block and an index that stopped growing, the replica
# holds nothing worth keeping and is created again. Bounded, with doubling delay:
# the same picture appears when no peer has the data.
STALLED_INDEX_RECREATE_SECONDS = 600.0
STALLED_INDEX_MAX_RECREATES = 2


async def nudge_repository(
    session: Any,
    repository: Any,
    *,
    peer_addrs: tuple[str, ...] | list[str] = (),
    relink: bool = False,
    logger: Any = None,
    cancelled: threading.Event | None = None,
) -> list[str]:
    """Try to restart a stuck repository sync; return the actions performed.

    A repository whose sync is off is left untouched: sync is switched off on
    purpose (pause, LAN unshare, info-hash mismatch) and must not be re-enabled.
    """

    def check_cancelled() -> None:
        if cancelled is not None and cancelled.is_set():
            raise asyncio.CancelledError

    actions: list[str] = []
    check_cancelled()
    if not await repository.is_sync_enabled():
        if logger is not None:
            logger.info(
                "ouisync_repository_nudge_skipped path=%s reason=sync_disabled",
                await repository.get_path(),
            )
        return actions
    known = [str(item) for item in peer_addrs if str(item).strip()]
    get_user_peers = getattr(session, "get_user_provided_peers", None)
    if callable(get_user_peers):
        known.extend(str(item) for item in await get_user_peers())
    known = list(dict.fromkeys(known))
    if known:
        await session.add_user_provided_peers(addrs=known)
        actions.append("peers_readded")
    check_cancelled()
    if await repository.is_dht_enabled():
        try:
            await repository.set_dht_enabled(enabled=False)
            check_cancelled()
        finally:
            # Always restore DHT, even on cancellation or timeout: resuming a
            # download never re-enables it, so a lost "on" would persist.
            await repository.set_dht_enabled(enabled=True)
        actions.append("dht_lookup_restarted")
    if relink:
        check_cancelled()
        try:
            await repository.set_sync_enabled(enabled=False)
            check_cancelled()
        finally:
            # Restore sync unless a pause/uninstall/stop is in progress: that path
            # turns sync off itself and must not be overridden by this relink.
            if cancelled is None or not cancelled.is_set():
                await repository.set_sync_enabled(enabled=True)
        actions.append("sync_relinked")
    if logger is not None:
        logger.info(
            "ouisync_repository_nudged path=%s actions=%s",
            await repository.get_path(),
            ",".join(actions) or "-",
        )
    return actions


async def verify_repository_readable(
    repository: Any, cancelled: threading.Event | None = None
) -> bool:
    """Return True when every file of the current snapshot can be fully read."""
    pending = ["/"]
    try:
        while pending:
            directory = pending.pop()
            for entry in await repository.read_directory(path=directory):
                if cancelled is not None and cancelled.is_set():
                    raise asyncio.CancelledError
                path = f"{directory.rstrip('/')}/{entry.name}"
                if int(entry.entry_type) == _DIRECTORY_ENTRY_TYPE:
                    pending.append(path)
                    continue
                file = await repository.open_file(path=path)
                try:
                    length = int(await file.get_length())
                    offset = 0
                    while offset < length:
                        if cancelled is not None and cancelled.is_set():
                            raise asyncio.CancelledError
                        size = min(VERIFY_READ_CHUNK_BYTES, length - offset)
                        data = await file.read(offset=offset, size=size)
                        if not data:
                            return False
                        offset += len(data)
                finally:
                    await file.close()
    except asyncio.CancelledError:
        raise
    except Exception:  # noqa: BLE001 - any read failure means "not complete yet"
        return False
    return True


async def wait_until_repository_complete(
    repository: Any,
    *,
    cancelled: threading.Event | None = None,
    progress: Callable[[str, int, int], None] | None = None,
    phase: str = "syncing",
    stall_seconds: float = PROGRESS_STALL_SECONDS,
    poll_seconds: float = 0.5,
    logger: Any = None,
    nudge: Callable[[int], Awaitable[Any]] | None = None,
    nudge_seconds: float = EMPTY_REPOSITORY_NUDGE_SECONDS,
    recreate: Callable[[], Awaitable[Any]] | None = None,
    recreate_seconds: float = STALLED_INDEX_RECREATE_SECONDS,
) -> tuple[list[Any], Any]:
    """Wait for a complete snapshot; verify by reading when block progress stalls.

    While no block is present locally, ``nudge(attempt)`` is awaited after
    ``nudge_seconds`` and then with a doubling delay (capped at 15 minutes).
    ``recreate()`` replaces a repository whose index stalled without any block and
    returns the new one (or None to keep the current one).
    Returns the root directory entries and the last sync progress.
    """
    loop = asyncio.get_running_loop()
    last_counts: tuple[int, int] | None = None
    last_change = loop.time()
    verify_delay = stall_seconds
    empty_since = loop.time()
    nudge_delay = nudge_seconds
    nudge_attempt = 0
    index_total = 0
    index_since = loop.time()
    recreates = 0
    while True:
        if cancelled is not None and cancelled.is_set():
            raise asyncio.CancelledError
        sync_progress = await repository.get_sync_progress()
        synced = max(0, int(sync_progress.value or 0))
        total = max(0, int(sync_progress.total or 0))
        entries = await repository.read_directory(path="/")
        if entries and (total == 0 or synced >= total):
            return entries, sync_progress
        now = loop.time()
        # ``total`` counts the blocks the received index refers to.
        if synced > 0 or total != index_total:
            index_total = total
            index_since = now
        elif (
            recreate is not None
            and total > 0
            and recreates < STALLED_INDEX_MAX_RECREATES
            and now - index_since >= recreate_seconds * 2**recreates
        ):
            recreates += 1
            try:
                replacement = await recreate()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - keep waiting on failure
                replacement = None
                if logger is not None:
                    logger.warning("ouisync_repository_recreate_failed error=%s", type(exc).__name__)
            index_since = loop.time()
            if replacement is not None:
                repository = replacement
                if logger is not None:
                    logger.warning(
                        "ouisync_repository_recreated reason=index_stalled total=%s attempt=%s",
                        total,
                        recreates,
                    )
                index_total = 0
                empty_since = index_since
                nudge_delay = nudge_seconds
                nudge_attempt = 0
                continue
        if synced > 0:
            empty_since = now
            nudge_delay = nudge_seconds
            nudge_attempt = 0
        elif nudge is not None and now - empty_since >= nudge_delay:
            try:
                await nudge(nudge_attempt)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - a failed nudge must not end the wait
                if logger is not None:
                    logger.warning("ouisync_repository_nudge_failed error=%s", type(exc).__name__)
            if cancelled is not None and cancelled.is_set():
                raise asyncio.CancelledError
            nudge_attempt += 1
            # The nudge awaited several session requests; use the current time.
            now = loop.time()
            empty_since = now
            nudge_delay = min(EMPTY_REPOSITORY_NUDGE_MAX_SECONDS, nudge_delay * 2)
        if (synced, total) != last_counts:
            last_counts = (synced, total)
            last_change = now
            verify_delay = stall_seconds
        elif entries and now - last_change >= verify_delay:
            if await verify_repository_readable(repository, cancelled):
                if logger is not None:
                    logger.info(
                        "ouisync_progress_stalled_content_verified synced=%s total=%s",
                        synced,
                        total,
                    )
                return entries, sync_progress
            # Data is genuinely missing; check again later with bounded backoff.
            last_change = loop.time()
            verify_delay = min(VERIFY_RETRY_MAX_SECONDS, verify_delay * 2)
        if progress is not None:
            progress(phase, synced, total)
        await asyncio.sleep(poll_seconds)


def validate_repository_id_not_case_colliding(
    storage_root: str | Path, game_id: str
) -> None:
    """Reject a case-only sibling collision before creating per-game storage."""
    key = str(game_id or "").strip()
    root = Path(storage_root).expanduser().resolve(strict=False)
    if not root.is_dir():
        return
    for child in root.iterdir():
        if child.name.casefold() == key.casefold() and child.name != key:
            raise ValueError("ouisync_repository_path_collision")


def game_repository_path(
    library_path: str | Path,
    game_id: str,
    repository_root: str | Path = "",
) -> Path:
    """Return the stable per-game Ouisync database location."""
    game_key = str(game_id or "").strip()
    if (
        not game_key
        or game_key in {".", ".."}
        or "/" in game_key
        or "\\" in game_key
        or ":" in game_key
    ):
        raise ValueError("ouisync_repository_path_unsafe")
    base = (
        Path(repository_root).expanduser()
        if str(repository_root or "").strip()
        else Path(library_path).expanduser()
    )
    base = base.resolve(strict=False)
    validate_repository_id_not_case_colliding(base, game_key)
    return base / game_key / ".ouisync" / game_key


def _safe_entry_name(value: str) -> str:
    normalized = str(value).replace("\\", "/")
    path = PurePosixPath(normalized)
    windows_path = PureWindowsPath(str(value))
    if (
        not value
        or path.is_absolute()
        or windows_path.is_absolute()
        or bool(windows_path.drive)
        or not path.parts
        or any(part in {"", ".", ".."} for part in path.parts)
        or any(":" in part for part in path.parts)
        or any(part.startswith(".llng-") for part in path.parts)
        or any(
            part.endswith(".ouisyncdb")
            or part.endswith(".ouisyncdb-wal")
            or part.endswith(".ouisyncdb-shm")
            for part in path.parts
        )
    ):
        raise ValueError("ouisync_repository_entry_unsafe")
    return path.as_posix()


async def _find_repository(session: Any, repository_path: Path) -> Any | None:
    expected = repository_path.resolve(strict=False)
    database = Path(f"{repository_path}.ouisyncdb").resolve(strict=False)
    for repository in (await session.list_repositories()).values():
        actual = Path(await repository.get_path()).resolve(strict=False)
        if actual in {expected, database}:
            return repository
    if database.is_file():
        return await session.open_repository(path=str(repository_path))
    return None


async def ensure_repository_synced(
    *,
    session: Any,
    access: Any,
    repository_path: Path,
    cancelled: threading.Event | None = None,
    progress: Callable[[str, int, int], None] | None = None,
    offline: bool = False,
) -> Any:
    """Open or join a read-only repository and wait until its complete snapshot is local.

    ``offline`` leaves the sync of a complete replica switched off (paused while playing).
    """
    token = str(getattr(access, "read_token", "") or "").strip()
    if not token:
        raise ValueError("ouisync_repository_token_missing")
    repository_path = Path(repository_path).expanduser().resolve(strict=False)
    repository_path.parent.mkdir(parents=True, exist_ok=True)
    public = getattr(access, "repository_namespace", "repository") == "repository"

    async def create() -> Any:
        return await session.create_repository(
            path=str(repository_path),
            token=token,
            sync_enabled=True,
            dht_enabled=public,
            pex_enabled=True,
        )

    repository = await _find_repository(session, repository_path)
    if repository is None:
        repository = await create()

    expected_hash = str(getattr(access, "expected_info_hash", "") or "").lower()
    actual_hash = str(await repository.get_info_hash()).lower()
    if not expected_hash or actual_hash != expected_hash:
        # A writable repository at this path is this device's own seed (for example
        # a LAN server's lan-repository found after switching to client mode); never
        # pause it because a different capability resolved to the same location.
        if int(await repository.get_access_mode()) != 2:
            await repository.set_sync_enabled(enabled=False)
        raise ValueError("ouisync_repository_info_hash_mismatch")
    if not await repository.is_sync_enabled():
        complete = False
        if offline:
            have = await repository.get_sync_progress()
            complete = bool(have.total) and int(have.value or 0) >= int(have.total)
        if not complete:
            await repository.set_sync_enabled(enabled=True)
    if not public and await repository.is_dht_enabled():
        # Private LAN repositories are found through paired peers only.
        await repository.set_dht_enabled(enabled=False)

    peer_addrs = getattr(access, "peer_addrs", ())
    if isinstance(peer_addrs, (list, tuple)) and peer_addrs:
        await session.add_user_provided_peers(addrs=list(peer_addrs))

    logger = logging.getLogger(__name__)

    async def nudge(attempt: int) -> None:
        await nudge_repository(
            session,
            repository,
            peer_addrs=tuple(peer_addrs) if isinstance(peer_addrs, (list, tuple)) else (),
            relink=attempt >= 1,
            logger=logger,
            cancelled=cancelled,
        )

    async def recreate() -> Any:
        nonlocal repository
        # Only a plain replica is disposable: never this device's own seed, and
        # not one the user just paused.
        if int(await repository.get_access_mode()) == 2:
            return None
        if not await repository.is_sync_enabled():
            return None
        if cancelled is not None and cancelled.is_set():
            raise asyncio.CancelledError
        await repository.delete()
        repository = await create()
        if cancelled is not None and cancelled.is_set():
            # Stopped meanwhile: the pause did not find a repository to switch off.
            await repository.set_sync_enabled(enabled=False)
            raise asyncio.CancelledError
        return repository

    _entries, sync_progress = await wait_until_repository_complete(
        repository,
        cancelled=cancelled,
        progress=progress,
        logger=logger,
        nudge=nudge,
        recreate=recreate,
    )
    if progress is not None:
        progress(
            "ready",
            max(0, int(sync_progress.value or 0)),
            max(0, int(sync_progress.total or 0)),
        )
    return repository


def plain_path(path: str | os.PathLike[str]) -> Path:
    """Absolute path without following links.

    Windows turns the Ouisync mount root into a junction to a volume when it mounts
    (LLNG-446). Resolving would name the volume instead of the folder, and differently
    before and after the mount.
    """
    return Path(os.path.abspath(Path(path).expanduser()))


def is_inside_mount_root(mount_path: str | os.PathLike[str], mount_root: Path) -> bool:
    """Whether a mount point reported by Ouisync lies beneath the mount root."""
    path, root = plain_path(mount_path), plain_path(mount_root)
    if Path(os.path.normcase(path)).is_relative_to(os.path.normcase(root)):
        return True
    # Ouisync may report the real location; compare both as they are now.
    return path.resolve(strict=False).is_relative_to(root.resolve(strict=False))


async def run_with_repository_mount(
    *,
    session: Any,
    access: Any,
    repository_path: Path,
    mount_root: Path,
    action: Callable[[Path], Any],
    cancelled: threading.Event | None = None,
    progress: Callable[[str, int, int], None] | None = None,
    offline: bool = False,
) -> Any:
    """Run one operation against a mounted repository and always unmount afterward."""
    repository = await ensure_repository_synced(
        session=session,
        access=access,
        repository_path=repository_path,
        cancelled=cancelled,
        progress=progress,
        offline=offline,
    )
    mount_root = plain_path(mount_root)
    mount_root.mkdir(parents=True, exist_ok=True)
    await session.set_mount_root(path=str(mount_root))
    mount_path = plain_path(await repository.mount())
    if not is_inside_mount_root(mount_path, mount_root):
        await repository.unmount()
        raise ValueError("ouisync_mount_path_unsafe")
    try:
        if cancelled is not None and cancelled.is_set():
            raise asyncio.CancelledError
        action_task = asyncio.create_task(asyncio.to_thread(action, mount_path))
        try:
            return await asyncio.shield(action_task)
        except asyncio.CancelledError:
            # A worker thread cannot be stopped safely while it may still read the mount.
            await action_task
            raise
    finally:
        await repository.unmount()


def _metadata_archive_name(source: Path) -> str:
    metadata = source / "metadata.json"
    try:
        payload = json.loads(metadata.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return ""
    distribution = payload.get("distribution") if isinstance(payload, dict) else None
    archive_data = (
        distribution.get("archive") if isinstance(distribution, dict) else None
    )
    archive = (
        archive_data.get("file") or archive_data.get("path")
        if isinstance(archive_data, dict)
        else ""
    )
    if not isinstance(archive, str) or not archive.strip():
        return ""
    return _safe_entry_name(archive)


def _metadata_launch_names(source: Path) -> set[str]:
    try:
        payload = json.loads((source / "metadata.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return set()
    game_start = payload.get("game_start") if isinstance(payload, dict) else None
    filename = game_start.get("file") if isinstance(game_start, dict) else ""
    if not isinstance(filename, str) or not filename.strip():
        return set()
    try:
        return {_safe_entry_name(filename)}
    except ValueError:
        return set()


def _metadata_media_names(source: Path) -> set[str]:
    try:
        payload = json.loads((source / "metadata.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return set()
    if not isinstance(payload, dict):
        return set()
    media = payload.get("media") if isinstance(payload.get("media"), dict) else {}
    values = (
        payload.get("image")
        or payload.get("image_path")
        or media.get("image")
        or media.get("image_path")
        or media.get("image_url"),
        payload.get("video")
        or payload.get("video_path")
        or media.get("video")
        or media.get("video_path")
        or media.get("video_url"),
    )
    names = set()
    for value in values:
        if not isinstance(value, str) or not value.strip():
            continue
        try:
            names.add(_safe_entry_name(value))
        except ValueError:
            continue
    return names


def copy_repository_assets(
    source_root: Path,
    game_directory: Path,
    *,
    game_id: str,
    editable_files: tuple[str, ...] = (),
) -> list[str]:
    """Copy non-archive payload files needed after the temporary mount closes."""
    # Not resolved: a live Dokan mount cannot be resolved strictly on Windows (LLNG-461).
    source_root = plain_path(source_root)
    if not source_root.is_dir():
        raise FileNotFoundError("ouisync_repository_mount_failed")
    game_directory = Path(game_directory).resolve(strict=False)
    content_directory = game_directory / ".ouisync"
    stage = game_directory / f".llng-ouisync-stage-{uuid.uuid4().hex}"
    try:
        metadata = json.loads(
            (source_root / "metadata.json").read_text(encoding="utf-8")
        )
    except (OSError, UnicodeError, json.JSONDecodeError):
        metadata = {}
    metadata_game_id = metadata.get("game_id") if isinstance(metadata, dict) else ""
    if metadata_game_id and str(metadata_game_id).casefold() != str(game_id).casefold():
        raise ValueError("ouisync_repository_game_id_mismatch")
    archive_name = _metadata_archive_name(source_root)
    launch_names = _metadata_launch_names(source_root)
    needed_names = {"metadata.json", *_metadata_media_names(source_root), *launch_names}
    for name in editable_files:
        needed_names.add(_safe_entry_name(name))
    for name in (
        "game_start.cmd",
        "game_start.sh",
        "server_start.cmd",
        "server_start.sh",
    ):
        if (source_root / name).is_file():
            needed_names.add(name)
    copied: list[str] = []
    stage.mkdir(parents=True)
    try:
        for relative in sorted(needed_names):
            safe = _safe_entry_name(relative)
            source = source_root.joinpath(*PurePosixPath(safe).parts)
            parent = source.parent
            while parent.is_relative_to(source_root):
                if parent.is_symlink():
                    raise ValueError("ouisync_repository_entry_unsafe")
                parent = parent.parent
            if safe == archive_name or not source.exists():
                continue
            if source.is_symlink() or not source.is_file():
                raise ValueError("ouisync_repository_entry_unsafe")
            staged = stage.joinpath(*PurePosixPath(safe).parts)
            staged.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, staged)
            copied.append(safe)

        content_directory.mkdir(parents=True, exist_ok=True)
        for relative in copied:
            staged = stage.joinpath(*PurePosixPath(relative).parts)
            target = content_directory.joinpath(*PurePosixPath(relative).parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(staged, target)

        manifest_path = content_directory / _ASSET_MANIFEST_NAME
        temporary_name = ""
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=content_directory,
                prefix=".llng-ouisync-assets-",
                delete=False,
            ) as stream:
                temporary_name = stream.name
                json.dump(copied, stream, ensure_ascii=False, separators=(",", ":"))
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_name, manifest_path)
        finally:
            if temporary_name:
                Path(temporary_name).unlink(missing_ok=True)

        for relative in editable_files:
            safe = _safe_entry_name(relative)
            source = source_root.joinpath(*PurePosixPath(safe).parts)
            if not source.is_file() or source.is_symlink():
                continue
            target = game_directory.joinpath(*PurePosixPath(safe).parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
            shutil.copy2(source, temporary)
            os.replace(temporary, target)

        # Legacy launch scripts are required after the repository is unmounted.
        for name in (
            "game_start.cmd",
            "game_start.sh",
            "server_start.cmd",
            "server_start.sh",
        ):
            source = source_root / name
            if source.is_file() and not source.is_symlink():
                launch_names.add(name)
        for relative in launch_names:
            source = source_root.joinpath(*PurePosixPath(relative).parts)
            if not source.is_file() or source.is_symlink():
                continue
            target = game_directory.joinpath(*PurePosixPath(relative).parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
            shutil.copy2(source, temporary)
            os.replace(temporary, target)
        return copied
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def remove_repository_assets(game_directory: Path) -> None:
    """Remove only files LLNG copied from the repository, preserving user edits."""
    content = Path(game_directory) / ".ouisync"
    manifest = content / _ASSET_MANIFEST_NAME
    try:
        names = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        names = []
    if not isinstance(names, list):
        names = []
    for name in names:
        try:
            safe = _safe_entry_name(name)
        except (TypeError, ValueError):
            continue
        target = content.joinpath(*PurePosixPath(safe).parts)
        try:
            target.resolve(strict=False).relative_to(content.resolve(strict=False))
        except (OSError, ValueError):
            continue
        if target.is_file() and not target.is_symlink():
            target.unlink(missing_ok=True)
    manifest.unlink(missing_ok=True)
    for directory, _, _ in os.walk(content, topdown=False):
        path = Path(directory)
        if path == content:
            continue
        try:
            path.rmdir()
        except OSError:
            pass
    try:
        content.rmdir()
    except OSError:
        pass
