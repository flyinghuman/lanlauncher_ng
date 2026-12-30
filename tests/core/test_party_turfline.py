"""Server side of Turfline (LLNG-649)."""

from __future__ import annotations

import json
import math
import random
import shutil
import subprocess
import unittest
from pathlib import Path

from src.core.party import turfline as T
from src.core.party.events import EVENT_DATA_MAX_BYTES, PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.service import PartyService

ADMIN_ID = "-".join(["AAAAAAA"] * 8)
CLIENTS = ["-".join([letter * 7] * 8) for letter in "BCD"]


def _server() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class TurflineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = 100.0
        registry = PartyClientRegistry(None, admin_identity=_server)
        for client_id in CLIENTS:
            registry.issue(client_id)
        self.bus = PartyEventBus()
        self.service = PartyService(registry, PartyEventBus(), admin_identity=_server, game_bus=self.bus)
        self.arena = T.PartyTurfline(self.service, clock=lambda: self.now, start_loop=lambda _f: None, rng=random.Random(5))
        self.b, self.c, self.d = (registry.get(client_id) for client_id in CLIENTS)

    def act(self, client, action, /, **payload) -> dict:
        return self.service.perform(client, action, payload)

    def game(self) -> dict:
        return self.arena._round

    def player(self, client) -> dict:
        return self.game()["players"][client.client_id]

    def started(self, *others, **options) -> str:
        self.assertTrue(self.act(self.b, "turfline.create")["ok"])
        round_id = self.game()["id"]
        for client in others:
            self.assertTrue(self.act(client, "turfline.join", round=round_id)["ok"])
        if options:
            self.assertTrue(self.act(self.b, "turfline.configure", round=round_id, **options)["ok"])
        self.assertTrue(self.act(self.b, "turfline.start", round=round_id)["ok"])
        self.now += T.COUNTDOWN_SECONDS + 1
        return round_id

    def tick(self, count: int = 1) -> None:
        for _ in range(count):
            self.arena.step(self.game()["id"], self.game()["heat"])

    def test_everyone_starts_with_a_round_patch_and_the_cells_are_counted(self) -> None:
        self.started(self.c)
        for player in self.game()["players"].values():
            self.assertGreater(player["cells"], 40)
            self.assertEqual(player["cells"], sum(1 for owner in self.game()["ground"] if owner == player["slot"]))

    def test_coming_home_with_a_loop_wins_everything_inside(self) -> None:
        self.started(self.c)
        mine = self.player(self.b)
        other = self.player(self.c)
        other.update(x=T.CENTRE, y=12.0, angle=0.0, want=0.0)
        mine.update(x=T.CENTRE, y=T.CENTRE, angle=0.0, want=0.0)
        changes: dict = {}
        for index in T.disc(T.CENTRE, T.CENTRE, 3.0):
            self.arena._take_locked(self.game(), index, mine["slot"], changes)
        before = mine["cells"]
        for heading in (0.0, math.pi / 2, math.pi, -math.pi / 2):
            mine["want"] = heading % math.tau
            self.tick(22)
        mine["want"] = math.atan2(T.CENTRE - mine["y"], T.CENTRE - mine["x"]) % math.tau
        self.tick(30)
        self.assertTrue(mine["alive"])
        self.assertGreater(mine["cells"], before + 50)
        self.assertEqual(mine["cells"], sum(1 for owner in self.game()["ground"] if owner == mine["slot"]))

    def test_cutting_a_line_takes_the_owner_out_and_counts(self) -> None:
        self.started(self.c, respawn=False)
        mine, other = self.player(self.b), self.player(self.c)
        mine.update(x=40.0, y=75.0, angle=0.0, want=0.0, line={}, path=[])
        other.update(x=90.0, y=30.0, angle=0.0, want=0.0)
        other["line"] = {T.cell_of(40.0 + T.SPEED, 75.0): 0}
        self.tick()
        self.assertFalse(other["alive"])
        self.assertEqual((other["cells"], mine["kills"]), (0, 1))
        self.assertGreater(other["final"], 0)
        # The last one standing wins when nobody comes back.
        self.assertEqual((self.game()["status"], self.game()["winner"]), ("finished", mine["name"]))

    def test_the_wall_is_deadly_and_one_comes_back(self) -> None:
        self.started(self.c)
        mine = self.player(self.b)
        mine.update(x=T.CENTRE + T.RADIUS - 0.4, y=T.CENTRE, angle=0.0, want=0.0)
        self.tick()
        self.assertFalse(mine["alive"])
        self.tick(int(3 / T.TICK_SECONDS) + 2)
        self.assertTrue(mine["alive"])
        self.assertGreater(mine["cells"], 0)

    def test_giving_up_frees_the_ground_and_the_game_goes_on(self) -> None:
        round_id = self.started(self.c, self.d)
        self.tick()
        slot = self.player(self.c)["slot"]
        self.assertTrue(self.act(self.c, "turfline.leave", round=round_id)["ok"])
        self.assertNotIn(self.c.client_id, self.game()["players"])
        self.assertNotIn(slot, self.game()["ground"])
        self.assertEqual(self.game()["status"], "running")

    def test_a_long_game_with_bots_stays_consistent_and_its_events_small(self) -> None:
        self.assertTrue(self.act(self.b, "turfline.create")["ok"])
        round_id = self.game()["id"]
        for _ in range(T.MAX_PLAYERS - 1):
            self.act(self.b, "turfline.add_bot", round=round_id)
        self.act(self.b, "turfline.start", round=round_id)
        self.now += T.COUNTDOWN_SECONDS + 1
        self.player(self.b)["auto"] = True
        self.tick(900)
        for player in self.game()["players"].values():
            self.assertEqual(player["cells"], sum(1 for owner in self.game()["ground"] if owner == player["slot"]))
        sizes = [len(json.dumps(event.data).encode()) for event in self.bus.wait(0, 0) if event.type.startswith("turfline.")]
        self.assertTrue(sizes)
        self.assertLessEqual(max(sizes), EVENT_DATA_MAX_BYTES)

