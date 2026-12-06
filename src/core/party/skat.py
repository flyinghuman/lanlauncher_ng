"""Skat rules for three players (LLNG-384), free of I/O.

Follows the international Skat rules: bidding (middlehand bids to forehand,
then rearhand to the winner; if all pass, forehand may play at 18, otherwise
the deal is thrown in), picking up the skat or playing hand, suit games, grand
and null (hand, ouvert, ouvert hand), schneider and schwarz (announced only in
hand games), game value with matadors "with/without", overbidding, and the
score sheet: a won game counts its value, a lost one twice its value negative.
"""

from __future__ import annotations

import math
import random

SUITS = "CSHD"  # clubs, spades, hearts, diamonds (highest to lowest)
RANKS = "789TJQKA"
BASE = {"C": 12, "S": 11, "H": 10, "D": 9, "grand": 24}
NULL_VALUES = {(False, False): 23, (True, False): 35, (False, True): 46, (True, True): 59}  # (hand, ouvert)
POINTS = {"A": 11, "T": 10, "K": 4, "Q": 3, "J": 2}
JACKS = ("CJ", "SJ", "HJ", "DJ")
PLAIN_ORDER = "789QKTA"  # low to high outside null
NULL_ORDER = "789TJQKA"
GAMES = (*SUITS, "grand", "null")


def deck() -> list[str]:
    return [suit + rank for suit in SUITS for rank in RANKS]


def _bid_values() -> list[int]:
    values = {base * multiplier for base in (9, 10, 11, 12) for multiplier in range(2, 19)}
    values |= {24 * multiplier for multiplier in range(2, 12)}
    values |= set(NULL_VALUES.values())
    return sorted(values)


BID_VALUES = _bid_values()


def next_bid(current: int) -> int:
    return next(value for value in BID_VALUES if value > current)


def card_points(cards) -> int:
    return sum(POINTS.get(card[1], 0) for card in cards)


class Rules:
    """Trump and trick logic for one declared game."""

    def __init__(self, game: str) -> None:
        self.game = game

    def is_trump(self, card: str) -> bool:
        if self.game == "null":
            return False
        return card[1] == "J" or card[0] == self.game

    def group(self, card: str) -> str:
        """The "suit" a card belongs to for following: T for trump."""
        return "T" if self.is_trump(card) else card[0]

    def strength(self, card: str, led: str) -> int:
        if self.game == "null":
            return 50 + NULL_ORDER.index(card[1]) if card[0] == led else NULL_ORDER.index(card[1])
        if card[1] == "J":
            return 200 + (3 - JACKS.index(card))
        if self.is_trump(card):
            return 100 + PLAIN_ORDER.index(card[1])
        return 50 + PLAIN_ORDER.index(card[1]) if card[0] == led else PLAIN_ORDER.index(card[1])

    def legal(self, hand: list[str], trick: list[tuple[int, str]]) -> list[str]:
        if not trick:
            return list(hand)
        led = self.group(trick[0][1])
        same = [card for card in hand if self.group(card) == led]
        return same or list(hand)

    def winner(self, trick: list[tuple[int, str]]) -> int:
        led = self.group(trick[0][1])
        return max(trick, key=lambda item: self.strength(item[1], led))[0]

    def matadors(self, cards) -> tuple[int, bool]:
        """Matadors "with" (True) or "without" (False) for the declarer's 12 cards."""
        order = list(JACKS) + ([self.game + rank for rank in "ATKQ987"] if self.game in SUITS else [])
        with_top = order[0] in cards
        count = 0
        for card in order:
            if (card in cards) != with_top:
                break
            count += 1
        return count, with_top

    def sort_key(self, card: str) -> tuple:
        if self.game != "null" and card[1] == "J":
            return 0, JACKS.index(card), 0
        suit_rank = 0 if (self.game in SUITS and card[0] == self.game) else 1 + SUITS.index(card[0])
        order = NULL_ORDER if self.game == "null" else PLAIN_ORDER
        return 1, suit_rank, -order.index(card[1])


