"""Arcfall window logic (LLNG-390), run through Node."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from src.core.party import arcfall as A

UI = Path("src/frontend/app/minigames/arcfall-ui.js")

SCRIPT = r"""
const assert = require("assert");
const fs = require("fs");
const U = require(process.argv[1]);
const expected = JSON.parse(fs.readFileSync(0, "utf8"));

// The window blows the same crater as the server.
const terrain = U.carve([...expected.before], expected.column, expected.x, expected.y, expected.radius);
assert.deepStrictEqual(terrain, expected.after);

// Aim keys: left turns the barrel left (bigger angle), Shift takes steps of 5, limits hold.
assert.deepStrictEqual(U.aimStep({ angle: 45, power: 60 }, "arrowleft", false), { angle: 46, power: 60 });
assert.deepStrictEqual(U.aimStep({ angle: 45, power: 60 }, "arrowright", true), { angle: 40, power: 60 });
assert.deepStrictEqual(U.aimStep({ angle: 178, power: 98 }, "arrowup", true), { angle: 178, power: 100 });
assert.deepStrictEqual(U.aimStep({ angle: 178, power: 98 }, "arrowleft", true), { angle: 180, power: 98 });
assert.deepStrictEqual(U.aimStep({ angle: 1, power: 6 }, "s", true), { angle: 1, power: 5 });
assert.strictEqual(U.aimStep({ angle: 1, power: 6 }, "x", false), null);

// Playback between the path samples.
const shot = { path: [[0, 0], [10, 20], [20, 30]], sample_ms: 100 };
assert.deepStrictEqual(U.pathAt(shot, 50), { x: 5, y: 10, done: false, index: 0 });
assert.deepStrictEqual(U.pathAt(shot, 500), { x: 20, y: 30, done: true, index: 2 });

// A split charge: the whole charge first, then its parts side by side until the last one lands.
const split = { path: [[0, 0], [10, 20]], sample_ms: 100, parts: [{ path: [[10, 20], [0, 0]] }, { path: [[10, 20], [15, 10], [20, 0]] }] };
assert.deepStrictEqual(U.shotAt(split, 50), { main: { x: 5, y: 10, done: false, index: 0 }, parts: [], done: false });
const fanned = U.shotAt(split, 150);
assert.strictEqual(fanned.main, null);
assert.deepStrictEqual(fanned.parts.map((part) => [part.x, part.y, part.done]), [[5, 10, false], [12.5, 15, false]]);
assert.deepStrictEqual(U.shotAt(split, 250).parts.map((part) => part.done), [true, false]);
assert.strictEqual(U.shotAt(split, 250).done, false);
assert.strictEqual(U.shotAt(split, 300).done, true);
assert.strictEqual(U.shotAt(shot, 500).done, true, "a shot without parts ends where its path ends");

// Number keys choose a charge the player owns; plasma is always there.
assert.deepStrictEqual(U.WEAPONS.map((weapon) => weapon[0]), expected.weapons);
assert.strictEqual(U.weaponForKey("1", {}), "plasma");
assert.strictEqual(U.weaponForKey("2", { nova: 1 }), "nova");
assert.strictEqual(U.weaponForKey("2", {}), "");
assert.strictEqual(U.weaponForKey("4", { drill: 2 }), "drill");
assert.strictEqual(U.weaponForKey("5", { drill: 2 }), "");
assert.strictEqual(U.weaponForKey("a", {}), "");

