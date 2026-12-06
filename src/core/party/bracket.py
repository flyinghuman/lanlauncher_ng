"""Tournament schedules and their derived state (LLNG-346).

A tournament stores only its seeding order and the entered results. Who plays
whom, byes, progress and standings are computed from those two, so a corrected
result can never leave the bracket inconsistent.
"""

from __future__ import annotations

from dataclasses import dataclass

# A slot is ("seed", position), ("winner", match_id), ("loser", match_id) or ("bye", None).
Slot = tuple[str, object]
BYE = "bye"
FORMATS = ("single", "double", "round_robin")


@dataclass(frozen=True)
class Match:
    id: str
    bracket: str  # "w" winners, "l" losers, "f" grand final, "r" round robin
    round: int
    stage: int  # order in which matches become due; later stages rank higher
    a: Slot
    b: Slot


def seed_order(size: int) -> list[int]:
    """Positions of a bracket of ``size`` so that the best seeds meet last."""
    order = [0]
    while len(order) < size:
        total = len(order) * 2 - 1
        order = [position for seed in order for position in (seed, total - seed)]
    return order


def _winners_bracket(count: int) -> list[list[Match]]:
    size = 2
    while size < count:
        size *= 2
    slots: list[Slot] = [("seed", seed) if seed < count else (BYE, None) for seed in seed_order(size)]
    rounds: list[list[Match]] = []
    number = 1
    while len(slots) > 1:
        matches = [
            Match(f"w{number}-{index + 1}", "w", number, 0, slots[2 * index], slots[2 * index + 1])
            for index in range(len(slots) // 2)
        ]
        rounds.append(matches)
        slots = [("winner", match.id) for match in matches]
        number += 1
    return rounds


def _staged(matches: list[Match], stage: int) -> list[Match]:
    return [Match(m.id, m.bracket, m.round, stage, m.a, m.b) for m in matches]


def build_matches(format_name: str, count: int) -> list[Match]:
    """All matches of a tournament with ``count`` entrants, in playing order."""
    if format_name == "round_robin":
        return _round_robin(count)
    winners = _winners_bracket(count)
    if format_name == "single":
        return [match for stage, matches in enumerate(winners) for match in _staged(matches, stage)]
    result = _staged(winners[0], 0)
    losers: list[Slot] = [("loser", match.id) for match in winners[0]]
    stage, number = 1, 1

    def add_losers(pairs: list[tuple[Slot, Slot]]) -> list[Slot]:
        nonlocal stage, number
        matches = [Match(f"l{number}-{i + 1}", "l", number, stage, a, b) for i, (a, b) in enumerate(pairs)]
        result.extend(matches)
        stage += 1
        number += 1
        return [("winner", match.id) for match in matches]

    survivors = add_losers([(losers[2 * i], losers[2 * i + 1]) for i in range(len(losers) // 2)])
    for index, matches in enumerate(winners[1:], start=1):
        result.extend(_staged(matches, stage))
        stage += 1
        # Reversed, so the same two do not meet again right away.
        dropped: list[Slot] = [("loser", match.id) for match in reversed(matches)]
        survivors = add_losers(list(zip(survivors, dropped)))
        if index < len(winners) - 1:
            survivors = add_losers([(survivors[2 * i], survivors[2 * i + 1]) for i in range(len(survivors) // 2)])
    final = Match("f1", "f", 1, stage, ("winner", winners[-1][0].id), survivors[0])
    # Played only if the finalist from the losers bracket wins the first final.
    reset = Match("f2", "f", 2, stage + 1, ("winner", "f1"), ("loser", "f1"))
    return [*result, final, reset]


def _round_robin(count: int) -> list[Match]:
    # Circle method: one position stays, the others rotate.
    players: list[int | None] = list(range(count)) + ([None] if count % 2 else [])
    half = len(players) // 2
    matches: list[Match] = []
    for number in range(1, len(players)):
        index = 0
        for a, b in zip(players[:half], reversed(players[half:])):
            if a is not None and b is not None:
                index += 1
                matches.append(Match(f"r{number}-{index}", "r", number, number, ("seed", a), ("seed", b)))
        players = [players[0], players[-1], *players[1:-1]]
    return matches


def resolve(matches: list[Match], seeds: list[str], results: dict[str, dict]) -> dict[str, dict]:
    """Current state of every match.

    ``a``/``b`` are entrant ids, ``BYE`` or None while unknown. ``status`` is
    waiting, ready, done, bye or skipped.
    """
    states: dict[str, dict] = {}

    def side(slot: Slot) -> str | None:
        kind, value = slot
        if kind == BYE:
            return BYE
        if kind == "seed":
            return seeds[value]  # type: ignore[index]
        return states[value][kind]  # type: ignore[index]

    for match in matches:
        a, b = side(match.a), side(match.b)
        state = {"a": a, "b": b, "winner": None, "loser": None, "status": "waiting", "score_a": None, "score_b": None}
        states[match.id] = state
        if match.id == "f2":
            first = states["f1"]
            if first["status"] == "done" and first["winner"] == first["a"]:
                state.update(a=None, b=None, status="skipped")
                continue
            if first["status"] != "done":
                state.update(a=None, b=None)
                continue
        if a is None or b is None:
            continue
        if BYE in (a, b):
            state.update(status="bye", winner=b if a == BYE else a, loser=BYE)
            continue
        result = results.get(match.id)
        if result is None:
            state["status"] = "ready"
            continue
        state.update(score_a=result["a"], score_b=result["b"], status="done")
        if result["a"] != result["b"]:
            a_won = result["a"] > result["b"]
            state.update(winner=a if a_won else b, loser=b if a_won else a)
    return states


def is_complete(matches: list[Match], states: dict[str, dict]) -> bool:
    return all(states[match.id]["status"] in ("done", "bye", "skipped") for match in matches)


def dependants(matches: list[Match], match_id: str) -> set[str]:
    """Every match whose players follow from the result of ``match_id``."""
    found = {match_id}
    for match in matches:
        if any(kind in ("winner", "loser") and value in found for kind, value in (match.a, match.b)):
            found.add(match.id)
    return found - {match_id}


def standings(format_name: str, matches: list[Match], seeds: list[str], states: dict[str, dict]) -> list[dict]:
    """Table of all entrants, best first, with shared ranks for equal records."""
    rows = {
        entrant: {"entrant": entrant, "played": 0, "wins": 0, "draws": 0, "losses": 0, "scored": 0, "conceded": 0}
        for entrant in seeds
    }
    lost_at: dict[str, int] = {}
    for match in matches:
        state = states[match.id]
        if state["status"] != "done":
            continue
        for me, mine, theirs in (("a", "score_a", "score_b"), ("b", "score_b", "score_a")):
            row = rows[state[me]]
            row["played"] += 1
            row["scored"] += state[mine]
            row["conceded"] += state[theirs]
            if state[mine] > state[theirs]:
                row["wins"] += 1
            elif state[mine] < state[theirs]:
                row["losses"] += 1
                lost_at[state[me]] = match.stage
            else:
                row["draws"] += 1
    if format_name == "round_robin":
        for row in rows.values():
            row["points"] = 3 * row["wins"] + row["draws"]

        def key(row: dict) -> tuple:
            return (-row["points"], row["conceded"] - row["scored"], -row["scored"])

    else:
        lives = 2 if format_name == "double" else 1
        champion = None
        if matches and is_complete(matches, states):
            last = next(m for m in reversed(matches) if states[m.id]["status"] == "done")
            champion = states[last.id]["winner"]

        def key(row: dict) -> tuple:
            entrant = row["entrant"]
            if entrant == champion:
                return (0, 0)
            # Still in the race first, then by how late they dropped out.
            if row["losses"] < lives and champion is None:
                return (1, 0)
            return (2, -lost_at.get(entrant, 0))

    ordered = sorted(rows.values(), key=key)
    for index, row in enumerate(ordered):
        previous = ordered[index - 1] if index else None
        row["rank"] = previous["rank"] if previous is not None and key(previous) == key(row) else index + 1
    return ordered
