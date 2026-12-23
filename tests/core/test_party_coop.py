"""Cooperative LAN games, from shared rooms to playable winning paths."""

import random
import unittest
from unittest.mock import patch

from src.core.party.coop import CoopRoom, GAMES
from src.core.party.coop_routes import SITES, Metro
from src.core.party.coop_raft import Raft
from src.core.party.events import PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.rooms import PartyGameRooms
from src.core.party.service import PartyService


def advance(game, count=1):
    for _ in range(count):
        if game.data["result"]:
            break
        game.data["time"] += 1
        game.step()


def play(game, tool, i=-1, who="a"):
    game.play(who, tool, i, ["a", "b"])


def link(game, tool, a, b):
    play(game, tool, a)
    play(game, tool, b)


def follow(game, task, uid):
    """Do what the guide says, as a player who only reads its first line would."""
    tool, node = task["tool"], task["node"]
    if not tool:
        return
    if tool == "grab":
        n = game.data["nodes"][node]
        if task["key"] == "feed":
            tool = "meal"
        else:
            tool = "repair" if n["broken"] else "collect"
    if tool == "ready" and game.data["crew"][uid]["ready"]:
        return
    # Not play(): that would add a second player to a solo crew.
    game.play(uid, tool, node, game.data["crew"])


class GameTests(unittest.TestCase):
    def test_shared_rooms(self):
        admin = PartyClient(
            client_id="-".join(["AAAAAAA"] * 8), nickname="Ada", admin=True
        )
        registry = PartyClientRegistry(None, admin_identity=lambda: admin)
        uid = "-".join(["BBBBBBB"] * 8)
        registry.issue(uid)
        guest = registry.get(uid)
        service = PartyService(registry, PartyEventBus(), admin_identity=lambda: admin)
        for key, rules in GAMES.items():
            with self.subTest(key), patch("src.core.party.coop.threading.Thread"):
                rooms = PartyGameRooms(
                    service,
                    key,
                    lambda view: CoopRoom(view, lambda *_: None, rules),
                    max_players=rules.limit,
                )
                payload = {}

                def call(verb, client=admin, **kw):
                    return service.perform(client, key + "." + verb, payload | kw)

                payload["room"] = call("create")["room"]
                payload["round"] = call("state")["round"]["id"]
                self.assertTrue(call("start")["ok"])
                self.assertFalse(call("play", guest, tool="move", node=1)["ok"])
                self.assertTrue(call("join", guest)["ok"])
                self.assertEqual(call("state")["round"], call("state", guest)["round"])
                self.assertFalse(call("stop", guest)["ok"])
                self.assertFalse(call("play", guest, tool="move", node=True)["ok"])
                self.assertTrue(call("pause", guest, paused=True)["ok"])
                self.assertFalse(call("play", tool="pin", node=0)["ok"])
                rooms._offline(uid)
                self.assertTrue(call("join", guest)["ok"])
                self.assertTrue(call("pause", paused=False)["ok"])
                self.assertTrue(call("stop")["ok"])
                self.assertTrue(call("rematch")["ok"])
                self.assertFalse(call("stop")["ok"])
                payload["round"] = call("state")["round"]["id"]
                self.assertTrue(call("reset")["ok"])
                self.assertEqual(call("state")["round"]["status"], "lobby")
                rooms._offline(admin.client_id)
                rooms._offline(uid)
                self.assertIsNone(call("state")["round"])

    def test_metro_trains_ride_and_passengers_change(self):
        game = Metro()
        d = game.data
        link(game, "blue", 0, 1)
        link(game, "gold", 1, 2)
        self.assertEqual([(c["line"], c["at"], c["seats"]) for c in d["convoys"]], [(0, 0, 4), (1, 1, 4)])
        blue, gold = d["convoys"]
        d["nodes"][0]["queue"] = [2]
        advance(game)
        # Station 2 is only on the gold line: ride blue to the interchange.
        self.assertEqual((blue["to"], blue["progress"], blue["riders"]), (1, 1, [2]))
        self.assertEqual(d["nodes"][0]["queue"], [])
        advance(game, 3)
        self.assertEqual((blue["at"], blue["progress"]), (1, 0))
        d["nodes"][1]["queue"], blue["riders"], gold["riders"] = [], [2], []
        gold.update(at=1, to=1, progress=0)
        d["time"], d["nodes"][0]["queue"] = 10, []
        game.depart(blue)  # turns back: the rider leaves to change
        game.depart(gold)
        self.assertEqual(gold["riders"], [2])
        score = d["score"]
        advance(game, 3)
        self.assertEqual(d["score"], score + 1)

    def test_metro_wagons_upgrades_and_capacity(self):
        game = Metro()
        d = game.data
        with self.assertRaises(ValueError):
            play(game, "bus0")  # no blue track yet
        link(game, "blue", 0, 1)
        train = d["convoys"][0]
        for tool in ("wagon0", "speed1", "wagonx", "speed"):
            with self.subTest(tool), self.assertRaises(ValueError):
                play(game, tool)
        advance(game, 60)
        self.assertEqual((d["depot"], d["upgrade"]), (1, "grant"))
        play(game, "wagon0")
        self.assertEqual((d["depot"], train["wagons"], train["seats"]), (0, 1, 10))
        d["cash"] = 29
        play(game, "double0")
        self.assertEqual(train["seats"], 16)
        play(game, "speed0")
        play(game, "speed0")
        self.assertEqual((d["cash"], train["speed"]), (5, 2))
        for tool in ("speed0", "double0"):
            with self.subTest(tool), self.assertRaises(ValueError):
                play(game, tool)
        train.update(progress=0, to=train["at"], riders=[], last=-1)
        other = 1 - train["at"]
        d["nodes"][train["at"]]["queue"] = [other] * 20
        game.depart(train)
        self.assertEqual((len(train["riders"]), train["duration"]), (16, 2))
        self.assertEqual(len(d["nodes"][train["at"]]["queue"]), 4)
        self.assertEqual(d["nodes"][train["at"]]["delay"], "full")
        play(game, "bus0")
        self.assertEqual((len(d["convoys"]), d["cash"]), (2, 0))

    def test_metro_separate_segment_gets_its_own_train(self):
        game = Metro()
        d = game.data
        link(game, "blue", 0, 1)
        link(game, "blue", 2, 3)
        d["nodes"][2]["queue"] = [3]
        advance(game)
        self.assertEqual(len(d["convoys"]), 1)
        self.assertEqual(d["nodes"][2]["delay"], "notrain")
        play(game, "bus0")
        self.assertIn(d["convoys"][1]["at"], (2, 3))
        score = d["score"]
        advance(game, 12)
        self.assertGreater(d["score"], score)
        self.assertEqual(game.unserved(0), set())

    def test_metro_vote_brings_an_extra_wagon_and_a_removed_link_returns_the_train(self):
        game = Metro()
        d = game.data
        link(game, "blue", 0, 1)
        play(game, "wagon")
        advance(game, 60)
        self.assertEqual((d["depot"], d["upgrade"]), (2, "wagon"))
        train = d["convoys"][0]
        train.update(at=0, to=1, progress=2, riders=[1])
        link(game, "remove", 0, 1)
        self.assertEqual((train["to"], train["progress"], train["riders"]), (train["at"], 0, [1]))
        advance(game, 8)
        self.assertEqual(train["progress"], 0)

    def test_metro_is_won_with_upgrades_and_lost_without(self):
        def session(upgrades):
            game = Metro()
            d = game.data
            for colour, a, b in (("blue", 0, 1), ("blue", 1, 2), ("gold", 0, 4), ("pink", 2, 3)):
                link(game, colour, a, b)
            linked = {0, 1, 2, 3, 4}
            while not d["result"]:
                advance(game)
                for n, node in enumerate(d["nodes"]):
                    if n not in linked and d["cash"] >= 2:
                        near = min(linked, key=lambda m: (SITES[m][0] - node["x"]) ** 2 + (SITES[m][1] - node["y"]) ** 2)
                        colour = min(
                            (e[2] for e in d["links"] if near in e[:2]),
                            key=lambda c: sum(e[2] == c for e in d["links"]),
                        )
                        link(game, colour, near, n)
                        linked.add(n)
                if upgrades and not d["result"]:
                    upgrade(game)
            return d["result"]

        def upgrade(game):
            d = game.data
            convoys = d["convoys"]
            free = [i for i, c in enumerate(convoys) if c["wagons"] < 4]
            if d["depot"] and free:
                play(game, f"wagon{max(free, key=lambda i: len(d['nodes'][convoys[i]['at']]['queue']))}")
            for line in range(3):
                if d["cash"] >= 7 and len(game.of_line(line)) < 2:
                    play(game, f"bus{line}")
            for i, train in enumerate(convoys):
                if not train["double"] and train["wagons"] and d["cash"] >= 10:
                    play(game, f"double{i}")
                if train["speed"] < 2 and d["cash"] >= game.SPEED_COST[train["speed"]] + 2:
                    play(game, f"speed{i}")

        self.assertEqual(session(upgrades=True), "won")
        self.assertEqual(session(upgrades=False), "lost")
        idle = Metro()
        advance(idle, 150)
        self.assertEqual(idle.data["result"], "lost")

    def test_preview_expiry_and_stale_edits(self):
        game = Metro()
        play(game, "blue", 0)
        play(game, "preview", 2)
        self.assertEqual(game.data["plans"]["a"][3], 2)
        advance(game, 12)
        self.assertEqual(game.data["plans"], {})
        self.assertEqual(game.data["cash"], 32)
        with self.assertRaises(ValueError):
            play(game, "preview", 3)
        play(game, "pink", 1)
        play(game, "gold", 2, "b")
        play(game, "pink", 2)
        with self.assertRaises(ValueError):
            play(game, "gold", 1, "b")
        self.assertEqual(game.data["links"], [[1, 2, "pink"]])
        self.assertEqual(game.data["cash"], 30)

    def test_raft_crew(self):
        game = Raft()
        for i, k in enumerate(["garden", "stove", "filter"], 6):
            play(game, k, i)
        for _ in range(3):
            play(game, "ready")
            with self.assertRaises(ValueError):
                play(game, "depart")
            play(game, "ready", who="b")
            play(game, "depart")
            for _ in range(80):
                d = game.data
                if not d["sail"]:
                    break
                for i, n in enumerate(d["nodes"]):
                    if n["kind"] == "drift":
                        play(game, "collect", i)
                    if n["broken"]:
                        play(game, "repair", i)
                if d["crew"]["a"]["energy"] < 3:
                    play(game, "meal", 7)
                play(game, "east" if d["wind"] == 1 else "west")
                advance(game)
        self.assertEqual(game.data["result"], "won")

    def test_raft_following_the_first_task_wins(self):
        for crew in (("a",), ("a", "b")):
            with self.subTest(crew):
                random.seed(3)
                game = Raft()
                game.join(crew)
                d = game.data
                seen = set()
                for _ in range(600):
                    for uid in crew:
                        if not d["tasks"]:
                            break
                        task = d["tasks"][0]
                        seen.add(task["key"])
                        follow(game, task, uid)
                    if d["result"]:
                        break
                    game.data["time"] += 1
                    game.step()
                self.assertEqual(d["result"], "won")
                self.assertLessEqual(
                    {"build_garden", "ready", "depart", "supply", "cruise"}, seen
                )

    def test_raft_collected_wood_stays_until_the_next_drift(self):
        game = Raft()
        play(game, "collect", 0)
        advance(game, 5)
        self.assertEqual(game.data["nodes"][0]["kind"], "sea")
        advance(game)
        self.assertIn("drift", [n["kind"] for n in game.data["nodes"]])

    def test_raft_tasks_cover_the_dead_ends(self):
        game = Raft()
        game.join(("a",))
        d = game.data

        def first():
            return d["tasks"][0]["key"], d["tasks"][0]["node"]

        d["wood"] = 0
        game.refresh()
        self.assertEqual(first(), ("wood", 0))
        d["wood"] = 1
        for i in (6, 7, 8):
            d["nodes"][i]["broken"] = True
        game.refresh()
        self.assertEqual(first(), ("repair", 6))
        for i in (6, 7, 8):
            d["nodes"][i].update(broken=False, kind="garden")
        game.refresh()
        self.assertEqual(first()[0], "extend")
        game.join(("a", "b"))
        play(game, "ready")
        self.assertIn("ready", [task["key"] for task in d["tasks"]])

    def test_raft_never_waits_for_food_that_cannot_come(self):
        game = Raft()
        game.join(("a",))
        d = game.data
        d.update(sail=True, food=0)
        d["crew"]["a"]["energy"] = 2
        for i, kind in ((6, "filter"), (7, "garden"), (8, "stove")):
            d["nodes"][i]["kind"] = kind
        d["nodes"][7]["broken"] = True
        game.refresh()
        self.assertEqual((d["tasks"][0]["key"], d["tasks"][0]["node"]), ("repair", 7))
        d["nodes"][7].update(kind="deck", broken=False)
        game.refresh()
        self.assertEqual(d["tasks"][0]["key"], "build_garden")
        d.update(food=2, wood=0)
        d["nodes"][7]["broken"] = True
        game.refresh()
        self.assertEqual((d["tasks"][0]["key"], d["tasks"][0]["node"]), ("feed", 7))
        follow(game, d["tasks"][0], "a")
        self.assertEqual(d["crew"]["a"]["energy"], 5)

    def test_raft_guide_leads_out_of_any_state(self):
        for seed in range(400):
            with self.subTest(seed):
                random.seed(seed)
                game = Raft()
                crew = ("a", "b")[: 1 + seed % 2]
                game.join(crew)
                d = game.data
                d.update(
                    sail=random.random() < 0.5,
                    **{k: random.randint(0, 2) for k in ("wood", "food", "water")},
                )
                for p in d["crew"].values():
                    p["energy"] = random.randint(0, 5)
                for i in (6, 7, 8):
                    kind = random.choice(("deck", "filter", "garden", "stove"))
                    d["nodes"][i].update(kind=kind, broken=random.random() < 0.4)
                game.refresh()
                for _ in range(900):
                    for uid in crew:
                        if d["tasks"]:
                            follow(game, d["tasks"][0], uid)
                    if d["result"]:
                        break
                    d["time"] += 1
                    game.step()
                self.assertEqual(d["result"], "won")
