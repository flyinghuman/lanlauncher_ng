"""Server side of the minigame Arcfall (LLNG-390): artillery duels on a neon ridge.

Two to six turrets stand on a generated, destructible ridge. Turn by turn the
active player sets angle and power and fires a plasma charge; it flies under
gravity and the wind of this turn, which changes every turn. The server
computes the whole flight at once (projectile motion in small time steps),
carves the crater, applies blast and fall damage and sends the path, so every
window shows the same shot. Whoever still stands at the end wins the round.

Bonus crates (LLNG-399) hover over the ridge. A charge that flies through one
collects it for the shooter and flies on: other charges (a wide blast, one
that splits at the top of its arc, one that digs), a shield that soaks up
damage, or a repair. Players choose among the charges they own before firing.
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
# Charges: crater radius, damage in the middle, bonus for a direct hit; "parts" split at the apex.
WEAPONS = {
    "plasma": {"radius": BLAST_R, "damage": BLAST_DAMAGE, "direct": DIRECT_BONUS},
    "nova": {"radius": 72.0, "damage": 80, "direct": DIRECT_BONUS},
    "splitter": {"radius": 30.0, "damage": 34, "direct": 10, "parts": 3},
    "drill": {"radius": 64.0, "damage": 18, "direct": 0},
}
AMMO = {"nova": 1, "splitter": 1, "drill": 2}  # shots a crate holds; plasma never runs out
CRATE_WEIGHTS = {"nova": 3, "splitter": 3, "drill": 2, "shield": 3, "repair": 2}
CRATE_R = 20.0
MAX_CRATES = 3
CRATE_CHANCE = 0.5  # per turn, while fewer than MAX_CRATES hover
SHIELD_POINTS = 45
SHIELD_MAX = 90
REPAIR_HP = 35
SPLIT_SPREAD = 80.0  # sideways speed between the parts of a split charge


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
             angle: float, power: float, wind: float, *, step: float = STEP, samples: bool = True,
             crates: tuple[tuple[int, float, float], ...] = (), split: bool = False, wrap: bool = False) -> dict:
    """Fly one charge. ``targets`` are (slot, x, ground y) of standing turrets; the shooter is safe at first."""
    slot, sx, sy = shooter
    radians = math.radians(angle)
    speed = MAX_SPEED * power / 100.0
    x = sx + math.cos(radians) * BARREL
    y = sy + PIVOT + math.sin(radians) * BARREL
    return fly(terrain, targets, slot, x, y, math.cos(radians) * speed, math.sin(radians) * speed, wind,
               step=step, samples=samples, crates=crates, split=split, wrap=wrap)


def fly(terrain: list[float], targets: list[tuple[int, float, float]], slot: int, x: float, y: float,
        vx: float, vy: float, wind: float, *, step: float = STEP, samples: bool = True, safe: float = 0.15,
        crates: tuple[tuple[int, float, float], ...] = (), split: bool = False, wrap: bool = False) -> dict:
    """One charge from a point with a velocity until it hits, leaves the field or (``split``) tops its arc.

    ``crates`` are (id, x, y); the charge collects those it flies through and
    goes on (``taken``: id and flight time). ``safe`` is how long the charge
    cannot hit the turret that fired it.
    """
    path = [[round(x, 1), round(y, 1)]]
    elapsed, steps = 0.0, 0
    result = {"impact": None, "kind": "out", "hit": 0}
    taken: list[tuple[int, float]] = []
    left = list(crates)
    while elapsed < MAX_FLIGHT:
        vx += wind * step
        vy -= GRAVITY * step
        x += vx * step
        y += vy * step
        elapsed += step
        steps += 1
        if samples and steps % SAMPLE_EVERY == 0:
            path.append([round(x, 1), round(y, 1)])
        if wrap:
            x %= WIDTH  # out on one side, in on the other (LLNG-651)
        elif x < -60 or x > WIDTH + 60:
            break
        for crate in left:
            if (x - crate[1]) ** 2 + (y - crate[2]) ** 2 < CRATE_R ** 2:
                taken.append((crate[0], elapsed))
        if taken and left:
            left = [crate for crate in left if all(crate[0] != found for found, _at in taken)]
        for target, tx, ty in targets:
            if target == slot and elapsed < safe:
                continue
            if (x - tx) ** 2 + (y - ty - PIVOT * 0.8) ** 2 < (TURRET_R + 3) ** 2:
                result.update(impact=(x, y), kind="turret", hit=target)
                break
        if result["impact"] is not None:
            break
        if 0 <= x <= WIDTH and y <= ground(terrain, x):
            result.update(impact=(x, ground(terrain, x)), kind="ground")
            break
        if split and vy <= 0.0:
            result.update(kind="split")
            break
    if samples and result["impact"] is not None:
        path.append([round(result["impact"][0], 1), round(result["impact"][1], 1)])
    elif samples and result["kind"] == "split":
        path.append([round(x, 1), round(y, 1)])
    result.update(path=path, duration=elapsed, taken=taken, x=x, y=y, vx=vx, vy=vy)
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


def blast_damage(distance: float, direct: bool, weapon: str = "plasma") -> int:
    spec = WEAPONS[weapon]
    reach = spec["radius"] + TURRET_R
    if distance >= reach:
        return 0
    return round(spec["damage"] * (1 - distance / reach)) + (spec["direct"] if direct else 0)


def take_damage(player: dict, amount: int) -> None:
    """A shield soaks up damage first."""
    soaked = min(player["shield"], amount)
    player["shield"] -= soaked
    player["hp"] -= amount - soaked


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
        self._preview: list[float] | None = None
        for name, handler, manager_only in (
            ("arcfall.state", self._state, False),
            ("arcfall.create", self._create, False),
            ("arcfall.join", self._join, False),
            ("arcfall.leave", self._leave, False),
            ("arcfall.giveup", self._give_up, False),
            ("arcfall.add_bot", self._add_bot, False),
            ("arcfall.remove_bot", self._remove_bot, False),
            ("arcfall.configure", self._configure, False),
            ("arcfall.start", self._start, False),
            ("arcfall.rematch", self._rematch, False),
            ("arcfall.aim", self._aim, False),
            ("arcfall.fire", self._fire, False),
            ("arcfall.weapon", self._weapon, False),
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
            entry = {key: player[key] for key in ("name", "slot", "bot", "auto", "hp", "alive", "place", "wins", "angle",
                                                  "power", "weapon", "shield")}
            entry.update(client_id=client_id, x=round(player["x"], 1), y=round(player["y"], 1),
                         ammo={key: count for key, count in player["ammo"].items() if count > 0})
            players.append(entry)
        active = game["status"] == "running" and game["phase"] == "aim"
        return {
            **gameflow.view(game, now),
            "id": game["id"], "status": game["status"], "creator_id": game["creator_id"], "heat": game["heat"],
            "phase": game["phase"], "turn_slot": self._turn_player_locked(game)["slot"] if game["status"] == "running" else 0,
            "turn_id": game["turn_id"], "turn_left_ms": round(max(0.0, game["turn_ends"] - held) * 1000) if active else 0,
            "turn_ms": round(TURN_SECONDS * 1000), "wind": game["wind"], "wind_max": WIND_MAX,
            "winner": game["winner"], "recorded": game["recorded"], "players": players,
            "coop": game["coop"], "wrap": game["wrap"], "winner_team": game["winner_team"],
            "terrain": list(game["terrain"]), "world": [WIDTH, HEIGHT], "column": COLUMN,
            "crates": self._crates_view(game), "crate_r": CRATE_R,
        }

    @staticmethod
    def _crates_view(game: dict) -> list[list]:
        return [[crate["id"], crate["kind"], crate["x"], crate["y"]] for crate in game["crates"]]

    def _changed(self) -> None:
        with self._lock:
            view = self._view_locked()
        self._service.game_bus.publish("arcfall.round", {"round": view})

    def _state(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            result = {
                "ok": True, "message": "ok", "round": self._view_locked(),
                "client_id": client.client_id, "can_manage": self._service.is_manager(client),
            }
            if self._round is None:
                # No duel open: the window shows an empty ridge (its own generator, so the
                # games' random sequence does not depend on who looked at the window).
                if self._preview is None:
                    self._preview = generate_terrain(random.Random(390))
                result["preview"] = {"terrain": self._preview, "world": [WIDTH, HEIGHT], "column": COLUMN,
                                     "wind_max": WIND_MAX}
            return result

    # -- lobby --------------------------------------------------------------
    def _current_locked(self, payload: dict, *statuses: str) -> dict:
        game = self._round
        if game is None or game["id"] != payload.get("round") or game["status"] not in statuses:
            raise ValueError("party_arcfall_round_gone")
        return game

    @staticmethod
    def _player(name: str, slot: int, bot: bool = False) -> dict:
        return {"name": name, "slot": slot, "bot": bot, "auto": False, "hp": HP, "alive": True, "place": 0, "wins": 0,
                "x": 0.0, "y": 0.0, "angle": 45, "power": 60, "weapon": "plasma", "ammo": {}, "shield": 0}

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
                "wind": 0, "turn_ends": 0.0, "next_at": 0.0, "winner": "", "recorded": False, "coop": False, "winner_team": "",
                "wrap": False,
                "crates": [], "crate_seq": 0,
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
                return {"ok": False, "message": "party_arcfall_round_gone"}
            follow_up = self._drop_locked(client.client_id)
        self._changed()
        if follow_up:
            follow_up()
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

    def _configure(self, client: PartyClient, payload: dict) -> dict:
        """Cooperative mode (LLNG-517): all people play together against the bots, nobody hurts a team mate."""
        changes = {key: payload[key] for key in ("coop", "wrap") if key in payload}
        if not changes or not all(isinstance(value, bool) for value in changes.values()):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game = self._current_locked(payload, "lobby", "finished")
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            game.update(changes)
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
            gameflow.keep_result(game)
            kept = gameflow.staying(game, self._service.is_online)
            if len(kept) < 2:
                return {"ok": False, "message": "party_arcfall_too_few"}
            if game["coop"] and (all(player["bot"] for player in kept.values())
                                 or not any(player["bot"] for player in kept.values())):
                return {"ok": False, "message": "party_arcfall_coop_needs_bots"}
            gameflow.seat(game, kept)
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
                          angle=45 if x < WIDTH / 2 else 135, power=60, weapon="plasma", ammo={}, shield=0)
        game.update(status="running", heat=game["heat"] + 1, terrain=terrain, winner="", winner_team="", recorded=False,
                    order=[key for key, _player in sorted(game["players"].items(), key=lambda item: self._rng.random())],
                    turn=-1, crates=[], crate_seq=0)

    # -- turns --------------------------------------------------------------
    def _turn_player_locked(self, game: dict) -> dict:
        return game["players"][game["order"][game["turn"]]]

    def _next_turn_locked(self, game: dict, *, first: bool = False) -> Callable[[], None]:
        """Hand the turn on (or end the round); returns what to schedule once the lock is released."""
        alive = [key for key in game["order"] if game["players"].get(key, {}).get("alive")]
        if game["coop"] and not first and (
                not any(not game["players"][key]["bot"] for key in alive) or not any(game["players"][key]["bot"] for key in alive)):
            # One side is gone: the people win together, or the bots do.
            people_win = any(not game["players"][key]["bot"] for key in alive)
            game["winner_team"] = "players" if people_win else "bots"
            if people_win:
                names = []
                for player in game["players"].values():
                    if not player["bot"]:
                        player.update(place=1, wins=player["wins"] + 1)
                        names.append(player["name"])
                game["winner"] = ", ".join(names)
            game["status"] = "finished"
            for client_id, player in game["players"].items():
                if not player["bot"]:
                    self._playing(client_id, "")
            return lambda: None
        if not game["coop"] and not first and len(alive) <= 1:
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
        self._spawn_crate_locked(game)
        turn_id, round_id = game["turn_id"], game["id"]
        player = self._turn_player_locked(game)
        bot = player["bot"] or player["auto"]

        def schedule() -> None:
            self._later(TURN_SECONDS, lambda: self._turn_timeout(round_id, turn_id))
            if bot:
                self._later(BOT_DELAY_SECONDS, lambda: self._bot_turn(round_id, turn_id))

        return schedule

    def _spawn_crate_locked(self, game: dict) -> None:
        """Now and then a bonus crate appears in the air above the ridge."""
        if len(game["crates"]) >= MAX_CRATES or self._rng.random() >= CRATE_CHANCE:
            return
        x = self._rng.uniform(80.0, WIDTH - 80.0)
        y = min(HEIGHT - 90.0, ground(game["terrain"], x) + self._rng.uniform(110.0, 260.0))
        kinds = list(CRATE_WEIGHTS)
        kind = self._rng.choices(kinds, weights=[CRATE_WEIGHTS[key] for key in kinds])[0]
        game["crate_seq"] += 1
        game["crates"].append({"id": game["crate_seq"], "kind": kind, "x": round(x, 1), "y": round(y, 1)})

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
            player.pop("gone", None)
            data, follow_up = self._shoot_locked(game, client.client_id, *values)
        self._service.game_bus.publish("arcfall.shot", data)
        follow_up()
        return {"ok": True, "message": "ok"}

    def _weapon(self, client: PartyClient, payload: dict) -> dict:
        """Choose the charge for the next shots (any time, not only on the own turn)."""
        weapon = payload.get("weapon")
        if weapon not in WEAPONS:
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game = self._current_locked(payload, "running")
            player = game["players"].get(client.client_id)
            if player is None or not player["alive"]:
                raise ValueError("party_arcfall_not_playing")
            if weapon != "plasma" and player["ammo"].get(weapon, 0) <= 0:
                return {"ok": False, "message": "party_arcfall_no_ammo"}
            player["weapon"] = weapon
            data = {"round": game["id"], "slot": player["slot"], "weapon": weapon}
        self._service.game_bus.publish("arcfall.weapon", data)
        return {"ok": True, "message": "ok"}

    def _collect_locked(self, game: dict, player: dict, taken: list[tuple[int, float]]) -> list[list]:
        """Give the shooter what the charge flew through; returns [id, kind, seconds into the shot]."""
        pickups = []
        for crate_id, at in sorted(taken, key=lambda item: item[1]):
            crate = next((item for item in game["crates"] if item["id"] == crate_id), None)
            if crate is None:
                continue
            game["crates"].remove(crate)
            kind = crate["kind"]
            if kind == "shield":
                player["shield"] = min(SHIELD_MAX, player["shield"] + SHIELD_POINTS)
            elif kind == "repair":
                player["hp"] = min(HP, player["hp"] + REPAIR_HP)
            else:
                player["ammo"][kind] = player["ammo"].get(kind, 0) + AMMO[kind]
            pickups.append([crate_id, kind, round(at * 1000)])
        return pickups

    def _shoot_locked(self, game: dict, client_id: str, angle: int, power: int) -> tuple[dict, Callable[[], None]]:
        player = game["players"][client_id]
        player["angle"], player["power"] = angle, power
        weapon = player["weapon"] if player["weapon"] == "plasma" or player["ammo"].get(player["weapon"], 0) > 0 else "plasma"
        spec = WEAPONS[weapon]
        if weapon != "plasma":
            player["ammo"][weapon] -= 1
            if player["ammo"][weapon] <= 0:
                player["weapon"] = "plasma"  # used up: back to the standard charge
        targets = [(other["slot"], other["x"], other["y"]) for other in game["players"].values() if other["alive"]]
        crates = tuple((crate["id"], crate["x"], crate["y"]) for crate in game["crates"])
        shot = simulate(game["terrain"], targets, (player["slot"], player["x"], player["y"]), angle, power, game["wind"],
                        crates=crates, split=bool(spec.get("parts")), wrap=game["wrap"])
        taken = list(shot["taken"])
        parts = []
        if shot["kind"] == "split":
            # The parts fly on from the top of the arc, fanned out sideways; all of them
            # meet the ground as it was before the first of them lands.
            count = spec["parts"]
            for index in range(count):
                part = fly(game["terrain"], targets, player["slot"], shot["x"], shot["y"],
                           shot["vx"] + (index - (count - 1) / 2) * SPLIT_SPREAD, shot["vy"], game["wind"], safe=0.0, wrap=game["wrap"],
                           crates=tuple(crate for crate in crates if all(crate[0] != found for found, _at in taken)))
                taken += [(crate_id, shot["duration"] + at) for crate_id, at in part["taken"]]
                parts.append(part)
        pickups = self._collect_locked(game, player, taken)
        damage, deaths = [], []
        duration = shot["duration"] + max((part["duration"] for part in parts), default=0.0)

        def explode(flight: dict) -> list | None:
            if flight["impact"] is None:
                return None
            x, y = flight["impact"]
            carve(game["terrain"], x, y, spec["radius"])
            for other in game["players"].values():
                if not other["alive"] or (game["coop"] and other["bot"] == player["bot"] and other is not player):
                    continue  # the team mates are spared in cooperative mode
                hit = blast_damage(math.hypot(other["x"] - x, other["y"] + PIVOT * 0.8 - y), flight["hit"] == other["slot"], weapon)
                if hit:
                    take_damage(other, hit)
                    damage.append([other["slot"], hit])
            return [round(x, 1), round(y, 1), spec["radius"]]

        crater = explode(shot)
        part_views = [{"path": part["path"], "crater": explode(part), "kind": part["kind"], "hit": part["hit"]}
                      for part in parts]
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
                    take_damage(other, hurt)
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
        game["next_at"] = self._clock() + duration + AFTER_SHOT_SECONDS
        round_id, turn_id = game["id"], game["turn_id"]
        data = {
            "round": round_id, "heat": game["heat"], "turn_id": turn_id, "slot": player["slot"], "angle": angle,
            "power": power, "wind": game["wind"], "path": shot["path"], "kind": shot["kind"], "hit": shot["hit"],
            "crater": crater, "damage": damage, "falls": falls, "deaths": deaths,
            "hp": {str(other["slot"]): other["hp"] for other in game["players"].values()},
            "duration_ms": round(duration * 1000), "sample_ms": round(STEP * SAMPLE_EVERY * 1000, 3),
            "weapon": weapon, "parts": part_views, "part_ms": round(shot["duration"] * 1000), "pickups": pickups,
            "crates": self._crates_view(game),
            "shields": {str(other["slot"]): other["shield"] for other in game["players"].values()},
        }
        delay = duration + AFTER_SHOT_SECONDS
        return data, lambda: self._later(delay, lambda: self._after_flight(round_id, turn_id))

    # -- bots ---------------------------------------------------------------
    def aim_for(self, game: dict, shooter: dict, target: dict) -> tuple[int, int]:
        """Search angle and power that land next to the target (with this turn's wind)."""
        targets = [(other["slot"], other["x"], other["y"]) for other in game["players"].values() if other["alive"]]
        origin = (shooter["slot"], shooter["x"], shooter["y"])
        goal = (target["x"], target["y"] + PIVOT * 0.8)

        def miss(angle: int, power: int, step: float) -> float:
            shot = simulate(game["terrain"], targets, origin, angle, power, game["wind"], step=step, samples=False,
                            wrap=game.get("wrap", False))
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
            enemies = [key for key, other in game["players"].items() if other["alive"] and key != client_id
                       and not (game["coop"] and other["bot"] == shooter["bot"])]
            if not enemies:
                return
            # Nearer turrets are likelier targets.
            target_id = self._rng.choices(enemies, weights=[1 / (1 + abs(game["players"][key]["x"] - shooter["x"]))
                                                             for key in enemies])[0]
            # The search runs on a copy without the lock (LLNG-394): it takes a few hundred
            # simulated flights, and holding the lock meanwhile stalled every other action.
            snapshot = {"terrain": list(game["terrain"]), "wind": game["wind"], "wrap": game["wrap"],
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
            # Bots fire the strongest charge they have collected.
            shooter["weapon"] = next((key for key in ("nova", "splitter", "drill") if shooter["ammo"].get(key, 0) > 0), "plasma")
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
    def _drop_locked(self, client_id: str, why: str = "left") -> Callable[[], None] | None:
        game = self._round
        if game is None or client_id not in game["players"]:
            return None
        if game["status"] in ("lobby", "finished"):
            gameflow.keep_result(game)
            del game["players"][client_id]
            humans = [key for key, player in game["players"].items() if not player["bot"]]
            if not humans:
                # Bots alone do not keep a game in the list (LLNG-403).
                self._round = None
            elif game["creator_id"] == client_id:
                game["creator_id"] = humans[0]
            return None
        # Mid-round a bot aims for the player until they are back.
        game["players"][client_id]["auto"] = True
        self._playing(client_id, "")
        gameflow.mark_gone(game, client_id, why)
        if game["order"][game["turn"]] == client_id and game["phase"] == "aim":
            round_id, turn_id = game["id"], game["turn_id"]
            return lambda: self._later(BOT_DELAY_SECONDS, lambda: self._bot_turn(round_id, turn_id))
        return None

    def _give_up(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._round
            if (game is None or game["id"] != payload.get("round") or game["status"] not in ("running",)
                    or client.client_id not in game["players"]):
                return {"ok": False, "message": "party_arcfall_round_gone"}
            follow_up = self._give_up_locked(client.client_id)
        self._changed()
        if follow_up:
            follow_up()
        return {"ok": True, "message": "ok"}

    def _give_up_locked(self, client_id: str) -> Callable[[], None] | None:
        """The turret leaves the duel; the turns go on without it."""
        game = self._round
        index = game["order"].index(client_id)
        theirs = index == game["turn"]
        del game["players"][client_id]
        game["order"].pop(index)
        self._playing(client_id, "")
        humans = [key for key, other in game["players"].items() if not other["bot"]]
        if not humans:
            self._round = None
            return None
        if game["creator_id"] == client_id:
            game["creator_id"] = humans[0]
        if index <= game["turn"]:
            game["turn"] -= 1  # the next turn goes to who stood after them
        alive = [other for other in game["players"].values() if other["alive"]]
        over = (not any(not other["bot"] for other in alive) or not any(other["bot"] for other in alive)
                if game["coop"] else len(alive) <= 1)
        if over or (theirs and game["phase"] == "aim"):
            return self._next_turn_locked(game)
        return None

    def _offline(self, client_id: str) -> None:
        with self._lock:
            if self._round is None or client_id not in self._round["players"]:
                return
            follow_up = self._drop_locked(client_id, "offline")
        self._changed()
        if follow_up:
            follow_up()

    # -- tournaments (LLNG-346) ----------------------------------------------
    def _record(self, _client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "finished")
            last = gameflow.result_players(game)
            if game["recorded"]:
                return {"ok": False, "message": "party_arcfall_already_recorded"}
            humans = [key for key, player in last.items() if not player["bot"]]
            order = sorted(humans, key=lambda key: last[key]["place"] or 99)
            if (game["stopped"] or game["coop"] or not game["winner"] or len(last) != 2 or len(order) != 2
                    or self._record_win(order[0], order[1], TITLE) is None):
                return {"ok": False, "message": "party_arcfall_no_match"}
            game["recorded"] = True
        self._changed()
        return {"ok": True, "message": "ok"}
