"""Server side of Arcfall (LLNG-390)."""

from __future__ import annotations

import math
import random
import tempfile
import threading
import unittest
from pathlib import Path

from src.core.party import arcfall as A
from src.core.party.activity import PartyActivity
from src.core.party.events import PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.service import PartyService
from src.core.party.tournament import PartyTournaments

ADMIN_ID = "-".join(["AAAAAAA"] * 8)
CLIENTS = ["-".join([letter * 7] * 8) for letter in "BCDE"]


def _server() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


def flat(height: float = 200.0) -> list[float]:
    return [height] * A.COLUMNS


class FlightTests(unittest.TestCase):
    def test_flight_without_wind_matches_the_formula(self) -> None:
        # Launch at 45° over flat ground: range v²·sin(2a)/g from the launch point.
        terrain = flat(0.0)
        start_x = 100.0
        shot = A.simulate(terrain, [], (1, start_x, 0.0), 45, 60, 0.0)
        radians = math.radians(45)
        launch_x = start_x + math.cos(radians) * A.BARREL
        launch_y = A.PIVOT + math.sin(radians) * A.BARREL
        vx = vy = A.MAX_SPEED * 0.6 * math.cos(radians)
        flight = (vy + math.sqrt(vy * vy + 2 * A.GRAVITY * launch_y)) / A.GRAVITY
        self.assertEqual(shot["kind"], "ground")
        self.assertAlmostEqual(shot["impact"][0], launch_x + vx * flight, delta=8)
        self.assertAlmostEqual(shot["duration"], flight, delta=0.02)
        apex = max(y for _x, y in shot["path"])
        self.assertAlmostEqual(apex, launch_y + vy * vy / (2 * A.GRAVITY), delta=3)

    def test_wind_pushes_the_charge(self) -> None:
        terrain = flat(0.0)
        calm = A.simulate(terrain, [], (1, 300.0, 0.0), 70, 60, 0.0)
        tail = A.simulate(terrain, [], (1, 300.0, 0.0), 70, 60, 80.0)
        head = A.simulate(terrain, [], (1, 300.0, 0.0), 70, 60, -80.0)
        self.assertLess(head["impact"][0], calm["impact"][0])
        self.assertGreater(tail["impact"][0], calm["impact"][0])
        self.assertAlmostEqual(tail["impact"][0] - calm["impact"][0], 0.5 * 80.0 * calm["duration"] ** 2, delta=10)

    def test_turret_hit_wall_and_leaving_the_field(self) -> None:
        terrain = flat(100.0)
        shot = A.simulate(terrain, [(1, 100.0, 100.0), (2, 140.0, 100.0)], (1, 100.0, 100.0), 10, 30, 0.0)
        self.assertEqual((shot["kind"], shot["hit"]), ("turret", 2))
        gone = A.simulate(terrain, [], (1, 1100.0, 100.0), 20, 100, 0.0)
        self.assertEqual((gone["kind"], gone["impact"]), ("out", None))
        hill = flat(100.0)
        for column in range(60, 70):
            hill[column] = 500.0
        blocked = A.simulate(hill, [], (1, 100.0, 100.0), 20, 70, 0.0)
        self.assertEqual(blocked["kind"], "ground")
        self.assertLess(blocked["impact"][0], 70 * A.COLUMN)

    def test_crater_and_damage(self) -> None:
        terrain = flat(200.0)
        A.carve(terrain, 600.0, 200.0)
        middle = round(600 / A.COLUMN)
        self.assertAlmostEqual(terrain[middle], 200.0 - A.BLAST_R)
        self.assertEqual(terrain[middle + 20], 200.0)
        deep = flat(30.0)
        A.carve(deep, 600.0, 30.0)
        self.assertEqual(min(deep), A.MIN_GROUND)
        self.assertEqual(A.blast_damage(0.0, True), A.BLAST_DAMAGE + A.DIRECT_BONUS)
        self.assertGreater(A.blast_damage(20.0, False), A.blast_damage(40.0, False))
        self.assertEqual(A.blast_damage(A.BLAST_R + A.TURRET_R, False), 0)

    def test_a_charge_collects_the_crates_on_its_way_and_flies_on(self) -> None:
        terrain = flat(0.0)
        free = A.simulate(terrain, [], (1, 100.0, 0.0), 45, 60, 0.0)
        middle = free["path"][len(free["path"]) // 2]
        crates = ((4, middle[0], middle[1]), (5, middle[0], middle[1] + 200.0))
        shot = A.simulate(terrain, [], (1, 100.0, 0.0), 45, 60, 0.0, crates=crates)
        self.assertEqual([crate for crate, _at in shot["taken"]], [4])
        self.assertAlmostEqual(shot["taken"][0][1], free["duration"] / 2, delta=0.1)
        self.assertEqual((shot["impact"], shot["duration"]), (free["impact"], free["duration"]))

    def test_a_split_charge_stops_at_the_top_of_its_arc(self) -> None:
        terrain = flat(0.0)
        free = A.simulate(terrain, [], (1, 100.0, 0.0), 60, 60, 0.0)
        top = A.simulate(terrain, [], (1, 100.0, 0.0), 60, 60, 0.0, split=True)
        self.assertEqual((top["kind"], top["impact"]), ("split", None))
        self.assertAlmostEqual(top["y"], max(y for _x, y in free["path"]), delta=1.0)
        self.assertLessEqual(top["vy"], 0.0)
        # The middle part goes on as the whole charge would have.
        rest = A.fly(terrain, [], 1, top["x"], top["y"], top["vx"], top["vy"], 0.0, safe=0.0)
        self.assertAlmostEqual(rest["impact"][0], free["impact"][0], delta=1.0)
        self.assertAlmostEqual(top["duration"] + rest["duration"], free["duration"], delta=0.02)

    def test_charges_differ_and_shields_soak_up_damage(self) -> None:
        self.assertGreater(A.blast_damage(0.0, False, "nova"), A.blast_damage(0.0, False, "plasma"))
        self.assertGreater(A.blast_damage(70.0, False, "nova"), 0)
        self.assertEqual(A.blast_damage(70.0, False, "plasma"), 0)
        self.assertLess(A.blast_damage(0.0, True, "drill"), 25)
        player = {"hp": 100, "shield": 45}
        A.take_damage(player, 30)
        self.assertEqual((player["hp"], player["shield"]), (100, 15))
        A.take_damage(player, 30)
        self.assertEqual((player["hp"], player["shield"]), (85, 0))

    def test_terrain_stays_inside_the_field(self) -> None:
        for seed in range(20):
            terrain = A.generate_terrain(random.Random(seed))
            self.assertEqual(len(terrain), A.COLUMNS)
            self.assertTrue(all(60 <= height <= 460 for height in terrain))


class ArcfallTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.now = 100.0
        self.timers: list = []
        registry = PartyClientRegistry(None, admin_identity=_server)
        for client_id in CLIENTS:
            registry.issue(client_id)
        self.bus = PartyEventBus()
        self.service = PartyService(registry, PartyEventBus(), admin_identity=_server, game_bus=self.bus)
        self.activity = PartyActivity(self.service)
        self.tournaments = PartyTournaments(self.service, Path(temp.name), shuffle=lambda _s: None)
        self.game = A.PartyArcfall(
            self.service, record_win=self.tournaments.record_game_win, playing=self.activity.set_minigame,
            clock=lambda: self.now, later=lambda delay, callback: self.timers.append((self.now + delay, callback)),
            rng=random.Random(7),
        )
        self.b, self.c, self.d, self.e = (registry.get(client_id) for client_id in CLIENTS)

    def act(self, client, action, /, **payload) -> dict:
        return self.service.perform(client, action, payload)

    def view(self) -> dict:
        return self.act(_server(), "arcfall.state")["round"]

    def run_timers(self, seconds: float) -> None:
        """Advance the clock and fire every timer that is due, in time order."""
        end = self.now + seconds
        while True:
            due = sorted((item for item in self.timers if item[0] <= end), key=lambda item: item[0])
            if not due:
                break
            when, callback = due[0]
            self.timers.remove(due[0])
            self.now = max(self.now, when)
            callback()
        self.now = end

    def open_duel(self, *others) -> str:
        self.assertTrue(self.act(self.b, "arcfall.create")["ok"])
        round_id = self.view()["id"]
        for client in others:
            self.assertTrue(self.act(client, "arcfall.join", round=round_id)["ok"])
        return round_id

    def active(self) -> tuple[str, dict]:
        game = self.game._round
        key = game["order"][game["turn"]]
        return key, game["players"][key]

    def client_for(self, key: str):
        return next(client for client in (self.b, self.c, self.d, self.e) if client.client_id == key)

    def shots(self) -> list[dict]:
        return [event.data for event in self.bus.wait(0, 0) if event.type == "arcfall.shot"]

    def test_an_empty_ridge_shows_while_no_duel_is_open(self) -> None:
        state = self.act(self.b, "arcfall.state")
        self.assertIsNone(state["round"])
        self.assertEqual(len(state["preview"]["terrain"]), A.COLUMNS)
        self.assertEqual((state["preview"]["world"], state["preview"]["column"]), ([A.WIDTH, A.HEIGHT], A.COLUMN))
        self.assertEqual(self.act(self.c, "arcfall.state")["preview"], state["preview"], "the same ridge for everyone")
        self.open_duel()
        self.assertNotIn("preview", self.act(self.b, "arcfall.state"))

    def test_lobby_start_and_turn_order(self) -> None:
        round_id = self.open_duel()
        self.assertEqual(self.act(self.b, "arcfall.start", round=round_id)["message"], "party_arcfall_too_few")
        self.act(self.c, "arcfall.join", round=round_id)
        self.assertEqual(self.act(self.c, "arcfall.start", round=round_id)["message"], "party_manager_required")
        self.assertTrue(self.act(self.b, "arcfall.start", round=round_id)["ok"])
        view = self.view()
        self.assertEqual((view["status"], view["phase"], view["turn_ms"]), ("running", "aim", 30000))
        self.assertLessEqual(abs(view["wind"]), A.WIND_MAX)
        xs = sorted(player["x"] for player in view["players"])
        self.assertGreater(xs[1] - xs[0], 200, "turrets stand apart")
        for player in view["players"]:
            self.assertAlmostEqual(player["y"], A.ground(view["terrain"], player["x"]), places=3)
        key, player = self.active()
        other = self.c if key == self.b.client_id else self.b
        self.assertEqual(self.act(other, "arcfall.fire", round=round_id, angle=45, power=50)["message"],
                         "party_arcfall_not_your_turn")
        self.assertEqual(self.act(self.client_for(key), "arcfall.fire", round=round_id, angle=200, power=50)["message"],
                         "party_action_invalid")
        self.assertEqual(self.act(self.d, "arcfall.fire", round=round_id, angle=45, power=50)["message"],
                         "party_arcfall_not_playing")
        self.assertTrue(self.act(self.client_for(key), "arcfall.aim", round=round_id, angle=60, power=70)["ok"])
        self.assertEqual((player["angle"], player["power"]), (60, 70))

    def test_a_shot_carves_damages_and_hands_the_turn_on(self) -> None:
        round_id = self.open_duel(self.c)
        self.act(self.b, "arcfall.start", round=round_id)
        key, shooter = self.active()
        target = next(player for other, player in self.game._round["players"].items() if other != key)
        game = self.game._round
        game["wind"] = 0
        angle, power = self.game.aim_for(game, shooter, target)
        before = list(game["terrain"])
        turn = game["turn_id"]
        self.assertTrue(self.act(self.client_for(key), "arcfall.fire", round=round_id, angle=angle, power=power)["ok"])
        shot = self.shots()[-1]
        self.assertEqual(shot["kind"], "turret")
        self.assertEqual(shot["hit"], target["slot"])
        hurt = [value for slot, value in shot["damage"] if slot == target["slot"]]
        self.assertGreater(hurt[0], A.DIRECT_BONUS + A.BLAST_DAMAGE // 2, "a direct hit hurts")
        self.assertEqual(target["hp"], A.HP - sum(hurt))
        self.assertEqual(shot["hp"][str(target["slot"])], target["hp"])
        self.assertNotEqual(game["terrain"], before)
        self.assertEqual(self.view()["phase"], "flight")
        self.assertEqual(self.act(self.client_for(key), "arcfall.fire", round=round_id, angle=45, power=50)["message"],
                         "party_arcfall_not_your_turn")
        self.run_timers(shot["duration_ms"] / 1000 + A.AFTER_SHOT_SECONDS + 0.01)
        view = self.view()
        self.assertEqual((view["phase"], view["turn_id"]), ("aim", turn + 1))
        self.assertEqual(view["turn_slot"], target["slot"])

    def duel_on_flat_ground(self) -> tuple[str, str, dict, dict]:
        """A running duel on level ground without wind and crates; returns ids and the two turrets."""
        round_id = self.open_duel(self.c)
        self.act(self.b, "arcfall.start", round=round_id)
        game = self.game._round
        game.update(terrain=flat(200.0), wind=0, crates=[])
        key, shooter = self.active()
        target = next(player for other, player in game["players"].items() if other != key)
        shooter.update(x=300.0, y=200.0)
        target.update(x=800.0, y=200.0)
        return round_id, key, shooter, target

    def test_crates_give_charges_shields_and_repairs(self) -> None:
        round_id, key, shooter, target = self.duel_on_flat_ground()
        game = self.game._round
        client = self.client_for(key)
        free = A.simulate(game["terrain"], [], (shooter["slot"], shooter["x"], shooter["y"]), 80, 40, 0)
        on_path = [free["path"][len(free["path"]) * share // 5] for share in (1, 2, 3)]
        game["crates"] = [{"id": index + 1, "kind": kind, "x": x, "y": y}
                          for index, (kind, (x, y)) in enumerate(zip(("nova", "shield", "repair"), on_path))]
        game["crates"].append({"id": 9, "kind": "drill", "x": 1000.0, "y": 600.0})
        self.assertEqual(len(self.view()["crates"]), 4)
        shooter["hp"] = 50
        self.assertEqual(self.act(client, "arcfall.weapon", round=round_id, weapon="nova")["message"], "party_arcfall_no_ammo")
        self.assertEqual(self.act(client, "arcfall.weapon", round=round_id, weapon="laser")["message"], "party_action_invalid")
        self.assertTrue(self.act(client, "arcfall.fire", round=round_id, angle=80, power=40)["ok"])
        shot = self.shots()[-1]
        self.assertEqual([(crate, kind) for crate, kind, _ms in shot["pickups"]], [(1, "nova"), (2, "shield"), (3, "repair")])
        self.assertLess(shot["pickups"][0][2], shot["pickups"][2][2])
        self.assertEqual(shot["crates"], [[9, "drill", 1000.0, 600.0]])
        self.assertEqual((shooter["ammo"], shooter["shield"], shooter["hp"]), ({"nova": A.AMMO["nova"]}, A.SHIELD_POINTS, 50 + A.REPAIR_HP))
        self.assertEqual(shot["shields"][str(shooter["slot"])], A.SHIELD_POINTS)
        mine = next(player for player in self.view()["players"] if player["slot"] == shooter["slot"])
        self.assertEqual((mine["ammo"], mine["shield"], mine["weapon"]), ({"nova": 1}, A.SHIELD_POINTS, "plasma"))
        # The charge can be chosen before the own turn; the others see the choice.
        self.assertTrue(self.act(client, "arcfall.weapon", round=round_id, weapon="nova")["ok"])
        chosen = [event.data for event in self.bus.wait(0, 0) if event.type == "arcfall.weapon"][-1]
        self.assertEqual((chosen["slot"], chosen["weapon"]), (shooter["slot"], "nova"))

    def test_special_charges_blast_wider_split_and_run_out(self) -> None:
        round_id, key, shooter, target = self.duel_on_flat_ground()
        game = self.game._round
        client = self.client_for(key)
        shooter["ammo"] = {"nova": 1, "splitter": 1}
        target["shield"] = 20
        angle, power = self.game.aim_for(game, shooter, target)
        self.act(client, "arcfall.weapon", round=round_id, weapon="nova")
        self.act(client, "arcfall.fire", round=round_id, angle=angle, power=power)
        shot = self.shots()[-1]
        self.assertEqual((shot["weapon"], shot["crater"][2]), ("nova", A.WEAPONS["nova"]["radius"]))
        hurt = sum(value for slot, value in shot["damage"] if slot == target["slot"])
        self.assertEqual((target["shield"], target["hp"]), (0, A.HP - (hurt - 20)))
        self.assertEqual((shooter["weapon"], shooter["ammo"]["nova"]), ("plasma", 0), "used up: back to plasma")
        self.assertNotIn("nova", next(p for p in self.view()["players"] if p["slot"] == shooter["slot"])["ammo"])
        # The other turret fires, then the split charge: three parts, three craters.
        self.run_timers(shot["duration_ms"] / 1000 + A.AFTER_SHOT_SECONDS + 0.01)
        other_key, _other = self.active()
        self.act(self.client_for(other_key), "arcfall.fire", round=round_id, angle=45, power=40)  # away from both
        self.run_timers(self.shots()[-1]["duration_ms"] / 1000 + A.AFTER_SHOT_SECONDS + 0.01)
        game.update(terrain=flat(200.0), wind=0, crates=[])
        shooter["y"] = target["y"] = 200.0
        self.act(client, "arcfall.weapon", round=round_id, weapon="splitter")
        self.assertTrue(self.act(client, "arcfall.fire", round=round_id, angle=60, power=60)["ok"])
        split = self.shots()[-1]
        self.assertEqual((split["weapon"], split["kind"], split["crater"], len(split["parts"])), ("splitter", "split", None, 3))
        landings = [part["crater"][0] for part in split["parts"]]
        self.assertEqual(landings, sorted(landings))
        self.assertGreater(landings[2] - landings[0], 60)
        self.assertTrue(all(part["crater"][2] == A.WEAPONS["splitter"]["radius"] for part in split["parts"]))
        self.assertGreater(split["duration_ms"], split["part_ms"])
        self.assertLess(min(game["terrain"]), 200.0)

    def test_crates_appear_over_the_ridge_up_to_a_limit(self) -> None:
        round_id = self.open_duel(self.c)
        self.act(self.b, "arcfall.start", round=round_id)
        game = self.game._round
        game["crates"] = []
        for _ in range(60):
            self.game._spawn_crate_locked(game)
        self.assertEqual(len(game["crates"]), A.MAX_CRATES)
        self.assertEqual(len({crate["id"] for crate in game["crates"]}), A.MAX_CRATES)
        for crate in game["crates"]:
            self.assertIn(crate["kind"], A.CRATE_WEIGHTS)
            self.assertGreaterEqual(crate["y"] - A.ground(game["terrain"], crate["x"]), 100)
            self.assertLessEqual(crate["y"], A.HEIGHT - 90)
        # A new round starts without crates, special charges and shields.
        key, shooter = self.active()
        shooter.update(ammo={"drill": 2}, shield=30, weapon="drill")
        self.assertTrue(self.act(self.b, "arcfall.reset", round=round_id)["ok"])
        self.assertLessEqual(len(self.game._round["crates"]), 1)
        self.assertTrue(all((p["ammo"], p["shield"], p["weapon"]) == ({}, 0, "plasma") for p in self.game._round["players"].values()))

    def test_turn_timeout_and_pause_hold_the_clock(self) -> None:
        round_id = self.open_duel(self.c)
        self.act(self.b, "arcfall.start", round=round_id)
        first = self.view()["turn_slot"]
        self.run_timers(10)
        self.assertTrue(self.act(self.c, "arcfall.pause", round=round_id, paused=True)["ok"])
        key, _player = self.active()
        self.assertEqual(self.act(self.client_for(key), "arcfall.fire", round=round_id, angle=45, power=50)["message"],
                         "party_arcfall_not_your_turn")
        self.run_timers(60)
        view = self.view()
        self.assertEqual((view["turn_slot"], view["turn_left_ms"]), (first, 20000))
        self.act(self.c, "arcfall.pause", round=round_id, paused=False)
        self.run_timers(19.5)
        self.assertEqual(self.view()["turn_slot"], first)
        self.run_timers(1)
        self.assertNotEqual(self.view()["turn_slot"], first, "the turn is lost after 30 s")

    def test_bots_play_a_whole_round(self) -> None:
        round_id = self.open_duel()
        for _ in range(3):
            self.act(self.b, "arcfall.add_bot", round=round_id)
        self.act(self.b, "arcfall.start", round=round_id)
        self.act(self.b, "arcfall.leave", round=round_id)  # a bot aims for the host too
        self.assertTrue(self.game._round["players"][self.b.client_id]["auto"])
        self.run_timers(15 * 60)
        view = self.view()
        self.assertEqual(view["status"], "finished")
        hits = [shot for shot in self.shots() if shot["damage"]]
        self.assertGreater(len(hits), len(self.shots()) / 3, "bots hit often")
        places = sorted(player["place"] for player in view["players"])
        if view["winner"]:
            self.assertEqual(places, [1, 2, 3, 4])
            winner = next(player for player in view["players"] if player["place"] == 1)
            self.assertEqual((winner["name"], winner["wins"], winner["alive"]), (view["winner"], 1, True))

    def test_the_bot_aims_without_holding_the_game(self) -> None:
        # LLNG-394: the search for angle and power runs on a copy, other actions go on meanwhile.
        round_id = self.open_duel()
        self.act(self.b, "arcfall.add_bot", round=round_id)
        self.act(self.b, "arcfall.start", round=round_id)
        if self.active()[0] == self.b.client_id:
            self.act(self.b, "arcfall.fire", round=round_id, angle=90, power=5)
            self.run_timers(10)
        free = []
        original = self.game.aim_for

        def aim_for(game, shooter, target):
            outside = threading.Thread(target=lambda: free.append(self.game._lock.acquire(timeout=1) and
                                                                   (self.game._lock.release() or True)))
            outside.start()
            outside.join()
            self.assertIsNot(game["terrain"], self.game._round["terrain"])
            return original(game, shooter, target)

        self.game.aim_for = aim_for
        before = len(self.shots())
        self.run_timers(A.BOT_DELAY_SECONDS + 0.1)
        self.assertEqual(free, [True])
        self.assertEqual(len(self.shots()), before + 1)

    def test_a_returning_player_keeps_the_turn_the_bot_was_aiming_for(self) -> None:
        round_id = self.open_duel(self.c)
        self.act(self.b, "arcfall.start", round=round_id)
        key, _player = self.active()
        client = self.client_for(key)
        self.act(client, "arcfall.leave", round=round_id)
        original = self.game.aim_for

        def aim_for(game, shooter, target):
            self.game._round["players"][key]["auto"] = False  # back while the bot searched
            return original(game, shooter, target)

        self.game.aim_for = aim_for
        before = len(self.shots())
        self.run_timers(A.BOT_DELAY_SECONDS + 0.1)
        self.assertEqual(len(self.shots()), before)
        self.assertEqual(self.view()["phase"], "aim")

    def test_fall_damage_and_death(self) -> None:
        round_id = self.open_duel(self.c)
        self.act(self.b, "arcfall.start", round=round_id)
        game = self.game._round
        key, shooter = self.active()
        target = next(player for other, player in game["players"].items() if other != key)
        target["hp"] = 30
        # A pillar under the target: the blast next to it lets the turret fall deep.
        column = round(target["x"] / A.COLUMN)
        for index in range(len(game["terrain"])):
            game["terrain"][index] = 60.0
        for index in range(column - 6, column + 7):
            game["terrain"][index] = 400.0
        target["y"] = 400.0
        shooter["y"] = 60.0
        game["wind"] = 0
        A.carve(game["terrain"], target["x"], 100.0, 120.0)
        away = 30 if shooter["x"] > target["x"] else 150  # out of the field, no blast
        data, follow_up = self.game._shoot_locked(game, key, away, 100)
        self.assertEqual(data["kind"], "out")
        self.assertTrue(any(slot == target["slot"] for slot, _y in data["falls"]))
        self.assertFalse(target["alive"])
        self.assertEqual(data["deaths"], [target["slot"]])
        follow_up()
        self.run_timers(20)
        view = self.view()
        self.assertEqual((view["status"], view["winner"]), ("finished", shooter["name"]))
        self.assertEqual(self.act(_server(), "arcfall.record", round=round_id)["message"], "party_arcfall_no_match")

    def test_coop_against_bots_spares_team_mates_and_wins_together(self) -> None:
        """LLNG-517."""
        round_id = self.open_duel(self.c)
        self.assertEqual(self.act(self.c, "arcfall.configure", round=round_id, coop=True)["message"], "party_manager_required")
        self.assertEqual(self.act(self.b, "arcfall.configure", round=round_id, coop="yes")["message"], "party_action_invalid")
        self.assertTrue(self.act(self.b, "arcfall.configure", round=round_id, coop=True)["ok"])
        self.assertTrue(self.view()["coop"])
        self.assertEqual(self.act(self.b, "arcfall.start", round=round_id)["message"], "party_arcfall_coop_needs_bots")
        self.assertTrue(self.act(self.b, "arcfall.add_bot", round=round_id)["ok"])
        self.assertTrue(self.act(self.b, "arcfall.start", round=round_id)["ok"])
        game = self.game._round
        people = [player for player in game["players"].values() if not player["bot"]]
        bot = next(player for player in game["players"].values() if player["bot"])
        # A blast on a team mate does nothing, the bot is hurt.
        a_key = next(key for key, player in game["players"].items() if player is people[0])
        for index in range(len(game["terrain"])):
            game["terrain"][index] = 100.0
        people[0].update(x=300.0, y=100.0)
        people[1].update(x=312.0, y=100.0)
        bot.update(x=900.0, y=100.0)
        game["wind"] = 0
        self.game._shoot_locked(game, a_key, 90, 5)  # straight up: the blast lands on the shooter, 12 units from the mate
        self.assertLess(people[0]["hp"], A.HP, "the blast does reach the shooter")
        self.assertEqual(people[1]["hp"], A.HP, "but spares the team mate")
        # The bot never picks a team mate (here: only the people are targets for it).
        # Killing the bot ends the round: everybody on the team wins.
        bot["hp"] = 1
        game["phase"] = "flight"
        bot["alive"] = False
        follow = self.game._next_turn_locked(game)
        follow()
        self.assertEqual((game["status"], game["winner_team"]), ("finished", "players"))
        self.assertEqual([player["wins"] for player in people], [1, 1])
        self.assertEqual(game["winner"], ", ".join(player["name"] for player in people))
        self.assertEqual(self.act(_server(), "arcfall.record", round=round_id)["message"], "party_arcfall_no_match")
        # The bots win when nobody is left.
        self.assertTrue(self.act(self.b, "arcfall.rematch", round=round_id)["ok"])
        game = self.game._round
        for player in game["players"].values():
            if not player["bot"]:
                player["alive"] = False
        self.game._next_turn_locked(game)
        self.assertEqual((game["status"], game["winner_team"], game["winner"]), ("finished", "bots", ""))

    def test_stop_reset_and_rematch(self) -> None:
        round_id = self.open_duel(self.c)
        self.act(self.b, "arcfall.start", round=round_id)
        self.assertEqual(self.act(self.c, "arcfall.stop", round=round_id)["message"], "party_manager_required")
        self.assertTrue(self.act(self.b, "arcfall.stop", round=round_id)["ok"])
        view = self.view()
        self.assertEqual((view["status"], view["stopped"], view["winner"]), ("finished", True, ""))
        self.run_timers(60)
        self.assertEqual(self.view()["status"], "finished", "old timers do nothing")
        self.game._round["players"][self.b.client_id]["wins"] = 3
        self.assertTrue(self.act(self.b, "arcfall.rematch", round=round_id)["ok"])
        self.assertEqual(self.game._round["players"][self.b.client_id]["wins"], 3)
        heat = self.view()["heat"]
        self.assertTrue(self.act(self.b, "arcfall.reset", round=round_id)["ok"])
        view = self.view()
        self.assertEqual((view["heat"], view["status"], view["stopped"]), (heat + 1, "running", False))
        self.assertEqual([player["wins"] for player in view["players"]], [0, 0])

    def test_leaving_a_stopped_round_with_bots_ends_it(self) -> None:
        # LLNG-403: the bots that stayed behind kept the round in the game list.
        round_id = self.open_duel()
        self.act(self.b, "arcfall.add_bot", round=round_id)
        self.assertTrue(self.act(self.b, "arcfall.start", round=round_id)["ok"])
        self.assertTrue(self.act(self.b, "arcfall.stop", round=round_id)["ok"])
        self.assertEqual(self.view()["status"], "finished")
        self.assertTrue(self.act(self.b, "arcfall.leave", round=round_id)["ok"])
        self.assertIsNone(self.view())
