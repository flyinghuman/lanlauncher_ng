"""Pulseball window logic and shared physics (LLNG-386), run through Node."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from src.core.party import pulseball as P

PHYSICS = Path("src/frontend/app/minigames/pulseball-physics.js")
UI = Path("src/frontend/app/minigames/pulseball-ui.js")


def scenario() -> list[list[float]]:
    """A rally on the server: domes run and jump, the ball hits walls, net and domes."""
    ball = {"x": 120.0, "y": 210.0, "vx": 0.0, "vy": 0.0, "frozen": True}
    blobs = [({"x": 110.0, "y": P.BLOB_R, "vx": 0.0, "vy": 0.0}, 0), ({"x": 600.0, "y": P.BLOB_R, "vx": 0.0, "vy": 0.0}, 1)]
    trace = []
    for step in range(1500):
        for index, (blob, team) in enumerate(blobs):
            phase = (step // 40 + index) % 4
            P.step_blob(blob, phase == 1, phase in (2, 3), phase == 3 or step % 97 < 3, team, P.SUBSTEP)
        P.step_ball(ball, P.SUBSTEP)
        for blob, _team in blobs:
            P.collide(ball, blob)
        if ball["y"] <= P.BALL_R:
            ball.update(y=210.0, vy=0.0, vx=0.0, frozen=True, x=blobs[step % 2][0]["x"])
        if step == 1200:  # drop the ball straight onto the net top
            ball.update(x=P.NET_X, y=P.NET_HEIGHT + 40.0, vx=0.0, vy=0.0, frozen=False)
        trace.append([ball["x"], ball["y"], ball["vx"], ball["vy"], blobs[0][0]["x"], blobs[0][0]["y"], blobs[1][0]["x"]])
    return trace


SCRIPT = r"""
const assert = require("assert");
const fs = require("fs");
const P = require(process.argv[1]);
const U = require(process.argv[2]);
const expected = JSON.parse(fs.readFileSync(0, "utf8"));

// Same constants as the server.
for (const [key, value] of Object.entries(expected.constants)) assert.strictEqual(P.C[key], value, key);

// Same rally, number for number.
const ball = { x: 120, y: 210, vx: 0, vy: 0, frozen: true };
const blobs = [[{ x: 110, y: P.C.BLOB_R, vx: 0, vy: 0 }, 0], [{ x: 600, y: P.C.BLOB_R, vx: 0, vy: 0 }, 1]];
for (let step = 0; step < 1500; step += 1) {
  blobs.forEach(([blob, team], index) => {
    const phase = (Math.floor(step / 40) + index) % 4;
    P.stepBlob(blob, phase === 1, phase === 2 || phase === 3, phase === 3 || step % 97 < 3, team, P.C.SUBSTEP);
  });
  P.stepBall(ball, P.C.SUBSTEP);
  for (const [blob] of blobs) P.collide(ball, blob);
  if (ball.y <= P.C.BALL_R) Object.assign(ball, { y: 210, vy: 0, vx: 0, frozen: true, x: blobs[step % 2][0].x });
  if (step === 1200) Object.assign(ball, { x: P.C.NET_X, y: P.C.NET_HEIGHT + 40, vx: 0, vy: 0, frozen: false });
  const row = [ball.x, ball.y, ball.vx, ball.vy, blobs[0][0].x, blobs[0][0].y, blobs[1][0].x];
  row.forEach((value, index) => assert.strictEqual(value, expected.trace[step][index], `step ${step} value ${index}`));
}

// Extrapolation stops at the floor and leaves a frozen ball alone.
assert.strictEqual(P.extrapolateBall({ x: 100, y: 30, vx: 0, vy: -500, frozen: false }, 1).y, P.C.BALL_R);
assert.deepStrictEqual(P.extrapolateBall({ x: 100, y: 300, vx: 0, vy: 0, frozen: true }, 0.5), { x: 100, y: 300, vx: 0, vy: 0, frozen: true });
assert.ok(P.extrapolateBlob({ x: 100, y: P.C.BLOB_R, vx: 360, vy: 0 }, 0, 0.1).x > 130);

// Keys to input.
assert.deepStrictEqual(U.inputFrom(new Set(["a", " "])), { left: true, right: false, jump: true });
assert.deepStrictEqual(U.inputFrom(new Set(["pad-right"])), { left: false, right: true, jump: false });
assert.ok(U.sameInput({ left: true, right: false, jump: false }, { left: true, right: false, jump: false }));
assert.ok(!U.sameInput(null, { left: false, right: false, jump: false }));

