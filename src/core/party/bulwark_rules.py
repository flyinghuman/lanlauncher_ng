"""Map, numbers and path finding of the minigame Bulwark (LLNG-436).

Everything here is free of the party service: the engine in ``bulwark.py``
decides who may do what, this module knows the grid, the pieces and how the
attackers find their way to the core. World units are cells: cell (x, y)
covers [x, x+1) x [y, y+1), y grows downwards on the map.
"""

from __future__ import annotations

import heapq
import math

WIDTH = 32
HEIGHT = 24
CORE_CELLS = ((15, 11), (16, 11), (15, 12), (16, 12))
CORE_CENTRE = (16.0, 12.0)
CORE_HP = 20
# The core repairs this many points after every survived wave (LLNG-441).
CORE_REPAIR = 3
# Gates in the order they open, with the wave from which each sends attackers.
GATES = (((0, 11), 1), ((31, 12), 3), ((16, 0), 6), ((15, 23), 9))
MAX_WAVE = 20


def protected_zone(gate: tuple[int, int]) -> tuple[int, int, int, int]:
    """(x0, y0, x1, y1) of the building-free square around a portal, inclusive; kept on the map."""
    x0 = max(0, min(gate[0] - 1, WIDTH - PROTECTED_SIZE))
    y0 = max(0, min(gate[1] - 1, HEIGHT - PROTECTED_SIZE))
    return x0, y0, x0 + PROTECTED_SIZE - 1, y0 + PROTECTED_SIZE - 1


def protected_cells() -> frozenset[tuple[int, int]]:
    cells = set()
    for gate, _first in GATES:
        x0, y0, x1, y1 = protected_zone(gate)
        cells.update((x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1))
    return frozenset(cells)
MAX_ALIVE = 150

AVATAR_SPEED = 4.5
AVATAR_RADIUS = 0.3
# A jump carries an avatar over walls and towers for this many ticks (LLNG-486).
JUMP_TICKS = 12

# cost, damage, ticks between shots, range, splash radius, hits flyers
STRUCTURES = {
    "wall": {"cost": 10, "damage": 0, "cooldown": 0, "range": 0.0, "splash": 0.0, "air": False},
    "gun": {"cost": 60, "damage": 6, "cooldown": 7, "range": 4.5, "splash": 0.0, "air": True},
    "cannon": {"cost": 110, "damage": 26, "cooldown": 28, "range": 5.0, "splash": 1.3, "air": False},
    "frost": {"cost": 90, "damage": 3, "cooldown": 16, "range": 3.2, "splash": 0.0, "air": True},
}
MAX_STRUCTURE_LEVEL = 3
# Walls have three levels as well (LLNG-526): from level 2 on they hurt ground attackers that walk along them
# (damage per hit by level, a hit every THORN_TICKS, for attackers closer than THORN_REACH to the wall's centre).
WALL_THORNS = (0, 6, 16)
THORN_TICKS = 10
THORN_REACH = 1.05
# Every portal keeps a square of PROTECTED_SIZE cells free of buildings (LLNG-526).
PROTECTED_SIZE = 4
FROST_SLOW_TICKS = 30
SELL_SHARE = 0.7

WEAPONS = {
    "carbine": {"price": 0, "damage": 9, "cooldown": 5, "range": 9.0, "splash": 0.0, "spread": (0.0,)},
    "scatter": {"price": 150, "damage": 7, "cooldown": 14, "range": 5.5, "splash": 0.0, "spread": (-0.24, -0.12, 0.0, 0.12, 0.24)},
    "launcher": {"price": 300, "damage": 40, "cooldown": 22, "range": 11.0, "splash": 1.7, "spread": (0.0,)},
}
MAX_POWER = 5
POWER_STEP = 0.35

# hp, cells per second, armour (taken off every hit), core damage, body radius, flies
ENEMIES = {
    "walker": {"hp": 40, "speed": 1.4, "armour": 0, "leak": 1, "radius": 0.30, "flies": False},
    "runner": {"hp": 24, "speed": 2.6, "armour": 0, "leak": 1, "radius": 0.25, "flies": False},
    "brute": {"hp": 140, "speed": 0.9, "armour": 3, "leak": 3, "radius": 0.45, "flies": False},
    "flyer": {"hp": 30, "speed": 1.8, "armour": 0, "leak": 1, "radius": 0.30, "flies": True},
    "boss": {"hp": 900, "speed": 0.8, "armour": 5, "leak": 10, "radius": 0.75, "flies": False},
}
ENEMY_KINDS = tuple(ENEMIES)

# The core shield (LLNG-439): attackers stop at its surface and strike it until it
# breaks; only then they reach the core. Levels: points, points per second when it
# recharges, quiet seconds before that, price to reach the level.
SHIELD_RADIUS = 2.8
SHIELD_SHELL = 0.5
SHIELD_STRIKE_TICKS = 20
SHIELD_LEVELS = (
    {"points": 80, "regen": 6, "delay": 8, "price": 0},
    {"points": 160, "regen": 10, "delay": 7, "price": 100},
    {"points": 280, "regen": 16, "delay": 6, "price": 200},
    {"points": 440, "regen": 25, "delay": 5, "price": 320},
    {"points": 640, "regen": 38, "delay": 4, "price": 480},
)
# Shield points one strike takes, per attacker kind.
STRIKES = {"walker": 3, "runner": 2, "brute": 9, "flyer": 3, "boss": 25}

