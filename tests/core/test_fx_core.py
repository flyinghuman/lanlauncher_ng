"""Pure helpers of the HUD effects (LLNG-380), run through Node."""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path

SCRIPT = r"""
const assert = require("assert");
const F = require(process.argv[2]);
const at = (y, m, d, h = 12, min = 0) => new Date(y, m, d, h, min, 0);

// Seasons
assert.equal(F.seasonalFlags(at(2026, 11, 6)).snow, true);
assert.equal(F.seasonalFlags(at(2026, 10, 30)).snow, false);
assert.equal(F.seasonalFlags(at(2026, 11, 31)).countdown, true);
assert.equal(F.seasonalFlags(at(2026, 11, 31, 23, 58)).fireworks, false);
assert.equal(F.seasonalFlags(at(2026, 11, 31, 23, 59)).fireworks, true);
assert.equal(F.seasonalFlags(at(2027, 0, 1, 0, 30)).fireworks, true);
assert.equal(F.seasonalFlags(at(2027, 0, 1, 1, 0)).fireworks, false);
assert.equal(F.seasonalFlags(at(2026, 9, 31)).halloween, true);
assert.equal(F.seasonalFlags(at(2026, 9, 20)).halloween, false);
assert.deepEqual(F.easterSunday(2026), { month: 3, day: 5 });
assert.deepEqual(F.easterSunday(2027), { month: 2, day: 28 });
assert.equal(F.seasonalFlags(at(2026, 3, 3)).easter, true);
assert.equal(F.seasonalFlags(at(2026, 3, 7)).easter, false);

// New Year countdown
assert.equal(F.newYearCountdown(at(2026, 11, 30)), null);
assert.equal(F.newYearCountdown(new Date(2026, 11, 31, 23, 59, 50)), 10);
assert.equal(F.formatCountdown(3725), "01:02:05");

// Render plan: off, reduced motion, hidden and unfocused windows
const prefs = (extra) => ({ ...F.DEFAULT_PREFERENCES, ...extra });
assert.equal(F.renderPlan({ prefs: prefs({ effects: "off" }) }).mode, "off");
assert.equal(F.renderPlan({ prefs: prefs({}), systemReducedMotion: true }).mode, "static");
assert.equal(F.renderPlan({ prefs: prefs({ reduced_motion: true }) }).mode, "static");
assert.equal(F.renderPlan({ prefs: prefs({}), hidden: true }).mode, "paused");
assert.equal(F.renderPlan({ prefs: prefs({}), unfocusedMs: 5000 }).mode, "paused");
assert.equal(F.renderPlan({ prefs: prefs({}), unfocusedMs: 1000 }).fps, 12);
assert.deepEqual(F.renderPlan({ prefs: prefs({ effects: "low" }) }), { mode: "running", fps: 30, scale: 0.5 });
assert.equal(F.renderPlan({ prefs: prefs({}) }).fps, 60);

// Preferences fall back to defaults for wrong types or values
assert.equal(F.preferences({ effects: "ultra", accent: "pink", sounds: "yes" }).effects, "high");
assert.equal(F.preferences({ accent: "pink" }).accent, "cyan");
assert.equal(F.preferences({ sounds: false }).sounds, false);

// Spectrum
const silent = new Uint8Array(256);
assert.deepEqual(F.spectrumBins(silent, 8), new Array(8).fill(0));
const loud = new Uint8Array(256).fill(255);
assert.ok(F.spectrumBins(loud, 32).every((v) => v === 1));
assert.equal(F.spectrumBins(loud, 32).length, 32);
assert.equal(F.bassLevel(loud), 1);
assert.equal(F.bassLevel(silent), 0);
const pseudo = F.pseudoSpectrum(3.2, 48);
assert.equal(pseudo.length, 48);
assert.ok(pseudo.every((v) => v >= 0 && v <= 1));

// Search ignores case and accents and needs every word
assert.ok(F.searchMatches("ober", "Oberfläche und Effekte"));
assert.ok(F.searchMatches("oberflache effekte", "Oberfläche und Effekte"));
assert.ok(!F.searchMatches("sound port", "Sounds"));
assert.ok(F.searchMatches("  ", "anything"));
assert.ok(F.searchMatches("strasse", "Straße"));

// Spatial focus: pick the nearest element in the pressed direction
const box = (left, top) => ({ left, top, width: 10, height: 10 });
const cur = box(100, 100);
const cands = [box(200, 100), box(100, 200), box(0, 100), box(100, 0), box(400, 102)];
assert.equal(F.nextFocusIndex(cur, cands, "right"), 0);
assert.equal(F.nextFocusIndex(cur, cands, "down"), 1);
assert.equal(F.nextFocusIndex(cur, cands, "left"), 2);
assert.equal(F.nextFocusIndex(cur, cands, "up"), 3);
assert.equal(F.nextFocusIndex(cur, [box(0, 100)], "right"), -1);
const pressed = [];
pressed[12] = true;
assert.equal(F.gamepadDirection([0, 0], pressed), "up");
assert.equal(F.gamepadDirection([0.9, 0], []), "right");
assert.equal(F.gamepadDirection([0.2, -0.3], []), null);
assert.equal(F.GAMEPAD_BUTTONS[0], "confirm");

// Install transitions report only installing -> installed
const first = F.installTransitions(null, [{ id: "a", installing: true }, { id: "b", installed: true }]);
assert.deepEqual(first.completed, []);
const second = F.installTransitions(first.next, [{ id: "a", installed: true, title: "A" }, { id: "b", installed: true }]);
assert.deepEqual(second.completed.map((g) => g.title), ["A"]);

// Cover colour ignores black, white and transparent pixels
assert.deepEqual(F.averageColor([0, 0, 0, 255, 255, 255, 255, 255, 200, 100, 50, 255, 10, 200, 10, 0]), [200, 100, 50]);
assert.equal(F.averageColor([0, 0, 0, 255]), null);

// Snow piles grow, stay below the limit, slide into rounded drifts and thin out at the edges
const pile = new Float32Array(20);
for (let n = 0; n < 400; n++) F.depositSnow(pile, 10, 1, 18);
assert.ok(Math.max(...pile) <= 18 + 1e-6);
assert.ok(pile[10] > 15);
for (let i = 1; i < 20; i++) assert.ok(Math.abs(pile[i] - pile[i - 1]) <= 2.5 + 1e-3 || i === 1 || i === 19, `step at ${i}`);
assert.ok(pile[0] <= 18 * 0.35 + 1e-6 && pile[19] <= 18 * 0.35 + 1e-6);
const small = new Float32Array(10);
F.depositSnow(small, 4, 1, 18);
assert.ok(Math.abs(small.reduce((a, b) => a + b, 0) - 1) < 1e-6);
F.depositSnow(small, 99, 1, 18);
assert.ok(Math.abs(small.reduce((a, b) => a + b, 0) - 1) < 1e-6);

// Graph layout keeps self in place and places everyone
const nodes = F.graphLayout([{ id: "me", self: true }, { id: "a" }, { id: "b" }], 1000, 800, 0);
assert.equal(nodes.length, 3);
assert.deepEqual([Math.round(nodes[0].x), Math.round(nodes[0].y)], [720, 440]);
"""


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class FxCoreTests(unittest.TestCase):
    def test_helpers(self) -> None:
        source = Path("src/frontend/app/fx/fx-core.js").resolve()
        result = subprocess.run(
            ["node", "-", str(source)], input=SCRIPT, capture_output=True, text=True, timeout=30, check=False
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
