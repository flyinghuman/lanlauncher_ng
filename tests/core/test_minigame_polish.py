"""Game lists, Pulseball wobble and the Arcfall protractor (LLNG-392, LLNG-393), run through Node."""

from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path

APP = Path("src/frontend/app")
GAMES = ("rowstorm", "glowtrail", "pulseball", "skidfire", "arcfall", "bulwark", "swarmwatch", "colony", "cards", "turfline")

SCRIPT = r"""
const assert = require("assert");
const [rooms, pulseball, arcfall] = process.argv.slice(1).map((path) => require(path));
const t = (_key, fallback) => fallback;

// Game list lines and order: own games first, then those waiting for players.
const room = { room: "a", host: "Ada", status: "lobby", players: 2, max: 8, names: ["Ada", "Bo"], title: "", paused: false, mine: false };
assert.strictEqual(rooms.roomLine(t, room), "Ada's game · waiting for players · 2/8 players");
// The number on a minigame's tab (LLNG-403): finished games do not count.
assert.strictEqual(rooms.openCount([room, { ...room, status: "running" }, { ...room, status: "finished" }]), 2);
assert.strictEqual(rooms.openCount(undefined), 0);
assert.strictEqual(rooms.badgeTitle(t, 2), "Games open or running: 2");
assert.strictEqual(rooms.roomLine(t, { ...room, title: "Skat", status: "running", paused: true }), "Skat · Ada's game · paused · 2/8 players");
const sorted = rooms.sortRooms([
  { ...room, room: "f", host: "Fe", status: "finished" }, { ...room, room: "r", host: "Ro", status: "running" },
  { ...room, room: "l", host: "Li" }, { ...room, room: "m", host: "Zed", status: "running", mine: true },
]);
assert.deepStrictEqual(sorted.map((item) => item.room), ["m", "l", "r", "f"]);

// Wobble: a landing squashes the dome, then it settles back.
const states = new Map();
let shape = pulseball.wobbleStep(states, 1, { x: 100, y: 200, vx: 0, vy: -900 }, 0);
shape = pulseball.wobbleStep(states, 1, { x: 100, y: 38, vx: 0, vy: 0 }, 16);
let lowest = 0;
for (let ms = 32; ms < 400; ms += 16) lowest = Math.min(lowest, pulseball.wobbleStep(states, 1, { x: 100, y: 38, vx: 0, vy: 0 }, ms).stretch);
assert.ok(lowest < -0.08, `squashed on landing: ${lowest}`);
for (let ms = 400; ms < 3000; ms += 16) shape = pulseball.wobbleStep(states, 1, { x: 100, y: 38, vx: 0, vy: 0 }, ms);
assert.ok(Math.abs(shape.stretch) < 0.03, `settles: ${shape.stretch}`);
const rising = new Map();
for (let ms = 0; ms < 300; ms += 16) shape = pulseball.wobbleStep(rising, 2, { x: 0, y: 200, vx: 300, vy: 600 }, ms);
assert.ok(shape.stretch > 0.1, "tall while rising");
assert.ok(shape.lean > 0, "leans with the speed");

// Protractor: the knob and the aim are the same thing both ways.
const pivot = { x: 300, y: 200 };
for (const aim of [{ angle: 0, power: 5 }, { angle: 45, power: 60 }, { angle: 90, power: 100 }, { angle: 170, power: 33 }]) {
  assert.deepStrictEqual(arcfall.aimFromPoint(pivot, arcfall.knobFor(pivot, aim)), aim);
}
assert.deepStrictEqual(arcfall.aimFromPoint(pivot, { x: 500, y: 150 }), { angle: 0, power: 100 });
assert.deepStrictEqual(arcfall.aimFromPoint(pivot, { x: 250, y: 190 }), { angle: 180, power: 18 });
assert.deepStrictEqual(arcfall.aimFromPoint(pivot, { x: 300, y: 205 }), { angle: 90, power: 5 });

// Wind streaks drift with the wind and stay on the field.
let next = 0;
const rng = () => { next = (next + 0.37) % 1; return next; };
const dots = [];
arcfall.moveWindDots(dots, 0, 110, 0, 1200, 700, rng);
const before = dots.map((dot) => dot.x);
const alpha = arcfall.moveWindDots(dots, -110, 110, 0.5, 1200, 700, rng);
assert.ok(dots.every((dot, index) => dot.x < before[index] || dot.x > 1100), "blown to the left (or wrapped)");
assert.ok(alpha > arcfall.moveWindDots(dots, 10, 110, 0.1, 1200, 700, rng), "a storm shows more");
for (let step = 0; step < 200; step += 1) arcfall.moveWindDots(dots, 110, 110, 0.1, 1200, 700, rng);
assert.ok(dots.every((dot) => dot.x >= -40 && dot.x <= 1240));
"""


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class PolishScriptTests(unittest.TestCase):
    def test_room_lines_wobble_and_protractor(self) -> None:
        paths = [str((APP / "minigames" / name).resolve()) for name in ("rooms.js", "pulseball-ui.js", "arcfall-ui.js")]
        result = subprocess.run(["node", "-e", SCRIPT, *paths], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


class GameListMarkupTests(unittest.TestCase):
    def test_every_minigame_has_a_game_list_and_its_texts(self) -> None:
        html = (APP / "index.html").read_text(encoding="utf-8")
        self.assertIn('src="/app/minigames/rooms.js"', html)
        self.assertLess(html.index("minigames/rooms.js"), html.index("minigames/rowstorm"))
        for game in GAMES:
            self.assertEqual(html.count(f'id="{game}-rooms"'), 1, game)
        app = (APP / "app.js").read_text(encoding="utf-8")
        for game in GAMES:
            self.assertIn(f'add("{game}", ', app)
        keys = set(re.findall(r'"(ui\.minigame_room[a-z_]*)"', (APP / "minigames" / "rooms.js").read_text(encoding="utf-8")))
        self.assertGreaterEqual(len(keys), 10)
        for language in ("en", "de"):
            texts = (APP / "locales" / language / "ui.json").read_text(encoding="utf-8")
            for key in keys | {"status.error_party_game_room_gone", "status.error_party_game_rooms_full"}:
                self.assertIn(f'"{key}"', texts, f"{language}: {key}")


if __name__ == "__main__":
    unittest.main()
