"""Bulwark jumps and shared building plans, and the minigame fullscreen sizes (LLNG-484..488)."""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from src.core.party import bulwark as B
from src.core.party import bulwark_rules as R
from tests.core import test_party_bulwark as base

MINIGAMES = Path("src/frontend/app/minigames").resolve()

SCRIPT = r"""
const assert = require("assert");
const dir = process.argv[2];
const Core = require(`${dir}/bulwark-core.js`);
const UI = require(`${dir}/bulwark-ui.js`);
const Screen = require(`${dir}/fullscreen.js`);
const Sound = require(`${dir}/sound.js`);
const input = JSON.parse(process.argv[3]);

// Off a wall, step for step as on the server.
const blocked = new Set([[5, 5], [6, 5]].map(([x, y]) => Core.cellKey(x, y)));
let [x, y] = [5.5, 5.5];
const walked = input.moves.map(([mx, my]) => ([x, y] = Core.stepAvatar(x, y, mx, my, 0.05, blocked)));
assert.deepStrictEqual(walked, input.walked);
assert.strictEqual(Core.JUMP_TICKS, input.ticks);

// A plan is sent when it changes, repeated while it stays, and cleared once.
const sent = { key: "", at: -1e9 };
assert.strictEqual(UI.planMessage(null, sent, 0), null);
const plan = { tool: "wall", x: 3, y: 4 };
assert.deepStrictEqual(UI.planMessage(plan, sent, 10), plan);
assert.strictEqual(UI.planMessage(plan, sent, 500), null);
assert.deepStrictEqual(UI.planMessage(plan, sent, 1600), plan);
assert.deepStrictEqual(UI.planMessage(null, sent, 1800), { tool: "" });
assert.strictEqual(UI.planMessage(null, sent, 5000), null);

// Zoom moves the camera along its line of sight, within limits.
const near = Core.camera("follow", [9, 14], 1.6), far = Core.camera("follow", [9, 14], 1.6, 2);
assert.deepStrictEqual(near.target, far.target);
assert.ok(far.eye[1] > near.eye[1] && far.eye[2] > near.eye[2]);
assert.strictEqual(Core.clampZoom(99), 2.5);
assert.strictEqual(Core.clampZoom(0), 0.45);

// Fullscreen: a stage keeps its shape and fits the room left.
assert.deepStrictEqual(Screen.stageSize(600, 1600, 5 / 3), { width: 1000, height: 600 });
assert.deepStrictEqual(Screen.stageSize(900, 1000, 5 / 3), { width: 1000, height: 600 });
assert.deepStrictEqual(Screen.stageSize(700, 1600, undefined), { width: null, height: 700 });
assert.strictEqual(Screen.zoomFactor(800, 400, 500, 2000), 2);

// Kids hear soft tones only.
for (const name of Object.keys(Sound.CUES)) {
  for (const [, , from, to, wave, volume] of Sound.cueFor(name, true)) {
    assert.ok(["sine", "triangle"].includes(wave) && volume <= 0.2 && (!Sound.KIDS_CUES[name] || Math.min(from, to) >= 250), `${name} ${wave} ${from} ${to}`);
  }
  assert.strictEqual(Sound.cueFor(name, false), Sound.CUES[name]);
}
"""


class JumpTests(unittest.TestCase):
    """Runs on the game set up by the Bulwark engine tests."""

    setUp = base.BulwarkTests.setUp
    act = base.BulwarkTests.act
    round = base.BulwarkTests.round
    started = base.BulwarkTests.started
    player = base.BulwarkTests.player
    step = base.BulwarkTests.step

    def _walled(self) -> tuple[str, dict]:
        round_id = self.started(self.c)
        player = self.player(self.b)
        game = self.game._round
        game["structures"] = {(5, y): {"kind": "wall", "level": 1, "owner": ""} for y in range(4, 8)}
        game["flow"] = None
        player.update(x=4.6, y=5.5)
        return round_id, player

    def _walk(self, round_id: str, seq: int, jump: int) -> None:
        self.act(self.b, "input", round=round_id, seq=seq, x=1, y=0, aim=0, dist=1, fire=False, jump=jump)

    def test_a_jump_carries_over_a_wall(self) -> None:
        round_id, player = self._walled()
        self._walk(round_id, 1, 0)
        self.step(10)
        self.assertLess(player["x"], 5.0, "a wall stops a walker")
        self._walk(round_id, 2, 1)
        self.step(R.JUMP_TICKS)
        self.assertGreater(player["x"], 6.3)

    def test_one_jump_number_jumps_once(self) -> None:
        round_id, player = self._walled()
        self._walk(round_id, 1, 1)
        until = player["jump_until"]
        self.step(R.JUMP_TICKS + 1)
        self._walk(round_id, 2, 1)
        self.assertEqual(player["jump_until"], until)

    def test_a_plan_reaches_the_others_and_needs_a_known_tool(self) -> None:
        round_id = self.started(self.c)
        seen: list = []
        publish = self.service.game_bus.publish
        self.service.game_bus.publish = lambda kind, data: (seen.append((kind, data)), publish(kind, data))
        self.assertTrue(self.act(self.b, "plan", round=round_id, tool="gun", x=3, y=4)["ok"])
        self.assertEqual(seen[-1][0], "bulwark.plan")
        self.assertEqual((seen[-1][1]["tool"], seen[-1][1]["x"], seen[-1][1]["y"]), ("gun", 3, 4))
        self.assertFalse(self.act(self.b, "plan", round=round_id, tool="nuke", x=3, y=4)["ok"])
        self.assertFalse(self.act(self.d, "plan", round=round_id, tool="gun", x=3, y=4)["ok"])


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class WindowTests(unittest.TestCase):
    def test_jump_plan_zoom_fullscreen_and_kids_sounds(self) -> None:
        blocked = {(5, 5), (6, 5)}
        moves = [[0, -1]] * 3 + [[-1, 0]] * 5 + [[1, 0]] * 8
        x, y, walked = 5.5, 5.5, []
        for mx, my in moves:
            x, y = R.step_avatar(x, y, mx, my, 0.05, blocked)
            walked.append([x, y])
        data = json.dumps({"moves": moves, "walked": walked, "ticks": R.JUMP_TICKS})
        result = subprocess.run(["node", "-", str(MINIGAMES), data], input=SCRIPT, capture_output=True, text=True,
                                timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertAlmostEqual(B.TICK_SECONDS * R.JUMP_TICKS, 0.6)
