"""Server side of the minigame Turfline (LLNG-649): win ground by drawing a line out and back.

A round arena on a fine grid; every cell belongs to one player or to nobody. A
head drives on all the time and turns towards the heading its player asks for.
Outside the own ground it leaves a line; back home, everything the line and the
ground enclose is won. Who touches a line cuts it: its owner is out. The server
owns the whole simulation, clients only send headings and draw what they get.

Enclosed cells are found by filling from outside: cells the fill cannot reach
are inside. A line whose cells touch at least at their corners (one step is
shorter than a cell) stops a fill that moves along the four edges, so no
polygon clipping is needed.
"""

from __future__ import annotations

import math
import random
import secrets
import threading
import time
from typing import Callable

from src.core.party import gameflow
from src.core.party.identity import PartyClient
from src.core.party.service import PartyService

TITLE = "Turfline"
MAX_PLAYERS = 12
GRID = 150
CENTRE = GRID / 2
RADIUS = 73.0
TICK_SECONDS = 1 / 15
COUNTDOWN_SECONDS = 3.0
SPEED = 12.0 * TICK_SECONDS  # cells per tick, below one so a line has no holes
TURN = 3.8 * TICK_SECONDS  # radians per tick: a turning circle of about three cells
START_RADIUS = 4.5
HEAD_REACH = 1.2  # two heads this close have met
OWN_LINE_GRACE = 5  # the newest cells of the own line are still under the head
RESPAWN_TICKS = round(3 / TICK_SECONDS)
MINUTES = (3, 5, 10)
# A party event carries at most 16 KiB; long lists of changed cells are split.
RUNS_PER_EVENT = 900
BOT_NAMES = (
    "Vector", "Pulse", "Ion", "Flux", "Nyx", "Rho", "Quark", "Lumen", "Zed", "Mira", "Tau", "Kepler", "Vega",
    "Orin", "Sable", "Juno", "Pixel", "Echo", "Halo", "Rune",
)
# size: how far a bot drives out; line: cells after which it turns home; hunt: how far it goes for a line,
# and how often it takes the chance at all; nerve: how close a head may come to the own line.
TEMPERS = {
    "careful": {"size": (5, 10), "line": 34, "hunt": 6, "bold": 0.15, "nerve": 16},
    "greedy": {"size": (10, 17), "line": 62, "hunt": 6, "bold": 0.15, "nerve": 10},
    "hunter": {"size": (6, 12), "line": 46, "hunt": 13, "bold": 0.45, "nerve": 11},
}


def _arena() -> bytearray:
    inside = bytearray(GRID * GRID)
    for y in range(GRID):
        for x in range(GRID):
            if (x + 0.5 - CENTRE) ** 2 + (y + 0.5 - CENTRE) ** 2 <= RADIUS * RADIUS:
                inside[y * GRID + x] = 1
    return inside


INSIDE = _arena()
ARENA_CELLS = sum(INSIDE)


def cell_of(x: float, y: float) -> int:
    return min(GRID - 1, max(0, int(y))) * GRID + min(GRID - 1, max(0, int(x)))


def disc(x: float, y: float, radius: float) -> list[int]:
    cells = []
    for cy in range(max(0, int(y - radius)), min(GRID, int(y + radius) + 2)):
        for cx in range(max(0, int(x - radius)), min(GRID, int(x + radius) + 2)):
            index = cy * GRID + cx
            if INSIDE[index] and (cx + 0.5 - x) ** 2 + (cy + 0.5 - y) ** 2 <= radius * radius:
                cells.append(index)
    return cells


