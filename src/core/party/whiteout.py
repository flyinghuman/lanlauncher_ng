"""Whiteout Valley. Time is simulation seconds, so pauses also stop the weather."""

import random

from src.core.party.coop_board import Board, require

HOME = 7
DAY = 60
DAYS = 5
RECIPES = {
    "shelter": {"wood": 3},
    "kitchen": {"wood": 4},
    "heater": {"wood": 2, "coal": 1},
}
HARVEST = {
    "forest": ("wood", 3),
    "mine": ("coal", 2),
    "lake": ("food", 4),
    "wreck": ("parts", 1),
}


def distance(a, b):
    return abs(a % 5 - b % 5) + abs(a // 5 - b // 5)


class Whiteout(Board):
    key, title = "whiteoutvalley", "Whiteout Valley"

    def __init__(self):
        # Keep the four plots around the camp available for construction.
        outer = [
            "forest",
            "forest",
            "mine",
            "mine",
            "lake",
            "lake",
            "wreck",
            "radio",
            "snow",
            "snow",
        ]
        random.shuffle(outer)
        nodes = []
        for i in range(15):
            reach = distance(HOME, i)
            kind = "fire" if not reach else "snow" if reach == 1 else outer.pop()
            nodes.append(
                dict(
                    x=10 + 20 * (i % 5),
                    y=25 + 29 * (i // 5),
                    kind=kind,
                    heat=55 if i == HOME else 0,
                )
            )
        super().__init__(
            nodes,
            crew={},
            mission="winter",
            wood=5,
            coal=1,
            food=4,
            parts=0,
            repairs=0,
            rescue=-1,
            deadline=DAY * DAYS,
            day=1,
            night=False,
            storm=False,
            gust=1,
            forecast=0,
            temperature=-8,
        )
        self.storms = [day * DAY + random.randint(20, 40) for day in range(DAYS)]
        self.weather()
        self.zones()

    def join(self, members):
        for uid in members:
            self.data["crew"].setdefault(
                uid, dict(at=HOME, warmth=100, energy=100, down=False)
            )

    def release(self, uid):
        self.data["crew"].pop(uid, None)

    def weather(self):
        d = self.data
        t = min(d["time"], d["deadline"] - 1)
        day = t // DAY
        storm = self.storms[day]
        d["day"] = day + 1
        d["night"] = t % DAY >= 38
        d["gust"] = 1 if (t // 15) % 2 == 0 else -1
        d["storm"] = storm <= t < storm + 15
        d["forecast"] = next((start - t for start in self.storms if start > t), -1)
        d["temperature"] = -8 - day * 3 - 10 * d["night"] - 14 * d["storm"]

    def zones(self):
        d = self.data
        nodes = d["nodes"]
        for i, n in enumerate(nodes):
            n["zone"] = []
            if n["heat"]:
                for j in range(len(nodes)):
                    # A heater resists the wind. An open fire loses its upwind tile.
                    if distance(i, j) <= 1 and not (
                        n["kind"] == "fire" and d["storm"] and i - j == d["gust"]
                    ):
                        n["zone"].append(j)
        for i, n in enumerate(nodes):
            n["warm"] = any(i in source["zone"] for source in nodes)

    def play(self, uid, tool, i, members):
        d = self.data
        p = d["crew"][uid]
        require(not p["down"])
        at = p["at"]
        n = d["nodes"][at]
        kind = n["kind"]
        if tool == "move":
            require(i >= 0 and distance(at, i) == 1)
            p["at"] = i
            p["energy"] -= 1
        elif tool == "gather":
            require(kind in HARVEST)
            item, count = HARVEST[kind]
            require(item != "parts" or d["mission"] == "expedition")
            d[item] += count
            p["energy"] -= 4
        elif tool in RECIPES:
            require(kind == "snow")
            self.pay(**RECIPES[tool])
            n["kind"] = tool
            if tool == "heater":
                n["heat"] = 60
        elif tool == "stoke":
            require(kind in ("fire", "heater") and n["heat"] <= 90)
            if d["coal"]:
                self.pay(coal=1)
                n["heat"] += 60
            else:
                self.pay(wood=1)
                n["heat"] += 25
        elif tool == "carry":
            require(i >= 0 and i != at and d["nodes"][i]["warm"])
            guests = [q for q in d["crew"].values() if q["down"] and q["at"] == at]
            require(guests)
            for q in guests:
                q["at"] = i
            p["at"] = i
        elif tool == "meal":
            require(i >= 0 and any(site["kind"] == "kitchen" for site in d["nodes"]))
            guests = [
                q
                for q in d["crew"].values()
                if q["at"] == i and (q["energy"] < 100 or q["warmth"] < 100)
            ]
            require(guests)
            self.pay(food=len(guests))
            for q in guests:
                q["energy"] = min(100, q["energy"] + 65)
                q["warmth"] = min(100, q["warmth"] + 30)
                if d["nodes"][i]["warm"]:
                    q["down"] = False
        elif tool == "transmit":
            require(
                d["mission"] == "expedition" and kind == "radio" and d["repairs"] < 3
            )
            self.pay(parts=1, coal=1, wood=2)
            d["repairs"] += 1
            if d["repairs"] == 3:
                d["rescue"] = 30
        else:
            require(False)
        self.zones()
        self.check()

    def check(self):
        d = self.data
        crew = list(d["crew"].values())
        for p in crew:
            p["energy"] = max(0, p["energy"])
            if not p["energy"] or not p["warmth"]:
                p["down"] = True
        if all(p["down"] for p in crew):
            d["result"] = "lost"
        elif d["rescue"] == 0 and all(p["at"] == HOME for p in crew):
            d["result"] = "won"
        elif d["time"] >= d["deadline"]:
            d["result"] = "won" if d["mission"] == "winter" else "lost"

    def step(self):
        d = self.data
        self.weather()
        for n in d["nodes"]:
            n["heat"] = max(0, n["heat"] - 1)
        self.zones()
        if d["rescue"] > 0:
            d["rescue"] -= 1
        for p in d["crew"].values():
            n = d["nodes"][p["at"]]
            if n["warm"]:
                p["warmth"] = min(100, p["warmth"] + 5)
            elif n["kind"] != "shelter":
                p["warmth"] = max(0, p["warmth"] - 1 - int(-d["temperature"] // 12))
            if d["time"] % 2 == 0 and not p["down"]:
                p["energy"] -= 1
            if p["down"] and n["warm"] and p["warmth"] >= 30:
                p.update(down=False, energy=max(20, p["energy"]))
        self.check()
