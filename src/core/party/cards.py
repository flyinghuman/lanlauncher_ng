"""Card tables for classic card games (LLNG-383).

One table per game type, kept in memory. The rules live in engines
(``maumau.MauMau``, ``skat.Skat``, ``romme.Romme``) that know nothing about the party; this
module seats people and bots, runs the bots, keeps the score sheet and tells
everyone when something changed. Hands are private: the change event carries
no cards, and ``cards.state`` returns only the asking player's own hand.
"""

from __future__ import annotations

import random
import secrets
import threading
import time
from collections import deque
from typing import Callable

from src.core.party import gameflow
from src.core.party.identity import PartyClient
from src.core.party.maumau import MauMau
from src.core.party.romme import Romme
from src.core.party.skat import Skat
from src.core.party.service import PartyService

BOT_DELAY_SECONDS = 0.9
OFFLINE_GRACE_SECONDS = 30.0
BOT_NAMES = ("Ada", "Bruno", "Clara", "Dieter", "Erna")


class GameSpec:
    """How a table of this game is seated and scored (``lower_wins``: penalty points)."""

    def __init__(self, title: str, engine: Callable[..., object], min_players: int, max_players: int,
                 *, lower_wins: bool = False) -> None:
        self.title, self.engine, self.min_players, self.max_players = title, engine, min_players, max_players
        self.lower_wins = lower_wins


GAMES: dict[str, GameSpec] = {
    "maumau": GameSpec("Mau-Mau", MauMau, 2, 5, lower_wins=True),
    "skat": GameSpec("Skat", Skat, 3, 3),
    "romme": GameSpec("Rommé", Romme, 2, 6, lower_wins=True),
}


def register_game(key: str, spec: GameSpec) -> None:
    GAMES[key] = spec


def _start_timer(delay: float, callback: Callable[[], None]) -> None:
    timer = threading.Timer(delay, callback)
    timer.daemon = True
    timer.start()


