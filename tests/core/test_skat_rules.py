"""Skat rules (LLNG-384)."""

from __future__ import annotations

import random
import unittest

from src.core.party import skat as S
from src.core.party.activity import PartyActivity
from src.core.party.cards import PartyCards
from src.core.party.events import PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.service import PartyService

ADMIN_ID = "-".join(["AAAAAAA"] * 8)
CLIENTS = ["-".join([letter * 7] * 8) for letter in "BCD"]


def declared(game: str, declarer_cards: list[str], *, bid: int = 18, hand: bool = False, **announce) -> S.Skat:
    """A deal already in play with seat 0 as declarer."""
    deal = S.Skat(3, random.Random(1), dealer=2)  # forehand 0, middlehand 1, rearhand 2
    deal.declarer, deal.bid, deal.hand_game, deal.game = 0, bid, hand, game
    deal.rules = S.Rules(game)
    deal.declarer_cards = declarer_cards
    deal.ouvert = announce.get("ouvert", False)
    deal.schneider_announced = announce.get("schneider", False)
    deal.schwarz_announced = announce.get("schwarz", False)
    deal.phase = "playing"
    return deal


def finish(deal: S.Skat, points: int, tricks: int) -> dict:
    """Score a deal as if the declarer had taken these points (skat included) and tricks."""
    filler = {11: "A", 10: "T", 4: "K", 3: "Q", 2: "J"}
    ways: dict[int, list[int]] = {0: []}  # smallest set of card values for each total
    for total in range(1, points + 1):
        for value in filler:
            if total - value in ways and (total not in ways or len(ways[total - value]) + 1 < len(ways[total])):
                ways[total] = ways[total - value] + [value]
    assert points in ways, points
    cards = ["X" + filler[value] for value in ways[points]]
    deal.tricks = [cards, [], []]
    deal.skat = []
    deal.trick_count = [tricks, 10 - tricks, 0]
    deal._finish()
    return deal.outcome


class BiddingTests(unittest.TestCase):
    def test_bid_values(self) -> None:
        self.assertEqual(S.BID_VALUES[:14], [18, 20, 22, 23, 24, 27, 30, 33, 35, 36, 40, 44, 45, 46])
        self.assertEqual(S.next_bid(0), 18)
        self.assertEqual(S.next_bid(23), 24)

    def test_middlehand_bids_forehand_then_rearhand(self) -> None:
        deal = S.Skat(3, random.Random(2), dealer=2)
        self.assertEqual((deal.forehand, deal.middlehand, deal.rearhand), (0, 1, 2))
        self.assertEqual(deal.current(), 1)
        deal.apply(1, {"type": "bid", "value": 18})
        self.assertEqual(deal.current(), 0)
        with self.assertRaises(ValueError):
            deal.apply(0, {"type": "bid", "value": 20})
        deal.apply(0, {"type": "hold"})
        with self.assertRaises(ValueError) as caught:
            deal.apply(1, {"type": "bid", "value": 18})
        self.assertEqual(str(caught.exception), "party_skat_bid_invalid")
        deal.apply(1, {"type": "bid", "value": 20})
        deal.apply(0, {"type": "pass"})
        self.assertEqual((deal.stage, deal.bidder, deal.listener, deal.current()), (2, 2, 1, 2))
        deal.apply(2, {"type": "bid", "value": 22})
        deal.apply(1, {"type": "hold"})
        deal.apply(2, {"type": "pass"})
        self.assertEqual((deal.phase, deal.declarer, deal.bid), ("skat", 1, 22))

    def test_all_pass_lets_forehand_play_18_or_throws_in(self) -> None:
        deal = S.Skat(3, random.Random(2), dealer=2)
        deal.apply(1, {"type": "pass"})
        deal.apply(2, {"type": "pass"})
        self.assertEqual((deal.stage, deal.current()), (3, 0))
        deal.apply(0, {"type": "pass"})
        self.assertTrue(deal.finished)
        self.assertEqual(deal.result(), [0, 0, 0])
        self.assertEqual(deal.summary(), {"skat": {"thrown_in": True}})
        deal = S.Skat(3, random.Random(2), dealer=2)
        deal.apply(1, {"type": "pass"})
        deal.apply(2, {"type": "pass"})
        deal.apply(0, {"type": "bid", "value": 18})
        self.assertEqual((deal.phase, deal.declarer, deal.bid), ("skat", 0, 18))

    def test_pickup_discard_and_declare(self) -> None:
        deal = S.Skat(3, random.Random(4), dealer=2)
        deal.apply(1, {"type": "bid", "value": 18})
        deal.apply(0, {"type": "pass"})
        deal.apply(2, {"type": "pass"})
        skat = list(deal.skat)
        deal.apply(1, {"type": "pickup"})
        self.assertEqual(len(deal.hands[1]), 12)
        self.assertTrue(set(skat) <= set(deal.hands[1]))
        with self.assertRaises(ValueError):
            deal.apply(1, {"type": "discard", "cards": [deal.hands[1][0]]})
        with self.assertRaises(ValueError):
            deal.apply(1, {"type": "discard", "cards": [deal.hands[0][0], deal.hands[1][0]]})
        away = deal.hands[1][:2]
        deal.apply(1, {"type": "discard", "cards": away})
        self.assertEqual((len(deal.hands[1]), sorted(deal.skat)), (10, sorted(away)))
        with self.assertRaises(ValueError) as caught:
            deal.apply(1, {"type": "declare", "game": "H", "schneider": True})
        self.assertEqual(str(caught.exception), "party_skat_announce_invalid", "announcing needs a hand game")
        deal.apply(1, {"type": "declare", "game": "H"})
        self.assertEqual((deal.phase, deal.current()), ("playing", 0))
        self.assertEqual(len(deal.declarer_cards), 12)

    def test_null_must_reach_the_bid_and_open_games_announce_schwarz(self) -> None:
        deal = S.Skat(3, random.Random(4), dealer=2)
        deal.apply(1, {"type": "bid", "value": 24})
        deal.apply(0, {"type": "pass"})
        deal.apply(2, {"type": "pass"})
        deal.apply(1, {"type": "hand"})
        deal.apply(1, {"type": "declare", "game": "null"})  # null hand is worth 35, enough for 24
        self.assertEqual(deal.phase, "playing")
        deal = S.Skat(3, random.Random(4), dealer=2)
        deal.apply(1, {"type": "bid", "value": 24})
        deal.apply(0, {"type": "pass"})
        deal.apply(2, {"type": "pass"})
        deal.apply(1, {"type": "pickup"})
        deal.apply(1, {"type": "discard", "cards": deal.hands[1][:2]})
        with self.assertRaises(ValueError) as caught:
            deal.apply(1, {"type": "declare", "game": "null"})
        self.assertEqual(str(caught.exception), "party_skat_value_too_low")
        deal.apply(1, {"type": "declare", "game": "null", "ouvert": True})
        self.assertIsNotNone(deal.public_view()["open_hand"])
        hand = S.Skat(3, random.Random(4), dealer=2)
        hand.apply(1, {"type": "bid", "value": 18})
        hand.apply(0, {"type": "pass"})
        hand.apply(2, {"type": "pass"})
        hand.apply(1, {"type": "hand"})
        hand.apply(1, {"type": "declare", "game": "grand", "ouvert": True})
        self.assertTrue(hand.schwarz_announced and hand.schneider_announced)


