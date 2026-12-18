"""Busy game tiles are refreshed one at a time (LLNG-471), run through Node."""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "src" / "frontend" / "app"

SCRIPT = r"""
const assert = require("assert");
const P = require(process.argv[1]);

assert.equal(P.isBusy(undefined), false);
assert.equal(P.isBusy({ install_state: "installing" }), true);
assert.equal(P.isBusy({ install_state: "downloading", progress_percent: 0 }), true);
assert.equal(P.isBusy({ active: true, progress_percent: 40 }), true);
assert.equal(P.isBusy({ active: true, progress_percent: 100, install_state: "installed" }), false);
assert.equal(P.isBusy({ active: false, progress_percent: 40 }), false);

const statuses = { a: { install_state: "installing" }, b: { active: true, progress_percent: 5 }, c: {} };
const asked = new Map();
const ask = (now) => {
  const id = P.next(["a", "b", "c"], statuses, asked, now);
  if (id) asked.set(id, now);
  return id;
};
// One per tick, the longest waiting first, and none again before its time.
assert.deepEqual([0, 500, 1000, 1500, 2000, 2500].map(ask), ["a", "b", null, null, "a", "b"]);
assert.equal(P.next(["c"], statuses, asked, 9000), null);
"""


class TilePollTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_picks_one_busy_tile_at_a_time(self) -> None:
        result = subprocess.run(
            ["node", "-e", SCRIPT, str((APP / "tile-poll.js").resolve())],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_page_loads_the_module_before_the_app(self) -> None:
        html = (APP / "index.html").read_text(encoding="utf-8")
        self.assertLess(html.index('src="/app/tile-poll.js"'), html.index('src="/app/app.js"'))

    def test_detail_console_follows_the_newest_line(self) -> None:
        app_js = (APP / "app.js").read_text(encoding="utf-8")
        self.assertIn("el.startGameConsole.scrollTop = el.startGameConsole.scrollHeight;", app_js)


if __name__ == "__main__":
    unittest.main()