class Skat:
    title = "Skat"

    def __init__(self, players: int, rng: random.Random, dealer: int = 0) -> None:
        if players != 3:
            raise ValueError("party_cards_seats_invalid")
        self.rng = rng
        cards = deck()
        rng.shuffle(cards)
        self.hands = [cards[index * 10:(index + 1) * 10] for index in range(3)]
        self.skat = cards[30:]
        self.original_skat = list(self.skat)
        self.dealer = dealer % 3
        self.forehand, self.middlehand, self.rearhand = (self.dealer + 1) % 3, (self.dealer + 2) % 3, self.dealer
        self.phase = "bidding"
        self.bid = 0
        self.stage = 1
        self.bidder, self.listener = self.middlehand, self.forehand
        self.bid_turn = "bidder"
        self.passed: set[int] = set()
        self.declarer: int | None = None
        self.game = ""
        self.hand_game = False
        self.ouvert = self.schneider_announced = self.schwarz_announced = False
        self.declarer_cards: list[str] = []
        self.rules = Rules("grand")
        self.trick: list[tuple[int, str]] = []
        self.last_trick: list[tuple[int, str]] = []
        self.tricks: list[list[str]] = [[], [], []]
        self.trick_count = [0, 0, 0]
        self.leader = self.forehand
        self.outcome: dict | None = None
        self.log: list[dict] = []
        self._sort_all()

    # -- state --------------------------------------------------------------
    @property
    def finished(self) -> bool:
        return self.phase == "done"

    def current(self) -> int | None:
        if self.phase == "bidding":
            return self.bidder if self.bid_turn == "bidder" else self.listener
        if self.phase in ("skat", "discard", "declare"):
            return self.declarer
        if self.phase == "playing":
            return (self.leader + len(self.trick)) % 3
        return None

    def _sort_all(self) -> None:
        rules = self.rules if self.game else Rules("grand")
        for hand in self.hands:
            hand.sort(key=rules.sort_key)

    def _note(self, seat: int | None, action: str, **extra) -> None:
        self.log.append({"seat": seat, "action": action, **extra})
        del self.log[:-24]

    def public_view(self) -> dict:
        view = {
            "phase": self.phase, "turn": self.current(), "dealer": self.dealer,
            "roles": {str(self.forehand): "forehand", str(self.middlehand): "middlehand", str(self.rearhand): "rearhand"},
            "bid": self.bid, "next_bid": next_bid(self.bid), "stage": self.stage, "bid_turn": self.bid_turn,
            "bidder": self.bidder, "listener": self.listener, "passed": sorted(self.passed),
            "declarer": self.declarer, "game": self.game, "hand_game": self.hand_game, "ouvert": self.ouvert,
            "schneider_announced": self.schneider_announced, "schwarz_announced": self.schwarz_announced,
            "trick": [{"seat": seat, "card": card} for seat, card in self.trick],
            "last_trick": [{"seat": seat, "card": card} for seat, card in self.last_trick],
            "tricks": list(self.trick_count), "counts": [len(hand) for hand in self.hands],
            "log": self.log[-10:], "outcome": self.outcome,
            "open_hand": list(self.hands[self.declarer]) if self.ouvert and self.phase == "playing" else None,
            "hands": None, "skat": None,
        }
        if self.finished:
            view["hands"] = [list(hand) for hand in self.hands]
            view["skat"] = list(self.skat)
        return view

    def private_view(self, seat: int) -> dict:
        playable = self.rules.legal(self.hands[seat], self.trick) if self.phase == "playing" and seat == self.current() else []
        return {"hand": list(self.hands[seat]), "playable": playable}

    def result(self) -> list[int]:
        deltas = [0, 0, 0]
        if self.outcome and self.declarer is not None:
            deltas[self.declarer] = self.outcome["score"]
        return deltas

    def summary(self) -> dict:
        return {"skat": dict(self.outcome)} if self.outcome else {"skat": {"thrown_in": True}}

    # -- moves --------------------------------------------------------------
    def apply(self, seat: int, move: dict) -> None:
        if self.finished:
            raise ValueError("party_cards_round_over")
        if seat != self.current():
            raise ValueError("party_cards_not_your_turn")
        handler = {"bidding": self._bidding, "skat": self._skat, "discard": self._discard,
                   "declare": self._declare, "playing": self._play}[self.phase]
        handler(seat, move)

    def _bidding(self, seat: int, move: dict) -> None:
        kind = move.get("type")
        if self.bid_turn == "bidder":
            if kind == "bid":
                value = move.get("value")
                if type(value) is not int or value not in BID_VALUES or value <= self.bid:
                    raise ValueError("party_skat_bid_invalid")
                self.bid = value
                self._note(seat, "bid", value=value)
                if self.listener is None:  # forehand alone at the end: the bid stands
                    self._won_bidding(seat)
                else:
                    self.bid_turn = "listener"
                return
            if kind == "pass":
                self._note(seat, "pass")
                self.passed.add(seat)
                self._end_stage(winner=self.listener)
                return
        else:
            if kind == "hold":
                self._note(seat, "hold", value=self.bid)
                self.bid_turn = "bidder"
                return
            if kind == "pass":
                self._note(seat, "pass")
                self.passed.add(seat)
                self._end_stage(winner=self.bidder)
                return
        raise ValueError("party_cards_move_invalid")

    def _end_stage(self, winner: int | None) -> None:
        if self.stage == 1:
            self.stage, self.bidder, self.listener, self.bid_turn = 2, self.rearhand, winner, "bidder"
            return
        if self.stage == 2 and self.bid == 0:
            # Nobody has bid: the one left may still play at 18.
            self.stage, self.bidder, self.listener, self.bid_turn = 3, winner, None, "bidder"
            return
        if winner is None:
            self.phase = "done"
            self._note(None, "thrown_in")
            return
        self._won_bidding(winner)

    def _won_bidding(self, seat: int) -> None:
        self.declarer = seat
        self.phase = "skat"
        self._note(seat, "declarer", value=self.bid)

    def _skat(self, seat: int, move: dict) -> None:
        kind = move.get("type")
        if kind == "hand":
            self.hand_game = True
            self.phase = "declare"
            self._note(seat, "hand")
        elif kind == "pickup":
            self.hands[seat].extend(self.skat)
            self.skat = []
            self.hands[seat].sort(key=Rules("grand").sort_key)
            self.phase = "discard"
            self._note(seat, "pickup")
        else:
            raise ValueError("party_cards_move_invalid")

    def _discard(self, seat: int, move: dict) -> None:
        cards = move.get("cards")
        if move.get("type") != "discard" or not isinstance(cards, list) or len(cards) != 2 or len(set(cards)) != 2:
            raise ValueError("party_skat_discard_invalid")
        if not all(card in self.hands[seat] for card in cards):
            raise ValueError("party_skat_discard_invalid")
        for card in cards:
            self.hands[seat].remove(card)
        self.skat = list(cards)
        self.phase = "declare"
        self._note(seat, "discard")

    def _declare(self, seat: int, move: dict) -> None:
        game = move.get("game")
        if move.get("type") != "declare" or game not in GAMES:
            raise ValueError("party_cards_move_invalid")
        ouvert, schneider, schwarz = (move.get(key) is True for key in ("ouvert", "schneider", "schwarz"))
        if game == "null":
            if schneider or schwarz:
                raise ValueError("party_skat_announce_invalid")
            if NULL_VALUES[(self.hand_game, ouvert)] < self.bid:
                raise ValueError("party_skat_value_too_low")
        else:
            if (schneider or schwarz or ouvert) and not self.hand_game:
                raise ValueError("party_skat_announce_invalid")
            # An open suit or grand game means announcing schwarz, which includes schneider.
            schwarz = schwarz or ouvert
            schneider = schneider or schwarz
        self.game, self.ouvert = game, ouvert
        self.schneider_announced, self.schwarz_announced = schneider, schwarz
        self.rules = Rules(game)
        self.declarer_cards = self.hands[seat] + self.skat
        self._sort_all()
        self.phase = "playing"
        self.leader = self.forehand
        self._note(seat, "declare", game=game, hand=self.hand_game, ouvert=ouvert, schneider=schneider, schwarz=schwarz)

    def _play(self, seat: int, move: dict) -> None:
        card = move.get("card")
        if move.get("type") != "play" or card not in self.hands[seat]:
            raise ValueError("party_cards_move_invalid")
        if card not in self.rules.legal(self.hands[seat], self.trick):
            raise ValueError("party_skat_must_follow")
        self.hands[seat].remove(card)
        self.trick.append((seat, card))
        self._note(seat, "play", card=card)
        if len(self.trick) < 3:
            return
        winner = self.rules.winner(self.trick)
        self.tricks[winner].extend(card for _seat, card in self.trick)
        self.trick_count[winner] += 1
        self.last_trick, self.trick = self.trick, []
        self.leader = winner
        self._note(winner, "trick", points=card_points(card for _seat, card in self.last_trick))
        if (self.game == "null" and winner == self.declarer) or not any(self.hands):
            self._finish()

    # -- scoring ------------------------------------------------------------
    def _finish(self) -> None:
        declarer = self.declarer
        declarer_tricks = self.trick_count[declarer]
        points = card_points(self.tricks[declarer]) + card_points(self.skat)
        if self.game == "null":
            won = declarer_tricks == 0
            value = NULL_VALUES[(self.hand_game, self.ouvert)]
            matadors, with_top, multiplier = 0, False, 0
            schneider = schwarz = overbid = False
        else:
            base = BASE[self.game]
            matadors, with_top = self.rules.matadors(self.declarer_cards)
            schneider = points >= 90 or points <= 30
            schwarz = declarer_tricks in (0, 10)
            won = points >= 61
            if self.schneider_announced and points < 90:
                won = False
            if self.schwarz_announced and declarer_tricks < 10:
                won = False
            multiplier = (matadors + 1 + self.hand_game + schneider + self.schneider_announced + schwarz
                          + self.schwarz_announced + self.ouvert)
            value = base * multiplier
            overbid = value < self.bid
            if overbid:
                won = False
                multiplier = math.ceil(self.bid / base)
                value = base * multiplier
        self.outcome = {
            "declarer": declarer, "game": self.game, "hand": self.hand_game, "ouvert": self.ouvert,
            "bid": self.bid, "points": points, "tricks": declarer_tricks, "matadors": matadors, "with": with_top,
            "schneider": schneider, "schwarz": schwarz, "schneider_announced": self.schneider_announced,
            "schwarz_announced": self.schwarz_announced, "overbid": overbid, "multiplier": multiplier,
            "value": value, "won": won, "score": value if won else -2 * value,
        }
        self.phase = "done"
        self._note(declarer, "result", won=won, value=value, points=points)

    # -- bot ----------------------------------------------------------------
    def _estimate(self, cards: list[str]) -> tuple[str, int]:
        """Best suit or grand game for these cards and its value at the lowest multiplier; ("", 0) if too weak."""
        jacks = sum(1 for card in cards if card[1] == "J")
        aces = sum(1 for card in cards if card[1] == "A")
        options = []
        if (jacks >= 3 and aces >= 2) or (jacks == 4 and aces >= 1):
            options.append("grand")
        for suit in SUITS:
            trumps = jacks + sum(1 for card in cards if card[0] == suit and card[1] != "J")
            side_aces = sum(1 for card in cards if card[1] == "A" and card[0] != suit)
            if trumps >= 6 or (trumps >= 5 and jacks >= 2 and side_aces >= 1):
                options.append(suit)
        if not options:
            return "", 0

        def value(game: str) -> int:
            matadors, _with = Rules(game).matadors(cards)
            return BASE[game] * (matadors + 1)

        def rating(game: str) -> tuple[int, int]:
            # Grand when it qualifies; otherwise the longest trump suit, then the higher value.
            trumps = 99 if game == "grand" else sum(1 for card in cards if Rules(game).is_trump(card))
            return trumps, value(game)

        best = max(options, key=rating)
        return best, value(best)

    def bot_move(self, seat: int) -> dict:
        hand = self.hands[seat]
        if self.phase == "bidding":
            _game, limit = self._estimate(hand)
            if self.bid_turn == "bidder":
                upcoming = 18 if self.stage == 3 else next_bid(self.bid)
                return {"type": "bid", "value": upcoming} if upcoming <= limit else {"type": "pass"}
            return {"type": "hold"} if self.bid <= limit else {"type": "pass"}
        if self.phase == "skat":
            return {"type": "pickup"}
        if self.phase == "discard":
            game, _value = self._estimate(hand)
            rules = Rules(game or max(SUITS, key=lambda suit: sum(1 for card in hand if card[0] == suit)))
            plain = [card for card in hand if not rules.is_trump(card)]
            length = {suit: sum(1 for card in plain if card[0] == suit) for suit in SUITS}
            # Keep aces; drop short suits first, the more points the better (they count for the declarer).
            ranked = sorted(plain, key=lambda card: (card[1] == "A", length[card[0]], -POINTS.get(card[1], 0)))
            if len(ranked) < 2:
                ranked += sorted((card for card in hand if card not in ranked), key=lambda card: rules.strength(card, ""))
            return {"type": "discard", "cards": ranked[:2]}
        if self.phase == "declare":
            cards = hand + self.skat
            game, _value = self._estimate(cards)
            choices = [game] if game else []
            choices += sorted(SUITS, key=lambda suit: -sum(1 for card in cards if Rules(suit).is_trump(card)))
            for choice in choices:
                matadors, _with = Rules(choice).matadors(cards)
                if BASE[choice] * (matadors + 1 + self.hand_game) >= self.bid:
                    return {"type": "declare", "game": choice}
            return {"type": "declare", "game": choices[0]}
        return {"type": "play", "card": self._bot_card(seat)}

    def _bot_card(self, seat: int) -> str:
        rules = self.rules
        legal = rules.legal(self.hands[seat], self.trick)
        team = lambda other: (other == self.declarer) == (seat == self.declarer)  # noqa: E731
        led = rules.group(self.trick[0][1]) if self.trick else ""
        weakest = min(legal, key=lambda card: (POINTS.get(card[1], 0), rules.strength(card, led or rules.group(card))))
        if self.game == "null":
            return min(legal, key=lambda card: rules.strength(card, led or card[0]))
        if not self.trick:
            trumps = [card for card in legal if rules.is_trump(card)]
            if seat == self.declarer and trumps:
                return max(trumps, key=lambda card: rules.strength(card, "T"))
            aces = [card for card in legal if card[1] == "A" and not rules.is_trump(card)]
            return aces[0] if aces else weakest
        winner = rules.winner(self.trick)
        best = max(rules.strength(card, led) for _seat, card in self.trick)
        if team(winner) and winner != seat:
            if len(self.trick) == 2 or best >= 200:
                return max(legal, key=lambda card: (not rules.is_trump(card), POINTS.get(card[1], 0)))
            return weakest
        beating = [card for card in legal if rules.strength(card, led) > best]
        if beating:
            return min(beating, key=lambda card: rules.strength(card, led))
        return weakest