class TrickTests(unittest.TestCase):
    def test_trumps_and_following(self) -> None:
        hearts = S.Rules("H")
        self.assertEqual(hearts.legal(["SJ", "H9", "SK"], [(0, "S7")]), ["SK"], "a jack belongs to the trumps")
        self.assertEqual(hearts.legal(["SJ", "H9", "CK"], [(0, "HA")]), ["SJ", "H9"])
        self.assertEqual(hearts.legal(["CK", "DA"], [(0, "S7")]), ["CK", "DA"], "free to play anything when void")
        self.assertEqual(hearts.winner([(0, "CA"), (1, "H7"), (2, "CT")]), 1)
        self.assertEqual(hearts.winner([(0, "HA"), (1, "DJ"), (2, "HT")]), 1)
        self.assertEqual(hearts.winner([(0, "DJ"), (1, "CJ"), (2, "SJ")]), 1)
        self.assertEqual(hearts.winner([(0, "SK"), (1, "ST"), (2, "CA")]), 1, "10 ranks above king; off-suit ace loses")
        grand = S.Rules("grand")
        self.assertEqual(grand.winner([(0, "HA"), (1, "DJ"), (2, "HT")]), 1)
        self.assertFalse(grand.is_trump("HA"))
        null = S.Rules("null")
        self.assertEqual(null.winner([(0, "CK"), (1, "CA"), (2, "CJ")]), 1)
        self.assertEqual(null.winner([(0, "CT"), (1, "CJ"), (2, "HA")]), 1, "in null the jack ranks above the 10")
        self.assertEqual(null.legal(["CJ", "HJ"], [(0, "C7")]), ["CJ"], "no trumps in null")

    def test_matadors(self) -> None:
        self.assertEqual(S.Rules("H").matadors(["CJ", "SJ", "HA", "D7"]), (2, True))
        self.assertEqual(S.Rules("H").matadors(["HJ", "HA"]), (2, False))
        self.assertEqual(S.Rules("H").matadors(["CJ", "SJ", "HJ", "DJ", "HA", "HT", "HK"]), (7, True))
        self.assertEqual(S.Rules("grand").matadors(["CJ", "SJ", "HJ", "DJ", "HA", "HT"]), (4, True))
        self.assertEqual(S.Rules("grand").matadors(["DJ"]), (3, False))

    def test_null_ends_when_the_declarer_takes_a_trick(self) -> None:
        deal = declared("null", [], bid=23)
        deal.hands = [["CA", "S7"], ["C7", "S8"], ["C8", "S9"]]
        deal.leader = 0
        deal.apply(0, {"type": "play", "card": "CA"})
        with self.assertRaises(ValueError) as caught:
            deal.apply(1, {"type": "play", "card": "S8"})
        self.assertEqual(str(caught.exception), "party_skat_must_follow")
        deal.apply(1, {"type": "play", "card": "C7"})
        deal.apply(2, {"type": "play", "card": "C8"})
        self.assertTrue(deal.finished)
        self.assertEqual((deal.outcome["won"], deal.outcome["score"]), (False, -46))