class PartyCards:
    def __init__(
        self,
        service: PartyService,
        *,
        playing: Callable[[str, str], None] = lambda _client_id, _title: None,
        later: Callable[[float, Callable[[], None]], None] = _start_timer,
        rng: random.Random | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._service = service
        self._playing = playing
        self._later = later
        self._rng = rng or random.Random()
        self._clock = clock
        self._lock = threading.RLock()
        self._tables: dict[str, dict] = {}
        for name, handler in (
            ("cards.state", self._state), ("cards.create", self._create), ("cards.join", self._join),
            ("cards.leave", self._leave), ("cards.add_bot", self._add_bot), ("cards.remove_bot", self._remove_bot),
            ("cards.start", self._start), ("cards.move", self._move), ("cards.next", self._next),
            ("cards.close", self._close), ("cards.pause", self._pause), ("cards.stop", self._stop),
            ("cards.reset", self._reset),
        ):
            service.register_game_action(name, handler)
        service.add_offline_listener(self._offline)

    # -- helpers ------------------------------------------------------------
    @staticmethod
    def _game_key(payload: dict) -> str:
        key = payload.get("game")
        if not isinstance(key, str) or key not in GAMES:
            raise ValueError("party_cards_game_unknown")
        return key

    def _table_locked(self, payload: dict, *statuses: str) -> dict:
        table = self._tables.get(self._game_key(payload))
        if table is None or table["id"] != payload.get("table") or (statuses and table["status"] not in statuses):
            raise ValueError("party_cards_table_gone")
        return table

    def _may_steer(self, client: PartyClient, table: dict) -> bool:
        return client.client_id == table["creator_id"] or self._service.is_manager(client)

    def _seat_of(self, table: dict, seat_id: str) -> int | None:
        return next((index for index, seat in enumerate(table["seats"]) if seat["id"] == seat_id), None)

    def _view_locked(self, table: dict, client_id: str) -> dict:
        engine = table["engine"]
        mine = self._seat_of(table, client_id)
        return {
            **gameflow.view(table, self._clock()),
            "id": table["id"], "game": table["game"], "title": GAMES[table["game"]].title, "status": table["status"],
            "creator_id": table["creator_id"], "deal": table["deal"], "dealer": table["dealer"],
            "seats": [{"id": seat["id"], "name": seat["name"], "bot": seat["bot"], "score": table["scores"].get(seat["id"], 0)}
                      for seat in table["seats"]],
            "history": list(table["history"]),
            "min_players": GAMES[table["game"]].min_players, "max_players": GAMES[table["game"]].max_players,
            "lower_wins": GAMES[table["game"]].lower_wins,
            "public": engine.public_view() if engine else None,
            "mine": engine.private_view(mine) if engine and mine is not None else None,
            "my_seat": mine,
        }

    def _changed(self, key: str) -> None:
        with self._lock:
            table = self._tables.get(key)
            data = {"game": key, "table": table["id"] if table else "", "version": table["version"] if table else 0}
            if table:
                table["version"] += 1
                data["version"] = table["version"]
        self._service.game_bus.publish("cards.changed", data)
        self._schedule_bot(key)

    def _state(self, client: PartyClient, payload: dict) -> dict:
        key = self._game_key(payload)
        with self._lock:
            table = self._tables.get(key)
            return {
                "ok": True, "message": "ok", "client_id": client.client_id, "can_manage": self._service.is_manager(client),
                "table": self._view_locked(table, client.client_id) if table else None,
            }

    # -- lobby --------------------------------------------------------------
    def _create(self, client: PartyClient, payload: dict) -> dict:
        key = self._game_key(payload)
        with self._lock:
            if key in self._tables:
                return {"ok": False, "message": "party_cards_busy"}
            self._tables[key] = {
                "id": secrets.token_hex(8), "game": key, "status": "lobby", "creator_id": client.client_id,
                "seats": [{"id": client.client_id, "name": client.nickname, "bot": False}], "scores": {},
                "engine": None, "deal": 0, "dealer": -1, "version": 0, "history": deque(maxlen=12),
                "bot_due": False, **gameflow.fresh(),
            }
        self._changed(key)
        return {"ok": True, "message": "ok"}

    def _join(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            table = self._table_locked(payload, "lobby", "finished")
            if self._seat_of(table, client.client_id) is None:
                if len(table["seats"]) >= GAMES[table["game"]].max_players:
                    return {"ok": False, "message": "party_cards_full"}
                self._reopen_locked(table)
                table["seats"].append({"id": client.client_id, "name": client.nickname, "bot": False})
        self._changed(table["game"])
        return {"ok": True, "message": "ok"}

    @staticmethod
    def _reopen_locked(table: dict) -> None:
        """Other seats than in the last deal: back to the lobby (LLNG-652).

        The hands and the sheet of the deals are by seat and cannot follow; the
        totals stay with the players.
        """
        if table["status"] == "finished":
            table.update(status="lobby", engine=None)
            table["history"].clear()

    def _bot_seat(self, table: dict) -> dict:
        used = {seat["name"] for seat in table["seats"]}
        name = next((name for name in BOT_NAMES if name not in used), f"Bot {len(table['seats']) + 1}")
        return {"id": f"bot-{secrets.token_hex(4)}", "name": name, "bot": True}

    def _add_bot(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            table = self._table_locked(payload, "lobby", "finished")
            if not self._may_steer(client, table):
                return {"ok": False, "message": "party_manager_required"}
            if len(table["seats"]) >= GAMES[table["game"]].max_players:
                return {"ok": False, "message": "party_cards_full"}
            self._reopen_locked(table)
            table["seats"].append(self._bot_seat(table))
        self._changed(table["game"])
        return {"ok": True, "message": "ok"}

    def _remove_bot(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            table = self._table_locked(payload, "lobby", "finished")
            if not self._may_steer(client, table):
                return {"ok": False, "message": "party_manager_required"}
            index = payload.get("seat")
            if type(index) is not int or not 0 <= index < len(table["seats"]) or not table["seats"][index]["bot"]:
                return {"ok": False, "message": "party_action_invalid"}
            self._reopen_locked(table)
            del table["seats"][index]
        self._changed(table["game"])
        return {"ok": True, "message": "ok"}

    def _leave(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            table = self._table_locked(payload)
            key = table["game"]
            self._vacate_locked(table, client.client_id)
        self._changed(key)
        return {"ok": True, "message": "ok"}

    def _vacate_locked(self, table: dict, client_id: str) -> None:
        """Lobby: free the seat. During a game a bot takes over, so the others can finish."""
        index = self._seat_of(table, client_id)
        if index is None:
            return
        if table["status"] in ("lobby", "finished"):
            table["scores"].pop(client_id, None) if table["status"] == "lobby" else self._reopen_locked(table)
            del table["seats"][index]
        else:
            seat = table["seats"][index]
            bot = self._bot_seat(table)
            table["scores"][bot["id"]] = table["scores"].pop(seat["id"], 0)
            table["seats"][index] = {**bot, "name": f"{seat['name']} (Bot)"}
            self._playing(client_id, "")
        humans = [seat for seat in table["seats"] if not seat["bot"]]
        if not humans:
            del self._tables[table["game"]]
        elif table["creator_id"] == client_id:
            table["creator_id"] = humans[0]["id"]

    def _close(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            table = self._table_locked(payload)
            if not self._may_steer(client, table):
                return {"ok": False, "message": "party_manager_required"}
            for seat in table["seats"]:
                if not seat["bot"]:
                    self._playing(seat["id"], "")
            del self._tables[table["game"]]
            key = table["game"]
        self._changed(key)
        return {"ok": True, "message": "ok"}

    # -- dealing ------------------------------------------------------------
    def _deal_locked(self, table: dict) -> None:
        spec = GAMES[table["game"]]
        table["dealer"] = (table["dealer"] + 1) % len(table["seats"])
        table["engine"] = spec.engine(len(table["seats"]), random.Random(self._rng.getrandbits(64)), table["dealer"])
        table["deal"] += 1
        table["status"] = "playing"
        gameflow.clear(table)
        for seat in table["seats"]:
            if not seat["bot"]:
                self._playing(seat["id"], spec.title)

    def _start(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            table = self._table_locked(payload, "lobby")
            spec = GAMES[table["game"]]
            if not self._may_steer(client, table):
                return {"ok": False, "message": "party_manager_required"}
            if not spec.min_players <= len(table["seats"]) <= spec.max_players:
                return {"ok": False, "message": "party_cards_seats_invalid"}
            self._deal_locked(table)
        self._changed(table["game"])
        return {"ok": True, "message": "ok"}

    def _next(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            table = self._table_locked(payload, "finished")
            if self._seat_of(table, client.client_id) is None and not self._service.is_manager(client):
                return {"ok": False, "message": "party_cards_not_seated"}
            self._deal_locked(table)
        self._changed(table["game"])
        return {"ok": True, "message": "ok"}

    # -- pause, stop and reset (LLNG-387) -------------------------------------
    def _pause(self, client: PartyClient, payload: dict) -> dict:
        """Nobody, bots included, moves while the table is paused."""
        pause = payload.get("paused")
        if not isinstance(pause, bool):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            table = self._table_locked(payload, "playing")
            if self._seat_of(table, client.client_id) is None and not self._may_steer(client, table):
                return {"ok": False, "message": "party_cards_not_seated"}
            changed = gameflow.set_paused(table, pause, self._clock(), client.nickname, resume_delay=0.0)
        if changed:
            self._changed(table["game"])
        return {"ok": True, "message": "ok"}

    def _stop(self, client: PartyClient, payload: dict) -> dict:
        """Break off the deal: it scores nothing; the next deal can follow."""
        with self._lock:
            table = self._table_locked(payload, "playing")
            if not self._may_steer(client, table):
                return {"ok": False, "message": "party_manager_required"}
            gameflow.clear(table, stopped=True)
            table["status"] = "finished"
            for seat in table["seats"]:
                if not seat["bot"]:
                    self._playing(seat["id"], "")
        self._changed(table["game"])
        return {"ok": True, "message": "ok"}

    def _reset(self, client: PartyClient, payload: dict) -> dict:
        """A clean score sheet and a fresh first deal with the same seats."""
        with self._lock:
            table = self._table_locked(payload, "playing", "finished")
            if not self._may_steer(client, table):
                return {"ok": False, "message": "party_manager_required"}
            table["scores"].clear()
            table["history"].clear()
            table.update(deal=0, dealer=-1)
            self._deal_locked(table)
        self._changed(table["game"])
        return {"ok": True, "message": "ok"}

    # -- playing ------------------------------------------------------------
    def _move(self, client: PartyClient, payload: dict) -> dict:
        move = payload.get("move")
        if not isinstance(move, dict):
            return {"ok": False, "message": "party_cards_move_invalid"}
        with self._lock:
            table = self._table_locked(payload, "playing")
            index = self._seat_of(table, client.client_id)
            if index is None:
                return {"ok": False, "message": "party_cards_not_seated"}
            if gameflow.paused(table):
                return {"ok": False, "message": "party_cards_paused"}
            self._apply_locked(table, index, move)
        self._changed(table["game"])
        return {"ok": True, "message": "ok"}

    def _apply_locked(self, table: dict, index: int, move: dict) -> None:
        engine = table["engine"]
        engine.apply(index, move)
        if engine.finished:
            deltas = engine.result()
            for seat, delta in zip(table["seats"], deltas):
                table["scores"][seat["id"]] = table["scores"].get(seat["id"], 0) + delta
            table["history"].append({"deal": table["deal"], "deltas": list(deltas), **getattr(engine, "summary", lambda: {})()})
            table["status"] = "finished"
            for seat in table["seats"]:
                if not seat["bot"]:
                    self._playing(seat["id"], "")

    def _schedule_bot(self, key: str) -> None:
        with self._lock:
            table = self._tables.get(key)
            if table is None or table["status"] != "playing" or table["bot_due"] or gameflow.paused(table):
                return
            turn = table["engine"].current()
            if turn is None or not table["seats"][turn]["bot"]:
                return
            table["bot_due"] = True
            table_id = table["id"]
        self._later(BOT_DELAY_SECONDS, lambda: self._bot_turn(key, table_id))

    def _bot_turn(self, key: str, table_id: str) -> None:
        if self._service.game_bus.closed:
            return
        with self._lock:
            table = self._tables.get(key)
            if table is None or table["id"] != table_id:
                return
            table["bot_due"] = False
            if table["status"] != "playing" or gameflow.paused(table):
                return
            turn = table["engine"].current()
            if turn is None or not table["seats"][turn]["bot"]:
                return
            self._apply_locked(table, turn, table["engine"].bot_move(turn))
        self._changed(key)

    # -- connection ---------------------------------------------------------
    def _offline(self, client_id: str) -> None:
        with self._lock:
            seated = [key for key, table in self._tables.items() if self._seat_of(table, client_id) is not None]
        for key in seated:
            self._later(OFFLINE_GRACE_SECONDS, lambda key=key: self._replace_if_offline(key, client_id))

    def _replace_if_offline(self, key: str, client_id: str) -> None:
        if self._service.game_bus.closed or self._service.is_online(client_id):
            return
        with self._lock:
            table = self._tables.get(key)
            if table is None or self._seat_of(table, client_id) is None:
                return
            self._vacate_locked(table, client_id)
        self._changed(key)
