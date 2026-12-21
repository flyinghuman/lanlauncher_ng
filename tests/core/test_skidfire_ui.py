"""Skidfire window logic and shared car physics (LLNG-389), run through Node."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from src.core.party import skidfire as S

PHYSICS = Path("src/frontend/app/minigames/skidfire-physics.js")
UI = Path("src/frontend/app/minigames/skidfire-ui.js")


def inputs(step: int) -> dict:
    phase = (step // 50) % 6
    return {"throttle": phase != 4, "brake": phase == 4, "left": phase in (1, 5), "right": phase == 2}


def scenario() -> tuple[list, list[list[float]]]:
    """A car driven by a fixed key pattern over the loop track, on and off the asphalt, spin included."""
    points = S.build_track(S.TRACKS["loop"][1])
    x, y = points[0]
    car = {"x": x, "y": y, "angle": S.tangent(points, 0), "speed": 0.0, "spin": 0.0, "boost": 0.0, "shield": 0.0,
           "power": 1.0}
    seg = 0
    trace = []
    for step in range(1500):
        if step == 700:
            car["spin"] = 0.8
        if step == 1000:
            car["boost"] = 1.5
        keys = inputs(step)
        seg, distance = S.nearest(points, car["x"], car["y"], seg)
        if distance > S.TRACK_WIDTH * 1.5:
            seg, distance = S.nearest(points, car["x"], car["y"])
        S.step_car(car, keys["throttle"], keys["brake"], int(keys["right"]) - int(keys["left"]), distance > S.TRACK_WIDTH / 2,
                   S.TICK_SECONDS)
        seg = S.nearest(points, car["x"], car["y"], seg)[0]
        trace.append([car["x"], car["y"], car["angle"], car["speed"], seg])
    return points, trace


SCRIPT = r"""
const assert = require("assert");
const fs = require("fs");
const P = require(process.argv[1]);
const U = require(process.argv[2]);
const expected = JSON.parse(fs.readFileSync(0, "utf8"));
for (const [key, value] of Object.entries(expected.constants)) assert.strictEqual(P.C[key], value, key);

// The same drive, step for step (cos/sin may differ in the last bit between engines).
const points = expected.points;
const car = { x: points[0][0], y: points[0][1], angle: expected.start_angle, speed: 0, spin: 0, boost: 0, shield: 0, power: 1, seg: 0 };
const close = (a, b) => Math.abs(a - b) <= 1e-6 * Math.max(1, Math.abs(b));
for (let step = 0; step < 1500; step += 1) {
  if (step === 700) car.spin = 0.8;
  if (step === 1000) car.boost = 1.5;
  const phase = Math.floor(step / 50) % 6;
  P.tickCar(car, { throttle: phase !== 4, brake: phase === 4, left: phase === 1 || phase === 5, right: phase === 2 }, points);
  const row = [car.x, car.y, car.angle, car.speed, car.seg];
  row.forEach((value, index) => assert.ok(close(value, expected.trace[step][index]), `step ${step} value ${index}: ${value} vs ${expected.trace[step][index]}`));
}

// Keys.
assert.deepStrictEqual(U.inputFrom(new Set(["w", "a"])), { throttle: true, brake: false, left: true, right: false });
assert.deepStrictEqual(U.inputFrom(new Set(["pad-brake", "pad-right"])), { throttle: false, brake: true, left: false, right: true });
assert.strictEqual(U.useFor(" "), "front");
assert.strictEqual(U.useFor("q"), "back");
assert.strictEqual(U.useFor("shift"), "back");
assert.strictEqual(U.useFor("x"), "");
assert.ok(U.sameInput(U.inputFrom(new Set()), U.inputFrom(new Set())));

// Reconciliation: small gaps are pulled in, a spin or a big gap snaps.
const own = { x: 100, y: 100, angle: 0, speed: 200 };
assert.strictEqual(U.reconcile(own, { x: 120, y: 100, angle: 0, speed: 200, spin: 0 }, { x: 100, y: 100, angle: 0, speed: 200 }), false);
assert.strictEqual(own.x, 107);
assert.strictEqual(U.reconcile(own, { x: 110, y: 100, angle: 1, speed: 50, spin: 0.5 }, { x: 107, y: 100, angle: 0, speed: 200 }), true);
assert.deepStrictEqual([own.x, own.angle, own.speed], [110, 1, 50]);
assert.deepStrictEqual(U.carFrom([1, 2, 0.5, 300, 0, 0, 0, 2, "oil", 0, 3]),
  { x: 1, y: 2, angle: 0.5, speed: 300, spin: 0, boost: 0, shield: 0, lap: 2, item: "oil", place: 0, cp: 3 });
