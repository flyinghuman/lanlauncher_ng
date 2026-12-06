"""Card tables and Mau-Mau rules (LLNG-383)."""

from __future__ import annotations

import random
import unittest

from src.core.party import maumau as M
from src.core.party.activity import PartyActivity
from src.core.party.cards import BOT_DELAY_SECONDS, PartyCards
from src.core.party.events import PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.service import PartyService

ADMIN_ID = "-".join(["AAAAAAA"] * 8)
CLIENTS = ["-".join([letter * 7] * 8) for letter in "BCDE"]


def _server() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


def game_with(hands: list[list[str]], top: str, stock: list[str] | None = None, turn: int = 0) -> M.MauMau:
    """A deal with fixed cards; the stock is drawn from its end."""
    game = M.MauMau(len(hands), random.Random(1))
    game.hands = [sorted(hand, key=M._sort_key) for hand in hands]
    game.pile = [top]
    game.stock = list(stock or [])
    game.wish, game.pending, game.drawn, game.turn = "", 0, "", turn
    return game


class MauMauRuleTests(unittest.TestCase):
    def test_deal(self) -> None:
        game = M.MauMau(4, random.Random(3), dealer=2)
        self.assertEqual([len(hand) for hand in game.hands], [5, 5, 5, 5])
        self.assertEqual(len(game.stock) + 1 + 20, 32)
        self.assertEqual(len(set(sum(game.hands, []) + game.stock + game.pile)), 32)
        with self.assertRaises(ValueError):
            M.MauMau(6, random.Random(1))

    def test_follow_suit_or_rank(self) -> None:
        game = game_with([["H9", "S8", "CA", "DQ"], ["C7"]], "HK")
        self.assertEqual(game.playable(0), ["H9"])  # by suit; there is no king to match the rank
        game = game_with([["H9", "SK", "CA"], ["C7"]], "HK")
        self.assertEqual(sorted(game.playable(0)), ["H9", "SK"])
        self.assertEqual(game.playable(1), [], "only the player on turn may play")
        with self.assertRaises(ValueError):
            game.apply(0, {"type": "play", "card": "CA"})
        with self.assertRaises(ValueError):
            game.apply(1, {"type": "draw"})

    def test_seven_stacks_and_draws(self) -> None:
        game = game_with([["H7", "C9", "SA"], ["S7", "DK"], ["DQ", "D8"]], "HK", stock=["C8", "CT", "CK", "CQ", "HA", "HT"])
        game.apply(0, {"type": "play", "card": "H7"})
        self.assertEqual(game.pending, 2)
        self.assertEqual(game.playable(1), ["S7"])
        game.apply(1, {"type": "play", "card": "S7", "mau": True})
        self.assertEqual(game.pending, 4)
        self.assertEqual(game.playable(2), [])
        game.apply(2, {"type": "draw"})
        self.assertEqual(len(game.hands[2]), 6)
        self.assertEqual((game.pending, game.turn), (0, 0))

    def test_eight_skips_and_jack_wishes(self) -> None:
        game = game_with([["H8", "C9", "SA"], ["HQ", "DK"], ["HJ", "D8", "CK"]], "HK")
        game.apply(0, {"type": "play", "card": "H8"})
        self.assertEqual(game.turn, 2)
        with self.assertRaises(ValueError) as caught:
            game.apply(2, {"type": "play", "card": "HJ"})
        self.assertEqual(str(caught.exception), "party_cards_wish_missing")
        game.apply(2, {"type": "play", "card": "HJ", "wish": "C"})
        self.assertEqual(game.wish, "C")
        self.assertEqual(game.playable(0), ["C9"])
        game.apply(0, {"type": "play", "card": "C9"})
        self.assertEqual(game.wish, "")
        no_jack_on_jack = game_with([["SJ", "D9"], ["D7"]], "HJ")
        self.assertEqual(no_jack_on_jack.playable(0), [], "no jack on a jack, and D9 matches neither suit nor rank")

    def test_draw_then_play_only_that_card_or_pass(self) -> None:
        game = game_with([["C9", "SA"], ["D7"]], "HK", stock=["DQ", "HQ"])
        game.apply(0, {"type": "draw"})  # draws HQ (the end of the stock), which fits
        self.assertEqual(game.drawn, "HQ")
        self.assertEqual(game.playable(0), ["HQ"])
        game.apply(0, {"type": "pass"})
        self.assertEqual(game.turn, 1)
        game = game_with([["C9", "SA"], ["D7"]], "HK", stock=["DQ"])
        game.apply(0, {"type": "draw"})  # DQ does not fit: the turn passes at once
        self.assertEqual((game.turn, game.drawn), (1, ""))

    def test_forgetting_mau_costs_two_cards_and_last_card_wins(self) -> None:
        game = game_with([["H9", "HA"], ["D7", "D8"]], "HK", stock=["C7", "C8", "C9", "CT"])
        game.apply(0, {"type": "play", "card": "H9"})
        self.assertEqual(len(game.hands[0]), 3)
        game = game_with([["H9", "HA"], ["D7", "D8"]], "HK")
        game.apply(0, {"type": "play", "card": "H9", "mau": True})
        game.apply(1, {"type": "draw"})  # the pile is reshuffled: draws HK, which fits
        self.assertEqual(game.drawn, "HK")
        game.apply(1, {"type": "pass"})
        game.apply(0, {"type": "play", "card": "HA"})
        self.assertEqual(game.winner, 0)
        self.assertEqual(game.result(), [0, 7 + 8 + 4])
        self.assertIsNone(game.current())

    def test_bots_finish_a_deal(self) -> None:
        for seed in range(25):
            game = M.MauMau(4, random.Random(seed))
            for _ in range(2000):
                if game.finished:
                    break
                game.apply(game.turn, game.bot_move(game.turn))
            self.assertTrue(game.finished, seed)


