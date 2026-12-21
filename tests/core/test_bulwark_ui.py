"""Window part of Bulwark (LLNG-436), run through Node."""

from __future__ import annotations

import json
import random
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from src.core.party import bulwark_rules as R

MINIGAMES = Path("src/frontend/app/minigames").resolve()

SCRIPT = r"""
const assert = require("assert");
const fs = require("fs");
const Core = require(process.argv[2]);
const G = require(process.argv[3]);
const U = require(process.argv[4]);
const input = JSON.parse(fs.readFileSync(process.argv[5], "utf8"));

// The same walk as on the server, step for step.
const blocked = new Set(input.blocked.map(([x, y]) => Core.cellKey(x, y)));
let [x, y] = input.start;
const walked = input.moves.map(([mx, my]) => ([x, y] = Core.stepAvatar(x, y, mx, my, 1 / 20, blocked)));
assert.deepStrictEqual(walked, input.expected);
assert.strictEqual(Core.AVATAR_SPEED, input.speed);
assert.strictEqual(Core.AVATAR_RADIUS, input.radius);
assert.deepStrictEqual([Core.WIDTH, Core.HEIGHT], [input.width, input.height]);

// Walls get spikes from level 2 (LLNG-526): more parts, more again at level 3.
const wallParts = (level) => { const out = Core.emptyParts(); Core.wallModel(out, 4, 4, [], level); return Object.values(out).reduce((sum, list) => sum + list.length, 0); };
assert.ok(wallParts(2) > wallParts(1) && wallParts(3) > wallParts(2));

// The mouse ray meets the ground where the camera draws that point.
for (const mode of ["follow", "map"]) {
  for (const aspect of [0.9, 1.9]) {
    const cam = Core.camera(mode, [9, 14], aspect);
    const m = G.multiply(G.perspective(cam.fov, aspect, 0.5, 220), G.lookAt(cam.eye, cam.target, [0, 1, 0]));
    for (const point of [[9, 14], [11, 12]]) {
      const [sx, sy] = G.transformPoint(m, [point[0], 0, point[1]]);
      const hit = Core.groundPoint(cam, sx, sy, aspect);
      assert.ok(Math.hypot(hit[0] - point[0], hit[1] - point[1]) < 0.01, `${mode} ${hit}`);
    }
    if (mode === "map") {
      for (const [cx, cy] of [[0, 0], [32, 0], [0, 24], [32, 24]]) {
        const [sx, sy] = G.transformPoint(m, [cx, 0, cy]);
        assert.ok(Math.abs(sx) <= 1 && Math.abs(sy) <= 1, `corner ${cx},${cy} visible at ${aspect}`);
      }
    }
  }
}

// Snapshots: positions are unpacked and blended between two reports.
const buffer = [
  Core.parseSnapshot({ tick: 2, e: [[7, 1, 20, 40, 100, 0]], p: [[1, 100, 200, 314, 3]] }, 1000),
  Core.parseSnapshot({ tick: 4, e: [[7, 1, 40, 40, 50, 1], [8, 0, 0, 0, 100, 0]], p: [[1, 300, 200, -314, 4]] }, 1100),
];
const enemies = Core.sample(buffer, 1050, "enemies");
assert.strictEqual(enemies.get(7).x, 1.5);
assert.strictEqual(enemies.get(7).hp, 0.5);
assert.strictEqual(enemies.get(7).heading, 0);
assert.strictEqual(enemies.get(8).x, 0);
const player = Core.sample(buffer, 1050, "players").get(1);
assert.strictEqual(player.x, 2);
assert.ok(Math.abs(Math.abs(player.aim) - Math.PI) < 0.01, "turns the short way round");

// Mana boxes fly in an arc and then lie still.
const dropped = Core.parseSnapshot({ tick: 1, m: [[3, 200, 100, 160, 100, 0]] }, 0).boxes[0];
assert.strictEqual(Core.BOX_FLIGHT_TICKS, input.flight);
assert.deepStrictEqual(Core.boxPosition(dropped, 0), [8, 0.2, 5]);
assert.ok(Core.boxPosition(dropped, input.flight / 2)[1] > 3);
const landed = Core.boxPosition(dropped, 100);
assert.deepStrictEqual([landed[0], landed[2]], [10, 5]);
assert.ok(Math.abs(landed[1] - 0.2) < 1e-9);
const boxes = Core.emptyParts(), shine = Core.emptyParts();
Core.manaBoxModel(boxes, shine, landed, 1, 3);
assert.ok(boxes.box.length === 2 * Core.INSTANCE_FLOATS && shine.sphere.length === Core.INSTANCE_FLOATS);

// Every model builds from whole instances.
const parts = Core.emptyParts();
Core.wallModel(parts, 1, 1, [[1, 0]]);
for (const kind of ["gun", "cannon", "frost"]) Core.towerModel(parts, 2, 2, kind, 3, [1, 1, 1], 0.5, 0.2);
for (let kind = 0; kind < 5; kind += 1) Core.enemyModel(parts, 3, 3, kind, 1, 2, true);
for (const weapon of ["carbine", "scatter", "launcher"]) Core.avatarModel(parts, 4, 4, 0, 2, weapon, 1, true);
Core.coreModel(parts, 0.5, 1);
// Kids mode draws every tower and weapon differently from the normal ones.
for (const kind of ["gun", "cannon"]) {
  const normal = Core.emptyParts(), water = Core.emptyParts();
  Core.towerModel(normal, 2, 2, kind, 1, [1, 1, 1], 0, 0);
  Core.towerModel(water, 2, 2, kind, 1, [1, 1, 1], 0, 0, true);
  assert.notDeepStrictEqual(water, normal, kind);
}
for (const weapon of ["carbine", "launcher"]) {
  const normal = Core.emptyParts(), water = Core.emptyParts();
  Core.avatarModel(normal, 4, 4, 0, 2, weapon, 1, false);
  Core.avatarModel(water, 4, 4, 0, 2, weapon, 1, false, true);
  assert.notDeepStrictEqual(water, normal, weapon);
}
const dome = Core.emptyParts();
Core.shieldModel(dome, 2.8, 3, 0, 1);
assert.strictEqual(dome.sphere.length, 0, "a broken shield is not drawn");
Core.shieldModel(dome, 2.8, 3, 0.5, 1);
assert.strictEqual(dome.box.length / Core.INSTANCE_FLOATS, 3 * 48);
assert.ok(dome.sphere.concat(dome.box).every(Number.isFinite));
Core.sceneryModel(parts);
for (const list of Object.values(parts)) {
  assert.ok(list.length > 0 && list.length % Core.INSTANCE_FLOATS === 0);
  assert.ok(list.every(Number.isFinite));
}
for (const mesh of [Core.boxMesh(), Core.coneMesh(0), Core.coneMesh(1), Core.sphereMesh()]) assert.strictEqual(mesh.length % 18, 0);

const t = (_key, fallback) => fallback;
assert.deepStrictEqual([U.incomeText(t, 100), U.incomeText(t, 150), U.incomeText(t, 50)], ["normal", "+50 %", "−50 %"]);
assert.deepStrictEqual(U.moveFrom(new Set(["w", "arrowup", "d"])), [1, -1]);
assert.strictEqual(U.statusLine(t, null, "a"), "No game is open.");
assert.strictEqual(U.statusLine(t, { status: "running", phase: "build", wave: 2, players: [{ client_id: "a" }] }, "a"),
  "Build phase – wave 3 comes next.");
assert.strictEqual(U.statusLine(t, { status: "finished", result: "lost", wave: 4, players: [] }, "a"), "The core fell in wave 4.");
"""


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class BulwarkScriptTests(unittest.TestCase):
    def test_window_part(self) -> None:
        rng = random.Random(3)
        blocked = [(x, y) for x in range(3, 12) for y in range(3, 12) if rng.random() < 0.18 and (x, y) != (6, 6)]
        moves = []
        for _ in range(40):
            moves += [[rng.choice((-1, 0, 1)), rng.choice((-1, 0, 1))]] * 8
        x, y, expected = 6.5, 6.5, []
        for mx, my in moves:
            x, y = R.step_avatar(x, y, mx, my, 1 / 20, set(blocked))
            expected.append([x, y])
        data = {
            "blocked": blocked, "start": [6.5, 6.5], "moves": moves, "expected": expected, "speed": R.AVATAR_SPEED,
            "radius": R.AVATAR_RADIUS, "flight": R.BOX_FLIGHT_TICKS, "width": R.WIDTH, "height": R.HEIGHT,
        }
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "walk.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            result = subprocess.run(
                ["node", "-", str(MINIGAMES / "bulwark-core.js"), str(MINIGAMES / "glowtrail-gl.js"),
                 str(MINIGAMES / "bulwark-ui.js"), str(path)],
                input=SCRIPT, capture_output=True, text=True, timeout=30, check=False,
            )
        self.assertEqual(result.returncode, 0, result.stderr)


    @unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
    def test_drawing_surface_is_capped_on_large_screens(self) -> None:
        script = (
            "const C=require(process.argv[1]);const a=require('assert');"
            "a.deepEqual(C.renderSize(1000,600,1),[1000,600]);"
            "const [w,h]=C.renderSize(3400,1300,1.5);"
            "a.ok(w*h<=1920*1080*1.01);a.ok(Math.abs(w/h-3400/1300)<0.01);"
        )
        result = subprocess.run(["node", "-e", script, str((MINIGAMES / "controls.js").resolve())],
                                capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_background_effects_rest_during_a_round(self) -> None:
        ui = (MINIGAMES / "bulwark-ui.js").read_text(encoding="utf-8")
        self.assertIn("window.LLNGFx?.setBusy(running);", ui)


if __name__ == "__main__":
    unittest.main()
