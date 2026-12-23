"""Shared expeditions. Each node represents a usable site, deck tile or module."""

import random
from src.core.party.coop_board import Board, require


class Crew(Board):
    def release(self, uid):
        self.data["crew"].pop(uid, None)

    def sync(self, members):
        for uid in members:
            self.data["crew"].setdefault(uid, dict(at=self.home, ready=False, energy=5))

    def join(self, members):
        self.sync(members)

    def ready(self):
        require(all(p["ready"] for p in self.data["crew"].values()))


class Raft(Crew):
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

    @staticmethod
    def adjacent(a, b):
        return abs(a % 5 - b % 5) + abs(a // 5 - b // 5) == 1

    def play(self, uid, tool, i, members):
        self.sync(members)
        d = self.data
        nodes = d["nodes"]
        p = d["crew"][uid]
        if tool == "ready":
            p["ready"] = True
        elif tool == "depart":
            self.ready()
            require(not d["sail"])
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
                require(
                    n["kind"] in ("sea", "drift")
                    and any(
                        self.adjacent(j, i) and v["kind"] not in ("sea", "drift")
                        for j, v in enumerate(nodes)
                    )
                )
                require(sum(v["kind"] in ("sea", "drift") for v in nodes) > 1)
                self.pay(wood=1)
                n["kind"] = "deck"
            elif tool == "recycle":
                require(n["kind"] in ("stove", "garden", "filter"))
                n["kind"] = "deck"
                d["wood"] += 2
            elif tool == "repair":
                require(n["broken"])
                self.pay(wood=1)
                n["broken"] = False
            elif tool == "move":
                require(
                    n["kind"] not in ("sea", "drift")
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
                require(
                    tool in ("stove", "garden", "filter")
                    and n["kind"] == "deck"
                    and not n["broken"]
                )
                self.pay(wood=2)
                n["kind"] = tool

    def step(self):
        d = self.data
        t = d["time"]
        deck = []
        for i, n in enumerate(d["nodes"]):
            if n["kind"] in ("sea", "drift"):
                n["kind"] = "drift" if (i + t // 3) % 4 == 0 else "sea"
            else:
                deck.append(i)
                if (
                    not n["broken"]
                    and t % 10 == 0
                    and n["kind"] in ("garden", "filter")
                ):
                    d["food" if n["kind"] == "garden" else "water"] += 1
        d["wind"] = 1 if t // 12 % 2 == 0 else -1
        if t % 24 == 0:
            d["nodes"][random.choice(deck)]["broken"] = True
        if not d["sail"]:
            d["speed"] = 0
            return
        if t % 12 == 0:
            for p in d["crew"].values():
                p["energy"] = max(0, p["energy"] - 1)
        damage = sum(n["broken"] for n in d["nodes"])
        balance = abs(sum(i % 5 - 2 for i in deck))
        speed = 2 + 2 * (d["heading"] == d["wind"]) - damage - min(2, balance // 3)
        d["speed"] = (
            max(0, speed) if any(q["energy"] for q in d["crew"].values()) else 0
        )
        d["distance"] += d["speed"]
        if d["distance"] >= 100 * (d["stop"] + 1):
            d.update(stop=d["stop"] + 1, sail=False, taken=False, speed=0)
            if d["stop"] == 3:
                d["result"] = "won"


class Island(Crew):
    key, title = "islandzero", "Island Zero"
    home = 0

    def __init__(self):
        middle = [
            "forest",
            "beach",
            "cave",
            "forest",
            "fruit",
            "reef",
        ]
        random.shuffle(middle)
        nodes = [
            dict(x=x, y=y, kind=k, seen=i == 0, closed=False)
            for i, ((x, y), k) in enumerate(
                zip(
                    [
                        (12, 54),
                        (30, 24),
                        (30, 78),
                        (49, 38),
                        (53, 76),
                        (71, 22),
                        (77, 71),
                        (90, 38),
                    ],
                    ["camp", *middle, "volcano"],
                )
            )
        ]
        super().__init__(
            nodes,
            crew={},
            wood=0,
            ore=0,
            food=3,
            tools=0,
            ship=0,
            deadline=180,
            warning=-1,
            contributions={},
        )
        self.data["links"] = [
            [a, b, "trail"]
            for a, b in [
                (0, 1),
                (0, 2),
                (1, 3),
                (2, 3),
                (2, 4),
                (3, 4),
                (3, 5),
                (4, 6),
                (5, 6),
                (5, 7),
                (6, 7),
            ]
        ]

    def release(self, uid):
        super().release(uid)
        self.data["contributions"].pop(uid, None)

    def play(self, uid, tool, i, members):
        self.sync(members)
        d = self.data
        p = d["crew"][uid]
        if tool == "move":
            require(
                i >= 0
                and not d["nodes"][i]["closed"]
                and i != p["at"]
                and any(i in e and p["at"] in e for e in d["links"])
            )
            p.update(at=i, ready=False)
            d["nodes"][i]["seen"] = True
            return
        site = d["nodes"][p["at"]]["kind"]
        if tool == "gather":
            require(site not in ("camp", "volcano"))
            resource = {"forest": "wood", "beach": "wood", "fruit": "food"}.get(
                site, "ore"
            )
            require(resource != "ore" or d["tools"])
            if resource != "food":
                self.pay(food=1)
            d[resource] += 4 if resource == "food" else 2
            counts = d["contributions"].setdefault(uid, {})
            counts[resource] = counts.get(resource, 0) + 1
        elif tool == "craft":
            require(not d["tools"])
            self.pay(wood=2)
            d["tools"] = 1
        else:
            require(site == "camp")
            if tool == "build":
                require(d["ship"] < 3)
                self.pay(wood=4, ore=2)
                d["ship"] += 1
            elif tool == "ready":
                p["ready"] = True
            else:
                require(tool == "depart" and d["ship"] == 3)
                self.ready()
                d["result"] = "won"

    def step(self):
        d = self.data
        t = d["time"]
        # The two outer trails always leave a path through the other branch.
        d["warning"] = 1 if 45 <= t < 60 else 6 if 105 <= t < 120 else -1
        for i in (1, 6):
            n = d["nodes"][i]
            n["closed"] = 60 <= t < 80 if i == 1 else 120 <= t < 140
            if n["closed"]:
                for p in d["crew"].values():
                    if p["at"] == i:
                        p["at"] = 0
        if t >= d["deadline"]:
            d["result"] = "lost"


class Rocket(Board):
    key, title = "rocketfactory", "Rocket Factory"
    limit = 12

    def __init__(self):
        nodes = [
            dict(x=x, y=y, kind=k, part="")
            for x, y, k in [
                (18, 23, "engine"),
                (18, 50, "tank"),
                (18, 77, "payload"),
                (65, 20, "nose"),
                (55, 46, "bay"),
                (75, 46, "bay"),
                (65, 73, "base"),
            ]
        ]
        super().__init__(
            nodes,
            stock=12,
            queue=[],
            engine=0,
            tank=0,
            payload=0,
            mass=0,
            balance=0,
            thrust=0,
            fuel=0,
            phase="assembly",
            test=0,
            check=0,
            altitude=100,
            speed=2,
            offset=24,
            burn=0,
        )

    def play(self, uid, tool, i, members):
        d = self.data
        if d["phase"] == "flight":
            require(tool in ("west", "east", "burn") and d["fuel"] > 0)
            if tool == "burn":
                require(not d["burn"])
                d["burn"] = 1
            else:
                d["offset"] += 5 if tool == "east" else -5
            d["fuel"] -= 1
        elif tool == "produce":
            require(0 <= i < 3)
            self.pay(stock=2)
            d["queue"].append(d["nodes"][i]["kind"])
        elif tool in ("engine", "tank", "payload"):
            require(
                i >= 3
                and not d["nodes"][i]["part"]
                and tool == ("payload", "tank", "tank", "engine")[i - 3]
            )
            self.pay(**{tool: 1})
            d["nodes"][i]["part"] = tool
            d["balance"] += (i == 5) - (i == 4)
            d["mass"] += {"engine": 4, "tank": 2, "payload": 1}[tool]
            if tool == "engine":
                d["thrust"] = 12
        elif tool == "test":
            require(d["mass"] == 9 and d["balance"] == 0 and d["thrust"] > d["mass"])
            d["test"] = 1
        elif tool == "fuel":
            require(d["test"])
            d["fuel"] = 36
        elif tool == "check":
            require(d["fuel"] == 36)
            d["check"] = 1
        else:
            require(tool == "launch" and d["check"])
            d.update(phase="flight", altitude=100, offset=24, speed=2, burn=0, check=0)

    def step(self):
        d = self.data
        if d["phase"] != "flight":
            if d["time"] % 3 == 0:
                d["stock"] = min(12, d["stock"] + 2)
                if d["queue"]:
                    d[d["queue"].pop(0)] += 1
            return
        d["speed"] = max(1, d["speed"] + 1 - 3 * d["burn"])
        d["burn"] = 0
        d["altitude"] = max(0, d["altitude"] - d["speed"])
        if not d["altitude"]:
            if abs(d["offset"]) <= 4 and d["speed"] <= 4:
                d["result"] = "won"
            else:
                d.update(phase="retry", fuel=0)
