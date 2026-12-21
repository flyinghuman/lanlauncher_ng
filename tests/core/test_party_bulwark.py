"""Server side of Bulwark (LLNG-436)."""

from __future__ import annotations

import math
import random
import unittest

from src.core.party import bulwark as B
from src.core.party import bulwark_rules as R
from src.core.party import techtree
from src.core.party.events import PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.service import PartyService

ADMIN_ID = "-".join(["AAAAAAA"] * 8)
CLIENTS = ["-".join([letter * 7] * 8) for letter in "BCD"]


SOLO = R.start_mana(1, 100)


def _server() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class RulesTests(unittest.TestCase):
    def test_flow_leads_from_every_gate_to_the_core(self) -> None:
        flow = R.flow_field(set())
        for gate, _first in R.GATES:
            self.assertIn(R.route(flow, gate)[-1], R.CORE_CELLS)

    def test_walls_make_the_way_longer_and_corners_are_not_cut(self) -> None:
        gate = R.GATES[0][0]
        straight = len(R.route(R.flow_field(set()), gate))
        wall = {(8, y) for y in range(3, 21)}
        self.assertGreater(len(R.route(R.flow_field(wall), gate)), straight + 4)
        # A diagonal chain of blocks has no gap an attacker could slip through.
        diagonal = R.flow_field({(1, 0), (0, 1)})
        self.assertNotIn((0, 0), diagonal)

    def test_avatar_slides_along_a_wall_and_stays_on_the_map(self) -> None:
        x, y = R.step_avatar(5.0, 5.0, 1, 1, 0.5, {(6, 4), (6, 5), (6, 6), (6, 7)})
        self.assertLess(x, 6 - R.AVATAR_RADIUS + 1e-9)
        self.assertGreater(y, 5.0)
        x, _y = R.step_avatar(0.4, 5.0, -1, 0, 1.0, set())
        self.assertEqual(x, 0.4)

    def test_waves_grow_and_bring_new_kinds(self) -> None:
        rng = random.Random(1)
        self.assertEqual(set(R.wave_queue(1, 1, rng)), {"walker"})
        self.assertIn("flyer", R.wave_queue(4, 1, rng))
        self.assertIn("boss", R.wave_queue(5, 1, rng))
        self.assertGreater(len(R.wave_queue(6, 4, rng)), len(R.wave_queue(6, 1, rng)))


class BulwarkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = 100.0
        self.loops: list = []
        self.titles: dict[str, str] = {}
        registry = PartyClientRegistry(None, admin_identity=_server)
        for client_id in CLIENTS:
            registry.issue(client_id)
        self.service = PartyService(registry, PartyEventBus(), admin_identity=_server, game_bus=PartyEventBus())
        self.game = B.PartyBulwark(
            self.service, playing=self.titles.__setitem__, clock=lambda: self.now, start_loop=self.loops.append,
            rng=random.Random(5), tech=techtree.TechStore(None),
        )
        self.b, self.c, self.d = (registry.get(client_id) for client_id in CLIENTS)

    def act(self, client, action, /, **payload) -> dict:
        return self.service.perform(client, f"bulwark.{action}", payload)

    def round(self) -> dict:
        return self.act(_server(), "state")["round"]

    def started(self, *others) -> str:
        self.assertTrue(self.act(self.b, "create")["ok"])
        round_id = self.round()["id"]
        for client in others:
            self.assertTrue(self.act(client, "join", round=round_id)["ok"])
        self.assertTrue(self.act(self.b, "start", round=round_id)["ok"])
        return round_id

    def player(self, client) -> dict:
        return self.game._round["players"][client.client_id]

    def step(self, ticks: int = 1) -> None:
        game = self.game._round
        for _ in range(ticks):
            self.now += B.TICK_SECONDS
            self.game.step(game["id"], game["generation"])

    def test_solo_game_starts_with_a_build_phase_that_times_out(self) -> None:
        self.started()
        view = self.round()
        self.assertEqual((view["status"], view["phase"], view["wave"]), ("running", "build", 0))
        self.assertEqual(self.titles[self.b.client_id], B.TITLE)
        self.now += B.FIRST_BUILD_SECONDS
        self.step()
        self.assertEqual((self.round()["phase"], self.round()["wave"]), ("wave", 1))

    def test_wave_starts_when_everyone_is_ready(self) -> None:
        round_id = self.started(self.c)
        self.act(self.b, "ready", round=round_id)
        self.assertEqual(self.round()["phase"], "build")
        self.act(self.c, "ready", round=round_id)
        self.assertEqual(self.round()["phase"], "wave")

    def test_building_costs_mana_and_selling_at_once_gives_it_back(self) -> None:
        round_id = self.started()
        self.assertTrue(self.act(self.b, "build", round=round_id, x=5, y=5, kind="gun")["ok"])
        self.assertEqual(self.player(self.b)["mana"], SOLO - R.STRUCTURES["gun"]["cost"])
        self.assertEqual(self.act(self.b, "build", round=round_id, x=5, y=5, kind="wall")["message"],
                         "party_bulwark_occupied")
        self.assertTrue(self.act(self.b, "sell", round=round_id, x=5, y=5)["ok"])
        self.assertEqual(self.player(self.b)["mana"], SOLO)

    def test_towers_and_weapons_of_the_tree_stay_locked_until_a_node_unlocks_them(self) -> None:
        round_id = self.started()
        self.player(self.b)["mana"] = 5000
        self.assertEqual(self.act(self.b, "build", round=round_id, x=5, y=5, kind="mortar")["message"], "party_bulwark_locked")
        self.assertEqual(self.act(self.b, "arm", round=round_id, weapon="rail")["message"], "party_bulwark_locked")
        self.assertTrue(self.act(self.b, "build", round=round_id, x=5, y=5, kind="gun")["ok"], "the base towers need no node")
        self.game._tech.award("bulwark", [self.b.client_id], 2)
        # A running game is no time to spend points.
        self.assertEqual(self.act(self.b, "unlock", round=round_id, node="artillery1")["message"], "party_bulwark_round_gone")
        self.game._finish_locked(self.game._round, "")
        self.assertTrue(self.act(self.b, "unlock", round=round_id, node="artillery1")["ok"])
        self.assertEqual(self.act(self.b, "unlock", round=round_id, node="artillery3")["message"], "party_techtree_requires")
        self.assertEqual(self.act(self.b, "unlock", round=round_id, node="artillery1")["message"], "party_techtree_known")
        self.assertEqual(self.act(self.b, "unlock", round=round_id, node="nope")["message"], "party_techtree_unknown")
        self.assertTrue(self.act(self.b, "unlock", round=round_id, node="artillery2")["ok"])
        self.assertEqual(self.act(self.b, "unlock", round=round_id, node="assault1")["message"], "party_techtree_no_points")
        entry = next(p for p in self.round()["players"] if p["client_id"] == self.b.client_id)
        self.assertEqual((entry["points"], entry["unlocked"]), (0, ["artillery1", "artillery2"]))
        rematch = self.act(self.b, "rematch", round=round_id)
        self.assertTrue(rematch["ok"])
        round_id = self.round()["id"]
        self.player(self.b)["mana"] = 5000
        self.assertTrue(self.act(self.b, "build", round=round_id, x=6, y=6, kind="mortar")["ok"])
        self.assertTrue(self.act(self.b, "arm", round=round_id, weapon="rail")["ok"])
        self.assertEqual(self.act(self.b, "build", round=round_id, x=7, y=6, kind="sniper")["message"], "party_bulwark_locked")

    def test_a_won_round_pays_one_tree_point_to_each_defender_once(self) -> None:
        self.started(self.c)
        game = self.game._round
        self.game._finish_locked(game, "lost")
        self.assertEqual(self.game._tech.points("bulwark", self.b.client_id), 0, "a lost round pays nothing")
        game["tech_paid"] = False
        self.game._finish_locked(game, "won")
        self.game._finish_locked(game, "won")
        self.assertEqual([self.game._tech.points("bulwark", c.client_id) for c in (self.b, self.c)], [1, 1])

    def test_the_tree_is_a_set_of_chains_and_every_new_kind_is_in_it(self) -> None:
        ids = {node["id"] for node in R.TREE}
        for node in R.TREE:
            self.assertTrue(node["requires"] == "" or node["requires"] in ids)
        gated = techtree.gated_names(R.TREE, "structure") | techtree.gated_names(R.TREE, "weapon")
        self.assertEqual(gated, (set(R.STRUCTURES) - set(R.BASE_STRUCTURES)) | (set(R.WEAPONS) - set(R.BASE_WEAPONS)))
        self.assertEqual(list(R.STRUCTURES)[:4], list(R.BASE_STRUCTURES), "new kinds are appended: effects carry the index")

    def test_nothing_can_be_built_in_the_four_by_four_square_at_a_portal(self) -> None:
        round_id = self.started()
        self.player(self.b)["mana"] = 10_000
        self.player(self.b).update(x=10.5, y=3.5)
        for gate, _first in R.GATES:
            x0, y0, x1, y1 = R.protected_zone(gate)
            self.assertEqual((x1 - x0 + 1, y1 - y0 + 1), (4, 4))
            self.assertTrue(x0 <= gate[0] <= x1 and y0 <= gate[1] <= y1, "the portal is inside its square")
            for x, y in ((x0, y0), (x1, y1), (x0, y1), (x1, y0)):
                self.assertEqual(self.act(self.b, "build", round=round_id, x=x, y=y, kind="wall")["message"],
                                 "party_bulwark_protected", (gate, x, y))
        self.assertEqual(len(R.protected_cells()), 16 * len(R.GATES))
        # Just outside the square building works; the square is part of the map the client draws.
        x0, y0, x1, y1 = R.protected_zone(R.GATES[0][0])
        self.assertTrue(self.act(self.b, "build", round=round_id, x=x1 + 1, y=y0, kind="wall")["ok"])
        self.assertEqual(self.act(self.b, "state")["map"]["zones"][0], [x0, y0, x1, y1])

    def test_walls_have_three_levels_and_the_upper_two_hurt_passing_attackers(self) -> None:
        round_id = self.started()
        self.player(self.b)["mana"] = 1000
        self.act(self.b, "build", round=round_id, x=8, y=8, kind="wall")
        before = self.player(self.b)["mana"]
        self.assertTrue(self.act(self.b, "upgrade", round=round_id, x=8, y=8)["ok"])
        self.assertEqual(before - self.player(self.b)["mana"], R.STRUCTURES["wall"]["cost"])
        self.assertTrue(self.act(self.b, "upgrade", round=round_id, x=8, y=8)["ok"])
        self.assertEqual(self.act(self.b, "upgrade", round=round_id, x=8, y=8)["message"], "party_bulwark_no_upgrade")
        game = self.game._round
        wall = game["structures"][(8, 8)]
        self.assertEqual(wall["level"], 3)
        # An attacker next to the wall is hurt, one far away and a flyer are not; the armour still counts.
        game["enemies"] = {
            1: {"kind": "walker", "x": 8.5, "y": 9.2, "hp": 100.0, "armour": 0},
            2: {"kind": "walker", "x": 14.5, "y": 9.2, "hp": 100.0, "armour": 0},
            3: {"kind": "flyer", "x": 8.5, "y": 9.2, "hp": 100.0, "armour": 0},
            4: {"kind": "brute", "x": 7.6, "y": 8.5, "hp": 100.0, "armour": 3},
        }
        effects: list = []
        with self.game._lock:
            self.game._thorns_locked(game, 8, 8, wall, effects)
        hp = {key: enemy["hp"] for key, enemy in game["enemies"].items()}
        self.assertEqual(hp, {1: 100.0 - R.WALL_THORNS[2], 2: 100.0, 3: 100.0, 4: 100.0 - (R.WALL_THORNS[2] - 3)})
        # Then the wall rests for a moment; level 1 never hurts.
        with self.game._lock:
            self.game._thorns_locked(game, 8, 8, wall, effects)
        self.assertEqual(game["enemies"][1]["hp"], 100.0 - R.WALL_THORNS[2])
        wall.update(level=1, cooldown=0)
        with self.game._lock:
            self.game._thorns_locked(game, 8, 8, wall, effects)
        self.assertEqual(game["enemies"][1]["hp"], 100.0 - R.WALL_THORNS[2])

    def test_every_map_leaves_the_core_and_the_portals_free_and_connected(self) -> None:
        self.assertEqual(len(R.MAP_KEYS), 11)
        free = R.protected_cells() | set(R.CORE_CELLS) | {gate for gate, _first in R.GATES}
        for key in R.MAP_KEYS:
            lakes, rocks = R.terrain(key)
            self.assertFalse(lakes & rocks, key)
            self.assertFalse((lakes | rocks) & free, key)
            for x, y in lakes | rocks:
                self.assertTrue(R.inside(x, y), key)
                self.assertGreater(math.hypot(x + 0.5 - R.CORE_CENTRE[0], y + 0.5 - R.CORE_CENTRE[1]), R.SHIELD_RADIUS, key)
            flow = R.flow_field(set(lakes | rocks))
            self.assertTrue(all(gate in flow for gate, _first in R.GATES), f"{key}: a portal is cut off")
            # The terrain is a real part of the map, but leaves room to build and to fight.
            if key != "meadow":
                self.assertGreaterEqual(len(lakes | rocks), 20, key)
            self.assertLess(len(lakes | rocks), R.WIDTH * R.HEIGHT * 0.25, key)
        self.assertTrue(any(R.terrain(key)[0] for key in R.MAP_KEYS) and any(R.terrain(key)[1] for key in R.MAP_KEYS))

    def test_the_host_picks_the_map_before_the_start_and_nothing_is_built_on_water_or_rock(self) -> None:
        self.assertTrue(self.act(self.b, "create")["ok"])
        round_id = self.round()["id"]
        self.assertEqual(self.act(self.b, "configure", round=round_id, map="moon")["message"], "party_action_invalid")
        self.assertTrue(self.act(self.b, "configure", round=round_id, map="lakeside")["ok"])
        state = self.act(self.b, "state")
        self.assertEqual((self.round()["map"], state["map"]["key"]), ("lakeside", "lakeside"))
        lakes, rocks = R.terrain("lakeside")
        self.assertEqual(len(state["map"]["lakes"]), len(lakes))
        self.assertIn("lakeside", state["rules"]["maps"])
        self.assertTrue(self.act(self.b, "start", round=round_id)["ok"])
        self.now += 100
        self.player(self.b)["mana"] = 5000
        lake, rock = sorted(lakes)[0], sorted(rocks)[0]
        for cell in (lake, rock):
            self.assertEqual(self.act(self.b, "build", round=round_id, x=cell[0], y=cell[1], kind="wall")["message"],
                             "party_bulwark_terrain", cell)
        self.assertEqual(self.act(self.b, "configure", round=round_id, map="river")["message"], "party_bulwark_map_locked")
        # The attackers' flow field goes round the water.
        flow = self.game._flow_locked(self.game._round)
        self.assertNotIn(lake, flow)
        # Avatars cannot stand in a lake, not even by jumping.
        blocked = self.game._blocked_locked(self.game._round)
        self.assertTrue(R.collides(lake[0] + 0.5, lake[1] + 0.5, blocked))
        # A new game keeps the chosen map.
        self.act(self.b, "reset", round=round_id)
        self.assertEqual(self.round()["map"], "lakeside")

    def test_a_tower_may_replace_a_wall(self) -> None:
        round_id = self.started()
        self.act(self.b, "build", round=round_id, x=5, y=5, kind="wall")
        self.assertTrue(self.act(self.b, "build", round=round_id, x=5, y=5, kind="gun")["ok"])
        self.assertEqual(self.player(self.b)["mana"], SOLO - R.STRUCTURES["gun"]["cost"])

    def test_the_core_cannot_be_walled_off(self) -> None:
        round_id = self.started()
        self.player(self.b)["mana"] = 10_000
        self.player(self.b).update(x=3.5, y=3.5)
        ring = [(x, y) for x in range(13, 20) for y in (9, 14)] + [(x, y) for x in (13, 19) for y in range(10, 14)]
        results = [self.act(self.b, "build", round=round_id, x=x, y=y, kind="wall")["message"] for x, y in ring]
        self.assertEqual(results[:-1], ["ok"] * (len(ring) - 1))
        self.assertEqual(results[-1], "party_bulwark_blocks_path")

    def test_no_wall_on_an_avatar_and_no_building_during_a_wave(self) -> None:
        round_id = self.started()
        self.player(self.b).update(x=5.5, y=5.5)
        self.assertEqual(self.act(self.b, "build", round=round_id, x=5, y=5, kind="wall")["message"],
                         "party_bulwark_occupied")
        self.act(self.b, "ready", round=round_id)
        self.assertEqual(self.act(self.b, "build", round=round_id, x=8, y=8, kind="wall")["message"],
                         "party_bulwark_wave_running")

    def test_towers_kill_and_the_team_gets_mana_after_the_wave(self) -> None:
        round_id = self.started()
        self.player(self.b)["mana"] = 2000
        for x in range(2, 9):
            self.act(self.b, "build", round=round_id, x=x, y=9, kind="gun")
        self.act(self.b, "ready", round=round_id)
        before = self.player(self.b)["mana"]
        for _ in range(4000):
            self.step()
            if self.round()["phase"] == "build":
                break
        view = self.round()
        self.assertEqual((view["phase"], view["wave"], view["core"]), ("build", 1, R.CORE_HP))
        self.assertEqual(self.player(self.b)["mana"], before + R.wave_reward(1, 1))

    def test_an_undefended_core_falls(self) -> None:
        self.started()
        for _ in range(40):
            if self.round()["status"] != "running":
                break
            self.now += B.BUILD_SECONDS + B.FIRST_BUILD_SECONDS
            self.step(1500)
        view = self.round()
        self.assertEqual((view["status"], view["result"], view["core"]), ("finished", "lost", 0))
        self.assertEqual(self.titles[self.b.client_id], "")

    def test_shooting_hits_the_first_attacker_in_line(self) -> None:
        round_id = self.started()
        self.act(self.b, "ready", round=round_id)
        self.step()
        enemy = next(iter(self.game._round["enemies"].values()))
        self.player(self.b).update(x=enemy["x"] + 3, y=enemy["y"])
        before = enemy["hp"]
        self.act(self.b, "input", round=round_id, seq=1, x=0, y=0, aim=3.14159265, dist=3, fire=True)
        self.step()
        self.assertEqual(enemy["hp"], before - R.WEAPONS["carbine"]["damage"])

    def test_old_input_is_ignored_and_silence_stops_the_avatar(self) -> None:
        round_id = self.started()
        self.act(self.b, "input", round=round_id, seq=5, x=1, y=0, aim=0, dist=1, fire=False)
        self.act(self.b, "input", round=round_id, seq=4, x=-1, y=0, aim=0, dist=1, fire=False)
        self.assertEqual(self.player(self.b)["mx"], 1)
        self.step(B.INPUT_TIMEOUT_TICKS + 1)
        self.assertEqual(self.player(self.b)["mx"], 0)

    def test_input_rejects_values_that_are_no_numbers(self) -> None:
        round_id = self.started()
        self.assertEqual(self.act(self.b, "input", round=round_id, seq=1, x=float("nan"), y=0, aim=0, dist=1, fire=False)["message"],
                         "party_action_invalid")

    def test_weapons_damage_upgrades_and_gifts_cost_mana(self) -> None:
        round_id = self.started(self.c)
        start = R.start_mana(2, 100)
        self.assertTrue(self.act(self.b, "arm", round=round_id, weapon="scatter")["ok"])
        self.assertEqual((self.player(self.b)["weapon"], self.player(self.b)["mana"]), ("scatter", start - 150))
        self.player(self.b)["mana"] = 10
        self.assertEqual(self.act(self.b, "power", round=round_id)["message"], "party_bulwark_no_mana")
        self.assertTrue(self.act(self.c, "gift", round=round_id, slot=1)["ok"])
        self.assertEqual((self.player(self.b)["mana"], self.player(self.c)["mana"]), (60, start - 50))
        self.player(self.b)["mana"] = 100
        self.assertTrue(self.act(self.b, "power", round=round_id)["ok"])
        self.assertEqual((self.player(self.b)["power"], self.player(self.b)["mana"]), (2, 20))

    def test_small_teams_get_more_mana(self) -> None:
        factors = [R.team_factor(n) for n in range(1, 9)]
        self.assertEqual(factors, sorted(factors, reverse=True))
        self.assertEqual((R.team_factor(1), R.team_factor(5), R.team_factor(8)), (1.8, 1, 1))
        self.assertEqual((R.wave_reward(1, 1), R.wave_reward(1, 5), R.wave_reward(1, 5, 50)), (144, 80, 40))

    def test_a_boss_is_weaker_against_a_small_team(self) -> None:
        self.assertLess(R.boss_scale(1), R.boss_scale(4))
        self.assertEqual(R.boss_scale(4), 1)

    def test_host_sets_the_mana_share_and_a_reset_keeps_it(self) -> None:
        self.assertTrue(self.act(self.b, "create")["ok"])
        round_id = self.round()["id"]
        self.act(self.c, "join", round=round_id)
        self.assertEqual(self.act(self.c, "configure", round=round_id, income=200)["message"], "party_manager_required")
        self.assertEqual(self.act(self.b, "configure", round=round_id, income=123)["message"], "party_action_invalid")
        self.assertTrue(self.act(self.b, "configure", round=round_id, income=200)["ok"])
        self.act(self.b, "start", round=round_id)
        self.assertEqual(self.player(self.c)["mana"], R.start_mana(2, 200))
        self.act(self.b, "reset", round=round_id)
        self.assertEqual(self.round()["income"], 200)

    def _walker_at_shield(self) -> dict:
        """A wave of one walker just outside the shield, on the western way."""
        round_id = self.started()
        self.act(self.b, "ready", round=round_id)
        self.step()
        game = self.game._round
        game["queue"] = []
        enemy = next(iter(game["enemies"].values()))
        enemy.update(x=13.25, y=12.0, cell=(13, 12), hp=10_000.0)
        return game

    def test_attackers_strike_the_shield_before_the_core(self) -> None:
        game = self._walker_at_shield()
        full = R.SHIELD_LEVELS[0]["points"]
        self.step()
        self.assertEqual((game["shield"], game["core"]), (full - R.STRIKES["walker"], R.CORE_HP))
        self.step(100)
        self.assertEqual(game["core"], R.CORE_HP)
        self.assertTrue(game["enemies"], "it stands at the shield")
        # Another one is still to come, so the wave (and the core repair) does not end here.
        game.update(shield=1, queue=["walker"], spawn_wait=10_000)
        self.step(200)
        self.assertEqual((game["core"], game["enemies"]), (R.CORE_HP - 1, {}))

    def _kill(self, game: dict, kind: str) -> None:
        enemy = next(iter(game["enemies"].values()))
        enemy.update(kind=kind, hp=1.0, x=8.5, y=8.5)
        self.game._hit_locked(game, next(iter(game["enemies"])), 100, [])

    def test_big_attackers_drop_mana_boxes_that_can_be_collected_once(self) -> None:
        game = self._walker_at_shield()
        self._kill(game, "brute")
        (box,) = game["boxes"].values()
        self.assertFalse(R.collides(box["x"], box["y"], set(R.CORE_CELLS)))
        player = self.player(self.b)
        player.update(x=box["x"], y=box["y"], mana=0)
        game["queue"] = ["walker"]
        game["spawn_wait"] = 10_000
        self.step(R.BOX_FLIGHT_TICKS - 1)
        self.assertEqual(player["mana"], 0, "still in the air")
        self.step(2)
        self.assertEqual((player["mana"], game["boxes"]), (R.BOX_DROPS["brute"][1], {}))

    def test_boss_scatters_boxes_and_walkers_drop_none(self) -> None:
        game = self._walker_at_shield()
        self._kill(game, "walker")
        self.assertEqual(game["boxes"], {})
        game["queue"] = ["walker"]
        game["spawn_wait"] = 0
        self.step()
        self._kill(game, "boss")
        self.assertEqual(len(game["boxes"]), R.BOX_DROPS["boss"][0])
        self.assertEqual(len(self.game._snapshot_locked(game, [])["m"]), R.BOX_DROPS["boss"][0])

    def test_the_core_repairs_itself_after_every_wave_up_to_its_maximum(self) -> None:
        game = self._walker_at_shield()
        for before, after in ((10, 10 + R.CORE_REPAIR), (R.CORE_HP - 1, R.CORE_HP)):
            game.update(phase="wave", core=before, enemies={}, queue=[])
            self.step()
            self.assertEqual((game["phase"], game["core"]), ("build", after))

    def test_shield_recharges_only_after_a_quiet_time(self) -> None:
        round_id = self.started()
        game = self.game._round
        game.update(shield=0.0, shield_hit=game["tick"])
        level = R.SHIELD_LEVELS[0]
        quiet = int(level["delay"] / B.TICK_SECONDS)
        self.step(quiet)
        self.assertEqual(game["shield"], 0.0)
        self.step(20)
        self.assertAlmostEqual(game["shield"], level["regen"], delta=level["regen"] * 0.1)
        before = game["shield"]
        self.act(self.b, "pause", round=round_id, paused=True)
        self.step(100)
        self.assertEqual(game["shield"], before)

    def test_shield_levels_cost_mana(self) -> None:
        round_id = self.started()
        self.player(self.b)["mana"] = 5000
        for level in R.SHIELD_LEVELS[1:]:
            self.assertTrue(self.act(self.b, "shield", round=round_id)["ok"])
            self.assertEqual((self.round()["shield_max"], self.round()["shield"]), (level["points"], level["points"]))
        self.assertEqual(self.player(self.b)["mana"], 5000 - sum(item["price"] for item in R.SHIELD_LEVELS))
        self.assertEqual(self.act(self.b, "shield", round=round_id)["message"], "party_bulwark_no_upgrade")

    def test_pause_holds_the_build_countdown(self) -> None:
        round_id = self.started()
        self.act(self.b, "pause", round=round_id, paused=True)
        self.now += 500
        self.step()
        self.assertEqual(self.round()["phase"], "build")
        self.assertEqual(self.round()["phase_ms"], B.FIRST_BUILD_SECONDS * 1000)

    def test_reset_starts_over_under_a_new_id_and_old_loop_ends(self) -> None:
        round_id = self.started(self.c)
        generation = self.game._round["generation"]
        self.assertTrue(self.act(self.b, "reset", round=round_id)["ok"])
        self.assertNotEqual(self.round()["id"], round_id)
        self.assertFalse(self.game.step(round_id, generation))
        self.assertEqual(len(self.round()["players"]), 2)

    def test_stop_and_leaving_the_last_player(self) -> None:
        round_id = self.started(self.c)
        self.assertEqual(self.act(self.d, "ready", round=round_id)["message"],
                         "party_bulwark_not_playing")
        self.assertFalse(self.act(self.c, "stop", round=round_id)["ok"])
        self.assertTrue(self.act(self.b, "stop", round=round_id)["ok"])
        self.act(self.b, "leave", round=round_id)
        self.act(self.c, "leave", round=round_id)
        self.assertIsNone(self.round())

    def test_latecomer_gets_the_mana_of_the_waves_played(self) -> None:
        round_id = self.started()
        self.game._round["paid"] = [144, 162]
        self.act(self.c, "join", round=round_id)
        self.assertEqual(self.player(self.c)["mana"], R.start_mana(2, 100) + 306)


if __name__ == "__main__":
    unittest.main()