// Texts.
const t = (_key, fallback) => fallback;
assert.strictEqual(U.windText(t, 0), "No wind");
assert.strictEqual(U.windText(t, -42), "Wind ← 42");
const players = [{ client_id: "a", name: "Ada", slot: 1, angle: 45, power: 60, alive: true }, { client_id: "b", name: "Bo", slot: 2, angle: 135, power: 50, alive: true }];
assert.strictEqual(U.statusLine(t, null, "a"), "No duel open. Open one and invite the others.");
assert.strictEqual(U.statusLine(t, { status: "lobby", players }, "a"), "Waiting for players: Ada, Bo.");
const running = { status: "running", phase: "aim", turn_slot: 1, wind: 30, players };
assert.strictEqual(U.statusLine(t, running, "a", { angle: 50, power: 70 }), "Your turn: angle 50°, power 70. Wind → 30");
assert.strictEqual(U.statusLine(t, running, "b"), "Ada aims. Wind → 30");
assert.strictEqual(U.statusLine(t, { ...running, phase: "flight" }, "b"), "Ada fired. Wind → 30");
assert.strictEqual(U.statusLine(t, { ...running, paused: true, paused_by: "Bo" }, "a"), "Paused by Bo.");
assert.strictEqual(U.statusLine(t, { status: "finished", winner: "Bo", players }, "a"), "Only Bo is still standing.");
assert.strictEqual(U.statusLine(t, { status: "finished", winner: "", players }, "a"), "Nobody is left standing.");
assert.strictEqual(U.statusLine(t, { status: "finished", winner: "", stopped: true, players }, "a"), "The game was stopped.");
"""


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class ArcfallScriptTests(unittest.TestCase):
    def test_helpers_and_the_same_crater_as_the_server(self) -> None:
        before = [round(200 + 40 * (index % 7) / 7, 1) for index in range(A.COLUMNS)]
        after = list(before)
        A.carve(after, 603.0, 215.0)
        self.assertNotEqual(after, before)
        payload = json.dumps({"before": before, "after": after, "column": A.COLUMN, "x": 603.0, "y": 215.0,
                              "radius": A.BLAST_R, "weapons": list(A.WEAPONS)})
        result = subprocess.run(
            ["node", "-e", SCRIPT, str(UI.resolve())], input=payload, capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


class ArcfallMarkupTests(unittest.TestCase):
    def test_panel_elements_texts_and_errors(self) -> None:
        html = Path("src/frontend/app/index.html").read_text(encoding="utf-8")
        self.assertIn('data-minigame="arcfall"', html)
        self.assertIn('src="/app/minigames/arcfall-ui.js"', html)
        script = UI.read_text(encoding="utf-8")
        ids = set(re.findall(r'node\("(arcfall-[a-z-]+)"\)', script)) | set(re.findall(r'"(arcfall-[a-z-]+)", "ui\.', script))
        ids |= {f"arcfall-{name}" for name in ("create", "join", "leave", "start", "rematch", "record", "controls")}
        for element_id in ids:
            self.assertIn(f'id="{element_id}"', html, element_id)
        for key in ("arrowleft", "arrowright", "arrowup", "arrowdown"):
            self.assertIn(f'data-af-key="{key}"', html)
        keys = set(re.findall(r'"(ui\.arcfall_[a-z_]+)"', script))
        messages = set(re.findall(r'"(party_arcfall_[a-z_]+)"', Path("src/core/party/arcfall.py").read_text(encoding="utf-8")))
        for language in ("en", "de"):
            texts = json.loads(Path(f"src/frontend/app/locales/{language}/ui.json").read_text(encoding="utf-8"))
            for key in keys:
                self.assertTrue(texts.get(key), f"{language}: {key}")
            for message in messages:
                self.assertTrue(texts.get(f"status.error_{message}"), f"{language}: {message}")
        app = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        self.assertIn("add(\"arcfall\", (ctx) => window.ArcfallUI.create(ctx))", app)

    def test_the_ridge_shows_without_a_duel_and_the_charges_have_texts(self) -> None:
        # LLNG-399: the stage is visible as soon as the game opens; without a duel and in the
        # lobby it is drawn once (no loop), from the ridge the state answer carries.
        html = Path("src/frontend/app/index.html").read_text(encoding="utf-8")
        self.assertIn('<div id="arcfall-stage" class="arcfall-stage">', html)
        script = UI.read_text(encoding="utf-8")
        self.assertIn('show("arcfall-stage", true)', script)
        loop = script[script.index("function ensureLoop()"):script.index("// ---- charges ----")]
        self.assertIn("draw(performance.now());", loop)
        self.assertEqual(loop.count("requestAnimationFrame"), 1)
        self.assertIn("if (result.preview) preview = result.preview;", script)
        for kind in A.CRATE_WEIGHTS:
            self.assertIn(f"{kind}: [", script[script.index("const PICKUPS"):script.index("const STATIC_TEXT")])
        self.assertEqual(set(A.AMMO) | {"plasma"}, set(A.WEAPONS))

    def test_frames_stay_cheap(self) -> None:
        # LLNG-394: the glowing ridge comes from a cached layer, round events need no extra request,
        # the canvas has a size limit and the overlay is only written when its text changes.
        script = UI.read_text(encoding="utf-8")
        draw = script[script.index("function draw(now)"):script.index("function pivotOf")]
        self.assertIn("g.drawImage(layers.ridge, 0, 0)", draw)
        self.assertNotIn("shadowBlur = 14", draw)
        self.assertIn("apply({ round: data.round", script)
        self.assertIn("Math.min(1600", script)
        self.assertIn("if (scene.overlayText === text) return;", script)
        self.assertIn("view.terrainVersion += 1", script)


if __name__ == "__main__":
    unittest.main()
