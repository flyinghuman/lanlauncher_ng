"""After a round: an open lobby for the next one (LLNG-652), in every minigame."""

from __future__ import annotations

import random
import unittest

from src.core.party import gameflow
from src.core.party.arcfall import PartyArcfall
from src.core.party.bulwark import PartyBulwark
from src.core.party.cards import PartyCards
from src.core.party.colony import ColonyStore, PartyColony
from src.core.party.coop import GAMES as COOP_GAMES, CoopRoom
from src.core.party.events import PartyEventBus
from src.core.party.glowtrail import PartyGlowtrail
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.pulseball import PartyPulseball
from src.core.party.rowstorm import PartyRowstorm
from src.core.party.service import PartyService
from src.core.party.skidfire import PartySkidfire
from src.core.party.swarmwatch import PartySwarmwatch
from src.core.party.turfline import PartyTurfline

ADMIN_ID = "-".join(["AAAAAAA"] * 8)
CLIENTS = ["-".join([letter * 7] * 8) for letter in "BCD"]


def _server() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


def _no_loop(_target) -> None:
    return None


def _no_timer(_delay, _callback) -> None:
    return None


# game -> (factory, attribute that holds the round)
ENGINES = {
    "rowstorm": (lambda service: PartyRowstorm(service, later=_no_timer), "_round"),
    "glowtrail": (lambda service: PartyGlowtrail(service, start_loop=_no_loop), "_round"),
    "pulseball": (lambda service: PartyPulseball(service, start_loop=_no_loop), "_match"),
    "skidfire": (lambda service: PartySkidfire(service, start_loop=_no_loop), "_race"),
    "arcfall": (lambda service: PartyArcfall(service, later=_no_timer, rng=random.Random(1)), "_round"),
    "turfline": (lambda service: PartyTurfline(service, start_loop=_no_loop, rng=random.Random(1)), "_round"),
    "bulwark": (lambda service: PartyBulwark(service, start_loop=_no_loop), "_round"),
    "swarmwatch": (lambda service: PartySwarmwatch(service, start_loop=_no_loop), "_round"),
}


