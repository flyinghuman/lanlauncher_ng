"""Who plays what (LLNG-344): detect the running game and share it in the lobby."""

from __future__ import annotations

import ipaddress
import threading
import time
from pathlib import PurePath, PurePosixPath, PureWindowsPath
from typing import Callable, Iterable

from src.core.party.identity import PartyClient
from src.core.party.service import PartyService

GAME_ID_MAX_LENGTH = 128
TITLE_MAX_LENGTH = 120
# Sync-provider data below a game folder is not the game itself.
_IGNORED_GAME_SUBFOLDERS = {".iroh", ".ouisync", "ouisyncmount"}


def _pure_path(value: str) -> PurePath:
    if len(value) > 2 and value[1] == ":" or value.startswith("\\\\"):
        return PureWindowsPath(value)
    return PurePosixPath(value)


def detect_running_game(
    process_paths: Iterable[str],
    library_root: str,
    is_known_game: Callable[[str], bool],
    *,
    preferred: str = "",
) -> str:
    """Return the game ID whose folder contains a running process, or ``""``.

    Paths are compared case-insensitively on Windows. If several games run,
    the one LLNG started last (``preferred``) wins, otherwise the first by name.
    """
    root = _pure_path(str(library_root or ""))
    if not str(library_root or "").strip() or not root.is_absolute():
        return ""
    windows = isinstance(root, PureWindowsPath)
    root_parts = [part.casefold() if windows else part for part in root.parts]
    found: set[str] = set()
    for raw in process_paths:
        path = _pure_path(str(raw or ""))
        if isinstance(path, PureWindowsPath) != windows:
            continue
        parts = list(path.parts)
        compare = [part.casefold() if windows else part for part in parts]
        if len(parts) <= len(root_parts) or compare[: len(root_parts)] != root_parts:
            continue
        rest = parts[len(root_parts) :]
        if len(rest) > 1 and rest[1].casefold() in _IGNORED_GAME_SUBFOLDERS:
            continue
        found.add(rest[0])
    known = sorted(game_id for game_id in found if is_known_game(game_id))
    if preferred and any(game_id.casefold() == preferred.casefold() for game_id in known):
        return next(game_id for game_id in known if game_id.casefold() == preferred.casefold())
    return known[0] if known else ""


class PartyActivity:
    """Server-side registry of what each online participant is playing."""

    def __init__(self, service: PartyService, *, clock: Callable[[], float] = time.time) -> None:
        self._service = service
        self._clock = clock
        self._lock = threading.Lock()
        self._activity: dict[str, dict] = {}
        # Running minigames (LLNG-379) and clients who do not want to be shown.
        self._minigames: dict[str, dict] = {}
        self._hidden: set[str] = set()
        service.register_action("activity.set", self._set)
        service.add_presence_extension(self._presence)
        service.add_offline_listener(self._offline)

    def _set(self, client: PartyClient, payload: dict) -> dict:
        game_id = payload.get("game_id", "")
        title = payload.get("title", "")
        if not isinstance(game_id, str) or not isinstance(title, str):
            return {"ok": False, "message": "party_action_invalid"}
        game_id = game_id.strip()
        title = " ".join(title.split())[:TITLE_MAX_LENGTH] or game_id
        if len(game_id) > GAME_ID_MAX_LENGTH or any(char in game_id for char in "/\\:") or game_id in {".", ".."}:
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            before = self._effective_locked(client.client_id)
            if payload.get("hidden") is True:
                self._hidden.add(client.client_id)
            else:
                self._hidden.discard(client.client_id)
            previous = self._activity.get(client.client_id, {})
            if not game_id:
                self._activity.pop(client.client_id, None)
                activity: dict = {}
            else:
                since = previous.get("since") if previous.get("game_id") == game_id else None
                activity = {
                    "game_id": game_id,
                    "title": title,
                    "since": since or int(self._clock() * 1000),
                    # Clients connect to the server, so the server's view of their
                    # address is the one other LAN members can reach.
                    "address": self._service.address_of(client.client_id),
                }
                self._activity[client.client_id] = activity
        self._publish_change(client.client_id, before)
        return {"ok": True, "message": "ok", "activity": activity}

    def set_minigame(self, client_id: str, title: str) -> None:
        """Show (or with an empty title, stop showing) a running minigame."""
        with self._lock:
            before = self._effective_locked(client_id)
            if not title:
                self._minigames.pop(client_id, None)
            elif self._minigames.get(client_id, {}).get("title") != title:
                self._minigames[client_id] = {
                    "game_id": f"minigame:{title.casefold()}", "title": title,
                    "since": int(self._clock() * 1000), "address": "", "minigame": True,
                }
        self._publish_change(client_id, before)

    def _effective_locked(self, client_id: str) -> dict:
        # A minigame is what the player is doing right now.
        minigame = None if client_id in self._hidden else self._minigames.get(client_id)
        return dict(minigame or self._activity.get(client_id) or {})

    def _publish_change(self, client_id: str, before: dict) -> None:
        with self._lock:
            after = self._effective_locked(client_id)
        if after != before and not self._service.bus.closed:
            self._service.bus.publish("activity.updated", {"client_id": client_id, "activity": after})

    def _presence(self, client_id: str) -> dict:
        with self._lock:
            return {"activity": self._effective_locked(client_id)}

    def _offline(self, client_id: str) -> None:
        with self._lock:
            before = self._effective_locked(client_id)
            self._activity.pop(client_id, None)
            self._minigames.pop(client_id, None)
        self._publish_change(client_id, before)


def valid_join_address(value: object) -> str:
    """Return a unicast IPv4 address usable as a game server address, else ``""``."""
    try:
        address = ipaddress.ip_address(str(value or "").strip())
    except ValueError:
        return ""
    if address.version != 4 or address.is_multicast or address.is_unspecified or str(address) == "255.255.255.255":
        return ""
    return str(address)
