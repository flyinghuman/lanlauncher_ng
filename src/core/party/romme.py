"""German Rommé rules, free of I/O so the table and tests can drive them.

Based on the Rommé order of the Deutscher Skatverband: two decks of 52 cards
and six jokers, 13 cards each. A turn is: draw (stock or discard), meld, lay off
or swap jokers, then discard. Melds are sets (same rank, three or four
different suits) or runs (three or more of one suit, ace low or high), with
never more jokers than natural cards and no two jokers side by side. The first
meld needs 30 points without any joker; only after it may a player lay off and
swap jokers. Whoever is not on turn may knock for the open discard: unless the
player on turn takes it, the knocker gets it and two cards from the stock. A
joker leaves a set only once the set is complete. The last card must be
discarded, a joker only when there is nothing else to discard. Deliberately
simpler than the tournament order: plain penalty points (doubled after a
"Hand-Rommé"), the discards are reshuffled when the stock is empty, and a
swapped joker need not be played at once.

Cards are three characters: suit, rank and copy ("H70"); jokers are "XX0".."XX5".
"""

from __future__ import annotations

import random
from functools import lru_cache
from itertools import combinations

SUITS = "CSHD"
RANKS = "23456789TJQKA"
JOKERS = 6
HAND_SIZE = 13
FIRST_MELD = 30
# Cards from the stock that come with a discard claimed by knocking.
KNOCK_CARDS = 2
MIN_PLAYERS, MAX_PLAYERS = 2, 6
# Without a winner after this many reshuffles the deal is counted as it stands.
MAX_RESHUFFLES = 3


def deck() -> list[str]:
    cards = [suit + rank + copy for copy in "01" for suit in SUITS for rank in RANKS]
    return cards + [f"XX{number}" for number in range(JOKERS)]


def is_joker(card: str) -> bool:
    return card[0] == "X"


def card_points(card: str) -> int:
    """What a card left in the hand costs."""
    if is_joker(card):
        return 20
    if card[1] == "A":
        return 11
    return 10 if card[1] in "TJQK" else int(card[1])


def _position_points(position: int) -> int:
    """Run positions: 0 is the low ace, 1..12 are 2..K, 13 is the high ace."""
    return 1 if position == 0 else 11 if position == 13 else min(10, position + 1)


def _positions(rank: str) -> tuple[int, ...]:
    return (13, 0) if rank == "A" else (RANKS.index(rank) + 1,)


def classify(cards: list[str]) -> dict | None:
    """The meld these cards form (ordered, with what each card stands for), or None."""
    jokers = [card for card in cards if is_joker(card)]
    real = [card for card in cards if not is_joker(card)]
    size = len(cards)
    if size < 3 or len(jokers) > len(real):
        return None
    ranks, suits = {card[1] for card in real}, {card[0] for card in real}
    if len(ranks) == 1 and len(suits) == len(real) and size <= 4:
        rank = real[0][1]
        ordered = sorted(real, key=_sort_key)
        return {
            "kind": "set", "cards": ordered + jokers,
            "faces": [card[:2] for card in ordered] + ["X" + rank] * len(jokers),
            "points": size * card_points(real[0]),
        }
    if len(suits) != 1 or len(ranks) != len(real) or size > 13:
        return None
    suit = real[0][0]
    # The highest window first: a joker at an open end counts upwards.
    for start in range(14 - size, -1, -1):
        window = range(start, start + size)
        placed = {}
        for card in real:
            position = next((p for p in _positions(card[1]) if p in window), None)
            if position is None:
                break
            placed[position] = card
        else:
            spare = iter(jokers)
            ordered = [placed[p] if p in placed else next(spare) for p in window]
            if any(is_joker(a) and is_joker(b) for a, b in zip(ordered, ordered[1:])):
                continue
            return {
                "kind": "run", "cards": ordered,
                "faces": [suit + ("A" if p in (0, 13) else RANKS[p - 1]) for p in window],
                "points": sum(_position_points(p) for p in window),
            }
    return None


