"""Even scrolling of the traffic history in the top bar (LLNG-404), run through Node."""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path

APP = Path("src/frontend/app")

SCRIPT = r"""
const assert = require("assert");
const motion = require(process.argv[1]);
const near = (a, b, text) => assert.ok(Math.abs(a - b) < 1e-6, `${text}: ${a} != ${b}`);

// A new sample waits one step outside the right edge; nothing jumps when it arrives.
const m = motion.create();
const before = motion.layout(200, m.lag, 600, 6);
motion.sample(m, 1000);
assert.strictEqual(m.lag, 1);
const after = motion.layout(201, m.lag, 600, 6);
near(after.x(200), 606, "the new sample starts outside");
near(after.x(199), before.x(199), "the older ones stay where they were");

// It slides in evenly and is in place after one interval.
let last = after.x(200);
for (let frame = 0; frame < 45; frame += 1) {
  motion.advance(m, 33);
  const x = motion.layout(201, m.lag, 600, 6).x(200);
  assert.ok(x <= last && last - x < 0.2, `even steps: ${last} -> ${x}`);
  last = x;
}
motion.advance(m, 100);
assert.strictEqual(m.lag, 0);
near(motion.layout(201, m.lag, 600, 6).x(200), 600, "newest at the right edge");

// The pace follows the measured distance between samples.
motion.sample(m, 4000);
assert.ok(m.interval > motion.DEFAULT_INTERVAL_MS, "slower samples slow the scroll");
const slow = m.interval;
motion.sample(m, 4010);
assert.strictEqual(m.interval, slow, "a doubled call does not count as a pace");

// Several waiting samples are caught up faster, and never more than a few.
for (let n = 0; n < 10; n += 1) motion.sample(m, 5000 + n);
assert.strictEqual(m.lag, motion.MAX_LAG);
const behind = m.lag;
motion.advance(m, 100);
assert.ok(behind - m.lag > 100 / m.interval, "faster than one sample per interval");

// A short history stays stretched over the full width while a sample slides in.
const short = motion.layout(5, 1, 600, 6);
near(short.x(0), 0, "oldest at the left edge");
near(short.x(3), 600, "previous newest at the right edge");
assert.ok(short.x(4) > 600);
assert.ok(Number.isFinite(motion.layout(2, 1, 600, 6).x(1)) && Number.isFinite(motion.layout(1, 1, 600, 6).x(0)));

// The scale eases to a new peak and ends exactly on it.
const s = motion.create();
assert.strictEqual(motion.easeMax(s, 100, 0), 100, "the first value is taken as it is");
const part = motion.easeMax(s, 1000, 33);
assert.ok(part > 100 && part < 1000);
for (let frame = 0; frame < 120; frame += 1) motion.easeMax(s, 1000, 33);
assert.strictEqual(s.max, 1000);
motion.sample(s, 1);
motion.settle(s, 50);
assert.deepStrictEqual([s.lag, s.max], [0, 50]);
"""


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class TrafficMotionScriptTests(unittest.TestCase):
    def test_scrolling_and_scale(self) -> None:
        path = str((APP / "traffic-motion.js").resolve())
        result = subprocess.run(["node", "-e", SCRIPT, path], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


class TrafficMotionWiringTests(unittest.TestCase):
    def test_chart_uses_the_motion_module(self) -> None:
        html = (APP / "index.html").read_text(encoding="utf-8")
        app_js = (APP / "app.js").read_text(encoding="utf-8")
        self.assertLess(html.index('src="/app/traffic-motion.js"'), html.index('src="/app/app.js"'))
        self.assertIn("window.LLNGTrafficMotion.sample(topTrafficMotion, performance.now());", app_js)
        self.assertIn("window.requestAnimationFrame(stepTopTrafficChart)", app_js)
        # No animation with reduced motion or without traffic.
        self.assertIn("if (topTrafficStill() || peak <= 1) window.LLNGTrafficMotion.settle(topTrafficMotion, targetMax);", app_js)
        self.assertIn("state.settings?.ui_preferences?.reduced_motion", app_js)


if __name__ == "__main__":
    unittest.main()
