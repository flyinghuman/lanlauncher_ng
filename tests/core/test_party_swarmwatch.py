"""Server side of Swarm Watch (LLNG-498)."""

from __future__ import annotations

import math
import random
import unittest

from src.core.party import swarmwatch as S
from src.core.party import swarmwatch_rules as R
from src.core.party import techtree
from src.core.party.events import PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.service import PartyService

ADMIN_ID = "-".join(["AAAAAAA"] * 8)
CLIENTS = ["-".join([letter * 7] * 8) for letter in "BCD"]


def _server() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class RulesTests(unittest.TestCase):
    def test_players_stay_inside_the_arena_and_walk_no_faster_diagonally(self) -> None:
        self.assertEqual(R.step_player(R.PLAYER_RADIUS, 20.0, -1, 0, 200, 1.0), (R.PLAYER_RADIUS, 20.0))
        x, y = R.step_player(100.0, 100.0, 1, 1, 100, 1.0)
        self.assertAlmostEqual((x - 100) ** 2 + (y - 100) ** 2, 100 ** 2)

    def test_offers_are_distinct_and_skip_full_upgrades(self) -> None:
        full = {name: limit for name, limit in R.UPGRADES.items() if limit}
        for seed in range(20):
            names = R.offer(full, random.Random(seed))
            self.assertEqual(len(names), len(set(names)))
            self.assertTrue(set(names) <= {name for name, limit in R.UPGRADES.items() if not limit})

    def test_waves_grow_bring_new_creatures_and_a_queen(self) -> None:
        rng = random.Random(1)
        self.assertEqual(set(R.wave_queue(1, 1, rng)), {"drone"})
        self.assertIn("queen", R.wave_queue(5, 1, rng))
        self.assertNotIn("queen", R.wave_queue(6, 1, rng))
        self.assertGreater(len(R.wave_queue(6, 4, rng)), len(R.wave_queue(6, 1, rng)))
        for _ in range(50):
            x, y = R.spawn_point(rng)
            self.assertTrue(x in (0.0, R.WIDTH) or y in (0.0, R.HEIGHT), (x, y))


class SwarmwatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = 100.0
        self.loops: list = []
        self.titles: dict[str, str] = {}
        registry = PartyClientRegistry(None, admin_identity=_server)
        for client_id in CLIENTS:
            registry.issue(client_id)
        self.service = PartyService(registry, PartyEventBus(), admin_identity=_server, game_bus=PartyEventBus())
        self.game = S.PartySwarmwatch(
            self.service, playing=self.titles.__setitem__, clock=lambda: self.now, start_loop=self.loops.append,
            rng=random.Random(5), tech=techtree.TechStore(None),
        )
        self.b, self.c, self.d = (registry.get(client_id) for client_id in CLIENTS)

    def act(self, client, action, /, **payload) -> dict:
        return self.service.perform(client, f"swarmwatch.{action}", payload)

    def round(self) -> dict:
        return self.act(_server(), "state")["round"]

    def started(self, *others) -> str:
        self.assertTrue(self.act(self.b, "create")["ok"])
        round_id = self.round()["id"]
        for client in others:
            self.assertTrue(self.act(client, "join", round=round_id)["ok"])
        self.assertTrue(self.act(self.b, "start", round=round_id)["ok"])
        return round_id

    @property
    def data(self) -> dict:
        return self.game._round

    def player(self, client) -> dict:
        return self.data["players"][client.client_id]

    def step(self, ticks: int = 1, seconds: float = S.TICK_SECONDS) -> None:
        for _ in range(ticks):
            self.now += seconds
            self.game.step(self.data["id"], self.data["generation"])

    def wave(self) -> None:
        """Past the countdown (or the pick) into the next wave."""
        self.now = self.data["phase_until"]
        self.step()
        self.assertEqual(self.data["phase"], "wave")

    def clear_wave(self) -> None:
        self.data["queue"].clear()
        self.data["enemies"].clear()
        self.step()

    def enemy(self, x: float, y: float, kind: str = "drone", hp: float | None = None) -> dict:
        self.game._add_enemy_locked(self.data, kind, x, y)
        enemy = list(self.data["enemies"].values())[-1]
        if hp is not None:
            enemy["hp"] = hp
        return enemy

    def test_twenty_waves_with_a_queen_every_fifth(self) -> None:
        self.assertEqual(R.MAX_WAVE, 20)
        rng = random.Random(3)
        self.assertEqual([wave for wave in range(1, 21) if "queen" in R.wave_queue(wave, 1, rng)], [5, 10, 15, 20])
        # Wave 20 is about as tough as wave 15 was with fifteen waves (1 + 0.18 * 14 + 0.022 * 14 ** 2).
        self.assertAlmostEqual(R.hp_scale(20), 1 + 0.18 * 14 + 0.022 * 14 ** 2, delta=0.8)

    def test_tree_points_unlock_weapons_and_turrets_for_the_player(self) -> None:
        round_id = self.started()
        self.assertEqual(self.act(self.b, "arm", round=round_id, weapon="shotgun")["message"], "party_swarmwatch_locked")
        self.game._tech.award("swarmwatch", [self.b.client_id], 2)
        self.assertEqual(self.act(self.b, "unlock", round=round_id, node="firepower1")["message"], "party_swarmwatch_round_gone")
        self.game._finish_locked(self.data, "")
        self.assertEqual(self.act(self.b, "unlock", round=round_id, node="firepower2")["message"], "party_techtree_requires")
        self.assertTrue(self.act(self.b, "unlock", round=round_id, node="firepower1")["ok"])
        self.assertTrue(self.act(self.b, "unlock", round=round_id, node="firepower2")["ok"])
        self.assertEqual(self.act(self.b, "unlock", round=round_id, node="firepower3")["message"], "party_techtree_no_points")
        self.assertTrue(self.act(self.b, "arm", round=round_id, weapon="shotgun")["ok"])
        self.assertEqual(self.act(self.b, "arm", round=round_id, weapon="railgun")["message"], "party_swarmwatch_locked")
        entry = self.round()["players"][0]
        self.assertEqual((entry["weapon"], entry["unlocked"], entry["points"]), ("shotgun", ["firepower1", "firepower2"], 0))

    def test_a_won_round_pays_each_player_one_point_once(self) -> None:
        self.started(self.c)
        self.game._finish_locked(self.data, "lost")
        self.assertEqual(self.game._tech.points("swarmwatch", self.b.client_id), 0)
        self.data["tech_paid"] = False
        self.game._finish_locked(self.data, "won")
        self.game._finish_locked(self.data, "won")
        self.assertEqual([self.game._tech.points("swarmwatch", c.client_id) for c in (self.b, self.c)], [1, 1])

    def test_weapons_change_the_shots(self) -> None:
        self.started()
        self.wave()
        self.game._tech.award("swarmwatch", [self.b.client_id], 3)
        for node in ("firepower1", "firepower2", "firepower3"):
            self.game._tech.unlock("swarmwatch", self.b.client_id, R.TREE, node)
        self.enemy(900, 600, hp=1e9)  # keeps the wave running
        me = self.player(self.b)
        me.update(fire=True, aim=0.0, input_tick=self.data["tick"] + 10_000)

        def volley(weapon: str) -> list[dict]:
            self.data["shots"].clear()
            me.update(weapon=weapon, cooldown=0)
            self.step()
            return list(self.data["shots"].values())

        base = volley("blaster")
        shotgun = volley("shotgun")
        rail = volley("railgun")
        self.assertEqual((len(base), len(shotgun), len(rail)), (1, 5, 1))
        self.assertLess(shotgun[0]["damage"], base[0]["damage"])
        self.assertGreater(rail[0]["damage"], 3 * base[0]["damage"])
        self.assertGreater(rail[0]["pierce"], base[0]["pierce"])
        self.assertGreater(me["cooldown"], R.fire_ticks({}) - 1, "the railgun fires slower")

    def test_a_picked_turret_stands_on_and_shoots_creatures_in_range(self) -> None:
        self.started()
        self.game._tech.award("swarmwatch", [self.b.client_id], 3)
        for node in ("firepower1", "firepower2"):
            self.game._tech.unlock("swarmwatch", self.b.client_id, R.TREE, node)
        me = self.player(self.b)
        offered = set()
        for seed in range(200):
            offered |= set(R.offer({}, random.Random(seed), self.game._turret_kinds_locked(self.data, me)))
        self.assertIn("turret_sentry", offered)
        self.assertNotIn("turret_pulse", offered, "only unlocked kinds are offered")
        me.update(x=300.0, y=300.0)
        self.game._take_locked(me, "turret_sentry")
        self.game._take_locked(me, "turret_sentry")
        self.assertEqual(len(self.data["turrets"]), 2)
        self.assertNotIn("turret_sentry", R.offer(me["upgrades"], random.Random(1), ["sentry"]), "two of a kind at most")
        self.wave()
        near = self.enemy(380, 300, hp=60)
        self.step(30)
        self.assertLess(near["hp"], 60, "the turrets hit it without any player firing")
        snapshot = self.game._snapshot_locked(self.data, [])
        self.assertEqual(len(snapshot["t"]), 2)
        self.assertEqual(snapshot["t"][0][1], list(R.TURRETS).index("sentry"))

    def test_the_tree_is_made_of_chains_and_covers_every_weapon_and_turret(self) -> None:
        ids = {node["id"] for node in R.TREE}
        for node in R.TREE:
            self.assertTrue(node["requires"] == "" or node["requires"] in ids)
        self.assertEqual(techtree.gated_names(R.TREE, "weapon"), set(R.WEAPONS) - set(R.BASE_WEAPONS))
        self.assertEqual(techtree.gated_names(R.TREE, "turret"), set(R.TURRETS))

    def test_start_counts_down_and_the_first_wave_comes(self) -> None:
        self.started(self.c)
        self.assertEqual((self.round()["phase"], self.round()["wave"]), ("prepare", 0))
        self.assertEqual(self.titles[self.c.client_id], S.TITLE)
        self.assertEqual(len(self.loops), 1)
        self.wave()
        self.assertEqual((self.data["wave"], self.data["team"]), (1, 2))
        self.assertTrue(self.data["queue"])

    def test_only_the_host_or_an_admin_starts_and_stops(self) -> None:
        self.act(self.b, "create")
        round_id = self.round()["id"]
        self.act(self.c, "join", round=round_id)
        self.assertEqual(self.act(self.c, "start", round=round_id)["message"], "party_manager_required")
        self.assertEqual(self.act(self.c, "create")["message"], "party_swarmwatch_busy")
        self.assertTrue(self.act(_server(), "start", round=round_id)["ok"])
        self.assertEqual(self.act(self.c, "stop", round=round_id)["message"], "party_manager_required")
        self.assertTrue(self.act(self.b, "stop", round=round_id)["ok"])
        self.assertEqual((self.round()["status"], self.round()["stopped"]), ("finished", True))
        self.assertEqual(self.titles[self.c.client_id], "")

    def test_shots_kill_and_count_for_the_shooter(self) -> None:
        round_id = self.started()
        self.wave()
        self.data["queue"].clear()
        me = self.player(self.b)
        target = self.enemy(me["x"] + 120, me["y"], hp=5.0)
        target["speed"] = 0.0
        self.enemy(30, 30)  # keeps the wave running
        self.assertTrue(self.act(self.b, "input", round=round_id, x=0, y=0, aim=0, fire=True, seq=1)["ok"])
        self.step(8)
        self.assertEqual(me["kills"], 1)

    def test_a_splitter_leaves_two_small_ones(self) -> None:
        self.started()
        self.wave()
        self.data["enemies"].clear()
        self.enemy(200, 200, "splitter", hp=1.0)
        self.game._hit_locked(self.data, next(iter(self.data["enemies"])), 5, 1, [])
        self.assertEqual([enemy["kind"] for enemy in self.data["enemies"].values()], ["mini", "mini"])

    def test_the_fallen_are_helped_up_and_all_down_loses(self) -> None:
        self.started(self.c)
        self.wave()
        self.data["queue"].clear()
        self.enemy(5, 5)["speed"] = 0.0
        first, second = self.player(self.b), self.player(self.c)
        first.update(x=200.0, y=200.0, hp=1.0)
        second.update(x=600.0, y=400.0)
        self.game._hurt_locked(self.data, first, 50, [])
        self.assertTrue(first["down"])
        second.update(x=220.0, y=200.0)
        self.step(R.REVIVE_TICKS)
        self.assertFalse(first["down"])
        self.assertEqual((second["revives"], first["hp"]), (1, R.PLAYER_HP * R.REVIVE_HP))
        for player in (first, second):
            player.update(hurt_until=0)
            self.game._hurt_locked(self.data, player, 500, [])
        self.step()
        self.assertEqual((self.data["status"], self.data["result"]), ("finished", "lost"))

    def test_after_a_wave_everybody_picks_and_the_next_one_starts(self) -> None:
        round_id = self.started(self.c)
        self.wave()
        self.player(self.c).update(down=True, hp=0.0)
        self.clear_wave()
        self.assertEqual(self.data["phase"], "pick")
        self.assertEqual((self.player(self.c)["down"], self.player(self.c)["hp"]), (False, R.PLAYER_HP * 0.5))
        for client in (self.b, self.c):
            self.assertEqual(len(self.player(client)["choices"]), R.CHOICES)
        choice = self.player(self.b)["choices"][0]
        self.assertEqual(self.act(self.b, "pick", round=round_id, upgrade=choice, wave=0)["message"],
                         "party_swarmwatch_no_pick")
        self.assertTrue(self.act(self.b, "pick", round=round_id, upgrade=choice, wave=1)["ok"])
        self.assertEqual(self.act(self.b, "pick", round=round_id, upgrade=choice, wave=1)["message"],
                         "party_swarmwatch_no_pick")
        self.assertEqual(self.data["phase"], "pick")
        self.assertTrue(self.act(self.c, "pick", round=round_id, upgrade=self.player(self.c)["choices"][1], wave=1)["ok"])
        self.assertEqual((self.data["phase"], self.data["wave"], self.player(self.b)["upgrades"]), ("wave", 2, {choice: 1}))

    def test_the_pick_time_runs_out_and_chooses_by_itself(self) -> None:
        self.started()
        self.wave()
        self.clear_wave()
        self.wave()
        self.assertEqual(sum(self.player(self.b)["upgrades"].values()), 1)

    def test_latecomers_watch_the_wave_and_step_in_with_upgrades(self) -> None:
        round_id = self.started()
        self.wave()
        self.clear_wave()
        self.wave()
        self.assertTrue(self.act(self.d, "join", round=round_id)["ok"])
        self.assertTrue(self.player(self.d)["waiting"])
        self.assertEqual(self.data["team"], 1)
        self.clear_wave()
        late = self.player(self.d)
        self.assertFalse(late["waiting"])
        self.assertEqual((sum(late["upgrades"].values()), len(late["choices"])), (1, R.CHOICES))

    def test_an_offline_player_keeps_the_place_and_holds_nobody_up(self) -> None:
        round_id = self.started(self.c)
        self.wave()
        self.clear_wave()
        self.act(self.b, "pick", round=round_id, upgrade=self.player(self.b)["choices"][0], wave=1)
        self.game._offline(self.c.client_id)
        self.assertEqual(self.data["phase"], "wave")
        self.assertIn(self.c.client_id, self.data["players"])
        self.assertEqual(self.data["team"], 1)

    def test_nobody_there_means_the_creatures_wait(self) -> None:
        self.started()
        self.wave()
        self.game._offline(self.b.client_id)
        tick = self.data["tick"]
        self.step(5)
        self.assertEqual(self.data["tick"], tick)

    def test_the_last_wave_wins_and_a_rematch_starts_fresh(self) -> None:
        round_id = self.started(self.c)
        self.wave()
        self.data["wave"] = R.MAX_WAVE
        self.player(self.b)["upgrades"] = {"damage": 3}
        self.clear_wave()
        self.assertEqual((self.data["status"], self.data["result"]), ("finished", "won"))
        self.assertFalse(self.game.step(round_id, self.data["generation"]))
        self.assertTrue(self.act(self.b, "rematch", round=round_id)["ok"])
        self.assertNotEqual(self.data["id"], round_id)
        self.assertEqual((self.data["wave"], self.player(self.b)["upgrades"], len(self.data["players"])), (0, {}, 2))

    def test_pause_holds_the_countdown(self) -> None:
        round_id = self.started()
        self.assertTrue(self.act(self.b, "pause", round=round_id, paused=True)["ok"])
        left = self.round()["phase_ms"]
        self.step(5, 10.0)
        self.assertEqual((self.data["tick"], self.round()["phase_ms"]), (0, left))

    def test_dash_is_faster_untouchable_and_has_to_recharge(self) -> None:
        round_id = self.started()
        self.wave()
        me = self.player(self.b)
        start = me["x"]
        self.act(self.b, "input", round=round_id, x=1, y=0, aim=0, fire=False, dash=1, seq=1)
        self.step()
        self.assertAlmostEqual(me["x"] - start, R.PLAYER_SPEED * R.DASH_FACTOR * S.TICK_SECONDS)
        self.game._hurt_locked(self.data, me, 50, [])
        self.assertEqual(me["hp"], R.PLAYER_HP)
        until = me["dash_until"]
        self.step(6)
        self.act(self.b, "input", round=round_id, x=1, y=0, aim=0, fire=False, dash=2, seq=2)
        self.assertEqual(me["dash_until"], until)

    def test_bad_input_and_strangers_are_refused(self) -> None:
        round_id = self.started()
        for bad in (float("nan"), "1", None):
            self.assertEqual(self.act(self.b, "input", round=round_id, x=bad, y=0, aim=0, fire=False)["message"],
                             "party_action_invalid", bad)
        self.assertEqual(self.act(self.d, "input", round=round_id, x=0, y=0, aim=0, fire=False)["message"],
                         "party_swarmwatch_not_playing")

    def test_a_whole_match_runs_on_its_own_without_errors(self) -> None:
        round_id = self.started(self.c, self.d)
        for tick in range(3000):
            if self.data["status"] != "running":
                break
            if self.data["phase"] != "wave":
                self.now = self.data["phase_until"]
            elif tick % 3 == 0:
                for index, client in enumerate((self.b, self.c, self.d)):
                    me = self.player(client)
                    near = min(self.data["enemies"].values(), default=me,
                               key=lambda enemy: math.hypot(enemy["x"] - me["x"], enemy["y"] - me["y"]))
                    self.act(client, "input", round=round_id, x=(tick // 40 + index) % 3 - 1, y=0,
                             aim=math.atan2(near["y"] - me["y"], near["x"] - me["x"]), fire=True)
            self.step()
        self.assertGreaterEqual(self.data["wave"], 2)
        self.assertLessEqual(len(self.data["shots"]), R.MAX_SHOTS)


if __name__ == "__main__":
    unittest.main()
