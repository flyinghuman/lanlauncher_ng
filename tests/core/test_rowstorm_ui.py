"""Small pure helpers of the Rowstorm window (LLNG-379)."""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path

SCRIPT = r"""
const assert = require("assert");
const U = require(process.argv[2]);
const players = [{ client_id: "a", slot: 1 }, { client_id: "b", slot: 3 }];
// All ten places are always there (LLNG-403): the nine others next to the own field.
assert.deepEqual(U.opponentSlots(players, "b").map((s) => s.slot), [1, 2, 4, 5, 6, 7, 8, 9, 10]);
assert.deepEqual(U.opponentSlots(players, "b").map((s) => s.player?.client_id || ""), ["a", "", "", "", "", "", "", "", ""]);
assert.equal(U.opponentSlots([], "b").length, 10);
assert.deepEqual(U.opponentSlots(players, "spectator").slice(0, 3).map((s) => s.player?.client_id || ""), ["a", "", "b"]);
// The tenth place uses the key 0.
assert.deepEqual([U.slotKey(9), U.slotKey(10), U.slotOfKey("0"), U.slotOfKey("7"), U.slotOfKey("x")], ["9", "0", 10, 7, 0]);
assert.deepEqual(U.logEntry("lines", { count: 2, from: "Bo" }), { key: "ui.rowstorm_log_lines", params: { n: 2, from: "Bo" } });
assert.deepEqual(U.logEntry("special", { kind: "n", to: "Bo", from: "Bo" }).params, { special: "n", to: "Bo", from: "Bo" });
const done = { status: "finished", players: [{ name: "Bo", place: 2 }, { name: "Ada", place: 1 }] };
assert.deepEqual(U.ranking(done).map((p) => p.name), ["Ada", "Bo"]);
assert.deepEqual([U.ranking({ ...done, stopped: true }), U.ranking({ ...done, status: "running" }), U.ranking(null)], [[], [], []]);
"""


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class RowstormWindowTests(unittest.TestCase):
    def test_helpers(self) -> None:
        source = Path("src/frontend/app/minigames/rowstorm-ui.js").resolve()
        result = subprocess.run(
            ["node", "-", str(source)], input=SCRIPT, capture_output=True, text=True, timeout=30, check=False
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_paused_window_keeps_reporting(self) -> None:
        # LLNG-405: the report every two seconds shows where the round runs that the player is there.
        source = Path("src/frontend/app/minigames/rowstorm-ui.js").read_text(encoding="utf-8")
        frozen = source.split("function loop()", 1)[1].split("return;", 1)[0]
        self.assertIn("if (online() && !run.reported && now - run.sentAt >= 2000) sendUpdate(now);", frozen)

    def test_every_special_has_texts_in_both_languages(self) -> None:
        for language in ("en", "de"):
            texts = Path(f"src/frontend/app/locales/{language}/ui.json").read_text(encoding="utf-8")
            for code in "abcglnopqrsz":
                self.assertIn(f'"ui.rowstorm_special_{code}"', texts)
                self.assertIn(f'"ui.rowstorm_info_{code}"', texts)


if __name__ == "__main__":
    unittest.main()
