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


def hops(d, start, end):
    """Number of links between two stops, None without a way."""
    node, count = start, 0
    while node != end:
        node = next_stop(d, node, end)
        if node is None:
            return None
        count += 1
    return count


class Network(Board):
    limit = 12

    def __init__(self, nodes, **state):
        super().__init__(
            nodes, cash=32, plans={}, pins={}, brush={}, score=0, traffic=[], **state
        )

    def release(self, uid):
        self.data["plans"].pop(uid, None)
        self.data["pins"].pop(uid, None)
        self.data["brush"].pop(uid, None)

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
        if tool != "remove":
            d["brush"][uid] = tool
        start = plans.get(uid)
        if not start or start[1] != tool:
            require(all(p[0] != i for p in plans.values()))
            plans[uid] = [i, tool, d["time"] + 12, i]
            return
        a = start[0]
        if a == i:
            del plans[uid]
            return
        between = [e for e in d["links"] if a in e and i in e]
        if tool == "remove":
            require(between)
            # Of parallel lines: the colour this player drew with last, else the newest.
            own = [e for e in between if e[2] == d["brush"].get(uid)]
            d["links"].remove((own or between)[-1])
            d["cash"] += 1
        else:
            # Lines of other colours may run side by side.
            require(all(e[2] != tool for e in between))
            self.pay(cash=2)
            d["links"].append([a, i, tool])

        del plans[uid]

    def expire(self):
        d = self.data
        d["traffic"] = []
        d["plans"] = {k: p for k, p in d["plans"].items() if p[2] > d["time"]}


