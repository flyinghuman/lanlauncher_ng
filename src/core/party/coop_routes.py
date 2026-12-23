"""Cooperative passenger and freight networks."""

from collections import deque
from src.core.party.coop_board import Board, require

SITES = [
    (10, 30),
    (32, 18),
    (55, 32),
    (86, 19),
    (18, 73),
    (41, 82),
    (66, 65),
    (89, 79),
    (37, 50),
    (70, 16),
    (57, 88),
    (77, 45),
]
LINES = ("blue", "gold", "pink")


def next_stop(d, start, end):
    queue = deque([(start, None)])
    seen = {start}
    while queue:
        node, first = queue.popleft()
        if node == end:
            return first
        for a, b, _ in d["links"]:
            if node in (a, b):
                other = b if a == node else a
                if d["nodes"][other].get("signal") or d["nodes"][other].get("closed"):
                    continue
                if other not in seen and other != d.get("closed"):
                    queue.append((other, other if first is None else first))
                    seen.add(other)
    return None


class Network(Board):
    limit = 12

    def __init__(self, nodes, **state):
        super().__init__(
            nodes, cash=32, plans={}, pins={}, score=0, traffic=[], **state
        )

    def release(self, uid):
        self.data["plans"].pop(uid, None)
        self.data["pins"].pop(uid, None)

    def connect(self, uid, tool, i):
        d = self.data
        plans = d["plans"]
        if tool == "preview":
            require(uid in plans)
            plans[uid][3] = i
            return
        if tool == "pin":
            d["pins"][uid] = i
            return
        require(tool in (*LINES, "remove", "track"))
        start = plans.get(uid)
        if not start or start[1] != tool:
            require(all(p[0] != i for p in plans.values()))
            plans[uid] = [i, tool, d["time"] + 12, i]
            return
        a = start[0]
        if a == i:
            del plans[uid]
            return
        edge = next((e for e in d["links"] if a in e and i in e), None)
        if tool == "remove":
            require(edge)
            d["links"].remove(edge)
            d["cash"] += 1
        else:
            require(not edge)
            self.pay(cash=2)
            d["links"].append([a, i, tool])

        del plans[uid]

    def expire(self):
        d = self.data
        d["traffic"] = []
        d["plans"] = {k: p for k, p in d["plans"].items() if p[2] > d["time"]}


