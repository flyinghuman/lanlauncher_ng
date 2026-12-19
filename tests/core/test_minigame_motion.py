"""Minigame drawing: shots that must not freeze the picture, and even motion (LLNG-482/483)."""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path

MINIGAMES = Path("src/frontend/app/minigames")

SCRIPT = r"""
const assert = require("assert");
const dir = process.argv[2];
const Arcfall = require(`${dir}/arcfall-ui.js`);
const Controls = require(`${dir}/controls.js`);
const Pulse = require(`${dir}/pulseball-physics.js`);

// A frame can carry a time stamp from just before the shot arrived.
const shot = { path: [[10, 20], [30, 40]], sample_ms: 33.333 };
assert.deepEqual(Arcfall.shotAt(shot, -3).main, { x: 10, y: 20, done: false, index: 0 });

// Steady motion is drawn where it is; a small correction fades in, a large one is taken at once.
const shown = new Map();
assert.deepEqual(Controls.follow(shown, 1, 0, 0, 100, 0, 1000), [0, 0]);
assert.ok(Math.abs(Controls.follow(shown, 1, 1.6, 0, 100, 0, 1016)[0] - 1.6) < 1e-9);
const eased = Controls.follow(shown, 1, 13.2, 0, 100, 0, 1032)[0];
assert.ok(eased > 3.2 && eased < 13.2, `${eased}`);
assert.deepEqual(Controls.follow(shown, 1, 500, 0, 100, 0, 1048), [500, 0]);

// The ball moves a little every few milliseconds, not only every 1/120 second.
const ball = { x: 100, y: 300, vx: 240, vy: 0, frozen: false };
const xs = [0.012, 0.014, 0.016].map((seconds) => Pulse.extrapolateBall(ball, seconds).x);
assert.ok(xs[0] < xs[1] && xs[1] < xs[2], `${xs}`);
"""


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class MinigameMotionTests(unittest.TestCase):
    def test_shots_and_motion(self) -> None:
        result = subprocess.run(["node", "-", str(MINIGAMES.resolve())], input=SCRIPT, capture_output=True,
                                text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_drawing_error_cannot_stop_the_animation(self) -> None:
        for game in ("arcfall", "pulseball", "skidfire"):
            source = (MINIGAMES / f"{game}-ui.js").read_text(encoding="utf-8")
            frame = source.split("function frame(now) {", 1)[1].split("function ensureLoop", 1)[0]
            self.assertLess(frame.index("window.requestAnimationFrame(frame)"), frame.index("draw(now)"), game)


if __name__ == "__main__":
    unittest.main()
