"""Server side of the minigame Glowtrail (LLNG-382).

Light cycles on a square grid. The server owns the whole simulation: it moves
every bike one cell per tick (two while boosting), detects crashes and sends
the moves to all clients, which only draw them (in 3D). Clients send turns and
boosts; nothing a client reports about positions is trusted.
"""

from __future__ import annotations

import math
import random
import secrets
import threading
import time
from collections import deque
from typing import Callable

from src.core.party import gameflow
from src.core.party.identity import PartyClient
from src.core.party.service import PartyService

TITLE = "Glowtrail"
MAX_PLAYERS = 8
TICK_SECONDS = 1 / 12
COUNTDOWN_SECONDS = 3.0
BOOST_TICKS = 18
BOOST_RECHARGE_TICKS = 72
# A light wall is this many cells long; the tail end fades away behind the bike (LLNG-435).
# Counted in cells, so a boosting bike leaves a longer-lasting wall per second, not a shorter one.
TRAIL_CELLS = 120
# Food boxes (LLNG-528): lie around the arena, a bike that drives over one keeps its wall longer, and new ones keep
# appearing during the heat.
BOX_BONUS = 24
MAX_TRAIL_CELLS = 360
BOX_SPAWN_TICKS = 36
BOX_CLEARANCE = 5
# A crashed bike's wall dissolves quickly, this many cells per tick.
DEREZ_CELLS = 4
# Two turns may wait for the next tick, so a quick left-left U-turn works.
TURN_QUEUE = 2
DIRECTIONS = ((0, -1), (1, 0), (0, 1), (-1, 0))  # north, east, south, west; y grows downwards
BOT_NAMES = ("Vector", "Pulse", "Ion", "Flux", "Nyx", "Rho", "Quark")


def box_target(players: int) -> int:
    """How many food boxes lie around at the same time."""
    return 3 + max(2, players)


def arena_size(players: int) -> int:
    return min(80, 36 + 6 * max(2, players))


def _start_thread(target: Callable[[], None]) -> None:
    threading.Thread(target=target, daemon=True, name="party-glowtrail").start()


