"""Numbers and pure functions of the co-op building game "Space Engineer" (LLNG-610).

No state and no clocks here: blueprints and terrain come from a seed, the economy
is advanced by ``step_economy`` on a plain dict. The windows get terrain and
blueprints as data and never generate them themselves.

A blueprint is a list of parts on a grid of 2 m cells. A part can be placed when
it has no support requirement or when one of the parts in ``needs`` stands.
"""

from __future__ import annotations

import math
import random

CELL = 2.0
PLINTH = 0.5
MIN_CREW = 3
MAX_PLAYERS = 6
GOAL = 1_000_000
MAX_LEVEL = 8
MAX_BUILDINGS = 36
# The first of each of these finds a plot even in a full colony, or both goals could be locked out for good.
ESSENTIAL = ("mine", "icewell", "geothermal", "smelter", "hydrogen", "lab", "alloyworks", "refinery",
             "factory", "shipyard")
MOST_BUILDINGS = MAX_BUILDINGS + len(ESSENTIAL)
SEASON_SECONDS = 180.0
# Flight limits; the window moves its own astronaut, the server only bounds it.
WORLD_HALF = 110.0
WORLD_TOP = 45.0
MAX_SPEED = 14.0
REACH = 4.5
DEPOT = (0.0, 1.0, 0.0)          # where the landing zone starts; the crew can move it
DEPOT_REACH = 8.0
DEPOT_HALF = 90.0
DEPOT_CLEAR = 9.0                # no building plot closer to the landing zone than this
# The central terminal every rail tube leads to; fixed, so moving the pad breaks nothing.
HUB = (0.0, -13.0)
CREW_SPEED = 2.0                 # metres of tube the automatic building crew lays per second
TUBE_BONUS = 1.25                # what a connected producer makes, compared with one without a tube
# The shipyard is built like every building; each of its levels is one stage of the ship.
SHIP_STAGES = ("hull", "tanks", "engines", "cockpit")
SHIP_FUEL = 500.0

# The part types dealt out to the crew. A type with "turns" must be placed facing right.
KINDS = ("foundation", "frame", "wall", "window", "roof", "module")
TURNING = frozenset({"wall", "window", "roof", "module"})

LEVEL_FACTOR = 4.0
UPGRADE_COST_FACTOR = 1.8

# power: MW made (+) or needed (-); gives: people one building of level 1 can look after;
# makes: stock per second.
BUILDINGS: dict[str, dict] = {
    "habitat": {"cost": (50, 30), "power": -2, "gives": {"housing": 60}},
    "canteen": {"cost": (40, 25), "power": -2, "gives": {"meals": 160}},
    "icewell": {"cost": (45, 10), "power": -4, "gives": {"water": 130}, "makes": {"water": 1.0}},
    "oxygen": {"cost": (55, 10), "power": -5, "gives": {"oxygen": 130}},
    "farm": {"cost": (30, 40), "power": -3, "gives": {"food": 130}, "makes": {"food": 0.6}},
    "forest": {"cost": (35, 5), "power": -2, "makes": {"wood": 1.6}},
    "mine": {"cost": (25, 25), "power": -5, "makes": {"ore": 3.0}},
    "smelter": {"cost": (20, 40), "power": -8, "makes": {"iron": 2.0}, "uses": {"ore": 2.4}},
    "solar": {"cost": (40, 5), "power": 14},
    "wind": {"cost": (45, 15), "power": 11},
    "geothermal": {"cost": (90, 30), "power": 18},
    "battery": {"cost": (50, 10), "power": 0, "stores": {"charge": 600}},
    "hydrogen": {"cost": (70, 20), "power": 0, "stores": {"hydrogen": 1500}},
    "shield": {"cost": (80, 20), "power": -9, "shield": 8},
    "warehouse": {"cost": (60, 40), "power": -1,
                  "holds": {"iron": 500, "wood": 350, "ore": 350, "water": 350, "food": 350,
                            "alloy": 250, "fuel": 300, "machines": 150}},
    "lab": {"cost": (90, 50), "power": -7, "makes": {"research": 1.0}},
    "refinery": {"cost": (90, 30), "power": -8, "makes": {"fuel": 1.0}, "uses": {"water": 1.5}},
    "alloyworks": {"cost": (120, 30), "power": -10, "makes": {"alloy": 0.8}, "uses": {"iron": 1.6, "ore": 0.8}},
    "factory": {"cost": (160, 60), "power": -12, "makes": {"machines": 0.5}, "uses": {"alloy": 0.8, "iron": 0.6}},
    "shipyard": {"cost": (220, 80), "power": -10, "max_level": len(SHIP_STAGES), "flat": True},
}
# What has to stand (and how much research has to be done) before a kind can be planned.
UNLOCK: dict[str, dict] = {
    "lab": {"buildings": ["smelter"]},
    "alloyworks": {"buildings": ["smelter", "lab"], "research": 60},
    "refinery": {"buildings": ["hydrogen", "lab"], "research": 120},
    "factory": {"buildings": ["alloyworks"], "research": 240},
    "shipyard": {"buildings": ["factory", "refinery"], "research": 420},
}
# Ship material a shipyard stage costs on top of iron and wood.
STAGE_COST = ({"alloy": 60, "machines": 30}, {"alloy": 90, "machines": 50},
              {"alloy": 130, "machines": 90}, {"alloy": 170, "machines": 130})
