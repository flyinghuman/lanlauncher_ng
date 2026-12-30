"""Game lists for the minigames (LLNG-392): many games of one kind at once.

Every minigame engine was written for one round at a time. ``PartyGameRooms``
keeps one engine per room instead and puts itself between the party service
and the engines: it registers each game action once and passes the call on
to the engine of the room named in the payload (``room``). Each engine gets a
small service view whose game channel tags every event with its room, so
windows can ignore the rooms they do not show. A room ends when its engine has
no round left, or some minutes after its round finished.

On the party server, rooms that a player's machine runs (ADR-0005) are listed
next to the server's own; actions for them are passed on to that machine.
"""

from __future__ import annotations

import logging
import secrets
import threading
import time
from typing import Callable

from src.core.party.identity import PartyClient
from src.core.party.service import PartyService

MAX_ROOMS = 16
IDLE_FINISHED_SECONDS = 15 * 60


class _RoomBus:
    """The game channel as one room sees it: every event names the room."""

    def __init__(self, bus, room_id: str, on_change: Callable[[], None], change_types: set[str],
                 tags: Callable[[], dict] | None = None) -> None:
        self._bus = bus
        self._room_id = room_id
        self._on_change = on_change
        self._change_types = change_types
        self._tags = tags
        self._closed = False

    @property
    def closed(self) -> bool:
        # A closed room ends its engine's loops and timers like a closed channel does.
        return self._closed or self._bus.closed

    def close(self) -> None:
        self._closed = True

    def publish(self, event_type: str, data: dict | None = None, *, audience: set[str] | None = None):
        if self._closed:
            raise RuntimeError("party_event_bus_closed")
        extra = self._tags() if self._tags else {}
        result = self._bus.publish(event_type, {**(data or {}), **extra, "room": self._room_id}, audience=audience)
        if event_type in self._change_types:
            self._on_change()
        return result


class _RoomService:
    """What an engine sees of the party service: its own actions and offline listeners."""

    def __init__(self, service: PartyService, room_id: str, on_change: Callable[[], None], change_types: set[str],
                 bus=None, tags: Callable[[], dict] | None = None) -> None:
        self._service = service
        self.actions: dict[str, tuple[Callable, bool]] = {}
        self.offline: list[Callable[[str], None]] = []
        self.game_bus = _RoomBus(bus or service.game_bus, room_id, on_change, change_types, tags)

    def register_game_action(self, name: str, handler, *, manager_only: bool = False) -> None:
        self.actions[name] = (handler, manager_only)

    def add_offline_listener(self, listener: Callable[[str], None]) -> None:
        self.offline.append(listener)

    def __getattr__(self, name: str):
        return getattr(self._service, name)


