"""Kids mode on the party server (LLNG-475): which devices belong to children
and which games those may see.

Managers (the server machine or an admin login) decide both. A child's device
cannot hold an admin login. What a child's launcher does with the answer is in
``kids_mode``.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path

from src.core.party.identity import CLIENT_ID_PATTERN, PartyClient
from src.core.party.kids_mode import clean_game_ids
from src.core.party.service import PartyService


class PartyKids:
    def __init__(self, service: PartyService, state_dir: Path | None) -> None:
        self._service = service
        self._storage = state_dir / "party-kids.json" if state_dir is not None else None
        self._lock = threading.RLock()
        self._children: set[str] = set()
        self._games: list[str] = []
        self._child_listeners = []
        self._load()
        service.register_action("kids.state", self._get_state)
        service.register_action("kids.set_child", self._set_child, manager_only=True)
        service.register_action("kids.set_games", self._set_games, manager_only=True)

    def add_child_listener(self, listener) -> None:
        """Call ``listener(client_id)`` when a device becomes a child's."""
        self._child_listeners.append(listener)

    def is_child(self, client_id: str) -> bool:
        with self._lock:
            return client_id in self._children

    def _load(self) -> None:
        if self._storage is None:
            return
        try:
            data = json.loads(self._storage.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return
        children = data.get("children")
        if isinstance(children, list):
            self._children = {
                item for item in children if isinstance(item, str) and CLIENT_ID_PATTERN.fullmatch(item)
            }
        self._games = clean_game_ids(data.get("games")) or []

    def _save_locked(self) -> None:
        if self._storage is None:
            return
        self._storage.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".party-kids-", dir=self._storage.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"children": sorted(self._children), "games": self._games}, handle)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(name, self._storage)
        finally:
            Path(name).unlink(missing_ok=True)

    def _state(self, client: PartyClient) -> dict:
        manager = self._service.is_manager(client)
        with self._lock:
            child = client.client_id in self._children
            result = {"ok": True, "message": "ok", "is_child": child}
            if child or manager:
                result["games"] = list(self._games)
            if manager:
                result["children"] = sorted(self._children)
        return result

    def _get_state(self, client: PartyClient, _payload: dict) -> dict:
        return self._state(client)

    def _set_child(self, actor: PartyClient, payload: dict) -> dict:
        client_id = str(payload.get("client_id") or "")
        child = payload.get("child")
        if not isinstance(child, bool):
            return {"ok": False, "message": "party_action_invalid"}
        # The server machine is never a child's, and nobody locks themselves in.
        if client_id in {actor.client_id, self._service.admin().client_id}:
            return {"ok": False, "message": "party_kids_self"}
        target = self._service.registry.get(client_id)
        if target is None and (child or not self.is_child(client_id)):
            return {"ok": False, "message": "party_client_invalid"}
        # As with blocking, admin logins cannot act against each other.
        if child and not actor.admin and target is not None and self._service.is_manager(target):
            return {"ok": False, "message": "party_admin_required"}
        with self._lock:
            if child:
                self._children.add(client_id)
            else:
                self._children.discard(client_id)
            self._save_locked()
        if child:
            for listener in self._child_listeners:
                listener(client_id)
        self._service.bus.publish("kids.changed", {})
        return self._state(actor)

    def _set_games(self, actor: PartyClient, payload: dict) -> dict:
        games = clean_game_ids(payload.get("games"))
        if games is None:
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            self._games = games
            self._save_locked()
        self._service.bus.publish("kids.changed", {})
        return self._state(actor)
