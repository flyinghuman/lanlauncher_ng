"""LAN party seat plan (LLNG-349): a grid of seats drawn by admins, claimed by players."""

from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path
from typing import Callable

from src.core.party.identity import PartyClient
from src.core.party.service import PartyService

MAX_COLUMNS = 20
MAX_ROWS = 20
MAX_SEATS = 200
DEFAULT_SIZE = (8, 6)


class PartySeats:
    """One plan per server, kept across restarts. A seat is the cell ``"x,y"``."""

    def __init__(
        self,
        service: PartyService,
        state_dir: Path | None,
        *,
        server_address: Callable[[], str] = lambda: "",
    ) -> None:
        self._service = service
        self._server_address = server_address
        self._storage = state_dir / "party-seats.json" if state_dir is not None else None
        self._lock = threading.Lock()
        self._columns, self._rows = DEFAULT_SIZE
        # seat -> client_id of whoever sits there, "" while free
        self._seats: dict[str, str] = {}
        self._load()
        for name, handler, manager_only in (
            ("seats.state", self._state, False),
            ("seats.layout", self._layout, True),
            ("seats.claim", self._claim, False),
            ("seats.release", self._release, False),
            ("seats.assign", self._assign, True),
        ):
            service.register_action(name, handler, manager_only=manager_only)

    # -- persistence --------------------------------------------------------
    def _load(self) -> None:
        if self._storage is None:
            return
        try:
            data = json.loads(self._storage.read_text(encoding="utf-8"))
            columns, rows = int(data["columns"]), int(data["rows"])
            seats = {str(key): str(value) for key, value in data["seats"].items()}
        except (OSError, UnicodeError, ValueError, KeyError, TypeError, AttributeError):
            return
        self._columns, self._rows, self._seats = columns, rows, seats

    def _changed_locked(self) -> None:
        if self._storage is not None:
            temp = self._storage.with_name(self._storage.name + ".tmp")
            try:
                self._storage.parent.mkdir(parents=True, exist_ok=True)
                temp.write_text(
                    json.dumps({"columns": self._columns, "rows": self._rows, "seats": self._seats}),
                    encoding="utf-8",
                )
                os.replace(temp, self._storage)
            except OSError as exc:
                logging.getLogger(__name__).warning("party_seats_save_failed error=%s", exc)
        self._service.bus.publish("seats.changed", {})

    # -- actions ------------------------------------------------------------
    def _state(self, client: PartyClient, _payload: dict) -> dict:
        online = {item["client_id"]: item["online"] for item in self._service.online_clients()}
        admin_id = self._service.admin().client_id
        with self._lock:
            columns, rows, taken = self._columns, self._rows, dict(self._seats)
        seats = []
        for key, occupant in sorted(taken.items(), key=lambda item: tuple(map(int, reversed(item[0].split(","))))):
            x, y = map(int, key.split(","))
            # A removed device no longer sits anywhere.
            person = self._service.resolve(occupant) if occupant else None
            seat = {"x": x, "y": y, "client_id": "", "nickname": "", "address": "", "online": False}
            if person is not None:
                address = self._server_address() if occupant == admin_id else self._service.address_of(occupant)
                seat.update(client_id=occupant, nickname=person.nickname, address=address,
                            online=online.get(occupant, False))
            seats.append(seat)
        # An admin seats other people (LLNG-515): everybody known, with where they sit now.
        seated = {seat["client_id"]: f"{seat['x']},{seat['y']}" for seat in seats if seat["client_id"]}
        people = [
            {"client_id": item["client_id"], "nickname": item["nickname"], "online": item["online"],
             "seat": seated.get(item["client_id"], "")}
            for item in self._service.online_clients()
        ] if self._service.is_manager(client) else []
        return {
            "ok": True,
            "message": "ok",
            "people": people,
            "columns": columns,
            "rows": rows,
            "seats": seats,
            "client_id": client.client_id,
            "can_manage": self._service.is_manager(client),
        }

    def _layout(self, _client: PartyClient, payload: dict) -> dict:
        columns, rows, cells = payload.get("columns"), payload.get("rows"), payload.get("seats")
        invalid = {"ok": False, "message": "party_seats_layout_invalid"}
        if type(columns) is not int or type(rows) is not int or not isinstance(cells, list):
            return invalid
        if not (1 <= columns <= MAX_COLUMNS and 1 <= rows <= MAX_ROWS) or len(cells) > MAX_SEATS:
            return invalid
        keys = []
        for cell in cells:
            if not (isinstance(cell, list) and len(cell) == 2 and all(type(v) is int for v in cell)):
                return invalid
            x, y = cell
            if not (0 <= x < columns and 0 <= y < rows):
                return invalid
            keys.append(f"{x},{y}")
        with self._lock:
            self._columns, self._rows = columns, rows
            self._seats = {key: self._seats.get(key, "") for key in keys}
            self._changed_locked()
        return {"ok": True, "message": "ok"}

    @staticmethod
    def _key(payload: dict) -> str:
        x, y = payload.get("x"), payload.get("y")
        return f"{x},{y}" if type(x) is int and type(y) is int else ""

    def _claim(self, client: PartyClient, payload: dict) -> dict:
        key = self._key(payload)
        with self._lock:
            if key not in self._seats:
                return {"ok": False, "message": "party_seats_unknown"}
            occupant = self._seats[key]
            if occupant and occupant != client.client_id and self._service.resolve(occupant) is not None:
                return {"ok": False, "message": "party_seats_taken"}
            # Everyone sits in one place only: claiming a seat gives up the old one.
            for other, holder in self._seats.items():
                if holder == client.client_id:
                    self._seats[other] = ""
            self._seats[key] = client.client_id
            self._changed_locked()
        return {"ok": True, "message": "ok"}

    def _assign(self, _client: PartyClient, payload: dict) -> dict:
        """An admin puts somebody on a seat. Whoever sat there swaps places with them (or becomes free)."""
        key = self._key(payload)
        person_id = payload.get("client_id")
        if not isinstance(person_id, str) or self._service.resolve(person_id) is None:
            return {"ok": False, "message": "party_seats_unknown_person"}
        with self._lock:
            if key not in self._seats:
                return {"ok": False, "message": "party_seats_unknown"}
            old = next((other for other, holder in self._seats.items() if holder == person_id), "")
            displaced = self._seats[key]
            if displaced and displaced != person_id and self._service.resolve(displaced) is None:
                displaced = ""
            if old:
                self._seats[old] = displaced if displaced != person_id else ""
            self._seats[key] = person_id
            self._changed_locked()
        return {"ok": True, "message": "ok"}

    def _release(self, client: PartyClient, payload: dict) -> dict:
        key = self._key(payload)
        with self._lock:
            if key not in self._seats:
                return {"ok": False, "message": "party_seats_unknown"}
            if self._seats[key] != client.client_id and not self._service.is_manager(client):
                return {"ok": False, "message": "party_manager_required"}
            self._seats[key] = ""
            self._changed_locked()
        return {"ok": True, "message": "ok"}
