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
    game.update(fresh(), stopped=stopped)


def view(game: dict, now: float) -> dict:
    resume = 0.0 if paused(game) else max(0.0, game["resume_at"] - now)
    return {
        "paused": paused(game), "paused_by": game["paused_by"], "resume_ms": round(resume * 1000),
        "stopped": game["stopped"],
    }
