"""The shared store of the upgrade trees (LLNG-532)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.core.party import techtree

TREE = (
    {"id": "a1", "branch": "a", "tier": 1, "requires": "", "unlocks": ("structure", "mortar")},
    {"id": "a2", "branch": "a", "tier": 2, "requires": "a1", "unlocks": ("weapon", "rail")},
)


class TechStoreTests(unittest.TestCase):
    def test_points_unlocks_and_the_order_of_a_chain(self) -> None:
        store = techtree.TechStore(None)
        with self.assertRaises(techtree.TechTreeError):
            store.unlock("g", "p", TREE, "a1")
        store.award("g", ["p"])
        with self.assertRaises(techtree.TechTreeError) as raised:
            store.unlock("g", "p", TREE, "a2")
        self.assertEqual(str(raised.exception), "party_techtree_requires")
        store.unlock("g", "p", TREE, "a1")
        self.assertEqual((store.points("g", "p"), store.unlocked("g", "p")), (0, ["a1"]))
        self.assertEqual(techtree.unlocked_names(TREE, ["a1"], "structure"), {"mortar"})
        self.assertEqual(techtree.unlocked_names(TREE, ["a1"], "weapon"), set())
        self.assertEqual(store.points("other", "p"), 0, "the games keep their own books")

    def test_progress_survives_a_restart_and_a_broken_file_is_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store = techtree.TechStore(Path(folder))
            store.award("g", ["p"], 2)
            store.unlock("g", "p", TREE, "a1")
            again = techtree.TechStore(Path(folder))
            self.assertEqual((again.points("g", "p"), again.unlocked("g", "p")), (1, ["a1"]))
            (Path(folder) / techtree.FILE_NAME).write_text("{not json", encoding="utf-8")
            self.assertEqual(techtree.TechStore(Path(folder)).points("g", "p"), 0)
            (Path(folder) / techtree.FILE_NAME).write_text(json.dumps({"g": {"p": {"points": "x", "unlocked": 3}}}), encoding="utf-8")
            self.assertEqual(techtree.TechStore(Path(folder)).unlocked("g", "p"), [])


if __name__ == "__main__":
    unittest.main()
