"""Rules of the minigame Rowstorm (LLNG-379), run with Node.js."""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path

SCRIPT = r"""
const assert = require("assert");
const R = require(process.argv[2]);
const W = R.WIDTH, H = R.HEIGHT;
const empty = (seed = 1) => { const g = R.createGame(seed); g.grid.fill("0"); return g; };
const put = (g, x, y, v = "1") => { g.grid[y * W + x] = v; };
const at = (g, x, y) => g.grid[y * W + x];
const row = (g, y) => g.grid.slice(y * W, (y + 1) * W).join("");
const filled = (g) => g.grid.filter((c) => c !== "0").length;
const fill = (g, y, except = []) => { for (let x = 0; x < W; x += 1) if (!except.includes(x)) put(g, x, y); };
assert.deepEqual([W, H], [12, 22]);

// Same seed, same pieces; every bag holds all seven.
const order = (seed) => { const g = R.createGame(seed); const out = []; for (let i = 0; i < 14; i += 1) { out.push(g.piece.type); R.hardDrop(g); g.grid.fill("0"); } return out.join(""); };
assert.equal(order(5), order(5));
assert.equal([...order(5).slice(0, 7)].sort().join(""), "IJLOSTZ");

// Walls stop moves; turning next to a wall steps aside.
let g = empty();
g.piece = { type: "I", r: 1, x: 0, y: 5 };
while (R.move(g, -1));
assert.ok(R.pieceCells(g.piece).every(([x]) => x === 0));
assert.ok(R.rotate(g, 1));
assert.ok(R.pieceCells(g.piece).every(([x]) => x >= 0));

// Gravity moves the piece down; a resting piece locks only after the delay.
g = empty();
g.piece = { type: "O", r: 0, x: 0, y: 0 };
R.tick(g, R.fallInterval(g));
assert.equal(g.piece.y, 1);
g.piece.y = H - 2;
R.tick(g, 499);
assert.equal(filled(g), 0);
R.tick(g, 1);
assert.equal(filled(g), 4);
// While a field switch is running nothing locks.
g = empty(); g.frozen = true; g.piece = { type: "O", r: 0, x: 0, y: H - 2 };
R.tick(g, 5000);
assert.equal(R.hardDrop(g), false);
assert.equal(filled(g), 0);

// Clearing rows scores, counts, attacks, collects specials and creates new ones.
g = empty();
for (let y = H - 4; y < H; y += 1) fill(g, y, [0]);
put(g, 3, H - 1, "n"); put(g, 4, H - 4, "c"); put(g, 5, H - 5, "2"); put(g, 6, H - 5, "2");
put(g, 7, H - 5, "2"); put(g, 8, H - 5, "2");
g.piece = { type: "I", r: 1, x: -2, y: 0 };
assert.ok(R.hardDrop(g));
assert.equal(g.lines, 4);
assert.equal(g.score, 800 + H - 4);
assert.deepEqual(g.outbox, [{ type: "lines", count: 4 }]);
assert.deepEqual(g.inv, ["n", "c"], "bottom row first");
assert.equal(filled(g), 4);
assert.equal(g.grid.filter((c) => c in R.SPECIALS).length, 4);
assert.equal(R.level({ lines: 25 }), 3);
assert.ok(R.fallInterval({ lines: 200 }) >= 80);

// The inventory is limited and used in order.
g.inv = Array(18).fill("a");
for (let y = H - 1; y > H - 2; y -= 1) fill(g, y, [0, 1]);
put(g, 2, H - 1, "z");
g.piece = { type: "O", r: 0, x: 0, y: 0 };
R.hardDrop(g);
assert.equal(g.inv.length, 18);
g.inv = ["a", "n"];
assert.equal(R.useSpecial(g), "a");
R.refundSpecial(g, "a");
assert.deepEqual(g.inv, ["a", "n"]);

// Holding swaps the piece once per turn.
g = empty();
const first = g.piece.type, second = g.next[0];
assert.ok(R.hold(g));
assert.deepEqual([g.hold, g.piece.type], [first, second]);
assert.equal(R.hold(g), false);

// Garbage rows push the stack up and have exactly one hole; too high ends the game.
g = empty(); g.piece = null; put(g, 0, H - 1, "3");
R.addGarbage(g, 2);
assert.equal(at(g, 0, H - 3), "3");
assert.equal([...row(g, H - 1)].filter((c) => c === "0").length, 1);
R.addGarbage(g, H);
assert.ok(g.over);

// Every special, on the field of its target.
const use = (code, setup) => { const game = empty(7); game.piece = null; setup(game); R.applySpecial(game, code); return game; };
g = use("a", () => {}); assert.equal(filled(g), W - 1);
g = use("b", (x) => put(x, 0, H - 1, "n")); assert.ok("12345".includes(at(g, 0, H - 1)));
g = use("c", (x) => { fill(x, H - 1); put(x, 2, H - 2, "4"); }); assert.deepEqual([filled(g), at(g, 2, H - 1)], [1, "4"]);
g = use("g", (x) => { fill(x, H - 3, [0]); put(x, 0, 2); put(x, 5, H - 5, "2"); });
assert.deepEqual([g.lines, filled(g), at(g, 5, H - 1)], [1, 1, "2"]);
g = use("l", (x) => { put(x, 4, H - 1, "1"); put(x, 9, H - 1, "2"); }); assert.equal(row(g, H - 1), "120000000000");
g = use("n", (x) => fill(x, H - 1)); assert.equal(filled(g), 0);
g = use("o", (x) => { fill(x, H - 1); put(x, 5, H - 1, "o"); });
assert.deepEqual([...row(g, H - 1)].slice(3, 8).join(""), "10001");
assert.equal(g.grid.slice(0, W * H / 2).filter((c) => c !== "0").length, 2, "the two neighbours land higher up");
g = use("q", (x) => put(x, 5, H - 1, "3")); assert.equal(filled(g), 1);
assert.ok([3, 4, 5, 6, 7].includes(row(g, H - 1).indexOf("3")));
g = use("r", (x) => { fill(x, H - 1); fill(x, H - 2); }); assert.equal(filled(g), 14);
g = use("s", (x) => fill(x, H - 1)); assert.equal(filled(g), W);
g = use("z", (x) => fill(x, H - 1)); assert.equal(row(g, H - 1), "010101010101");
R.applySpecial(g, "z"); assert.equal(filled(g), 0, "the other columns next time");
g = empty(); const before = g.piece.type; R.applySpecial(g, "p"); assert.notEqual(g.piece.type, before);
assert.equal(R.applySpecial(g, "x"), false);

// A switched field loses its top rows and keeps the rest.
g = empty(); const other = empty(); put(other, 0, 0, "5"); put(other, 0, H - 1, "5"); put(g, 1, H - 1, "4");
const old = R.switchGrid(g, R.encode(other));
assert.deepEqual([at(g, 0, 0), at(g, 0, H - 1)], ["0", "5"]);
assert.equal(R.decode(old)[(H - 1) * W + 1], "4");

// Compact forms and resuming after a reload.
g = R.createGame(11);
for (let i = 0; i < 5; i += 1) R.hardDrop(g);
assert.match(R.encode(g), /^[0-5abcglnopqrsz]{264}$/);
assert.deepEqual(R.decodePiece(R.encodePiece(g)), g.piece);
const again = R.restore(11, { field: R.encode(g), pieces: g.drawn, inv: "an", hold: "T", score: 9, lines: 12 });
assert.deepEqual([again.drawn, again.next, again.piece.type], [g.drawn, g.next, g.piece.type]);
assert.deepEqual([again.inv, again.hold, again.lines], [["a", "n"], "T", 12]);
assert.equal(R.decodePiece("x,1,2,3"), null);

assert.equal(R.piecesPerMinute(30, 60000), 30);
assert.equal(R.piecesPerMinute(3, 0), 0);
assert.equal(R.averageLevel([1, 2]), 1.5);
assert.equal(R.averageLevel([]), 0);
"""


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class RowstormRuleTests(unittest.TestCase):
    def test_rules(self) -> None:
        source = Path("src/frontend/app/minigames/rowstorm.js").resolve()
        result = subprocess.run(
            ["node", "-", str(source)], input=SCRIPT, capture_output=True, text=True, timeout=60, check=False
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