class ScoringTests(unittest.TestCase):
    TWO_WITH = ["CJ", "SJ", "H7"]  # hearts: with 2

    def test_simple_suit_game(self) -> None:
        outcome = finish(declared("H", self.TWO_WITH, bid=20), points=75, tricks=6)
        self.assertEqual((outcome["multiplier"], outcome["value"], outcome["won"], outcome["score"]), (3, 30, True, 30))

    def test_schneider_and_schwarz(self) -> None:
        self.assertEqual(finish(declared("H", self.TWO_WITH), points=95, tricks=8)["value"], 40)
        outcome = finish(declared("grand", ["CJ", "SJ", "HJ", "DJ"], hand=True), points=120, tricks=10)
        self.assertEqual((outcome["multiplier"], outcome["value"], outcome["score"]), (8, 192, 192))

    def test_lost_games_count_double(self) -> None:
        outcome = finish(declared("H", self.TWO_WITH), points=60, tricks=5)
        self.assertEqual((outcome["won"], outcome["score"]), (False, -60))
        schneidered = finish(declared("H", self.TWO_WITH), points=25, tricks=2)
        self.assertEqual((schneidered["schneider"], schneidered["value"], schneidered["score"]), (True, 40, -80))

    def test_overbid(self) -> None:
        outcome = finish(declared("H", self.TWO_WITH, bid=36), points=80, tricks=7)
        self.assertEqual((outcome["overbid"], outcome["value"], outcome["score"]), (True, 40, -80))

    def test_announced_schneider_must_be_reached(self) -> None:
        deal = declared("C", ["HJ"], hand=True, schneider=True)  # clubs, without 2
        outcome = finish(deal, points=85, tricks=7)
        self.assertFalse(outcome["won"])
        self.assertEqual(outcome["multiplier"], 2 + 1 + 1 + 0 + 1)
        self.assertEqual(outcome["score"], -2 * 12 * 5)

    def test_null_values(self) -> None:
        self.assertEqual(finish(declared("null", [], hand=True, bid=35), points=0, tricks=0)["score"], 35)
        self.assertEqual(finish(declared("null", [], hand=True, ouvert=True), points=0, tricks=1)["score"], -118)


class SkatBotTests(unittest.TestCase):
    def test_bots_play_complete_deals(self) -> None:
        played = 0
        for seed in range(40):
            deal = S.Skat(3, random.Random(seed), dealer=seed % 3)
            for _ in range(200):
                if deal.finished:
                    break
                seat = deal.current()
                deal.apply(seat, deal.bot_move(seat))
            self.assertTrue(deal.finished, seed)
            if deal.outcome:
                played += 1
                cards = sum(deal.tricks, []) + deal.skat
                if deal.game != "null":  # null may end early; every other game is played out
                    self.assertEqual(sorted(cards), sorted(S.deck()))
                self.assertEqual(sum(1 for value in deal.result() if value), 1)
        self.assertGreater(played, 5, "bots should bid on good hands")


class SkatTableTests(unittest.TestCase):
    def test_skat_table_needs_three_and_bots_finish(self) -> None:
        timers: list = []
        registry = PartyClientRegistry(None, admin_identity=lambda: PartyClient(ADMIN_ID, "Host", admin=True))
        for client_id in CLIENTS:
            registry.issue(client_id)
        service = PartyService(registry, PartyEventBus(), admin_identity=lambda: PartyClient(ADMIN_ID, "Host", admin=True))
        cards = PartyCards(service, playing=PartyActivity(service).set_minigame, rng=random.Random(9),
                           later=lambda _delay, callback: timers.append(callback))
        b = registry.get(CLIENTS[0])
        act = lambda action, **payload: service.perform(b, action, payload)  # noqa: E731
        act("cards.create", game="skat")
        tid = act("cards.state", game="skat")["table"]["id"]
        act("cards.add_bot", game="skat", table=tid)
        self.assertEqual(act("cards.start", game="skat", table=tid)["message"], "party_cards_seats_invalid")
        act("cards.add_bot", game="skat", table=tid)
        self.assertEqual(act("cards.add_bot", game="skat", table=tid)["message"], "party_cards_full")
        self.assertTrue(act("cards.start", game="skat", table=tid)["ok"])
        for _ in range(300):
            view = act("cards.state", game="skat")["table"]
            if view["status"] == "finished":
                break
            if view["public"]["turn"] == view["my_seat"]:
                move = cards._tables["skat"]["engine"].bot_move(view["my_seat"])
                self.assertTrue(act("cards.move", game="skat", table=tid, move=move)["ok"], move)
            else:
                timers.pop(0)()
        view = act("cards.state", game="skat")["table"]
        self.assertEqual(view["status"], "finished")
        self.assertIn("skat", view["history"][0])
        self.assertFalse(view["lower_wins"])


if __name__ == "__main__":
    unittest.main()