BUILDING_KINDS = tuple(BUILDINGS)

# What the landing capsule always delivers, so no shortage can lock the colony for good.
CAPSULE_POWER = 30.0
CAPSULE_PEOPLE = 80
CAPSULE_MAKES = {"iron": 1.6, "wood": 1.0}
START_STOCK = {"iron": 160.0, "wood": 120.0, "ore": 0.0, "water": 200.0, "food": 200.0,
               "charge": 100.0, "hydrogen": 0.0, "alloy": 0.0, "fuel": 0.0, "machines": 0.0, "research": 0.0}
STOCK_LIMIT = {"iron": 600.0, "wood": 400.0, "ore": 400.0, "water": 600.0, "food": 600.0,
               "charge": 300.0, "hydrogen": 300.0, "alloy": 250.0, "fuel": 600.0, "machines": 150.0,
               "research": 100000.0}
# A works leaves this much in store, or nothing else could be built any more.
RESERVE = {"iron": 240.0, "water": 150.0}
# Stores that grow with the size of the colony.
SCALING = ("iron", "wood", "ore", "water", "food")
# Electrolysis and fuel cell, in MW turned into stored units per second and back.
ELECTROLYSIS_RATE = 12.0
FUEL_CELL_RATE = 14.0
ELECTROLYSIS_LOSS = 0.7


def factor(level: int) -> float:
    return LEVEL_FACTOR ** (max(1, level) - 1)


def max_level(kind: str) -> int:
    return BUILDINGS[kind].get("max_level", MAX_LEVEL)


def cost_of(kind: str, level: int) -> dict[str, float]:
    """Building (level 1) or upgrading to ``level``."""
    iron, wood = BUILDINGS[kind]["cost"]
    scale = UPGRADE_COST_FACTOR ** (level - 1)
    cost = {"iron": round(iron * scale), "wood": round(wood * scale)}
    if kind == "shipyard":
        cost.update(STAGE_COST[min(level, len(STAGE_COST)) - 1])
    return cost


def lab_needed(kind: str, level: int) -> int:
    """High upgrades need research: level 4 a lab, every further level a better one."""
    return 0 if kind == "shipyard" else max(0, level - 3)


