"""Rommé rules, bots and the table."""

from __future__ import annotations

import random
import unittest

from src.core.party import romme as R
from src.core.party.cards import PartyCards
from src.core.party.events import PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.service import PartyService

ADMIN_ID = "-".join(["AAAAAAA"] * 8)


def table_with(hands: list[list[str]], *, top: str = "C21", stock: list[str] | None = None,
               opened: bool = False, phase: str = "play") -> R.Romme:
    """A deal with fixed cards; the stock is drawn from its end."""
    game = R.Romme(len(hands), random.Random(1))
    game.hands = [sorted(hand, key=R._sort_key) for hand in hands]
    game.pile, game.stock = [top], list(stock or [])
    game.opened = [opened] * len(hands)
    game._begin(0)
    game.phase = phase
    return game


def total_cards(game: R.Romme) -> list[str]:
    return sum(game.hands, []) + game.stock + game.pile + [card for meld in game.melds for card in meld["cards"]]


class MeldTests(unittest.TestCase):
    def test_sets_and_runs(self) -> None:
        for cards, points in (
            (["H70", "S70", "C70"], 21), (["HK0", "SK0", "CK0", "DK0"], 40), (["HA0", "SA0", "XX0"], 33),
            (["H40", "H50", "H60"], 15), (["HA0", "H20", "H30"], 6), (["HQ0", "HK0", "HA0"], 31),
            (["H50", "XX0", "H70"], 18), (["H50", "H60", "XX0"], 18), (["HK0", "HA0", "XX0"], 31),
        ):
            with self.subTest(cards):
                self.assertEqual(R.classify(cards)["points"], points)
        for cards in (
            ["H70", "H71", "S70"], ["HK0", "HA0", "H20"], ["H40", "H50", "S60"], ["H70", "XX0", "XX1"],
            ["H70", "S70"], ["H70", "S70", "C70", "D70", "XX0"], ["H40", "H41", "H50"],
            ["H50", "H80", "XX0", "XX1"],
        ):
            with self.subTest(cards):
                self.assertIsNone(R.classify(cards))
        self.assertEqual(R.classify(["H70", "XX0", "H50"])["faces"], ["H5", "H6", "H7"])

    def test_first_meld_counts_several_groups(self) -> None:
        hand = ["H70", "S70", "C70", "H80", "H90", "HT0", "D20"]
        game = table_with([hand, ["D30"]])
        with self.assertRaisesRegex(ValueError, "party_romme_first_meld"):
            game.apply(0, {"type": "meld", "melds": [["H70", "S70", "C70"]]})
        with self.assertRaisesRegex(ValueError, "party_romme_meld_first"):
            game.apply(0, {"type": "layoff", "card": "D20", "meld": 0})
        with self.assertRaisesRegex(ValueError, "party_cards_move_invalid"):
            game.apply(0, {"type": "meld", "melds": [["H70", "S70", "C70"], ["H70", "H80", "H90"]]})
        game.apply(0, {"type": "meld", "melds": [["H70", "S70", "C70"], ["H80", "H90", "HT0"]]})
        self.assertEqual((game.hands[0], game.opened[0], len(game.melds)), (["D20"], True, 2))
        game.apply(0, {"type": "discard", "card": "D20"})
        self.assertEqual((game.winner, game.hand_win), (0, True))
        self.assertEqual(game.result(), [0, 6], "a Hand-Rommé doubles the others")

    def test_the_first_meld_needs_30_points_without_jokers(self) -> None:
        game = table_with([["HK0", "SK0", "XX0", "CK0", "H20"], ["D30"]])
        with self.assertRaisesRegex(ValueError, "party_romme_first_joker"):
            game.apply(0, {"type": "meld", "melds": [["HK0", "SK0", "XX0"]]})
        self.assertNotIn("XX0", sum(game.bot_move(0).get("melds", []), []))
        game.apply(0, {"type": "meld", "melds": [["HK0", "SK0", "CK0"]]})
        self.assertTrue(game.opened[0])
        short = table_with([["H80", "H90", "H70", "D20"], ["D30"]])
        with self.assertRaisesRegex(ValueError, "party_romme_first_meld"):
            short.apply(0, {"type": "meld", "melds": [["H70", "H80", "H90"]]})

    def test_knocking_brings_the_discard_and_two_stock_cards(self) -> None:
        hands = [["C20", "C30"], ["D30", "D40"], ["S20", "S30"]]
        stock = ["S90", "S80", "S70", "S60", "S50"]
        game = table_with(hands, top="HK0", stock=stock, phase="draw")
        with self.assertRaisesRegex(ValueError, "party_romme_no_knock"):
            game.apply(0, {"type": "knock"})  # on turn
        game.apply(2, {"type": "knock"})
        with self.assertRaisesRegex(ValueError, "party_romme_no_knock"):
            game.apply(1, {"type": "knock"})  # whoever knocked first keeps the claim
        self.assertEqual(game.knocker, 2)
        self.assertFalse(game.private_view(1)["can_knock"])
        game.apply(0, {"type": "draw"})
        self.assertEqual((len(game.hands[2]), len(game.hands[0]), game.pile, game.turn), (5, 3, [], 0))
        self.assertIn("HK0", game.hands[2])
        game.apply(0, {"type": "discard", "card": "C20"})
        self.assertFalse(game.private_view(0)["can_knock"], "not for the own discard")
        self.assertFalse(game.private_view(1)["can_knock"], "the stock is nearly used up")

    def test_taking_the_discard_beats_a_knock_and_a_late_knock_counts(self) -> None:
        hands = [["C20", "C30"], ["D30", "D40"], ["S20", "S30"]]
        stock = ["S90", "S80", "S70", "S60", "S50"]
        game = table_with(hands, top="HK0", stock=list(stock), phase="draw")
        game.apply(2, {"type": "knock"})
        game.apply(0, {"type": "draw", "from": "discard"})
        self.assertEqual((game.knocker, len(game.hands[2])), (None, 2))
        with self.assertRaisesRegex(ValueError, "party_romme_no_knock"):
            game.apply(2, {"type": "knock"})  # the card below is not up for grabs
        game = table_with(hands, top="HK0", stock=list(stock), phase="draw")
        game.apply(0, {"type": "draw"})
        game.apply(2, {"type": "knock"})  # after the player on turn passed it up
        self.assertEqual((len(game.hands[2]), game.pile), (5, []))

    def test_layoff_and_joker_swap(self) -> None:
        game = table_with([["H80", "H40", "H60", "C20"], ["D30"]], opened=True)
        game.melds = [{**R.classify(["H50", "XX0", "H70"]), "owner": 1}]
        game.apply(0, {"type": "layoff", "card": "H80", "meld": 0})
        self.assertEqual(game.melds[0]["faces"], ["H5", "H6", "H7", "H8"])
        game.apply(0, {"type": "swap", "card": "H60", "meld": 0})
        self.assertIn("XX0", game.hands[0])
        self.assertEqual(game.melds[0]["cards"], ["H50", "H60", "H70", "H80"])
        with self.assertRaisesRegex(ValueError, "party_romme_no_meld"):
            game.apply(0, {"type": "layoff", "card": "C20", "meld": 0})
        game.apply(0, {"type": "layoff", "card": "XX0", "meld": 0})
        game.apply(0, {"type": "layoff", "card": "H40", "meld": 0})
        self.assertEqual(game.hands[0], ["C20"])

    def test_turn_order_and_discard_rules(self) -> None:
        game = table_with([["C20"], ["D30", "D40"]], top="HK0", stock=["S90", "S80"], phase="draw")
        with self.assertRaisesRegex(ValueError, "party_romme_draw_first"):
            game.apply(0, {"type": "discard", "card": "C20"})
        with self.assertRaisesRegex(ValueError, "party_cards_move_invalid"):
            game.apply(0, {"type": "draw", "from": "discard"})  # one card left
        game.apply(0, {"type": "draw"})
        game.apply(0, {"type": "discard", "card": "C20"})
        game.apply(1, {"type": "draw", "from": "discard"})  # before the first meld, too
        with self.assertRaisesRegex(ValueError, "party_romme_same_card"):
            game.apply(1, {"type": "discard", "card": "C20"})
        game.apply(1, {"type": "discard", "card": "D30"})
        self.assertEqual((game.turn, game.phase, game.pile[-1]), (0, "draw", "D30"))

    def test_the_last_card_is_discarded_and_jokers_stay(self) -> None:
        game = table_with([["H40", "H50", "H60"], ["D30"]], opened=True)
        with self.assertRaisesRegex(ValueError, "party_romme_keep_one"):
            game.apply(0, {"type": "meld", "melds": [["H40", "H50", "H60"]]})
        self.assertEqual(game.bot_move(0)["type"], "discard")
        game = table_with([["XX0", "C20"], ["D30"]], opened=True)
        with self.assertRaisesRegex(ValueError, "party_romme_joker_discard"):
            game.apply(0, {"type": "discard", "card": "XX0"})
        game.melds = [{**R.classify(["S70", "H70", "XX1"]), "owner": 1}]
        self.assertIsNone(game.swappable(game.melds[0], "C70"), "the set is not complete yet")
        game.melds = [{**R.classify(["S70", "H70", "D70", "XX1"]), "owner": 1}]
        self.assertEqual(game.swappable(game.melds[0], "C70"), 3)

    def test_the_stock_is_reshuffled_and_the_deal_ends_without_end(self) -> None:
        game = table_with([["C20"], ["D30"]], phase="draw")
        game.pile = ["S40", "S50", "S60"]
        game.apply(0, {"type": "draw"})
        self.assertEqual((game.pile, len(game.stock)), (["S60"], 1))
        game.reshuffles, game.stock, game.pile = R.MAX_RESHUFFLES, [], ["S60", "S70"]
        game.apply(0, {"type": "discard", "card": "C20"})
        game.apply(1, {"type": "draw"})
        self.assertTrue(game.blocked and game.finished)
        self.assertIsNone(game.current())

    def test_the_public_view_shows_no_hand_and_no_drawn_card(self) -> None:
        game = R.Romme(3, random.Random(2))
        game.apply(game.turn, {"type": "draw"})
        view = game.public_view()
        self.assertIsNone(view["hands"])
        self.assertEqual([entry for entry in view["log"] if entry["action"] == "draw"], [{"seat": 1, "action": "draw"}])
        self.assertEqual(game.private_view(0)["drawn"], "")

    def test_bots_finish_every_deal_and_keep_all_cards(self) -> None:
        for players in range(R.MIN_PLAYERS, R.MAX_PLAYERS + 1):
            for seed in range(40):
                with self.subTest(players=players, seed=seed):
                    game = R.Romme(players, random.Random(seed), seed % players)
                    for _ in range(1000):
                        if game.finished:
                            break
                        game.apply(game.turn, game.bot_move(game.turn))
                    self.assertTrue(game.finished)
                    self.assertEqual(sorted(total_cards(game)), sorted(R.deck()))


