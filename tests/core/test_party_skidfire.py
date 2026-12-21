"""Server side of Skidfire (LLNG-389)."""

from __future__ import annotations

import math
import random
import tempfile
import unittest
from pathlib import Path

from src.core.party import skidfire as S
from src.core.party.activity import PartyActivity
from src.core.party.events import PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.service import PartyService
from src.core.party.tournament import PartyTournaments

ADMIN_ID = "-".join(["AAAAAAA"] * 8)
CLIENTS = ["-".join([letter * 7] * 8) for letter in "BCDE"]


def _server() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


def car(**values) -> dict:
    result = {"x": 1000.0, "y": 800.0, "angle": 0.0, "speed": 0.0, "spin": 0.0, "boost": 0.0, "shield": 0.0, "power": 1.0}
    result.update(values)
    return result


class TrackAndPhysicsTests(unittest.TestCase):
    def test_tracks_are_closed_inside_the_world_and_never_touch_themselves(self) -> None:
        names = [name for name, _controls in S.TRACKS.values()]
        self.assertGreaterEqual(len(names), 23)
        self.assertEqual(len(set(names)), len(names))
        for key, (_name, controls) in S.TRACKS.items():
            points = S.build_track(controls)
            count = len(points)
            self.assertGreater(count, 100, key)
            for x, y in points:
                self.assertTrue(S.TRACK_WIDTH < x < S.WORLD_W - S.TRACK_WIDTH / 2 and S.TRACK_WIDTH < y < S.WORLD_H - S.TRACK_WIDTH / 2, key)
            for index in range(count):
                self.assertLess(math.dist(points[index], points[(index + 1) % count]), S.TRACK_SPACING * 1.6, key)
            # Parts of the track that are not neighbours stay apart, so the windowed search never jumps.
            far = S.NEAREST_WINDOW + 2
            closest = min(math.dist(points[i], points[j]) for i in range(count) for j in range(count)
                          if min((i - j) % count, (j - i) % count) > far)
            self.assertGreater(closest, S.TRACK_WIDTH + 50, key)

    def test_nearest_finds_the_segment_and_the_distance(self) -> None:
        points = S.build_track(S.TRACKS["loop"][1])
        x, y = points[40]
        index, distance = S.nearest(points, x, y)
        self.assertEqual((index in (39, 40), distance), (True, 0.0))
        angle = S.tangent(points, 40) + math.pi / 2
        index, distance = S.nearest(points, x + math.cos(angle) * 50, y + math.sin(angle) * 50, 38)
        self.assertIn(index, (39, 40))
        self.assertAlmostEqual(distance, 50.0, delta=2.0)

    def test_car_accelerates_steers_brakes_and_slows_off_track(self) -> None:
        racer = car(x=100.0)
        S.step_car(racer, False, False, 1, False, S.TICK_SECONDS)
        self.assertEqual(racer["angle"], 0.0, "no steering while standing")
        for _ in range(90):
            S.step_car(racer, True, False, 0, False, S.TICK_SECONDS)
        self.assertEqual(racer["speed"], S.MAX_SPEED)
        for _ in range(60):
            S.step_car(racer, True, False, 0, True, S.TICK_SECONDS)
        self.assertEqual(racer["speed"], S.OFF_MAX, "sand holds the car back")
        S.step_car(racer, True, False, 1, False, S.TICK_SECONDS)
        self.assertGreater(racer["angle"], 0)
        for _ in range(90):
            S.step_car(racer, False, True, 0, False, S.TICK_SECONDS)
        self.assertEqual(racer["speed"], -S.REVERSE_MAX)
        bot = car(x=100.0, power=S.BOT_POWER)
        for _ in range(90):
            S.step_car(bot, True, False, 0, False, S.TICK_SECONDS)
        self.assertAlmostEqual(bot["speed"], S.MAX_SPEED * S.BOT_POWER)

    def test_spin_boost_and_walls(self) -> None:
        spinning = car(speed=400.0, spin=0.5)
        S.step_car(spinning, True, False, -1, False, S.TICK_SECONDS)
        self.assertAlmostEqual(spinning["angle"], S.SPIN_RATE * S.TICK_SECONDS)
        self.assertLess(spinning["speed"], 400.0)
        boosted = car(speed=S.MAX_SPEED, boost=1.0)
        for _ in range(30):
            S.step_car(boosted, True, False, 0, False, S.TICK_SECONDS)
        self.assertGreater(boosted["speed"], S.MAX_SPEED)
        wall = car(x=S.CAR_R + 1, angle=math.pi, speed=300.0)
        S.step_car(wall, True, False, 0, False, S.TICK_SECONDS)
        self.assertEqual(wall["x"], S.CAR_R)
        self.assertLess(wall["speed"], 0, "the wall throws the car back")
        S.step_car(wall, False, False, 0, False, S.TICK_SECONDS)
        self.assertGreater(wall["x"], S.CAR_R, "away from the wall")

    def test_items_favour_the_back_of_the_field(self) -> None:
        leader, last = S.item_weights(1, 6), S.item_weights(6, 6)
        self.assertEqual(leader["missile"], 0)
        self.assertGreater(last["missile"], last["oil"])
        self.assertEqual(S.item_weights(1, 1), leader)


class SkidfireTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.now = 100.0
        self.loops: list = []
        registry = PartyClientRegistry(None, admin_identity=_server)
        for client_id in CLIENTS:
            registry.issue(client_id)
        self.bus = PartyEventBus()
        self.service = PartyService(registry, PartyEventBus(), admin_identity=_server, game_bus=self.bus)
        self.activity = PartyActivity(self.service)
        self.tournaments = PartyTournaments(self.service, Path(temp.name), shuffle=lambda _s: None)
        self.game = S.PartySkidfire(
            self.service, record_win=self.tournaments.record_game_win, playing=self.activity.set_minigame,
            clock=lambda: self.now, start_loop=self.loops.append, rng=random.Random(4),
        )
        self.b, self.c, self.d, self.e = (registry.get(client_id) for client_id in CLIENTS)

    def act(self, client, action, /, **payload) -> dict:
        return self.service.perform(client, action, payload)

    def race(self) -> dict:
        return self.act(_server(), "skidfire.state")["round"]

    def open_race(self, *others) -> str:
        self.assertTrue(self.act(self.b, "skidfire.create")["ok"])
        race_id = self.race()["id"]
        for client in others:
            self.assertTrue(self.act(client, "skidfire.join", round=race_id)["ok"])
        return race_id

    def start(self, race_id: str) -> int:
        self.assertTrue(self.act(self.b, "skidfire.start", round=race_id)["ok"])
        self.now += S.COUNTDOWN_SECONDS
        return self.game._race["heat"]

    def tick(self, race_id: str, heat: int, count: int = 1) -> bool:
        running = True
        for _ in range(count):
            running = self.game.step(race_id, heat)
            self.now += S.TICK_SECONDS
            if not running:
                break
        return running

    def player(self, client) -> dict:
        return self.game._race["players"][client.client_id]

    def points(self) -> list:
        return self.game.track_points(self.game._race["track"])

    def place_car(self, client, index: int, offset: float = 0.0, speed: float = 0.0, reverse: bool = False) -> None:
        points = self.points()
        x, y = points[index % len(points)]
        angle = S.tangent(points, index)
        normal = angle + math.pi / 2
        player = self.player(client)
        player["car"].update(x=x + math.cos(normal) * offset, y=y + math.sin(normal) * offset,
                             angle=S.wrap_angle(angle + (math.pi if reverse else 0)), speed=speed, spin=0.0)
        player["seg"] = index % len(points)

    def test_the_window_gets_a_track_before_and_in_the_lobby(self) -> None:
        # Without a race the first track is the preview; in the lobby everyone gets the chosen one.
        state = self.act(self.c, "skidfire.state")
        self.assertIsNone(state["round"])
        first = next(iter(S.TRACKS))
        self.assertEqual(state["preview"]["track"], S.TRACKS[first][0])
        self.assertGreater(len(state["preview"]["geometry"]["points"]), 20)
        self.assertTrue(state["preview"]["geometry"]["boxes"])
        race_id = self.open_race(self.c)
        self.assertNotIn("preview", self.act(self.c, "skidfire.state"))
        other = next(key for key in S.TRACKS if key != self.race()["track"])
        before = self.act(self.c, "skidfire.state")["round"]["geometry"]["points"]
        self.assertTrue(self.act(self.b, "skidfire.configure", round=race_id, track=other, laps=3)["ok"])
        lobby = self.act(self.c, "skidfire.state")["round"]
        self.assertEqual((lobby["status"], lobby["track"]), ("lobby", other))
        self.assertNotEqual(lobby["geometry"]["points"], before)

    def test_lobby_configuration_and_grid(self) -> None:
        race_id = self.open_race()
        self.assertEqual(self.act(self.b, "skidfire.start", round=race_id)["message"], "party_skidfire_too_few")
        self.act(self.c, "skidfire.join", round=race_id)
        self.assertEqual(self.act(self.c, "skidfire.configure", round=race_id, track="hook", laps=2)["message"],
                         "party_manager_required")
        self.assertEqual(self.act(self.b, "skidfire.configure", round=race_id, track="moon", laps=2)["message"],
                         "party_action_invalid")
        self.assertTrue(self.act(self.b, "skidfire.configure", round=race_id, track="hook", laps=2)["ok"])
        self.assertTrue(self.act(self.b, "skidfire.add_bot", round=race_id)["ok"])
        view = self.act(self.c, "skidfire.state")["round"]
        self.assertEqual((view["track"], view["laps"], len(view["players"])), ("hook", 2, 3))
        self.assertEqual(len(view["geometry"]["points"]), len(self.game.track_points("hook")))
        self.assertEqual(len(view["geometry"]["boxes"]), 9)
        self.start(race_id)
        cars = [player["car"] for player in self.game._race["players"].values()]
        for index, first in enumerate(cars):
            for second in cars[index + 1:]:
                self.assertGreater(math.dist((first["x"], first["y"]), (second["x"], second["y"])), S.CAR_R * 2)
        self.assertTrue(all(player["lap"] == 0 for player in self.game._race["players"].values()))
        self.assertEqual(self.lobby_entry(self.b), S.TITLE)

    def lobby_entry(self, client) -> str:
        return next(item for item in self.service.online_clients() if item["client_id"] == client.client_id)["activity"].get("title", "")

    def test_input_drives_and_the_snapshot_reaches_everyone(self) -> None:
        race_id = self.open_race(self.c)
        heat = self.start(race_id)
        self.assertEqual(self.act(self.d, "skidfire.input", round=race_id, throttle=True, brake=False, left=False, right=False)["message"],
                         "party_skidfire_not_playing")
        self.assertEqual(self.act(self.b, "skidfire.input", round=race_id, throttle=1, brake=False, left=False, right=False)["message"],
                         "party_action_invalid")
        self.act(self.b, "skidfire.input", round=race_id, throttle=True, brake=False, left=False, right=False)
        start = dict(self.player(self.b)["car"])
        self.tick(race_id, heat, 60)
        moved = self.player(self.b)["car"]
        self.assertGreater(math.dist((start["x"], start["y"]), (moved["x"], moved["y"])), 100)
        ticks = [event.data for event in self.bus.wait(0, 0) if event.type == "skidfire.tick"]
        self.assertGreaterEqual(len(ticks), 29)
        self.assertEqual(len(ticks[-1]["cars"]), 2)
        self.assertEqual(len(ticks[-1]["cars"]["1"]), 11)
        # A report that was overtaken on the way (older number) does not bring the key back.
        self.act(self.b, "skidfire.input", round=race_id, throttle=False, brake=False, left=False, right=False, seq=8)
        self.act(self.b, "skidfire.input", round=race_id, throttle=True, brake=False, left=True, right=False, seq=7)
        self.assertEqual((self.player(self.b)["throttle"], self.player(self.b)["steer"]), (False, 0))

    def test_laps_count_forwards_only_and_the_race_ends_when_the_humans_are_home(self) -> None:
        race_id = self.open_race(self.c)
        self.act(self.b, "skidfire.configure", round=race_id, track="loop", laps=2)
        heat = self.start(race_id)
        count = len(self.points())
        b = self.player(self.b)
        # Over the line for the first time: lap 1 starts.
        self.place_car(self.b, count - 1, speed=300.0)
        self.tick(race_id, heat, 8)
        self.assertEqual(b["lap"], 1)
        # Backwards over the line costs the lap again.
        self.place_car(self.b, 1, speed=300.0, reverse=True)
        self.tick(race_id, heat, 8)
        self.assertEqual(b["lap"], 0)
        # Cutting from the line straight back over it without the gates does not count.
        self.place_car(self.b, count - 1, speed=300.0)
        self.tick(race_id, heat, 8)
        self.assertEqual(b["lap"], 1)
        self.place_car(self.b, count - 1, speed=300.0)
        self.tick(race_id, heat, 8)
        self.assertEqual(b["lap"], 1, "a lap needs all gates")
        for lap in (2, 3):
            for number in range(1, S.GATES):
                self.place_car(self.b, S.gate_index(count, number), speed=300.0)
                self.tick(race_id, heat, 1)
            self.assertEqual(b["cp"], S.GATES - 1)
            self.place_car(self.b, count - 1, speed=300.0)
            self.tick(race_id, heat, 8)
            self.assertEqual(b["lap"], lap)
        self.assertTrue(b["finish_tick"])
        self.assertEqual(b["place"], 1)
        self.assertEqual(self.race()["status"], "running", "the other human is still out")
        c = self.player(self.c)
        c["lap"], c["cp"] = 2, S.GATES - 1
        self.place_car(self.c, count - 1, speed=300.0)
        self.assertFalse(self.tick(race_id, heat, 8), "the loop ends with the race")
        view = self.race()
        self.assertEqual((view["status"], view["winner"]), ("finished", self.b.nickname))
        self.assertEqual({p["name"]: (p["place"], p["wins"]) for p in view["players"]},
                         {self.b.nickname: (1, 1), self.c.nickname: (2, 0)})
        self.assertEqual(self.lobby_entry(self.b), "")
        self.assertTrue(self.act(_server(), "skidfire.record", round=race_id)["message"] in ("party_skidfire_no_match", "ok"))

    def test_item_boxes_hand_out_one_item_and_come_back(self) -> None:
        race_id = self.open_race(self.c)
        heat = self.start(race_id)
        boxes = self.game._boxes(self.game._race["track"])
        b = self.player(self.b)
        b["car"].update(x=boxes[0][0], y=boxes[0][1], speed=0.0)
        b["seg"] = S.nearest(self.points(), *boxes[0])[0]
        self.tick(race_id, heat)
        self.assertIn(b["item"], S.ITEMS)
        self.assertGreater(self.game._race["box_ready"][0], self.game._race["tick"])
        first = b["item"]
        b["car"].update(x=boxes[1][0], y=boxes[1][1])
        self.tick(race_id, heat)
        self.assertEqual(b["item"], first, "one item at a time")
        self.tick(race_id, heat, S.BOX_RESPAWN_TICKS)
        self.assertLessEqual(self.game._race["box_ready"][0], self.game._race["tick"])
        self.assertEqual(self.act(self.c, "skidfire.use", round=race_id, dir="front")["message"], "party_skidfire_no_item")
        self.assertEqual(self.act(self.b, "skidfire.use", round=race_id, dir="up")["message"], "party_action_invalid")

    def test_oil_and_mines_always_land_behind_the_car(self) -> None:
        race_id = self.open_race(self.c)
        heat = self.start(race_id)
        self.tick(race_id, heat)
        b = self.player(self.b)
        self.place_car(self.c, 5)
        for item in ("oil", "mine"):
            # Fired "forwards" while driving on: it still lies behind, and the driver stays clear of it.
            self.game._race["hazards"].clear()
            self.place_car(self.b, 60, speed=300.0)
            b.update(item=item, throttle=True, oil_cool=0)
            car = dict(b["car"])
            self.assertTrue(self.act(self.b, "skidfire.use", round=race_id, dir="front")["ok"])
            hazard = self.game._race["hazards"][0]
            along = (hazard["x"] - car["x"]) * math.cos(car["angle"]) + (hazard["y"] - car["y"]) * math.sin(car["angle"])
            self.assertLess(along, -(S.CAR_R + (S.OIL_R if item == "oil" else S.MINE_R)), item)
            self.tick(race_id, heat, S.MINE_ARM_TICKS + 20)
            self.assertEqual(b["car"]["spin"], 0, f"own {item} not hit")
        # A reversing car comes from where its nose points.
        self.game._race["hazards"].clear()
        self.place_car(self.b, 60, speed=-100.0)
        b["item"] = "oil"
        car = dict(b["car"])
        self.act(self.b, "skidfire.use", round=race_id, dir="back")
        hazard = self.game._race["hazards"][0]
        along = (hazard["x"] - car["x"]) * math.cos(car["angle"]) + (hazard["y"] - car["y"]) * math.sin(car["angle"])
        self.assertGreater(along, S.CAR_R + S.OIL_R)

    def test_touching_cars_push_each_other_away_without_braking(self) -> None:
        def car(x, y, angle, speed):
            return {**self.game._car(), "x": x, "y": y, "angle": angle, "speed": speed}

        # Side by side at the same speed: moved apart, nobody slower.
        a, b = car(100.0, 100.0, 0.0, 300.0), car(100.0, 120.0, 0.0, 300.0)
        self.assertTrue(S.bump_cars(a, b))
        self.assertEqual((a["speed"], b["speed"]), (300.0, 300.0))
        self.assertAlmostEqual(b["y"] - a["y"], S.CAR_R * 2)
        self.assertEqual((a["sx"], a["sy"], b["sx"], b["sy"]), (0.0, 0.0, 0.0, 0.0))
        # From behind: the car in front gets faster, the one behind slower, the sum stays.
        a, b = car(100.0, 100.0, 0.0, 400.0), car(125.0, 100.0, 0.0, 200.0)
        S.bump_cars(a, b)
        self.assertGreater(b["speed"], 200.0)
        self.assertLess(a["speed"], 400.0)
        self.assertGreater(b["speed"], a["speed"], "they part instead of sticking")
        self.assertAlmostEqual(a["speed"] + b["speed"], 600.0)
        # Into the side: the car that is hit slides sideways and keeps its own speed; grip ends the slide.
        a, b = car(100.0, 100.0, math.pi / 2, 300.0), car(100.0, 125.0, 0.0, 250.0)
        S.bump_cars(a, b)
        self.assertAlmostEqual(b["speed"], 250.0)
        self.assertGreater(b["sy"], 100.0)
        self.assertAlmostEqual(a["speed"] + b["sy"], 300.0, msg="momentum across is kept")
        y = b["y"]
        for _ in range(120):
            S.slide_car(b, S.TICK_SECONDS)
        self.assertGreater(b["y"], y + 10)
        self.assertEqual((b["sx"], b["sy"]), (0.0, 0.0))
        # Apart already: nothing happens. On top of each other: still apart.
        self.assertFalse(S.bump_cars(car(0.0, 0.0, 0.0, 0.0), car(40.0, 0.0, 0.0, 0.0)))
        a, b = car(100.0, 100.0, 0.0, 0.0), car(100.0, 100.0, 0.0, 0.0)
        S.bump_cars(a, b)
        self.assertAlmostEqual(math.hypot(b["x"] - a["x"], b["y"] - a["y"]), S.CAR_R * 2)

    def test_cars_driving_door_to_door_keep_their_speed(self) -> None:
        race_id = self.open_race(self.c)
        heat = self.start(race_id)
        self.tick(race_id, heat)
        self.place_car(self.b, 10, offset=-10.0, speed=300.0)
        self.place_car(self.c, 10, offset=10.0, speed=300.0)
        for client in (self.b, self.c):
            self.player(client)["throttle"] = True
        self.tick(race_id, heat, 30)
        b, c = self.player(self.b)["car"], self.player(self.c)["car"]
        self.assertGreater(min(b["speed"], c["speed"]), 300.0, "they accelerate while they touch")
        self.assertGreaterEqual(math.hypot(b["x"] - c["x"], b["y"] - c["y"]), S.CAR_R * 2 - 1.0)

    def test_oil_mine_laser_missile_shield_and_boost(self) -> None:
        race_id = self.open_race(self.c)
        heat = self.start(race_id)
        self.tick(race_id, heat)
        b, c = self.player(self.b), self.player(self.c)
        # Oil dropped behind b; c drives through it.
        self.place_car(self.b, 60)
        self.place_car(self.c, 50, speed=300.0)
        b["item"] = "oil"
        self.assertTrue(self.act(self.b, "skidfire.use", round=race_id, dir="back")["ok"])
        self.assertEqual(b["item"], "")
        oil = self.game._race["hazards"][0]
        c["car"].update(x=oil["x"] - 40, y=oil["y"], angle=0.0, speed=300.0)
        c["throttle"] = True
        self.tick(race_id, heat, 12)
        self.assertGreater(c["car"]["spin"], 0, "oil spins the car")
        # A mine needs a moment to arm.
        b["item"] = "mine"
        self.place_car(self.b, 100)
        self.act(self.b, "skidfire.use", round=race_id, dir="front")
        mine = next(h for h in self.game._race["hazards"] if h["kind"] == "mine")
        c["car"].update(x=mine["x"], y=mine["y"], spin=0.0, speed=200.0)
        self.tick(race_id, heat)
        self.assertIn(mine, self.game._race["hazards"], "not armed yet")
        c["car"].update(x=1.0 + S.CAR_R, y=1.0 + S.CAR_R)
        self.tick(race_id, heat, S.MINE_ARM_TICKS)
        c["car"].update(x=mine["x"], y=mine["y"], spin=0.0, speed=200.0)
        self.tick(race_id, heat)
        self.assertNotIn(mine, self.game._race["hazards"])
        self.assertGreater(c["car"]["spin"], 1.0)
        # Laser straight ahead hits the car in line.
        self.place_car(self.b, 30)
        self.place_car(self.c, 36)
        c["car"]["spin"] = 0.0
        b["car"]["angle"] = math.atan2(c["car"]["y"] - b["car"]["y"], c["car"]["x"] - b["car"]["x"])
        c["car"]["shield"] = 0.0
        b["item"] = "laser"
        self.act(self.b, "skidfire.use", round=race_id, dir="front")
        self.assertGreater(c["car"]["spin"], 0)
        self.assertEqual(self.game._race["fx"][-1][0], "hit")
        # The shield takes one hit.
        c["car"].update(spin=0.0, shield=3.0)
        b["item"] = "laser"
        self.act(self.b, "skidfire.use", round=race_id, dir="front")
        self.assertEqual((c["car"]["spin"], c["car"]["shield"]), (0.0, 0.0))
        # A homing missile finds the car ahead in the race, round a corner.
        self.place_car(self.b, 30, speed=0.0)
        self.place_car(self.c, 45, speed=0.0)
        c["lap"] = b["lap"] = 1
        c["cp"] = b["cp"] = 1  # both passed the first gate; c is closer to the second
        b["item"] = "missile"
        self.act(self.b, "skidfire.use", round=race_id, dir="front")
        self.assertEqual(self.game._race["missiles"][0]["target"], self.c.client_id)
        for _ in range(S.MISSILE_TICKS):
            if not self.game._race["missiles"]:
                break
            self.tick(race_id, heat)
        self.assertEqual(self.game._race["missiles"], [])
        self.assertGreater(c["car"]["spin"], 0, "the missile hit")
        b["item"] = "boost"
        self.act(self.b, "skidfire.use", round=race_id, dir="back")
        self.assertEqual(b["car"]["boost"], S.BOOST_SECONDS)

    def test_bots_finish_a_race_on_every_track(self) -> None:
        for track in S.TRACKS:
            with self.subTest(track=track):
                if self.game._race:
                    for client_id in list(self.game._race["players"]):
                        self.game._drop_locked(client_id)
                    self.game._race = None
                race_id = self.open_race()
                for _ in range(3):
                    self.act(self.b, "skidfire.add_bot", round=race_id)
                self.act(self.b, "skidfire.configure", round=race_id, track=track, laps=1)
                heat = self.start(race_id)
                self.act(self.b, "skidfire.leave", round=race_id)  # a bot takes the host's car too
                self.assertTrue(self.player(self.b)["auto"])
                running = self.tick(race_id, heat, 60 * 60)
                self.assertFalse(running, f"{track}: the race ends within a minute")
                self.assertTrue(self.race()["winner"])

    def test_leaving_mid_race_hands_the_car_to_a_bot_and_pause_stop_reset(self) -> None:
        race_id = self.open_race(self.c)
        heat = self.start(race_id)
        self.tick(race_id, heat, 3)
        tick = self.game._race["tick"]
        self.assertTrue(self.act(self.c, "skidfire.pause", round=race_id, paused=True)["ok"])
        self.tick(race_id, heat, 60)
        self.assertEqual(self.game._race["tick"], tick)
        self.player(self.c)["item"] = "oil"
        self.assertEqual(self.act(self.c, "skidfire.use", round=race_id, dir="back")["message"], "party_skidfire_no_item")
        self.assertTrue(self.act(self.c, "skidfire.pause", round=race_id, paused=False)["ok"])
        self.assertEqual(self.race()["resume_ms"], 1500)
        self.tick(race_id, heat, 100)
        self.assertGreater(self.game._race["tick"], tick)
        self.act(self.c, "skidfire.leave", round=race_id)
        self.assertTrue(self.player(self.c)["auto"])
        self.assertEqual(self.act(self.c, "skidfire.stop", round=race_id)["message"], "party_manager_required")
        self.assertTrue(self.act(self.b, "skidfire.stop", round=race_id)["ok"])
        view = self.race()
        self.assertEqual((view["status"], view["stopped"], view["winner"]), ("finished", True, ""))
        self.assertFalse(self.tick(race_id, heat))
        self.assertEqual(self.act(_server(), "skidfire.record", round=race_id)["message"], "party_skidfire_no_match")
        self.player(self.b)["wins"] = 2
        self.assertTrue(self.act(self.b, "skidfire.reset", round=race_id)["ok"])
        view = self.race()
        self.assertEqual((view["status"], view["heat"], [p["wins"] for p in view["players"]]), ("countdown", heat + 1, [0, 0]))
        self.assertEqual(len(self.loops), 2)

    # Checkpoints (LLNG-525): no lap without driving through every gate, in order.
    def test_skipping_a_gate_does_not_count_and_the_order_matters(self) -> None:
        race_id = self.open_race(self.c)
        self.act(self.b, "skidfire.configure", round=race_id, track="loop", laps=3)
        heat = self.start(race_id)
        count = len(self.points())
        b = self.player(self.b)
        self.place_car(self.b, count - 1, speed=300.0)
        self.tick(race_id, heat, 8)
        self.assertEqual((b["lap"], b["cp"]), (1, 0))
        # A shortcut: gates 1, 2 and 3 are driven, then the car jumps to the line without gates 4 to 7.
        for number in (1, 2, 3):
            self.place_car(self.b, S.gate_index(count, number), speed=300.0)
            self.tick(race_id, heat, 1)
        self.assertEqual(b["cp"], 3)
        self.place_car(self.b, count - 1, speed=300.0)
        self.tick(race_id, heat, 8)
        self.assertEqual(b["lap"], 1, "the lap does not count with gates missing")
        # A gate out of order is ignored: gate 7 while gate 4 is next.
        b["cp"] = 3
        self.place_car(self.b, S.gate_index(count, 7), speed=300.0)
        self.tick(race_id, heat, 1)
        self.assertEqual(b["cp"], 3)
        self.place_car(self.b, S.gate_index(count, 4), speed=300.0)
        self.tick(race_id, heat, 1)
        self.assertEqual(b["cp"], 4)

    def test_the_ranking_follows_the_gates_not_the_shortcut(self) -> None:
        race_id = self.open_race(self.c)
        self.start(race_id)
        count = len(self.points())
        b, c = self.player(self.b), self.player(self.c)
        b["lap"], b["cp"] = 1, 2
        c["lap"], c["cp"] = 1, 1
        # c stands far ahead on the track (it cut across) but has passed fewer gates.
        self.place_car(self.b, S.gate_index(count, 2) + 1, speed=0.0)
        self.place_car(self.c, S.gate_index(count, 6), speed=0.0)
        with self.game._lock:
            order = self.game._ranking_locked(self.game._race)
        self.assertEqual(order[0], self.b.client_id)

    def test_the_view_names_the_gates_for_the_client(self) -> None:
        self.open_race(self.c)
        gates = self.race()["geometry"]["gates"]
        self.assertEqual(len(gates), S.GATES - 1)
        self.assertTrue(all(len(gate) == 3 for gate in gates))