assert.strictEqual(U.carFrom([1, 2, 0.5, 300, 0, 0, 0, 2, "oil", 0]).cp, 0);

// Status lines.
const t = (_key, fallback) => fallback;
const base = { tracks: [{ key: "loop", name: "Neon Loop" }], track: "loop", laps: 3, players: [{ client_id: "a", name: "Ada", slot: 1 }, { client_id: "b", name: "Bo", slot: 2 }] };
assert.strictEqual(U.statusLine(t, null, "a"), "No race open. Open one and invite the others.");
assert.strictEqual(U.statusLine(t, { ...base, status: "lobby" }, "a"), "Waiting for drivers: Ada, Bo – Neon Loop, 3 laps.");
const running = { ...base, status: "running", snapshot: { order: [2, 1], cars: { "1": [0, 0, 0, 0, 0, 0, 0, 2, "", 0] } } };
assert.strictEqual(U.statusLine(t, running, "a"), "Lap 2/3 · position 2 of 2");
assert.strictEqual(U.statusLine(t, running, "x"), "You are watching – Neon Loop.");
assert.strictEqual(U.statusLine(t, { ...running, paused: true, paused_by: "Bo" }, "a"), "Paused by Bo.");
assert.strictEqual(U.statusLine(t, { ...base, status: "finished", winner: "Bo" }, "a"), "Bo wins on Neon Loop.");
assert.strictEqual(U.statusLine(t, { ...base, status: "finished", winner: "", stopped: true }, "a"), "The game was stopped.");
"""


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class SkidfireScriptTests(unittest.TestCase):
    def test_physics_matches_the_server_and_helpers(self) -> None:
        constants = {name: getattr(S, name) for name in (
            "WORLD_W", "WORLD_H", "TRACK_WIDTH", "NEAREST_WINDOW", "CAR_R", "ACCEL", "BOOST_ACCEL", "BRAKE", "REVERSE_ACCEL",
            "REVERSE_MAX", "COAST", "MAX_SPEED", "OFF_MAX", "OFF_DRAG", "BOOST_FACTOR", "STEER_RATE", "STEER_FULL_SPEED",
            "SPIN_RATE", "SPIN_DRAG", "WALL_BOUNCE")}
        constants["TICK"] = S.TICK_SECONDS
        points, trace = scenario()
        payload = json.dumps({"constants": constants, "points": points, "start_angle": S.tangent(points, 0), "trace": trace})
        result = subprocess.run(
            ["node", "-e", SCRIPT, str(PHYSICS.resolve()), str(UI.resolve())],
            input=payload, capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_scenario_leaves_the_track_and_comes_back(self) -> None:
        points, trace = scenario()
        off = [S.nearest(points, row[0], row[1])[1] > S.TRACK_WIDTH / 2 for row in trace]
        self.assertTrue(any(off) and not all(off))
        self.assertTrue(any(row[3] < 0 for row in trace), "it reverses too")


class SkidfireMarkupTests(unittest.TestCase):
    def test_panel_elements_texts_and_errors(self) -> None:
        html = Path("src/frontend/app/index.html").read_text(encoding="utf-8")
        self.assertIn('data-minigame="skidfire"', html)
        for name in ("skidfire-physics.js", "skidfire-ui.js"):
            self.assertIn(f'src="/app/minigames/{name}"', html)
        script = UI.read_text(encoding="utf-8")
        ids = set(re.findall(r'node\("(skidfire-[a-z-]+)"\)', script)) | set(re.findall(r'"(skidfire-[a-z-]+)", "ui\.', script))
        ids |= {f"skidfire-{name}" for name in ("create", "join", "leave", "start", "rematch", "record", "controls")}
        for element_id in ids:
            self.assertIn(f'id="{element_id}"', html, element_id)
        for value in ("pad-left", "pad-right", "pad-gas", "pad-brake"):
            self.assertIn(f'data-sf-key="{value}"', html)
        for value in ("front", "back"):
            self.assertIn(f'data-sf-use="{value}"', html)
        keys = set(re.findall(r'"(ui\.skidfire_[a-z_]+)"', script))
        messages = set(re.findall(r'"(party_skidfire_[a-z_]+)"', Path("src/core/party/skidfire.py").read_text(encoding="utf-8")))
        for language in ("en", "de"):
            texts = json.loads(Path(f"src/frontend/app/locales/{language}/ui.json").read_text(encoding="utf-8"))
            for key in keys:
                self.assertTrue(texts.get(key), f"{language}: {key}")
            for message in messages:
                self.assertTrue(texts.get(f"status.error_{message}"), f"{language}: {message}")
        app = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        self.assertIn("add(\"skidfire\", (ctx) => window.SkidfireUI.create(ctx))", app)


if __name__ == "__main__":
    unittest.main()