def best_melds(hand: list[str], *, by_points: bool) -> tuple[int, int, list[list[str]]]:
    """(points, cards used, melds) of the best disjoint melds in a hand.

    Jokers are alike, so the search only counts them; this keeps it small enough
    to run for a bot while the table is locked.
    """
    real = [card for card in hand if not is_joker(card)]
    jokers = [card for card in hand if is_joker(card)]
    candidates: list[tuple[int, int, int]] = []  # (bitmask of real cards, jokers, points)

    def offer(indices: list[int], extra: int) -> None:
        meld = classify([real[i] for i in indices] + jokers[:extra])
        if meld:
            candidates.append((sum(1 << i for i in indices), extra, meld["points"]))

    for rank in RANKS:
        found = [i for i, card in enumerate(real) if card[1] == rank]
        for amount in (2, 3, 4):
            for chosen in combinations(found, amount):
                if len({real[i][0] for i in chosen}) == amount:
                    for extra in range(min(len(jokers), 4 - amount) + 1):
                        offer(list(chosen), extra)
    for suit in SUITS:
        at = {}
        for i, card in enumerate(real):
            if card[0] == suit:
                for position in _positions(card[1]):
                    at.setdefault(position, []).append(i)
        for size in range(3, 14):
            for start in range(15 - size):
                window = range(start, start + size)
                if (0 in window) and (13 in window):
                    continue
                present = [at[p] for p in window if p in at]
                missing = size - len(present)
                if missing <= len(jokers) and missing <= len(present):
                    # Either copy of a card may be the one that stays for another meld.
                    for index in range(2):
                        offer([group[index % len(group)] for group in present], missing)
    by_low: dict[int, list] = {}
    for mask, extra, points in candidates:
        by_low.setdefault(mask & -mask, []).append((mask, extra, points))

    def better(a: tuple, b: tuple) -> bool:
        return (a[0], a[1]) > (b[0], b[1]) if by_points else (a[1], a[0]) > (b[1], b[0])

    @lru_cache(maxsize=None)
    def solve(free: int, left: int) -> tuple[int, int, tuple]:
        if not free:
            return 0, 0, ()
        low = free & -free
        best = solve(free & ~low, left)
        for mask, extra, points in by_low.get(low, ()):
            if mask & free == mask and extra <= left:
                rest = solve(free & ~mask, left - extra)
                total = (rest[0] + points, rest[1] + bin(mask).count("1") + extra, ((mask, extra), *rest[2]))
                if better(total, best):
                    best = total
        return best

    points, used, chosen = solve((1 << len(real)) - 1, len(jokers))
    spare = iter(jokers)
    melds = [[card for i, card in enumerate(real) if mask >> i & 1] + [next(spare) for _ in range(extra)]
             for mask, extra in chosen]
    return points, used, melds


