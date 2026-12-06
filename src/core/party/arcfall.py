"""Server side of the minigame Arcfall (LLNG-390): artillery duels on a neon ridge.

Two to six turrets stand on a generated, destructible ridge. Turn by turn the
active player sets angle and power and fires a plasma charge; it flies under
gravity and the wind of this turn, which changes every turn. The server
computes the whole flight at once (projectile motion in small time steps),
carves the crater, applies blast and fall damage and sends the path, so every
window shows the same shot. Whoever still stands at the end wins the round.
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

TITLE = "Arcfall"
MAX_PLAYERS = 6
WIDTH, HEIGHT = 1200, 700
COLUMN = 4  # terrain resolution in world units
COLUMNS = WIDTH // COLUMN + 1
GRAVITY = 380.0
MAX_SPEED = 760.0  # launch speed at power 100
WIND_MAX = 110.0  # horizontal acceleration
STEP = 1 / 120
SAMPLE_EVERY = 4  # path samples at 30 per second
MAX_FLIGHT = 14.0
TURRET_R = 14.0
PIVOT = 12.0  # barrel pivot above the ground
BARREL = 22.0
BLAST_R = 44.0
BLAST_DAMAGE = 55
DIRECT_BONUS = 20
HP = 100
MIN_GROUND = 24.0
FALL_SAFE = 40.0
TURN_SECONDS = 30.0
AFTER_SHOT_SECONDS = 1.2
BOT_DELAY_SECONDS = 1.6
BOT_SPREAD = (2.0, 2.5)  # angle degrees, power points
BOT_NAMES = ("Howitzer", "Mortar", "Ballista", "Trebuchet", "Catapult")


# -- terrain and flight ----------------------------------------------------------
def generate_terrain(rng: random.Random) -> list[float]:
    base = rng.uniform(170.0, 250.0)
    waves = [(rng.uniform(60.0, 130.0), rng.uniform(1.0, 2.2), rng.uniform(0, math.tau)),
             (rng.uniform(20.0, 60.0), rng.uniform(3.0, 5.0), rng.uniform(0, math.tau)),
             (rng.uniform(5.0, 15.0), rng.uniform(8.0, 12.0), rng.uniform(0, math.tau))]
    heights = []
    for column in range(COLUMNS):
        share = column / (COLUMNS - 1)
        height = base + sum(amplitude * math.sin(share * cycles * math.tau + phase) for amplitude, cycles, phase in waves)
        heights.append(round(min(460.0, max(60.0, height)), 1))
    return heights


def ground(terrain: list[float], x: float) -> float:
    """Ground height at x, linear between the columns."""
    position = min(COLUMNS - 1.0, max(0.0, x / COLUMN))
    left = int(position)
    right = min(COLUMNS - 1, left + 1)
    share = position - left
    return terrain[left] * (1 - share) + terrain[right] * share


def simulate(terrain: list[float], targets: list[tuple[int, float, float]], shooter: tuple[int, float, float],
             angle: float, power: float, wind: float, *, step: float = STEP, samples: bool = True) -> dict:
    """Fly one charge. ``targets`` are (slot, x, ground y) of standing turrets; the shooter is safe at first."""
    slot, sx, sy = shooter
    radians = math.radians(angle)
    speed = MAX_SPEED * power / 100.0
    x = sx + math.cos(radians) * BARREL
    y = sy + PIVOT + math.sin(radians) * BARREL
    vx, vy = math.cos(radians) * speed, math.sin(radians) * speed
    path = [[round(x, 1), round(y, 1)]]
    elapsed, steps = 0.0, 0
    result = {"impact": None, "kind": "out", "hit": 0}
    while elapsed < MAX_FLIGHT:
        vx += wind * step
        vy -= GRAVITY * step
        x += vx * step
        y += vy * step
        elapsed += step
        steps += 1
        if samples and steps % SAMPLE_EVERY == 0:
            path.append([round(x, 1), round(y, 1)])
        if x < -60 or x > WIDTH + 60:
            break
        for target, tx, ty in targets:
            if target == slot and elapsed < 0.15:
                continue
            if (x - tx) ** 2 + (y - ty - PIVOT * 0.8) ** 2 < (TURRET_R + 3) ** 2:
                result.update(impact=(x, y), kind="turret", hit=target)
                break
        if result["impact"] is not None:
            break
        if 0 <= x <= WIDTH and y <= ground(terrain, x):
            result.update(impact=(x, ground(terrain, x)), kind="ground")
            break
    if samples and result["impact"] is not None:
        path.append([round(result["impact"][0], 1), round(result["impact"][1], 1)])
    result.update(path=path, duration=elapsed)
    return result


def carve(terrain: list[float], x: float, y: float, radius: float = BLAST_R) -> None:
    """Blow a round crater: the ground inside the circle (and above it) is gone."""
    first = max(0, math.ceil((x - radius) / COLUMN))
    last = min(COLUMNS - 1, math.floor((x + radius) / COLUMN))
    for column in range(first, last + 1):
        dx = column * COLUMN - x
        depth = math.sqrt(max(0.0, radius * radius - dx * dx))
        bottom = y - depth
        if terrain[column] > bottom:
            terrain[column] = round(max(MIN_GROUND, bottom), 1)


def blast_damage(distance: float, direct: bool) -> int:
    reach = BLAST_R + TURRET_R
    if distance >= reach:
        return 0
    return round(BLAST_DAMAGE * (1 - distance / reach)) + (DIRECT_BONUS if direct else 0)


def _start_timer(delay: float, callback: Callable[[], None]) -> None:
    timer = threading.Timer(delay, callback)
    timer.daemon = True
    timer.start()


class PartyArcfall:
    """One round at a time, kept in memory; rematches keep the win count."""

    def __init__(
        self,
        service: PartyService,
        *,
        record_win: Callable[[str, str, str], str | None] = lambda _winner, _loser, _game: None,
        playing: Callable[[str, str], None] = lambda _client_id, _title: None,
        clock: Callable[[], float] = time.monotonic,
        later: Callable[[float, Callable[[], None]], None] = _start_timer,
        rng: random.Random | None = None,
    ) -> None:
        self._service = service
        self._record_win = record_win
        self._playing = playing
        self._clock = clock
        self._later = later
        self._rng = rng or random.Random()
        self._lock = threading.RLock()
        self._round: dict | None = None
        for name, handler, manager_only in (
            ("arcfall.state", self._state, False),
            ("arcfall.create", self._create, False),
            ("arcfall.join", self._join, False),
            ("arcfall.leave", self._leave, False),
            ("arcfall.add_bot", self._add_bot, False),
            ("arcfall.remove_bot", self._remove_bot, False),
            ("arcfall.start", self._start, False),
            ("arcfall.rematch", self._rematch, False),
            ("arcfall.aim", self._aim, False),
            ("arcfall.fire", self._fire, False),
            ("arcfall.pause", self._pause, False),
            ("arcfall.stop", self._stop, False),
            ("arcfall.reset", self._reset, False),
            ("arcfall.record", self._record, True),
        ):
            service.register_game_action(name, handler, manager_only=manager_only)
        service.add_offline_listener(self._offline)

    # -- views --------------------------------------------------------------
    def _view_locked(self) -> dict | None:
        game = self._round
        if game is None:
            return None
        now = self._clock()
        held = game["paused_at"] if gameflow.paused(game) else now
        players = []
        for client_id, player in sorted(game["players"].items(), key=lambda item: item[1]["slot"]):
            entry = {key: player[key] for key in ("name", "slot", "bot", "auto", "hp", "alive", "place", "wins", "angle", "power")}
            entry.update(client_id=client_id, x=round(player["x"], 1), y=round(player["y"], 1))
            players.append(entry)
        active = game["status"] == "running" and game["phase"] == "aim"
        return {
            **gameflow.view(game, now),
            "id": game["id"], "status": game["status"], "creator_id": game["creator_id"], "heat": game["heat"],
            "phase": game["phase"], "turn_slot": self._turn_player_locked(game)["slot"] if game["status"] == "running" else 0,
            "turn_id": game["turn_id"], "turn_left_ms": round(max(0.0, game["turn_ends"] - held) * 1000) if active else 0,
            "turn_ms": round(TURN_SECONDS * 1000), "wind": game["wind"], "wind_max": WIND_MAX,
            "winner": game["winner"], "recorded": game["recorded"], "players": players,
            "terrain": list(game["terrain"]), "world": [WIDTH, HEIGHT], "column": COLUMN,
        }

    def _changed(self) -> None:
        with self._lock:
            view = self._view_locked()
        self._service.game_bus.publish("arcfall.round", {"round": view})

    def _state(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            return {
                "ok": True, "message": "ok", "round": self._view_locked(),
                "client_id": client.client_id, "can_manage": self._service.is_manager(client),
            }

    # -- lobby --------------------------------------------------------------
    def _current_locked(self, payload: dict, *statuses: str) -> dict:
        game = self._round
        if game is None or game["id"] != payload.get("round") or game["status"] not in statuses:
            raise ValueError("party_arcfall_round_gone")
        return game

    @staticmethod
    def _player(name: str, slot: int, bot: bool = False) -> dict:
        return {"name": name, "slot": slot, "bot": bot, "auto": False, "hp": HP, "alive": True, "place": 0, "wins": 0,
                "x": 0.0, "y": 0.0, "angle": 45, "power": 60}

    def _free_slot_locked(self, game: dict) -> int:
        taken = {player["slot"] for player in game["players"].values()}
        free = [slot for slot in range(1, MAX_PLAYERS + 1) if slot not in taken]
        if not free:
            raise ValueError("party_arcfall_full")
        return free[0]

    def _may_steer_locked(self, client: PartyClient, game: dict) -> bool:
        return client.client_id == game["creator_id"] or self._service.is_manager(client)

    def _create(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            if self._round is not None and self._round["status"] != "finished":
                return {"ok": False, "message": "party_arcfall_busy"}
            self._round = {
                "id": secrets.token_hex(8), "status": "lobby", "creator_id": client.client_id, "heat": 0,
                "terrain": generate_terrain(self._rng), "order": [], "turn": 0, "turn_id": 0, "phase": "aim",
                "wind": 0, "turn_ends": 0.0, "next_at": 0.0, "winner": "", "recorded": False,
                "players": {client.client_id: self._player(client.nickname, 1)}, **gameflow.fresh(),
            }
        self._changed()
        return {"ok": True, "message": "ok"}

    def _join(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "lobby")
            if client.client_id not in game["players"]:
                game["players"][client.client_id] = self._player(client.nickname, self._free_slot_locked(game))
        self._changed()
        return {"ok": True, "message": "ok"}

    def _leave(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            if self._round is None or self._round["id"] != payload.get("round"):
                return {"ok": False, "message": "party_arcfall_round_gone"}
            follow_up = self._drop_locked(client.client_id)
        self._changed()
        if follow_up:
            follow_up()
        return {"ok": True, "message": "ok"}

    def _add_bot(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "lobby", "finished")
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
        """A new ridge with the same turrets; the win count starts again too (LLNG-387)."""
        return self._begin(client, payload, ("running", "finished"), reset=True)

    def _begin(self, client: PartyClient, payload: dict, statuses: tuple[str, ...], *, reset: bool = False) -> dict:
        with self._lock:
            game = self._current_locked(payload, *statuses)
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            if len(game["players"]) < 2:
                return {"ok": False, "message": "party_arcfall_too_few"}
            if reset:
                for player in game["players"].values():
                    player["wins"] = 0
            gameflow.clear(game)
            self._setup_locked(game)
            for client_id, player in game["players"].items():
                if not player["bot"]:
                    self._playing(client_id, TITLE)
            follow_up = self._next_turn_locked(game, first=True)
        self._changed()
        follow_up()
        return {"ok": True, "message": "ok"}

    def _setup_locked(self, game: dict) -> None:
        """A new ridge, turrets spread over it on small flat pads, random turn order."""
        terrain = generate_terrain(self._rng)
        players = list(game["players"].values())
        self._rng.shuffle(players)
        share = (WIDTH - 120) / len(players)
        for index, player in enumerate(players):
            x = 60 + share * (index + 0.5) + self._rng.uniform(-share * 0.2, share * 0.2)
            height = ground(terrain, x)
            for column in range(max(0, math.floor((x - 18) / COLUMN)), min(COLUMNS - 1, math.ceil((x + 18) / COLUMN)) + 1):
                terrain[column] = round(height, 1)
            player.update(x=x, y=height, hp=HP, alive=True, place=0, auto=False,
                          angle=45 if x < WIDTH / 2 else 135, power=60)
        game.update(status="running", heat=game["heat"] + 1, terrain=terrain, winner="", recorded=False,
                    order=[key for key, _player in sorted(game["players"].items(), key=lambda item: self._rng.random())],
                    turn=-1)

    # -- turns --------------------------------------------------------------
    def _turn_player_locked(self, game: dict) -> dict:
        return game["players"][game["order"][game["turn"]]]

    def _next_turn_locked(self, game: dict, *, first: bool = False) -> Callable[[], None]:
        """Hand the turn on (or end the round); returns what to schedule once the lock is released."""
        alive = [key for key in game["order"] if game["players"].get(key, {}).get("alive")]
        if not first and len(alive) <= 1:
            for key in alive:
                player = game["players"][key]
                player.update(place=1, wins=player["wins"] + 1)
                game["winner"] = player["name"]
            game["status"] = "finished"
            for client_id, player in game["players"].items():
                if not player["bot"]:
                    self._playing(client_id, "")
            return lambda: None
        count = len(game["order"])
        for offset in range(1, count + 1):
            index = (game["turn"] + offset) % count
            key = game["order"][index]
            if key in game["players"] and game["players"][key]["alive"]:
                game["turn"] = index
                break
        game["turn_id"] += 1
        game["phase"] = "aim"
        game["wind"] = round(self._rng.uniform(-WIND_MAX, WIND_MAX))
        game["turn_ends"] = self._clock() + TURN_SECONDS
        turn_id, round_id = game["turn_id"], game["id"]
        player = self._turn_player_locked(game)
        bot = player["bot"] or player["auto"]

        def schedule() -> None:
            self._later(TURN_SECONDS, lambda: self._turn_timeout(round_id, turn_id))
            if bot:
                self._later(BOT_DELAY_SECONDS, lambda: self._bot_turn(round_id, turn_id))

        return schedule

    def _same_turn_locked(self, round_id: str, turn_id: int) -> dict | None:
        game = self._round
        if game is None or game["id"] != round_id or game["turn_id"] != turn_id or game["status"] != "running":
            return None
        return game

    def _wait_or_none(self, game: dict, deadline: float, retry: Callable[[], None]) -> bool:
        """True (and retried later) while paused or before the deadline."""
        now = self._clock()
        if gameflow.paused(game) or now < deadline:
            self._later(0.5 if gameflow.paused(game) else deadline - now, retry)
            return True
        return False

    def _turn_timeout(self, round_id: str, turn_id: int) -> None:
        if self._service.game_bus.closed:
            return
        with self._lock:
            game = self._same_turn_locked(round_id, turn_id)
            if game is None or game["phase"] != "aim":
                return
            if self._wait_or_none(game, game["turn_ends"], lambda: self._turn_timeout(round_id, turn_id)):
                return
            follow_up = self._next_turn_locked(game)  # too slow: the turn is lost
        self._changed()
        follow_up()

    def _after_flight(self, round_id: str, turn_id: int) -> None:
        if self._service.game_bus.closed:
            return
        with self._lock:
            game = self._same_turn_locked(round_id, turn_id)
            if game is None or game["phase"] != "flight":
                return
            if self._wait_or_none(game, game["next_at"], lambda: self._after_flight(round_id, turn_id)):
                return
            follow_up = self._next_turn_locked(game)
        self._changed()
        follow_up()

    # -- aiming and firing ----------------------------------------------------
    @staticmethod
    def _aim_values(payload: dict) -> tuple[int, int] | None:
        angle, power = payload.get("angle"), payload.get("power")
        if type(angle) is not int or type(power) is not int or not 0 <= angle <= 180 or not 5 <= power <= 100:
            return None
        return angle, power

    def _shooter_locked(self, client: PartyClient, payload: dict) -> tuple[dict, dict]:
        game = self._current_locked(payload, "running")
        player = game["players"].get(client.client_id)
        if player is None or not player["alive"]:
            raise ValueError("party_arcfall_not_playing")
        if game["order"][game["turn"]] != client.client_id or game["phase"] != "aim" or gameflow.paused(game):
            raise ValueError("party_arcfall_not_your_turn")
        return game, player

    def _aim(self, client: PartyClient, payload: dict) -> dict:
        values = self._aim_values(payload)
        if values is None:
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game, player = self._shooter_locked(client, payload)
            player["angle"], player["power"] = values
            data = {"round": game["id"], "slot": player["slot"], "angle": values[0], "power": values[1]}
        self._service.game_bus.publish("arcfall.aim", data)
        return {"ok": True, "message": "ok"}

    def _fire(self, client: PartyClient, payload: dict) -> dict:
        values = self._aim_values(payload)
        if values is None:
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game, player = self._shooter_locked(client, payload)
            player["auto"] = False
            data, follow_up = self._shoot_locked(game, client.client_id, *values)
        self._service.game_bus.publish("arcfall.shot", data)
        follow_up()
        return {"ok": True, "message": "ok"}

    def _shoot_locked(self, game: dict, client_id: str, angle: int, power: int) -> tuple[dict, Callable[[], None]]:
        player = game["players"][client_id]
        player["angle"], player["power"] = angle, power
        targets = [(other["slot"], other["x"], other["y"]) for other in game["players"].values() if other["alive"]]
        shot = simulate(game["terrain"], targets, (player["slot"], player["x"], player["y"]), angle, power, game["wind"])
        damage, deaths, crater = [], [], None
        if shot["impact"] is not None:
            x, y = shot["impact"]
            crater = [round(x, 1), round(y, 1), BLAST_R]
            carve(game["terrain"], x, y)
            for other in game["players"].values():
                if not other["alive"]:
                    continue
                hit = blast_damage(math.hypot(other["x"] - x, other["y"] + PIVOT * 0.8 - y), shot["hit"] == other["slot"])
                if hit:
                    other["hp"] -= hit
                    damage.append([other["slot"], hit])
        falls = []
        for other in game["players"].values():
            if not other["alive"]:
                continue
            below = ground(game["terrain"], other["x"])
            if other["y"] > below + 0.5:
                drop = other["y"] - below
                other["y"] = below
                if drop > FALL_SAFE:
                    hurt = round((drop - FALL_SAFE) / 3)
                    other["hp"] -= hurt
                    damage.append([other["slot"], hurt])
                falls.append([other["slot"], round(below, 1)])
        standing = sum(1 for other in game["players"].values() if other["alive"])
        dead = [other for other in game["players"].values() if other["alive"] and other["hp"] <= 0]
        for other in dead:
            other.update(alive=False, hp=0, place=standing - len(dead) + 1)
            deaths.append(other["slot"])
            if not other["bot"]:
                self._playing(next(key for key, value in game["players"].items() if value is other), "")
        game["phase"] = "flight"
        game["next_at"] = self._clock() + shot["duration"] + AFTER_SHOT_SECONDS
        round_id, turn_id = game["id"], game["turn_id"]
        data = {
            "round": round_id, "heat": game["heat"], "turn_id": turn_id, "slot": player["slot"], "angle": angle,
            "power": power, "wind": game["wind"], "path": shot["path"], "kind": shot["kind"], "hit": shot["hit"],
            "crater": crater, "damage": damage, "falls": falls, "deaths": deaths,
            "hp": {str(other["slot"]): other["hp"] for other in game["players"].values()},
            "duration_ms": round(shot["duration"] * 1000), "sample_ms": round(STEP * SAMPLE_EVERY * 1000, 3),
        }
        delay = shot["duration"] + AFTER_SHOT_SECONDS
        return data, lambda: self._later(delay, lambda: self._after_flight(round_id, turn_id))

    # -- bots ---------------------------------------------------------------
    def aim_for(self, game: dict, shooter: dict, target: dict) -> tuple[int, int]:
        """Search angle and power that land next to the target (with this turn's wind)."""
        targets = [(other["slot"], other["x"], other["y"]) for other in game["players"].values() if other["alive"]]
        origin = (shooter["slot"], shooter["x"], shooter["y"])
        goal = (target["x"], target["y"] + PIVOT * 0.8)

        def miss(angle: int, power: int, step: float) -> float:
            shot = simulate(game["terrain"], targets, origin, angle, power, game["wind"], step=step, samples=False)
            if shot["hit"] == target["slot"]:
                return 0.0
            if shot["impact"] is None or shot["hit"] == shooter["slot"]:
                return float("inf")
            return math.dist(shot["impact"], goal)

        right = target["x"] > shooter["x"]
        angles = range(15, 90, 5) if right else range(95, 170, 5)
        best = min(((miss(angle, power, 1 / 40), angle, power) for angle in angles for power in range(25, 101, 5)))
        _miss, angle, power = best
        refined = min(((miss(a, p, STEP), a, p) for a in range(angle - 4, angle + 5) for p in range(max(5, power - 4), min(100, power + 4) + 1)
                       if 0 <= a <= 180))
        return refined[1], refined[2]

    def _bot_turn(self, round_id: str, turn_id: int) -> None:
        if self._service.game_bus.closed:
            return
        with self._lock:
            game = self._same_turn_locked(round_id, turn_id)
            if game is None or game["phase"] != "aim":
                return
            if gameflow.paused(game):
                self._later(0.5, lambda: self._bot_turn(round_id, turn_id))
                return
            client_id = game["order"][game["turn"]]
            shooter = game["players"][client_id]
            if not (shooter["bot"] or shooter["auto"]):
                return
            enemies = [key for key, other in game["players"].items() if other["alive"] and key != client_id]
            # Nearer turrets are likelier targets.
            target_id = self._rng.choices(enemies, weights=[1 / (1 + abs(game["players"][key]["x"] - shooter["x"]))
                                                             for key in enemies])[0]
            # The search runs on a copy without the lock (LLNG-394): it takes a few hundred
            # simulated flights, and holding the lock meanwhile stalled every other action.
            snapshot = {"terrain": list(game["terrain"]), "wind": game["wind"],
                        "players": {key: dict(player) for key, player in game["players"].items()}}
        angle, power = self.aim_for(snapshot, snapshot["players"][client_id], snapshot["players"][target_id])
        with self._lock:
            game = self._same_turn_locked(round_id, turn_id)
            if game is None or game["phase"] != "aim":
                return
            if gameflow.paused(game):
                self._later(0.5, lambda: self._bot_turn(round_id, turn_id))
                return
            shooter = game["players"].get(client_id)
            if shooter is None or not (shooter["bot"] or shooter["auto"]):
                return  # the player came back while the bot was aiming
            angle = min(180, max(0, round(angle + self._rng.gauss(0, BOT_SPREAD[0]))))
            power = min(100, max(5, round(power + self._rng.gauss(0, BOT_SPREAD[1]))))
            data, follow_up = self._shoot_locked(game, client_id, angle, power)
        self._service.game_bus.publish("arcfall.shot", data)
        follow_up()

    # -- pause and stop (LLNG-387) -------------------------------------------
    def _pause(self, client: PartyClient, payload: dict) -> dict:
        pause = payload.get("paused")
        if not isinstance(pause, bool):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game = self._current_locked(payload, "running")
            if client.client_id not in game["players"] and not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_arcfall_not_playing"}
            changed = gameflow.set_paused(game, pause, self._clock(), client.nickname, shift=("turn_ends", "next_at"),
                                          resume_delay=0.0)
        if changed:
            self._changed()
        return {"ok": True, "message": "ok"}

    def _stop(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "running")
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            gameflow.clear(game, stopped=True)
            game.update(status="finished", winner="")
            game["turn_id"] += 1  # pending timers find nothing to do
            for client_id, player in game["players"].items():
                player["place"] = 0
                if not player["bot"]:
                    self._playing(client_id, "")
        self._changed()
        return {"ok": True, "message": "ok"}

    # -- leaving ------------------------------------------------------------
    def _drop_locked(self, client_id: str) -> Callable[[], None] | None:
        game = self._round
        if game is None or client_id not in game["players"]:
            return None
        if game["status"] in ("lobby", "finished"):
            del game["players"][client_id]
            humans = [key for key, player in game["players"].items() if not player["bot"]]
            if not game["players"]:
                self._round = None
            elif game["creator_id"] == client_id and humans:
                game["creator_id"] = humans[0]
            return None
        # Mid-round a bot aims for the player until they are back.
        game["players"][client_id]["auto"] = True
        self._playing(client_id, "")
        if game["order"][game["turn"]] == client_id and game["phase"] == "aim":
            round_id, turn_id = game["id"], game["turn_id"]
            return lambda: self._later(BOT_DELAY_SECONDS, lambda: self._bot_turn(round_id, turn_id))
        return None

    def _offline(self, client_id: str) -> None:
        with self._lock:
            if self._round is None or client_id not in self._round["players"]:
                return
            follow_up = self._drop_locked(client_id)
        self._changed()
        if follow_up:
            follow_up()

    # -- tournaments (LLNG-346) ----------------------------------------------
    def _record(self, _client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "finished")
            if game["recorded"]:
                return {"ok": False, "message": "party_arcfall_already_recorded"}
            humans = [key for key, player in game["players"].items() if not player["bot"]]
            order = sorted(humans, key=lambda key: game["players"][key]["place"] or 99)
            if (game["stopped"] or not game["winner"] or len(game["players"]) != 2 or len(order) != 2
                    or self._record_win(order[0], order[1], TITLE) is None):
                return {"ok": False, "message": "party_arcfall_no_match"}
            game["recorded"] = True
        self._changed()
        return {"ok": True, "message": "ok"}