class Metro(Network):
    """Passengers ride trains that visibly run along the lines of their colour."""

    key, title = "metrolink", "Metro Link"
    # Seconds per link for the three speed levels, and what the next level costs.
    RIDE = (4, 3, 2)
    SPEED_COST = (6, 10)
    TRAIN_COST, DOUBLE_COST = 5, 8
    ENGINE_SEATS, WAGON_SEATS = 4, 6
    MAX_WAGONS, MAX_TRAINS = 4, 3

    def __init__(self):
        super().__init__(
            [dict(x=x, y=y, kind="station", queue=[]) for x, y in SITES[:5]],
            convoys=[],
            depot=0,
            closed=-1,
            rush=False,
            overload=20,
            votes={},
            upgrade="",
            prices=dict(
                train=self.TRAIN_COST,
                speed=list(self.SPEED_COST),
                double=self.DOUBLE_COST,
                wagons=self.MAX_WAGONS,
                trains=self.MAX_TRAINS,
            ),
        )

    def release(self, uid):
        super().release(uid)
        self.data["votes"].pop(uid, None)

    def add_train(self, line, at):
        d = self.data
        d["convoys"].append(
            dict(
                line=line,
                at=at,
                to=at,
                last=-1,
                progress=0,
                duration=self.RIDE[0],
                wagons=0,
                speed=0,
                double=False,
                seats=self.ENGINE_SEATS,
                riders=[],
                seen={},
            )
        )

    def of_line(self, line):
        return [c for c in self.data["convoys"] if c["line"] == line]

    def stops(self, line):
        """Neighbours of every station on one colour."""
        result = {}
        for a, b, colour in self.data["links"]:
            if colour == LINES[line]:
                result.setdefault(a, []).append(b)
                result.setdefault(b, []).append(a)
        return result

    def unserved(self, line):
        """Stops of one colour on a segment that none of its trains can reach."""
        stops = self.stops(line)
        reached = {c["at"] for c in self.of_line(line) if c["at"] in stops}
        pending = list(reached)
        while pending:
            for n in stops[pending.pop()]:
                if n not in reached:
                    reached.add(n)
                    pending.append(n)
        return set(stops) - reached

    def play(self, uid, tool, i, members):
        d = self.data
        if tool in ("grant", "wagon"):
            d["votes"][uid] = tool
        elif tool in ("bus0", "bus1", "bus2"):
            line = int(tool[-1])
            stops = self.stops(line)
            require(stops and len(self.of_line(line)) < self.MAX_TRAINS)
            self.pay(cash=self.TRAIN_COST)
            # A segment without a train first; at an end, so that it runs through all of it.
            where = self.unserved(line) or stops
            self.add_train(line, min(where, key=lambda n: (len(stops[n]), n)))
        elif tool.startswith(("wagon", "speed", "double")):
            self.improve(tool)
        else:
            require(i >= 0 and tool in (*LINES, "remove", "pin", "preview"))
            self.connect(uid, tool, i)
            self.settle()

    def improve(self, tool):
        name = tool.rstrip("0123456789")
        number = tool[len(name) :]
        convoys = self.data["convoys"]
        require(number.isdigit() and int(number) < len(convoys))
        train = convoys[int(number)]
        if name == "wagon":
            require(train["wagons"] < self.MAX_WAGONS)
            self.pay(depot=1)
            train["wagons"] += 1
        elif name == "speed":
            require(train["speed"] < len(self.SPEED_COST))
            self.pay(cash=self.SPEED_COST[train["speed"]])
            # Takes effect on the next link: the train on its way keeps its pace.
            train["speed"] += 1
        else:
            require(name == "double" and not train["double"])
            self.pay(cash=self.DOUBLE_COST)
            train["double"] = True
        per_wagon = self.WAGON_SEATS * (2 if train["double"] else 1)
        train["seats"] = self.ENGINE_SEATS + train["wagons"] * per_wagon

    def settle(self):
        """Keep the trains on the track after links were added or removed."""
        d = self.data
        for line in range(len(LINES)):
            stops = self.stops(line)
            if stops and not self.of_line(line):
                self.add_train(line, min(stops, key=lambda n: (len(stops[n]), n)))
        for train in d["convoys"]:
            stops = self.stops(train["line"])
            if train["progress"] and train["to"] not in stops.get(train["at"], ()):
                train.update(to=train["at"], progress=0)
            if not train["progress"] and stops and train["at"] not in stops:
                # Its station left the line: on to one that is still part of it.
                train["at"] = train["to"] = min(stops)
                train["last"] = -1

    def depart(self, train):
        """Choose the next stop, let passengers change trains and set off."""
        d = self.data
        a = train["at"]
        ahead = [n for n in self.stops(train["line"]).get(a, []) if n != d["closed"]]
        if not ahead:
            return
        # Turn back only at an end; otherwise the stop not visited for the longest time.
        ahead = [n for n in ahead if n != train["last"]] or ahead
        b = min(ahead, key=lambda n: (train["seen"].get(str(n), -1), n))
        distance = {}

        def closer(dest):
            if dest not in distance:
                here = hops(d, a, dest)
                there = hops(d, b, dest)
                distance[dest] = there is not None and (here is None or there < here)
            return distance[dest]

        node = d["nodes"][a]
        if a != d["closed"]:
            node["queue"] += [v for v in train["riders"] if not closer(v)]
            train["riders"] = [v for v in train["riders"] if closer(v)]
            waiting = []
            for dest in node["queue"]:
                if closer(dest) and len(train["riders"]) < train["seats"]:
                    train["riders"].append(dest)
                else:
                    if closer(dest):
                        node["delay"] = "full"
                    waiting.append(dest)
            node["queue"] = waiting
        train.update(to=b, duration=self.RIDE[train["speed"]], progress=1)

    def arrive(self, train):
        d = self.data
        train.update(last=train["at"], at=train["to"], progress=0)
        train["seen"][str(train["at"])] = d["time"]
        for dest in train["riders"]:
            if dest == train["at"]:
                d["score"] += 1
                if d["score"] % 8 == 0:
                    d["cash"] += 1
        train["riders"] = [v for v in train["riders"] if v != train["at"]]

    def step(self):
        self.expire()
        d = self.data
        t = d["time"]
        nodes = d["nodes"]
        if t % 30 == 0 and len(nodes) < len(SITES):
            x, y = SITES[len(nodes)]
            nodes.append(dict(x=x, y=y, kind="station", queue=[]))
        if t % 60 == 0:
            d["depot"] += 1
            votes = list(d["votes"].values())
            d["upgrade"] = (
                "wagon" if votes.count("wagon") > votes.count("grant") else "grant"
            )
            if d["upgrade"] == "wagon":
                d["depot"] += 1
            else:
                d["cash"] += 10
            d["votes"].clear()
        d["closed"] = t // 60 % len(nodes) if t % 60 >= 54 else -1
        d["rush"] = 35 <= t % 60 < 50
        if t % 5 == 0:
            for a, node in enumerate(nodes):
                node["queue"] += [(a + 1 + t // 5 % (len(nodes) - 1)) % len(nodes)] * (
                    2 if d["rush"] else 1
                )
        for node in nodes:
            node["delay"] = ""
        for train in d["convoys"]:
            if not train["progress"]:
                self.depart(train)
            elif train["progress"] < train["duration"]:
                train["progress"] += 1
            # One tick at the station before leaving again, so the arrival is seen.
            if train["progress"] >= train["duration"]:
                self.arrive(train)
        lines = [(self.stops(i), self.unserved(i)) for i in range(len(LINES))]
        for a, node in enumerate(nodes):
            if any(hops(d, a, dest) is None for dest in set(node["queue"])):
                node["delay"] = "unlinked"
            elif (
                node["queue"]
                and any(a in stops for stops, _ in lines)
                and all(a in unserved for stops, unserved in lines if a in stops)
            ):
                node["delay"] = "notrain"
        d["overload"] = (
            d["overload"] - 1 if max(len(n["queue"]) for n in nodes) >= 18 else 20
        )
        if d["score"] >= 140:
            d["result"] = "won"
        elif not d["overload"]:
            d["result"] = "lost"
