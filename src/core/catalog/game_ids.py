"""Game ids become folder names, so they must never leave the library (LLNG-455)."""

from __future__ import annotations


def is_safe_game_id(game_id: object) -> bool:
    """One plain path component: not empty, no separators, not only dots.

    Windows drops trailing dots and spaces, so ``name.`` or ``..`` followed by a space
    would address another folder than the id says.
    """
    text = str(game_id or "")
    if not text or len(text) > 128 or text != text.strip() or text.endswith("."):
        return False
    return not any(char in "/\\:\0" for char in text)
