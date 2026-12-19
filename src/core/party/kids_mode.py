"""Kids mode on this device (LLNG-475), kept in ``.is-kids-mode``.

The party server says whether this device is a child's and which games it may
see. The answer is written to a file so that it also holds without the server.
Deleting that file by hand is the intended way out; this is a hurdle for
children, not a security boundary.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import time
from pathlib import Path

FILE_NAME = ".is-kids-mode"
MAX_GAMES = 2000
MAX_GAME_ID_LENGTH = 128


def clean_game_ids(value: object) -> list[str] | None:
    """Return the sorted, lower-cased ids of ``value``, or None if it is not a list of ids."""
    if not isinstance(value, list) or len(value) > MAX_GAMES:
        return None
    result: set[str] = set()
    for item in value:
        if not isinstance(item, str):
            return None
        game_id = item.strip().lower()
        if not game_id or len(game_id) > MAX_GAME_ID_LENGTH:
            return None
        result.add(game_id)
    return sorted(result)


class KidsMode:
    def __init__(self, state_dir: Path, *, clock=time.time) -> None:
        self._path = Path(state_dir) / FILE_NAME
        self._clock = clock
        self._lock = threading.RLock()
        self._stamp: tuple | None = None
        self._record: tuple[str, frozenset[str]] | None = None

    def _read_locked(self) -> tuple[str, frozenset[str]] | None:
        """(server id, allowed games), or None when kids mode is off."""
        try:
            info = self._path.stat()
        except FileNotFoundError:
            self._stamp, self._record = None, None
            return None
        except OSError:
            # Unreadable is not the same as gone: stay restricted.
            return self._record or ("", frozenset())
        stamp = (info.st_mtime_ns, info.st_size, info.st_ino)
        if stamp != self._stamp:
            server_id, games = "", frozenset()
            try:
                data = json.loads(self._path.read_text(encoding="utf-8"))
                server_id = str(data["server_id"])
                games = frozenset(clean_game_ids(data["allowed_games"]) or [])
            except (OSError, UnicodeError, ValueError, KeyError, TypeError):
                # A damaged file restricts everything instead of nothing.
                logging.getLogger(__name__).warning("kids_mode_file_invalid")
            self._stamp, self._record = stamp, (server_id, games)
        return self._record

    def status(self) -> dict:
        with self._lock:
            record = self._read_locked()
        return {"active": record is not None, "games": sorted(record[1]) if record else []}

    def allowed(self) -> frozenset[str] | None:
        """The ids this device may see, or None when it is not restricted."""
        with self._lock:
            record = self._read_locked()
        return record[1] if record else None

    def allows(self, game_id: str) -> bool:
        allowed = self.allowed()
        return allowed is None or str(game_id or "").strip().lower() in allowed

    def apply(self, server_id: str, is_child: bool, games: object) -> bool:
        """Take over a server's answer; True when the state of this device changed.

        Only the server that started kids mode can change or end it, so pairing
        with another one does not lift it.
        """
        if not server_id:
            return False
        with self._lock:
            record = self._read_locked()
            if record is not None and record[0] not in {server_id, ""}:
                return False
            if not is_child:
                if record is None or record[0] != server_id:
                    return False
                self._path.unlink(missing_ok=True)
                self._read_locked()
                return True
            allowed = clean_game_ids(games)
            if allowed is None:
                return False
            if record == (server_id, frozenset(allowed)):
                return False
            self._write_locked(
                {"version": 1, "server_id": server_id, "allowed_games": allowed, "updated_at": int(self._clock())}
            )
            return True

    def _write_locked(self, data: dict) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".kids-", dir=self._path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(name, self._path)
        finally:
            Path(name).unlink(missing_ok=True)
        self._stamp = None