class PartyGlowtrail:
    """One round at a time, kept in memory; rematches keep the win count."""

    def __init__(
        self,
        service: PartyService,
        *,
        record_win: Callable[[str, str, str], str | None] = lambda _winner, _loser, _game: None,
        playing: Callable[[str, str], None] = lambda _client_id, _title: None,
        clock: Callable[[], float] = time.monotonic,
        start_loop: Callable[[Callable[[], None]], None] = _start_thread,
        rng: random.Random | None = None,
    ) -> None:
        self._service = service
        self._record_win = record_win
        self._playing = playing
        self._clock = clock
        self._start_loop = start_loop
        self._rng = rng or random.Random()
        self._lock = threading.RLock()
        self._round: dict | None = None
        for name, handler, manager_only in (
            ("glowtrail.state", self._state, False),
            ("glowtrail.create", self._create, False),
            ("glowtrail.join", self._join, False),
            ("glowtrail.leave", self._leave, False),
            ("glowtrail.giveup", self._give_up, False),
            ("glowtrail.add_bot", self._add_bot, False),
            ("glowtrail.remove_bot", self._remove_bot, False),
            ("glowtrail.start", self._start, False),
            ("glowtrail.rematch", self._rematch, False),
            ("glowtrail.turn", self._turn, False),
            ("glowtrail.boost", self._boost, False),
            ("glowtrail.pause", self._pause, False),
            ("glowtrail.stop", self._stop, False),
            ("glowtrail.reset", self._reset, False),
            ("glowtrail.record", self._record, True),
        ):
            service.register_game_action(name, handler, manager_only=manager_only)
        service.add_offline_listener(self._offline)

    # -- views --------------------------------------------------------------
    def _view_locked(self, *, trails: bool) -> dict | None:
        game = self._round
        if game is None:
            return None
        players = []
        for client_id, player in sorted(game["players"].items(), key=lambda item: item[1]["slot"]):
            entry = {key: player[key] for key in ("name", "slot", "bot", "alive", "place", "wins", "x", "y", "dir")}
            entry.update(client_id=client_id, boost=player["boost_left"] > 0, boost_ready=player["boost_wait"] == 0,
                         tail=player["trail_max"])
            if trails:
                entry["trail"] = [list(cell) for cell in player["trail"]]
            players.append(entry)
        now = self._clock()
        held = game["paused_at"] if gameflow.paused(game) else now
        countdown = max(0.0, game["start_at"] - held) if game["status"] == "countdown" else 0.0
        return {
            **gameflow.view(game, now),
            "id": game["id"], "status": game["status"], "creator_id": game["creator_id"], "size": game["size"],
            "tick": game["tick"], "tick_ms": round(TICK_SECONDS * 1000), "countdown_ms": round(countdown * 1000),
            "heat": game["heat"], "winner": game["winner"], "recorded": game["recorded"], "players": players,
            "boxes": [list(cell) for cell in sorted(game.get("boxes", ()))],
        }

    def _changed(self) -> None:
        with self._lock:
            view = self._view_locked(trails=False)
        self._service.game_bus.publish("glowtrail.round", {"round": view})

    def _state(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            return {
                "ok": True, "message": "ok", "round": self._view_locked(trails=True),
                "client_id": client.client_id, "can_manage": self._service.is_manager(client),
            }

    # -- lobby --------------------------------------------------------------
    def _current_locked(self, payload: dict, *statuses: str) -> dict:
        game = self._round
        if game is None or game["id"] != payload.get("round") or game["status"] not in statuses:
            raise ValueError("party_glowtrail_round_gone")
        return game

    @staticmethod
    def _player(name: str, slot: int, bot: bool = False) -> dict:
        return {
            "name": name, "slot": slot, "bot": bot, "alive": True, "place": 0, "wins": 0, "x": 0, "y": 0, "dir": 0,
            "trail": [], "trail_max": TRAIL_CELLS, "turns": deque(maxlen=TURN_QUEUE), "boost_left": 0, "boost_wait": 0,
        }

    def _free_slot_locked(self, game: dict) -> int:
        taken = {player["slot"] for player in game["players"].values()}
        free = [slot for slot in range(1, MAX_PLAYERS + 1) if slot not in taken]
        if not free:
            raise ValueError("party_glowtrail_full")
        return free[0]

    def _may_steer_locked(self, client: PartyClient, game: dict) -> bool:
        return client.client_id == game["creator_id"] or self._service.is_manager(client)

    def _create(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            if self._round is not None and self._round["status"] not in ("finished",):
                return {"ok": False, "message": "party_glowtrail_busy"}
            self._round = {
                "id": secrets.token_hex(8), "status": "lobby", "creator_id": client.client_id, "size": arena_size(2),
                "tick": 0, "start_at": 0.0, "heat": 0, "winner": "", "recorded": False, "grid": bytearray(),
                "players": {client.client_id: self._player(client.nickname, 1)}, **gameflow.fresh(),
            }
        self._changed()
        return {"ok": True, "message": "ok"}

    def _join(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "lobby", "finished")
            gameflow.keep_result(game)
            if client.client_id not in game["players"]:
                game["players"][client.client_id] = self._player(client.nickname, self._free_slot_locked(game))
        self._changed()
        return {"ok": True, "message": "ok"}

    def _leave(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            if self._round is None or self._round["id"] != payload.get("round"):
                return {"ok": False, "message": "party_glowtrail_round_gone"}
            self._drop_locked(client.client_id)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _add_bot(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "lobby", "finished")
            gameflow.keep_result(game)
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            slot = self._free_slot_locked(game)
            used = {player["name"] for player in game["players"].values()}
            name = next((name for name in BOT_NAMES if name not in used), f"Bot {slot}")
            game["players"][f"bot-{secrets.token_hex(4)}"] = self._player(name, slot, bot=True)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _remove_bot(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "lobby", "finished")
            gameflow.keep_result(game)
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
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            if len(game["players"]) < 2:
                return {"ok": False, "message": "party_glowtrail_too_few"}
            self._begin_locked(game)
            round_id, heat = game["id"], game["heat"]  # a reset may follow at once
        self._changed()
        self._start_loop(lambda: self._run(round_id, heat))
        return {"ok": True, "message": "ok"}

    def _rematch(self, client: PartyClient, payload: dict) -> dict:
        return self._restart(client, payload, ("finished",))

    def _reset(self, client: PartyClient, payload: dict) -> dict:
        """A new heat with the same riders; the win count starts again too (LLNG-387)."""
        return self._restart(client, payload, ("countdown", "running", "finished"), reset=True)

    def _restart(self, client: PartyClient, payload: dict, statuses: tuple[str, ...], *, reset: bool = False) -> dict:
        with self._lock:
            game = self._current_locked(payload, *statuses)
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            kept = gameflow.staying(game, self._service.is_online)
            if len(kept) < 2:
                return {"ok": False, "message": "party_glowtrail_too_few"}
            gameflow.seat(game, kept)
            if reset:
                for player in game["players"].values():
                    player["wins"] = 0
            self._begin_locked(game)
            round_id, heat = game["id"], game["heat"]  # a reset may follow at once
        self._changed()
        self._start_loop(lambda: self._run(round_id, heat))
        return {"ok": True, "message": "ok"}

    def _begin_locked(self, game: dict) -> None:
        """Place every bike on a ring, all driving clockwise, and start the countdown."""
        players = sorted(game["players"].values(), key=lambda player: player["slot"])
        size = arena_size(len(players))
        centre, radius = (size - 1) / 2, size * 0.33
        gameflow.clear(game)
        game.update(status="countdown", size=size, tick=0, start_at=self._clock() + COUNTDOWN_SECONDS,
                    heat=game["heat"] + 1, winner="", recorded=False, grid=bytearray(size * size))
        offset = self._rng.random() * math.tau
        for index, player in enumerate(players):
            angle = offset + math.tau * index / len(players)
            x, y = round(centre + radius * math.cos(angle)), round(centre + radius * math.sin(angle))
            tangent = (-math.sin(angle), math.cos(angle))
            direction = max(range(4), key=lambda d: DIRECTIONS[d][0] * tangent[0] + DIRECTIONS[d][1] * tangent[1])
            player.update(alive=True, place=0, x=x, y=y, dir=direction, trail=[(x, y)], trail_max=TRAIL_CELLS,
                          boost_left=0, boost_wait=0)
            player["turns"].clear()
            game["grid"][y * size + x] = player["slot"]
        game.update(boxes=set(), box_wait=BOX_SPAWN_TICKS)
        while len(game["boxes"]) < box_target(len(players)):
            if self._spawn_box_locked(game) is None:
                break
        for client_id, player in game["players"].items():
            if not player["bot"]:
                self._playing(client_id, TITLE)

    def _spawn_box_locked(self, game: dict) -> tuple[int, int] | None:
        """A food box on a free cell away from every bike; None when no place was found."""
        size = game["size"]
        heads = [(player["x"], player["y"]) for player in game["players"].values() if player["alive"]]
        for _attempt in range(60):
            x, y = self._rng.randrange(2, size - 2), self._rng.randrange(2, size - 2)
            if game["grid"][y * size + x] or (x, y) in game["boxes"]:
                continue
            if any(abs(x - hx) + abs(y - hy) < BOX_CLEARANCE for hx, hy in heads):
                continue
            game["boxes"].add((x, y))
            return x, y
        return None

    # -- input --------------------------------------------------------------
    def _driver_locked(self, client: PartyClient, payload: dict) -> dict:
        game = self._current_locked(payload, "countdown", "running")
        player = game["players"].get(client.client_id)
        if player is None or not player["alive"]:
            raise ValueError("party_glowtrail_not_playing")
        return player

    def _turn(self, client: PartyClient, payload: dict) -> dict:
        turn = {"left": -1, "right": 1}.get(payload.get("turn"))
        heading = payload.get("heading")  # steering by the map: index into DIRECTIONS
        if turn is None and heading not in (0, 1, 2, 3):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            player = self._driver_locked(client, payload)
            turns = player["turns"]
            if turn is None:
                # Measured from the direction after the waiting turns, which only the server
                # knows for sure. A full queue gives up its newest turn for this one. Straight
                # on needs no turn, and reversing would run into the own wall.
                if len(turns) == turns.maxlen:
                    turns.pop()
                turn = {1: 1, 3: -1}.get((int(heading) - player["dir"] - sum(turns)) % 4)
            if turn is not None:
                turns.append(turn)
        return {"ok": True, "message": "ok"}

    def _boost(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            player = self._driver_locked(client, payload)
            if player["boost_wait"] or player["boost_left"]:
                return {"ok": False, "message": "party_glowtrail_boost_empty"}
            player["boost_left"] = BOOST_TICKS
        return {"ok": True, "message": "ok"}

    # -- pause and stop (LLNG-387) -------------------------------------------
    def _pause(self, client: PartyClient, payload: dict) -> dict:
        pause = payload.get("paused")
        if not isinstance(pause, bool):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game = self._current_locked(payload, "countdown", "running")
            if client.client_id not in game["players"] and not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_glowtrail_not_playing"}
            changed = gameflow.set_paused(game, pause, self._clock(), client.nickname, shift=("start_at",))
        if changed:
            self._changed()
        return {"ok": True, "message": "ok"}

    def _stop(self, client: PartyClient, payload: dict) -> dict:
        """End the heat now: no winner, no win counted."""
        with self._lock:
            game = self._current_locked(payload, "countdown", "running")
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            gameflow.clear(game, stopped=True)
            game.update(status="finished", winner="")
            for client_id, player in game["players"].items():
                if not player["bot"]:
                    self._playing(client_id, "")
        self._changed()
        return {"ok": True, "message": "ok"}

    # -- simulation ---------------------------------------------------------
    def _run(self, round_id: str, heat: int) -> None:
        next_at = self._clock()
        while not self._service.game_bus.closed:
            next_at += TICK_SECONDS
            time.sleep(max(0.0, next_at - self._clock()))
            try:
                if not self.step(round_id, heat):
                    return
            except RuntimeError:  # the bus closed while the launcher shuts down
                return

    def step(self, round_id: str, heat: int) -> bool:
        """Advance one tick; False once this heat is over (ends the loop)."""
        with self._lock:
            game = self._round
            if game is None or game["id"] != round_id or game["heat"] != heat:
                return False
            if game["status"] in ("countdown", "running") and gameflow.frozen(game, self._clock()):
                return True
            if game["status"] == "countdown":
                if self._clock() < game["start_at"]:
                    return True
                game["status"] = "running"
                started = True
            else:
                started = False
            if game["status"] != "running":
                return False
            data, finished = self._advance_locked(game)
        if started:
            self._changed()
        self._service.game_bus.publish("glowtrail.tick", data)
        if finished:
            self._changed()
            return False
        return True

    def _advance_locked(self, game: dict) -> tuple[dict, bool]:
        size, grid = game["size"], game["grid"]
        alive = {key: player for key, player in game["players"].items() if player["alive"]}
        for player in alive.values():
            if player["bot"]:
                self._steer_bot(game, player)
            if player["turns"]:
                player["dir"] = (player["dir"] + player["turns"].popleft()) % 4
        moves: dict[str, list[list[int]]] = {str(player["slot"]): [] for player in alive.values()}
        crashed: set[str] = set()
        taken: list[list[int]] = []
        for substep in range(2):
            movers = {key: player for key, player in alive.items()
                      if key not in crashed and (substep == 0 or player["boost_left"] > 0)}
            targets: dict[str, tuple[int, int]] = {}
            for key, player in movers.items():
                dx, dy = DIRECTIONS[player["dir"]]
                targets[key] = (player["x"] + dx, player["y"] + dy)
            claimed: dict[tuple[int, int], int] = {}
            for cell in targets.values():
                claimed[cell] = claimed.get(cell, 0) + 1
            for key, (x, y) in targets.items():
                player = movers[key]
                if not (0 <= x < size and 0 <= y < size) or grid[y * size + x] or claimed[(x, y)] > 1:
                    crashed.add(key)
                    continue
                player.update(x=x, y=y)
                player["trail"].append((x, y))
                moves[str(player["slot"])].append([x, y])
                if (x, y) in game["boxes"]:
                    game["boxes"].discard((x, y))
                    player["trail_max"] = min(MAX_TRAIL_CELLS, player["trail_max"] + BOX_BONUS)
                    taken.append([x, y, player["slot"]])
            for key, (x, y) in targets.items():
                if key not in crashed:
                    grid[y * size + x] = movers[key]["slot"]
        for player in alive.values():
            if player["boost_left"]:
                player["boost_left"] -= 1
                if not player["boost_left"]:
                    player["boost_wait"] = BOOST_RECHARGE_TICKS
            elif player["boost_wait"]:
                player["boost_wait"] -= 1
        # Everyone who crashes in the same tick shares the place.
        for key in crashed:
            alive[key].update(alive=False, place=len(alive) - len(crashed) + 1)
            if not alive[key]["bot"]:
                self._playing(key, "")
        expired = self._expire_trails_locked(game)
        # New boxes keep appearing while the heat runs.
        appeared: list[list[int]] = []
        game["box_wait"] -= 1
        if game["box_wait"] <= 0:
            game["box_wait"] = BOX_SPAWN_TICKS
            if len(game["boxes"]) < box_target(len(game["players"])):
                spot = self._spawn_box_locked(game)
                if spot is not None:
                    appeared.append(list(spot))
        game["tick"] += 1
        remaining = [key for key in alive if key not in crashed]
        # The heat ends when one rider is left, or when every person is out and only bots are still riding.
        people_left = any(not game["players"][key]["bot"] for key in remaining)
        had_people = any(not player["bot"] for player in game["players"].values())
        finished = len(remaining) <= 1 or (had_people and not people_left)
        if finished:
            # Bots that outlast every person win nothing: no place, no win, no winner.
            if len(remaining) <= 1:
                for key in remaining:
                    player = game["players"][key]
                    player.update(place=1, wins=player["wins"] + 1)
                    game["winner"] = player["name"]
            for key in remaining:
                if not game["players"][key]["bot"]:
                    self._playing(key, "")
            game["status"] = "finished"
        data = {
            "round": game["id"], "heat": game["heat"], "tick": game["tick"], "moves": moves,
            "crashed": sorted(game["players"][key]["slot"] for key in crashed),
            "expired": expired, "box_taken": taken, "box_new": appeared,
            "boost": sorted(player["slot"] for key, player in alive.items() if player["boost_left"] and key not in crashed),
        }
        return data, finished

    def _expire_trails_locked(self, game: dict) -> dict[str, int]:
        """Let the oldest cells of every wall vanish; they stop being obstacles too.

        Returns how many cells each slot lost, so clients drop the same ones.
        """
        size, grid = game["size"], game["grid"]
        expired: dict[str, int] = {}
        for player in game["players"].values():
            trail = player["trail"]
            if player["alive"]:
                drop = len(trail) - player["trail_max"]
            else:
                # The crash site keeps one cell; the rest dissolves.
                drop = min(len(trail) - 1, DEREZ_CELLS)
            if drop <= 0:
                continue
            for x, y in trail[:drop]:
                grid[y * size + x] = 0
            del trail[:drop]
            expired[str(player["slot"])] = drop
        return expired

    def _free(self, game: dict, x: int, y: int) -> bool:
        size = game["size"]
        return 0 <= x < size and 0 <= y < size and not game["grid"][y * size + x]

    def _space(self, game: dict, x: int, y: int, limit: int = 120) -> int:
        """Free cells reachable from (x, y), counted up to ``limit``."""
        if not self._free(game, x, y):
            return 0
        seen, todo = {(x, y)}, [(x, y)]
        while todo and len(seen) < limit:
            cx, cy = todo.pop()
            for dx, dy in DIRECTIONS:
                cell = (cx + dx, cy + dy)
                if cell not in seen and self._free(game, *cell):
                    seen.add(cell)
                    todo.append(cell)
        return len(seen)

    def _steer_bot(self, game: dict, player: dict) -> None:
        """Pick the turn with the most room ahead, with a little randomness."""
        options = []
        for turn in (0, -1, 1):
            direction = (player["dir"] + turn) % 4
            dx, dy = DIRECTIONS[direction]
            x, y = player["x"] + dx, player["y"] + dy
            run = 0
            food = 0
            while run < 12 and self._free(game, x + dx * run, y + dy * run):
                if (x + dx * run, y + dy * run) in game["boxes"]:
                    food = 12 - run
                run += 1
            score = self._space(game, x, y) * 10 + run + (3 if turn == 0 else 0) + food * 4 + self._rng.random() * 4
            options.append((score, turn, run))
        _score, turn, run = max(options)
        if turn:
            player["turns"].clear()
            player["turns"].append(turn)
        if run >= 12 and not player["boost_wait"] and not player["boost_left"] and self._rng.random() < 0.04:
            player["boost_left"] = BOOST_TICKS

    # -- leaving ------------------------------------------------------------
    def _drop_locked(self, client_id: str, why: str = "left") -> None:
        game = self._round
        if game is None or client_id not in game["players"]:
            return
        if game["status"] in ("lobby", "finished"):
            gameflow.keep_result(game)
            del game["players"][client_id]
            humans = [key for key, player in game["players"].items() if not player["bot"]]
            if not game["players"] or (not humans and game["status"] == "finished"):
                # A finished round nobody is left in leaves the list (LLNG-403).
                self._round = None
            elif game["creator_id"] == client_id and humans:
                game["creator_id"] = humans[0]
            # Otherwise the creator keeps control and watches the bots.
            return
        # A running bike just keeps going straight until it crashes.
        game["players"][client_id]["turns"].clear()
        gameflow.mark_gone(game, client_id, why)

    def _give_up(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._round
            if (game is None or game["id"] != payload.get("round") or game["status"] not in ("countdown", "running")
                    or client.client_id not in game["players"]):
                return {"ok": False, "message": "party_glowtrail_round_gone"}
            self._give_up_locked(client.client_id)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _give_up_locked(self, client_id: str) -> None:
        """Bike and wall leave the running heat; the others ride on."""
        game = self._round
        player = game["players"].pop(client_id)
        for x, y in player["trail"]:
            game["grid"][y * game["size"] + x] = 0
        self._playing(client_id, "")
        humans = [key for key, other in game["players"].items() if not other["bot"]]
        if not humans:
            self._round = None
        elif game["creator_id"] == client_id:
            game["creator_id"] = humans[0]

    def _offline(self, client_id: str) -> None:
        with self._lock:
            if self._round is None or client_id not in self._round["players"]:
                return
            self._drop_locked(client_id, "offline")
        self._changed()

    # -- tournaments (LLNG-346) ----------------------------------------------
    def _record(self, _client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "finished")
            last = gameflow.result_players(game)
            if game["recorded"]:
                return {"ok": False, "message": "party_glowtrail_already_recorded"}
            if game["stopped"]:
                return {"ok": False, "message": "party_glowtrail_no_match"}
            humans = [key for key, player in last.items() if not player["bot"]]
            order = sorted(humans, key=lambda key: last[key]["place"])
            if (len(last) != 2 or len(order) != 2 or last[order[0]]["place"] == last[order[1]]["place"]
                    or self._record_win(order[0], order[1], TITLE) is None):
                return {"ok": False, "message": "party_glowtrail_no_match"}
            game["recorded"] = True
        self._changed()
        return {"ok": True, "message": "ok"}
