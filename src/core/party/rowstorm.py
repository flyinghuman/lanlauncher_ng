"""Server side of the minigame Rowstorm (LLNG-379).

Every client simulates its own field. The server holds the round: who sits in
which slot, who is still in, and it forwards field snapshots, row attacks,
special blocks and the exchange of two fields. Bots (LLNG-403) have no window:
their fields are simulated here, see ``rowstorm_bot``.
"""

from __future__ import annotations

import random
import re
import secrets
import statistics
import threading
import time
from collections import deque
from typing import Callable

from src.core.party import gameflow
from src.core.party.identity import PartyClient
from src.core.party.rowstorm_bot import BotField
from src.core.party.service import PartyService

TITLE = "Rowstorm"
MAX_PLAYERS = 10
SPECIAL_CODES = "abcglnopqrsz"
FIELD_PATTERN = re.compile(rf"[0-5{SPECIAL_CODES}]{{264}}")
INVENTORY_PATTERN = re.compile(rf"[{SPECIAL_CODES}]{{0,18}}")
PIECE_PATTERN = re.compile(r"(?:[IOTSZJL],[0-3],-?\d{1,2},-?\d{1,2})?")
HOLD_PATTERN = re.compile(r"[IOTSZJL]?")
NONCE_PATTERN = re.compile(r"[0-9a-f]{12}")
ATTACK_ROWS = (1, 2, 4)
SPECIAL_PAUSE_SECONDS = 0.25
# A short Wi-Fi drop must not cost the round.
OFFLINE_GRACE_SECONDS = 10.0
SWITCH_EXPIRES_SECONDS = 5.0
LIMITS = {"score": (0, 10_000_000), "lines": (0, 100_000), "level": (1, 10_001), "pieces": (0, 100_000)}
# Visible to the whole round; "inv" and "hold" go back to their owner only.
PUBLIC_FIELDS = ("name", "slot", "alive", "place", "field", "piece", "score", "lines", "level", "pieces", "bot", "left")
BOT_NAMES = ("Brick", "Stack", "Tumble", "Girder", "Mason", "Slab", "Ledge", "Cobble", "Plinth")
BOT_TICK_SECONDS = 0.25
# Seconds per piece at level 1; every level is a little faster, down to the floor.
BOT_PIECE_SECONDS = 1.3
BOT_PIECE_FLOOR = 0.45
BOT_SPECIAL_SECONDS = 4.0


def _start_timer(delay: float, callback: Callable[[], None]) -> None:
    timer = threading.Timer(delay, callback)
    timer.daemon = True
    timer.start()


def _matches(pattern: re.Pattern, value: object) -> bool:
    return isinstance(value, str) and pattern.fullmatch(value) is not None


