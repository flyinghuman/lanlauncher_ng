"""Pause, stop and reset for the minigames (LLNG-387).

Every game keeps the same few fields in its round dict (see ``fresh``) and
asks these helpers how to treat them. While a round is paused, and for a
short moment after it resumes, the simulation stands still; the timestamps
a game names in ``shift`` move on by the paused time, so serve holds and
countdowns continue where they were.
"""

from __future__ import annotations

from collections.abc import Iterable

# Players get a moment to put their hands back on the keys.
RESUME_SECONDS = 1.5


def fresh() -> dict:
    return {"paused_at": None, "paused_by": "", "resume_at": 0.0, "stopped": False}


def paused(game: dict) -> bool:
    return game["paused_at"] is not None


def frozen(game: dict, now: float) -> bool:
    """True while nothing may move: paused, or still in the resume delay."""
    return paused(game) or now < game["resume_at"]


def set_paused(game: dict, pause: bool, now: float, name: str = "", *, shift: Iterable[str] = (),
               resume_delay: float = RESUME_SECONDS) -> bool:
    """Pause or resume; False when the round already was in that state."""
    if pause == paused(game):
        return False
    if pause:
        game["paused_at"] = now
        game["paused_by"] = name
        return True
    game["resume_at"] = now + resume_delay
    held = game["resume_at"] - game["paused_at"]
    for key in shift:
        game[key] += held
    game["paused_at"] = None
    game["paused_by"] = ""
    return True


def newer_input(player: dict, payload: dict) -> bool:
    """False for held keys that arrive after a newer report of the same player.

    Every key change is its own request, and two requests can overtake each other
    on the way: a "pressed" that arrives after its "released" would leave the key
    down until the next change. Windows number their reports (``seq``, growing);
    reports without a number (older windows) always count.
    """
    seq = payload.get("seq")
    if type(seq) is not int:
        return True
    if seq <= player.get("input_seq", 0):
        return False
    player["input_seq"] = seq
    return True


def clear(game: dict, *, stopped: bool = False) -> None:
    game.pop("result_players", None)
    game.update(fresh(), stopped=stopped)


# -- the open lobby after a round (LLNG-652) ---------------------------------
# A finished round stays "finished", so that its result can be read and entered,
# while people already come and go for the next one.
def keep_result(game: dict) -> None:
    """Call before a finished round's players change: the result stays as it was."""
    if game["status"] == "finished" and "result_players" not in game:
        game["result_players"] = {key: dict(player) for key, player in game["players"].items()}


def result_players(game: dict) -> dict:
    return game.get("result_players") or game["players"]


def mark_gone(game: dict, client_id: str, why: str) -> None:
    """Somebody who left ("left") or lost the connection ("offline") mid-game.

    Their seat plays on; who lost the connection and is still away when the next
    round begins gives it up. A host hands over at once, so that somebody can still start that round.
    """
    game["players"][client_id]["gone"] = why
    if game["creator_id"] == client_id:
        others = [key for key, player in game["players"].items() if not player.get("bot") and not player.get("gone")]
        if others:
            game["creator_id"] = others[0]


def staying(game: dict, is_online) -> dict:
    """The players of the next round: all but those who lost the connection and did not come back.

    Changes nothing, so that the caller can still refuse to start.
    """
    return {key: player for key, player in game["players"].items()
            if player.get("gone") != "offline" or is_online(key)}


def seat(game: dict, players: dict) -> None:
    """Take over the result of ``staying`` as the next round begins."""
    for player in players.values():
        player.pop("gone", None)
    game["players"] = players
    if game["creator_id"] not in players:
        game["creator_id"] = next((key for key, player in players.items() if not player.get("bot")), game["creator_id"])



def view(game: dict, now: float) -> dict:
    resume = 0.0 if paused(game) else max(0.0, game["resume_at"] - now)
    # Whether the finished round was a duel between two people, whoever has come or gone since.
    last = result_players(game) if isinstance(game.get("players"), dict) else {}
    duel = len(last) == 2 and not any(player.get("bot") for player in last.values())
    return {
        **({"duel": duel} if last else {}),
        "paused": paused(game), "paused_by": game["paused_by"], "resume_ms": round(resume * 1000),
        "stopped": game["stopped"],
    }