# Big attackers burst into mana boxes: (how many, mana each) per kind. A box flies
# to a free spot nearby, stays there and goes to whoever walks over it.
BOX_DROPS = {"brute": (1, 30), "boss": (6, 40)}
BOX_FLIGHT_TICKS = 24
BOX_REACH = 0.65
MAX_BOXES = 60

# The host may give more or less mana than usual (percent).
INCOME_CHOICES = (50, 75, 100, 125, 150, 200, 300)
FULL_TEAM = 5

START_MANA = 200


def team_factor(players: int) -> float:
    """Small teams get more mana each: a lone defender 1.8 times, five and more the base."""
    return 1 + 0.2 * max(0, FULL_TEAM - max(1, players))


def boss_scale(players: int) -> float:
    """A boss is one body however big the team is, so its hit points follow the team."""
    return 0.5 + 0.125 * max(1, players)


def start_mana(players: int, income: int) -> int:
    return round(START_MANA * team_factor(players) * income / 100)


def wave_reward(wave: int, players: int, income: int = 100) -> int:
    """Mana every player gets for surviving ``wave`` in a team of ``players``."""
    return round((70 + 10 * wave) * team_factor(players) * income / 100)


def hp_scale(wave: int) -> float:
    return 1 + 0.18 * (wave - 1) + 0.012 * (wave - 1) ** 2


def wave_queue(wave: int, players: int, rng) -> list[str]:
    """The attackers of a wave in the order they appear; bigger teams face more."""
    count = round((8 + 3 * wave) * (0.6 + 0.4 * max(1, players)))
    kinds, weights = ["walker"], [10]
    for kind, first, weight in (("runner", 2, 5), ("brute", 3, 3), ("flyer", 4, 3)):
        if wave >= first:
            kinds.append(kind)
            weights.append(weight)
    queue = rng.choices(kinds, weights=weights, k=count)
    # The newest kind shows up for sure in its first wave.
    for kind, first in (("runner", 2), ("brute", 3), ("flyer", 4)):
        if wave == first:
            queue[len(queue) // 2] = kind
    if wave % 5 == 0:
        queue += ["boss"] * (wave // 10 + 1)
    return queue


def spawn_gap(wave: int) -> int:
    """Ticks between two attackers."""
    return max(4, 18 - wave)


def open_gates(wave: int) -> list[tuple[int, int]]:
    return [cell for cell, first in GATES if wave >= first]


def inside(x: int, y: int) -> bool:
    return 0 <= x < WIDTH and 0 <= y < HEIGHT


def flow_field(blocked: set[tuple[int, int]]) -> dict[tuple[int, int], tuple[int, int]]:
    """For every cell that can reach the core: the next cell on the shortest way.

    Eight directions, but no cutting past the corner of a blocked cell, so a
    diagonal line of walls is as tight as a straight one.
    """
    distance = {cell: 0.0 for cell in CORE_CELLS}
    step: dict[tuple[int, int], tuple[int, int]] = {cell: cell for cell in CORE_CELLS}
    todo = [(0.0, cell) for cell in CORE_CELLS]
    heapq.heapify(todo)
    while todo:
        dist, (x, y) = heapq.heappop(todo)
        if dist > distance[(x, y)]:
            continue
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            cell = (x + dx, y + dy)
            if not inside(*cell) or cell in blocked:
                continue
            if dx and dy and ((x + dx, y) in blocked or (x, y + dy) in blocked):
                continue
            total = dist + (math.sqrt(2) if dx and dy else 1.0)
            if total < distance.get(cell, math.inf) - 1e-9:
                distance[cell] = total
                step[cell] = (x, y)
                heapq.heappush(todo, (total, cell))
    return step


def route(step: dict, start: tuple[int, int]) -> list[tuple[int, int]]:
    cells = [start]
    while cells[-1] in step and step[cells[-1]] != cells[-1]:
        cells.append(step[cells[-1]])
    return cells


def collides(x: float, y: float, blocked) -> bool:
    """True when an avatar centred at (x, y) would overlap a blocked cell or leave the map."""
    r = AVATAR_RADIUS
    if x - r < 0 or y - r < 0 or x + r > WIDTH or y + r > HEIGHT:
        return True
    for cy in range(math.floor(y - r), math.floor(y + r) + 1):
        for cx in range(math.floor(x - r), math.floor(x + r) + 1):
            if (cx, cy) in blocked:
                return True
    return False


def overlapped(x: float, y: float) -> set:
    """The cells an avatar centred at (x, y) reaches into."""
    r = AVATAR_RADIUS
    return {(cx, cy) for cx in range(math.floor(x - r), math.floor(x + r) + 1)
            for cy in range(math.floor(y - r), math.floor(y + r) + 1)}


def step_avatar(x: float, y: float, mx: float, my: float, dt: float, blocked) -> tuple[float, float]:
    """Move an avatar; each axis on its own so it slides along walls.

    Mirrored in ``bulwark-core.js`` (prediction in the window); keep the order of
    operations identical, a test compares both.
    """
    length = math.sqrt(mx * mx + my * my)
    if length > 1:
        mx, my = mx / length, my / length
    # Whoever landed on a wall can walk off it: what is under the feet does not block.
    if collides(x, y, blocked):
        blocked = set(blocked) - overlapped(x, y)
    nx = x + mx * AVATAR_SPEED * dt
    if not collides(nx, y, blocked):
        x = nx
    ny = y + my * AVATAR_SPEED * dt
    if not collides(x, ny, blocked):
        y = ny
    return x, y
