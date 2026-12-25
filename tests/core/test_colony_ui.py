"""Space Engineer window helpers, run through Node (LLNG-610)."""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path

GAMES = Path("src/frontend/app/minigames")

SCRIPT = r"""
const assert = require("assert");
const [core, ui] = process.argv.slice(1).map((path) => require(path));
const rules = { cell: 2, plinth: 0.5, reach: 4.5, turning: ["wall"], half: 110, top: 45, max_speed: 14 };

// Low gravity: without thrust a builder sinks slowly and stands on the ground; thrust lifts.
const body = { x: 0, y: 10, z: 0, vx: 0, vy: 0, vz: 0, yaw: 0 };
for (let i = 0; i < 20; i += 1) core.fly(body, { forward: 0, side: 0, lift: 0 }, 0, 0.05, rules);
assert.ok(body.y < 10 && body.y > 8.5, String(body.y));
for (let i = 0; i < 40; i += 1) core.fly(body, { forward: 1, side: 0, lift: 1 }, 0, 0.05, rules);
assert.ok(body.z > 4 && body.y > 10);
for (let i = 0; i < 2000; i += 1) core.fly(body, { forward: 0, side: 0, lift: -1 }, 0, 0.05, rules);
assert.strictEqual(body.y, 1);

// Turn 1 faces +x, as the server counts.
assert.deepStrictEqual(core.turned(0, -1, 1).map((v) => v + 0), [1, 0]);

// The slot that fits wins over a nearer one that does not; unsupported ones never count.
const board = { buildings: [{ id: 1, project: "build", x: 0, z: 0, parts: [
  [0, "wall", 0, 1, 0, 2, false, 1, true], [1, "wall", 1, 1, 0, 0, false, 1, true], [2, "wall", 0, 2, 0, 0, false, 1, false],
] }] };
const slot = core.findSlot(board, "wall", 0, [0, 1.5, 0], rules);
assert.deepStrictEqual([slot.part, slot.fits], [1, true]);
assert.strictEqual(core.findSlot(board, "roof", 0, [0, 1, 0], rules), null);
assert.strictEqual(core.findSlot(board, "wall", 0, [50, 1, 0], rules), null);
assert.ok(core.findSlot(board, "wall", 0, [50, 1, 0], rules, Infinity).distance > 40);

// The short update changes parts in place; an unknown shape asks for the whole state.
const copy = JSON.parse(JSON.stringify(board));
assert.ok(core.applyUpdate(copy, { buildings: [[1, 1, "build", false, 3, "120"]], options: {}, upgrades: {}, full: false }));
assert.deepStrictEqual(copy.buildings[0].parts.map((p) => [p[6], p[8]]), [[true, true], [false, true], [false, false]]);
assert.ok(!core.applyUpdate(copy, { buildings: [[1, 2, "upgrade", false, 9, ""]] }));
assert.ok(!core.applyUpdate(copy, { buildings: [[2, 1, "build", false, 3, "000"]] }));

const t = (_key, fallback) => fallback;
const me = { kinds: ["wall"], carry: "" };
assert.strictEqual(ui.hint(t, board, me, null, true), "Take a part: 1 Wall");
assert.strictEqual(ui.hint(t, board, { ...me, carry: "wall" }, { distance: 2, fits: false }, false), "Turn the part with R until it fits.");
assert.ok(ui.hint(t, { buildings: [] }, me, null, false).startsWith("Choose what to build"));
// The part menu counts the places that could take a part now.
assert.deepStrictEqual(ui.neededParts(board, ["wall", "roof"]), [{ kind: "wall", count: 2 }, { kind: "roof", count: 0 }]);
assert.strictEqual(ui.conditionText(t, ["iron", 5, 90, false]), "✗ Iron 5 / 90");

// A click hits the open place in front of the camera, else the pad or the ground.
const site = { buildings: [{ id: 1, project: "build", x: 20, z: 0, parts: [[0, "wall", 0, 1, 0, 0, false, 1, true]] }], depot: [0, 0] };
const at = (x, y, z, carried) => core.pick(site, rules, core.viewRay([x, 30, z - 30], [x, y, z], 1, 1.5, 0, 0), carried);
assert.strictEqual(at(20, 1.5, 0, "wall").type, "slot");
assert.strictEqual(at(20, 1.5, 0, "").type, "building");
assert.strictEqual(at(0, 0, 0, "").type, "pad");
const ground = at(-30, 0, 5, "");
assert.ok(ground.type === "ground" && Math.abs(ground.at[0] + 30) < 0.01 && Math.abs(ground.at[2] - 5) < 0.01);

// Goods follow the tubes through other buildings to the terminal.
const places = new Map([[1, [10, 0]], [2, [20, 10]]]);
const path = core.tubePath([[1, 0, 1], [2, 1, 1]], places, [0, -10], 2);
assert.deepStrictEqual(path[0], [20, 10]);
assert.deepStrictEqual(path[path.length - 1], [0, -10]);
assert.strictEqual(core.pathLength(path), 40);
assert.deepStrictEqual(core.alongPath(path, 5), [15, 10]);
// The next place: the slot for the carried part, else the pad, else the nearest site.
const builder = { kinds: ["wall"], carry: "" };
const town = { depot: [3, 4], buildings: [{ id: 1, project: "build", x: 20, z: 0, parts: [[0, "wall", 0, 1, 0, 0, false, 1, true]] }] };
assert.deepStrictEqual(core.nextTarget(town, builder, null, [0, 1, 0]), { kind: "pad", at: [3, 1, 4] });
assert.strictEqual(core.nextTarget(town, { ...builder, carry: "wall" }, { at: [20, 1, 0] }, [0, 1, 0]).kind, "slot");
assert.strictEqual(core.nextTarget(town, { kinds: ["roof"], carry: "" }, null, [0, 1, 0]).kind, "site");
assert.strictEqual(core.nextTarget({ buildings: [] }, builder, null, [0, 1, 0]), null);
// On the minimap the looking direction points up, the right-hand side is right.
for (const yaw of [0, 1.3]) {
  const ahead = core.mapPoint(Math.sin(yaw) * 10, Math.cos(yaw) * 10, yaw, 20, 200);
  assert.ok(Math.abs(ahead[0] - 100) < 1e-9 && Math.abs(ahead[1] - 50) < 1e-9, String(ahead));
  const right = core.mapPoint(-Math.cos(yaw) * 10, Math.sin(yaw) * 10, yaw, 20, 200);
  assert.ok(Math.abs(right[0] - 150) < 1e-9 && Math.abs(right[1] - 100) < 1e-9, String(right));
}
const arrow = [];
core.pushArrow(arrow, [0, 0, 0], [0, 0, 1], [0, 1, 0]);
assert.strictEqual(arrow.length % (core.FLOATS * 3), 0);
assert.ok(Math.max(...arrow.filter((_, i) => i % core.FLOATS === 2)) > 1);
console.log("ok");
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class ColonyUiTests(unittest.TestCase):
    def test_flying_slots_and_hints(self) -> None:
        result = subprocess.run(
            ["node", "-e", SCRIPT, str((GAMES / "colony-core.js").resolve()), str((GAMES / "colony-ui.js").resolve())],
            capture_output=True, text=True, timeout=30, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