class CardTableTests(unittest.TestCase):
    def setUp(self) -> None:
        self.timers: list = []
        registry = PartyClientRegistry(None, admin_identity=_server)
        for client_id in CLIENTS:
            registry.issue(client_id)
        self.bus = PartyEventBus()
        self.service = PartyService(registry, self.bus, admin_identity=_server)
        self.activity = PartyActivity(self.service)
        self.cards = PartyCards(self.service, playing=self.activity.set_minigame, rng=random.Random(5),
                                later=lambda delay, callback: self.timers.append((delay, callback)))
        self.b, self.c, self.d = (registry.get(client_id) for client_id in CLIENTS[:3])

    def act(self, client, action, /, **payload) -> dict:
        return self.service.perform(client, action, payload)

    def table(self, client=None) -> dict:
        return self.act(client or self.b, "cards.state", game="maumau")["table"]

    def run_bots(self, limit: int = 500) -> None:
        for _ in range(limit):
            if not self.timers:
                return
            _delay, callback = self.timers.pop(0)
            callback()

    def test_pause_stop_and_reset(self) -> None:
        self.act(self.b, "cards.create", game="maumau")
        tid = self.table()["id"]
        self.act(self.c, "cards.join", game="maumau", table=tid)
        self.act(self.b, "cards.add_bot", game="maumau", table=tid)
        self.assertEqual(self.act(self.b, "cards.pause", game="maumau", table=tid, paused=True)["message"], "party_cards_table_gone")
        self.act(self.b, "cards.start", game="maumau", table=tid)
        self.assertEqual(self.act(self.d, "cards.pause", game="maumau", table=tid, paused=True)["message"], "party_cards_not_seated")
        self.assertTrue(self.act(self.c, "cards.pause", game="maumau", table=tid, paused=True)["ok"])
        view = self.table()
        self.assertEqual((view["paused"], view["paused_by"], view["resume_ms"]), (True, self.c.nickname, 0))
        engine = self.cards._tables["maumau"]["engine"]
        self.assertEqual(self.act(self.b, "cards.move", game="maumau", table=tid, move={"type": "draw"})["message"],
                         "party_cards_paused")
        self.timers.clear()
        engine.turn = 2  # the bot's turn
        self.cards._changed("maumau")
        self.assertEqual(self.timers, [], "bots wait during a pause")
        self.assertTrue(self.act(self.b, "cards.pause", game="maumau", table=tid, paused=False)["ok"])
        self.assertEqual(len(self.timers), 1, "and carry on after it")

        self.assertEqual(self.act(self.c, "cards.stop", game="maumau", table=tid)["message"], "party_manager_required")
        self.assertTrue(self.act(self.b, "cards.stop", game="maumau", table=tid)["ok"])
        view = self.table()
        self.assertEqual((view["status"], view["stopped"], view["history"]), ("finished", True, []))
        self.assertEqual([seat["score"] for seat in view["seats"]], [0, 0, 0], "a stopped deal scores nothing")
        self.run_bots()
        self.assertEqual(self.table()["status"], "finished", "a late bot timer does not play on")
        self.assertTrue(self.act(self.b, "cards.next", game="maumau", table=tid)["ok"])
        self.assertEqual((self.table()["deal"], self.table()["stopped"]), (2, False))

        table = self.cards._tables["maumau"]
        table["scores"][self.b.client_id] = 7
        table["history"].append({"deal": 1, "deltas": [7, 0, 0]})
        self.assertEqual(self.act(self.c, "cards.reset", game="maumau", table=tid)["message"], "party_manager_required")
        self.assertTrue(self.act(self.b, "cards.reset", game="maumau", table=tid)["ok"])
        view = self.table()
        self.assertEqual((view["status"], view["deal"], view["dealer"], view["history"]), ("playing", 1, 0, []))
        self.assertEqual([seat["score"] for seat in view["seats"]], [0, 0, 0])

    def test_lobby_seats_bots_and_start(self) -> None:
        self.assertEqual(self.act(self.b, "cards.create", game="poker")["message"], "party_cards_game_unknown")
        self.assertTrue(self.act(self.b, "cards.create", game="maumau")["ok"])
        self.assertEqual(self.act(self.c, "cards.create", game="maumau")["message"], "party_cards_busy")
        tid = self.table()["id"]
        self.assertEqual(self.act(self.b, "cards.start", game="maumau", table=tid)["message"], "party_cards_seats_invalid")
        self.assertTrue(self.act(self.c, "cards.join", game="maumau", table=tid)["ok"])
        self.assertEqual(self.act(self.c, "cards.add_bot", game="maumau", table=tid)["message"], "party_manager_required")
        self.assertTrue(self.act(self.b, "cards.add_bot", game="maumau", table=tid)["ok"])
        self.assertTrue(self.act(self.b, "cards.remove_bot", game="maumau", table=tid, seat=2)["ok"])
        self.act(self.b, "cards.add_bot", game="maumau", table=tid)
        self.assertTrue(self.act(self.b, "cards.start", game="maumau", table=tid)["ok"])
        view = self.table()
        self.assertEqual(view["status"], "playing")
        self.assertEqual(len(view["mine"]["hand"]), 5)
        self.assertEqual(view["public"]["counts"], [5, 5, 5])
        self.assertTrue(view["lower_wins"])

    def test_hands_stay_private(self) -> None:
        self.act(self.b, "cards.create", game="maumau")
        tid = self.table()["id"]
        self.act(self.c, "cards.join", game="maumau", table=tid)
        self.act(self.b, "cards.start", game="maumau", table=tid)
        mine, theirs = self.table(self.b)["mine"]["hand"], self.table(self.c)["mine"]["hand"]
        self.assertFalse(set(mine) & set(theirs))
        self.assertIsNone(self.table(self.d)["mine"], "spectators see no hand")
        self.assertIsNone(self.table(self.d)["public"]["hands"])
        for event in self.bus.wait(0, 0):
            if event.type == "cards.changed":
                self.assertEqual(set(event.data), {"game", "table", "version"})

    def test_bots_play_until_the_deal_ends_and_scores_add_up(self) -> None:
        self.act(self.b, "cards.create", game="maumau")
        tid = self.table()["id"]
        for _ in range(3):
            self.act(self.b, "cards.add_bot", game="maumau", table=tid)
        self.act(self.b, "cards.start", game="maumau", table=tid)
        for _ in range(400):
            view = self.table()
            if view["status"] == "finished":
                break
            if view["public"]["turn"] == view["my_seat"]:
                move = self.cards._tables["maumau"]["engine"].bot_move(view["my_seat"])
                self.assertTrue(self.act(self.b, "cards.move", game="maumau", table=tid, move=move)["ok"], move)
            else:
                self.assertTrue(self.timers, "a bot turn is scheduled")
                self.assertEqual(self.timers[0][0], BOT_DELAY_SECONDS)
                self.run_bots(1)
        view = self.table()
        self.assertEqual(view["status"], "finished")
        self.assertIsNotNone(view["public"]["hands"], "hands are shown after the deal")
        self.assertEqual(len(view["history"]), 1)
        self.assertEqual(sorted(seat["score"] for seat in view["seats"])[0], 0)
        self.assertTrue(self.act(self.b, "cards.next", game="maumau", table=tid)["ok"])
        self.assertEqual(self.table()["deal"], 2)
        self.assertEqual(self.table()["dealer"], 1)

    def test_wrong_turn_and_bad_moves_are_refused(self) -> None:
        self.act(self.b, "cards.create", game="maumau")
        tid = self.table()["id"]
        self.act(self.c, "cards.join", game="maumau", table=tid)
        self.act(self.b, "cards.start", game="maumau", table=tid)
        view = self.table()
        waiting = self.c if view["public"]["turn"] == 0 else self.b
        self.assertEqual(self.act(waiting, "cards.move", game="maumau", table=tid, move={"type": "draw"})["message"],
                         "party_cards_not_your_turn")
        self.assertEqual(self.act(self.d, "cards.move", game="maumau", table=tid, move={"type": "draw"})["message"],
                         "party_cards_not_seated")
        self.assertEqual(self.act(self.b, "cards.move", game="maumau", table=tid, move="x")["message"],
                         "party_cards_move_invalid")

    def test_leaving_mid_game_hands_seat_to_a_bot(self) -> None:
        self.act(self.b, "cards.create", game="maumau")
        tid = self.table()["id"]
        self.act(self.c, "cards.join", game="maumau", table=tid)
        self.act(self.b, "cards.start", game="maumau", table=tid)
        self.assertTrue(self.act(self.c, "cards.leave", game="maumau", table=tid)["ok"])
        seat = self.table()["seats"][1]
        self.assertTrue(seat["bot"])
        self.assertIn("(Bot)", seat["name"])
        self.act(self.b, "cards.leave", game="maumau", table=tid)
        self.assertIsNone(self.table(), "a table without people closes")

    def test_offline_player_is_replaced_after_grace(self) -> None:
        self.act(self.b, "cards.create", game="maumau")
        tid = self.table()["id"]
        self.act(self.c, "cards.join", game="maumau", table=tid)
        self.act(self.b, "cards.start", game="maumau", table=tid)
        self.timers.clear()
        self.cards._offline(CLIENTS[1])
        delay, callback = self.timers.pop()
        self.assertEqual(delay, 30.0)
        callback()
        self.assertTrue(self.table()["seats"][1]["bot"])


if __name__ == "__main__":
    unittest.main()
