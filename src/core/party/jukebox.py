"""LAN party jukebox: song requests, voting and a playback queue (LLNG-351).

The server keeps the queue; the music is played by the browser window of one
chosen device, which reports back when a song has ended. That can be the server
machine or, for example with LLNG Headless (LLNG-510), another computer that
fetches the song from the server and plays it (streaming mode, LLNG-520).
"""

from __future__ import annotations

import os
import random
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
        shared_files: Callable[[], list[tuple[str, str]]] = lambda: [],
        choose: Callable[[list], tuple] = random.choice,
    ) -> None:
        self._service = service
        self._shared_name = shared_name
        self._clock = clock
        self._lock = threading.Lock()
        self._queue: list[dict] = []
        self._current: dict | None = None
        self._history: list[str] = []
        # Endless random mode (LLNG-614): with nothing requested, any stored audio file is played.
        self._shared_files = shared_files
        self._choose = choose
        self._random = False
        self._played: list[str] = []  # file ids, so random songs do not repeat soon
        self._volume = DEFAULT_VOLUME
        self._paused = False
        # The device that plays (a client id); empty: nobody, the first device to press "Play on this device" is.
        self._player = ""
        # Beamer screens (LLNG-597) can play too, without being party members.
        self.displays = None
        for name, handler, manager_only in (
            ("jukebox.state", self._state, False),
            ("jukebox.add", self._add, False),
            ("jukebox.vote", self._vote, False),
            ("jukebox.remove", self._remove, False),
            ("jukebox.next", self._next, False),
            ("jukebox.pause", self._pause, True),
            ("jukebox.volume", self._set_volume, True),
            ("jukebox.set_player", self._set_player, False),
            ("jukebox.random", self._set_random, True),
        ):
            service.register_action(name, handler, manager_only=manager_only)
        # Everyone sees at once when the playing device leaves or comes back, or is removed.
        service.add_offline_listener(self._player_presence_changed)
        service.add_revoke_listener(self._player_removed)

    def _player_presence_changed(self, client_id: str) -> None:
        with self._lock:
            concerned = client_id == self._player
        if concerned:
            self._changed()

    def _player_removed(self, client_id: str) -> None:
        with self._lock:
            concerned = client_id == self._player
            if concerned:
                self._player = ""
        if concerned:
            self._changed()

    @property
    def player(self) -> str:
        with self._lock:
            return self._player

    def display_changed(self, handle: str) -> None:
        self._player_presence_changed(handle)
        # Managers see the screen appear in (or leave) the device list.
        if handle != self.player:
            self._changed()

    def display_ended(self, handle: str, after: str) -> dict:
        """The chosen screen reports that a song is over (or that it waits for the first one)."""
        if handle != self.player:
            return {"ok": False, "message": "party_jukebox_player_invalid"}
        return self._next(None, {"after": after})

    def _resolve_player(self, client_id: str) -> PartyClient | None:
        screen = self.displays.resolve(client_id) if self.displays else None
        return screen or self._service.resolve(client_id)

    def _player_online(self, client_id: str) -> bool:
        return bool(self.displays and self.displays.is_online(client_id)) or self._service.is_online(client_id)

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
            "random": song.get("random", False),
        }

    def _player_view_locked(self, client: PartyClient) -> dict:
        player = self._player
        person = self._resolve_player(player) if player else None
        return {
            "player_id": player,
            "player_name": person.nickname if person is not None else "",
            "player_online": bool(player) and self._player_online(player),
            "player_is_me": bool(player) and player == client.client_id,
            "headless": self._service.headless,
        }

    def _state(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            return {
                **self._player_view_locked(client),
                "me": client.client_id,
                "ok": True,
                "message": "ok",
                "queue": [self._view(song, client) for song in self._ordered_locked()],
                "current": self._view(self._current, client) if self._current else None,
                "history": list(reversed(self._history)),
                "volume": self._volume,
                "paused": self._paused,
                "random": self._random,
                # Only true with something to pick, or a player would ask for a next song forever.
                "random_ready": self._random and bool(self._audio()),
                "can_manage": self._service.is_manager(client),
                "displays": self.displays.listing() if self.displays and self._service.is_manager(client) else [],
            }

    def _add(self, client: PartyClient, payload: dict) -> dict:
        # Only songs that are there can be requested: an audio file of the file storage (LLNG-598).
        file_id = payload.get("file_id")
        if not isinstance(file_id, str) or not file_id:
            return {"ok": False, "message": "party_jukebox_file_required"}
        name = self._shared_name(file_id)
        if name is None:
            return {"ok": False, "message": "party_jukebox_file_unknown"}
        stem, suffix = os.path.splitext(name)
        if suffix.lower() not in AUDIO_SUFFIXES:
            return {"ok": False, "message": "party_jukebox_not_audio"}
        title = _title(stem[:TITLE_MAX_LENGTH] or name[:TITLE_MAX_LENGTH])
        with self._lock:
            # A song that only plays by chance may still be requested.
            known = self._queue + ([self._current] if self._current and not self._current.get("random") else [])
            if any(s["file_id"] == file_id or s["title"].casefold() == title.casefold() for s in known):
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

    def _next(self, client: PartyClient | None, payload: dict) -> dict:
        """Start the next song. ``after`` names the song that ended, so a late or
        repeated report does not skip a second one.

        Besides managers, the playing device may report that (``after``), but not skip at will.
        ``client`` is None for a big screen, which was checked by display_ended."""
        manager = client is None or self._service.is_manager(client)
        with self._lock:
            after = payload.get("after")
            if not manager and (client.client_id != self._player or not isinstance(after, str)):
                return {"ok": False, "message": "party_manager_required"}
            if after is not None and after != (self._current["id"] if self._current else ""):
                return {"ok": True, "message": "ok"}
            if self._current is not None:
                self._history = [*self._history, self._current["title"]][-HISTORY:]
            ordered = self._ordered_locked()
            self._current = ordered[0] if ordered else None
            if self._current is not None:
                self._queue.remove(self._current)
            elif self._random:
                self._current = self._random_song_locked()
            if self._current is not None:
                self._played = [*self._played, self._current["file_id"]][-HISTORY:]
            self._paused = False
        self._changed()
        return {"ok": True, "message": "ok"}

    def _audio(self) -> list[tuple[str, str]]:
        return [(file_id, name) for file_id, name in self._shared_files()
                if os.path.splitext(name)[1].lower() in AUDIO_SUFFIXES]

    def _random_song_locked(self) -> dict | None:
        files = self._audio()
        # Leave out what was just played, but never so much that nothing is left.
        recent = set(self._played[-min(HISTORY, len(files) - 1):]) if len(files) > 1 else set()
        fresh = [item for item in files if item[0] not in recent] or files
        if not fresh:
            return None
        file_id, name = self._choose(fresh)
        stem = os.path.splitext(name)[0]
        try:
            title = _title(stem[:TITLE_MAX_LENGTH] or name[:TITLE_MAX_LENGTH])
        except ValueError:
            title = "♪"
        return {"id": secrets.token_hex(8), "title": title, "file_id": file_id, "requester": "",
                "requester_id": "", "votes": set(), "order": (self._clock(), 0), "random": True}

    def _set_random(self, _client: PartyClient, payload: dict) -> dict:
        enabled = payload.get("enabled")
        if not isinstance(enabled, bool):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            self._random = enabled
        self._changed()
        return {"ok": True, "message": "ok"}

    def _set_player(self, client: PartyClient, payload: dict) -> dict:
        """Choose the device that plays. A manager may name any online device; anyone may take the job for
        their own device while nobody is playing (or the player is gone), or give it up again."""
        target = payload.get("client_id")
        if not isinstance(target, str):
            return {"ok": False, "message": "party_action_invalid"}
        manager = self._service.is_manager(client)
        with self._lock:
            current = self._player
            if target:
                person = self._resolve_player(target)
                is_server_machine = target == self._service.admin().client_id
                if person is None or (is_server_machine and self._service.headless):
                    return {"ok": False, "message": "party_jukebox_player_invalid"}
                if not self._player_online(target):
                    return {"ok": False, "message": "party_jukebox_player_offline"}
                free = not current or not self._player_online(current) or current == client.client_id
                if not manager and not (target == client.client_id and free):
                    return {"ok": False, "message": "party_manager_required"}
            elif not manager and current != client.client_id:
                return {"ok": False, "message": "party_manager_required"}
            self._player = target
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
