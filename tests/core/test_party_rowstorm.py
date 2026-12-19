"""Server side of Rowstorm (LLNG-379)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.core.party.activity import PartyActivity
from src.core.party.events import PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.rowstorm import PartyRowstorm
from src.core.party.service import PartyService
from src.core.party.tournament import PartyTournaments

ADMIN_ID = "-".join(["AAAAAAA"] * 8)
CLIENTS = ["-".join([letter * 7] * 8) for letter in "BCDEFGHIJKL"]
FIELD = "0" * 260 + "5anz"


def _server() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class RowstormTests(unittest.TestCase):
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
        self.game = PartyRowstorm(self.service, record_win=self.tournaments.record_game_win, playing=self.activity.set_minigame,
                      clock=lambda: self.now, later=lambda _delay, callback: self.timers.append(callback))
        self.everyone = [registry.get(client_id) for client_id in CLIENTS]
        self.b, self.c, self.d = self.everyone[:3]

    def act(self, client, action, /, **payload) -> dict:
        return self.service.perform(client, action, payload)

    def round(self) -> dict:
        return self.act(_server(), "rowstorm.state")["round"]

    def engine_round(self) -> dict:
        return self.game._round

    def start(self, *others) -> str:
        self.act(self.b, "rowstorm.create")
        game = self.round()["id"]
        for client in others:
            self.act(client, "rowstorm.join", round=game)
        self.assertTrue(self.act(self.b, "rowstorm.start", round=game)["ok"])
        return game

    def update(self, client, game, **changes) -> dict:
        payload = {"round": game, "field": FIELD, "piece": "T,1,4,2", "inv": "an", "hold": "I",
                   "score": 5, "lines": 1, "level": 1, "pieces": 3, **changes}
        return self.act(client, "rowstorm.update", **payload)

    def events(self, name: str) -> list:
        return [event for event in self.bus.wait(0, 0) if event.type == name]

    def lobby_entry(self, client) -> dict:
        return next(item for item in self.service.online_clients() if item["client_id"] == client.client_id)["activity"]

    def test_late_players_watch_and_join_the_rematch(self) -> None:
        game = self.start(self.c)
        self.assertTrue(self.act(self.d, "rowstorm.join", round=game)["ok"])
        view = self.round()
        self.assertEqual([p["client_id"] for p in view["waiting"]], [self.d.client_id])
        self.assertEqual(len(view["players"]), 2)
        self.assertEqual(self.update(self.d, game)["message"], "party_rowstorm_not_playing")
        self.update(self.b, game)
        self.assertIn(self.d.client_id, self.events("rowstorm.field")[-1].audience)
        self.act(self.c, "rowstorm.topout", round=game, score=1)
        self.assertEqual(self.round()["status"], "finished")
        self.assertTrue(self.act(self.b, "rowstorm.reset", round=game)["ok"])
        view = self.round()
        self.assertEqual((view["status"], view["waiting"]), ("running", []))
        self.assertEqual({p["client_id"] for p in view["players"]}, {self.b.client_id, self.c.client_id, self.d.client_id})
        self.assertTrue(all(p["alive"] for p in view["players"]))

    def test_who_left_is_not_in_the_rematch(self) -> None:
        game = self.start(self.c, self.d)
        self.act(self.b, "rowstorm.leave", round=game)
        self.act(self.d, "rowstorm.topout", round=game, score=1)
        self.assertEqual(self.round()["creator_id"], self.c.client_id)
        self.assertEqual(self.act(self.c, "rowstorm.reset", round=game)["message"], "ok")
        self.assertEqual({p["client_id"] for p in self.round()["players"]}, {self.c.client_id, self.d.client_id})

    def test_pause_stop_and_reset(self) -> None:
        self.act(self.b, "rowstorm.create")
        lobby = self.round()["id"]
        self.assertEqual(self.act(self.b, "rowstorm.pause", round=lobby, paused=True)["message"], "party_rowstorm_round_gone")
        self.act(self.b, "rowstorm.leave", round=lobby)
        game = self.start(self.c)
        self.assertEqual(self.act(self.d, "rowstorm.pause", round=game, paused=True)["message"], "party_rowstorm_not_playing")
        self.assertTrue(self.act(self.c, "rowstorm.pause", round=game, paused=True)["ok"])
        self.assertEqual((self.round()["paused"], self.round()["paused_by"]), (True, self.c.nickname))
        self.assertTrue(self.update(self.b, game)["ok"], "a snapshot sent just before the pause still arrives")
        self.now += 4
        self.assertTrue(self.act(self.b, "rowstorm.pause", round=game, paused=False)["ok"])
        self.assertEqual((self.round()["paused"], self.round()["resume_ms"]), (False, 1500))

        self.assertEqual(self.act(self.c, "rowstorm.stop", round=game)["message"], "party_manager_required")
        self.assertTrue(self.act(self.b, "rowstorm.stop", round=game)["ok"])
        view = self.round()
        self.assertEqual((view["status"], view["stopped"]), ("finished", True))
        self.assertEqual(self.lobby_entry(self.b).get("minigame", ""), "")
        self.assertEqual(self.act(_server(), "rowstorm.record", round=game)["message"], "party_rowstorm_no_match")

        self.assertEqual(self.act(self.c, "rowstorm.reset", round=game)["message"], "party_manager_required")
        self.assertTrue(self.act(self.b, "rowstorm.reset", round=game)["ok"])
        view = self.round()
        self.assertNotEqual(view["id"], game, "a new round id, so every window starts a new game")
        self.assertEqual((view["status"], view["stopped"]), ("running", False))
        self.assertTrue(all(p["alive"] and p["field"] == "" and p["score"] == 0 for p in view["players"]))
        self.assertEqual(len(self.timers), 2, "players who are not online drop out after the grace time")
        self.assertEqual(self.update(self.b, game)["message"], "party_rowstorm_round_gone")

    def test_ten_slots_that_stay_put(self) -> None:
        self.act(self.b, "rowstorm.create")
        game = self.round()["id"]
        for client in self.everyone[1:10]:
            self.assertTrue(self.act(client, "rowstorm.join", round=game)["ok"])
        self.assertEqual(sorted(p["slot"] for p in self.round()["players"]), list(range(1, 11)))
        self.assertEqual(self.act(self.everyone[10], "rowstorm.join", round=game)["message"], "party_rowstorm_full")
        self.act(self.c, "rowstorm.leave", round=game)
        self.act(self.everyone[10], "rowstorm.join", round=game)
        slots = {p["client_id"]: p["slot"] for p in self.round()["players"]}
        self.assertEqual((slots[self.everyone[10].client_id], slots[self.d.client_id]), (2, 3))
        self.assertEqual(self.round()["seed"], 0)

    def test_updates_are_checked_and_the_inventory_stays_private(self) -> None:
        game = self.start(self.c)
        for changes in ({"field": "8" * 264}, {"field": "0"}, {"inv": "x"}, {"inv": "a" * 19}, {"piece": "X,0,0,0"},
                        {"level": 0}, {"pieces": 10**9}, {"score": "1"}):
            self.assertEqual(self.update(self.b, game, **changes)["message"], "party_action_invalid", changes)
        self.assertTrue(self.update(self.b, game, sent=77, rtt=6)["ok"])
        event = self.events("rowstorm.field")[-1]
        self.assertNotIn("inv", event.data)
        self.assertEqual((event.data["sent"], event.data["pieces"]), (77, 3))
        self.assertFalse(event.visible_to(self.d.client_id))
        view = self.act(self.c, "rowstorm.state")
        self.assertNotIn("inv", view["round"]["players"][0])
        self.assertEqual(self.act(self.b, "rowstorm.state")["me"], {"inv": "an", "hold": "I"})
        self.assertEqual(view["round"]["latency_ms"], 6)

    def test_row_attacks_and_specials_happen_once(self) -> None:
        game = self.start(self.c)
        self.assertEqual(self.act(self.b, "rowstorm.lines", round=game, count=3, nonce="a" * 12)["message"],
                         "party_action_invalid")
        for _ in range(2):
            self.assertTrue(self.act(self.b, "rowstorm.lines", round=game, count=2, nonce="b" * 12)["ok"])
        self.assertEqual(len(self.events("rowstorm.lines")), 1)
        for _ in range(2):
            self.assertTrue(self.act(self.b, "rowstorm.special", round=game, kind="n", target=1, nonce="c" * 12)["ok"])
        special = self.events("rowstorm.special")
        self.assertEqual(len(special), 1)
        self.assertEqual((special[0].data["from_id"], special[0].data["to_id"]), (self.b.client_id,) * 2)
        self.assertEqual(self.act(self.b, "rowstorm.special", round=game, kind="a", target=2, nonce="d" * 12)["message"],
                         "party_rate_limited")
        self.now += 1
        self.assertEqual(self.act(self.b, "rowstorm.special", round=game, kind="a", target=5, nonce="e" * 12)["message"],
                         "party_rowstorm_not_playing")

    def test_a_field_switch_is_answered_once_by_the_target(self) -> None:
        game = self.start(self.c, self.d)
        self.assertEqual(self.act(self.b, "rowstorm.special", round=game, kind="s", target=2, nonce="1" * 12)["message"],
                         "party_action_invalid")
        sent = self.act(self.b, "rowstorm.special", round=game, kind="s", target=2, field=FIELD, nonce="2" * 12)
        switch = self.events("rowstorm.switch")[-1]
        self.assertTrue(switch.visible_to(self.c.client_id))
        self.assertFalse(switch.visible_to(self.d.client_id))
        self.assertNotIn("field", self.events("rowstorm.special")[-1].data)
        self.assertEqual(self.act(self.d, "rowstorm.special", round=game, kind="s", target=2, field=FIELD,
                                  nonce="3" * 12)["message"], "party_rowstorm_switch_busy")
        self.assertFalse(self.act(self.d, "rowstorm.switch_back", round=game, id=sent["id"], field=FIELD)["ok"])
        self.assertTrue(self.act(self.c, "rowstorm.switch_back", round=game, id=sent["id"], field=FIELD)["ok"])
        self.assertFalse(self.act(self.c, "rowstorm.switch_back", round=game, id=sent["id"], field=FIELD)["ok"])
        self.assertTrue(self.events("rowstorm.switch_back")[-1].visible_to(self.b.client_id))

    def test_a_switch_is_cancelled_when_the_target_drops_out(self) -> None:
        game = self.start(self.c, self.d)
        self.act(self.b, "rowstorm.special", round=game, kind="s", target=2, field=FIELD, nonce="1" * 12)
        self.act(self.c, "rowstorm.topout", round=game, score=1)
        self.assertTrue(self.events("rowstorm.switch_cancel")[-1].visible_to(self.b.client_id))

    def test_a_short_disconnect_is_forgiven(self) -> None:
        self.start(self.c, self.d)
        for client in (self.c, self.d):
            self.service.stream_opened(client)
        self.service.stream_closed(self.c)
        self.service.stream_closed(self.d)
        self.service.stream_opened(self.c)
        for expire in self.timers:
            expire()
        alive = {p["client_id"]: p["alive"] for p in self.round()["players"]}
        self.assertEqual((alive[self.c.client_id], alive[self.d.client_id]), (True, False))

    def test_nobody_drops_out_of_a_paused_round(self) -> None:
        game = self.start(self.c)
        self.service.stream_opened(self.c)
        self.act(self.b, "rowstorm.pause", round=game, paused=True)
        self.service.stream_closed(self.c)
        for _wait in range(3):
            self.now += 10
            pending, self.timers[:] = list(self.timers), []
            self.assertEqual(len(pending), 1, "asked again after the next grace time")
            pending[0]()
            self.assertEqual(self.round()["status"], "running")
        self.act(self.b, "rowstorm.pause", round=game, paused=False)
        self.now += 10
        pending, self.timers[:] = list(self.timers), []
        pending[0]()
        self.assertEqual(self.round()["status"], "finished", "still gone once the round runs again")
        self.assertEqual(self.timers, [])

    def test_running_games_show_in_the_lobby(self) -> None:
        for client in (self.b, self.c, self.d):
            self.service.stream_opened(client)
        self.act(self.d, "activity.set", game_id="", title="", hidden=True)
        game = self.start(self.c, self.d)
        self.assertEqual(self.lobby_entry(self.b)["title"], "Rowstorm")
        self.assertTrue(self.lobby_entry(self.b)["minigame"])
        self.assertEqual(self.lobby_entry(self.d), {}, "sharing is switched off")
        self.act(self.b, "rowstorm.topout", round=game)
        self.assertEqual(self.lobby_entry(self.b), {})
        self.act(self.c, "rowstorm.topout", round=game)
        self.assertEqual(self.lobby_entry(self.c), {})
        self.act(self.b, "rowstorm.practice", active=True)
        self.assertEqual(self.lobby_entry(self.b)["title"], "Rowstorm")
        self.act(self.b, "rowstorm.practice", active=False)
        self.assertEqual(self.lobby_entry(self.b), {})

    def test_a_minigame_hides_the_other_game_only_while_it_runs(self) -> None:
        self.service.stream_opened(self.b)
        self.act(self.b, "activity.set", game_id="ut99", title="Unreal")
        self.act(self.b, "rowstorm.practice", active=True)
        self.assertEqual(self.lobby_entry(self.b)["title"], "Rowstorm")
        self.act(self.b, "rowstorm.practice", active=False)
        self.assertEqual(self.lobby_entry(self.b)["title"], "Unreal")

    def test_places_and_tournament_entry(self) -> None:
        tid = self.act(_server(), "tournament.create", title="Cup", game="Rowstorm", format="single")["id"]
        for client in (self.b, self.c):
            self.act(client, "tournament.join", id=tid)
        self.act(_server(), "tournament.start", id=tid)
        game = self.start(self.c)
        self.act(self.b, "rowstorm.topout", round=game)
        self.assertEqual(self.act(self.b, "rowstorm.record", round=game)["message"], "party_manager_required")
        self.assertTrue(self.act(_server(), "rowstorm.record", round=game)["ok"])
        view = self.act(_server(), "tournament.state")["tournaments"][0]
        winner = next(e["id"] for e in view["entrants"] if e["name"] == self.c.nickname)
        self.assertEqual((view["status"], view["matches"][0]["winner"]), ("finished", winner))
        self.assertEqual(self.act(_server(), "rowstorm.record", round=game)["message"], "party_rowstorm_already_recorded")

    def test_without_a_waiting_match_nothing_is_recorded(self) -> None:
        game = self.start(self.c)
        self.act(self.b, "rowstorm.topout", round=game)
        self.assertEqual(self.act(_server(), "rowstorm.record", round=game)["message"], "party_rowstorm_no_match")


    # -- bots (LLNG-403) -------------------------------------------------------
    def bot_round(self, bots: int = 1, *others) -> str:
        self.act(self.b, "rowstorm.create")
        game = self.round()["id"]
        for client in others:
            self.act(client, "rowstorm.join", round=game)
        for _ in range(bots):
            self.assertTrue(self.act(self.b, "rowstorm.add_bot", round=game)["ok"])
        self.assertTrue(self.act(self.b, "rowstorm.start", round=game)["ok"])
        return game

    def run_bots(self, seconds: float) -> None:
        """Advance the clock in tick steps and fire the timers the engine asked for."""
        end = self.now + seconds
        while self.now < end and self.timers:
            self.now += 0.25
            pending, self.timers[:] = list(self.timers), []
            for callback in pending:
                callback()

    def test_bots_join_the_lobby_and_only_the_host_adds_them(self) -> None:
        self.act(self.b, "rowstorm.create")
        game = self.round()["id"]
        self.act(self.c, "rowstorm.join", round=game)
        self.assertEqual(self.act(self.c, "rowstorm.add_bot", round=game)["message"], "party_manager_required")
        for _ in range(8):
            self.assertTrue(self.act(self.b, "rowstorm.add_bot", round=game)["ok"])
        self.assertEqual(self.act(self.b, "rowstorm.add_bot", round=game)["message"], "party_rowstorm_full")
        players = self.round()["players"]
        self.assertEqual([player["slot"] for player in players], list(range(1, 11)))
        self.assertEqual(sum(player["bot"] for player in players), 8)
        self.assertEqual(len({player["name"] for player in players}), 10)
        self.assertTrue(self.act(self.b, "rowstorm.remove_bot", round=game, slot=3)["ok"])
        self.assertEqual(self.act(self.b, "rowstorm.remove_bot", round=game, slot=1)["message"], "party_action_invalid")
        self.assertEqual(len(self.round()["players"]), 9)

    def test_bots_alone_do_not_keep_a_lobby(self) -> None:
        self.act(self.b, "rowstorm.create")
        game = self.round()["id"]
        self.act(self.b, "rowstorm.add_bot", round=game)
        self.act(self.b, "rowstorm.leave", round=game)
        self.assertIsNone(self.round())

    def test_one_person_plays_against_a_bot_that_builds_its_field(self) -> None:
        game = self.bot_round()
        self.run_bots(20)
        bot = next(player for player in self.round()["players"] if player["bot"])
        self.assertGreater(bot["pieces"], 8)
        self.assertEqual(len(bot["field"]), 264)
        self.assertGreater(sum(cell != "0" for cell in bot["field"]), 3)
        fields = [event.data for event in self.events("rowstorm.field")]
        self.assertTrue(fields and all(item["client_id"].startswith("bot-") for item in fields))
        # The person tops out: the bot wins, the round ends and the ticks stop.
        self.act(self.b, "rowstorm.topout", round=game, score=7)
        view = self.round()
        self.assertEqual(view["status"], "finished")
        self.assertEqual({player["bot"]: player["place"] for player in view["players"]}, {True: 1, False: 2})
        self.run_bots(2)
        self.assertEqual(self.timers, [])

    def test_bots_do_not_play_on_without_people_and_wait_while_paused(self) -> None:
        game = self.bot_round(3)
        self.assertTrue(self.act(self.b, "rowstorm.pause", round=game, paused=True)["ok"])
        self.run_bots(10)
        self.assertEqual([player["pieces"] for player in self.round()["players"]], [0, 0, 0, 0])
        self.act(self.b, "rowstorm.pause", round=game, paused=False)
        self.run_bots(10)
        self.act(self.b, "rowstorm.topout", round=game)
        view = self.round()
        self.assertEqual(view["status"], "finished", "three bots would play on for a long time")
        bots = sorted((player for player in view["players"] if player["bot"]), key=lambda player: player["place"])
        self.assertEqual([player["place"] for player in bots], [1, 2, 3])
        self.assertEqual([player["score"] for player in bots], sorted((player["score"] for player in bots), reverse=True))

    def test_rows_and_specials_reach_a_bot_and_a_field_switch_answers_at_once(self) -> None:
        game = self.bot_round()
        bot = next(player for player in self.engine_round()["players"].values() if player["bot"])
        self.act(self.b, "rowstorm.lines", round=game, count=4, nonce="a" * 12)
        self.assertEqual(sum(cell != "0" for cell in bot["sim"].encode()), 4 * 11)
        self.now += 1
        self.assertTrue(self.act(self.b, "rowstorm.special", round=game, kind="n", target=bot["slot"], nonce="b" * 12)["ok"])
        self.assertEqual(bot["sim"].encode(), "0" * 264)
        self.now += 1
        bot["sim"].grid[-1] = "3"
        result = self.act(self.b, "rowstorm.special", round=game, kind="s", target=bot["slot"], nonce="c" * 12, field=FIELD)
        self.assertTrue(result["ok"])
        back = [event.data for event in self.events("rowstorm.switch_back")]
        self.assertEqual([(item["id"], item["field"]) for item in back], [(result["id"], "0" * 263 + "3")])
        self.assertEqual(bot["sim"].encode(), FIELD)
        self.assertEqual(self.engine_round()["switches"], {})

    def test_a_reset_keeps_the_bots_and_a_duel_with_a_bot_is_no_tournament_match(self) -> None:
        game = self.bot_round()
        self.run_bots(5)
        self.assertTrue(self.act(self.b, "rowstorm.reset", round=game)["ok"])
        view = self.round()
        self.assertEqual([(player["bot"], player["pieces"], player["field"]) for player in view["players"]],
                         [(False, 0, ""), (True, 0, "")])
        self.now += 5  # not run_bots: the timer list also holds the offline check of the person
        self.game._bot_tick(view["id"])
        self.assertGreater(next(player for player in self.round()["players"] if player["bot"])["pieces"], 0)
        self.act(self.b, "rowstorm.topout", round=view["id"])
        self.assertEqual(self.act(_server(), "rowstorm.record", round=view["id"])["message"], "party_rowstorm_no_match")


if __name__ == "__main__":
    unittest.main()
