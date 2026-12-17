"""Stop the sync services while a game runs and start them again afterwards (LLNG-450)."""

from __future__ import annotations

import logging
import time
from typing import Callable

# The game must be gone this long: launchers and patchers start and end processes in between.
RESUME_AFTER_SECONDS = 30.0
SCAN_SECONDS = 5.0


class PlayPause:
    """``pause`` returns whether it stopped something; ``resume`` undoes exactly that.

    ``maintain`` runs on every scan while paused, for work that had to wait.
    """

    def __init__(
        self,
        *,
        enabled: Callable[[], bool],
        running_game: Callable[[], str],
        pause: Callable[[], bool],
        resume: Callable[[], None],
        maintain: Callable[[], None] = lambda: None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._enabled, self._running_game, self._maintain = enabled, running_game, maintain
        self._pause, self._resume, self._clock = pause, resume, clock
        self.paused = False
        self._overridden = False
        self._last_seen = 0.0
        self._next_scan = 0.0

    def tick(self) -> None:
        if not self._enabled():
            self._resume_if_paused()
            self._overridden = False
            return
        now = self._clock()
        if now < self._next_scan:
            return
        self._next_scan = now + SCAN_SECONDS
        if self._running_game():
            self._last_seen = now
            if not self.paused and not self._overridden:
                self.paused = bool(self._pause())
                if self.paused:
                    logging.getLogger(__name__).info("sync_paused_while_playing")
        elif now - self._last_seen >= RESUME_AFTER_SECONDS:
            self._overridden = False
            self._resume_if_paused()
        if self.paused:
            self._maintain()

    def user_override(self) -> None:
        """The user started or stopped syncing by hand: leave it that way for this game."""
        self.paused = False
        self._overridden = True

    def _resume_if_paused(self) -> None:
        if not self.paused:
            return
        self.paused = False
        logging.getLogger(__name__).info("sync_resumed_after_playing")
        self._resume()
