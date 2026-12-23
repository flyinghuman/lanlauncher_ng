"""Raft Colony. Each node is a tile of a 5x3 grid: sea, driftwood or a usable deck tile."""

import random
from src.core.party.coop_board import Board, require

BUILDINGS = ("filter", "garden", "stove")
WATER = ("sea", "drift")
DRIFT, PRODUCE, ENERGY, WIND, STORM = 6, 10, 12, 12, 24
TIRED = 2


class Raft(Board):
    key, title = "raftcolony", "Raft Colony"
    home = 7

    def __init__(self):
        nodes = [
            dict(
                x=12 + 19 * (i % 5),
                y=26 + 26 * (i // 5),
                kind="deck" if i in (6, 7, 8) else ("drift" if i % 4 == 0 else "sea"),
                broken=False,
            )
            for i in range(15)
        ]
        super().__init__(
            nodes,
            crew={},
            wood=6,
            food=2,
            water=2,
            wind=1,
            heading=0,
            sail=False,
            distance=0,
            stop=0,
            speed=0,
        )
        self.refresh()

    @staticmethod
    def adjacent(a, b):
        return abs(a % 5 - b % 5) + abs(a // 5 - b // 5) == 1

    def sync(self, members):
        for uid in members:
            self.data["crew"].setdefault(uid, dict(at=self.home, ready=False, energy=5))

    def join(self, members):
        self.sync(members)
        self.refresh()

    def release(self, uid):
        self.data["crew"].pop(uid, None)
        self.refresh()

    def extendable(self, i):
        nodes = self.data["nodes"]
        return (
            nodes[i]["kind"] in WATER
            and any(
                self.adjacent(j, i) and v["kind"] not in WATER
                for j, v in enumerate(nodes)
            )
            and sum(v["kind"] in WATER for v in nodes) > 1
        )

    def play(self, uid, tool, i, members):
        self.sync(members)
        self.act(uid, tool, i)
        self.refresh()

    def act(self, uid, tool, i):
        d = self.data
        nodes = d["nodes"]
        p = d["crew"][uid]
        if tool == "ready":
            p["ready"] = True
        elif tool == "depart":
            require(not d["sail"] and all(q["ready"] for q in d["crew"].values()))
            d["sail"] = True
            for person in d["crew"].values():
                person["ready"] = False
        elif tool in ("west", "east"):
            d["heading"] = 1 if tool == "east" else -1
        elif tool == "supply":
            require(d["stop"] > 0 and not d["sail"] and not d.get("taken"))
            d.update(
                wood=d["wood"] + 5, food=d["food"] + 3, water=d["water"] + 3, taken=True
            )
        else:
            require(i >= 0)
            n = nodes[i]
            if tool == "collect":
                require(n["kind"] == "drift")
                d["wood"] += 2
                n["kind"] = "sea"
            elif tool == "extend":
                require(self.extendable(i))
                self.pay(wood=1)
                n["kind"] = "deck"
            elif tool == "recycle":
                require(n["kind"] in BUILDINGS)
                n["kind"] = "deck"
                d["wood"] += 2
            elif tool == "repair":
                require(n["broken"])
                self.pay(wood=1)
                n["broken"] = False
            elif tool == "move":
                require(
                    n["kind"] not in WATER
                    and p["energy"]
                    and self.adjacent(p["at"], i)
                )
                p["at"] = i
            elif tool == "meal":
                require(any(v["kind"] == "stove" and not v["broken"] for v in nodes))
                guests = [
                    q for q in d["crew"].values() if q["at"] == i and q["energy"] < 5
                ]
                require(guests)
                self.pay(food=1, water=1)
                for q in guests:
                    q["energy"] = 5
            else:
                require(tool in BUILDINGS and n["kind"] == "deck" and not n["broken"])
                self.pay(wood=2)
                n["kind"] = tool

    def step(self):
        d = self.data
        t = d["time"]
        deck = []
        for i, n in enumerate(d["nodes"]):
            if n["kind"] in WATER:
                # Only at the change of the interval: collected wood must stay gone.
                if t % DRIFT == 0:
                    n["kind"] = "drift" if (i + t // DRIFT) % 4 == 0 else "sea"
            else:
                deck.append(i)
                if not n["broken"] and t % PRODUCE == 0:
                    if n["kind"] in ("garden", "filter"):
                        d["food" if n["kind"] == "garden" else "water"] += 1
        d["wind"] = 1 if t // WIND % 2 == 0 else -1
        if t % STORM == 0:
            d["nodes"][random.choice(deck)]["broken"] = True
        self.sail_on()
        self.refresh()

    def handling(self):
        """What slows or speeds the raft: following wind, damaged tiles, a lopsided deck."""
        d = self.data
        lean = sum(
            i % 5 - 2 for i, n in enumerate(d["nodes"]) if n["kind"] not in WATER
        )
        return (
            2 * (d["heading"] == d["wind"]),
            sum(n["broken"] for n in d["nodes"]),
            min(2, abs(lean) // 3),
            lean,
        )

    def sail_on(self):
        d = self.data
        if not d["sail"]:
            d["speed"] = 0
            return
        if d["time"] % ENERGY == 0:
            for p in d["crew"].values():
                p["energy"] = max(0, p["energy"] - 1)
        tail, damage, tilt, _ = self.handling()
        d["speed"] = (
            max(0, 2 + tail - damage - tilt)
            if any(q["energy"] for q in d["crew"].values())
            else 0
        )
        d["distance"] += d["speed"]
        if d["distance"] >= 100 * (d["stop"] + 1):
            d.update(stop=d["stop"] + 1, sail=False, taken=False, speed=0)
            if d["stop"] == 3:
                d["result"] = "won"

    def refresh(self):
        d = self.data
        d["tail"], d["damage"], d["tilt"], _ = self.handling()
        d["next_wind"] = WIND - d["time"] % WIND
        d["next_storm"] = STORM - d["time"] % STORM
        d["tasks"] = [] if d["result"] else self.tasks()

    def tasks(self):
        """What the crew should do, most urgent first: a key, the button and the tile."""
        d = self.data
        nodes = d["nodes"]
        out = []

        def add(key, tool="", node=-1):
            if not any(task["key"] == key for task in out):
                out.append(dict(key=key, tool=tool, node=node))

        def first(test):
            return next((i for i, n in enumerate(nodes) if test(i, n)), -1)

        def need_wood(amount):
            if d["wood"] >= amount:
                return False
            drift = first(lambda i, n: n["kind"] == "drift")
            add("wood", "grab", drift) if drift >= 0 else add("wait_drift")
            return True

        def repair():
            broken = first(lambda i, n: n["broken"])
            if broken >= 0 and not need_wood(1):
                add("repair", "grab", broken)

        def build(kind=""):
            built = {n["kind"] for n in nodes}
            missing = kind or next((k for k in BUILDINGS if k not in built), "")
            if not missing:
                return
            free = first(lambda i, n: n["kind"] == "deck" and not n["broken"])
            if free >= 0:
                if not need_wood(2):
                    add("build_" + missing, missing, free)
                return
            damaged = first(lambda i, n: n["kind"] == "deck")
            if damaged >= 0:
                if not need_wood(1):
                    add("repair", "grab", damaged)
            elif not need_wood(1):
                add("extend", "extend", first(lambda i, n: self.extendable(i)))

        def feed():
            tired = [p for p in d["crew"].values() if p["energy"] <= TIRED]
            if not tired or not any(
                n["kind"] == "stove" and not n["broken"] for n in nodes
            ):
                return
            if d["food"] and d["water"]:
                add("feed", "grab", min(tired, key=lambda p: p["energy"])["at"])
                return
            # Waiting only helps while what is missing is being produced.
            for resource, kind in (("food", "garden"), ("water", "filter")):
                if d[resource]:
                    continue
                sources = [i for i, n in enumerate(nodes) if n["kind"] == kind]
                if not sources:
                    build(kind)
                elif all(nodes[i]["broken"] for i in sources):
                    if not need_wood(1):
                        add("repair", "grab", sources[0])
                else:
                    continue
                return
            add("wait_food")

        if not d["sail"]:
            if d["stop"] and not d.get("taken"):
                add("supply", "supply")
            build()
            repair()
            feed()
            if d["crew"] and all(p["ready"] for p in d["crew"].values()):
                add("depart", "depart")
            else:
                add("ready", "ready")
            return out

        feed()
        if d["heading"] != d["wind"]:
            side = "east" if d["wind"] == 1 else "west"
            add("sail_" + side, side)
        repair()
        build()
        if d["wood"] < 2:
            need_wood(2)
        _, _, tilt, lean = self.handling()
        if tilt and d["wood"]:
            light = -1 if lean > 0 else 1
            spot = first(lambda i, n: self.extendable(i) and (i % 5 - 2) * light > 0)
            if spot >= 0:
                add("balance", "extend", spot)
        add("cruise")
        return out