class Romme:
    title = "Rommé"

    def __init__(self, players: int, rng: random.Random, dealer: int = 0) -> None:
        if not MIN_PLAYERS <= players <= MAX_PLAYERS:
            raise ValueError("party_cards_seats_invalid")
        self.players = players
        self.rng = rng
        cards = deck()
        rng.shuffle(cards)
        self.hands = [sorted(cards[i * HAND_SIZE:(i + 1) * HAND_SIZE], key=_sort_key) for i in range(players)]
        self.stock = cards[players * HAND_SIZE:]
        self.pile = [self.stock.pop()]
        self.melds: list[dict] = []
        self.opened = [False] * players
        self.reshuffles = 0
        self.winner: int | None = None
        self.blocked = False
        self.hand_win = False
        self.log: list[dict] = []
        # The open discard can be knocked for until somebody takes it; never by who threw it.
        self.open_top = True
        self.discarder: int | None = None
        self.knocker: int | None = None
        self._begin((dealer + 1) % players)

    def _begin(self, seat: int) -> None:
        self.turn, self.phase = seat, "draw"
        self.drawn = self.taken = ""
        self.started_open = self.opened[seat]

    # -- state --------------------------------------------------------------
    @property
    def finished(self) -> bool:
        return self.winner is not None or self.blocked

    def current(self) -> int | None:
        return None if self.finished else self.turn

    def public_view(self) -> dict:
        return {
            "top": self.pile[-1] if self.pile else "", "stock": len(self.stock), "turn": self.current(),
            "phase": "done" if self.finished else self.phase, "counts": [len(hand) for hand in self.hands],
            "opened": list(self.opened), "first_meld": FIRST_MELD, "knocker": None if self.finished else self.knocker,
            "melds": [{key: meld[key] for key in ("kind", "cards", "faces", "owner")} for meld in self.melds],
            "winner": self.winner, "blocked": self.blocked, "hand_win": self.hand_win, "log": self.log[-8:],
            "hands": [list(hand) for hand in self.hands] if self.finished else None,
        }

    def private_view(self, seat: int) -> dict:
        mine = seat == self.turn
        return {"hand": list(self.hands[seat]), "drawn": self.drawn if mine else "", "taken": self.taken if mine else "",
                "can_knock": self.may_knock(seat)}

    def result(self) -> list[int]:
        """Penalty points per seat for this deal (the winner scores 0)."""
        factor = 2 if self.hand_win else 1
        return [sum(card_points(card) for card in hand) * factor for hand in self.hands]

    def summary(self) -> dict:
        return {"romme": {"winner": self.winner, "hand_win": self.hand_win, "blocked": self.blocked}}

    # -- moves --------------------------------------------------------------
    def apply(self, seat: int, move: dict) -> None:
        if self.finished:
            raise ValueError("party_cards_round_over")
        if move.get("type") == "knock":
            self._knock(seat)
            return
        if seat != self.turn:
            raise ValueError("party_cards_not_your_turn")
        kind = move.get("type")
        if kind == "draw":
            if self.phase != "draw":
                raise ValueError("party_cards_move_invalid")
            self._draw(seat, move.get("from", "stock"))
            return
        if kind not in ("meld", "layoff", "swap", "discard"):
            raise ValueError("party_cards_move_invalid")
        if self.phase != "play":
            raise ValueError("party_romme_draw_first")
        getattr(self, "_" + kind)(seat, move)

    def _note(self, seat: int, action: str, **extra) -> None:
        self.log.append({"seat": seat, "action": action, **extra})
        del self.log[:-20]

    def _give(self, seat: int, card: str) -> None:
        self.hands[seat].append(card)
        self.hands[seat].sort(key=_sort_key)

    def may_knock(self, seat: int) -> bool:
        # The stock must hold the knocker's two cards and the one the player on turn may still draw.
        if self.finished or seat in (self.turn, self.discarder) or not self.open_top or not self.pile:
            return False
        # After the player on turn, whoever knocked first has the claim.
        return len(self.stock) > KNOCK_CARDS and self.knocker is None

    def _knock(self, seat: int) -> None:
        if not self.may_knock(seat):
            raise ValueError("party_romme_no_knock")
        self._note(seat, "knock")
        if self.phase == "draw":
            self.knocker = seat  # the player on turn decides first
        else:
            self._claim(seat)

    def _claim(self, seat: int) -> None:
        card = self.pile.pop()
        self._give(seat, card)
        for _ in range(KNOCK_CARDS):
            self._give(seat, self.stock.pop())
        self.open_top, self.knocker = False, None
        self._note(seat, "claim", card=card)

    def _draw(self, seat: int, source: object) -> None:
        if source == "discard":
            # With one card left, the discard may not be what finishes the game.
            if not self.pile or len(self.hands[seat]) < 2:
                raise ValueError("party_cards_move_invalid")
            card = self.taken = self.pile.pop()
            self.open_top, self.knocker = False, None
            self._note(seat, "take", card=card)
        elif source == "stock":
            if not self.stock:
                self._reshuffle()
                if self.blocked:
                    self._note(seat, "blocked")
                    return
            card = self.stock.pop()
            self._note(seat, "draw")  # never the card: the log is public
        else:
            raise ValueError("party_cards_move_invalid")
        self._give(seat, card)
        self.drawn, self.phase = card, "play"
        if source == "stock" and self.knocker is not None:
            self._claim(self.knocker)

    def _reshuffle(self) -> None:
        self.reshuffles += 1
        if self.reshuffles > MAX_RESHUFFLES or len(self.pile) < 2:
            self.blocked = True
            return
        top = self.pile.pop()
        self.stock, self.pile = self.pile, [top]
        self.rng.shuffle(self.stock)

    def _held(self, seat: int, cards: object) -> list[str]:
        if (not isinstance(cards, list) or not cards or not all(isinstance(card, str) for card in cards)
                or len(set(cards)) != len(cards) or not set(cards) <= set(self.hands[seat])):
            raise ValueError("party_cards_move_invalid")
        return cards

    def _on_table(self, seat: int, move: dict) -> dict:
        if not self.opened[seat]:
            raise ValueError("party_romme_meld_first")
        index = move.get("meld")
        if type(index) is not int or not 0 <= index < len(self.melds):
            raise ValueError("party_cards_move_invalid")
        return self.melds[index]

    def _meld(self, seat: int, move: dict) -> None:
        groups = move.get("melds")
        if not isinstance(groups, list) or not groups or not all(isinstance(group, list) for group in groups):
            raise ValueError("party_cards_move_invalid")
        cards = self._held(seat, [card for group in groups for card in group])
        melds = [classify(group) for group in groups]
        if not all(melds):
            raise ValueError("party_romme_no_meld")
        if len(cards) >= len(self.hands[seat]):
            raise ValueError("party_romme_keep_one")
        points = sum(meld["points"] for meld in melds)
        if not self.opened[seat] and any(is_joker(card) for card in cards):
            raise ValueError("party_romme_first_joker")
        if not self.opened[seat] and points < FIRST_MELD:
            raise ValueError("party_romme_first_meld")
        self.hands[seat] = [card for card in self.hands[seat] if card not in cards]
        self.melds.extend({**meld, "owner": seat} for meld in melds)
        self.opened[seat] = True
        self._note(seat, "meld", points=points, count=len(cards))

    def _layoff(self, seat: int, move: dict) -> None:
        target = self._on_table(seat, move)
        card = self._held(seat, [move.get("card")])[0]
        if len(self.hands[seat]) < 2:
            raise ValueError("party_romme_keep_one")
        meld = classify(target["cards"] + [card])
        if not meld or meld["kind"] != target["kind"]:
            raise ValueError("party_romme_no_meld")
        target.update(meld)
        self.hands[seat].remove(card)
        self._note(seat, "layoff", card=card)

    def swappable(self, meld: dict, card: str) -> int | None:
        """Where ``card`` can take the place of a joker in ``meld``."""
        if is_joker(card):
            return None
        for place, (held, face) in enumerate(zip(meld["cards"], meld["faces"])):
            if not is_joker(held):
                continue
            if meld["kind"] == "run" and face == card[:2]:
                return place
            if (meld["kind"] == "set" and len(meld["cards"]) == 4 and face[1] == card[1]
                    and card[0] not in {f[0] for f in meld["faces"]}):
                return place
        return None

    def _swap(self, seat: int, move: dict) -> None:
        target = self._on_table(seat, move)
        card = self._held(seat, [move.get("card")])[0]
        place = self.swappable(target, card)
        if place is None:
            raise ValueError("party_romme_no_meld")
        joker = target["cards"][place]
        target["cards"] = [*target["cards"][:place], card, *target["cards"][place + 1:]]
        target["faces"] = [*target["faces"][:place], card[:2], *target["faces"][place + 1:]]
        self.hands[seat].remove(card)
        self._give(seat, joker)
        self._note(seat, "swap", card=card)

    def _discard(self, seat: int, move: dict) -> None:
        card = self._held(seat, [move.get("card")])[0]
        if card == self.taken and len(self.hands[seat]) > 1:
            raise ValueError("party_romme_same_card")
        if is_joker(card) and any(not is_joker(c) and c != self.taken for c in self.hands[seat]):
            raise ValueError("party_romme_joker_discard")
        self.hands[seat].remove(card)
        self.pile.append(card)
        self.open_top, self.discarder, self.knocker = True, seat, None
        self._note(seat, "discard", card=card)
        if self.hands[seat]:
            self._begin((seat + 1) % self.players)
            return
        self.winner, self.hand_win = seat, not self.started_open
        self._note(seat, "win", hand=self.hand_win)

    # -- bot ----------------------------------------------------------------
    def _extension(self, seat: int, hand: list[str]) -> dict | None:
        """A card of ``hand`` that fits a meld on the table, jokers last."""
        for card in sorted(hand, key=is_joker):
            for index, meld in enumerate(self.melds):
                grown = classify(meld["cards"] + [card])
                if grown and grown["kind"] == meld["kind"]:
                    return {"type": "layoff", "card": card, "meld": index}
        return None

    def bot_move(self, seat: int) -> dict:
        """One legal move from wherever the turn stands (a bot may take over mid-turn)."""
        hand = self.hands[seat]
        if self.phase == "draw":
            if self.opened[seat] and self.pile and len(hand) > 1:
                top = self.pile[-1]
                if self._extension(seat, [top]) or (
                        best_melds(hand + [top], by_points=False)[1] > best_melds(hand, by_points=False)[1]):
                    return {"type": "draw", "from": "discard"}
            return {"type": "draw", "from": "stock"}
        usable = hand if self.opened[seat] else [card for card in hand if not is_joker(card)]
        points, used, melds = best_melds(usable, by_points=not self.opened[seat])
        if used == len(hand):
            melds = _keep_one(melds)
            points = sum(classify(group)["points"] for group in melds)
        if melds and (self.opened[seat] or points >= FIRST_MELD):
            return {"type": "meld", "melds": melds}
        if self.opened[seat]:
            move = self._extension(seat, hand) if len(hand) > 1 else None
            if move:
                return move
            for card in hand:
                for index, meld in enumerate(self.melds):
                    if self.swappable(meld, card) is not None:
                        return {"type": "swap", "card": card, "meld": index}
        return {"type": "discard", "card": self._spare_card(hand)}

    def _spare_card(self, hand: list[str]) -> str:
        """The card with the fewest partners; among those the most expensive."""
        def partners(card: str) -> int:
            position = RANKS.index(card[1])
            return sum(
                other != card and not is_joker(other) and (
                    (other[1] == card[1] and other[0] != card[0])
                    or (other[0] == card[0] and 0 < abs(RANKS.index(other[1]) - position) <= 2))
                for other in hand)

        allowed = [card for card in hand if card != self.taken] or list(hand)
        plain = [card for card in allowed if not is_joker(card)] or allowed
        if is_joker(plain[0]):
            return plain[0]
        return min(plain, key=lambda card: (partners(card), -card_points(card), card))


def _keep_one(melds: list[list[str]]) -> list[list[str]]:
    """The same melds with a card left to discard: shorten one, else hold one back."""
    for index, group in enumerate(melds):
        for card in group:
            rest = [other for other in group if other != card]
            if not is_joker(card) and classify(rest):
                return [*melds[:index], rest, *melds[index + 1:]]
    return melds[1:]


def _sort_key(card: str) -> tuple[int, int, str]:
    if is_joker(card):
        return len(SUITS), 0, card
    return SUITS.index(card[0]), RANKS.index(card[1]), card
