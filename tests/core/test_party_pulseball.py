"""Server side of Pulseball (LLNG-386)."""

from __future__ import annotations

import random
import tempfile
import unittest
from pathlib import Path

from src.core.party import pulseball as P
from src.core.party.activity import PartyActivity
from src.core.party.events import PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.service import PartyService
from src.core.party.tournament import PartyTournaments

ADMIN_ID = "-".join(["AAAAAAA"] * 8)
CLIENTS = ["-".join([letter * 7] * 8) for letter in "BCDE"]


def _server() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


def ball(x: float, y: float, vx: float = 0.0, vy: float = 0.0, frozen: bool = False) -> dict:
    return {"x": x, "y": y, "vx": vx, "vy": vy, "frozen": frozen}


class PhysicsTests(unittest.TestCase):
    def test_blob_moves_jumps_and_stays_on_its_side(self) -> None:
        blob = {"x": 340.0, "y": P.BLOB_R, "vx": 0.0, "vy": 0.0}
        for _ in range(120):
            P.step_blob(blob, False, True, False, 0, P.SUBSTEP)
        self.assertEqual(blob["x"], P.NET_X - P.NET_HALF - P.BLOB_R, "the net stops the left team")
        P.step_blob(blob, False, False, True, 0, P.SUBSTEP)
        self.assertGreater(blob["vy"], 0)
        peak = 0.0
        for _ in range(200):
            P.step_blob(blob, False, False, False, 0, P.SUBSTEP)
            peak = max(peak, blob["y"])
        self.assertEqual(blob["y"], P.BLOB_R)
        self.assertGreater(peak + P.BLOB_R, P.NET_HEIGHT + 60, "a jump reaches well above the net")
        self.assertEqual(P.blob_range(1), (P.NET_X + P.NET_HALF + P.BLOB_R, P.WIDTH - P.BLOB_R))

    def test_ball_bounces_off_walls_and_net(self) -> None:
        wall = ball(18.0, 200.0, vx=-300.0)
        P.step_ball(wall, P.SUBSTEP)
        self.assertEqual(wall["x"], P.BALL_R)
        self.assertAlmostEqual(wall["vx"], 300.0 * P.WALL_BOUNCE)
        net = ball(P.NET_X - P.NET_HALF - P.BALL_R - 1.0, 80.0, vx=400.0)
        for _ in range(4):
            P.step_ball(net, P.SUBSTEP)
        self.assertLess(net["vx"], 0, "the net sends the ball back")
        self.assertLess(net["x"], P.NET_X)
        top = ball(P.NET_X - 2.0, P.NET_HEIGHT + P.BALL_R + P.NET_HALF + 1.0, vy=-200.0)
        for _ in range(3):
            P.step_ball(top, P.SUBSTEP)
        self.assertGreater(top["vy"], 0, "the round net top bounces the ball up")
        resting = ball(P.NET_X, P.NET_HEIGHT + P.BALL_R + P.NET_HALF + 2.0, vy=-50.0)
        for _ in range(600):
            P.step_ball(resting, P.SUBSTEP)
        self.assertLess(resting["y"], P.NET_HEIGHT, "a ball dropped onto the net top rolls off")
        frozen = ball(100.0, 300.0, frozen=True)
        P.step_ball(frozen, P.SUBSTEP)
        self.assertEqual((frozen["x"], frozen["y"]), (100.0, 300.0))

    def test_a_dome_hits_the_ball_along_the_contact_normal(self) -> None:
        dome = {"x": 200.0, "y": P.BLOB_R, "vx": 0.0, "vy": 0.0}
        hit = ball(200.0, P.BLOB_R + P.BLOB_R + P.BALL_R - 2.0, vy=-300.0)
        self.assertTrue(P.collide(hit, dome))
        self.assertAlmostEqual(hit["vx"], 0.0)
        self.assertAlmostEqual(hit["vy"], P.HIT_SPEED)
        self.assertFalse(P.collide(ball(400.0, 300.0), dome))
        leaving = ball(200.0, P.BLOB_R * 2 + P.BALL_R - 1.0, vy=500.0)
        self.assertFalse(P.collide(leaving, dome), "a ball already moving away is only pushed out")
        fast = {"x": 200.0, "y": 150.0, "vx": 360.0, "vy": 780.0}
        smash = ball(230.0, 150.0 + P.BLOB_R + 5.0)
        smash["frozen"] = True
        self.assertTrue(P.collide(smash, fast))
        self.assertLessEqual(smash["vx"] ** 2 + smash["vy"] ** 2, P.MAX_BALL_SPEED ** 2 + 1e-6)
        self.assertFalse(smash["frozen"])

    def test_landing_prediction(self) -> None:
        self.assertEqual(P.landing_x(ball(150.0, 300.0, frozen=True), 90.0), 150.0)
        self.assertGreater(P.landing_x(ball(150.0, 300.0, vx=200.0), 90.0), 250.0)


class PulseballTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.now = 100.0
        self.loops: list = []
        registry = PartyClientRegistry(None, admin_identity=_server)
        for client_id in CLIENTS:
            registry.issue(client_id)
        self.bus = PartyEventBus()
        self.core = PartyEventBus()
        self.service = PartyService(registry, self.core, admin_identity=_server, game_bus=self.bus)
        self.activity = PartyActivity(self.service)
        self.tournaments = PartyTournaments(self.service, Path(temp.name), shuffle=lambda _s: None)
        self.game = P.PartyPulseball(
            self.service, record_win=self.tournaments.record_game_win, playing=self.activity.set_minigame,
            clock=lambda: self.now, start_loop=self.loops.append, rng=random.Random(3),
        )
        self.b, self.c, self.d, self.e = (registry.get(client_id) for client_id in CLIENTS)

    def act(self, client, action, /, **payload) -> dict:
        return self.service.perform(client, action, payload)

    def match(self) -> dict:
        return self.act(_server(), "pulseball.state")["round"]

    def open_match(self, *others) -> str:
        self.assertTrue(self.act(self.b, "pulseball.create")["ok"])
        match_id = self.match()["id"]
        for client in others:
            self.assertTrue(self.act(client, "pulseball.join", round=match_id)["ok"])
        return match_id

    def start(self, match_id: str) -> int:
        self.assertTrue(self.act(self.b, "pulseball.start", round=match_id)["ok"])
        self.now += P.COUNTDOWN_SECONDS
        return self.game._match["heat"]

    def tick(self, match_id: str, heat: int, count: int = 1) -> bool:
        running = True
        for _ in range(count):
            running = self.game.step(match_id, heat)
            self.now += P.TICK_SECONDS
            if not running:
                break
        return running

    def test_pause_freezes_the_match_and_resume_waits_a_moment(self) -> None:
        match_id = self.open_match(self.c)
        heat = self.start(match_id)
        self.tick(match_id, heat, 3)
        game = self.game._match
        tick, phase_until = game["tick"], game["phase_until"]
        self.assertEqual(self.act(self.d, "pulseball.pause", round=match_id, paused=True)["message"], "party_pulseball_not_playing")
        self.assertEqual(self.act(self.c, "pulseball.pause", round=match_id, paused="yes")["message"], "party_action_invalid")
        self.assertTrue(self.act(self.c, "pulseball.pause", round=match_id, paused=True)["ok"])
        view = self.match()
        self.assertEqual((view["paused"], view["paused_by"]), (True, self.c.nickname))
        self.assertTrue(self.tick(match_id, heat, 120), "the loop waits while paused")
        self.assertEqual(game["tick"], tick)
        self.assertTrue(self.act(self.b, "pulseball.pause", round=match_id, paused=False)["ok"])
        view = self.match()
        self.assertFalse(view["paused"])
        self.assertEqual(view["resume_ms"], 1500)
        self.assertAlmostEqual(game["phase_until"] - phase_until, 2.0 + 1.5, places=6, msg="the serve hold continues")
        self.tick(match_id, heat, 60)
        self.assertEqual(game["tick"], tick, "still in the resume delay")
        self.tick(match_id, heat, 60)
        self.assertGreater(game["tick"], tick)
        rounds = [event.data["round"] for event in self.bus.wait(0, 0) if event.type == "pulseball.round"]
        self.assertTrue(any(view and view["paused"] for view in rounds), "everyone hears about the pause")

    def test_stop_ends_without_winner_and_reset_starts_from_zero(self) -> None:
        match_id = self.open_match(self.c)
        self.assertEqual(self.act(self.b, "pulseball.pause", round=match_id, paused=True)["message"], "party_pulseball_round_gone")
        self.assertEqual(self.act(self.b, "pulseball.reset", round=match_id)["message"], "party_pulseball_round_gone")
        heat = self.start(match_id)
        self.game._match.update(score=[5, 3], wins=[2, 1])
        self.assertEqual(self.act(self.c, "pulseball.stop", round=match_id)["message"], "party_manager_required")
        self.assertTrue(self.act(self.b, "pulseball.stop", round=match_id)["ok"])
        view = self.match()
        self.assertEqual((view["status"], view["stopped"], view["winner_team"], view["wins"]), ("finished", True, -1, [2, 1]))
        self.assertFalse(self.tick(match_id, heat), "the loop ends")
        self.assertEqual(self.act(_server(), "pulseball.record", round=match_id)["message"], "party_pulseball_no_match")
        self.assertEqual(self.act(self.c, "pulseball.reset", round=match_id)["message"], "party_manager_required")
        self.assertTrue(self.act(self.b, "pulseball.reset", round=match_id)["ok"])
        view = self.match()
        self.assertEqual((view["status"], view["stopped"], view["wins"], view["heat"]), ("countdown", False, [0, 0], heat + 1))
        self.assertEqual(view["snapshot"]["score"], [0, 0])
        self.assertEqual(len(self.loops), 2)
        self.now += P.COUNTDOWN_SECONDS
        self.act(self.c, "pulseball.pause", round=match_id, paused=True)
        self.assertTrue(self.act(self.b, "pulseball.reset", round=match_id)["ok"], "a paused match can be reset")
        self.assertFalse(self.match()["paused"])

    def test_lobby_balances_teams_and_needs_both(self) -> None:
        match_id = self.open_match(self.c, self.d)
        teams = {player["name"]: player["team"] for player in self.match()["players"]}
        self.assertEqual(sorted(teams.values()), [0, 0, 1])
        self.assertEqual(self.act(self.e, "pulseball.join", round=match_id)["ok"], True)
        self.assertEqual(self.act(self.b, "pulseball.add_bot", round=match_id)["message"], "party_pulseball_full")
        self.assertEqual(self.act(self.b, "pulseball.switch", round=match_id)["message"], "party_pulseball_team_full")
        self.assertEqual(self.act(self.c, "pulseball.create")["message"], "party_pulseball_busy")
        self.assertEqual(self.act(self.c, "pulseball.start", round=match_id)["message"], "party_manager_required")
        for client in (self.c, self.d, self.e):
            self.act(client, "pulseball.leave", round=match_id)
        self.assertEqual(self.act(self.b, "pulseball.start", round=match_id)["message"], "party_pulseball_too_few")
        self.assertTrue(self.act(self.b, "pulseball.switch", round=match_id)["ok"])
        self.assertEqual(self.match()["players"][0]["team"], 1)

    def test_game_actions_use_the_game_channel(self) -> None:
        self.assertTrue(self.service.is_game_action("pulseball.input"))
        match_id = self.open_match(self.c)
        heat = self.start(match_id)
        self.tick(match_id, heat, 4)
        self.assertTrue(any(event.type == "pulseball.tick" for event in self.bus.wait(0, 0)))
        self.assertFalse(any(event.type.startswith("pulseball.") for event in self.core.wait(0, 0)))
        ticks = [event for event in self.bus.wait(0, 0) if event.type == "pulseball.tick"]
        self.assertEqual(len(ticks), 2, "snapshots go out at half the tick rate")
        self.assertLess(len(ticks[-1].encoded), 400)

    def test_input_moves_the_dome_and_the_ball_waits_for_the_serve(self) -> None:
        match_id = self.open_match(self.c)
        heat = self.start(match_id)
        self.assertEqual(self.act(self.d, "pulseball.input", round=match_id, left=True, right=False, jump=False)["message"],
                         "party_pulseball_not_playing")
        self.assertEqual(self.act(self.b, "pulseball.input", round=match_id, left=1, right=False, jump=False)["message"],
                         "party_action_invalid")
        player = self.game._match["players"][self.b.client_id]
        before = player["x"]
        self.act(self.b, "pulseball.input", round=match_id, left=False, right=True, jump=False)
        self.tick(match_id, heat, 10)
        self.assertAlmostEqual(player["x"] - before, P.BLOB_SPEED * 10 * P.TICK_SECONDS, places=4)
        game = self.game._match
        self.assertTrue(game["ball"]["frozen"])
        self.assertEqual(game["phase"], "serve")
        # A report that was overtaken on the way (older number) does not bring the key back.
        self.act(self.b, "pulseball.input", round=match_id, left=False, right=False, jump=False, seq=20)
        self.assertTrue(self.act(self.b, "pulseball.input", round=match_id, left=False, right=True, jump=False, seq=19)["ok"])
        self.assertFalse(player["right"])
        self.act(self.b, "pulseball.input", round=match_id, left=True, right=False, jump=False, seq=21)
        self.assertTrue(player["left"])
        self.act(self.b, "pulseball.input", round=match_id, left=False, right=False, jump=False)  # unnumbered: counts
        self.assertFalse(player["left"])
        self.now += P.SERVE_HOLD_SECONDS
        self.tick(match_id, heat, 2)
        self.assertFalse(game["ball"]["frozen"], "nobody served: the ball drops")

    def test_floor_scores_for_the_other_team_and_they_serve(self) -> None:
        match_id = self.open_match(self.c)
        heat = self.start(match_id)
        game = self.game._match
        game["ball"] = ball(600.0, P.BALL_R + 1.0, vy=-300.0)
        game["phase"] = "play"
        for player in game["players"].values():
            player["x"] = 100.0 if player["team"] == 0 else 750.0
        self.tick(match_id, heat)
        self.assertEqual(game["score"], [1, 0])
        self.assertEqual((game["phase"], game["serve_team"]), ("point", 0))
        point = [event.data for event in self.bus.wait(0, 0) if event.type == "pulseball.tick"][-1]
        self.assertEqual(point["point"], 0)
        self.now += P.POINT_PAUSE_SECONDS
        self.tick(match_id, heat)
        self.assertEqual(game["phase"], "serve")
        server = next(p for p in game["players"].values() if p["slot"] == game["server_slot"])
        self.assertEqual((server["team"], game["ball"]["x"]), (0, server["x"]))

    def test_four_touches_are_a_fault(self) -> None:
        match_id = self.open_match(self.c)
        heat = self.start(match_id)
        game = self.game._match
        left = next(p for p in game["players"].values() if p["team"] == 0)
        game["phase"] = "play"
        game["touches"] = [0, 3]
        left.update(x=200.0, y=P.BLOB_R, cooldown=0)
        game["ball"] = ball(200.0, P.BLOB_R * 2 + P.BALL_R - 1.0, vy=-200.0)
        self.tick(match_id, heat)
        self.assertEqual(game["score"], [0, 1])

    def test_win_needs_eleven_and_a_lead_of_two(self) -> None:
        match_id = self.open_match(self.c)
        heat = self.start(match_id)
        game = self.game._match
        self.tick(match_id, heat)
        game["score"] = [10, 10]
        self.game._point_locked(game, 0)
        self.assertEqual(game["status"], "running")
        self.game._point_locked(game, 0)
        self.assertEqual((game["status"], game["winner_team"], game["wins"]), ("finished", 0, [1, 0]))
        self.assertFalse(self.tick(match_id, heat))
        self.assertEqual(self.match()["status"], "finished")
        capped = {"score": [14, 14], "serve_team": 0, "serve_turn": [0, 0], "wins": [0, 0], "players": {}, "status": "running"}
        self.game._point_locked(capped, 1)
        self.assertEqual(capped["status"], "finished", "15 ends the match")

    def test_the_match_length_is_set_before_the_start_and_keeps_the_lead_of_two(self) -> None:
        match_id = self.open_match(self.c)
        self.assertEqual((self.match()["points"], self.match()["point_choices"]), (11, [11, 21, 25]))
        self.assertEqual(self.act(self.b, "pulseball.configure", round=match_id, points=15)["message"], "party_action_invalid")
        self.assertEqual(self.act(self.c, "pulseball.configure", round=match_id, points=21)["message"], "party_manager_required")
        self.assertTrue(self.act(self.b, "pulseball.configure", round=match_id, points=21)["ok"])
        self.assertEqual(self.match()["points"], 21)
        heat = self.start(match_id)
        game = self.game._match
        self.assertFalse(self.act(self.b, "pulseball.configure", round=match_id, points=25)["ok"], "not during the match")
        self.assertEqual(self.match()["points"], 21)
        self.tick(match_id, heat)
        game["score"] = [20, 20]
        self.game._point_locked(game, 0)
        self.assertEqual(game["status"], "running", "21:20 is not enough")
        self.game._point_locked(game, 0)
        self.assertEqual((game["status"], game["winner_team"]), ("finished", 0))
        # The hard cap is four above the chosen length.
        capped = {"score": [24, 24], "points": 21, "serve_team": 0, "serve_turn": [0, 0], "wins": [0, 0], "players": {}, "status": "running"}
        self.game._point_locked(capped, 1)
        self.assertEqual(capped["status"], "finished", "25 ends a match to 21")
        # A rematch keeps the length.
        self.assertEqual(self.match()["points"], 21)

    def test_bots_play_a_whole_match_and_a_leaver_is_replaced(self) -> None:
        match_id = self.open_match(self.c)
        self.act(self.b, "pulseball.add_bot", round=match_id)
        self.act(self.b, "pulseball.add_bot", round=match_id)
        heat = self.start(match_id)
        self.act(self.c, "pulseball.leave", round=match_id)
        self.assertTrue(self.game._match["players"][self.c.client_id]["auto"])
        self.game._match["players"][self.b.client_id]["auto"] = True
        running = self.tick(match_id, heat, 60 * 60 * 20)
        self.assertFalse(running)
        view = self.match()
        self.assertEqual(view["status"], "finished")
        self.assertIn(max(view["snapshot"]["score"]), range(P.WIN_POINTS, P.WIN_CAP + 1))

    def test_rematch_and_tournament_record(self) -> None:
        created = self.act(_server(), "tournament.create", title="Cup", format="single", team_size=1, game="Pulseball")
        tid = created.get("id") or created.get("tournament", {}).get("id")
        for client in (self.b, self.c):
            self.act(client, "tournament.join", id=tid)
        self.act(_server(), "tournament.start", id=tid)
        match_id = self.open_match(self.c)
        heat = self.start(match_id)
        game = self.game._match
        self.tick(match_id, heat)
        game["score"] = [10, 3]
        self.game._point_locked(game, 0)
        self.tick(match_id, heat)
        self.assertTrue(self.act(_server(), "pulseball.record", round=match_id)["ok"])
        self.assertEqual(self.act(_server(), "pulseball.record", round=match_id)["message"],
                         "party_pulseball_already_recorded")
        self.assertTrue(self.act(self.b, "pulseball.rematch", round=match_id)["ok"])
        self.assertEqual((self.match()["status"], self.match()["wins"]), ("countdown", [1, 0]))


    def test_leaving_a_stopped_match_with_bots_ends_it(self) -> None:
        # LLNG-403: the bots that stayed behind kept the match in the game list.
        match_id = self.open_match()
        self.act(self.b, "pulseball.add_bot", round=match_id)
        self.start(match_id)
        self.assertTrue(self.act(self.b, "pulseball.stop", round=match_id)["ok"])
        self.assertEqual(self.match()["status"], "finished")
        self.assertTrue(self.act(self.b, "pulseball.leave", round=match_id)["ok"])
        self.assertIsNone(self.match())

    def test_a_lobby_stays_while_a_person_is_left(self) -> None:
        match_id = self.open_match(self.c)
        self.act(self.b, "pulseball.add_bot", round=match_id)
        self.act(self.b, "pulseball.leave", round=match_id)
        self.assertEqual(self.match()["creator_id"], self.c.client_id)
        self.act(self.c, "pulseball.leave", round=match_id)
        self.assertIsNone(self.match())


if __name__ == "__main__":
    unittest.main()
