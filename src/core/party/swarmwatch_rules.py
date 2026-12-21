"""Numbers and movement of the minigame Swarm Watch (LLNG-498).

Free of the party service: the engine in ``swarmwatch.py`` decides who may do
what, this module knows the arena, the creatures, the upgrades and how a wave
is made up. The arena is a plain rectangle in its own units, y grows downwards;
the whole of it is visible, so there is no camera.
"""

from __future__ import annotations

import math

WIDTH = 960
HEIGHT = 640
MAX_WAVE = 15
BOSS_EVERY = 5
MAX_ALIVE = 140
MAX_SHOTS = 320

PLAYER_RADIUS = 13
PLAYER_SPEED = 190.0
PLAYER_HP = 100
# A dash is a short burst of speed; the window predicts it the same way.
DASH_TICKS = 4
DASH_FACTOR = 3.2
DASH_COOLDOWN_TICKS = 50
# Untouchable for this long after a hit, so a crowd does not empty the bar at once.
HURT_TICKS = 10

SHOT_DAMAGE = 10.0
SHOT_SPEED = 560.0
SHOT_TICKS = 24
SHOT_RADIUS = 4
FIRE_TICKS = 7
SPREAD = 0.13
BLAST_RADIUS = 42
ORBIT_RADIUS = 52
ORBIT_REACH = 11
ORBIT_SPEED = 3.6
ORBIT_DAMAGE = 9.0
ORBIT_HIT_TICKS = 10

REVIVE_REACH = 44
REVIVE_TICKS = 40
REVIVE_HP = 0.4

# hp, units per second, contact damage, radius
ENEMIES = {
    "drone": {"hp": 22, "speed": 75, "damage": 11, "radius": 12},
    "dart": {"hp": 14, "speed": 145, "damage": 8, "radius": 9},
    "tank": {"hp": 95, "speed": 44, "damage": 25, "radius": 21},
    "spitter": {"hp": 34, "speed": 60, "damage": 11, "radius": 13},
    "splitter": {"hp": 55, "speed": 62, "damage": 14, "radius": 17},
    "mini": {"hp": 10, "speed": 118, "damage": 6, "radius": 7},
    "queen": {"hp": 820, "speed": 38, "damage": 34, "radius": 42},
}
ENEMY_KINDS = tuple(ENEMIES)

SPIT_RANGE = 260
SPIT_EVERY = 56
SPIT_SPEED = 170.0
SPIT_DAMAGE = 12
QUEEN_EVERY = 70
QUEEN_RING = 14
QUEEN_BROOD = 3

# Upgrades and how often each can be taken; 0 means without limit.
UPGRADES = {
    "damage": 0, "rate": 5, "multi": 3, "pierce": 3, "blast": 3, "orbit": 3,
    "vigor": 0, "regen": 3, "speed": 4, "dash": 3, "medic": 2,
}
CHOICES = 3


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def speed_of(upgrades: dict) -> float:
    return PLAYER_SPEED * (1 + 0.1 * upgrades.get("speed", 0))


def max_hp(upgrades: dict) -> int:
    return PLAYER_HP + 25 * upgrades.get("vigor", 0)


def fire_ticks(upgrades: dict) -> int:
    return max(2, round(FIRE_TICKS * 0.85 ** upgrades.get("rate", 0)))


def shot_damage(upgrades: dict) -> float:
    return SHOT_DAMAGE * (1 + 0.25 * upgrades.get("damage", 0))


def dash_cooldown(upgrades: dict) -> int:
    return DASH_COOLDOWN_TICKS - 10 * upgrades.get("dash", 0)


def step_player(x: float, y: float, mx: float, my: float, speed: float, dt: float) -> tuple[float, float]:
    """One step inside the arena (mirrored in swarmwatch-core.js; keep the order)."""
    length = math.sqrt(mx * mx + my * my)
    if length > 1:
        mx /= length
        my /= length
    x = clamp(x + mx * speed * dt, PLAYER_RADIUS, WIDTH - PLAYER_RADIUS)
    y = clamp(y + my * speed * dt, PLAYER_RADIUS, HEIGHT - PLAYER_RADIUS)
    return x, y


def offer(upgrades: dict, rng) -> list[str]:
    """The upgrades a player may choose from after a wave."""
    free = [name for name, limit in UPGRADES.items() if not limit or upgrades.get(name, 0) < limit]
    return rng.sample(free, min(CHOICES, len(free)))


def hp_scale(wave: int) -> float:
    return 1 + 0.18 * (wave - 1) + 0.022 * (wave - 1) ** 2


def boss_scale(players: int) -> float:
    """One queen however big the team is, so its hit points follow the team."""
    return 0.45 + 0.55 * max(1, players)


def spawn_gap(wave: int, players: int) -> int:
    """Ticks between two creatures; big teams get them in a denser stream."""
    return max(1 if players > 4 else 2, 10 - wave)


def wave_queue(wave: int, players: int, rng) -> list[str]:
    """The creatures of a wave in the order they appear; bigger teams face more."""
    count = round((9 + 3.5 * wave) * (0.4 + 0.6 * max(1, players)))
    kinds, weights = ["drone"], [10]
    for kind, first, weight in (("dart", 2, 4), ("spitter", 3, 3), ("tank", 4, 2), ("splitter", 6, 3)):
        if wave >= first:
            kinds.append(kind)
            weights.append(weight)
    queue = rng.choices(kinds, weights, k=count)
    if wave % BOSS_EVERY == 0:
        queue.insert(len(queue) // 3, "queen")
    return queue


def spawn_point(rng) -> tuple[float, float]:
    """A spot on the rim of the arena."""
    along = rng.uniform(0, 2 * (WIDTH + HEIGHT))
    if along < WIDTH:
        return along, 0.0
    if along < 2 * WIDTH:
        return along - WIDTH, float(HEIGHT)
    if along < 2 * WIDTH + HEIGHT:
        return 0.0, along - 2 * WIDTH
    return float(WIDTH), along - 2 * WIDTH - HEIGHT
