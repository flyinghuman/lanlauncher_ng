"""Tiles and the detail view after a game was deleted or another one chosen (LLNG-611)."""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "src" / "frontend" / "app"

SCRIPT = r"""
const assert = require("assert");
const poll = require(process.argv[1]);
const forgotten = new Map([["stk", 100]]);
assert.strictEqual(poll.outdated(forgotten, "stk", 90), true);
assert.strictEqual(poll.outdated(forgotten, "stk", 110), false);
assert.strictEqual(poll.outdated(forgotten, "other", 90), false);
console.log("ok");
"""


class GameRemovalTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_answers_from_before_the_removal_are_dropped(self) -> None:
        result = subprocess.run(["node", "-e", SCRIPT, str(APP / "tile-poll.js")],
                                capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_the_window_forgets_status_and_checks_whose_answer_it_applies(self) -> None:
        script = (APP / "app.js").read_text(encoding="utf-8")
        self.assertEqual(script.count("forgetGameStatus(gameId"), 4, "definition, two deletes and removed downloads")
        self.assertIn("state.selectedGameId !== gameId || request < appliedSyncRequest", script)
        # An empty version from the server replaces a wrong one instead of being ignored.
        self.assertIn("result.installed_version ??", script)


if __name__ == "__main__":
    unittest.main()