def enclosed(wall: set[int]) -> list[int]:
    """Cells inside the arena that cannot be reached from outside without crossing ``wall``."""
    if not wall:
        return []
    xs = [index % GRID for index in wall]
    ys = [index // GRID for index in wall]
    # One cell of room around the wall, so the fill gets everywhere outside it (also past the grid's edge).
    left, top = min(xs) - 1, min(ys) - 1
    width, height = max(xs) + 2 - left, max(ys) + 2 - top
    state = bytearray(width * height)  # 1 wall, 2 reached
    for index in wall:
        state[(index // GRID - top) * width + index % GRID - left] = 1
    todo = [0]
    state[0] = 2
    while todo:
        cell = todo.pop()
        x, y = cell % width, cell // width
        for other, fits in ((cell - 1, x > 0), (cell + 1, x < width - 1), (cell - width, y > 0),
                            (cell + width, y < height - 1)):
            if fits and not state[other]:
                state[other] = 2
                todo.append(other)
    result = []
    for cell, value in enumerate(state):
        if value != 2:
            x, y = cell % width + left, cell // width + top
            if 0 <= x < GRID and 0 <= y < GRID and INSIDE[y * GRID + x]:
                result.append(y * GRID + x)
    return result


def runs(cells: list[int]) -> list[int]:
    """Sorted cell numbers as flat [start, length, ...] pairs."""
    out: list[int] = []
    for index in sorted(cells):
        if out and out[-2] + out[-1] == index:
            out[-1] += 1
        else:
            out += [index, 1]
    return out


def grid_runs(grid: bytearray) -> list[int]:
    """The whole grid as flat [owner, length, ...] pairs, row after row."""
    out: list[int] = []
    for owner in grid:
        if out and out[-2] == owner:
            out[-1] += 1
        else:
            out += [owner, 1]
    return out


def turned(angle: float, want: float, limit: float = TURN) -> float:
    difference = (want - angle + math.pi) % math.tau - math.pi
    return (angle + max(-limit, min(limit, difference))) % math.tau


def _start_thread(target: Callable[[], None]) -> None:
    threading.Thread(target=target, daemon=True, name="party-turfline").start()


class PartyTurfline:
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
            ("turfline.state", self._state, False),
            ("turfline.create", self._create, False),
            ("turfline.join", self._join, False),
            ("turfline.leave", self._leave, False),
            ("turfline.add_bot", self._add_bot, False),
            ("turfline.remove_bot", self._remove_bot, False),
            ("turfline.configure", self._configure, False),
            ("turfline.start", self._start, False),
            ("turfline.rematch", self._rematch, False),
            ("turfline.steer", self._steer, False),
            ("turfline.pause", self._pause, False),
            ("turfline.stop", self._stop, False),
            ("turfline.reset", self._reset, False),
            ("turfline.record", self._record, True),
        ):
            service.register_game_action(name, handler, manager_only=manager_only)
        service.add_offline_listener(self._offline)

    # -- views --------------------------------------------------------------
    def _view_locked(self, *, full: bool) -> dict | None:
        game = self._round
        if game is None:
            return None
        players = []
        for client_id, player in sorted(game["players"].items(), key=lambda item: item[1]["slot"]):
            entry = {key: player[key] for key in ("name", "slot", "bot", "alive", "wins", "cells", "kills", "place")} | {"final": player.get("final", 0)}
            entry.update(client_id=client_id, x=round(player["x"], 2), y=round(player["y"], 2),
                         angle=round(player["angle"], 3), lived=round(player["lived"] * TICK_SECONDS))
            if full:
                entry["line"] = [list(point) for point in player["path"]]
            players.append(entry)
        now = self._clock()
        held = game["paused_at"] if gameflow.paused(game) else now
        countdown = max(0.0, game["start_at"] - held) if game["status"] == "countdown" else 0.0
        view = {
            **gameflow.view(game, now),
            "id": game["id"], "status": game["status"], "creator_id": game["creator_id"], "heat": game["heat"],
            "coop": game["coop"], "respawn": game["respawn"], "minutes": game["minutes"], "tick": game["tick"],
            "tick_ms": round(TICK_SECONDS * 1000), "countdown_ms": round(countdown * 1000),
            "left_ms": round(game["ticks_left"] * TICK_SECONDS * 1000), "winner": game["winner"],
            "winner_team": game["winner_team"], "recorded": game["recorded"], "grid": GRID, "radius": RADIUS,
            "arena": ARENA_CELLS, "players": players, "max_players": MAX_PLAYERS,
        }
        if full:
            view["ground"] = grid_runs(game["ground"])
        return view

    def _changed(self) -> None:
        with self._lock:
            view = self._view_locked(full=False)
        self._service.game_bus.publish("turfline.round", {"round": view})

    def _state(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            return {
                "ok": True, "message": "ok", "round": self._view_locked(full=True),
                "client_id": client.client_id, "can_manage": self._service.is_manager(client),
            }

    # -- lobby --------------------------------------------------------------
    def _current_locked(self, payload: dict, *statuses: str) -> dict:
        game = self._round
        if game is None or game["id"] != payload.get("round") or game["status"] not in statuses:
            raise ValueError("party_turfline_round_gone")
        return game

    @staticmethod
    def _player(name: str, slot: int, bot: bool = False) -> dict:
        return {
            "name": name, "slot": slot, "bot": bot, "auto": False, "alive": False, "wins": 0, "cells": 0, "kills": 0,
            "place": 0, "lived": 0, "x": CENTRE, "y": CENTRE, "angle": 0.0, "want": 0.0, "line": {}, "path": [],
            "back_in": 0, "plan": None, "temper": "careful", "input_seq": 0,
        }

    def _free_slot_locked(self, game: dict) -> int:
        taken = {player["slot"] for player in game["players"].values()}
        free = [slot for slot in range(1, MAX_PLAYERS + 1) if slot not in taken]
        if not free:
            raise ValueError("party_turfline_full")
        return free[0]

    def _may_steer_locked(self, client: PartyClient, game: dict) -> bool:
        return client.client_id == game["creator_id"] or self._service.is_manager(client)

    def _create(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            if self._round is not None and self._round["status"] != "finished":
                return {"ok": False, "message": "party_turfline_busy"}
            self._round = {
                "id": secrets.token_hex(8), "status": "lobby", "creator_id": client.client_id, "heat": 0,
                "coop": False, "respawn": True, "minutes": MINUTES[1], "tick": 0, "ticks_left": 0, "start_at": 0.0,
                "winner": "", "winner_team": "", "recorded": False, "ground": bytearray(GRID * GRID),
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

    def _add_bot(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "lobby", "finished")
            gameflow.keep_result(game)
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            slot = self._free_slot_locked(game)
            bot = self._player(self._bot_name(game), slot, bot=True)
            bot["temper"] = list(TEMPERS)[slot % len(TEMPERS)]
            game["players"][f"bot-{secrets.token_hex(4)}"] = bot
        self._changed()
        return {"ok": True, "message": "ok"}

    def _bot_name(self, game: dict) -> str:
        used = {player["name"] for player in game["players"].values()}
        free = [name for name in BOT_NAMES if name not in used]
        return self._rng.choice(free) if free else f"Bot {len(used) + 1}"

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

    def _configure(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "lobby", "finished")
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            changes = {}
            for key in ("coop", "respawn"):
                if key in payload:
                    if not isinstance(payload[key], bool):
                        return {"ok": False, "message": "party_action_invalid"}
                    changes[key] = payload[key]
            if "minutes" in payload:
                if payload["minutes"] not in MINUTES:
                    return {"ok": False, "message": "party_action_invalid"}
                changes["minutes"] = payload["minutes"]
            game.update(changes)
        self._changed()
        return {"ok": True, "message": "ok"}

    # -- starting -----------------------------------------------------------
    def _start(self, client: PartyClient, payload: dict) -> dict:
        return self._launch(client, payload, ("lobby",))

    def _rematch(self, client: PartyClient, payload: dict) -> dict:
        return self._launch(client, payload, ("finished",))

    def _reset(self, client: PartyClient, payload: dict) -> dict:
        """A new heat with the same players; the win count starts again too (LLNG-387)."""
        return self._launch(client, payload, ("countdown", "running", "finished"), reset=True)

    def _launch(self, client: PartyClient, payload: dict, statuses: tuple[str, ...], *, reset: bool = False) -> dict:
        with self._lock:
            game = self._current_locked(payload, *statuses)
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            gameflow.keep_result(game)
            kept = gameflow.staying(game, self._service.is_online)
            players = kept.values()
            if len(players) < 2:
                return {"ok": False, "message": "party_turfline_too_few"}
            if game["coop"] and not (any(p["bot"] for p in players) and any(not p["bot"] for p in players)):
                return {"ok": False, "message": "party_turfline_coop_needs_bots"}
            gameflow.seat(game, kept)
            if reset:
                for player in players:
                    player["wins"] = 0
            self._begin_locked(game)
            round_id, heat = game["id"], game["heat"]
        self._changed()
        self._start_loop(lambda: self._run(round_id, heat))
        return {"ok": True, "message": "ok"}

    def _begin_locked(self, game: dict) -> None:
        gameflow.clear(game)
        game.update(status="countdown", tick=0, start_at=self._clock() + COUNTDOWN_SECONDS, heat=game["heat"] + 1,
                    winner="", winner_team="", recorded=False, ground=bytearray(GRID * GRID),
                    ticks_left=round(game["minutes"] * 60 / TICK_SECONDS))
        players = sorted(game["players"].values(), key=lambda player: player["slot"])
        offset = self._rng.random() * math.tau
        for index, player in enumerate(players):
            angle = offset + math.tau * index / len(players)
            spot = (CENTRE + RADIUS * 0.6 * math.cos(angle), CENTRE + RADIUS * 0.6 * math.sin(angle))
            player.update(kills=0, place=0, lived=0, cells=0)
            self._spawn_locked(game, player, spot, {})
        for client_id, player in game["players"].items():
            if not player["bot"]:
                self._playing(client_id, TITLE)

    def _spawn_locked(self, game: dict, player: dict, spot: tuple[float, float], changes: dict) -> None:
        x, y = spot
        for index in disc(x, y, START_RADIUS):
            self._take_locked(game, index, player["slot"], changes)
        # Away from the middle of the arena would run into the wall; start towards it.
        angle = math.atan2(CENTRE - y, CENTRE - x) % math.tau
        player.update(alive=True, x=x, y=y, angle=angle, want=angle, line={}, path=[], back_in=0, plan=None)

    def _spawn_spot_locked(self, game: dict) -> tuple[float, float] | None:
        """A free place away from every head, line and, if possible, everyone's ground."""
        ground = game["ground"]
        best: tuple[float, tuple[float, float]] | None = None
        for _attempt in range(40):
            angle, reach = self._rng.random() * math.tau, math.sqrt(self._rng.random()) * (RADIUS - START_RADIUS - 2)
            x, y = CENTRE + reach * math.cos(angle), CENTRE + reach * math.sin(angle)
            cells = disc(x, y, START_RADIUS + 2)
            owned = sum(1 for index in cells if ground[index])
            near = False
            for other in game["players"].values():
                if other["alive"] and (math.hypot(other["x"] - x, other["y"] - y) < START_RADIUS * 3
                                       or any(index in other["line"] for index in cells)):
                    near = True
                    break
            if near:
                continue
            if not owned:
                return x, y
            if best is None or owned < best[0]:
                best = (owned, (x, y))
        return best[1] if best else None

    # -- ground -------------------------------------------------------------
    def _take_locked(self, game: dict, index: int, slot: int, changes: dict) -> None:
        ground = game["ground"]
        before = ground[index]
        if before == slot:
            return
        ground[index] = slot
        for player in game["players"].values():
            if player["slot"] == before:
                player["cells"] -= 1
            elif player["slot"] == slot:
                player["cells"] += 1
        changes[index] = slot

    def _clear_locked(self, game: dict, slot: int, changes: dict) -> None:
        for index, owner in enumerate(game["ground"]):
            if owner == slot:
                self._take_locked(game, index, 0, changes)

    def _capture_locked(self, game: dict, player: dict, changes: dict) -> None:
        slot, ground = player["slot"], game["ground"]
        wall = {index for index, owner in enumerate(ground) if owner == slot}
        wall.update(player["line"])
        # In co-op the team's ground is safe from each other: it is enclosed but not taken.
        friends = {other["slot"] for other in game["players"].values()
                   if other is not player and self._allies(game, player, other)}
        for index in enclosed(wall):
            if ground[index] not in friends:
                self._take_locked(game, index, slot, changes)
        player.update(line={}, path=[])

    # -- input --------------------------------------------------------------
    def _steer(self, client: PartyClient, payload: dict) -> dict:
        angle = payload.get("angle")
        if isinstance(angle, bool) or not isinstance(angle, (int, float)) or not math.isfinite(angle):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game = self._current_locked(payload, "countdown", "running")
            player = game["players"].get(client.client_id)
            if player is None:
                return {"ok": False, "message": "party_turfline_not_playing"}
            player["auto"] = False
            player.pop("gone", None)
            if gameflow.newer_input(player, payload):
                player["want"] = float(angle) % math.tau
        return {"ok": True, "message": "ok"}

    # -- pause and stop (LLNG-387) -------------------------------------------
    def _pause(self, client: PartyClient, payload: dict) -> dict:
        pause = payload.get("paused")
        if not isinstance(pause, bool):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game = self._current_locked(payload, "countdown", "running")
            if client.client_id not in game["players"] and not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_turfline_not_playing"}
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
            game.update(status="finished", winner="", winner_team="")
            self._quiet_locked(game)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _quiet_locked(self, game: dict) -> None:
        for client_id, player in game["players"].items():
            if not player["bot"]:
                self._playing(client_id, "")

    # -- leaving ------------------------------------------------------------
    def _leave(self, client: PartyClient, payload: dict) -> dict:
        """Before and after a heat the seat is freed; while it runs this gives up (LLNG-648)."""
        with self._lock:
            game = self._round
            if game is None or game["id"] != payload.get("round"):
                return {"ok": False, "message": "party_turfline_round_gone"}
            changes, dead = {}, []
            player = game["players"].get(client.client_id)
            if player is not None:
                if game["status"] in ("countdown", "running"):
                    self._clear_locked(game, player["slot"], changes)
                    dead.append(player["slot"])
                    self._playing(client.client_id, "")
                gameflow.keep_result(game)
                del game["players"][client.client_id]
                humans = [key for key, other in game["players"].items() if not other["bot"]]
                if not humans:
                    # Bots alone do not keep a game in the list (LLNG-403).
                    self._round = None
                elif game["creator_id"] == client.client_id:
                    game["creator_id"] = humans[0]
            data = self._tick_data_locked(game, changes, dead) if dead else []
        for part in data:
            self._service.game_bus.publish("turfline.tick", part)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _offline(self, client_id: str) -> None:
        with self._lock:
            game = self._round
            if game is None or client_id not in game["players"]:
                return
            if game["status"] in ("countdown", "running"):
                game["players"][client_id]["auto"] = True  # a bot drives until the player is back
                gameflow.mark_gone(game, client_id, "offline")
            else:
                gameflow.keep_result(game)
                del game["players"][client_id]
                humans = [key for key, other in game["players"].items() if not other["bot"]]
                if not humans:
                    self._round = None
                elif game["creator_id"] == client_id:
                    game["creator_id"] = humans[0]
        self._changed()

    # -- simulation ---------------------------------------------------------
    def _run(self, round_id: str, heat: int) -> None:
        next_at = self._clock()
        while not self._service.game_bus.closed:
            next_at = max(next_at + TICK_SECONDS, self._clock() - TICK_SECONDS)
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
            if game["status"] not in ("countdown", "running"):
                return False
            if gameflow.frozen(game, self._clock()):
                return True
            started = False
            if game["status"] == "countdown":
                if self._clock() < game["start_at"]:
                    return True
                game["status"] = "running"
                started = True
            data, finished, turnover = self._advance_locked(game)
        if started:
            self._changed()
        for part in data:
            self._service.game_bus.publish("turfline.tick", part)
        if finished or turnover:  # new names, kills, places, the end
            self._changed()  # the list of players: kills, places, the end
        return not finished

    def _allies(self, game: dict, a: dict, b: dict) -> bool:
        return game["coop"] and a["bot"] == b["bot"]

    def _advance_locked(self, game: dict) -> tuple[list[dict], bool, int]:
        changes: dict[int, int] = {}
        players = game["players"]
        alive = [player for player in players.values() if player["alive"]]
        dead: dict[int, str] = {}  # slot -> slot of whoever did it ("" for none)
        for player in alive:
            if player["bot"] or player["auto"]:
                self._drive_bot(game, player)
            player["angle"] = turned(player["angle"], player["want"])
            player["x"] += math.cos(player["angle"]) * SPEED
            player["y"] += math.sin(player["angle"]) * SPEED
            player["lived"] += 1

        def out(victim: dict, by: dict | None) -> None:
            if victim["slot"] not in dead:
                dead[victim["slot"]] = by["slot"] if by else 0
                if by is not None and by is not victim:
                    by["kills"] += 1

        for player in alive:
            if (player["x"] - CENTRE) ** 2 + (player["y"] - CENTRE) ** 2 > (RADIUS - 0.3) ** 2:
                out(player, None)
                continue
            index = cell_of(player["x"], player["y"])
            for other in alive:
                at = other["line"].get(index)
                if at is None:
                    continue
                if other is player:
                    if at < len(player["line"]) - OWN_LINE_GRACE:
                        out(player, player)
                elif not self._allies(game, player, other):
                    out(other, player)
        for number, a in enumerate(alive):
            for b in alive[number + 1:]:
                if self._allies(game, a, b) or math.hypot(a["x"] - b["x"], a["y"] - b["y"]) > HEAD_REACH:
                    continue
                a_home = game["ground"][cell_of(a["x"], a["y"])] == a["slot"]
                b_home = game["ground"][cell_of(b["x"], b["y"])] == b["slot"]
                if not a_home:
                    out(a, b if b_home else None)
                if not b_home:
                    out(b, a if a_home else None)
        for player in alive:
            if player["slot"] in dead:
                continue
            index = cell_of(player["x"], player["y"])
            if game["ground"][index] == player["slot"]:
                if player["line"]:
                    self._capture_locked(game, player, changes)
            else:
                player["line"].setdefault(index, len(player["line"]))
                player["path"].append((round(player["x"], 1), round(player["y"], 1)))
        for player in players.values():
            if player["alive"] and player["slot"] not in dead and not player["cells"]:
                out(player, None)
        for player in players.values():
            if player["slot"] in dead:
                player.update(alive=False, line={}, path=[], back_in=RESPAWN_TICKS, final=player["cells"])  # held when cut
                self._clear_locked(game, player["slot"], changes)
        returned = 0
        for player in players.values():
            if not player["alive"] and player["slot"] not in dead and (game["respawn"] or player["bot"] and game["coop"]):
                player["back_in"] -= 1
                if player["back_in"] <= 0:
                    spot = self._spawn_spot_locked(game)
                    if spot is None:
                        player["back_in"] = RESPAWN_TICKS
                        continue
                    if player["bot"]:
                        player["name"] = self._bot_name(game)
                        player.update(kills=0, lived=0)
                    self._spawn_locked(game, player, spot, changes)
                    returned += 1
        game["tick"] += 1
        game["ticks_left"] -= 1
        finished = self._check_end_locked(game)
        kills = [[slot, by] for slot, by in dead.items()]
        return self._tick_data_locked(game, changes, [slot for slot in dead], kills), finished, len(dead) + returned

    def _check_end_locked(self, game: dict) -> bool:
        players = list(game["players"].values())
        over = game["ticks_left"] <= 0
        if not game["respawn"]:
            standing = [player for player in players if player["alive"]]
            if game["coop"]:
                over = over or not any(not player["bot"] for player in standing)
            else:
                over = over or len(standing) <= 1 or not any(not player["bot"] for player in standing)
        if not over:
            return False
        ranking = sorted(players, key=lambda player: (player["alive"], player["cells"], player["kills"], player["lived"])
                         if not game["respawn"] else (player["cells"], player["kills"]), reverse=True)
        for place, player in enumerate(ranking, start=1):
            player["place"] = place
        if game["coop"]:
            people = sum(player["cells"] for player in players if not player["bot"])
            bots = sum(player["cells"] for player in players if player["bot"])
            game["winner_team"] = "players" if people > bots else "bots"
            winners = [player for player in players if not player["bot"]] if people > bots else []
            game["winner"] = ", ".join(player["name"] for player in winners)
        else:
            winners = ranking[:1]
            game["winner"] = winners[0]["name"] if winners else ""
        for player in winners:
            player["wins"] += 1
        game["status"] = "finished"
        self._quiet_locked(game)
        return True

    def _tick_data_locked(self, game: dict, changes: dict[int, int], dead: list[int],
                          kills: list[list[int]] | None = None) -> list[dict]:
        heads = [[p["slot"], round(p["x"], 2), round(p["y"], 2), round(p["angle"], 2), int(p["alive"]),
                  int(bool(p["line"])), p["cells"]] for p in game["players"].values()]
        by_owner: dict[int, list[int]] = {}
        for index, owner in changes.items():
            by_owner.setdefault(owner, []).append(index)
        parts: list[list] = [[]]
        size = 0
        for owner, cells in by_owner.items():
            pairs = runs(cells)
            for start in range(0, len(pairs), RUNS_PER_EVENT):
                chunk = pairs[start:start + RUNS_PER_EVENT]
                if size + len(chunk) > RUNS_PER_EVENT:
                    parts.append([])
                    size = 0
                parts[-1].append([owner, chunk])
                size += len(chunk)
        base = {"round": game["id"], "heat": game["heat"]}
        first = {**base, "tick": game["tick"], "left_ms": round(game["ticks_left"] * TICK_SECONDS * 1000),
                 "heads": heads, "ground": parts[0], "dead": dead, "kills": kills or []}
        return [first, *({**base, "at": game["tick"], "ground": part} for part in parts[1:])]

    # -- bots ---------------------------------------------------------------
    def _drive_bot(self, game: dict, player: dict) -> None:
        temper = TEMPERS[player["temper"]]
        plan = player["plan"] or {"state": "home", "points": [], "home": None, "think": 0}
        player["plan"] = plan
        x, y = player["x"], player["y"]
        at_home = game["ground"][cell_of(x, y)] == player["slot"]
        plan["think"] -= 1
        if at_home and not player["line"] and plan["state"] != "expand":
            self._plan_loop(game, player, temper)
        if plan["state"] != "home" and (len(player["line"]) > temper["line"] or (
                player["line"] and plan["think"] <= 0 and self._threatened(game, player, temper["nerve"]))):
            plan.update(state="home", home=None)
        if plan["think"] <= 0:
            plan["think"] = 5
            if len(player["line"]) < temper["line"] * 0.7:
                bold = plan["state"] == "attack" or self._rng.random() < temper["bold"]
                target = self._nearest_line(game, player, temper["hunt"]) if bold else None
                if target is not None:
                    plan.update(state="attack", points=[target])
                elif plan["state"] == "attack":
                    plan.update(state="home", home=None)
            if plan["state"] == "home":
                plan["home"] = self._nearest_ground(game, player)
        if plan["state"] in ("expand", "attack"):
            while plan["points"] and math.hypot(plan["points"][0][0] - x, plan["points"][0][1] - y) < 3.0:
                plan["points"].pop(0)
            if not plan["points"]:
                plan.update(state="home", home=None, think=0)
        if plan["state"] == "home":
            if plan["home"] is None:
                plan["home"] = self._nearest_ground(game, player)
            goal = plan["home"] or (CENTRE, CENTRE)
        else:
            goal = plan["points"][0]
        want = math.atan2(goal[1] - y, goal[0] - x)
        for bend in (0.0, 0.6, -0.6, 1.3, -1.3, 2.2, -2.2, math.pi):
            if self._clear_ahead(player, want + bend):
                want += bend
                break
        player["want"] = want % math.tau

    def _plan_loop(self, game: dict, player: dict, temper: dict) -> None:
        """Out in the direction with the most ground to win, a bend, and home."""
        x, y, ground = player["x"], player["y"], game["ground"]
        size = self._rng.uniform(*temper["size"])

        def worth(angle: float) -> float:
            score = self._rng.random()
            for share in (0.5, 1.0, 1.5):
                px, py = x + math.cos(angle) * size * share, y + math.sin(angle) * size * share
                if (px - CENTRE) ** 2 + (py - CENTRE) ** 2 > (RADIUS - 4) ** 2:
                    return score - 5
                score += ground[cell_of(px, py)] != player["slot"]
            return score

        angle = max((self._rng.random() * math.tau for _ in range(8)), key=worth)
        side = angle + self._rng.choice((-1, 1)) * math.pi / 2
        first = self._inside(x + math.cos(angle) * size, y + math.sin(angle) * size)
        second = self._inside(first[0] + math.cos(side) * size * 0.8, first[1] + math.sin(side) * size * 0.8)
        player["plan"].update(state="expand", points=[first, second], home=None, think=5)

    @staticmethod
    def _inside(x: float, y: float) -> tuple[float, float]:
        distance = math.hypot(x - CENTRE, y - CENTRE)
        if distance <= RADIUS - 5:
            return x, y
        share = (RADIUS - 5) / distance
        return CENTRE + (x - CENTRE) * share, CENTRE + (y - CENTRE) * share

    def _clear_ahead(self, player: dict, want: float) -> bool:
        """Drive ahead in thought: no wall and not across the own line."""
        x, y, angle = player["x"], player["y"], player["angle"]
        recent = len(player["line"]) - OWN_LINE_GRACE
        for _ in range(9):
            angle = turned(angle, want)
            x, y = x + math.cos(angle) * SPEED, y + math.sin(angle) * SPEED
            if (x - CENTRE) ** 2 + (y - CENTRE) ** 2 > (RADIUS - 1.2) ** 2:
                return False
            at = player["line"].get(cell_of(x, y))
            if at is not None and at < recent:
                return False
        return True

    def _threatened(self, game: dict, player: dict, nerve: float) -> bool:
        points = player["path"][::4]
        return any(
            math.hypot(other["x"] - px, other["y"] - py) < nerve
            for other in game["players"].values()
            if other is not player and other["alive"] and not self._allies(game, player, other)
            for px, py in points
        )

    def _nearest_line(self, game: dict, player: dict, reach: float) -> tuple[float, float] | None:
        best, found = reach, None
        for other in game["players"].values():
            if other is player or not other["alive"] or self._allies(game, player, other):
                continue
            for px, py in other["path"][::3]:
                distance = math.hypot(px - player["x"], py - player["y"])
                if distance < best:
                    best, found = distance, (px, py)
        return found

    def _nearest_ground(self, game: dict, player: dict) -> tuple[float, float] | None:
        """The closest own cell, searched ring by ring."""
        ground, slot = game["ground"], player["slot"]
        cx, cy = int(player["x"]), int(player["y"])
        for ring in range(1, GRID):
            best = None
            for dx in range(-ring, ring + 1):
                for px, py in ((cx + dx, cy - ring), (cx + dx, cy + ring), (cx - ring, cy + dx), (cx + ring, cy + dx)):
                    if 0 <= px < GRID and 0 <= py < GRID and ground[py * GRID + px] == slot:
                        distance = (px - cx) ** 2 + (py - cy) ** 2
                        if best is None or distance < best[0]:
                            best = (distance, (px + 0.5, py + 0.5))
            if best is not None:
                return best[1]
        return None

    # -- tournaments (LLNG-346) ----------------------------------------------
    def _record(self, _client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "finished")
            last = gameflow.result_players(game)
            if game["recorded"]:
                return {"ok": False, "message": "party_turfline_already_recorded"}
            humans = [key for key, player in last.items() if not player["bot"]]
            order = sorted(humans, key=lambda key: last[key]["place"])
            if (game["stopped"] or game["coop"] or len(last) != 2 or len(order) != 2
                    or self._record_win(order[0], order[1], TITLE) is None):
                return {"ok": False, "message": "party_turfline_no_match"}
            game["recorded"] = True
        self._changed()
        return {"ok": True, "message": "ok"}
