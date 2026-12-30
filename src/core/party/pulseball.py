"""Server side of the minigame Pulseball (LLNG-386): volleyball with glowing domes.

Two teams of one or two players each. The server owns the simulation and runs
it at 60 ticks per second (two physics substeps each) and sends a snapshot to
everyone 30 times a second on the game channel. Clients send only which keys
are held; they predict their own dome and extrapolate the rest with the same
physics (pulseball-physics.js mirrors the functions below operation for
operation, so both produce the same numbers).

Rules: the ball must not touch the floor on your side; a team may touch it at
most three times in a row. Every rally scores (rally point). First team to 11
with a lead of two wins, at 15 at the latest. The team that scored serves; the
ball hovers above the server until someone touches it or four seconds pass.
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

TITLE = "Pulseball"
MAX_PER_TEAM = 2
TICK_SECONDS = 1 / 60
SUBSTEPS = 2
SUBSTEP = TICK_SECONDS / SUBSTEPS
SEND_EVERY = 2  # snapshots at 30 per second
COUNTDOWN_SECONDS = 3.0
POINT_PAUSE_SECONDS = 1.2
SERVE_HOLD_SECONDS = 2.0
WIN_POINTS, WIN_LEAD, WIN_CAP = 11, 2, 15
# Match length chosen by the host before the start (LLNG-529); the lead of two stays, the hard cap is four above.
POINT_CHOICES = (11, 21, 25)
CAP_ABOVE = WIN_CAP - WIN_POINTS
MAX_TOUCHES = 3

# Physics in arena units: x from 0 to WIDTH, y upwards from the floor at 0.
WIDTH = 800.0
NET_X = 400.0
NET_HALF = 6.0
NET_HEIGHT = 150.0
BLOB_R = 38.0
BALL_R = 17.0
BLOB_SPEED = 360.0
JUMP_SPEED = 780.0
BLOB_GRAVITY = 2000.0
BALL_GRAVITY = 1000.0
HIT_SPEED = 680.0
MAX_BALL_SPEED = 900.0
WALL_BOUNCE = 0.9
NET_BOUNCE = 0.7
NET_TOP_TILT = 0.25
TOUCH_COOLDOWN = 12  # substeps before the same dome counts another touch
SERVE_HEIGHT = 300.0
# Bots stand this far behind the ball's landing spot, re-rolled after every
# touch: a little further makes flatter, harder shots, and the spread makes
# them miss now and then.
BOT_AIM = 16.0
BOT_AIM_SPREAD = 45.0
BOT_NAMES = ("Echo", "Nova", "Volt", "Zephyr", "Kite", "Orbit")


# -- physics (mirrored in pulseball-physics.js) ------------------------------
def blob_range(team: int) -> tuple[float, float]:
    if team == 0:
        return BLOB_R, NET_X - NET_HALF - BLOB_R
    return NET_X + NET_HALF + BLOB_R, WIDTH - BLOB_R


def step_blob(blob: dict, left: bool, right: bool, jump: bool, team: int, dt: float) -> None:
    blob["vx"] = ((1.0 if right else 0.0) - (1.0 if left else 0.0)) * BLOB_SPEED
    if jump and blob["y"] <= BLOB_R:
        blob["vy"] = JUMP_SPEED
    blob["vy"] = blob["vy"] - BLOB_GRAVITY * dt
    blob["y"] = blob["y"] + blob["vy"] * dt
    if blob["y"] < BLOB_R:
        blob["y"] = BLOB_R
        blob["vy"] = 0.0
    low, high = blob_range(team)
    blob["x"] = min(high, max(low, blob["x"] + blob["vx"] * dt))


def step_ball(ball: dict, dt: float) -> None:
    """Move the ball and bounce it off the side walls and the net."""
    if ball["frozen"]:
        return
    ball["vy"] = ball["vy"] - BALL_GRAVITY * dt
    ball["x"] = ball["x"] + ball["vx"] * dt
    ball["y"] = ball["y"] + ball["vy"] * dt
    if ball["x"] < BALL_R:
        ball["x"] = BALL_R
        ball["vx"] = abs(ball["vx"]) * WALL_BOUNCE
    elif ball["x"] > WIDTH - BALL_R:
        ball["x"] = WIDTH - BALL_R
        ball["vx"] = -abs(ball["vx"]) * WALL_BOUNCE
    # The net is a capsule from the floor to NET_HEIGHT.
    cy = min(NET_HEIGHT, max(0.0, ball["y"]))
    dx = ball["x"] - NET_X
    dy = ball["y"] - cy
    reach = BALL_R + NET_HALF
    distance_sq = dx * dx + dy * dy
    if distance_sq < reach * reach:
        distance = math.sqrt(distance_sq)
        if distance == 0.0:
            nx, ny = (-1.0 if ball["vx"] > 0.0 else 1.0), 0.0
        else:
            nx, ny = dx / distance, dy / distance
        ball["x"] = NET_X + nx * reach
        ball["y"] = cy + ny * reach
        if ny > 0.0 and abs(nx) < NET_TOP_TILT:
            # The rounded top always tips the ball to one side, so it cannot come to rest on the net.
            nx = NET_TOP_TILT if dx >= 0.0 else -NET_TOP_TILT
            ny = math.sqrt(1.0 - nx * nx)
        normal_speed = ball["vx"] * nx + ball["vy"] * ny
        if normal_speed < 0.0:
            ball["vx"] = ball["vx"] - (1.0 + NET_BOUNCE) * normal_speed * nx
            ball["vy"] = ball["vy"] - (1.0 + NET_BOUNCE) * normal_speed * ny


def collide(ball: dict, blob: dict) -> bool:
    """Bounce the ball off a dome; True when it was hit (moving towards the dome)."""
    dx = ball["x"] - blob["x"]
    dy = ball["y"] - blob["y"]
    reach = BLOB_R + BALL_R
    distance_sq = dx * dx + dy * dy
    if distance_sq >= reach * reach:
        return False
    distance = math.sqrt(distance_sq)
    nx, ny = (dx / distance, dy / distance) if distance > 0.0 else (0.0, 1.0)
    ball["x"] = blob["x"] + nx * reach
    ball["y"] = blob["y"] + ny * reach
    if (ball["vx"] - blob["vx"]) * nx + (ball["vy"] - blob["vy"]) * ny >= 0.0 and not ball["frozen"]:
        return False
    # A hit sends the ball away along the contact normal at a fixed speed, plus
    # some of the dome's own motion: predictable, so players can aim.
    ball["vx"] = nx * HIT_SPEED + blob["vx"] * 0.35
    ball["vy"] = ny * HIT_SPEED + max(0.0, blob["vy"]) * 0.3
    speed_sq = ball["vx"] * ball["vx"] + ball["vy"] * ball["vy"]
    if speed_sq > MAX_BALL_SPEED * MAX_BALL_SPEED:
        scale = MAX_BALL_SPEED / math.sqrt(speed_sq)
        ball["vx"] = ball["vx"] * scale
        ball["vy"] = ball["vy"] * scale
    ball["frozen"] = False
    return True


def landing_x(ball: dict, height: float, *, limit: int = 120, dt: float = 1 / 30) -> float:
    """Where the ball comes down to ``height``, ignoring the domes (for bots)."""
    if ball["frozen"]:
        return ball["x"]
    probe = dict(ball)
    for _ in range(limit):
        step_ball(probe, dt)
        if probe["y"] <= height and probe["vy"] < 0.0:
            break
    return probe["x"]


def _start_thread(target: Callable[[], None]) -> None:
    threading.Thread(target=target, daemon=True, name="party-pulseball").start()


class PartyPulseball:
    """One match at a time, kept in memory; rematches keep the team wins."""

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
        self._match: dict | None = None
        for name, handler, manager_only in (
            ("pulseball.state", self._state, False),
            ("pulseball.create", self._create, False),
            ("pulseball.join", self._join, False),
            ("pulseball.leave", self._leave, False),
            ("pulseball.giveup", self._give_up, False),
            ("pulseball.switch", self._switch, False),
            ("pulseball.add_bot", self._add_bot, False),
            ("pulseball.remove_bot", self._remove_bot, False),
            ("pulseball.configure", self._configure, False),
            ("pulseball.start", self._start, False),
            ("pulseball.rematch", self._rematch, False),
            ("pulseball.input", self._input, False),
            ("pulseball.pause", self._pause, False),
            ("pulseball.stop", self._stop, False),
            ("pulseball.reset", self._reset, False),
            ("pulseball.record", self._record, True),
        ):
            service.register_game_action(name, handler, manager_only=manager_only)
        service.add_offline_listener(self._offline)

    # -- views --------------------------------------------------------------
    def _snapshot_locked(self, game: dict) -> dict:
        ball = game["ball"]
        return {
            "round": game["id"], "heat": game["heat"], "tick": game["tick"], "phase": game["phase"],
            "score": list(game["score"]), "touches": list(game["touches"]), "serve": game["serve_team"],
            "ball": [round(ball["x"], 2), round(ball["y"], 2), round(ball["vx"], 2), round(ball["vy"], 2), ball["frozen"]],
            "blobs": {str(player["slot"]): [round(player["x"], 2), round(player["y"], 2), round(player["vx"], 2),
                                            round(player["vy"], 2)]
                      for player in game["players"].values()},
        }

    def _view_locked(self) -> dict | None:
        game = self._match
        if game is None:
            return None
        players = []
        for client_id, player in sorted(game["players"].items(), key=lambda item: item[1]["slot"]):
            entry = {key: player[key] for key in ("name", "slot", "team", "bot", "auto")}
            entry["client_id"] = client_id
            players.append(entry)
        now = self._clock()
        held = game["paused_at"] if gameflow.paused(game) else now
        countdown = max(0.0, game["start_at"] - held) if game["status"] == "countdown" else 0.0
        return {
            **gameflow.view(game, now),
            "id": game["id"], "status": game["status"], "creator_id": game["creator_id"], "heat": game["heat"],
            "wins": list(game["wins"]), "winner_team": game["winner_team"], "recorded": game["recorded"],
            "points": game["points"], "point_choices": list(POINT_CHOICES),
            "countdown_ms": round(countdown * 1000), "tick_ms": round(TICK_SECONDS * 1000), "players": players,
            "snapshot": self._snapshot_locked(game) if game["status"] != "lobby" else None,
        }

    def _changed(self) -> None:
        with self._lock:
            view = self._view_locked()
        self._service.game_bus.publish("pulseball.round", {"round": view})

    def _state(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            return {
                "ok": True, "message": "ok", "round": self._view_locked(),
                "client_id": client.client_id, "can_manage": self._service.is_manager(client),
            }

    # -- lobby --------------------------------------------------------------
    def _current_locked(self, payload: dict, *statuses: str) -> dict:
        game = self._match
        if game is None or game["id"] != payload.get("round") or game["status"] not in statuses:
            raise ValueError("party_pulseball_round_gone")
        return game

    @staticmethod
    def _player(name: str, slot: int, team: int, bot: bool = False) -> dict:
        return {
            "name": name, "slot": slot, "team": team, "bot": bot, "auto": False,
            "left": False, "right": False, "jump": False, "x": 0.0, "y": BLOB_R, "vx": 0.0, "vy": 0.0,
            "cooldown": 0, "target": 0.0, "noise": 0.0,
        }

    def _team_sizes_locked(self, game: dict) -> list[int]:
        sizes = [0, 0]
        for player in game["players"].values():
            sizes[player["team"]] += 1
        return sizes

    def _seat_locked(self, game: dict) -> tuple[int, int]:
        """A free slot and the smaller team."""
        sizes = self._team_sizes_locked(game)
        if min(sizes) >= MAX_PER_TEAM:
            raise ValueError("party_pulseball_full")
        team = 0 if sizes[0] <= sizes[1] else 1
        taken = {player["slot"] for player in game["players"].values()}
        return next(slot for slot in range(1, 2 * MAX_PER_TEAM + 1) if slot not in taken), team

    def _may_steer_locked(self, client: PartyClient, game: dict) -> bool:
        return client.client_id == game["creator_id"] or self._service.is_manager(client)

    def _create(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            if self._match is not None and self._match["status"] != "finished":
                return {"ok": False, "message": "party_pulseball_busy"}
            self._match = {
                "id": secrets.token_hex(8), "status": "lobby", "creator_id": client.client_id, "heat": 0,
                "start_at": 0.0, "tick": 0, "phase": "serve", "phase_until": 0.0, "score": [0, 0],
                "touches": [-1, 0], "serve_team": 0, "serve_turn": [0, 0], "server_slot": 0, "wins": [0, 0],
                "winner_team": -1, "recorded": False, "points": WIN_POINTS, "ball": self._ball(0.0),
                "players": {client.client_id: self._player(client.nickname, 1, 0)}, **gameflow.fresh(),
            }
        self._changed()
        return {"ok": True, "message": "ok"}

    def _configure(self, client: PartyClient, payload: dict) -> dict:
        """The host sets the match length before the start (or before a rematch)."""
        points = payload.get("points")
        if type(points) is not int or points not in POINT_CHOICES:
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game = self._current_locked(payload, "lobby", "finished")
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            game["points"] = points
        self._changed()
        return {"ok": True, "message": "ok"}

    def _join(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "lobby", "finished")
            gameflow.keep_result(game)
            if client.client_id not in game["players"]:
                slot, team = self._seat_locked(game)
                game["players"][client.client_id] = self._player(client.nickname, slot, team)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _switch(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "lobby", "finished")
            player = game["players"].get(client.client_id)
            if player is None:
                return {"ok": False, "message": "party_pulseball_not_playing"}
            other = 1 - player["team"]
            if self._team_sizes_locked(game)[other] >= MAX_PER_TEAM:
                return {"ok": False, "message": "party_pulseball_team_full"}
            player["team"] = other
        self._changed()
        return {"ok": True, "message": "ok"}

    def _leave(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            if self._match is None or self._match["id"] != payload.get("round"):
                return {"ok": False, "message": "party_pulseball_round_gone"}
            self._drop_locked(client.client_id)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _add_bot(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "lobby", "finished")
            gameflow.keep_result(game)
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            slot, team = self._seat_locked(game)
            used = {player["name"] for player in game["players"].values()}
            name = next((name for name in BOT_NAMES if name not in used), f"Bot {slot}")
            game["players"][f"bot-{secrets.token_hex(4)}"] = self._player(name, slot, team, bot=True)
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
        return self._begin(client, payload, ("lobby",))

    def _rematch(self, client: PartyClient, payload: dict) -> dict:
        return self._begin(client, payload, ("finished",))

    def _reset(self, client: PartyClient, payload: dict) -> dict:
        """The match from the start with the same teams; the win count starts again too (LLNG-387)."""
        return self._begin(client, payload, ("countdown", "running", "finished"), reset=True)

    def _begin(self, client: PartyClient, payload: dict, statuses: tuple[str, ...], *, reset: bool = False) -> dict:
        with self._lock:
            game = self._current_locked(payload, *statuses)
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            gameflow.keep_result(game)
            kept = gameflow.staying(game, self._service.is_online)
            if len({player["team"] for player in kept.values()}) < 2:
                return {"ok": False, "message": "party_pulseball_too_few"}
            gameflow.seat(game, kept)
            if reset:
                game["wins"] = [0, 0]
            gameflow.clear(game)
            game.update(status="countdown", start_at=self._clock() + COUNTDOWN_SECONDS, heat=game["heat"] + 1,
                        tick=0, score=[0, 0], winner_team=-1, recorded=False, serve_turn=[0, 0],
                        serve_team=self._rng.randrange(2))
            for player in game["players"].values():
                player["auto"] = False
                player.pop("gone", None)
            self._reset_rally_locked(game)
            for client_id, player in game["players"].items():
                if not player["bot"]:
                    self._playing(client_id, TITLE)
            heat = game["heat"]
        self._changed()
        self._start_loop(lambda: self._run(game["id"], heat))
        return {"ok": True, "message": "ok"}

    # -- rallies ------------------------------------------------------------
    @staticmethod
    def _ball(x: float) -> dict:
        return {"x": x, "y": SERVE_HEIGHT, "vx": 0.0, "vy": 0.0, "frozen": True}

    def _reset_rally_locked(self, game: dict) -> None:
        """Domes to their spots, the ball hovering above the next server."""
        for team in (0, 1):
            members = sorted((player for player in game["players"].values() if player["team"] == team),
                             key=lambda player: player["slot"])
            low, high = blob_range(team)
            for index, player in enumerate(members):
                share = (index + 1) / (len(members) + 1)
                player.update(x=low + (high - low) * share, y=BLOB_R, vx=0.0, vy=0.0, cooldown=0,
                              left=player["left"] and not player["bot"], right=player["right"] and not player["bot"],
                              noise=self._rng.gauss(0.0, BOT_AIM_SPREAD))
        team = game["serve_team"]
        members = sorted((player for player in game["players"].values() if player["team"] == team),
                         key=lambda player: player["slot"])
        server = members[game["serve_turn"][team] % len(members)]
        game["server_slot"] = server["slot"]
        game["ball"] = self._ball(server["x"])
        game["touches"] = [-1, 0]
        game["phase"] = "serve"
        game["phase_until"] = self._clock() + SERVE_HOLD_SECONDS

    def _point_locked(self, game: dict, team: int) -> None:
        game["score"][team] += 1
        if game["serve_team"] == team:
            game["serve_turn"][team] += 1
        game["serve_team"] = team
        game["phase"] = "point"
        game["phase_until"] = self._clock() + POINT_PAUSE_SECONDS
        game["point"] = team
        mine, theirs = game["score"][team], game["score"][1 - team]
        points = game.get("points", WIN_POINTS)
        if (mine >= points and mine - theirs >= WIN_LEAD) or mine >= points + CAP_ABOVE:
            game["status"] = "finished"
            game["winner_team"] = team
            game["wins"][team] += 1
            for client_id, player in game["players"].items():
                if not player["bot"]:
                    self._playing(client_id, "")

    # -- input --------------------------------------------------------------
    def _input(self, client: PartyClient, payload: dict) -> dict:
        keys = [payload.get(key) for key in ("left", "right", "jump")]
        if not all(isinstance(key, bool) for key in keys):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game = self._current_locked(payload, "countdown", "running")
            player = game["players"].get(client.client_id)
            if player is None:
                return {"ok": False, "message": "party_pulseball_not_playing"}
            if gameflow.newer_input(player, payload):
                player["left"], player["right"], player["jump"] = keys
            player["auto"] = False
            player.pop("gone", None)
        return {"ok": True, "message": "ok"}

    # -- pause and stop (LLNG-387) -------------------------------------------
    def _pause(self, client: PartyClient, payload: dict) -> dict:
        pause = payload.get("paused")
        if not isinstance(pause, bool):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game = self._current_locked(payload, "countdown", "running")
            if client.client_id not in game["players"] and not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_pulseball_not_playing"}
            changed = gameflow.set_paused(game, pause, self._clock(), client.nickname, shift=("start_at", "phase_until"))
        if changed:
            self._changed()
        return {"ok": True, "message": "ok"}

    def _stop(self, client: PartyClient, payload: dict) -> dict:
        """End the match now: no winner, nothing counts."""
        with self._lock:
            game = self._current_locked(payload, "countdown", "running")
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            gameflow.clear(game, stopped=True)
            game.update(status="finished", winner_team=-1)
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
            delay = next_at - self._clock()
            if delay < -0.25:  # fell far behind (suspended machine): do not race to catch up
                next_at = self._clock()
            time.sleep(max(0.0, delay))
            try:
                if not self.step(round_id, heat):
                    return
            except RuntimeError:  # the bus closed while the launcher shuts down
                return

    def step(self, round_id: str, heat: int) -> bool:
        """Advance one tick; False once this match is over (ends the loop)."""
        with self._lock:
            game = self._match
            if game is None or game["id"] != round_id or game["heat"] != heat:
                return False
            if game["status"] in ("countdown", "running") and gameflow.frozen(game, self._clock()):
                return True
            changed = False
            if game["status"] == "countdown":
                if self._clock() < game["start_at"]:
                    return True
                game["status"] = "running"
                game["phase_until"] = self._clock() + SERVE_HOLD_SECONDS
                changed = True
            if game["status"] != "running":
                return False
            game.pop("point", None)
            self._advance_locked(game)
            game["tick"] += 1
            finished = game["status"] == "finished"
            send = finished or "point" in game or game["tick"] % SEND_EVERY == 0
            data = self._snapshot_locked(game) if send else None
            if data is not None and "point" in game:
                data["point"] = game["point"]
        if changed:
            self._changed()
        if data is not None:
            self._service.game_bus.publish("pulseball.tick", data)
        if finished:
            self._changed()
            return False
        return True

    def _advance_locked(self, game: dict) -> None:
        now = self._clock()
        if game["phase"] == "point":
            if now >= game["phase_until"]:
                self._reset_rally_locked(game)
            return
        ball = game["ball"]
        if game["phase"] == "serve" and now >= game["phase_until"] and ball["frozen"]:
            ball["frozen"] = False  # nobody served: the ball drops
        players = sorted(game["players"].values(), key=lambda player: player["slot"])
        for player in players:
            if player["bot"] or player["auto"]:
                self._steer_bot(game, player)
        for _ in range(SUBSTEPS):
            for player in players:
                step_blob(player, player["left"], player["right"], player["jump"], player["team"], SUBSTEP)
                if player["cooldown"]:
                    player["cooldown"] -= 1
            step_ball(ball, SUBSTEP)
            for player in players:
                if collide(ball, player) and not player["cooldown"]:
                    player["cooldown"] = TOUCH_COOLDOWN
                    game["phase"] = "play"
                    team, count = game["touches"]
                    count = count + 1 if team == player["team"] else 1
                    game["touches"] = [player["team"], count]
                    for other in players:
                        other["noise"] = self._rng.gauss(0.0, BOT_AIM_SPREAD)
                    if count > MAX_TOUCHES:
                        self._point_locked(game, 1 - player["team"])
                        return
            if ball["y"] <= BALL_R:
                ball["y"] = BALL_R
                self._point_locked(game, 1 if ball["x"] < NET_X else 0)
                return

    def _steer_bot(self, game: dict, player: dict) -> None:
        """Run under the ball's landing spot, a little behind it, and jump when it is close."""
        team, ball = player["team"], game["ball"]
        towards_net = 1.0 if team == 0 else -1.0
        low, high = blob_range(team)
        if game["tick"] % 6 == player["slot"] % 6 or not player["target"]:
            spot = landing_x(ball, BLOB_R * 2 + BALL_R)
            mates = [mate for mate in game["players"].values() if mate["team"] == team]
            on_our_side = (spot < NET_X) == (team == 0)
            closest = min(mates, key=lambda mate: (abs(mate["x"] - spot), mate["slot"]))
            if game["phase"] == "serve" and ball["frozen"]:
                serving = game["server_slot"] == player["slot"]
                target = ball["x"] - towards_net * 10.0 if serving else player["x"]
            elif on_our_side and closest is player:
                target = spot - towards_net * (BOT_AIM + player["noise"])
            else:
                index = sorted(mates, key=lambda mate: mate["slot"]).index(player)
                target = low + (high - low) * (index + 1) / (len(mates) + 1)
            player["target"] = min(high, max(low, target))
        target = player["target"]
        player["left"] = player["x"] > target + 5.0
        player["right"] = player["x"] < target - 5.0
        close = abs(ball["x"] - player["x"]) < 70.0
        if ball["frozen"]:
            waited = game["phase_until"] - self._clock() < SERVE_HOLD_SECONDS - 0.7
            player["jump"] = game["server_slot"] == player["slot"] and waited and abs(ball["x"] - target) < 8.0
        else:
            player["jump"] = close and 110.0 < ball["y"] < 270.0 and ball["vy"] < 200.0

    # -- leaving ------------------------------------------------------------
    def _drop_locked(self, client_id: str, why: str = "left") -> None:
        game = self._match
        if game is None or client_id not in game["players"]:
            return
        if game["status"] in ("lobby", "finished"):
            gameflow.keep_result(game)
            del game["players"][client_id]
            humans = [key for key, player in game["players"].items() if not player["bot"]]
            if not humans:
                # Bots alone do not keep a game in the list (LLNG-403).
                self._match = None
            elif game["creator_id"] == client_id:
                game["creator_id"] = humans[0]
            return
        # Mid-match a bot takes over the dome until the player is back.
        game["players"][client_id]["auto"] = True
        self._playing(client_id, "")
        gameflow.mark_gone(game, client_id, why)

    def _give_up(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._match
            if (game is None or game["id"] != payload.get("round") or game["status"] not in ("countdown", "running")
                    or client.client_id not in game["players"]):
                return {"ok": False, "message": "party_pulseball_round_gone"}
            self._give_up_locked(client.client_id)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _give_up_locked(self, client_id: str) -> None:
        """A bot takes the place for the rest of the game."""
        game = self._match
        player = game["players"].pop(client_id)
        self._playing(client_id, "")
        humans = [other_id for other_id, other in game["players"].items() if not other["bot"]]
        if not humans:
            # Nobody is left who plays: the game ends here.
            self._match = None
            return
        bot_id = f"bot-{secrets.token_hex(4)}"
        player.update(bot=True, auto=False, name=f"{player['name']} (Bot)")
        game["players"][bot_id] = player
        if game["creator_id"] == client_id:
            game["creator_id"] = humans[0]

    def _offline(self, client_id: str) -> None:
        with self._lock:
            if self._match is None or client_id not in self._match["players"]:
                return
            self._drop_locked(client_id, "offline")
        self._changed()

    # -- tournaments (LLNG-346) ----------------------------------------------
    def _record(self, _client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "finished")
            last = gameflow.result_players(game)
            if game["recorded"]:
                return {"ok": False, "message": "party_pulseball_already_recorded"}
            humans = {player["team"]: key for key, player in last.items() if not player["bot"]}
            winner = game["winner_team"]
            if (len(last) != 2 or len(humans) != 2 or winner < 0
                    or self._record_win(humans[winner], humans[1 - winner], TITLE) is None):
                return {"ok": False, "message": "party_pulseball_no_match"}
            game["recorded"] = True
        self._changed()
        return {"ok": True, "message": "ok"}