@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class TurflineWindowTests(unittest.TestCase):
    def test_the_ground_and_the_ticks_and_the_arcfall_edge(self) -> None:
        paths = [str(Path(f"src/frontend/app/minigames/{name}-ui.js").resolve()) for name in ("turfline", "arcfall")]
        result = subprocess.run(["node", "-e", SCRIPT, *paths], capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


SCRIPT = r"""
const assert = require("assert");
const [turfline, arcfall] = process.argv.slice(1).map((path) => require(path));
assert.deepStrictEqual([...turfline.decodeGround([0, 2, 3, 1, 0, 1], 2)], [0, 0, 3, 0]);
const view = turfline.viewFrom({ grid: 2, radius: 1, arena: 4, tick: 5, heat: 1, left_ms: 0, ground: [0, 4],
  players: [{ slot: 1, x: 0, y: 0, angle: 0, alive: true, cells: 0 }] });
assert.ok(turfline.applyTick(view, { tick: 5, heads: [], ground: [[1, [0, 1]]] }), "already in the state");
assert.strictEqual(view.ground[0], 0);
assert.ok(turfline.applyTick(view, { at: 4, ground: [[1, [0, 1]]] }), "an older extra part");
assert.strictEqual(view.ground[0], 0);
assert.ok(turfline.applyTick(view, { tick: 6, left_ms: 1, heads: [[1, 1, 1, 0, 1, 1, 1]], ground: [[1, [0, 1]]] }));
assert.deepStrictEqual([view.ground[0], view.players.get(1).line.length], [1, 1]);
assert.strictEqual(turfline.applyTick(view, { tick: 9, heads: [] }), false);
assert.strictEqual(arcfall.stageHeight(1000, 100), 540, "the crates stay in view");
assert.strictEqual(arcfall.stageHeight(1200, 9000), 700);
const path = [[1190, 100], [10, 100]];
const middle = arcfall.pathAt({ path, sample_ms: 1000 / 30 }, 1000 / 60);
assert.ok(middle.x > 1190 || middle.x < 10, `over the edge, not back across: ${middle.x}`);
"""


if __name__ == "__main__":
    unittest.main()
