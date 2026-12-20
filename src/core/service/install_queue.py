"""Who installs next (LLNG-493).

Only one archive is extracted at a time. :class:`InstallSlot` is that one place, handed
out in the order it was asked for. :class:`InstallQueue` remembers since when downloaded
games wait for the automatic installation.
"""

from __future__ import annotations

import threading


class InstallSlot:
    """A lock that serves its callers in order and says who is still waiting."""

    def __init__(self) -> None:
        self._condition = threading.Condition()
        self._waiting: list[tuple[int, str]] = []
        self._busy = False
        self._ticket = 0

    def acquire(self, game_id: str = "", blocking: bool = True) -> bool:
        with self._condition:
            if not self._busy and not self._waiting:
                self._busy = True
                return True
            if not blocking:
                return False
            self._ticket += 1
            entry = (self._ticket, game_id)
            self._waiting.append(entry)
            while self._busy or self._waiting[0] != entry:
                self._condition.wait()
            self._waiting.pop(0)
            self._busy = True
            return True

    def release(self) -> None:
        with self._condition:
            self._busy = False
            self._condition.notify_all()

    def waiting(self) -> list[str]:
        with self._condition:
            return [game_id for _ticket, game_id in self._waiting]


class InstallQueue:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._ready: dict[str, None] = {}  # casefolded ids, oldest first

    def note(self, game_id: str, waiting: bool) -> None:
        """Keep the place of a game that waits; drop one that no longer does."""
        key = game_id.casefold()
        with self._lock:
            if waiting:
                self._ready.setdefault(key)
            else:
                self._ready.pop(key, None)

    def order(self, game_id: str) -> int:
        with self._lock:
            keys = list(self._ready)
        key = game_id.casefold()
        return keys.index(key) if key in keys else len(keys)

    def position(self, game_id: str, slot_waiting: list[str]) -> int | None:
        """1 is next. Installations already asked for come before the automatic ones."""
        first = [item.casefold() for item in slot_waiting]
        with self._lock:
            line = first + [key for key in self._ready if key not in first]
        key = game_id.casefold()
        return line.index(key) + 1 if key in line else None