class PartyRowstorm:
    """One round at a time, kept in memory."""

    def __init__(
        self,
        service: PartyService,
        *,
        record_win: Callable[[str, str], str | None] = lambda _winner, _loser: None,
        playing: Callable[[str, str], None] = lambda _client_id, _title: None,
        clock: Callable[[], float] = time.monotonic,
        later: Callable[[float, Callable[[], None]], None] = _start_timer,
    ) -> None:
        self._service = service
        self._record_win = record_win
        self._playing = playing
        self._clock = clock
        self._later = later
        self._lock = threading.RLock()
        self._round: dict | None = None
        for name, handler, manager_only in (
            ("rowstorm.state", self._state, False),
            ("rowstorm.create", self._create, False),
            ("rowstorm.join", self._join, False),
            ("rowstorm.leave", self._leave, False),
            ("rowstorm.add_bot", self._add_bot, False),
            ("rowstorm.remove_bot", self._remove_bot, False),
            ("rowstorm.start", self._start, False),
            ("rowstorm.update", self._update, False),
            ("rowstorm.lines", self._lines, False),
            ("rowstorm.special", self._special, False),
            ("rowstorm.switch_back", self._switch_back, False),
            ("rowstorm.topout", self._topout, False),
            ("rowstorm.practice", self._practice, False),
            ("rowstorm.pause", self._pause, False),
            ("rowstorm.stop", self._stop, False),
            ("rowstorm.reset", self._reset, False),
            ("rowstorm.record", self._record, True),
        ):
            service.register_game_action(name, handler, manager_only=manager_only)
        service.add_offline_listener(self._offline)

    # -- views --------------------------------------------------------------
    def _view_locked(self, *, fields: bool = True) -> dict | None:
        game = self._round
        if game is None:
            return None
        samples = game["latency"]
        keys = PUBLIC_FIELDS if fields else tuple(key for key in PUBLIC_FIELDS if key not in ("field", "piece"))
        return {
            **gameflow.view(game, self._clock()),
            "id": game["id"],
            "status": game["status"],
            "creator_id": game["creator_id"],
            # The seed decides the pieces; it is only given out once the round runs.
            "seed": game["seed"] if game["status"] != "lobby" else 0,
            "players": [
                {"client_id": client_id, **{key: player[key] for key in keys}}
                for client_id, player in sorted(game["players"].items(), key=lambda item: item[1]["slot"])
            ],
            "waiting": [{"client_id": key, "name": name} for key, name in game["waiting"].items()],
            "latency_ms": round(statistics.median(samples)) if samples else None,
            "recorded": game["recorded"],
        }

    def _changed(self) -> None:
        # Without the fields, so the event stays small.
        with self._lock:
            view = self._view_locked(fields=False)
        self._service.game_bus.publish("rowstorm.round", {"round": view})

    def _state(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            player = self._round["players"].get(client.client_id) if self._round else None
            return {
                "ok": True,
                "message": "ok",
                "round": self._view_locked(),
                # What this client needs to continue after its window was reloaded.
                "me": {key: player[key] for key in ("inv", "hold")} if player else None,
                "client_id": client.client_id,
                "can_manage": self._service.is_manager(client),
            }

    # -- lobby --------------------------------------------------------------
    def _current_locked(self, payload: dict, *statuses: str) -> dict:
        game = self._round
        if game is None or game["id"] != payload.get("round") or game["status"] not in statuses:
            raise ValueError("party_rowstorm_round_gone")
        return game

    @staticmethod
    def _player(name: str, slot: int, *, bot: bool = False) -> dict:
        return {
            "name": name, "slot": slot, "alive": True, "place": 0, "field": "", "piece": "", "inv": "", "hold": "",
            "score": 0, "lines": 0, "level": 1, "pieces": 0, "special_at": float("-inf"), "nonces": deque(maxlen=64),
            "bot": bot, "left": False, "sim": BotField() if bot else None, "next_at": 0.0, "pace": random.uniform(0.85, 1.15),
        }

    def _create(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            if self._round is not None and self._round["status"] != "finished":
                return {"ok": False, "message": "party_rowstorm_busy"}
            self._round = {
                "id": secrets.token_hex(8),
                "status": "lobby",
                "creator_id": client.client_id,
                "seed": 0,
                "players": {client.client_id: self._player(client.nickname, 1)},
                # LLNG-481: who came during or after a round; they watch until the next one.
                "waiting": {},
                "latency": deque(maxlen=200),
                "switches": {},
                "recorded": False,
                **gameflow.fresh(),
            }
        self._changed()
        return {"ok": True, "message": "ok"}

    def _join(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "lobby", "running", "finished")
            if game["status"] != "lobby":
                if client.client_id in game["players"]:
                    game["players"][client.client_id]["left"] = False
                else:
                    game["waiting"][client.client_id] = client.nickname
            elif client.client_id not in game["players"]:
                taken = {player["slot"] for player in game["players"].values()}
                free = [slot for slot in range(1, MAX_PLAYERS + 1) if slot not in taken]
                if not free:
                    return {"ok": False, "message": "party_rowstorm_full"}
                game["players"][client.client_id] = self._player(client.nickname, free[0])
        self._changed()
        return {"ok": True, "message": "ok"}

    def _leave(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            if self._round is None or self._round["id"] != payload.get("round"):
                return {"ok": False, "message": "party_rowstorm_round_gone"}
            game = self._round
            gameflow.keep_result(game)
            game["waiting"].pop(client.client_id, None)
            player = game["players"].get(client.client_id)
            if player is not None and game["status"] != "lobby":
                player["left"] = True
                stayed = [key for key in self._humans(game) if not game["players"][key]["left"]]
                if game["creator_id"] == client.client_id and stayed:
                    game["creator_id"] = stayed[0]
            self._drop_locked(client.client_id)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _add_bot(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "lobby")
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            taken = {player["slot"] for player in game["players"].values()}
            free = [slot for slot in range(1, MAX_PLAYERS + 1) if slot not in taken]
            if not free:
                return {"ok": False, "message": "party_rowstorm_full"}
            used = {player["name"] for player in game["players"].values()}
            name = next((name for name in BOT_NAMES if name not in used), f"Bot {free[0]}")
            game["players"][f"bot-{secrets.token_hex(4)}"] = self._player(name, free[0], bot=True)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _remove_bot(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "lobby")
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            found = next((key for key, player in game["players"].items()
                          if player["bot"] and player["slot"] == payload.get("slot")), None)
            if found is None:
                return {"ok": False, "message": "party_action_invalid"}
            del game["players"][found]
        self._changed()
        return {"ok": True, "message": "ok"}

    def _start(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "lobby")
            if client.client_id != game["creator_id"] and not self._service.is_manager(client):
                return {"ok": False, "message": "party_manager_required"}
            if len(game["players"]) < 2:
                return {"ok": False, "message": "party_rowstorm_too_few"}
            game.update(status="running", seed=secrets.randbelow(2**31))
            players = self._humans(game)
            game_id = game["id"]
            self._ready_bots_locked(game)
        for client_id in players:
            self._playing(client_id, TITLE)
        self._changed()
        self._schedule_bots(game_id)
        return {"ok": True, "message": "ok"}

    # -- bots (LLNG-403) -----------------------------------------------------
    @staticmethod
    def _humans(game: dict) -> list[str]:
        return [key for key, player in game["players"].items() if not player["bot"]]

    def _watchers(self, game: dict) -> set[str]:
        """Everybody who is shown the running round."""
        return set(self._humans(game)) | set(game["waiting"])

    def _ready_bots_locked(self, game: dict) -> None:
        now = self._clock()
        for player in game["players"].values():
            if player["bot"]:
                # Not all at the same moment, and a breath after the start.
                player["next_at"] = now + 1.0 + random.random()
                player["special_at"] = now

    def _bot_tick(self, game_id: str) -> None:
        """Let every bot whose time has come place a piece; runs again while the round does."""
        if self._service.game_bus.closed:
            return
        with self._lock:
            game = self._round
            if game is None or game["id"] != game_id or game["status"] != "running":
                return
            now = self._clock()
            ended = False
            if not gameflow.frozen(game, now):
                for client_id, player in list(game["players"].items()):
                    if player["bot"] and player["alive"] and now >= player["next_at"] and game["status"] == "running":
                        ended = self._bot_move_locked(game, client_id, player, now) or ended
            running = game["status"] == "running"
        if ended:
            self._changed()
        if running:
            self._schedule_bots(game_id)

    def _schedule_bots(self, game_id: str) -> None:
        with self._lock:
            game = self._round
            bots = game is not None and game["id"] == game_id and any(p["bot"] for p in game["players"].values())
        if bots:
            self._later(BOT_TICK_SECONDS, lambda: self._bot_tick(game_id))

    def _bot_move_locked(self, game: dict, client_id: str, player: dict, now: float) -> bool:
        """One step of one bot; True when somebody dropped out."""
        sim = player["sim"]
        dropped = False
        if now - player["special_at"] >= BOT_SPECIAL_SECONDS:
            dropped = self._bot_special_locked(game, client_id, player, now)
        rows = sim.step()
        player["next_at"] = now + player["pace"] * max(BOT_PIECE_FLOOR, BOT_PIECE_SECONDS * 0.93 ** (sim.level - 1))
        if rows and not sim.over:
            data = {"round": game["id"], "id": secrets.token_hex(6), "count": rows,
                    "from": player["name"], "from_id": client_id}
            self._service.game_bus.publish("rowstorm.lines", data, audience=self._watchers(game))
            dropped = self._garbage_for_bots_locked(game, client_id, rows) or dropped
        return self._bot_report_locked(game, client_id) or dropped

    def _bot_special_locked(self, game: dict, client_id: str, player: dict, now: float) -> bool:
        choice = player["sim"].choose_special()
        if choice is None:
            return False
        code, on_self = choice
        others = [key for key, other in game["players"].items() if other["alive"] and key != client_id]
        target_id = client_id if on_self or not others else random.choice(others)
        target = game["players"][target_id]
        player["special_at"] = now
        data = {"round": game["id"], "id": secrets.token_hex(6), "kind": code,
                "from": player["name"], "from_id": client_id, "to": target["name"], "to_id": target_id}
        self._service.game_bus.publish("rowstorm.special", data, audience=self._watchers(game))
        if not target["bot"]:
            return False
        target["sim"].apply(code)
        return target_id != client_id and self._bot_report_locked(game, target_id)

    def _garbage_for_bots_locked(self, game: dict, sender: str, rows: int) -> bool:
        dropped = False
        for client_id, player in list(game["players"].items()):
            if player["bot"] and player["alive"] and client_id != sender:
                player["sim"].add_garbage(rows)
                dropped = self._bot_report_locked(game, client_id) or dropped
        return dropped

    def _bot_report_locked(self, game: dict, client_id: str) -> bool:
        """Show the bot's field to the round; True when the bot is out."""
        player = game["players"][client_id]
        sim = player["sim"]
        player.update(field=sim.encode(), score=sim.score, lines=sim.lines, level=sim.level, pieces=sim.pieces)
        data = {"round": game["id"], "client_id": client_id, "field": player["field"], "piece": "",
                **{key: player[key] for key in LIMITS}}
        self._service.game_bus.publish("rowstorm.field", data, audience=self._watchers(game))
        if sim.over and player["alive"]:
            self._drop_locked(client_id)
            return True
        return False

    def _practice(self, client: PartyClient, payload: dict) -> dict:
        """A game alone happens on the client; this only shows it in the lobby."""
        active = payload.get("active")
        if not isinstance(active, bool):
            return {"ok": False, "message": "party_action_invalid"}
        self._playing(client.client_id, TITLE if active else "")
        return {"ok": True, "message": "ok"}

    # -- playing ------------------------------------------------------------
    def _alive_locked(self, client: PartyClient, payload: dict) -> tuple[dict, dict]:
        game = self._current_locked(payload, "running")
        player = game["players"].get(client.client_id)
        if player is None or not player["alive"]:
            raise ValueError("party_rowstorm_not_playing")
        return game, player

    def _update(self, client: PartyClient, payload: dict) -> dict:
        texts = {"field": FIELD_PATTERN, "piece": PIECE_PATTERN, "inv": INVENTORY_PATTERN, "hold": HOLD_PATTERN}
        if not all(_matches(pattern, payload.get(key)) for key, pattern in texts.items()) or not all(
            type(payload.get(key)) is int and low <= payload[key] <= high for key, (low, high) in LIMITS.items()
        ):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game, player = self._alive_locked(client, payload)
            player.update({key: payload[key] for key in (*texts, *LIMITS)})
            rtt = payload.get("rtt")
            if type(rtt) is int and 0 <= rtt < 60_000:
                game["latency"].append(rtt)
            audience = self._watchers(game)
            data = {"round": game["id"], "client_id": client.client_id}
            data.update({key: payload[key] for key in ("field", "piece", *LIMITS)})
        if type(payload.get("sent")) is int:
            # Returned to the sender, who measures client -> server -> client with it.
            data["sent"] = payload["sent"]
        self._service.game_bus.publish("rowstorm.field", data, audience=audience)
        # Restores the lobby entry after a short disconnect.
        self._playing(client.client_id, TITLE)
        return {"ok": True, "message": "ok"}

    def _repeated(self, player: dict, payload: dict) -> bool:
        """True for a request that was already carried out (retry after a timeout)."""
        nonce = payload.get("nonce")
        if not _matches(NONCE_PATTERN, nonce):
            raise ValueError("party_action_invalid")
        return nonce in player["nonces"]

    def _lines(self, client: PartyClient, payload: dict) -> dict:
        count = payload.get("count")
        if count not in ATTACK_ROWS or type(count) is not int:
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game, player = self._alive_locked(client, payload)
            if self._repeated(player, payload):
                return {"ok": True, "message": "ok"}
            player["nonces"].append(payload["nonce"])
            data = {"round": game["id"], "id": secrets.token_hex(6), "count": count,
                    "from": player["name"], "from_id": client.client_id}
            audience = self._watchers(game)
            dropped = self._garbage_for_bots_locked(game, client.client_id, count)
        self._service.game_bus.publish("rowstorm.lines", data, audience=audience)
        if dropped:
            self._changed()
        return {"ok": True, "message": "ok"}

    def _special(self, client: PartyClient, payload: dict) -> dict:
        kind, slot = payload.get("kind"), payload.get("target")
        if not isinstance(kind, str) or len(kind) != 1 or kind not in SPECIAL_CODES or type(slot) is not int:
            return {"ok": False, "message": "party_action_invalid"}
        field = payload.get("field")
        if kind == "s" and not _matches(FIELD_PATTERN, field):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game, player = self._alive_locked(client, payload)
            if self._repeated(player, payload):
                return {"ok": True, "message": "ok"}
            if self._clock() - player["special_at"] < SPECIAL_PAUSE_SECONDS:
                return {"ok": False, "message": "party_rate_limited"}
            found = next(((key, other) for key, other in game["players"].items()
                          if other["slot"] == slot and other["alive"]), None)
            if found is None:
                return {"ok": False, "message": "party_rowstorm_not_playing"}
            target_id, target = found
            event_id = secrets.token_hex(6)
            switching = kind == "s" and target_id != client.client_id and not target["bot"]
            if switching:
                if self._switch_busy_locked(game, client.client_id, target_id):
                    return {"ok": False, "message": "party_rowstorm_switch_busy"}
                game["switches"][target_id] = {"from": client.client_id, "id": event_id, "at": self._clock()}
            player["special_at"] = self._clock()
            player["nonces"].append(payload["nonce"])
            data = {"round": game["id"], "id": event_id, "kind": kind,
                    "from": player["name"], "from_id": client.client_id,
                    "to": target["name"], "to_id": target_id}
            audience = self._watchers(game)
            back = None
            dropped = False
            if target["bot"]:
                # A bot's field lives here: the effect (or the exchange) happens at once.
                if kind == "s":
                    back = target["sim"].switch(field)
                else:
                    target["sim"].apply(kind)
                dropped = self._bot_report_locked(game, target_id)
        # Everyone sees who did what; only the target acts on it.
        self._service.game_bus.publish("rowstorm.special", data, audience=audience)
        if switching:
            self._service.game_bus.publish(
                "rowstorm.switch", {"round": data["round"], "id": event_id, "field": field}, audience={target_id}
            )
        if back is not None:
            self._service.game_bus.publish(
                "rowstorm.switch_back", {"round": data["round"], "id": event_id, "field": back},
                audience={client.client_id},
            )
        if dropped:
            self._changed()
        return {"ok": True, "message": "ok", "id": event_id}

    def _switch_busy_locked(self, game: dict, sender: str, target: str) -> bool:
        now = self._clock()
        for key, pending in list(game["switches"].items()):
            if now - pending["at"] > SWITCH_EXPIRES_SECONDS:
                del game["switches"][key]
        involved = {key for key in game["switches"]} | {pending["from"] for pending in game["switches"].values()}
        return sender in involved or target in involved

    def _switch_back(self, client: PartyClient, payload: dict) -> dict:
        field = payload.get("field")
        if not _matches(FIELD_PATTERN, field):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game = self._current_locked(payload, "running")
            pending = game["switches"].get(client.client_id)
            if pending is None or pending["id"] != payload.get("id"):
                return {"ok": False, "message": "party_rowstorm_round_gone"}
            del game["switches"][client.client_id]
            data = {"round": game["id"], "id": pending["id"], "field": field}
        self._service.game_bus.publish("rowstorm.switch_back", data, audience={pending["from"]})
        return {"ok": True, "message": "ok"}

    # -- pause, stop and reset (LLNG-387) -------------------------------------
    def _may_steer_locked(self, client: PartyClient, game: dict) -> bool:
        return client.client_id == game["creator_id"] or self._service.is_manager(client)

    def _pause(self, client: PartyClient, payload: dict) -> dict:
        """Every client holds its own field still while the round is paused."""
        pause = payload.get("paused")
        if not isinstance(pause, bool):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game = self._current_locked(payload, "running")
            if client.client_id not in game["players"] and not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_rowstorm_not_playing"}
            changed = gameflow.set_paused(game, pause, self._clock(), client.nickname)
        if changed:
            self._changed()
        return {"ok": True, "message": "ok"}

    def _stop(self, client: PartyClient, payload: dict) -> dict:
        """End the round now: no places, nothing for the tournament."""
        with self._lock:
            game = self._current_locked(payload, "running")
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            for client_id in self._humans(game):
                self._cancel_switches_locked(game, client_id)
                self._playing(client_id, "")
            gameflow.clear(game, stopped=True)
            game["status"] = "finished"
        self._changed()
        return {"ok": True, "message": "ok"}

    def _reset(self, client: PartyClient, payload: dict) -> dict:
        """A new round at once (also the rematch): the players who stayed and those waiting."""
        with self._lock:
            game = self._current_locked(payload, "running", "finished")
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            stayed = {key: player for key, player in game["players"].items() if not player["left"]}
            joining = list(game["waiting"])
            # People come before bots when all places are taken.
            bots = [key for key, player in stayed.items() if player["bot"]]
            while bots and len(stayed) + len(joining) > MAX_PLAYERS:
                del stayed[bots.pop()]
            joining = joining[:MAX_PLAYERS - len(stayed)]
            if len(stayed) + len(joining) < 2 or not (joining or any(not p["bot"] for p in stayed.values())):
                return {"ok": False, "message": "party_rowstorm_too_few"}
            for client_id in list(game["players"]):
                self._cancel_switches_locked(game, client_id)
            players = {key: self._player(old["name"], old["slot"], bot=old["bot"]) for key, old in stayed.items()}
            taken = {player["slot"] for player in players.values()}
            free = [slot for slot in range(1, MAX_PLAYERS + 1) if slot not in taken]
            for client_id, slot in zip(joining, free):
                players[client_id] = self._player(game["waiting"].pop(client_id), slot)
            game["players"] = players
            game.update(id=secrets.token_hex(8), status="running", seed=secrets.randbelow(2**31), recorded=False,
                        switches={}, latency=deque(maxlen=200), **gameflow.fresh())
            game.pop("result_players", None)
            game_id, players = game["id"], self._humans(game)
            self._ready_bots_locked(game)
        for client_id in players:
            self._playing(client_id, TITLE)
            if not self._service.is_online(client_id):
                # Who is already gone drops out of the new round as well.
                self._later(OFFLINE_GRACE_SECONDS, lambda client_id=client_id: self._drop_if_still_offline(client_id, game_id))
        self._changed()
        self._schedule_bots(game_id)
        return {"ok": True, "message": "ok"}

    # -- end ----------------------------------------------------------------
    def _cancel_switches_locked(self, game: dict, client_id: str) -> None:
        for target, pending in list(game["switches"].items()):
            if client_id in (target, pending["from"]):
                del game["switches"][target]
                self._service.game_bus.publish(
                    "rowstorm.switch_cancel", {"round": game["id"], "id": pending["id"]}, audience={pending["from"]}
                )

    def _drop_locked(self, client_id: str) -> None:
        game = self._round
        if game is None or client_id not in game["players"]:
            return
        if game["status"] == "lobby":
            del game["players"][client_id]
            humans = self._humans(game)
            if not humans:
                # Bots alone do not keep a round open.
                self._round = None
            elif game["creator_id"] == client_id:
                game["creator_id"] = humans[0]
            return
        player = game["players"][client_id]
        if game["status"] != "running" or not player["alive"]:
            return
        alive = [key for key, other in game["players"].items() if other["alive"]]
        # Places count from the bottom: who drops out first is last.
        player.update(alive=False, place=len(alive))
        if not player["bot"]:
            self._playing(client_id, "")
            self._cancel_switches_locked(game, client_id)
        remaining = [key for key in alive if key != client_id]
        if len(remaining) <= 1 or all(game["players"][key]["bot"] for key in remaining):
            # Nobody watches bots play it out: they are placed by their score.
            ranked = sorted(remaining, key=lambda key: game["players"][key]["score"], reverse=True)
            for place, key in enumerate(ranked, start=1):
                game["players"][key]["place"] = place
                if not game["players"][key]["bot"]:
                    self._playing(key, "")
            game["status"] = "finished"

    def _topout(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            _game, player = self._alive_locked(client, payload)
            score = payload.get("score")
            if type(score) is int and 0 <= score <= LIMITS["score"][1]:
                player["score"] = score
            self._drop_locked(client.client_id)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _offline(self, client_id: str) -> None:
        with self._lock:
            if self._round is None or client_id not in self._round["players"]:
                return
            game_id = self._round["id"]
        self._later(OFFLINE_GRACE_SECONDS, lambda: self._drop_if_still_offline(client_id, game_id))

    def _drop_if_still_offline(self, client_id: str, game_id: str) -> None:
        if self._service.game_bus.closed or self._service.is_online(client_id):
            return
        with self._lock:
            if self._round is None or self._round["id"] != game_id or client_id not in self._round["players"]:
                return
            # Nobody drops out of a paused round (LLNG-405): windows are quiet then, and a
            # short break in a connection would end the round under the players' hands.
            waiting = self._round["status"] == "running" and gameflow.frozen(self._round, self._clock())
            if not waiting:
                self._drop_locked(client_id)
        if waiting:
            self._later(OFFLINE_GRACE_SECONDS, lambda: self._drop_if_still_offline(client_id, game_id))
            return
        self._changed()

    # -- tournaments (LLNG-346) ----------------------------------------------
    def _record(self, _client: PartyClient, payload: dict) -> dict:
        """Enter a finished duel into the waiting tournament match of both players."""
        with self._lock:
            game = self._current_locked(payload, "finished")
            last = gameflow.result_players(game)
            if game["recorded"]:
                return {"ok": False, "message": "party_rowstorm_already_recorded"}
            if game["stopped"]:
                return {"ok": False, "message": "party_rowstorm_no_match"}
            order = sorted(last, key=lambda key: last[key]["place"])
            if len(order) != 2 or len([key for key, player in last.items() if not player["bot"]]) != 2 or self._record_win(order[0], order[1]) is None:
                return {"ok": False, "message": "party_rowstorm_no_match"}
            game["recorded"] = True
        self._changed()
        return {"ok": True, "message": "ok"}
