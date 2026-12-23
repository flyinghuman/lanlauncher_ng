"""Whiteout Valley missions and winter rules."""

import unittest

from src.core.party.whiteout import HOME, Whiteout


class WhiteoutTests(unittest.TestCase):
    def setUp(self):
        self.game = Whiteout()
        self.d = self.game.data
        self.game.join(["a"])
        self.me = self.d["crew"]["a"]

    def advance(self, seconds):
        for _ in range(seconds):
            if self.d["result"]:
                break
            self.d["time"] += 1
            self.game.step()

    def play(self, tool, i=-1, who="a"):
        self.game.play(who, tool, i, self.d["crew"])

    def walk(self, goal):
        if isinstance(goal, str):
            goal = next(i for i, n in enumerate(self.d["nodes"]) if n["kind"] == goal)
        while (pos := self.me["at"]) != goal:
            if pos % 5 != goal % 5:
                self.play("move", pos + (1 if pos % 5 < goal % 5 else -1))
            else:
                self.play("move", pos + (5 if pos < goal else -5))

    def test_solo_survival(self):
        self.walk(6)
        self.play("kitchen")
        self.walk("forest")
        self.play("gather")
        self.walk(2)
        self.play("shelter")
        self.advance(140)
        self.play("meal", 2)
        self.advance(100)
        self.play("meal", 2)
        self.advance(60)
        self.assertEqual(self.d["time"], 300)
        self.assertEqual(self.d["day"], 5)
        self.assertEqual(self.d["result"], "won")

    def test_storm_wind_heat_and_fuel(self):
        self.walk(2)
        self.play("heater")
        self.game.storms[0] = 30
        self.advance(29)
        self.assertEqual(self.d["forecast"], 1)
        self.advance(1)
        self.assertTrue(self.d["storm"])
        self.assertFalse(self.d["nodes"][6]["warm"])
        self.assertTrue(self.d["nodes"][8]["warm"])
        self.assertTrue(self.d["nodes"][1]["warm"])
        self.advance(10)
        self.assertTrue(self.d["night"])
        self.advance(20)
        self.assertFalse(self.d["nodes"][2]["warm"])
        self.play("stoke")
        self.assertEqual(self.d["nodes"][2]["heat"], 25)
        self.assertTrue(self.d["nodes"][HOME]["warm"])

    def test_carry_and_hot_meal(self):
        self.game.join(["a", "b"])
        self.walk(6)
        self.play("kitchen")
        self.walk("lake")
        self.play("gather")
        self.assertEqual(self.d["food"], 8)
        self.me["warmth"] = 1
        self.advance(1)
        self.assertTrue(self.me["down"])
        with self.assertRaises(ValueError):
            self.play("gather")
        with self.assertRaises(ValueError):
            self.play("carry", HOME, "b")
        self.d["crew"]["b"]["at"] = self.me["at"]
        self.play("carry", HOME, "b")
        self.assertEqual(self.me["at"], HOME)
        self.play("meal", HOME, "b")
        self.assertFalse(self.me["down"])
        self.assertEqual(self.me["energy"], 100)

    def test_repair_needs_everyone_back(self):
        self.game.join(["a", "b"])
        self.d["mission"] = "expedition"
        self.walk("radio")
        with self.assertRaises(ValueError):
            self.play("transmit")
        self.assertEqual(self.d["wood"], 5)
        for site in ("forest", "mine", "wreck", "wreck", "wreck"):
            self.walk(site)
            self.play("gather")
        self.walk("radio")
        for _ in range(3):
            self.play("transmit")
        self.assertEqual(self.d["rescue"], 30)
        self.advance(30)
        self.assertFalse(self.d["result"])
        self.walk(HOME)
        self.assertEqual(self.d["result"], "won")

    def test_cold_without_fuel(self):
        self.advance(200)
        self.assertEqual(self.d["result"], "lost")

    def test_missed_rescue(self):
        self.d.update(mission="expedition", time=299)
        self.advance(1)
        self.assertEqual(self.d["result"], "lost")

    def test_terrain_is_connected_without_row_wrap(self):
        for _ in range(25):
            board = Whiteout()
            kinds = [n["kind"] for n in board.data["nodes"]]
            self.assertTrue({"forest", "mine", "wreck", "radio", "lake"} <= set(kinds))
            self.assertEqual([kinds[x] for x in (2, 6, 8, 12)], ["snow"] * 4)
        self.me["at"] = 4
        with self.assertRaises(ValueError):
            self.play("move", 5)