// Reconciliation: small gaps are pulled in, big ones snap.
const own = { x: 100, y: 38, vx: 0, vy: 0 };
assert.strictEqual(U.reconcile(own, { x: 120, y: 38, vx: 0, vy: 0 }, { x: 100, y: 38 }), false);
assert.strictEqual(own.x, 107);
assert.strictEqual(U.reconcile(own, { x: 300, y: 38, vx: 10, vy: 0 }, { x: 107, y: 38 }), true);
assert.strictEqual(own.x, 300);

// Status lines.
const t = (_key, fallback) => fallback;
const lobby = { status: "lobby", players: [{ client_id: "a", team: 0 }] };
assert.strictEqual(U.statusLine(t, lobby, "a"), "Lobby: 1 vs 0. Each team needs at least one player.");
const running = { status: "running", players: [{ client_id: "a", team: 0 }], snapshot: { score: [3, 2], serve: 1 } };
assert.strictEqual(U.statusLine(t, running, "a"), "3:2 – Serve: Right");
assert.strictEqual(U.statusLine(t, running, "x"), "You are watching. 3:2 – Serve: Right");
assert.strictEqual(U.statusLine(t, { ...running, status: "finished", winner_team: 0 }, "a"), "Left wins 3:2.");
assert.deepStrictEqual(U.snapshotState({ ball: [1, 2, 3, 4, true], blobs: { "1": [5, 6, 7, 8] } }),
  { ball: { x: 1, y: 2, vx: 3, vy: 4, frozen: true }, blobs: { "1": { x: 5, y: 6, vx: 7, vy: 8 } } });
"""


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class PulseballScriptTests(unittest.TestCase):
    def test_physics_matches_the_server_and_helpers(self) -> None:
        constants = {name: getattr(P, name) for name in (
            "WIDTH", "NET_X", "NET_HALF", "NET_HEIGHT", "BLOB_R", "BALL_R", "BLOB_SPEED", "JUMP_SPEED", "BLOB_GRAVITY",
            "BALL_GRAVITY", "HIT_SPEED", "MAX_BALL_SPEED", "WALL_BOUNCE", "NET_BOUNCE", "NET_TOP_TILT", "SUBSTEP", "MAX_TOUCHES")}
        payload = json.dumps({"constants": constants, "trace": scenario()})
        result = subprocess.run(
            ["node", "-e", SCRIPT, str(PHYSICS.resolve()), str(UI.resolve())],
            input=payload, capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_scenario_exercises_net_walls_and_hits(self) -> None:
        trace = scenario()
        self.assertTrue(any(row[2] < 0 < previous[2] or row[2] > 0 > previous[2] for previous, row in zip(trace, trace[1:])))
        self.assertTrue(any(row[1] > 260 for row in trace), "domes hit the ball upwards")
        self.assertTrue(any(row[0] > P.NET_X for row in trace), "the ball crosses the net")


class PulseballMarkupTests(unittest.TestCase):
    def test_panel_elements_texts_and_errors(self) -> None:
        html = Path("src/frontend/app/index.html").read_text(encoding="utf-8")
        self.assertIn('data-minigame="pulseball"', html)
        for name in ("pulseball-physics.js", "pulseball-ui.js"):
            self.assertIn(f'src="/app/minigames/{name}"', html)
        script = UI.read_text(encoding="utf-8")
        for element_id in set(re.findall(r'node\("(pulseball-[a-z-]+)"\)', script)) | set(re.findall(r'"(pulseball-[a-z-]+)", "ui\.', script)):
            self.assertIn(f'id="{element_id}"', html, element_id)
        keys = set(re.findall(r'"(ui\.pulseball_[a-z_]+)"', script))
        messages = set(re.findall(r'"(party_pulseball_[a-z_]+)"', Path("src/core/party/pulseball.py").read_text(encoding="utf-8")))
        for language in ("en", "de"):
            texts = Path(f"src/frontend/app/locales/{language}/ui.json").read_text(encoding="utf-8")
            for key in keys:
                self.assertIn(f'"{key}"', texts, f"{language}: {key}")
            for message in messages:
                self.assertIn(f'"status.error_{message}"', texts, f"{language}: {message}")


if __name__ == "__main__":
    unittest.main()
