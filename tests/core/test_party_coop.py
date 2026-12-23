"""Cooperative LAN games, from shared rooms to playable winning paths."""

import unittest
from unittest.mock import patch

from src.core.party.coop import CoopRoom, GAMES
from src.core.party.coop_routes import Metro, Trains, next_stop
from src.core.party.coop_expeditions import Island, Raft, Rocket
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
                if key == "whiteoutvalley":
                    self.assertFalse(call("start", mission="unknown")["ok"])
                    self.assertFalse(call("start", guest, mission="expedition")["ok"])
                    self.assertTrue(call("start", mission="expedition")["ok"])
                else:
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
                if key == "whiteoutvalley":
                    self.assertEqual(
                        call("state")["round"]["board"]["mission"], "expedition"
                    )
                self.assertFalse(call("stop")["ok"])
                payload["round"] = call("state")["round"]["id"]
                self.assertTrue(call("reset")["ok"])
                self.assertEqual(call("state")["round"]["status"], "lobby")
                rooms._offline(admin.client_id)
                rooms._offline(uid)
                self.assertIsNone(call("state")["round"])

    def test_metro_edits_transfers_and_vote(self):
        game = Metro()
        d = game.data
        play(game, "blue", 0)
        with self.assertRaises(ValueError):
            play(game, "pink", 0, "b")
        game.release("a")
        play(game, "pink", 0, "b")
        play(game, "pink", 1, "b")
        play(game, "blue", 1)
        with self.assertRaises(ValueError):
            play(game, "blue", 0)
        play(game, "blue", 1)  # cancel rejected duplicate
        self.assertEqual(d["cash"], 30)
        for i in range(2, 5):
            play(game, "blue", 1)
            play(game, "blue", i)
        play(game, "capacity")
        play(game, "bus0")
        advance(game, 60)
        self.assertEqual(d["bonus"], 1)
        self.assertGreater(d["score"], 0)
        for i in (5, 6):
            play(game, "gold", 1)
            play(game, "gold", i)
        advance(game, 60)
        self.assertEqual(d["result"], "won")
        game = Metro()
        advance(game, 150)
        self.assertEqual(game.data["result"], "lost")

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

    def test_switch_and_alternate_route(self):
        game = Trains()
        for a, b in [(0, 1), (0, 2), (1, 2)]:
            play(game, "track", a)
            play(game, "track", b)
        play(game, "switch", 0)
        play(game, "train", 0)
        advance(game, 2)
        self.assertEqual(game.data["trains"][0]["at"], 1)
        play(game, "remove", 0)
        play(game, "remove", 1)
        self.assertFalse(game.data["switches"])
        advance(game, 4)
        self.assertEqual(game.data["nodes"][2]["stock"], 1)
        advance(game, 240)
        self.assertEqual(game.data["result"], "lost")

    def test_island_warning_and_forced_return(self):
        game = Island()
        play(game, "move", 1)
        advance(game, 45)
        self.assertEqual(game.data["warning"], 1)
        advance(game, 15)
        self.assertEqual(game.data["crew"]["a"]["at"], 0)
        with self.assertRaises(ValueError):
            play(game, "move", 1)
        play(game, "move", 2)
        advance(game, 120)
        self.assertEqual(game.data["result"], "lost")

    def test_train_contract_and_signal(self):
        game = Trains()
        for a, b in [(0, 2), (2, 5), (5, 7)]:
            play(game, "track", a)
            play(game, "track", b)
            play(game, "train", a)
        play(game, "signal", 2)
        advance(game, 8)
        self.assertTrue(game.data["trains"][0]["blocked"])
        play(game, "signal", 2)
        advance(game, 240)
        self.assertEqual(game.data["result"], "won")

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

    def test_island_escape(self):
        game = Island()
        d = game.data
        advance(game, 60)
        self.assertTrue(d["nodes"][1]["closed"])
        advance(game, 20)
        for site, count in [("fruit", 3), ("forest", 7), ("cave", 3), ("camp", 0)]:
            dest = next(i for i, n in enumerate(d["nodes"]) if n["kind"] == site)
            while (at := d["crew"].get("a", {}).get("at", 0)) != dest:
                play(game, "move", next_stop(d, at, dest))
            for _ in range(count):
                play(game, "gather")
            if site == "forest":
                play(game, "craft")
        for _ in range(3):
            play(game, "build")
        play(game, "ready")
        play(game, "ready", who="b")
        play(game, "depart")
        self.assertEqual(d["result"], "won")

    def test_launch_retry_and_land(self):
        game = Rocket()
        d = game.data
        for i in [0, 1, 1, 2]:
            play(game, "produce", i)
        advance(game, 12)
        with self.assertRaises(ValueError):
            play(game, "engine", 3)
        for i, part in enumerate(["payload", "tank", "tank", "engine"], 3):
            play(game, part, i)
        play(game, "test")
        for attempt in range(2):
            for tool in ("fuel", "check", "launch"):
                play(game, tool)
            if not attempt:
                advance(game, 20)
                self.assertEqual(d["phase"], "retry")
                continue
            for _ in range(5):
                play(game, "west")
            for _ in range(45):
                if d["result"]:
                    break
                if d["speed"] >= 4:
                    play(game, "burn", who="b")
                advance(game)
        self.assertEqual(d["result"], "won")
