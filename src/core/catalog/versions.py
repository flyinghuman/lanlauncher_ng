"""Game version comparison: an update exists only when the offered version is newer."""

from __future__ import annotations

import re

_TOKEN = re.compile(r"\d+|[A-Za-z]+")


def _key(version: str) -> list[tuple[int, int | str]]:
    # Digit runs compare as numbers (20251025 < 20260201, 1.9 < 1.10); letter runs as text
    # and after numbers, so "1.2" < "1.2a". Separators carry no order.
    return [
        (0, int(token)) if token.isdigit() else (1, token.lower())
        for token in _TOKEN.findall(version)
    ]


def version_is_newer(available: object, installed: object) -> bool:
    """True if `available` is a newer version than `installed`.

    Missing versions never signal an update. Versions that cannot be ordered (no digits or
    letters) fall back to "different means newer", the earlier behavior.
    """
    offered = str(available or "").strip()
    current = str(installed or "").strip()
    if not offered or not current or offered == current:
        return False
    offered_key, current_key = _key(offered), _key(current)
    if not offered_key or not current_key:
        return True
    return offered_key > current_key
