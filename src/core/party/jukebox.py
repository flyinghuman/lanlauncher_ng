"""LAN party jukebox: song requests, voting and a playback queue (LLNG-351).

The server keeps the queue; the music is played by the browser window on the
server machine, which reports back when a song has ended.
"""

from __future__ import annotations

import os
import secrets
import threading
import time
import unicodedata
from typing import Callable

from src.core.party.identity import PartyClient
from src.core.party.service import PartyService

AUDIO_SUFFIXES = frozenset({".mp3", ".ogg", ".oga", ".opus", ".m4a", ".aac", ".flac", ".wav"})
TITLE_MAX_LENGTH = 120
MAX_QUEUE = 100
MAX_PER_CLIENT = 5
HISTORY = 20
DEFAULT_VOLUME = 70


def _title(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("party_jukebox_title_invalid")
    text = unicodedata.normalize("NFC", " ".join(value.split()))
    if not 1 <= len(text) <= TITLE_MAX_LENGTH or any(unicodedata.category(c) in {"Cc", "Cf", "Cs", "Co", "Cn"} for c in text):
        raise ValueError("party_jukebox_title_invalid")
    return text


class PartyJukebox:
    """The queue lives in memory: it describes tonight, not history worth keeping."""

    def __init__(
        self,
        service: PartyService,
        *,
        shared_name: Callable[[str], str | None] = lambda _file_id: None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._service = service
        self._shared_name = shared_name
        self._clock = clock
        self._lock = threading.Lock()
        self._queue: list[dict] = []
        self._current: dict | None = None
        self._history: list[str] = []
        self._volume = DEFAULT_VOLUME
        self._paused = False
        for name, handler, manager_only in (
            ("jukebox.state", self._state, False),
            ("jukebox.add", self._add, False),
            ("jukebox.vote", self._vote, False),
            ("jukebox.remove", self._remove, False),
            ("jukebox.next", self._next, True),
            ("jukebox.pause", self._pause, True),
            ("jukebox.volume", self._set_volume, True),
        ):
            service.register_action(name, handler, manager_only=manager_only)

    def _changed(self) -> None:
        self._service.bus.publish("jukebox.changed", {})

    def _ordered_locked(self) -> list[dict]:
        # Most votes first; among equals the older request.
        return sorted(self._queue, key=lambda song: (-len(song["votes"]), song["order"]))

    def _view(self, song: dict, client: PartyClient) -> dict:
        return {
            "id": song["id"],
            "title": song["title"],
            "file_id": song["file_id"],
            "requester": song["requester"],
            "votes": len(song["votes"]),
            "voted": client.client_id in song["votes"],
            "mine": song["requester_id"] == client.client_id,
        }

    def _state(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            return {
                "ok": True,
                "message": "ok",
                "queue": [self._view(song, client) for song in self._ordered_locked()],
                "current": self._view(self._current, client) if self._current else None,
                "history": list(reversed(self._history)),
                "volume": self._volume,
                "paused": self._paused,
                "can_manage": self._service.is_manager(client),
            }

    def _add(self, client: PartyClient, payload: dict) -> dict:
        file_id = payload.get("file_id") or ""
        if not isinstance(file_id, str):
            return {"ok": False, "message": "party_action_invalid"}
        if file_id:
            name = self._shared_name(file_id)
            if name is None:
                return {"ok": False, "message": "party_jukebox_file_unknown"}
            stem, suffix = os.path.splitext(name)
            if suffix.lower() not in AUDIO_SUFFIXES:
                return {"ok": False, "message": "party_jukebox_not_audio"}
            title = _title(stem[:TITLE_MAX_LENGTH] or name[:TITLE_MAX_LENGTH])
        else:
            title = _title(payload.get("title"))
        with self._lock:
            known = self._queue + ([self._current] if self._current else [])
            if any((file_id and s["file_id"] == file_id) or s["title"].casefold() == title.casefold() for s in known):
                return {"ok": False, "message": "party_jukebox_duplicate"}
            mine = sum(1 for song in self._queue if song["requester_id"] == client.client_id)
            if not self._service.is_manager(client) and mine >= MAX_PER_CLIENT:
                return {"ok": False, "message": "party_jukebox_limit_reached"}
            if len(self._queue) >= MAX_QUEUE:
                return {"ok": False, "message": "party_jukebox_full"}
            self._queue.append(
                {
                    "id": secrets.token_hex(8),
                    "title": title,
                    "file_id": file_id,
                    "requester": client.nickname,
                    "requester_id": client.client_id,
                    "votes": {client.client_id},
                    "order": (self._clock(), len(self._queue)),
                }
            )
        self._changed()
        return {"ok": True, "message": "ok"}

    def _find_locked(self, payload: dict) -> dict:
        song = next((item for item in self._queue if item["id"] == payload.get("id")), None)
        if song is None:
            raise ValueError("party_jukebox_song_unknown")
        return song

    def _vote(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            self._find_locked(payload)["votes"] ^= {client.client_id}
        self._changed()
        return {"ok": True, "message": "ok"}

    def _remove(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            song = self._find_locked(payload)
            if song["requester_id"] != client.client_id and not self._service.is_manager(client):
                return {"ok": False, "message": "party_manager_required"}
            self._queue.remove(song)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _next(self, _client: PartyClient, payload: dict) -> dict:
        """Start the next song. ``after`` names the song that ended, so a late or
        repeated report does not skip a second one."""
        with self._lock:
            after = payload.get("after")
            if after is not None and after != (self._current["id"] if self._current else ""):
                return {"ok": True, "message": "ok"}
            if self._current is not None:
                self._history = [*self._history, self._current["title"]][-HISTORY:]
            ordered = self._ordered_locked()
            self._current = ordered[0] if ordered else None
            if self._current is not None:
                self._queue.remove(self._current)
            self._paused = False
        self._changed()
        return {"ok": True, "message": "ok"}

    def _pause(self, _client: PartyClient, payload: dict) -> dict:
        paused = payload.get("paused")
        if not isinstance(paused, bool):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            self._paused = paused
        self._changed()
        return {"ok": True, "message": "ok"}

    def _set_volume(self, _client: PartyClient, payload: dict) -> dict:
        volume = payload.get("volume")
        if type(volume) is not int or not 0 <= volume <= 100:
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            self._volume = volume
        self._changed()
        return {"ok": True, "message": "ok"}
