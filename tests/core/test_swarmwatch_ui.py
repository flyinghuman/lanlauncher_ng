"""Window part of Swarm Watch (LLNG-498), run through Node."""

from __future__ import annotations

import json
import random
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from src.core.party import swarmwatch_rules as R

MINIGAMES = Path("src/frontend/app/minigames").resolve()
LOCALES = Path("src/frontend/app/locales")

SCRIPT = r"""
const assert = require("assert");
const fs = require("fs");
const Core = require(process.argv[1]);
const U = require(process.argv[2]);
const input = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
const t = (_key, fallback) => fallback;

// The same walk as on the server, step for step.
let [x, y] = input.start;
const walked = input.moves.map(([mx, my]) => ([x, y] = Core.stepPlayer(x, y, mx, my, input.speed, 1 / 20)));
assert.deepStrictEqual(walked, input.expected);
for (const [name, value] of Object.entries(input.constants)) assert.deepStrictEqual(Core[name], value, name);
assert.strictEqual(Core.speedOf({ speed: 2 }), input.speedOf);
assert.strictEqual(Core.dashCooldown({ dash: 2 }), input.dashCooldown);
assert.deepStrictEqual(Object.keys(U.UPGRADES).sort(), input.upgrades);

// Snapshots are unpacked and blended between two reports; shots fly on.
const buffer = [
  Core.parseSnapshot({ tick: 2, e: [[7, 1, 100, 200, 100]], p: [[1, 1000, 2000, 314, 3, 90, 0, 0, 0, 0]] }, 1000),
  Core.parseSnapshot({ tick: 4, e: [[7, 1, 120, 200, 50]], p: [[1, 1200, 2000, -314, 4, 80, 1, 50, 0, 0]], s: [[9, 10, 20, 100, 0, 1]] }, 1100),
];
assert.strictEqual(Core.sample(buffer, 1050, "enemies").get(7).x, 110);
assert.strictEqual(Core.sample(buffer, 1050, "enemies").get(7).hp, 0.5);
const player = Core.sample(buffer, 1050, "players").get(1);
assert.deepStrictEqual([player.x, player.hp, player.down, player.revive], [110, 80, true, 0.5]);
assert.ok(Math.abs(Math.abs(player.aim) - Math.PI) < 0.01, "turns the short way round");
assert.deepStrictEqual(Core.flying(buffer[1].shots[0], 0.1), [20, 20]);

// Keys, status words and the upgrade line.
assert.deepStrictEqual(U.moveFrom(new Set(["a", "w", "arrowleft"])), [-1, -1]);
const round = { status: "running", phase: "pick", wave: 3, max_wave: 15, players: [{ client_id: "me", name: "Ada", picked: false }] };
assert.strictEqual(U.statusLine(t, round, "me"), "Pick an upgrade.");
assert.strictEqual(U.statusLine(t, round, "other"), "You are watching. Join to help.");
assert.strictEqual(U.statusLine(t, { ...round, status: "finished", result: "lost" }, "me"), "The watch was overrun in wave 3.");
assert.strictEqual(U.upgradeSummary(t, { damage: 2, multi: 1 }), "Damage ×2, Spread");

// Every creature can be painted, in both modes.
const context = new Proxy({}, { get: (target, name) => (name in target ? target[name] : () => {}), set: (target, name, value) => { target[name] = value; return true; } });
for (const kids of [false, true]) {
  Core.ENEMY_RADII.forEach((_radius, kind) => Core.paintCreature(context, kind, kids));
  Core.paintPlayer(context, "#fff", kids, true);
  Core.paintShot(context, "#fff", kids);
  Core.paintOrb(context, kids);
}
"""


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class SwarmwatchScriptTests(unittest.TestCase):
    def test_movement_matches_the_server_and_the_helpers_work(self) -> None:
        rng = random.Random(3)
        x, y = start = (40.0, 620.0)
        moves = [(rng.choice((-1, 0, 1)), rng.choice((-1, 0, 1))) for _ in range(200)]
        expected = []
        for mx, my in moves:
            x, y = R.step_player(x, y, mx, my, R.speed_of({}), 1 / 20)
            expected.append([x, y])
        constants = {name: getattr(R, name) for name in (
            "WIDTH", "HEIGHT", "PLAYER_RADIUS", "PLAYER_HP", "DASH_FACTOR", "DASH_TICKS", "DASH_COOLDOWN_TICKS",
            "REVIVE_REACH", "ORBIT_RADIUS", "ORBIT_SPEED")}
        constants["PLAYER_SPEED"] = R.PLAYER_SPEED
        constants["ENEMY_RADII"] = [stats["radius"] for stats in R.ENEMIES.values()]
        data = {
            "start": start, "moves": moves, "expected": expected, "speed": R.speed_of({}), "constants": constants,
            "speedOf": R.speed_of({"speed": 2}), "dashCooldown": R.dash_cooldown({"dash": 2}),
            "upgrades": sorted(R.UPGRADES),
        }
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            result = subprocess.run(
                ["node", "-e", SCRIPT, str(MINIGAMES / "swarmwatch-core.js"), str(MINIGAMES / "swarmwatch-ui.js"), str(path)],
                capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


class SwarmwatchTextTests(unittest.TestCase):
    def test_every_text_exists_in_both_languages(self) -> None:
        script = (MINIGAMES / "swarmwatch-ui.js").read_text(encoding="utf-8")
        keys = set(re.findall(r'"(ui\.swarmwatch_[a-z_]+)"', script)) | {"ui.swarmwatch_tab"}
        for name in R.UPGRADES:
            keys |= {f"ui.swarmwatch_up_{name}{suffix}" for suffix in ("", "_text", "_kids", "_text_kids")}
        server = Path("src/core/party/swarmwatch.py").read_text(encoding="utf-8")
        keys |= {f"status.error_{message}" for message in re.findall(r'"(party_swarmwatch_[a-z_]+)"', server)}
        for language in ("en", "de"):
            texts = json.loads((LOCALES / language / "ui.json").read_text(encoding="utf-8-sig"))
            self.assertEqual(sorted(keys - set(texts)), [], language)

    def test_the_panel_has_every_element_the_window_uses(self) -> None:
        html = Path("src/frontend/app/index.html").read_text(encoding="utf-8")
        script = (MINIGAMES / "swarmwatch-ui.js").read_text(encoding="utf-8")
        for name in set(re.findall(r'"(swarmwatch-[a-z-]+)"', script)) - {"swarmwatch-guard", "swarmwatch-guard-name",
                                                                         "swarmwatch-guard-info", "swarmwatch-guard-upgrades"}:
            if name != "swarmwatch-controls":
                self.assertIn(f'id="{name}"', html, name)
        self.assertIn('id="swarmwatch-controls"', html)


if __name__ == "__main__":
    unittest.main()