def requirements(colony: dict, kind: str, building: dict | None = None, supplied: float = 1.0) -> list[list]:
    """Everything a new building or the next level asks for, as [key, have, need, met].

    The same list decides in the server and is shown in the window.
    """
    level = building["level"] + 1 if building else 1
    result: list[list] = []
    standing = {b["kind"] for b in colony["buildings"] if b["level"]}
    if building is None:
        unlock = UNLOCK.get(kind, {})
        for needed in unlock.get("buildings", []):
            result.append([f"building:{needed}", int(needed in standing), 1, needed in standing])
        if unlock.get("research"):
            have = int(colony["stock"]["research"])
            result.append(["research", have, unlock["research"], have >= unlock["research"]])
    else:
        intact = not building["damaged"] and not building["project"]
        result.append(["intact", int(intact), 1, intact])
        lab = lab_needed(kind, level)
        if lab:
            have = max((b["level"] for b in colony["buildings"] if b["kind"] == "lab"), default=0)
            result.append(["lab", have, lab, have >= lab])
        # Power plants and stores must stay upgradable, or a shortage could never be ended.
        spec = BUILDINGS[kind]
        if spec.get("power", 0) <= 0 and not {"charge", "hydrogen"} & set(spec.get("stores", {})):
            powered = supplied >= 0.999
            result.append(["power", int(powered), 1, powered])
    sites = sum(1 for b in colony["buildings"] if b["project"] in ("build", "upgrade"))
    result.append(["sites", sites, 2, sites < 2])
    for name, amount in cost_of(kind, level).items():
        have = int(colony["stock"][name])
        result.append([name, have, amount, colony["stock"][name] >= amount])
    return result