class PartyGameRooms:
    """All rooms of one minigame (``prefix`` such as ``skidfire``)."""

    def __init__(
        self,
        service: PartyService,
        prefix: str,
        factory: Callable[[object], object],
        *,
        max_players: int,
        view_key: str = "round",
        variant_key: str = "",
        change_types: tuple[str, ...] = (),
        clock: Callable[[], float] = time.monotonic,
        game_bus=None,
        tags: Callable[[], dict] | None = None,
        hosts=None,
        on_rooms_changed: Callable[[str], None] | None = None,
        before_create: Callable[[str], None] | None = None,
        playing: Callable[[str, str], None] = lambda _client_id, _title: None,
    ) -> None:
        # game_bus/tags: where the engines publish and what every event carries (a
        # player's machine tags its rooms with its id); hosts: the server's list of
        # rooms on players' machines (hosting.PartyGameHosts).
        self._service = service
        self._bus = game_bus or service.game_bus
        self._tags = tags
        self._hosts = hosts
        self._on_rooms_changed = on_rooms_changed
        # Called with the creator's id; the owner of all games ends their running rounds there.
        self._before_create = before_create or self.end_running
        self._playing = playing
        self._prefix = prefix
        self._factory = factory
        self._max_players = max_players
        self._view_key = view_key
        self._variant_key = variant_key
        self._change_types = set(change_types) or {f"{prefix}.round"}
        self._clock = clock
        self._lock = threading.RLock()
        self._rooms: dict[str, dict] = {}
        # An engine without a room answers "state" for windows that show no game.
        self._blank = self._new_engine("")
        for name, (_handler, manager_only) in self._blank["service"].actions.items():
            service.register_game_action(name, self._dispatcher(name), manager_only=manager_only)
        service.register_game_action(f"{prefix}.rooms", self._list)
        service.register_game_action(f"{prefix}.end", self._end, manager_only=True)
        service.add_offline_listener(self._offline)
        if hosts is not None:
            hosts.attach(prefix)

    # -- rooms ------------------------------------------------------------------
    def _new_engine(self, room_id: str) -> dict:
        view = _RoomService(self._service, room_id, lambda: self._touched(room_id), self._change_types, self._bus, self._tags)
        engine = self._factory(view)
        return {"id": room_id, "engine": engine, "service": view, "variant": "", "host": "", "since": self._clock(),
                "active": self._clock()}

    def _touched(self, room_id: str) -> None:
        # No room lock here: engines call this while holding their own lock, and the
        # sweep takes the room lock before engine locks (one order only, no deadlock).
        room = self._rooms.get(room_id)
        if room is not None:
            room["active"] = self._clock()
        self._announce()

    def _announce(self) -> None:
        if not self._bus.closed:
            self._bus.publish("games.rooms", {"game": self._prefix, **(self._tags() if self._tags else {})})
        if self._on_rooms_changed is not None:
            self._on_rooms_changed(self._prefix)

    def _state_of(self, room: dict, client: PartyClient | None = None) -> dict:
        handler = room["service"].actions[f"{self._prefix}.state"][0]
        payload = {self._variant_key: room["variant"]} if self._variant_key else {}
        try:
            return handler(client or self._service.admin(), payload)
        except ValueError:
            return {}
        except Exception:  # noqa: BLE001 - one broken room must not take the whole list away
            logging.getLogger(__name__).exception("party_room_state_failed room=%s", room.get("id"))
            return {}

    def _summary(self, room: dict) -> dict | None:
        view = self._state_of(room).get(self._view_key)
        if not view:
            return None
        people = view.get("players") or view.get("seats") or []
        humans = [person for person in people if not person.get("bot")]
        host = next((person.get("name", "") for person in people
                     if (person.get("client_id") or person.get("id")) == view.get("creator_id")), "") or room["host"]
        return {
            "room": room["id"], "host": host, "host_id": view.get("creator_id", ""), "status": view.get("status", ""),
            "players": len(people), "humans": len(humans), "max": view.get("max_players") or self._max_players,
            "names": [person.get("name", "") for person in people], "variant": room["variant"],
            "title": view.get("title", ""), "paused": bool(view.get("paused")),
            "members": [person.get("client_id") or person.get("id") for person in [*humans, *view.get("waiting", [])]],
        }

    def _sweep_locked(self) -> list[dict]:
        """Drop rooms without a round (and long finished ones); return the summaries of the rest."""
        now = self._clock()
        summaries = []
        for room_id, room in list(self._rooms.items()):
            summary = self._summary(room)
            if summary is None and room.get("creating"):
                continue  # its round starts right now, outside the lock
            if summary is None or (summary["status"] == "finished" and now - room["active"] > IDLE_FINISHED_SECONDS
                                   and not any(self._service.is_online(member) for member in summary["members"])):
                del self._rooms[room_id]
                room["service"].game_bus.close()
                continue
            summaries.append(summary)
        return summaries

    def _list(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            summaries = self._sweep_locked()
        if self._hosts is not None:
            summaries += self._hosts.rooms(self._prefix)
        rooms = [{key: value for key, value in summary.items() if key != "members"}
                 | {"mine": client.client_id in summary["members"] or summary["host_id"] == client.client_id}
                 for summary in sorted(summaries, key=lambda item: item["room"])]
        return {"ok": True, "message": "ok", "rooms": rooms, "can_manage": self._service.is_manager(client)}

    def _end(self, client: PartyClient, payload: dict) -> dict:
        """A manager takes a game out of the list, also one that hangs without its players (LLNG-650)."""
        room_id = payload.get("room")
        if not isinstance(room_id, str) or not room_id:
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            room = self._rooms.get(room_id)
            summary = self._summary(room) if room is not None else None
            if room is not None:
                del self._rooms[room_id]
        if room is None:
            host_id = self._hosts.room_for(self._prefix, client, payload) if self._hosts is not None else ""
            if not host_id:
                return {"ok": False, "message": "party_game_room_gone"}
            result = self._hosts.forward(host_id, client, f"{self._prefix}.end", payload)
            if not result.get("ok"):
                # The machine that runs it does not answer: at least it leaves the list here.
                self._hosts.discard(self._prefix, room_id)
            return {"ok": True, "message": "ok"}
        for member in (summary or {}).get("members", ()):
            self._playing(member, "")
        # Windows that show the game load again and find it gone.
        for event_type in self._change_types:
            if not self._bus.closed:
                extra = self._tags() if self._tags else {}
                self._bus.publish(event_type, {**extra, "round": None, "room": room_id})
        room["service"].game_bus.close()
        self._announce()
        return {"ok": True, "message": "ok", "room": room_id}

    def summaries(self) -> list[dict]:
        """The rooms as the list shows them, with their members (a host sends these to the server)."""
        with self._lock:
            return self._sweep_locked()

    def has_room_for(self, client: PartyClient, payload: dict) -> bool:
        with self._lock:
            return self._room_for(client, payload) is not None

    def _room_for(self, client: PartyClient, payload: dict) -> dict | None:
        """The room the payload names, else the newest room the client plays in."""
        variant = payload.get(self._variant_key) if self._variant_key else ""
        room = self._rooms.get(payload.get("room")) if isinstance(payload.get("room"), str) else None
        if room is not None and (not self._variant_key or room["variant"] == variant):
            return room
        candidates = []
        for other in self._rooms.values():
            if self._variant_key and other["variant"] != variant:
                continue
            summary = self._summary(other)
            if summary and (client.client_id in summary["members"] or summary["host_id"] == client.client_id):
                candidates.append(other)
        return max(candidates, key=lambda item: item["since"], default=None)

    # -- actions -------------------------------------------------------------------
    def _dispatcher(self, name: str) -> Callable[[PartyClient, dict], dict]:
        def handle(client: PartyClient, payload: dict) -> dict:
            if name == f"{self._prefix}.create":
                return self._create(client, payload)
            with self._lock:
                room = self._room_for(client, payload)
            if room is None and self._hosts is not None:
                host_id = self._hosts.room_for(self._prefix, client, payload)
                if host_id:
                    return self._hosts.forward(host_id, client, name, payload)
            if room is None:
                if name == f"{self._prefix}.state":
                    return {**self._call(self._blank, name, client, payload), "room": ""}
                return {"ok": False, "message": "party_game_room_gone"}
            result = self._call(room, name, client, payload)
            if name in (f"{self._prefix}.join", f"{self._prefix}.leave", f"{self._prefix}.giveup", f"{self._prefix}.add_bot",
                        f"{self._prefix}.remove_bot"):
                self._touched(room["id"])
            return {**result, "room": room["id"]}

        return handle

    def _call(self, room: dict, name: str, client: PartyClient, payload: dict) -> dict:
        handler = room["service"].actions[name][0]
        result = handler(client, payload)
        return result if isinstance(result, dict) else {"ok": True, "message": "ok"}

    def _create(self, client: PartyClient, payload: dict) -> dict:
        name = f"{self._prefix}.create"
        variant = payload.get(self._variant_key) if self._variant_key else ""
        # Who starts a new game has left their running one (dropped out, closed the window).
        # Outside the lock: this reaches into the rooms of the other games too.
        self._before_create(client.client_id)
        with self._lock:
            summaries = {summary["room"]: summary for summary in self._sweep_locked()}
            hosted = [room for room in self._rooms.values()
                      if summaries.get(room["id"], {}).get("host_id") == client.client_id
                      and (not self._variant_key or room["variant"] == variant)]
            open_room = next((room for room in hosted if summaries.get(room["id"], {}).get("status") != "finished"), None)
            if open_room is not None:
                return {"ok": True, "message": "ok", "room": open_room["id"]}  # one open game per host
            room = hosted[0] if hosted else None
            if room is None:
                if len(self._rooms) >= MAX_ROOMS:
                    return {"ok": False, "message": "party_game_rooms_full"}
                room = self._new_engine(secrets.token_hex(6))
                room["variant"] = variant if isinstance(variant, str) else ""
                room["host"] = client.nickname
                self._rooms[room["id"]] = room
            fresh = room["id"] not in summaries
            room["creating"] = True
        try:
            result = self._call(room, name, client, payload)
        finally:
            room["creating"] = False
        if not result.get("ok") and fresh:
            with self._lock:
                self._rooms.pop(room["id"], None)
            return result
        self._touched(room["id"])
        return {**result, "room": room["id"]}

    def end_running(self, client_id: str) -> None:
        """End the rounds under way that this player created; lobbies and results stay."""
        with self._lock:
            ended = [summary["room"] for summary in self._sweep_locked()
                     if summary["host_id"] == client_id and summary["status"] not in ("lobby", "finished")]
            rooms = [self._rooms.pop(room_id) for room_id in ended]
        for room in rooms:
            room["service"].game_bus.close()
        if rooms:
            self._announce()

    def _offline(self, client_id: str) -> None:
        with self._lock:
            listeners = [listener for room in self._rooms.values() for listener in room["service"].offline]
        for listener in listeners:
            listener(client_id)

    def close_all(self) -> None:
        """End every room (a host stops hosting): loops and timers stop, the list empties."""
        with self._lock:
            rooms, self._rooms = list(self._rooms.values()), {}
        for room in rooms:
            room["service"].game_bus.close()
        if rooms:
            self._announce()

    # -- tests and tools ---------------------------------------------------------------
    def engine(self, room_id: str):
        with self._lock:
            return self._rooms[room_id]["engine"]

    def room_ids(self) -> list[str]:
        with self._lock:
            return list(self._rooms)
