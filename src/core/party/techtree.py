"""Upgrade trees of the cooperative minigames (LLNG-532).

A player earns a tree point for every won round of Bulwark or Swarm Watch and
spends it between rounds on a node of the game's tree; a node unlocks a tower
or a weapon for that player for good. The progress belongs to the player
(``client_id``) and is kept in a small JSON file next to the other party data,
so it survives rematches and a restart of the launcher.

The trees themselves are data in the rules modules of the games: a tuple of
nodes ``{"id", "branch", "tier", "requires", "unlocks": (kind, name)}``.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Iterable

FILE_NAME = "techtree.json"
# Points a player may hold at most; nobody needs more than the tree is worth.
MAX_POINTS = 99


class TechTreeError(ValueError):
    """The message is a stable backend key."""


def node_of(tree: Iterable[dict], node_id: object) -> dict | None:
    return next((node for node in tree if node["id"] == node_id), None)


def unlocked_names(tree: Iterable[dict], owned: Iterable[str], kind: str) -> set[str]:
    """What the unlocked nodes of ``kind`` ("structure", "weapon", "turret") give."""
    have = set(owned)
    return {node["unlocks"][1] for node in tree if node["id"] in have and node["unlocks"][0] == kind}


def gated_names(tree: Iterable[dict], kind: str) -> set[str]:
    """Everything of ``kind`` that is locked until some node unlocks it."""
    return {node["unlocks"][1] for node in tree if node["unlocks"][0] == kind}


class TechStore:
    """Points and unlocked nodes per game and player; ``path`` None keeps it in memory only."""

    def __init__(self, directory: Path | None = None) -> None:
        self._path = Path(directory) / FILE_NAME if directory is not None else None
        self._lock = threading.RLock()
        self._data: dict[str, dict[str, dict]] = {}
        self._load()

    def _load(self) -> None:
        if self._path is None:
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(raw, dict):
            return
        for game, players in raw.items():
            if not isinstance(players, dict):
                continue
            for client_id, entry in players.items():
                if not isinstance(entry, dict):
                    continue
                points = entry.get("points")
                nodes = entry.get("unlocked")
                self._data.setdefault(str(game), {})[str(client_id)] = {
                    "points": max(0, min(MAX_POINTS, points)) if type(points) is int else 0,
                    "unlocked": [str(node) for node in nodes] if isinstance(nodes, list) else [],
                }

    def _save(self) -> None:
        if self._path is None:
            return
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            handle, temp = tempfile.mkstemp(dir=self._path.parent, prefix=".techtree-", suffix=".tmp")
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                json.dump(self._data, stream, indent=1, sort_keys=True)
            os.replace(temp, self._path)
        except OSError:
            # Losing a tree point is no reason to stop a running game.
            return

    def _entry(self, game: str, client_id: str) -> dict:
        return self._data.setdefault(game, {}).setdefault(client_id, {"points": 0, "unlocked": []})

    def points(self, game: str, client_id: str) -> int:
        with self._lock:
            return self._data.get(game, {}).get(client_id, {}).get("points", 0)

    def unlocked(self, game: str, client_id: str) -> list[str]:
        with self._lock:
            return list(self._data.get(game, {}).get(client_id, {}).get("unlocked", []))

    def award(self, game: str, client_ids: Iterable[str], points: int = 1) -> None:
        with self._lock:
            for client_id in client_ids:
                entry = self._entry(game, client_id)
                entry["points"] = min(MAX_POINTS, entry["points"] + points)
            self._save()

    def unlock(self, game: str, client_id: str, tree: tuple[dict, ...], node_id: object) -> dict:
        """Spend a point on a node whose predecessor is unlocked; returns the node."""
        node = node_of(tree, node_id)
        if node is None:
            raise TechTreeError("party_techtree_unknown")
        with self._lock:
            entry = self._entry(game, client_id)
            if node["id"] in entry["unlocked"]:
                raise TechTreeError("party_techtree_known")
            if node["requires"] and node["requires"] not in entry["unlocked"]:
                raise TechTreeError("party_techtree_requires")
            if entry["points"] < 1:
                raise TechTreeError("party_techtree_no_points")
            entry["points"] -= 1
            entry["unlocked"].append(node["id"])
            self._save()
        return node


_shared = TechStore(None)


def configure(directory: Path | None) -> TechStore:
    """The store every engine of this process uses; the hub points it at its state folder."""
    global _shared
    _shared = TechStore(directory)
    return _shared


def shared() -> TechStore:
    return _shared