def season_of(seconds: float) -> str:
    return "summer" if int(seconds // SEASON_SECONDS) % 2 == 0 else "winter"


# ---- terrain and plots ----------------------------------------------------------------
def plot_position(index: int) -> tuple[float, float]:
    """Plots on rings around the landing pad, filled from the inside out."""
    ring, used = 0, 0
    while True:
        ring += 1
        count = ring * 6 + 2
        if index < used + count:
            angle = math.tau * (index - used) / count + ring * 0.4
            radius = 6.0 + ring * 18.0
            return (round(radius * math.cos(angle), 1), round(radius * math.sin(angle), 1))
        used += count


def terrain(seed: int) -> dict:
    """Rocks, ice and craters outside the building rings; only scenery."""
    rng = random.Random(seed)
    things = []
    for _ in range(90):
        angle, radius = rng.random() * math.tau, rng.uniform(62.0, WORLD_HALF + 30)
        things.append([rng.choice(("rock", "rock", "ice", "crystal")), round(radius * math.cos(angle), 1),
                       round(radius * math.sin(angle), 1), round(rng.uniform(0.8, 5.0), 1), rng.randrange(360)])
    return {"things": things}


# ---- blueprints ---------------------------------------------------------------------
def _part(parts: list, kind: str, x: float, y: int, z: float, turn: int = 0, needs: tuple = ()) -> int:
    parts.append({"id": len(parts), "kind": kind, "x": x, "y": y, "z": z, "turn": turn,
                  "needs": list(needs), "done": False, "tier": 1})
    return len(parts) - 1


def plot_free(colony: dict, plot: int) -> bool:
    x, z = plot_position(plot)
    depot = colony["depot"]
    return (math.hypot(x - depot[0], z - depot[1]) >= DEPOT_CLEAR
            and all(other["plot"] != plot for other in colony["buildings"]))


def next_plot(colony: dict, kind: str) -> int | None:
    if len(colony["buildings"]) >= MAX_BUILDINGS and (
            kind not in ESSENTIAL or any(b["kind"] == kind for b in colony["buildings"])):
        return None
    return next((plot for plot in range(MOST_BUILDINGS * 2) if plot_free(colony, plot)), None)


def depot_fits(colony: dict, x: float, z: float) -> bool:
    if abs(x) > DEPOT_HALF or abs(z) > DEPOT_HALF or math.dist((x, z), HUB) < 7.0:
        return False
    return all(math.dist((x, z), plot_position(b["plot"])) >= DEPOT_CLEAR for b in colony["buildings"])


# ---- rail tubes -------------------------------------------------------------------
def node_position(colony: dict, node: int) -> tuple[float, float]:
    if node == 0:
        return HUB
    return plot_position(next(b["plot"] for b in colony["buildings"] if b["id"] == node))


def connected(colony: dict) -> set[int]:
    return {tube[0] for tube in colony["tubes"] if tube[2] >= 1.0}


def lay_tubes(colony: dict, seconds: float) -> None:
    """The automatic building crew: one tube at a time, from the nearest connected place."""
    tube = next((item for item in colony["tubes"] if item[2] < 1.0), None)
    if tube is None:
        linked = {item[0] for item in colony["tubes"]}
        waiting = next((b for b in colony["buildings"] if b["level"] and b["id"] not in linked), None)
        if waiting is None:
            return
        here = plot_position(waiting["plot"])
        start = min([0, *connected(colony)], key=lambda node: math.dist(here, node_position(colony, node)))
        tube = [waiting["id"], start, 0.0]
        colony["tubes"].append(tube)
    length = math.dist(node_position(colony, tube[0]), node_position(colony, tube[1]))
    tube[2] = min(1.0, tube[2] + CREW_SPEED * seconds / max(1.0, length))


def normalise(colony: dict) -> dict:
    """A colony saved by an earlier version gets what it does not know yet."""
    for name, amount in START_STOCK.items():
        colony["stock"].setdefault(name, 0.0 if name not in ("iron", "wood") else amount)
    colony.setdefault("depot", [DEPOT[0], DEPOT[2]])
    colony.setdefault("launched", False)
    colony.setdefault("fuelled", 0.0)
    if "tubes" not in colony:
        colony["tubes"] = []
        while any(b["level"] and b["id"] not in {t[0] for t in colony["tubes"]} for b in colony["buildings"]):
            lay_tubes(colony, 1000.0)  # what already stands was already connected
    return colony


def ship(colony: dict) -> dict:
    """The second goal: the stages of the ship and its fuel."""
    stages = max((b["level"] for b in colony["buildings"] if b["kind"] == "shipyard"), default=0)
    fuel = min(SHIP_FUEL, colony["fuelled"])
    return {"stages": stages, "of": len(SHIP_STAGES), "fuel": int(fuel), "fuel_needed": int(SHIP_FUEL),
            "ready": stages >= len(SHIP_STAGES) and fuel >= SHIP_FUEL, "launched": colony["launched"]}


def blueprint(building: str, seed: int) -> list[dict]:
    """A new building: foundation, frames and walls per floor, roof, then its equipment.

    Cell coordinates are centred on the plot. Turn 0 faces -z, then clockwise.
    """
    rng = random.Random(f"{building}:{seed}")
    low = building in ("solar", "farm", "forest", "mine", "battery", "warehouse")
    width = rng.randint(2, 3 if low else 4)
    depth = rng.randint(2, 3)
    floors = 0 if building in ("solar", "farm") else 1 if low else rng.randint(1, 2)
    if building in ("habitat", "canteen"):
        floors = rng.randint(1, 3)
    xs = [i - (width - 1) / 2 for i in range(width)]
    zs = [i - (depth - 1) / 2 for i in range(depth)]
    parts: list[dict] = []
    base = {(x, z): _part(parts, "foundation", x, 0, z) for x in xs for z in zs}
    below = dict(base)
    for floor in range(floors):
        current = {}
        for x in xs:
            for z in zs:
                sides = [turn for turn, edge in ((0, z == zs[0]), (1, x == xs[-1]), (2, z == zs[-1]), (3, x == xs[0])) if edge]
                if not sides:
                    continue
                support = (below[(x, z)],) if (x, z) in below else ()
                if len(sides) == 2:  # a corner carries a frame
                    current[(x, z)] = _part(parts, "frame", x, floor + 1, z, 0, support)
                else:
                    kind = "window" if rng.random() < 0.35 else "wall"
                    current[(x, z)] = _part(parts, kind, x, floor + 1, z, sides[0], support)
        below = current
    if floors:
        # The rim rests on the walls, inner tiles rest on a neighbouring tile.
        rim = {key: _part(parts, "roof", key[0], floors + 1, key[1], rng.randrange(4), (index,))
               for key, index in below.items()}
        for x in xs:
            for z in zs:
                if (x, z) not in rim:
                    near = tuple(rim[key] for key in ((x - 1, z), (x + 1, z), (x, z - 1), (x, z + 1)) if key in rim)
                    rim[(x, z)] = _part(parts, "roof", x, floors + 1, z, rng.randrange(4), near)
        below = rim
    spots = list(below)
    rng.shuffle(spots)
    for x, z in spots[: rng.randint(2, min(4, len(spots))) if low else rng.randint(1, 2)]:
        _part(parts, "module", x, floors + (2 if floors else 1), z, rng.randrange(4), (below[(x, z)],))
    return parts


def extension(parts: list[dict], building: str, level: int, seed: int) -> list[dict]:
    """The parts of an upgrade, set on top of what stands (ids continue)."""
    rng = random.Random(f"{building}:{level}:{seed}")
    top: dict[tuple[float, float], dict] = {}
    for part in parts:
        key = (part["x"], part["z"])
        if key not in top or part["y"] >= top[key]["y"]:
            top[key] = part
    result = [dict(part) for part in parts]
    spots = sorted(top)
    rng.shuffle(spots)
    for x, z in spots[: rng.randint(3, 4)]:
        under = top[(x, z)]
        frame = _part(result, "frame", x, under["y"] + 1, z, 0, (under["id"],))
        upper = _part(result, rng.choice(("window", "wall", "roof")), x, under["y"] + 2, z, rng.randrange(4), (frame,))
        if rng.random() < 0.6:
            _part(result, "module", x, under["y"] + 3, z, rng.randrange(4), (upper,))
    for part in result[len(parts):]:
        part["tier"] = level
    return result


def placeable(parts: list[dict], part: dict) -> bool:
    return not part["done"] and (not part["needs"] or any(parts[i]["done"] for i in part["needs"]))


def world_position(plot: int, part: dict) -> tuple[float, float, float]:
    x, z = plot_position(plot)
    return (x + part["x"] * CELL, height_of(part["y"]), z + part["z"] * CELL)


def height_of(level: int) -> float:
    """Centre of a grid layer: a flat slab for the foundations, full cells above."""
    return PLINTH / 2 if level == 0 else PLINTH + (level - 0.5) * CELL


def deal(members: list[str]) -> dict[str, list[str]]:
    """Every part type to exactly one builder, as evenly as it goes."""
    hands: dict[str, list[str]] = {member: [] for member in members}
    for index, kind in enumerate(KINDS):
        hands[members[index % len(members)]].append(kind)
    return hands


# ---- economy ---------------------------------------------------------------------
def new_colony(seed: int) -> dict:
    return {"seed": seed, "time": 0.0, "population": 20.0, "best": 20, "stock": dict(START_STOCK),
            "buildings": [], "next_id": 1, "meteor_in": 70.0, "won": False,
            "depot": [DEPOT[0], DEPOT[2]], "tubes": [], "launched": False, "fuelled": 0.0}


def working(building: dict) -> float:
    """What a building is worth now: its finished level, nothing while damaged."""
    if building["damaged"] or building["level"] < 1:
        return 0.0
    # A ship stage does not make the shipyard four times as big.
    return 1.0 if BUILDINGS[building["kind"]].get("flat") else factor(building["level"])


def power_of(building: dict, season: str) -> float:
    """What a building adds to the grid (negative: what it takes)."""
    power = BUILDINGS[building["kind"]]["power"] * working(building)
    sun, wind = (0.4, 1.35) if season == "winter" else (1.4, 0.85)
    return power * {"solar": sun, "wind": wind}.get(building["kind"], 1.0)


def production(colony: dict, building: dict, supplied: float = 1.0, share: float = 1.0, short: str = "") -> dict:
    """What a building really does now, for its panel; ``share`` and ``short`` come from the last step."""
    spec = BUILDINGS[building["kind"]]
    winter = season_of(colony["time"]) == "winter"
    worth = working(building)
    bonus = TUBE_BONUS if building["id"] in connected(colony) else 1.0
    cold = {"food", "wood"} if winter else set()
    makes = {name: rate * worth * supplied * share * bonus * (0.5 if name in cold else 1.0)
             for name, rate in spec.get("makes", {}).items()}
    reasons = []
    if worth:
        if short == "full":
            reasons.append("full")
        elif short and share < 0.999:
            reasons.append(f"missing:{short}")
        if supplied < 0.999 and (makes or spec.get("shield")):
            reasons.append("power")
        if cold & set(makes) or (winter and "food" in spec.get("gives", {})):
            reasons.append("winter")
    return {
        "makes": makes,
        "uses": {name: rate * worth * supplied * share for name, rate in spec.get("uses", {}).items()},
        "power": power_of(building, season_of(colony["time"])),
        "gives": {name: people * worth * (0.6 if winter and name == "food" else 1.0)
                  for name, people in spec.get("gives", {}).items()},
        "stores": {name: amount * worth for name, amount in {**spec.get("stores", {}), **spec.get("holds", {})}.items()},
        "shield": spec.get("shield", 0) * worth * supplied,
        "reasons": reasons,
    }


def totals(colony: dict) -> dict:
    """Capacities and power of the finished buildings, before shortages."""
    winter = season_of(colony["time"]) == "winter"
    made, needed = CAPSULE_POWER, 0.0
    gives = {name: float(CAPSULE_PEOPLE) for name in ("housing", "meals", "water", "oxygen", "food")}
    limits = dict(STOCK_LIMIT)
    heating = 0.0
    shield = 0.0
    for building in colony["buildings"]:
        worth = working(building)
        if not worth:
            continue
        spec = BUILDINGS[building["kind"]]
        power = power_of(building, season_of(colony["time"]))
        made += max(0.0, power)
        needed += max(0.0, -power)
        for name, people in spec.get("gives", {}).items():
            gives[name] += people * worth * (0.6 if winter and name == "food" else 1.0)
        for name, amount in spec.get("stores", {}).items():
            limits[name] += amount * worth
        if winter and building["kind"] in ("habitat", "canteen"):
            heating += 3.0 * worth
        shield += spec.get("shield", 0) * worth
    # Bigger colonies keep bigger stores, or no large upgrade could ever be paid.
    store = max((factor(b["level"]) for b in colony["buildings"]
                 if b["level"] and not BUILDINGS[b["kind"]].get("flat")), default=1.0)
    for name in SCALING:
        limits[name] *= max(1.0, store)
    # Warehouses add on top, after the scaling, so they do not count twice.
    for building in colony["buildings"]:
        for name, amount in BUILDINGS[building["kind"]].get("holds", {}).items():
            limits[name] += amount * working(building)
    return {"made": made, "needed": needed, "gives": gives, "limits": limits, "heating": heating, "shield": shield}


def step_economy(colony: dict, seconds: float) -> dict:
    """Advance the colony; returns what the windows show."""
    colony["time"] += seconds
    stock = colony["stock"]
    info = totals(colony)
    limits = info["limits"]
    # Heating burns wood first; what wood cannot cover has to come as electricity.
    wood_for_heat = min(stock["wood"], info["heating"] * 0.15 * seconds)
    stock["wood"] -= wood_for_heat
    unheated = info["heating"] - (wood_for_heat / (0.15 * seconds) if seconds else 0.0)
    demand = info["needed"] + max(0.0, unheated)
    balance = info["made"] - demand
    if balance >= 0:
        surplus = balance * seconds
        charged = min(surplus, max(0.0, limits["charge"] - stock["charge"]))
        stock["charge"] += charged
        surplus -= charged
        if limits["hydrogen"] > STOCK_LIMIT["hydrogen"]:
            rate = ELECTROLYSIS_RATE * (limits["hydrogen"] - STOCK_LIMIT["hydrogen"]) / 1500
            used = min(surplus, rate * seconds, max(0.0, limits["hydrogen"] - stock["hydrogen"]) / ELECTROLYSIS_LOSS)
            stock["hydrogen"] += used * ELECTROLYSIS_LOSS
        supplied = 1.0
    else:
        missing = -balance * seconds
        drawn = min(missing, stock["charge"])
        stock["charge"] -= drawn
        missing -= drawn
        burned = min(missing, stock["hydrogen"], max(FUEL_CELL_RATE, limits["hydrogen"] / 100) * seconds)
        stock["hydrogen"] -= burned
        missing -= burned
        supplied = 1.0 - (missing / (demand * seconds) if demand and seconds else 0.0)
    for name, rate in CAPSULE_MAKES.items():
        stock[name] += rate * seconds
    winter = season_of(colony["time"]) == "winter"
    linked = connected(colony)
    works: dict[int, tuple[float, str]] = {}   # building: (pace, what holds it back)
    span = seconds or 1.0
    for building in colony["buildings"]:
        worth = working(building) * supplied
        if not worth:
            continue
        spec = BUILDINGS[building["kind"]]
        makes = spec.get("makes", {})
        # A full store stops the works, so it does not eat its ingredients for nothing.
        if makes and all(stock[name] >= limits[name] for name in makes):
            works[building["id"]] = (0.0, "full")
            continue
        uses = spec.get("uses", {})
        # The scarcest ingredient sets the pace; only then is anything taken.
        share, short = 1.0, ""
        for name, rate in uses.items():
            # The smelter lives on ore alone; the later works leave a reserve for building.
            spare = max(0.0, stock[name] - RESERVE.get(name, 0.0)) / (rate * worth * span)
            if spare < share:
                share, short = spare, name
        works[building["id"]] = (share, short)
        if not seconds:
            continue
        for name, rate in uses.items():
            stock[name] -= rate * worth * share * seconds
        bonus = TUBE_BONUS if building["id"] in linked else 1.0
        for name, rate in makes.items():
            stock[name] += rate * worth * share * bonus * seconds * (0.5 if winter and name in ("food", "wood") else 1.0)
    lay_tubes(colony, seconds)
    # The finished ship is fuelled from the store.
    if ship(colony)["stages"] >= len(SHIP_STAGES) and colony["fuelled"] < SHIP_FUEL:
        taken = min(stock["fuel"], 6.0 * seconds, SHIP_FUEL - colony["fuelled"])
        stock["fuel"] -= taken
        colony["fuelled"] += taken
    for name, limit in limits.items():
        stock[name] = max(0.0, min(limit, stock[name]))

    gives = info["gives"]
    # Stored food and water carry the colony over a lean time.
    capacity = {name: CAPSULE_PEOPLE + (value - CAPSULE_PEOPLE) * supplied for name, value in gives.items()}
    for name, store in (("water", "water"), ("food", "food")):
        if stock[store] > limits[store] * 0.25:
            capacity[name] = max(capacity[name], gives[name])
    room = max(20.0, min(capacity.values()))
    population = colony["population"]
    if room > population:
        population = min(room, population + (population * 0.06 + 2.0) * seconds)
    else:
        population = max(room, population - (population - room) * 0.02 * seconds)
    colony["population"] = population
    colony["best"] = max(colony["best"], int(population))
    lacking = min(capacity, key=capacity.get)
    return {
        "power_made": round(info["made"]), "power_needed": round(demand), "supplied": round(supplied, 2),
        "capacity": {name: int(value) for name, value in capacity.items()}, "lacking": lacking,
        "limits": {name: int(value) for name, value in limits.items()},
        "shield": int(info["shield"] * supplied), "shield_needed": shield_needed(colony),
        "works": works,
        "tubes": [[tube[0], tube[1], round(tube[2], 2)] for tube in colony["tubes"]], "ship": ship(colony),
        "season": season_of(colony["time"]),
        "season_left": int(SEASON_SECONDS - colony["time"] % SEASON_SECONDS),
    }


def shield_needed(colony: dict) -> int:
    """How strong the shield should be for the colony's size."""
    return int(sum(factor(b["level"]) for b in colony["buildings"]
                   if b["level"] and b["kind"] != "shield" and not BUILDINGS[b["kind"]].get("flat")) * 0.6)


def meteor(colony: dict, strength: float, rng: random.Random) -> dict | None:
    """A meteorite: the shield holds it, or one building loses a few parts."""
    standing = [b for b in colony["buildings"] if b["level"] and not b["damaged"] and b["project"] == ""]
    if len(standing) < 3:
        return None
    needed = shield_needed(colony)
    if needed <= 0 or rng.random() < strength / needed:
        return {"held": True}
    building = rng.choice(standing)
    # Only parts nothing else rests on, so the repair never needs more than these.
    resting = {i for part in building["parts"] for i in part["needs"]}
    loose = [part for part in building["parts"] if part["id"] not in resting]
    for part in rng.sample(loose, min(3, len(loose))):
        part["done"] = False
    building["damaged"] = True
    building["project"] = "repair"
    return {"held": False, "building": building["id"], "kind": building["kind"]}