class NextRoundTests(unittest.TestCase):
    def setUp(self) -> None:
        registry = PartyClientRegistry(None, admin_identity=_server)
        for client_id in CLIENTS:
            registry.issue(client_id)
        self.registry = registry
        self.b, self.c, self.d = (registry.get(client_id) for client_id in CLIENTS)

    def engine(self, name: str):
        self.service = PartyService(self.registry, PartyEventBus(), admin_identity=_server, game_bus=PartyEventBus())
        factory, attribute = ENGINES[name]
        self.game = factory(self.service)
        return lambda: getattr(self.game, attribute)

    def act(self, client, action, /, **payload) -> dict:
        return self.service.perform(client, action, payload)

    def finished_duel(self, name: str):
        current = self.engine(name)
        self.assertTrue(self.act(self.b, f"{name}.create")["ok"])
        round_id = current()["id"]
        self.assertTrue(self.act(self.c, f"{name}.join", round=round_id)["ok"])
        current().update(status="finished")
        return current, round_id

    def test_people_leave_and_join_before_the_next_round(self) -> None:
        for name in ENGINES:
            with self.subTest(name):
                current, round_id = self.finished_duel(name)
                players = current()["players"]
                if "wins" in players[self.c.client_id]:
                    players[self.c.client_id]["wins"] = 3
                self.assertTrue(self.act(self.d, f"{name}.join", round=round_id)["ok"])
                # The host goes; somebody else can start the next round.
                self.assertTrue(self.act(self.b, f"{name}.leave", round=round_id)["ok"])
                self.assertEqual(current()["creator_id"], self.c.client_id)
                self.assertTrue(self.act(self.c, f"{name}.rematch" if name != "rowstorm" else "rowstorm.reset", round=current()["id"])["ok"])
                self.assertEqual(set(current()["players"]), {self.c.client_id, self.d.client_id})
                if "wins" in current()["players"][self.c.client_id] and name not in ("rowstorm",):
                    self.assertEqual(current()["players"][self.c.client_id]["wins"], 3)

    def test_the_result_of_the_duel_stays_when_the_players_change(self) -> None:
        for name in ("rowstorm", "glowtrail", "pulseball", "skidfire", "arcfall", "turfline"):
            with self.subTest(name):
                current, round_id = self.finished_duel(name)
                self.assertTrue(self.act(self.d, f"{name}.join", round=round_id)["ok"])
                last = gameflow.result_players(current())
                self.assertEqual(set(last), {self.b.client_id, self.c.client_id})
                view = self.act(self.b, f"{name}.state")["round"]
                self.assertTrue(view["duel"])

    def test_who_lost_the_connection_gives_up_the_seat_at_the_next_round(self) -> None:
        game = {"creator_id": "a", "players": {"a": {"bot": False}, "b": {"bot": False}}}
        gameflow.mark_gone(game, "a", "offline")
        self.assertEqual(game["creator_id"], "b")
        kept = gameflow.staying(game, lambda _key: False)
        self.assertEqual(set(game["players"]), {"a", "b"})  # nothing changes before the round starts
        gameflow.seat(game, kept)
        self.assertEqual(set(game["players"]), {"b"})

    def test_a_refused_reset_keeps_the_running_game_whole(self) -> None:
        for name in ("glowtrail", "pulseball", "skidfire", "arcfall", "turfline"):
            with self.subTest(name):
                current = self.engine(name)
                self.act(self.b, f"{name}.create")
                round_id = current()["id"]
                self.act(self.c, f"{name}.join", round=round_id)
                self.assertTrue(self.act(self.b, f"{name}.start", round=round_id)["ok"])
                self.game._offline(self.c.client_id)
                result = self.act(self.b, f"{name}.reset", round=round_id)
                self.assertEqual(result["message"], f"party_{name}_too_few")
                self.assertEqual(set(current()["players"]), {self.b.client_id, self.c.client_id})
                self.assertTrue(self.act(self.b, f"{name}.state")["ok"])

    def test_after_a_played_and_stopped_round_a_newcomer_sees_it_and_joins(self) -> None:
        for name in ("glowtrail", "pulseball", "skidfire", "arcfall", "turfline"):
            with self.subTest(name):
                current = self.engine(name)
                self.act(self.b, f"{name}.create")
                round_id = current()["id"]
                if name != "pulseball":
                    self.act(self.c, f"{name}.join", round=round_id)
                else:
                    self.act(self.b, f"{name}.add_bot", round=round_id)
                self.assertTrue(self.act(self.b, f"{name}.start", round=round_id)["ok"])
                self.assertTrue(self.act(self.b, f"{name}.stop", round=round_id)["ok"])
                if name == "pulseball":
                    self.act(self.b, f"{name}.remove_bot", round=round_id, slot=2)
                    for key in [key for key in current()["players"] if key.startswith("bot-")]:
                        del current()["players"][key]
                self.assertTrue(self.act(self.d, f"{name}.join", round=round_id)["ok"])
                view = self.act(self.d, f"{name}.state")["round"]
                self.assertEqual(view["status"], "finished")
                self.assertIn(self.d.nickname, [player["name"] for player in view["players"]])
                self.assertTrue(self.act(self.b, f"{name}.rematch", round=round_id)["ok"])
                self.assertTrue(self.act(self.d, f"{name}.state")["ok"])

    def test_colony_and_metro_link_take_people_between_games(self) -> None:
        self.service = PartyService(self.registry, PartyEventBus(), admin_identity=_server, game_bus=PartyEventBus())
        colony = PartyColony(self.service, start_loop=_no_loop, store=ColonyStore())
        self.act(self.b, "colony.create")
        round_id = colony._round["id"]
        self.assertTrue(self.act(self.b, "colony.start", round=round_id)["ok"])
        self.assertTrue(self.act(self.b, "colony.stop", round=round_id)["ok"])
        self.assertTrue(self.act(self.c, "colony.join", round=round_id)["ok"])
        self.assertTrue(self.act(self.b, "colony.leave", round=round_id)["ok"])
        self.assertTrue(self.act(self.c, "colony.start", round=round_id)["ok"])
        self.assertEqual((colony._round["status"], colony._round["stopped"]), ("running", False))
        self.assertTrue(self.act(self.c, "colony.stop", round=round_id)["ok"])
        self.assertTrue(self.act(self.c, "colony.leave", round=round_id)["ok"])
        self.assertIsNone(colony._round)

        metro = CoopRoom(self.service, lambda *_args: None, COOP_GAMES["metrolink"])
        self.act(self.b, "metrolink.create")
        round_id = metro.game["id"]
        metro.finish()
        self.assertTrue(self.act(self.c, "metrolink.join", round=round_id)["ok"])
        self.assertTrue(self.act(self.b, "metrolink.leave", round=round_id)["ok"])
        self.assertTrue(self.act(self.c, "metrolink.rematch", round=round_id)["ok"])
        self.assertEqual(set(metro.members), {self.c.client_id})
        metro.game["status"] = "finished"

    def test_cards_go_back_to_the_lobby_when_the_seats_change(self) -> None:
        self.service = PartyService(self.registry, PartyEventBus(), admin_identity=_server, game_bus=PartyEventBus())
        self.game = PartyCards(self.service, later=_no_timer)
        self.assertTrue(self.act(self.b, "cards.create", game="maumau")["ok"])
        table = self.game._tables["maumau"]
        key = {"game": "maumau", "table": table["id"]}
        self.assertTrue(self.act(self.c, "cards.join", **key)["ok"])
        self.assertTrue(self.act(self.b, "cards.start", **key)["ok"])
        table.update(status="finished")
        table["scores"][self.c.client_id] = 7
        self.assertTrue(self.act(self.d, "cards.join", **key)["ok"])
        self.assertEqual((table["status"], table["engine"], len(table["seats"])), ("lobby", None, 3))
        self.assertEqual(table["scores"][self.c.client_id], 7)
        self.assertTrue(self.act(self.b, "cards.start", **key)["ok"])
        table.update(status="finished")
        self.assertTrue(self.act(self.c, "cards.leave", **key)["ok"])
        self.assertEqual((table["status"], [seat["name"] for seat in table["seats"]]), ("lobby", [self.b.nickname, self.d.nickname]))


if __name__ == "__main__":
    unittest.main()