class Metro(Network):
    key, title = "metrolink", "Metro Link"

    def __init__(self):
        super().__init__(
            [dict(x=x, y=y, kind="station", queue=[]) for x, y in SITES[:5]],
            fleet=[1, 1, 1],
            closed=-1,
            rush=False,
            overload=20,
            votes={},
            bonus=0,
            upgrade="",
        )

    def release(self, uid):
        super().release(uid)
        self.data["votes"].pop(uid, None)

    def play(self, uid, tool, i, members):
        d = self.data
        if tool in ("grant", "capacity"):
            d["votes"][uid] = tool
        elif tool in ("bus0", "bus1", "bus2"):
            self.pay(cash=5)
            d["fleet"][int(tool[-1])] += 1
        else:
            require(i >= 0 and tool in (*LINES, "remove", "pin", "preview"))
            self.connect(uid, tool, i)

    def step(self):
        self.expire()
        d = self.data
        t = d["time"]
        nodes = d["nodes"]
        if t % 30 == 0 and len(nodes) < len(SITES):
            x, y = SITES[len(nodes)]
            nodes.append(dict(x=x, y=y, kind="station", queue=[]))
        if t % 60 == 0:
            votes = list(d["votes"].values())
            d["upgrade"] = (
                "capacity"
                if votes.count("capacity") > votes.count("grant")
                else "grant"
            )
            if d["upgrade"] == "capacity":
                d["bonus"] += 1
            else:
                d["cash"] += 10
            d["votes"].clear()
        d["closed"] = t // 60 % len(nodes) if t % 60 >= 54 else -1
        d["rush"] = 35 <= t % 60 < 50
        if t % 4 == 0:
            for a, node in enumerate(nodes):
                node["queue"] += [(a + 1 + t // 4 % (len(nodes) - 1)) % len(nodes)] * (
                    2 if d["rush"] else 1
                )
        if t % 2 == 0:
            seats = {
                tuple(sorted((a, b))): d["fleet"][LINES.index(line)] + d["bonus"]
                for a, b, line in d["links"]
            }
            arrivals = [[] for _ in nodes]
            for a, node in enumerate(nodes):
                node["delay"] = ""
                for dest in node["queue"]:
                    b = next_stop(d, a, dest) if a != d["closed"] else None
                    if b is None or not seats[tuple(sorted((a, b)))]:
                        node["delay"] = "unlinked" if b is None else "full"
                        arrivals[a].append(dest)
                    else:
                        seats[tuple(sorted((a, b)))] -= 1
                        if [a, b] not in d["traffic"]:
                            d["traffic"].append([a, b])
                        if b == dest:
                            d["score"] += 1
                            if d["score"] % 8 == 0:
                                d["cash"] += 1
                        else:
                            arrivals[b].append(dest)
            for node, q in zip(nodes, arrivals):
                node["queue"] = q
        d["overload"] = (
            d["overload"] - 1 if max(len(n["queue"]) for n in nodes) >= 18 else 20
        )
        if d["score"] >= 140:
            d["result"] = "won"
        elif not d["overload"]:
            d["result"] = "lost"


class Trains(Network):
    key, title = "tinytrains", "Tiny Trains"

    def __init__(self):
        kinds = "forest yard mill yard yard factory yard town"
        super().__init__(
            [
                dict(x=x, y=y, kind=k, stock=0, level=1, signal=False)
                for (x, y), k in zip(SITES, kinds.split())
            ],
            trains=[],
            switches={},
            orders=0,
            waits=0,
            deadline=240,
        )

    def play(self, uid, tool, i, members):
        require(i >= 0)
        d = self.data
        n = d["nodes"][i]
        if tool == "switch":
            exits = sorted(b if a == i else a for a, b, _ in d["links"] if i in (a, b))
            require(len(exits) >= 2)
            options = [-1, *exits]
            current = d["switches"].get(str(i), -1)
            d["switches"][str(i)] = options[(options.index(current) + 1) % len(options)]
        elif tool == "signal":
            n["signal"] = not n["signal"]
        elif tool == "upgrade":
            self.pay(cash=3)
            n["level"] += 1
        elif tool == "train":
            require(n["kind"] in ("forest", "mill", "factory") and len(d["trains"]) < 9)
            self.pay(cash=3)
            d["trains"].append(
                dict(
                    number=len(d["trains"]) + 1,
                    at=i,
                    source=i,
                    target={0: 2, 2: 5, 5: 7}[i],
                    load=0,
                    blocked=False,
                )
            )
        elif tool == "depot":
            require(n["kind"] == "yard")
            self.pay(cash=2)
            n["kind"] = "depot"
            n["level"] = 3
        else:
            require(tool in ("track", "remove", "pin", "preview"))
            self.connect(uid, tool, i)
            if tool == "remove":
                for key, exit_node in list(d["switches"].items()):
                    if not any(int(key) in e and exit_node in e for e in d["links"]):
                        del d["switches"][key]

    def step(self):
        self.expire()
        d = self.data
        nodes = d["nodes"]
        if d["time"] % 2 == 0:
            nodes[0]["stock"] = min(20, nodes[0]["stock"] + 1)
            reserved = set()
            for train in d["trains"]:
                a = train["at"]
                n = nodes[a]
                train["blocked"] = False
                if a == train["target"] and train["load"]:
                    n["stock"] += train["load"]
                    d["cash"] += train["load"]
                    if a == 7:
                        d["score"] += train["load"]
                    train["load"] = 0
                if a == train["source"] and not train["load"]:
                    train["load"] = min(n["stock"], n["level"] + 1)
                    n["stock"] -= train["load"]
                    if not train["load"]:
                        continue
                b = next_stop(
                    d, a, train["target"] if train["load"] else train["source"]
                )
                manual = d["switches"].get(str(a), -1)
                if manual >= 0 and train["load"]:
                    b = manual
                if (
                    b is None
                    or nodes[b]["signal"]
                    or (b, a) in reserved
                    or (a, b) in reserved
                    or sum(y == b for _, y in reserved) >= nodes[b]["level"]
                ):
                    d["waits"] += 1
                    train["blocked"] = True
                    continue
                reserved.add((a, b))
                train["at"] = b
                d["traffic"].append([a, b])
        d["orders"] = sum(d["score"] >= goal for goal in (5, 12, 20))
        if d["score"] >= 20:
            d["result"] = "won"
        elif d["time"] >= d["deadline"]:
            d["result"] = "lost"
