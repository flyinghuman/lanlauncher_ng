"""Glowtrail window logic and 3D helpers (LLNG-382), run through Node."""

from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path

GL_SCRIPT = r"""
const assert = require("assert");
const G = require(process.argv[2]);
const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-5, `${a} != ${b}`);

// Directions and yaw agree: north looks along -z, east along +x.
for (const [dir, [dx, dz]] of [[0, [0, -1]], [1, [1, 0]], [2, [0, 1]], [3, [-1, 0]]]) {
  const yaw = G.yawOf(dir);
  near(-Math.sin(yaw), dx);
  near(-Math.cos(yaw), dz);
  // The bike's nose (0, 0, -1) points the same way after placement.
  const nose = G.transformPoint(G.placement(0, 0, yaw), [0, 0, -1]);
  near(nose[0], dx);
  near(nose[2], dz);
}

// lookAt puts the target straight ahead and perspective keeps it centred.
const viewProj = G.multiply(G.perspective(1, 1.5, 0.1, 100), G.lookAt([3, 5, 10], [3, 0, 0], [0, 1, 0]));
const centre = G.transformPoint(viewProj, [3, 0, 0]);
near(centre[0], 0);
near(centre[1], 0);
assert.ok(centre[2] > -1 && centre[2] < 1);

// Walls: thin boxes of 30 vertices of 7 floats per step around the cell centres.
const walls = G.trailWalls([[1, 1], [2, 1], [2, 2]], 1, 2, [1, 0, 0]);
assert.equal(walls.length, 2 * G.WALL_VERTICES * G.FLOATS_PER_VERTEX);
const xs = [], zs = [];
for (let i = 0; i < G.WALL_VERTICES * G.FLOATS_PER_VERTEX; i += G.FLOATS_PER_VERTEX) { xs.push(walls[i]); zs.push(walls[i + 2]); }
near(Math.min(...xs), 1.5 - 0.09); near(Math.max(...xs), 2.5 + 0.09);  // reaches past both centres
near(Math.min(...zs), 1.5 - 0.09); near(Math.max(...zs), 1.5 + 0.09);  // has thickness
assert.equal(G.trailWalls([[1, 1]], 1, 0, [1, 0, 0]).length, 0);
assert.equal(G.borderWalls(10).length, 4 * G.WALL_VERTICES * G.FLOATS_PER_VERTEX);
assert.equal(G.bikeBox([1, 1, 1]).length, 30 * G.FLOATS_PER_VERTEX);

assert.deepEqual(G.interpolate([0, 0], [2, 0], 0.5), [1.5, 0.5]);
assert.deepEqual(G.interpolate([0, 0], [1, 0], 3), [1.5, 0.5]);
near(G.angleTowards(0, Math.PI / 2, 0.1), 0.1);
near(G.angleTowards(3, -3, 0.1), 3.1);  // takes the short way round, across pi

// The camera follows a new heading softly (LLNG-435): no jump, the gap shrinks with time, short way round.
near(G.smoothAngle(0, Math.PI / 2, 0, 0.45), 0);
const soft = G.smoothAngle(0, Math.PI / 2, 1 / 60, 0.45);
assert.ok(soft > 0 && soft < 0.08, `first frame only moves a little: ${soft}`);
near(G.smoothAngle(0, Math.PI / 2, 0.45, 0.45), (Math.PI / 2) * (1 - Math.exp(-1)));
assert.ok(G.smoothAngle(0, Math.PI / 2, 5, 0.45) > 1.56, "arrives after a while");
assert.ok(G.smoothAngle(3, -3, 0.1, 0.45) > 3, "takes the short way round, across pi");
assert.equal(G.turnFor("ArrowLeft"), "left");
assert.equal(G.turnFor("d"), "right");
assert.equal(G.turnFor("x"), "");
assert.deepEqual(["ArrowUp", "d", "s", "ArrowLeft", "x"].map(G.headingFor), [0, 1, 2, 3, -1]);
assert.deepEqual(G.rgb("#ff8000"), [1, 128 / 255, 0]);
assert.equal(G.slotColour(9), G.slotColour(1));
const overview = G.camera("overview", null, 0, 40);
assert.deepEqual(overview.target.map(Math.round), [20, 0, 22]);
const chase = G.camera("chase", [10, 10], G.yawOf(1), 40);
// Top-down: straight above the centre, north up, and every arena corner on screen.
for (const size of [48, 80]) {
  const top = G.camera("top", null, 0, size);
  assert.deepEqual([top.eye[0], top.eye[2], top.target[1]], [size / 2, size / 2, 0]);
  assert.deepEqual(top.up, [0, 0, -1]);
  const m = G.multiply(G.perspective(top.fov, 4 / 3, 0.1, size * 4), G.lookAt(top.eye, top.target, top.up));
  for (const [x, z] of [[0, 0], [size, 0], [0, size], [size, size]]) {
    const [px, py] = G.transformPoint(m, [x, 1, z]);
    assert.ok(Math.abs(px) < 1 && Math.abs(py) < 1, `corner ${x},${z} of ${size} visible`);
  }
  const [, north] = G.transformPoint(m, [size / 2, 0, 0]);
  assert.ok(north > 0, "north is at the top of the screen");
}
assert.ok(chase.eye[0] < 10 && chase.target[0] > 10);
"""

