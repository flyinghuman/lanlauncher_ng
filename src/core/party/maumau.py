"""Mau-Mau rules (LLNG-383), free of I/O so the table and tests can drive them.

Classic German rules with a 32-card deck: follow suit or rank; a 7 makes the
next player draw two (7s stack); an 8 skips the next player; a jack goes on
anything except another jack and names the suit to follow. Whoever cannot or
will not play draws one card and may play just that card. Leaving yourself one
card without calling "Mau" costs two penalty cards. The first to run out wins
the deal; the others score their remaining cards as penalty points.
"""

from __future__ import annotations

import random

SUITS = "CSHD"  # clubs, spades, hearts, diamonds
RANKS = "789TJQKA"
PENALTY_POINTS = {"7": 7, "8": 8, "9": 9, "T": 10, "J": 20, "Q": 3, "K": 4, "A": 11}
HAND_SIZE = 5
MIN_PLAYERS, MAX_PLAYERS = 2, 5
MAU_PENALTY = 2


def deck() -> list[str]:
    return [suit + rank for suit in SUITS for rank in RANKS]


def is_card(value: object) -> bool:
    return isinstance(value, str) and len(value) == 2 and value[0] in SUITS and value[1] in RANKS


class MauMau:
    title = "Mau-Mau"

    def __init__(self, players: int, rng: random.Random, dealer: int = 0) -> None:
        if not MIN_PLAYERS <= players <= MAX_PLAYERS:
            raise ValueError("party_cards_seats_invalid")
        self.players = players
        self.rng = rng
        cards = deck()
        rng.shuffle(cards)
        self.hands = [sorted(cards[index * HAND_SIZE:(index + 1) * HAND_SIZE], key=_sort_key) for index in range(players)]
        self.stock = cards[players * HAND_SIZE:]
        self.pile = [self.stock.pop()]
        self.wish = ""
        self.pending = 0  # cards the current player must draw because of 7s
        self.drawn = ""  # the card just drawn, the only one that may still be played
        self.turn = (dealer + 1) % players
        self.winner: int | None = None
        self.log: list[dict] = []
        top = self.pile[-1]
        # The turned-up card counts as if the dealer had played it.
        if top[1] == "7":
            self.pending = 2
        elif top[1] == "8":
            self.turn = (self.turn + 1) % players
        elif top[1] == "J":
            self.wish = top[0]

    # -- state --------------------------------------------------------------
    @property
    def finished(self) -> bool:
        return self.winner is not None

    def current(self) -> int | None:
        return None if self.finished else self.turn

    def fits(self, card: str) -> bool:
        top = self.pile[-1]
        if self.pending:
            return card[1] == "7"
        if card[1] == "J":
            return top[1] != "J"
        suit = self.wish or top[0]
        return card[0] == suit or (card[1] == top[1] and not self.wish)

    def playable(self, seat: int) -> list[str]:
        if self.finished or seat != self.turn:
            return []
        if self.drawn:
            return [self.drawn] if self.fits(self.drawn) else []
        return [card for card in self.hands[seat] if self.fits(card)]

    def public_view(self) -> dict:
        return {
            "top": self.pile[-1], "wish": self.wish, "pending": self.pending, "turn": self.current(),
            "counts": [len(hand) for hand in self.hands], "stock": len(self.stock), "winner": self.winner,
            "drawn_pending": bool(self.drawn), "log": self.log[-8:],
            "hands": [list(hand) for hand in self.hands] if self.finished else None,
        }

    def private_view(self, seat: int) -> dict:
        return {"hand": list(self.hands[seat]), "playable": self.playable(seat), "drawn": self.drawn if seat == self.turn else ""}

    def result(self) -> list[int]:
        """Penalty points per seat for this deal (the winner scores 0)."""
        return [sum(PENALTY_POINTS[card[1]] for card in hand) for hand in self.hands]

    # -- moves --------------------------------------------------------------
    def apply(self, seat: int, move: dict) -> None:
        if self.finished:
            raise ValueError("party_cards_round_over")
        if seat != self.turn:
            raise ValueError("party_cards_not_your_turn")
        kind = move.get("type")
        if kind == "play":
            self._play(seat, move)
        elif kind == "draw":
            self._draw(seat)
        elif kind == "pass":
            if not self.drawn:
                raise ValueError("party_cards_move_invalid")
            self.drawn = ""
            self._note(seat, "pass")
            self._advance()
        else:
            raise ValueError("party_cards_move_invalid")

    def _note(self, seat: int, action: str, **extra) -> None:
        self.log.append({"seat": seat, "action": action, **extra})
        del self.log[:-20]

    def _take(self, seat: int, count: int) -> int:
        taken = 0
        for _ in range(count):
            if not self.stock and len(self.pile) > 1:
                top = self.pile.pop()
                self.stock = self.pile
                self.rng.shuffle(self.stock)
                self.pile = [top]
            if not self.stock:
                break
            self.hands[seat].append(self.stock.pop())
            taken += 1
        self.hands[seat].sort(key=_sort_key)
        return taken

    def _draw(self, seat: int) -> None:
        if self.drawn:
            raise ValueError("party_cards_move_invalid")
        if self.pending:
            taken = self._take(seat, self.pending)
            self._note(seat, "draw", count=taken)
            self.pending = 0
            self._advance()
            return
        before = set(self.hands[seat])
        if not self._take(seat, 1):
            # Nothing left to draw at all: the turn simply passes.
            self._note(seat, "pass")
            self._advance()
            return
        self.drawn = next(card for card in self.hands[seat] if card not in before)
        self._note(seat, "draw", count=1)
        if not self.fits(self.drawn):
            self.drawn = ""
            self._advance()

    def _play(self, seat: int, move: dict) -> None:
        card = move.get("card")
        if not is_card(card) or card not in self.hands[seat]:
            raise ValueError("party_cards_move_invalid")
        if card not in self.playable(seat):
            raise ValueError("party_cards_card_not_allowed")
        wish = move.get("wish", "")
        if card[1] == "J" and wish not in tuple(SUITS):
            raise ValueError("party_cards_wish_missing")
        self.hands[seat].remove(card)
        self.pile.append(card)
        self.drawn = ""
        self.wish = wish if card[1] == "J" else ""
        self._note(seat, "play", card=card, **({"wish": wish} if card[1] == "J" else {}))
        if not self.hands[seat]:
            self.winner = seat
            self._note(seat, "win")
            return
        if len(self.hands[seat]) == 1:
            if move.get("mau") is True:
                self._note(seat, "mau")
            else:
                self._take(seat, MAU_PENALTY)
                self._note(seat, "forgot_mau", count=MAU_PENALTY)
        if card[1] == "7":
            self.pending += 2
        self._advance(skip=card[1] == "8")

    def _advance(self, skip: bool = False) -> None:
        self.turn = (self.turn + (2 if skip else 1)) % self.players

    # -- bot ----------------------------------------------------------------
    def bot_move(self, seat: int) -> dict:
        options = self.playable(seat)
        if not options:
            return {"type": "pass"} if self.drawn else {"type": "draw"}
        # Keep jacks for emergencies; prefer high penalty cards to get rid of points.
        plain = [card for card in options if card[1] != "J"]
        card = max(plain or options, key=lambda item: (PENALTY_POINTS[item[1]], item))
        move = {"type": "play", "card": card, "mau": len(self.hands[seat]) == 2}
        if card[1] == "J":
            rest = [item[0] for item in self.hands[seat] if item != card and item[1] != "J"]
            move["wish"] = max(SUITS, key=lambda suit: (rest.count(suit), suit == card[0]))
        return move


def _sort_key(card: str) -> tuple[int, int]:
    return SUITS.index(card[0]), RANKS.index(card[1])