class TableTests(unittest.TestCase):
    def setUp(self) -> None:
        host = PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)
        registry = PartyClientRegistry(None, admin_identity=lambda: host)
        self.service = PartyService(registry, PartyEventBus(), admin_identity=lambda: host)
        self.later: list = []
        self.cards = PartyCards(self.service, later=lambda _delay, callback: self.later.append(callback))
        self.host = host

    def act(self, action: str, **payload) -> dict:
        return self.service.perform(self.host, "cards." + action, {"game": "romme", **payload})

    def test_a_person_melds_lays_off_swaps_and_discards(self) -> None:
        self.act("create")
        table = self.act("state")["table"]["id"]
        self.act("add_bot", table=table)
        self.act("start", table=table)
        game = self.cards._tables["romme"]["engine"]
        while game.turn != 0:
            self.later.pop(0)()
        game.hands[0] = ["C70", "C80", "C90", "SQ0", "HQ0", "DQ0", "H50", "XX0", "H70", "H80", "H60", "D20"]
        game.opened[0], game.melds = False, []

        def move(**data) -> dict:
            return self.act("move", table=table, move=data)

        self.assertTrue(move(type="draw")["ok"])
        self.assertTrue(move(type="meld", melds=[["C70", "C80", "C90"], ["SQ0", "HQ0", "DQ0"]])["ok"])
        self.assertTrue(move(type="meld", melds=[["H50", "XX0", "H70"]])["ok"])
        self.assertTrue(move(type="layoff", card="H80", meld=2)["ok"])
        self.assertTrue(move(type="swap", card="H60", meld=2)["ok"])
        self.assertTrue(move(type="discard", card="D20")["ok"])
        view = self.act("state")["table"]
        self.assertEqual(view["public"]["melds"][2]["cards"], ["H50", "H60", "H70", "H80"])
        self.assertIn("XX0", view["mine"]["hand"])
        self.assertEqual(view["public"]["turn"], 1)

    def test_a_bot_takes_over_in_the_middle_of_a_turn(self) -> None:
        for draws in (False, True):
            with self.subTest(draws=draws):
                self.act("create")
                table = self.act("state")["table"]["id"]
                self.act("add_bot", table=table)
                self.assertTrue(self.act("start", table=table)["ok"])
                game = self.cards._tables["romme"]["engine"]
                while game.turn != 0:
                    self.later.pop(0)()
                if draws:
                    self.assertTrue(self.act("move", table=table, move={"type": "draw"})["ok"])
                view = self.act("state")["table"]
                self.assertEqual(len(view["mine"]["hand"]), 13 + draws)
                self.assertIsNone(view["public"]["hands"])
                seats = self.cards._tables["romme"]["seats"]
                seats[0]["bot"] = True
                self.cards._changed("romme")
                for _ in range(40):
                    if game.turn != 0 or game.finished:
                        break
                    self.later.pop(0)()
                self.assertTrue(game.turn != 0 or game.finished)
                seats[0]["bot"] = False
                self.assertTrue(self.act("close", table=table)["ok"])
                self.later.clear()


if __name__ == "__main__":
    unittest.main()