UI_SCRIPT = r"""
const assert = require("assert");
const U = require(process.argv[2]);
const round = { tick: 4, players: [
  { slot: 1, name: "A", client_id: "a", alive: true, dir: 1, trail: [[1, 1], [2, 1]] },
  { slot: 2, name: "B", client_id: "b", alive: true, dir: 2, trail: [[5, 5]] },
] };
const view = { tick: 4, riders: U.ridersFrom(round) };
assert.equal(U.applyTick(view, { tick: 6, moves: {} }), false, "a missed tick asks for a reload");
assert.equal(U.applyTick(view, { tick: 5, moves: { "1": [[3, 1], [4, 1]], "2": [[5, 6]] }, crashed: [], boost: [1] }), true);
assert.deepEqual(view.riders[0].trail.at(-1), [4, 1]);
assert.equal(view.riders[0].lastMoves, 2);
assert.deepEqual(view.riders[0].previous, [2, 1]);
assert.equal(view.riders[0].boost, true);
assert.equal(view.riders[1].dir, 2);
U.applyTick(view, { tick: 6, moves: { "1": [[4, 0]] }, crashed: [2] });
assert.equal(view.riders[0].dir, 0);
assert.equal(view.riders[1].alive, false);
assert.equal(view.tick, 6);

// The old end of a wall vanishes (LLNG-435): the same number of cells the server dropped.
const fade = { tick: 1, riders: U.ridersFrom({ players: [
  { slot: 1, name: "A", client_id: "a", alive: true, dir: 1, trail: [[1, 1], [2, 1], [3, 1]] },
  { slot: 2, name: "B", client_id: "b", alive: true, dir: 2, trail: [[5, 5], [5, 6]] },
] }) };
assert.equal(U.applyTick(fade, { tick: 2, moves: { "1": [[4, 1]], "2": [[5, 7]] }, expired: { "1": 2 } }), true);
assert.deepEqual(fade.riders[0].trail, [[3, 1], [4, 1]]);
assert.equal(fade.riders[0].expired, 2);
assert.deepEqual(fade.riders[0].tailPrev, [1, 1], "the tail slides from where it was");
assert.deepEqual(fade.riders[0].previous, [3, 1], "the head still moves from its last cell");
assert.deepEqual(fade.riders[1].trail, [[5, 5], [5, 6], [5, 7]]);
assert.equal(fade.riders[1].expired, 0);
const food = { tick: 7, riders: [{ slot: 1, trail: [[1, 1]], alive: true }], boxes: new Set(["4,4", "5,5"]) };
assert.equal(U.applyTick(food, { tick: 8, moves: {}, box_taken: [[4, 4, 1]], box_new: [[9, 9]] }), true);
assert.deepEqual([...food.boxes].sort(), ["5,5", "9,9"], "an eaten box vanishes, a new one appears");
U.applyTick(fade, { tick: 3, moves: {}, expired: { "1": 99 } });
assert.equal(fade.riders[0].trail.length, 1, "never drops the last cell");

const t = (_key, fallback) => fallback;
assert.equal(U.statusLine(t, null, "a"), "No round is open.");
assert.equal(U.statusLine(t, { status: "lobby", players: round.players }, "a"), "Waiting for riders: A, B");
assert.equal(U.statusLine(t, { status: "running", heat: 2, players: [{ client_id: "a", alive: false, place: 3 }] }, "a"),
  "You are out – place 3.");
assert.equal(U.statusLine(t, { status: "finished", winner: "B", heat: 2, players: [] }, "a"), "B wins heat 2.");
assert.equal(U.statusLine(t, { status: "finished", winner: "", heat: 2, players: [] }, "a"), "Draw – nobody survived.");

// The stage ends at the bottom of the window, whatever its size (LLNG-406).
assert.strictEqual(U.stageHeight(300, 900, 44), 556);
assert.strictEqual(U.stageHeight(300, 1440, 88), 1052);
assert.strictEqual(U.stageHeight(500, 600, 44), 320, "never flatter than the minimum");
"""


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class GlowtrailScriptTests(unittest.TestCase):
    def run_node(self, script: str, source: str) -> None:
        result = subprocess.run(
            ["node", "-", str(Path(source).resolve())], input=script, capture_output=True, text=True, timeout=30,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_gl_helpers(self) -> None:
        self.run_node(GL_SCRIPT, "src/frontend/app/minigames/glowtrail-gl.js")

    def test_tick_handling(self) -> None:
        self.run_node(UI_SCRIPT, "src/frontend/app/minigames/glowtrail-ui.js")


class GlowtrailMarkupTests(unittest.TestCase):
    def test_panel_scripts_and_texts(self) -> None:
        html = Path("src/frontend/app/index.html").read_text(encoding="utf-8")
        self.assertIn('data-minigame="glowtrail"', html)
        self.assertIn('data-minigame-panel="glowtrail"', html)
        self.assertLess(html.index("glowtrail-gl.js"), html.index("glowtrail-ui.js"))
        script = Path("src/frontend/app/minigames/glowtrail-ui.js").read_text(encoding="utf-8")
        for element_id in re.findall(r'node\("(glowtrail-[a-z-]+)"\)', script):
            self.assertIn(f'id="{element_id}"', html, element_id)
        keys = set(re.findall(r'"(ui\.glowtrail_[a-z_]+)"', script))
        for language in ("en", "de"):
            texts = Path(f"src/frontend/app/locales/{language}/ui.json").read_text(encoding="utf-8")
            for key in keys:
                self.assertIn(f'"{key}"', texts, f"{language}: {key}")
            for message in re.findall(r'"(party_glowtrail_[a-z_]+)"', Path("src/core/party/glowtrail.py").read_text()):
                self.assertIn(f'"status.error_{message}"', texts, f"{language}: {message}")


class MinigameStageTests(unittest.TestCase):
    def test_the_playing_field_shows_as_soon_as_a_game_is_opened(self) -> None:
        # LLNG-399: no hidden stage before a round; without a round and in the lobby the
        # field is one still image, the frame loop only runs while something moves.
        html = Path("src/frontend/app/index.html").read_text(encoding="utf-8")
        for game in ("glowtrail", "pulseball", "skidfire", "arcfall"):
            self.assertRegex(html, rf'<div id="{game}-stage" class="{game}-stage">')
            script = Path(f"src/frontend/app/minigames/{game}-ui.js").read_text(encoding="utf-8")
            self.assertNotIn(f'node("{game}-stage").hidden = !round', script)
            start = script.index("function ensureLoop()")
            loop = script[start:script.index("\n    }\n", start)]
            self.assertIn("if (scene.frame || !ctx.isActive()) return;", loop, game)
            self.assertIn('shared.round.status !== "lobby"', loop, game)
            self.assertEqual(loop.count("requestAnimationFrame"), 1, game)
            frame = script[script.index("function frame(now)"):start]
            self.assertIn('shared.round.status === "lobby"', frame, game)
        skidfire = Path("src/frontend/app/minigames/skidfire-ui.js").read_text(encoding="utf-8")
        self.assertIn("geometry = round?.geometry || (round ? geometry : preview.geometry) || geometry;", skidfire)
        self.assertIn("trackName(shared.round, preview.track)", skidfire)


class MinigamePerformanceTests(unittest.TestCase):
    def test_large_screens_are_capped_and_the_background_rests(self) -> None:
        folder = Path("src/frontend/app/minigames")
        for game in ("glowtrail", "pulseball", "skidfire"):
            source = (folder / f"{game}-ui.js").read_text(encoding="utf-8")
            self.assertIn("Controls.renderSize(", source, game)
            self.assertIn("window.LLNGFx?.setBusy(false);", source, game)

    def test_glowtrail_does_not_query_the_page_or_the_gpu_on_every_frame(self) -> None:
        source = Path("src/frontend/app/minigames/glowtrail-ui.js").read_text(encoding="utf-8")
        draw = source.split("function drawGl(now)", 1)[1].split("function spawnExplosion", 1)[0]
        self.assertNotIn("getComputedStyle", draw)
        self.assertNotIn("preserveDrawingBuffer", source)
        self.assertIn("const cached = (read) =>", source)


if __name__ == "__main__":
    unittest.main()
