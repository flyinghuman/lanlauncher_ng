"""Server side of the minigame Skidfire (LLNG-389): top-down combat racing.

Two to eight cars race laps on a closed track seen from above. The server
owns the simulation (60 ticks per second, a snapshot 30 times a second on the
game channel); clients send held keys and item use, predict their own car with
the same car physics (skidfire-physics.js mirrors ``step_car`` and
``nearest``) and extrapolate the rest.

Item boxes on the track hand out one item at a time; it is fired forwards or
backwards: oil slick, mine, laser, homing missile, boost or shield. Cars
further back get the stronger items. Bots drive the centre line with their
own lane and use items when a target is in reach.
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

TITLE = "Skidfire"
MAX_PLAYERS = 8
TICK_SECONDS = 1 / 60
SEND_EVERY = 2  # snapshots at 30 per second
COUNTDOWN_SECONDS = 3.0
LAP_CHOICES = (1, 2, 3, 5)
FINISH_GRACE_TICKS = 25 * 60  # after the first car is home
WORLD_W, WORLD_H = 2400, 1600
TRACK_WIDTH = 150.0
# Checkpoints (LLNG-525): a lap counts only when the gates are driven through in order, so no corner or part of the
# track can be skipped. GATES - 1 gates spread over the track plus the start line; a gate is a circle on the centre line.
GATES = 8
GATE_RADIUS = TRACK_WIDTH * 0.8
TRACK_SPACING = 30.0
NEAREST_WINDOW = 10  # track points searched around the last one (the layouts keep other parts farther away)

# Car physics in world units (pixels) and seconds.
CAR_R = 16.0
ACCEL = 420.0
BOOST_ACCEL = 1.6
BRAKE = 760.0
REVERSE_ACCEL = 300.0
REVERSE_MAX = 150.0
COAST = 160.0
MAX_SPEED = 440.0
OFF_MAX = 170.0
OFF_DRAG = 900.0
BOOST_FACTOR = 1.45
STEER_RATE = 2.9
STEER_FULL_SPEED = 160.0
SPIN_RATE = 9.0
SPIN_DRAG = 2.5
WALL_BOUNCE = 0.35
# Two cars that touch (LLNG-407): how much of the closing speed bounces back, and
# how fast the tyres take away the sideways slide a push leaves behind.
CAR_BOUNCE = 0.3
SLIDE_GRIP = 5.0
BOT_POWER = 0.94

# Items.
ITEMS = ("oil", "mine", "laser", "missile", "boost", "shield")
LEADER_WEIGHTS = {"oil": 30, "mine": 30, "laser": 20, "missile": 0, "boost": 5, "shield": 15}
LAST_WEIGHTS = {"oil": 5, "mine": 5, "laser": 15, "missile": 35, "boost": 30, "shield": 10}
BOX_R = 20.0
BOX_RESPAWN_TICKS = 240
OIL_R = 30.0
OIL_TICKS = 15 * 60
MINE_R = 12.0
MINE_ARM_TICKS = 30
MINE_TICKS = 40 * 60
# Oil and mines land this far behind the car, outside the reach they trigger at.
OIL_DROP = CAR_R + OIL_R + 12.0
MINE_DROP = CAR_R + MINE_R + 12.0
LASER_RANGE = 520.0
MISSILE_SPEED = 640.0
MISSILE_TURN = 3.2
MISSILE_TICKS = 210
MISSILE_SAFE_TICKS = 20
BOOST_SECONDS = 1.5
SHIELD_SECONDS = 6.0
# kind -> (spin seconds, speed kept)
HITS = {"oil": (0.8, 0.8), "mine": (1.4, 0.25), "laser": (0.7, 0.5), "missile": (1.4, 0.2)}
BOT_NAMES = ("Torque", "Nitro", "Apex", "Drift", "Piston", "Volt", "Turbo")

TRACKS = {
    "loop": ("Neon Loop", ((350, 350), (1200, 250), (2050, 350), (2200, 800), (2050, 1250), (1550, 1350),
                           (1200, 1050), (850, 1350), (350, 1250), (200, 800))),
    "hook": ("Harbor Hook", ((300, 300), (900, 220), (1250, 550), (1600, 250), (2150, 320), (2200, 900),
                             (1750, 1000), (1950, 1380), (1150, 1400), (800, 1050), (300, 1300), (200, 750))),
    "delta": ("Delta Run", ((300, 1300), (700, 700), (1200, 250), (1700, 700), (2100, 1300), (1650, 1350),
                            (1200, 1050), (750, 1350))),
    "oval": ("Speedway Oval", ((450, 300), (950, 300), (1450, 300), (1950, 300), (2080, 550), (2200, 800),
                               (2080, 1050), (1950, 1300), (1450, 1300), (950, 1300), (450, 1300), (320, 1050),
                               (200, 800), (320, 550))),
    "kidney": ("Kidney Bend", ((300, 550), (700, 250), (950, 420), (1200, 600), (1450, 420), (1700, 250),
                               (2100, 550), (2120, 820), (2150, 1100), (1920, 1250), (1700, 1400), (1200, 1400),
                               (700, 1400), (480, 1250), (250, 1100), (280, 820))),
    "serpent": ("Serpent Pass", ((250, 400), (700, 250), (1100, 500), (1500, 250), (1750, 280), (2000, 300),
                                 (2200, 700), (2000, 1100), (1600, 1350), (1200, 1100), (800, 1350), (350, 1250),
                                 (250, 800))),
    "fortress": ("Fortress Walls", ((250, 250), (580, 250), (900, 250), (900, 550), (1200, 550), (1500, 550),
                                    (1500, 250), (1820, 250), (2150, 250), (2150, 620), (2150, 980), (2150, 1350),
                                    (1820, 1350), (1500, 1350), (1500, 1050), (1200, 1050), (900, 1050), (900, 1350),
                                    (580, 1350), (250, 1350), (250, 980), (250, 620))),
    "comet": ("Comet Tail", ((250, 800), (420, 600), (600, 400), (900, 350), (1200, 300), (1550, 380), (1900, 450),
                             (2200, 800), (1900, 1150), (1550, 1220), (1200, 1300), (900, 1250), (600, 1200),
                             (420, 1000))),
    "canyon": ("Canyon Switchback", ((300, 320), (750, 320), (1200, 320), (1650, 320), (2100, 320), (2100, 810),
                                     (2100, 1300), (1750, 1300), (1750, 980), (1750, 650), (1450, 650), (1450, 980),
                                     (1450, 1300), (1050, 1300), (1050, 980), (1050, 650), (750, 650), (750, 980),
                                     (750, 1300), (300, 1300), (300, 810))),
    "trident": ("Trident Peak", ((300, 1300), (300, 820), (300, 330), (600, 330), (640, 640), (680, 950),
                                 (1000, 950), (1030, 640), (1060, 330), (1340, 330), (1370, 640), (1400, 950),
                                 (1720, 950), (1760, 640), (1800, 330), (2100, 330), (2100, 820), (2100, 1300),
                                 (1650, 1300), (1200, 1300), (750, 1300))),
    "crown": ("Crown Circuit", ((300, 1300), (300, 880), (300, 450), (480, 300), (750, 620), (1050, 350),
                                (1350, 350), (1650, 620), (1920, 300), (2100, 450), (2100, 880), (2100, 1300),
                                (1650, 1300), (1200, 1300), (750, 1300))),
    "lagoon": ("Lagoon Ring", ((2240, 800), (2030, 1110), (1600, 1240), (1200, 1260), (800, 1240), (370, 1110),
                               (160, 800), (370, 490), (800, 360), (1200, 340), (1600, 360), (2030, 490))),
    "glacier": ("Glacier Slope", ((300, 1300), (300, 1000), (600, 680), (900, 350), (1300, 330), (1700, 320),
                                  (2100, 300), (2100, 650), (1800, 980), (1500, 1300), (1100, 1300), (700, 1300))),
    "orbit": ("Orbit Ring", ((2180, 800), (2080, 1070), (1810, 1280), (1420, 1400), (980, 1400), (590, 1280),
                             (320, 1070), (220, 800), (320, 530), (590, 320), (980, 200), (1420, 200), (1810, 320),
                             (2080, 530))),
    "chicane": ("Chicane Street", ((250, 300), (620, 300), (1000, 300), (1200, 450), (1400, 300), (1780, 300),
                                   (2150, 300), (2150, 650), (2150, 1000), (2150, 1350), (1780, 1350), (1400, 1350),
                                   (1200, 1200), (1000, 1350), (620, 1350), (250, 1350), (250, 1000), (250, 650))),
    "dogbone": ("Dogbone Drive", ((500, 250), (850, 400), (1200, 550), (1550, 400), (1900, 250), (2050, 520),
                                  (2200, 800), (2050, 1080), (1900, 1350), (1550, 1200), (1200, 1050), (850, 1200),
                                  (500, 1350), (350, 1080), (200, 800), (350, 520))),
    "mesa": ("Mesa Run", ((250, 1350), (400, 1000), (550, 650), (700, 300), (1200, 300), (1700, 300), (1850, 650),
                          (2000, 1000), (2150, 1350), (1680, 1350), (1200, 1350), (720, 1350))),
    "hairpin": ("Hairpin Heights", ((300, 1300), (300, 810), (300, 320), (750, 320), (1200, 320), (1650, 320),
                                    (2100, 320), (2100, 760), (1630, 760), (1170, 760), (700, 760), (700, 1020),
                                    (1170, 1020), (1630, 1020), (2100, 1020), (2100, 1300), (1650, 1300),
                                    (1200, 1300), (750, 1300))),
    "bay": ("Bay Circuit", ((300, 320), (750, 320), (1200, 320), (1650, 320), (2100, 320), (2100, 620), (1700, 630),
                            (1300, 630), (900, 640), (900, 960), (1300, 970), (1700, 970), (2100, 980), (2100, 1300),
                            (1650, 1300), (1200, 1300), (750, 1300), (300, 1300), (300, 810))),
    "arrow": ("Arrowhead", ((500, 300), (900, 300), (1300, 300), (1700, 490), (2100, 680), (2100, 920), (1700, 1110),
                            (1300, 1300), (900, 1300), (500, 1300), (300, 1100), (580, 800), (300, 500))),
    "wave": ("Wave Coast", ((250, 400), (650, 250), (1050, 450), (1450, 250), (1850, 450), (2200, 350), (2180, 800),
                            (2150, 1250), (1850, 1350), (1450, 1150), (1050, 1350), (650, 1150), (250, 1300),
                            (250, 850))),
    "starfall": ("Starfall", ((1200, 180), (1610, 440), (1870, 520), (2130, 610), (1870, 940), (1780, 1300),
                              (1490, 1280), (1200, 1250), (910, 1280), (620, 1300), (530, 940), (270, 610),
                              (530, 520), (790, 440))),
    "keyhole": ("Keyhole", ((1200, 1350), (750, 1350), (300, 1350), (300, 1000), (300, 650), (300, 300), (620, 300),
                            (950, 300), (1000, 650), (1400, 650), (1450, 300), (1780, 300), (2100, 300), (2100, 650),
                            (2100, 1000), (2100, 1350), (1650, 1350))),
}


# -- track geometry ------------------------------------------------------------
def build_track(controls) -> list[tuple[float, float]]:
    """A closed Catmull-Rom spline through the control points, one point about every 30 units."""
    points = []
    count = len(controls)
    for index in range(count):
        p0, p1, p2, p3 = controls[index - 1], controls[index], controls[(index + 1) % count], controls[(index + 2) % count]
        steps = max(2, math.ceil(math.dist(p1, p2) / TRACK_SPACING))
        for step in range(steps):
            t = step / steps
            t2, t3 = t * t, t * t * t
            points.append(tuple(round(0.5 * (2 * p1[k] + (-p0[k] + p2[k]) * t + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2
                                             + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3), 1) for k in (0, 1)))
    return points


def nearest(points, x: float, y: float, hint: int = -1) -> tuple[int, float]:
    """Index of the track segment closest to (x, y) and the distance to it; ``hint`` limits the search."""
    count = len(points)
    if hint < 0:
        candidates = range(count)
    else:
        candidates = [(hint + offset) % count for offset in range(-NEAREST_WINDOW, NEAREST_WINDOW + 1)]
    best, best_sq = 0, float("inf")
    for index in candidates:
        ax, ay = points[index]
        bx, by = points[(index + 1) % count]
        dx, dy = bx - ax, by - ay
        length_sq = dx * dx + dy * dy
        t = ((x - ax) * dx + (y - ay) * dy) / length_sq if length_sq > 0 else 0.0
        t = min(1.0, max(0.0, t))
        px, py = ax + dx * t - x, ay + dy * t - y
        distance_sq = px * px + py * py
        if distance_sq < best_sq:
            best, best_sq = index, distance_sq
    return best, math.sqrt(best_sq)


def gate_index(count: int, number: int) -> int:
    """Track point of gate ``number`` (1 .. GATES - 1); ``GATES`` is the start line (point 0)."""
    return (number * count // GATES) % count


def tangent(points, index: int) -> float:
    ax, ay = points[index % len(points)]
    bx, by = points[(index + 1) % len(points)]
    return math.atan2(by - ay, bx - ax)


def wrap_angle(angle: float) -> float:
    if angle > math.pi:
        angle -= 2 * math.pi
    elif angle <= -math.pi:
        angle += 2 * math.pi
    return angle


# -- car physics (mirrored in skidfire-physics.js) -------------------------------
def step_car(car: dict, throttle: bool, brake: bool, steer: int, off_track: bool, dt: float) -> None:
    limit = (OFF_MAX if off_track else MAX_SPEED) * car["power"]
    boosting = car["boost"] > 0
    if boosting:
        limit = limit * BOOST_FACTOR
        car["boost"] = car["boost"] - dt
    if car["spin"] > 0:
        car["spin"] = car["spin"] - dt
        car["angle"] = car["angle"] + SPIN_RATE * dt
        car["speed"] = car["speed"] - car["speed"] * SPIN_DRAG * dt
    else:
        speed = car["speed"]
        if throttle and not brake:
            speed = speed + (BRAKE if speed < 0 else ACCEL * (BOOST_ACCEL if boosting else 1.0)) * dt
        elif brake:
            speed = speed - (BRAKE if speed > 0 else REVERSE_ACCEL) * dt
            if speed < -REVERSE_MAX:
                speed = -REVERSE_MAX
        elif speed > 0:
            speed = max(0.0, speed - COAST * dt)
        else:
            speed = min(0.0, speed + COAST * dt)
        if speed > limit:
            speed = max(limit, speed - OFF_DRAG * dt)
        grip = min(1.0, abs(speed) / STEER_FULL_SPEED)
        direction = 1.0 if speed >= 0 else -1.0
        car["angle"] = car["angle"] + steer * STEER_RATE * grip * direction * dt
        car["speed"] = speed
    car["angle"] = wrap_angle(car["angle"])
    car["x"] = car["x"] + math.cos(car["angle"]) * car["speed"] * dt
    car["y"] = car["y"] + math.sin(car["angle"]) * car["speed"] * dt
    if car["x"] < CAR_R or car["x"] > WORLD_W - CAR_R or car["y"] < CAR_R or car["y"] > WORLD_H - CAR_R:
        car["x"] = min(WORLD_W - CAR_R, max(CAR_R, car["x"]))
        car["y"] = min(WORLD_H - CAR_R, max(CAR_R, car["y"]))
        car["speed"] = -car["speed"] * WALL_BOUNCE


def slide_car(car: dict, dt: float) -> None:
    """Move the car by the slide a push left behind; the tyres wear it off."""
    if not car["sx"] and not car["sy"]:
        return
    car["x"] = min(WORLD_W - CAR_R, max(CAR_R, car["x"] + car["sx"] * dt))
    car["y"] = min(WORLD_H - CAR_R, max(CAR_R, car["y"] + car["sy"] * dt))
    keep = math.exp(-SLIDE_GRIP * dt)
    car["sx"], car["sy"] = car["sx"] * keep, car["sy"] * keep
    if car["sx"] * car["sx"] + car["sy"] * car["sy"] < 1.0:
        car["sx"] = car["sy"] = 0.0


def bump_cars(a: dict, b: dict) -> bool:
    """Two touching cars push each other away like two equal bodies; True when they touched.

    They are moved apart, and the speed they close in with is exchanged along the
    line between them (momentum is kept, a part bounces back). What that leaves
    along a car's own heading stays its driven speed: the car hit from behind
    gets faster, the one behind slower. The rest is a sideways slide. Cars side
    by side do not close in, so they lose nothing (LLNG-407; before, every
    touch took 8 % of both cars' speed per tick).
    """
    reach = CAR_R * 2
    dx, dy = b["x"] - a["x"], b["y"] - a["y"]
    distance_sq = dx * dx + dy * dy
    if distance_sq >= reach * reach:
        return False
    distance = math.sqrt(distance_sq)
    if distance > 0:
        nx, ny = dx / distance, dy / distance
    else:  # exactly on top of each other: apart across a's heading
        nx, ny = -math.sin(a["angle"]), math.cos(a["angle"])
    push = (reach - distance) / 2
    a["x"], a["y"] = a["x"] - nx * push, a["y"] - ny * push
    b["x"], b["y"] = b["x"] + nx * push, b["y"] + ny * push
    velocity = []
    for car in (a, b):
        velocity.append((math.cos(car["angle"]) * car["speed"] + car["sx"], math.sin(car["angle"]) * car["speed"] + car["sy"]))
    closing = (velocity[1][0] - velocity[0][0]) * nx + (velocity[1][1] - velocity[0][1]) * ny
    if closing >= 0:
        return True  # already moving apart
    impulse = -(1 + CAR_BOUNCE) * closing / 2
    for car, (vx, vy), sign in ((a, velocity[0], -1.0), (b, velocity[1], 1.0)):
        vx, vy = vx + sign * impulse * nx, vy + sign * impulse * ny
        hx, hy = math.cos(car["angle"]), math.sin(car["angle"])
        car["speed"] = vx * hx + vy * hy
        car["sx"], car["sy"] = vx - hx * car["speed"], vy - hy * car["speed"]
    return True


def item_weights(rank: int, cars: int) -> dict[str, float]:
    """Leaders get defensive items, the back of the field the strong ones."""
    share = (rank - 1) / (cars - 1) if cars > 1 else 0.0
    return {item: LEADER_WEIGHTS[item] * (1 - share) + LAST_WEIGHTS[item] * share for item in ITEMS}


def _start_thread(target: Callable[[], None]) -> None:
    threading.Thread(target=target, daemon=True, name="party-skidfire").start()


class PartySkidfire:
    """One race at a time, kept in memory; rematches keep the win count."""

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
        self._race: dict | None = None
        self._tracks = {key: build_track(controls) for key, (_name, controls) in TRACKS.items()}
        for name, handler, manager_only in (
            ("skidfire.state", self._state, False),
            ("skidfire.create", self._create, False),
            ("skidfire.join", self._join, False),
            ("skidfire.leave", self._leave, False),
            ("skidfire.giveup", self._give_up, False),
            ("skidfire.add_bot", self._add_bot, False),
            ("skidfire.remove_bot", self._remove_bot, False),
            ("skidfire.configure", self._configure, False),
            ("skidfire.start", self._start, False),
            ("skidfire.rematch", self._rematch, False),
            ("skidfire.input", self._input, False),
            ("skidfire.use", self._use, False),
            ("skidfire.pause", self._pause, False),
            ("skidfire.stop", self._stop, False),
            ("skidfire.reset", self._reset, False),
            ("skidfire.record", self._record, True),
        ):
            service.register_game_action(name, handler, manager_only=manager_only)
        service.add_offline_listener(self._offline)

    def track_points(self, key: str) -> list[tuple[float, float]]:
        return self._tracks[key]

    # -- views --------------------------------------------------------------
    def _boxes(self, key: str) -> list[tuple[float, float]]:
        points = self._tracks[key]
        boxes = []
        for share in (0.18, 0.45, 0.72):
            index = int(len(points) * share)
            angle = tangent(points, index) + math.pi / 2
            x, y = points[index]
            for offset in (-45.0, 0.0, 45.0):
                boxes.append((round(x + math.cos(angle) * offset, 1), round(y + math.sin(angle) * offset, 1)))
        return boxes

    def _snapshot_locked(self, game: dict) -> dict:
        cars = {}
        for player in game["players"].values():
            car = player["car"]
            cars[str(player["slot"])] = [
                round(car["x"], 1), round(car["y"], 1), round(car["angle"], 3), round(car["speed"], 1),
                round(max(0.0, car["spin"]), 2), round(max(0.0, car["boost"]), 2), round(max(0.0, car["shield"]), 2),
                min(player["lap"], game["laps"]), player["item"], player["place"], player["cp"],
            ]
        return {
            "round": game["id"], "heat": game["heat"], "tick": game["tick"], "cars": cars,
            "order": [game["players"][key]["slot"] for key in self._ranking_locked(game)],
            "boxes": "".join("1" if ready <= game["tick"] else "0" for ready in game["box_ready"]),
            "hazards": [[hazard["id"], hazard["kind"], round(hazard["x"], 1), round(hazard["y"], 1),
                         int(hazard["kind"] != "mine" or hazard["born"] + MINE_ARM_TICKS <= game["tick"])]
                        for hazard in game["hazards"]],
            "missiles": [[missile["id"], round(missile["x"], 1), round(missile["y"], 1), round(missile["angle"], 3)]
                         for missile in game["missiles"]],
            "fx": list(game["fx"]),
        }

    def _view_locked(self, *, geometry: bool) -> dict | None:
        game = self._race
        if game is None:
            return None
        now = self._clock()
        held = game["paused_at"] if gameflow.paused(game) else now
        countdown = max(0.0, game["start_at"] - held) if game["status"] == "countdown" else 0.0
        players = []
        for client_id, player in sorted(game["players"].items(), key=lambda item: item[1]["slot"]):
            entry = {key: player[key] for key in ("name", "slot", "bot", "auto", "wins", "place")}
            entry.update(client_id=client_id,
                         finish_ms=round(player["finish_tick"] * TICK_SECONDS * 1000) if player["finish_tick"] else 0)
            players.append(entry)
        view = {
            **gameflow.view(game, now),
            "id": game["id"], "status": game["status"], "creator_id": game["creator_id"], "heat": game["heat"],
            "track": game["track"], "laps": game["laps"], "recorded": game["recorded"], "winner": game["winner"],
            "countdown_ms": round(countdown * 1000), "tick_ms": round(TICK_SECONDS * 1000), "players": players,
            "tracks": [{"key": key, "name": name} for key, (name, _controls) in TRACKS.items()],
            "lap_choices": list(LAP_CHOICES),
            "snapshot": self._snapshot_locked(game) if game["status"] != "lobby" else None,
        }
        if geometry:
            view["geometry"] = self._geometry(game["track"])
        return view

    def _gates(self, track: str) -> list[list[float]]:
        """The gates (x, y, direction of the track) of gate 1 .. GATES - 1; the client draws them across the track."""
        points = self._tracks[track]
        return [[points[index][0], points[index][1], round(tangent(points, index), 3)]
                for index in (gate_index(len(points), number) for number in range(1, GATES))]

    def _geometry(self, track: str) -> dict:
        return {
            "points": [list(point) for point in self._tracks[track]], "width": TRACK_WIDTH,
            "world": [WORLD_W, WORLD_H], "boxes": [list(box) for box in self._boxes(track)],
            "gates": self._gates(track),
        }

    def _changed(self) -> None:
        with self._lock:
            view = self._view_locked(geometry=False)
        self._service.game_bus.publish("skidfire.round", {"round": view})

    def _state(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            result = {
                "ok": True, "message": "ok", "round": self._view_locked(geometry=True),
                "client_id": client.client_id, "can_manage": self._service.is_manager(client),
            }
            if self._race is None:
                # No race open: the window shows the first track until somebody opens one.
                key, (name, _controls) = next(iter(TRACKS.items()))
                result["preview"] = {"track": name, "geometry": self._geometry(key)}
            return result

    # -- lobby --------------------------------------------------------------
    def _current_locked(self, payload: dict, *statuses: str) -> dict:
        game = self._race
        if game is None or game["id"] != payload.get("round") or game["status"] not in statuses:
            raise ValueError("party_skidfire_round_gone")
        return game

    @staticmethod
    def _car() -> dict:
        # sx/sy: sideways slide from a push by another car, on top of the driven speed.
        return {"x": 0.0, "y": 0.0, "angle": 0.0, "speed": 0.0, "spin": 0.0, "boost": 0.0, "shield": 0.0, "power": 1.0,
                "sx": 0.0, "sy": 0.0}

    def _player(self, name: str, slot: int, bot: bool = False) -> dict:
        car = self._car()
        car["power"] = BOT_POWER if bot else 1.0
        return {
            "name": name, "slot": slot, "bot": bot, "auto": False, "wins": 0, "place": 0, "car": car,
            "throttle": False, "brake": False, "steer": 0, "seg": 0, "lap": 0, "cp": GATES - 1, "finish_tick": 0,
            "item": "", "oil_cool": 0, "lane": 0.0, "stuck": 0, "reverse": 0, "item_wait": 0,
        }

    def _free_slot_locked(self, game: dict) -> int:
        taken = {player["slot"] for player in game["players"].values()}
        free = [slot for slot in range(1, MAX_PLAYERS + 1) if slot not in taken]
        if not free:
            raise ValueError("party_skidfire_full")
        return free[0]

    def _may_steer_locked(self, client: PartyClient, game: dict) -> bool:
        return client.client_id == game["creator_id"] or self._service.is_manager(client)

    def _create(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            if self._race is not None and self._race["status"] != "finished":
                return {"ok": False, "message": "party_skidfire_busy"}
            self._race = {
                "id": secrets.token_hex(8), "status": "lobby", "creator_id": client.client_id, "heat": 0,
                "track": "loop", "laps": 3, "start_at": 0.0, "tick": 0, "recorded": False, "winner": "",
                "first_finish": 0, "box_ready": [], "hazards": [], "missiles": [], "fx": [], "next_id": 0,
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
            if self._race is None or self._race["id"] != payload.get("round"):
                return {"ok": False, "message": "party_skidfire_round_gone"}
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

    def _configure(self, client: PartyClient, payload: dict) -> dict:
        track, laps = payload.get("track"), payload.get("laps")
        if track not in TRACKS or laps not in LAP_CHOICES or type(laps) is not int:
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game = self._current_locked(payload, "lobby", "finished")
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            game.update(track=track, laps=laps)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _start(self, client: PartyClient, payload: dict) -> dict:
        return self._begin(client, payload, ("lobby",))

    def _rematch(self, client: PartyClient, payload: dict) -> dict:
        return self._begin(client, payload, ("finished",))

    def _reset(self, client: PartyClient, payload: dict) -> dict:
        """The race from the grid with the same cars; the win count starts again too (LLNG-387)."""
        return self._begin(client, payload, ("countdown", "running", "finished"), reset=True)

    def _begin(self, client: PartyClient, payload: dict, statuses: tuple[str, ...], *, reset: bool = False) -> dict:
        with self._lock:
            game = self._current_locked(payload, *statuses)
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            gameflow.keep_result(game)
            kept = gameflow.staying(game, self._service.is_online)
            if len(kept) < 2:
                return {"ok": False, "message": "party_skidfire_too_few"}
            gameflow.seat(game, kept)
            if reset:
                for player in game["players"].values():
                    player["wins"] = 0
            gameflow.clear(game)
            self._grid_locked(game)
            for client_id, player in game["players"].items():
                if not player["bot"]:
                    self._playing(client_id, TITLE)
            heat = game["heat"]
        self._changed()
        self._start_loop(lambda: self._run(game["id"], heat))
        return {"ok": True, "message": "ok"}

    def _grid_locked(self, game: dict) -> None:
        """Cars two by two behind the start line, in random order."""
        points = self._tracks[game["track"]]
        count = len(points)
        game.update(status="countdown", start_at=self._clock() + COUNTDOWN_SECONDS, heat=game["heat"] + 1, tick=0,
                    recorded=False, winner="", first_finish=0, hazards=[], missiles=[], fx=[],
                    box_ready=[0] * len(self._boxes(game["track"])))
        players = list(game["players"].values())
        self._rng.shuffle(players)
        for position, player in enumerate(players):
            index = (-2 - 2 * (position // 2)) % count
            angle = tangent(points, index)
            side = -35.0 if position % 2 == 0 else 35.0
            x, y = points[index]
            car = player["car"]
            car.update(x=x + math.cos(angle + math.pi / 2) * side, y=y + math.sin(angle + math.pi / 2) * side, angle=angle,
                       speed=0.0, spin=0.0, boost=0.0, shield=0.0, sx=0.0, sy=0.0)
            player.update(auto=False, place=0, seg=index, lap=0, cp=GATES - 1, finish_tick=0, item="", oil_cool=0,
                          throttle=False, brake=False, steer=0, lane=self._rng.uniform(-35.0, 35.0), stuck=0, reverse=0,
                          item_wait=0)

    # -- input --------------------------------------------------------------
    def _driver_locked(self, client: PartyClient, payload: dict) -> dict:
        game = self._current_locked(payload, "countdown", "running")
        player = game["players"].get(client.client_id)
        if player is None:
            raise ValueError("party_skidfire_not_playing")
        return player

    def _input(self, client: PartyClient, payload: dict) -> dict:
        keys = [payload.get(key) for key in ("throttle", "brake", "left", "right")]
        if not all(isinstance(key, bool) for key in keys):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            player = self._driver_locked(client, payload)
            if gameflow.newer_input(player, payload):
                player["throttle"], player["brake"] = keys[0], keys[1]
                player["steer"] = int(keys[3]) - int(keys[2])
            player["auto"] = False
            player.pop("gone", None)
        return {"ok": True, "message": "ok"}

    def _use(self, client: PartyClient, payload: dict) -> dict:
        direction = payload.get("dir")
        if direction not in ("front", "back"):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game = self._current_locked(payload, "running")
            player = game["players"].get(client.client_id)
            if player is None:
                return {"ok": False, "message": "party_skidfire_not_playing"}
            if gameflow.frozen(game, self._clock()) or not player["item"] or player["finish_tick"]:
                return {"ok": False, "message": "party_skidfire_no_item"}
            self._use_item_locked(game, client.client_id, direction)
        return {"ok": True, "message": "ok"}

    # -- pause and stop (LLNG-387) -------------------------------------------
    def _pause(self, client: PartyClient, payload: dict) -> dict:
        pause = payload.get("paused")
        if not isinstance(pause, bool):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game = self._current_locked(payload, "countdown", "running")
            if client.client_id not in game["players"] and not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_skidfire_not_playing"}
            changed = gameflow.set_paused(game, pause, self._clock(), client.nickname, shift=("start_at",))
        if changed:
            self._changed()
        return {"ok": True, "message": "ok"}

    def _stop(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "countdown", "running")
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            gameflow.clear(game, stopped=True)
            game.update(status="finished", winner="")
            for player in game["players"].values():
                player["place"] = 0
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
        """Advance one tick; False once this race is over (ends the loop)."""
        with self._lock:
            game = self._race
            if game is None or game["id"] != round_id or game["heat"] != heat:
                return False
            if game["status"] in ("countdown", "running") and gameflow.frozen(game, self._clock()):
                return True
            changed = False
            if game["status"] == "countdown":
                if self._clock() < game["start_at"]:
                    return True
                game["status"] = "running"
                changed = True
            if game["status"] != "running":
                return False
            changed = self._advance_locked(game) or changed
            game["tick"] += 1
            finished = game["status"] == "finished"
            data = None
            if finished or changed or game["tick"] % SEND_EVERY == 0:
                data = self._snapshot_locked(game)
                game["fx"] = []
        if data is not None:
            self._service.game_bus.publish("skidfire.tick", data)
        if changed or finished:
            self._changed()
        return not finished

    def _ranking_locked(self, game: dict) -> list[str]:
        count = len(self._tracks[game["track"]])

        def key(item):
            client_id, player = item
            if player["finish_tick"]:
                return (0, player["finish_tick"], 0.0)
            # Gates passed first, then the distance to the next gate (or the line).
            target = self._tracks[game["track"]][gate_index(count, player["cp"] + 1)]
            car = player["car"]
            return (1, -(player["lap"] * GATES + player["cp"]), math.dist(target, (car["x"], car["y"])))

        return [client_id for client_id, _player in sorted(game["players"].items(), key=key)]

    def _advance_locked(self, game: dict) -> bool:
        points = self._tracks[game["track"]]
        count = len(points)
        half = TRACK_WIDTH / 2
        changed = False
        ranking = self._ranking_locked(game)
        for client_id, player in game["players"].items():
            if (player["bot"] or player["auto"]) and not player["finish_tick"]:
                self._drive_bot(game, client_id, player, ranking)
            if player["finish_tick"]:
                player.update(throttle=False, brake=True, steer=0)
        for player in game["players"].values():
            car = player["car"]
            seg, distance = nearest(points, car["x"], car["y"], player["seg"])
            if distance > TRACK_WIDTH * 1.5:  # far off the track (or teleported): search everywhere
                seg, distance = nearest(points, car["x"], car["y"])
            step_car(car, player["throttle"], player["brake"], player["steer"], distance > half, TICK_SECONDS)
            slide_car(car, TICK_SECONDS)
            car["shield"] = max(0.0, car["shield"] - TICK_SECONDS)
            if player["oil_cool"]:
                player["oil_cool"] -= 1
            seg, _distance = nearest(points, car["x"], car["y"], seg)
            previous = player["seg"]
            # The next gate in order; the others do not count, however close the car gets.
            if player["cp"] < GATES - 1:
                gate = points[gate_index(count, player["cp"] + 1)]
                if math.dist(gate, (car["x"], car["y"])) < GATE_RADIUS:
                    player["cp"] += 1
                    if not player["bot"] and not player["finish_tick"]:
                        game["fx"].append(["gate", player["slot"], player["cp"]])
            if previous > count * 0.8 and seg < count * 0.2:
                if player["cp"] == GATES - 1:
                    player["lap"] += 1
                    player["cp"] = 0
                    if 1 < player["lap"] <= game["laps"] and not player["finish_tick"]:
                        game["fx"].append(["lap", player["slot"], min(player["lap"], game["laps"])])
            elif previous < count * 0.2 and seg > count * 0.8:
                player["lap"] -= 1  # backwards over the line
                player["cp"] = GATES - 1
            player["seg"] = seg
            if player["lap"] > game["laps"] and not player["finish_tick"]:
                player["finish_tick"] = game["tick"] + 1
                player["place"] = sum(1 for other in game["players"].values() if other["finish_tick"])
                game["fx"].append(["finish", player["slot"], player["place"]])
                if not game["first_finish"]:
                    game["first_finish"] = game["tick"] + 1
                if not player["bot"]:
                    changed = True
        self._collide_cars_locked(game)
        self._items_locked(game, ranking)
        self._hazards_locked(game)
        self._missiles_locked(game)
        humans_done = all(player["finish_tick"] for player in game["players"].values() if not player["bot"] and not player["auto"])
        everyone_done = all(player["finish_tick"] for player in game["players"].values())
        grace_over = game["first_finish"] and game["tick"] - game["first_finish"] >= FINISH_GRACE_TICKS
        if game["first_finish"] and (everyone_done or humans_done or grace_over):
            self._finish_locked(game)
            changed = True
        return changed

    def _finish_locked(self, game: dict) -> None:
        for place, client_id in enumerate(self._ranking_locked(game), start=1):
            game["players"][client_id]["place"] = place
        winner = next(player for player in game["players"].values() if player["place"] == 1)
        winner["wins"] += 1
        game["winner"] = winner["name"]
        game["status"] = "finished"
        for client_id, player in game["players"].items():
            if not player["bot"]:
                self._playing(client_id, "")

    def _collide_cars_locked(self, game: dict) -> None:
        # Cars that are home drive on as ghosts, so they never block the line.
        cars = [player["car"] for player in game["players"].values() if not player["finish_tick"]]
        for index, a in enumerate(cars):
            for b in cars[index + 1:]:
                bump_cars(a, b)

    def _items_locked(self, game: dict, ranking: list[str]) -> None:
        boxes = self._boxes(game["track"])
        for client_id, player in game["players"].items():
            if player["item"] or player["finish_tick"]:
                continue
            car = player["car"]
            for index, (bx, by) in enumerate(boxes):
                if game["box_ready"][index] > game["tick"]:
                    continue
                if (car["x"] - bx) ** 2 + (car["y"] - by) ** 2 < (BOX_R + CAR_R) ** 2:
                    game["box_ready"][index] = game["tick"] + BOX_RESPAWN_TICKS
                    weights = item_weights(ranking.index(client_id) + 1, len(ranking))
                    player["item"] = self._rng.choices(ITEMS, weights=[weights[item] for item in ITEMS])[0]
                    player["item_wait"] = self._rng.randint(20, 150)
                    game["fx"].append(["pickup", player["slot"], player["item"]])
                    break

    def _new_id(self, game: dict) -> int:
        game["next_id"] += 1
        return game["next_id"]

    def _use_item_locked(self, game: dict, client_id: str, direction: str) -> None:
        player = game["players"][client_id]
        car, item = player["car"], player["item"]
        player["item"] = ""
        sign = 1.0 if direction == "front" else -1.0
        heading = car["angle"] if sign > 0 else wrap_angle(car["angle"] + math.pi)
        game["fx"].append(["use", player["slot"], item, direction])
        if item == "boost":
            car["boost"] = BOOST_SECONDS
        elif item == "shield":
            car["shield"] = SHIELD_SECONDS
        elif item in ("oil", "mine"):
            # Always behind the car, whichever key was used (LLNG-407): laid in front, the
            # driver ran into the own oil or mine. Behind is where the car comes from,
            # so a reversing car leaves it at its nose.
            away = car["angle"] if car["speed"] < 0 else wrap_angle(car["angle"] + math.pi)
            reach = OIL_DROP if item == "oil" else MINE_DROP
            game["hazards"].append({
                "id": self._new_id(game), "kind": item, "born": game["tick"],
                "x": min(WORLD_W, max(0.0, car["x"] + math.cos(away) * reach)),
                "y": min(WORLD_H, max(0.0, car["y"] + math.sin(away) * reach)),
                "until": game["tick"] + (OIL_TICKS if item == "oil" else MINE_TICKS),
            })
        elif item == "laser":
            self._laser_locked(game, client_id, heading)
        elif item == "missile":
            game["missiles"].append({
                "id": self._new_id(game), "owner": client_id, "born": game["tick"],
                "x": car["x"] + math.cos(heading) * (CAR_R + 8), "y": car["y"] + math.sin(heading) * (CAR_R + 8),
                "angle": heading, "target": self._missile_target_locked(game, client_id, direction),
            })

    def _missile_target_locked(self, game: dict, client_id: str, direction: str) -> str:
        """The next car ahead (or behind) in the race order."""
        ranking = self._ranking_locked(game)
        index = ranking.index(client_id)
        candidates = ranking[:index][::-1] if direction == "front" else ranking[index + 1:]
        candidates = [key for key in candidates if not game["players"][key]["finish_tick"]]
        return candidates[0] if candidates else ""

    def _laser_locked(self, game: dict, client_id: str, heading: float) -> None:
        car = game["players"][client_id]["car"]
        dx, dy = math.cos(heading), math.sin(heading)
        best, best_t = None, LASER_RANGE
        for other_id, other in game["players"].items():
            if other_id == client_id:
                continue
            ox, oy = other["car"]["x"] - car["x"], other["car"]["y"] - car["y"]
            along = ox * dx + oy * dy
            if 0 < along < best_t and (ox - dx * along) ** 2 + (oy - dy * along) ** 2 < (CAR_R + 4) ** 2:
                best, best_t = other_id, along
        end_x, end_y = car["x"] + dx * best_t, car["y"] + dy * best_t
        game["fx"].append(["beam", game["players"][client_id]["slot"], round(car["x"], 1), round(car["y"], 1),
                           round(end_x, 1), round(end_y, 1)])
        if best is not None:
            self._hit_locked(game, best, "laser")

    def _hit_locked(self, game: dict, client_id: str, kind: str) -> None:
        player = game["players"][client_id]
        car = player["car"]
        if car["shield"] > 0:
            car["shield"] = 0.0
            game["fx"].append(["shielded", player["slot"], kind])
            return
        spin, keep = HITS[kind]
        car["spin"] = max(car["spin"], spin)
        car["speed"] *= keep
        game["fx"].append(["hit", player["slot"], kind])

    def _hazards_locked(self, game: dict) -> None:
        tick = game["tick"]
        kept = []
        for hazard in game["hazards"]:
            if hazard["until"] <= tick:
                continue
            gone = False
            for client_id, player in game["players"].items():
                car = player["car"]
                distance_sq = (car["x"] - hazard["x"]) ** 2 + (car["y"] - hazard["y"]) ** 2
                if hazard["kind"] == "oil":
                    if distance_sq < (OIL_R + CAR_R * 0.5) ** 2 and not player["oil_cool"] and abs(car["speed"]) > 60:
                        player["oil_cool"] = 60
                        self._hit_locked(game, client_id, "oil")
                elif hazard["born"] + MINE_ARM_TICKS <= tick and distance_sq < (MINE_R + CAR_R) ** 2:
                    self._hit_locked(game, client_id, "mine")
                    game["fx"].append(["boom", round(hazard["x"], 1), round(hazard["y"], 1)])
                    gone = True
                    break
            if not gone:
                kept.append(hazard)
        game["hazards"] = kept

    def _missiles_locked(self, game: dict) -> None:
        kept = []
        for missile in game["missiles"]:
            target = game["players"].get(missile["target"])
            if target is not None:
                tx, ty = target["car"]["x"], target["car"]["y"]
                wanted = math.atan2(ty - missile["y"], tx - missile["x"])
                turn = wrap_angle(wanted - missile["angle"])
                limit = MISSILE_TURN * TICK_SECONDS
                missile["angle"] = wrap_angle(missile["angle"] + max(-limit, min(limit, turn)))
            missile["x"] += math.cos(missile["angle"]) * MISSILE_SPEED * TICK_SECONDS
            missile["y"] += math.sin(missile["angle"]) * MISSILE_SPEED * TICK_SECONDS
            exploded = not (0 <= missile["x"] <= WORLD_W and 0 <= missile["y"] <= WORLD_H)
            exploded = exploded or game["tick"] - missile["born"] >= MISSILE_TICKS
            if not exploded:
                for client_id, player in game["players"].items():
                    if client_id == missile["owner"] and game["tick"] - missile["born"] < MISSILE_SAFE_TICKS:
                        continue
                    car = player["car"]
                    if (car["x"] - missile["x"]) ** 2 + (car["y"] - missile["y"]) ** 2 < (CAR_R + 6) ** 2:
                        self._hit_locked(game, client_id, "missile")
                        exploded = True
                        break
            if exploded:
                game["fx"].append(["boom", round(missile["x"], 1), round(missile["y"], 1)])
            else:
                kept.append(missile)
        game["missiles"] = kept

    # -- bots ---------------------------------------------------------------
    def _drive_bot(self, game: dict, client_id: str, player: dict, ranking: list[str]) -> None:
        """Aim at a point ahead on the centre line (shifted to the bot's lane); back out when stuck."""
        points = self._tracks[game["track"]]
        car = player["car"]
        index = (player["seg"] + 5) % len(points)
        x, y = points[index]
        normal = tangent(points, index) + math.pi / 2
        x, y = x + math.cos(normal) * player["lane"], y + math.sin(normal) * player["lane"]
        wanted = math.atan2(y - car["y"], x - car["x"])
        error = wrap_angle(wanted - car["angle"])
        if player["reverse"]:
            player["reverse"] -= 1
            player.update(throttle=False, brake=True, steer=-1 if error > 0 else 1)
            return
        player["steer"] = 0 if abs(error) < 0.06 else (1 if error > 0 else -1)
        player["throttle"] = abs(error) < 1.3 or car["speed"] < 120
        player["brake"] = abs(error) > 1.3 and car["speed"] > 200
        if game["status"] == "running" and abs(car["speed"]) < 25 and car["spin"] <= 0:
            player["stuck"] += 1
            if player["stuck"] > 90:
                player.update(stuck=0, reverse=45)
        else:
            player["stuck"] = 0
        if player["item"]:
            self._bot_item_locked(game, client_id, player, ranking, error)

    def _bot_item_locked(self, game: dict, client_id: str, player: dict, ranking: list[str], error: float) -> None:
        if player["item_wait"]:
            player["item_wait"] -= 1
            return
        item, car = player["item"], player["car"]
        index = ranking.index(client_id)
        ahead = game["players"][ranking[index - 1]]["car"] if index > 0 else None
        behind = game["players"][ranking[index + 1]]["car"] if index + 1 < len(ranking) else None

        def close(other, limit):
            return other is not None and math.hypot(other["x"] - car["x"], other["y"] - car["y"]) < limit

        def in_front(other, cone):
            angle = math.atan2(other["y"] - car["y"], other["x"] - car["x"])
            return abs(wrap_angle(angle - car["angle"])) < cone

        direction = ""
        if item == "boost" and abs(error) < 0.15:
            direction = "front"
        elif item == "shield":
            direction = "front"
        elif item == "missile" and ahead is not None:
            direction = "front"
        elif item == "laser" and close(ahead, LASER_RANGE * 0.9) and in_front(ahead, 0.12):
            direction = "front"
        elif item in ("oil", "mine") and close(behind, 260):
            direction = "back"
        elif item in ("oil", "mine", "laser") and player["item_wait"] == 0 and self._rng.random() < 0.004:
            direction = "back" if item != "laser" else "front"
        if direction:
            self._use_item_locked(game, client_id, direction)

    # -- leaving ------------------------------------------------------------
    def _drop_locked(self, client_id: str, why: str = "left") -> None:
        game = self._race
        if game is None or client_id not in game["players"]:
            return
        if game["status"] in ("lobby", "finished"):
            gameflow.keep_result(game)
            del game["players"][client_id]
            humans = [key for key, player in game["players"].items() if not player["bot"]]
            if not humans:
                # Bots alone do not keep a game in the list (LLNG-403).
                self._race = None
            elif game["creator_id"] == client_id:
                game["creator_id"] = humans[0]
            return
        # Mid-race a bot takes the wheel until the player is back.
        game["players"][client_id]["auto"] = True
        self._playing(client_id, "")
        gameflow.mark_gone(game, client_id, why)

    def _give_up(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._race
            if (game is None or game["id"] != payload.get("round") or game["status"] not in ("countdown", "running")
                    or client.client_id not in game["players"]):
                return {"ok": False, "message": "party_skidfire_round_gone"}
            self._give_up_locked(client.client_id)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _give_up_locked(self, client_id: str) -> None:
        """A bot takes the place for the rest of the game."""
        game = self._race
        player = game["players"].pop(client_id)
        self._playing(client_id, "")
        humans = [other_id for other_id, other in game["players"].items() if not other["bot"]]
        if not humans:
            # Nobody is left who plays: the game ends here.
            self._race = None
            return
        bot_id = f"bot-{secrets.token_hex(4)}"
        player.update(bot=True, auto=False, name=f"{player['name']} (Bot)")
        game["players"][bot_id] = player
        for missile in game["missiles"]:
            for field in ("owner", "target"):
                if missile.get(field) == client_id:
                    missile[field] = bot_id
        if game["creator_id"] == client_id:
            game["creator_id"] = humans[0]

    def _offline(self, client_id: str) -> None:
        with self._lock:
            if self._race is None or client_id not in self._race["players"]:
                return
            self._drop_locked(client_id, "offline")
        self._changed()

    # -- tournaments (LLNG-346) ----------------------------------------------
    def _record(self, _client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "finished")
            last = gameflow.result_players(game)
            if game["recorded"]:
                return {"ok": False, "message": "party_skidfire_already_recorded"}
            humans = [key for key, player in last.items() if not player["bot"]]
            order = sorted(humans, key=lambda key: last[key]["place"])
            if (game["stopped"] or len(last) != 2 or len(order) != 2
                    or self._record_win(order[0], order[1], TITLE) is None):
                return {"ok": False, "message": "party_skidfire_no_match"}
            game["recorded"] = True
        self._changed()
        return {"ok": True, "message": "ok"}
