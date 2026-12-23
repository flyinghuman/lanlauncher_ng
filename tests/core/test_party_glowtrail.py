"""Server side of Glowtrail (LLNG-382)."""

from __future__ import annotations

import random
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from src.core.party import glowtrail as G
from src.core.party.activity import PartyActivity
from src.core.party.events import PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.service import PartyService
from src.core.party.tournament import PartyTournaments

ADMIN_ID = "-".join(["AAAAAAA"] * 8)
CLIENTS = ["-".join([letter * 7] * 8) for letter in "BCDE"]


def _server() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class GlowtrailTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.now = 100.0
        self.loops: list = []
        registry = PartyClientRegistry(None, admin_identity=_server)
        for client_id in CLIENTS:
            registry.issue(client_id)
        self.bus = PartyEventBus()
        self.service = PartyService(registry, PartyEventBus(), admin_identity=_server, game_bus=self.bus)
        self.activity = PartyActivity(self.service)
        self.tournaments = PartyTournaments(self.service, Path(temp.name), shuffle=lambda _s: None)
        self.arena = G.PartyGlowtrail(
            self.service, record_win=self.tournaments.record_game_win, playing=self.activity.set_minigame,
            clock=lambda: self.now, start_loop=self.loops.append, rng=random.Random(7),
        )
        self.b, self.c, self.d, self.e = (registry.get(client_id) for client_id in CLIENTS)

    def act(self, client, action, /, **payload) -> dict:
        return self.service.perform(client, action, payload)

    def round(self) -> dict:
        return self.act(_server(), "glowtrail.state")["round"]

    def open_round(self, *others) -> str:
        self.assertTrue(self.act(self.b, "glowtrail.create")["ok"])
        round_id = self.round()["id"]
        for client in others:
            self.assertTrue(self.act(client, "glowtrail.join", round=round_id)["ok"])
        return round_id

    def place(self, slot: int, x: int, y: int, direction: int) -> None:
        """Put a bike somewhere specific for a test (rewrites its trail)."""
        game = self.arena._round
        player = next(p for p in game["players"].values() if p["slot"] == slot)
        size = game["size"]
        for cx, cy in player["trail"]:
            game["grid"][cy * size + cx] = 0
        player.update(x=x, y=y, dir=direction, trail=[(x, y)])
        game["grid"][y * size + x] = slot

    def started(self, *others) -> str:
        round_id = self.open_round(*others)
        self.assertTrue(self.act(self.b, "glowtrail.start", round=round_id)["ok"])
        self.assertEqual(len(self.loops), 1)
        self.now += G.COUNTDOWN_SECONDS
        return round_id

    def test_pause_stop_and_reset(self) -> None:
        round_id = self.started(self.c)
        heat = self.arena._round["heat"]
        self.arena.step(round_id, heat)
        tick = self.arena._round["tick"]
        self.assertEqual(self.act(self.e, "glowtrail.pause", round=round_id, paused=True)["message"], "party_glowtrail_not_playing")
        self.assertTrue(self.act(self.c, "glowtrail.pause", round=round_id, paused=True)["ok"])
        self.assertTrue(self.round()["paused"])
        self.assertTrue(self.arena.step(round_id, heat), "the loop waits")
        self.assertEqual(self.arena._round["tick"], tick)
        self.now += 5
        self.assertTrue(self.act(self.c, "glowtrail.pause", round=round_id, paused=False)["ok"])
        self.assertEqual(self.round()["resume_ms"], 1500)
        self.arena.step(round_id, heat)
        self.assertEqual(self.arena._round["tick"], tick, "still in the resume delay")
        self.now += 1.5
        self.arena.step(round_id, heat)
        self.assertEqual(self.arena._round["tick"], tick + 1)

        self.assertEqual(self.act(self.c, "glowtrail.stop", round=round_id)["message"], "party_manager_required")
        self.assertTrue(self.act(self.b, "glowtrail.stop", round=round_id)["ok"])
        view = self.round()
        self.assertEqual((view["status"], view["stopped"], view["winner"]), ("finished", True, ""))
        self.assertEqual([p["wins"] for p in view["players"]], [0, 0], "a stopped heat counts no win")
        self.assertFalse(self.arena.step(round_id, heat))
        self.assertEqual(self.act(_server(), "glowtrail.record", round=round_id)["message"], "party_glowtrail_no_match")

        next(iter(self.arena._round["players"].values()))["wins"] = 3
        self.assertEqual(self.act(self.c, "glowtrail.reset", round=round_id)["message"], "party_manager_required")
        self.assertTrue(self.act(self.b, "glowtrail.reset", round=round_id)["ok"])
        view = self.round()
        self.assertEqual((view["status"], view["stopped"], view["heat"]), ("countdown", False, heat + 1))
        self.assertEqual([p["wins"] for p in view["players"]], [0, 0])
        self.assertEqual(len(self.loops), 2)

    def test_lobby_needs_two_and_only_creator_or_manager_starts(self) -> None:
        round_id = self.open_round()
        self.assertEqual(self.act(self.b, "glowtrail.start", round=round_id)["message"], "party_glowtrail_too_few")
        self.act(self.c, "glowtrail.join", round=round_id)
        self.assertEqual(self.act(self.c, "glowtrail.start", round=round_id)["message"], "party_manager_required")
        self.assertEqual(self.act(self.c, "glowtrail.create")["message"], "party_glowtrail_busy")
        self.assertTrue(self.act(_server(), "glowtrail.start", round=round_id)["ok"])
        self.assertEqual(self.round()["status"], "countdown")

    def test_start_places_bikes_on_free_distinct_cells(self) -> None:
        self.started(self.c, self.d)
        round_ = self.round()
        cells = {(p["x"], p["y"]) for p in round_["players"]}
        self.assertEqual(len(cells), 3)
        self.assertEqual(round_["size"], G.arena_size(3))
        for player in round_["players"]:
            self.assertEqual(player["trail"], [[player["x"], player["y"]]])

    def test_countdown_holds_bikes_then_ticks_move_one_cell(self) -> None:
        round_id = self.open_round(self.c)
        self.act(self.b, "glowtrail.start", round=round_id)
        heat = self.arena._round["heat"]
        before = [(p["x"], p["y"]) for p in self.round()["players"]]
        self.assertTrue(self.arena.step(round_id, heat))
        self.assertEqual([(p["x"], p["y"]) for p in self.round()["players"]], before)
        self.now += G.COUNTDOWN_SECONDS
        self.place(1, 10, 10, 1)
        self.place(2, 10, 30, 3)
        self.assertTrue(self.arena.step(round_id, heat))
        players = {p["slot"]: p for p in self.round()["players"]}
        self.assertEqual((players[1]["x"], players[1]["y"]), (11, 10))
        self.assertEqual((players[2]["x"], players[2]["y"]), (9, 30))
        self.assertEqual(self.round()["status"], "running")
        self.assertEqual(self.round()["tick"], 1)

    @patch.object(G, "TRAIL_CELLS", 12)
    def test_walls_fade_behind_the_bike(self) -> None:
        """LLNG-435: a wall is TRAIL_CELLS long; older cells vanish and stop being obstacles."""
        round_id = self.started(self.c)
        heat = self.arena._round["heat"]
        game = self.arena._round
        size = game["size"]
        self.place(1, 2, 2, 1)  # east along the top, plenty of room
        self.place(2, 2, size - 3, 1)
        published = []
        self.arena._service.game_bus.publish = lambda name, data: published.append((name, data))
        for _ in range(G.TRAIL_CELLS + 4):
            self.assertTrue(self.arena.step(round_id, heat))
        me = next(p for p in game["players"].values() if p["slot"] == 1)
        self.assertEqual(len(me["trail"]), G.TRAIL_CELLS)
        self.assertEqual(me["trail"][-1], (me["x"], me["y"]))
        first_cell = (2, 2)
        self.assertEqual(game["grid"][first_cell[1] * size + first_cell[0]], 0, "the old end is free again")
        self.assertEqual(game["grid"][me["y"] * size + me["x"]], 1)
        ticks = [data for name, data in published if name == "glowtrail.tick"]
        self.assertNotIn("1", ticks[0]["expired"], "nothing fades while the wall is still short")
        self.assertEqual(ticks[-1]["expired"].get("1"), 1)
        self.assertEqual(self.round()["players"][0]["trail"][0], list(me["trail"][0]))

    @patch.object(G, "TRAIL_CELLS", 6)
    @patch.object(G, "BOX_BONUS", 10)
    def test_food_boxes_lie_around_prolong_the_wall_and_come_back(self) -> None:
        """LLNG-528: eating a box lengthens the own wall; new boxes keep appearing during the heat."""
        round_id = self.started(self.c)
        heat = self.arena._round["heat"]
        game = self.arena._round
        size = game["size"]
        self.assertEqual(len(game["boxes"]), G.box_target(2))
        self.assertEqual(len(self.round()["boxes"]), G.box_target(2))
        for x, y in game["boxes"]:
            self.assertEqual(game["grid"][y * size + x], 0)
        self.place(1, 2, 2, 1)
        self.place(2, 2, size - 3, 1)
        game["boxes"] = {(5, 2)}
        published = []
        self.arena._service.game_bus.publish = lambda name, data: published.append((name, data))
        me = next(p for p in game["players"].values() if p["slot"] == 1)
        for _ in range(3):
            self.assertTrue(self.arena.step(round_id, heat))
        self.assertEqual(me["trail_max"], G.TRAIL_CELLS + G.BOX_BONUS)
        self.assertNotIn((5, 2), game["boxes"])
        ticks = [data for name, data in published if name == "glowtrail.tick"]
        self.assertEqual([t["box_taken"] for t in ticks if t["box_taken"]], [[[5, 2, 1]]])
        # The longer wall really stays longer.
        for _ in range(G.TRAIL_CELLS + G.BOX_BONUS + 4):
            self.assertTrue(self.arena.step(round_id, heat))
        self.assertEqual(len(me["trail"]), G.TRAIL_CELLS + G.BOX_BONUS)
        # Eaten boxes are replaced after a while, never on a wall or next to a bike.
        game["boxes"] = set()
        game["box_wait"] = 1
        appeared = []
        self.arena._service.game_bus.publish = lambda name, data: appeared.extend(data["box_new"])
        self.arena.step(round_id, heat)
        self.assertEqual(len(appeared), 1)
        x, y = appeared[0]
        self.assertEqual(game["grid"][y * size + x], 0)
        self.assertEqual(game["boxes"], {(x, y)})

    def test_a_new_heat_resets_the_wall_length_and_the_boxes(self) -> None:
        self.started(self.c)
        game = self.arena._round
        for player in game["players"].values():
            player["trail_max"] = 300
        game["boxes"] = set()
        self.arena._begin_locked(game)
        self.assertTrue(all(p["trail_max"] == G.TRAIL_CELLS for p in game["players"].values()))
        self.assertEqual(len(game["boxes"]), G.box_target(2))

    @patch.object(G, "TRAIL_CELLS", 12)
    def test_boost_drops_two_cells_per_tick(self) -> None:
        round_id = self.started(self.c)
        heat = self.arena._round["heat"]
        game = self.arena._round
        self.place(1, 2, 2, 1)
        self.place(2, 2, game["size"] - 3, 1)
        me = next(p for p in game["players"].values() if p["slot"] == 1)
        me["trail"] = [(x, 2) for x in range(2, 2 + G.TRAIL_CELLS)]
        me.update(x=2 + G.TRAIL_CELLS - 1, y=2, boost_left=3)
        for cell in me["trail"]:
            game["grid"][cell[1] * game["size"] + cell[0]] = 1
        published = []
        self.arena._service.game_bus.publish = lambda name, data: published.append((name, data))
        self.arena.step(round_id, heat)
        self.assertEqual([d for n, d in published if n == "glowtrail.tick"][-1]["expired"]["1"], 2)
        self.assertEqual(len(me["trail"]), G.TRAIL_CELLS)

    def test_a_crashed_wall_dissolves_but_keeps_the_crash_cell(self) -> None:
        round_id = self.started(self.c, self.d)
        heat = self.arena._round["heat"]
        game = self.arena._round
        size = game["size"]
        self.place(1, size - 1, 5, 1)  # leaves the arena next tick
        self.place(2, 5, 30, 2)
        self.place(3, 20, 20, 1)
        me = next(p for p in game["players"].values() if p["slot"] == 1)
        me["trail"] = [(size - 1 - n, 5) for n in range(10, -1, -1)]
        for cell in me["trail"]:
            game["grid"][cell[1] * size + cell[0]] = 1
        published = []
        self.arena._service.game_bus.publish = lambda name, data: published.append((name, data))
        self.arena.step(round_id, heat)
        self.assertFalse(me["alive"])
        self.assertEqual([d for n, d in published if n == "glowtrail.tick"][-1]["expired"]["1"], G.DEREZ_CELLS)
        self.assertEqual(len(me["trail"]), 11 - G.DEREZ_CELLS)
        for _ in range(4):
            self.arena.step(round_id, heat)
        self.assertEqual(len(me["trail"]), 1, "the crash site stays")
        self.assertEqual(game["grid"][me["trail"][0][1] * size + me["trail"][0][0]], 1)

    def test_turns_are_relative_and_queue_two(self) -> None:
        round_id = self.started(self.c)
        heat = self.arena._round["heat"]
        self.place(1, 10, 10, 1)  # east
        self.place(2, 30, 30, 1)
        self.assertTrue(self.act(self.b, "glowtrail.turn", round=round_id, turn="left")["ok"])
        self.act(self.b, "glowtrail.turn", round=round_id, turn="left")
        self.act(self.b, "glowtrail.turn", round=round_id, turn="left")  # third one is dropped
        self.assertEqual(self.act(self.b, "glowtrail.turn", round=round_id, turn="up")["message"], "party_action_invalid")
        self.arena.step(round_id, heat)
        me = self.round()["players"][0]
        self.assertEqual((me["x"], me["y"], me["dir"]), (10, 9, 0))  # north
        self.arena.step(round_id, heat)
        me = self.round()["players"][0]
        self.assertEqual((me["x"], me["y"], me["dir"]), (9, 9, 3))  # west
        self.arena.step(round_id, heat)
        self.assertEqual(self.round()["players"][0]["dir"], 3)

    def test_steering_by_the_map_counts_the_waiting_turns(self) -> None:
        round_id = self.started(self.c)
        self.place(1, 10, 10, 0)
        me = self.arena._round["players"][self.b.client_id]

        def go(heading):
            return self.act(self.b, "glowtrail.turn", round=round_id, heading=heading)

        go(0)  # straight on
        go(2)  # reversing is ignored
        self.assertEqual(list(me["turns"]), [])
        go(3)
        go(2)  # west, then south: two left turns wait
        self.assertEqual(list(me["turns"]), [-1, -1])
        go(0)  # the queue is full: replaces the newest, counted from west
        self.assertEqual(list(me["turns"]), [-1, 1])
        self.assertFalse(go(4)["ok"])

    def test_wall_crash_ends_round_and_counts_win(self) -> None:
        round_id = self.started(self.c)
        heat = self.arena._round["heat"]
        size = self.arena._round["size"]
        self.place(1, size - 1, 5, 1)  # next step leaves the arena
        self.place(2, 5, 30, 2)
        self.assertFalse(self.arena.step(round_id, heat))
        round_ = self.round()
        players = {p["slot"]: p for p in round_["players"]}
        self.assertEqual(round_["status"], "finished")
        self.assertEqual((players[1]["alive"], players[1]["place"]), (False, 2))
        self.assertEqual((players[2]["place"], players[2]["wins"]), (1, 1))
        self.assertEqual(round_["winner"], self.c.nickname)

    def test_trails_and_head_on_collisions(self) -> None:
        round_id = self.started(self.c, self.d)
        heat = self.arena._round["heat"]
        self.place(1, 10, 10, 1)  # east, into cell (11, 10)
        self.place(2, 12, 10, 3)  # west, into the same cell
        self.place(3, 11, 20, 0)  # north, free run
        self.arena.step(round_id, heat)
        players = {p["slot"]: p for p in self.round()["players"]}
        self.assertFalse(players[1]["alive"])
        self.assertFalse(players[2]["alive"])
        self.assertEqual(players[1]["place"], players[2]["place"])
        self.assertEqual(players[3]["place"], 1)

    def test_running_into_a_trail_crashes(self) -> None:
        round_id = self.started(self.c, self.d)
        heat = self.arena._round["heat"]
        self.place(1, 10, 10, 1)
        self.place(2, 11, 12, 0)  # north: (11, 11), then into slot 1's trail at (11, 10)
        self.place(3, 40, 40, 1)
        self.arena.step(round_id, heat)  # slot 1 -> (11,10), slot 2 -> (11,11)
        self.arena.step(round_id, heat)  # slot 2 -> (11,10) is trail: crash
        players = {p["slot"]: p for p in self.round()["players"]}
        self.assertTrue(players[1]["alive"])
        self.assertFalse(players[2]["alive"])
        self.assertEqual(players[2]["place"], 3)

    def test_boost_moves_two_cells_then_recharges(self) -> None:
        round_id = self.started(self.c)
        heat = self.arena._round["heat"]
        self.place(1, 5, 5, 2)  # south
        self.place(2, 40, 5, 2)
        self.assertTrue(self.act(self.b, "glowtrail.boost", round=round_id)["ok"])
        self.assertEqual(self.act(self.b, "glowtrail.boost", round=round_id)["message"], "party_glowtrail_boost_empty")
        self.arena.step(round_id, heat)
        me = self.round()["players"][0]
        self.assertEqual((me["x"], me["y"]), (5, 7))
        self.assertEqual(len(self.arena._round["players"][CLIENTS[0]]["trail"]), 3)
        for _ in range(G.BOOST_TICKS):
            self.arena.step(round_id, heat)
        self.assertEqual(self.act(self.b, "glowtrail.boost", round=round_id)["message"], "party_glowtrail_boost_empty")
        self.assertFalse(self.round()["players"][0]["boost_ready"])

    def test_tick_event_carries_moves_for_all_clients(self) -> None:
        round_id = self.started(self.c)
        heat = self.arena._round["heat"]
        self.place(1, 5, 5, 2)
        self.place(2, 40, 5, 2)
        head = self.bus.head
        self.arena.step(round_id, heat)
        events = [event for event in self.bus.wait(head, 0) if event.type == "glowtrail.tick"]
        self.assertEqual(events[-1].data["moves"], {"1": [[5, 6]], "2": [[40, 6]]})
        self.assertIsNone(events[-1].audience)

    def test_bots_fill_seats_and_steer_clear_of_walls(self) -> None:
        round_id = self.open_round()
        for _ in range(3):
            self.assertTrue(self.act(self.b, "glowtrail.add_bot", round=round_id)["ok"])
        self.assertEqual(self.act(self.c, "glowtrail.add_bot", round=round_id)["message"], "party_manager_required")
        self.act(self.b, "glowtrail.leave", round=round_id)
        self.assertEqual(self.round()["creator_id"], CLIENTS[0], "the creator keeps control and watches the bots")
        self.assertEqual(len(self.round()["players"]), 3)
        self.act(self.b, "glowtrail.join", round=round_id)
        bot_slot = next(p["slot"] for p in self.round()["players"] if p["bot"])
        self.assertTrue(self.act(self.b, "glowtrail.remove_bot", round=round_id, slot=bot_slot)["ok"])
        self.assertEqual(len(self.round()["players"]), 3)
        self.act(self.b, "glowtrail.start", round=round_id)
        self.now += G.COUNTDOWN_SECONDS
        heat = self.arena._round["heat"]
        self.place(1, 1, 1, 1)  # the human rides east along the top wall for a while
        ticks = 0
        while self.arena.step(round_id, heat) and ticks < 2000:
            ticks += 1
        self.assertEqual(self.round()["status"], "finished")
        self.assertGreater(ticks, 40, "bots should survive a while")

    def test_the_heat_ends_when_every_person_is_out_even_with_bots_left(self) -> None:
        round_id = self.open_round()
        for _ in range(2):
            self.assertTrue(self.act(self.b, "glowtrail.add_bot", round=round_id)["ok"])
        self.act(self.b, "glowtrail.start", round=round_id)
        self.now += G.COUNTDOWN_SECONDS
        heat = self.arena._round["heat"]
        size = self.arena._round["size"]
        self.place(1, size - 1, 5, 1)  # the only person leaves the arena at the next step
        self.assertFalse(self.arena.step(round_id, heat))
        round_ = self.round()
        self.assertEqual(round_["status"], "finished")
        alive = [p for p in round_["players"] if p["alive"]]
        self.assertTrue(alive and all(p["bot"] for p in alive), "bots were still riding when the heat ended")
        self.assertFalse([p for p in round_["players"] if not p["bot"] and p["place"] == 1])
        if len(alive) > 1:
            self.assertEqual(round_["winner"], "", "several bots left: nobody wins")
            self.assertTrue(all(p["place"] == 0 and p["wins"] == 0 for p in alive))

    def test_rematch_keeps_wins_and_stops_old_loop(self) -> None:
        round_id = self.started(self.c)
        heat = self.arena._round["heat"]
        size = self.arena._round["size"]
        self.place(1, size - 1, 5, 1)
        self.place(2, 5, 30, 2)
        self.arena.step(round_id, heat)
        self.assertTrue(self.act(self.b, "glowtrail.rematch", round=round_id)["ok"])
        self.assertEqual(self.round()["heat"], 2)
        self.assertEqual(self.round()["status"], "countdown")
        self.assertEqual({p["slot"]: p["wins"] for p in self.round()["players"]}, {1: 0, 2: 1})
        self.assertFalse(self.arena.step(round_id, heat), "the old heat's loop stops")

    def test_offline_player_leaves_lobby_and_empty_round_closes(self) -> None:
        round_id = self.open_round(self.c)
        self.arena._offline(CLIENTS[1])
        self.assertEqual([p["slot"] for p in self.round()["players"]], [1])
        self.act(self.b, "glowtrail.leave", round=round_id)
        self.assertIsNone(self.round())

    def test_record_enters_duel_into_tournament(self) -> None:
        created = self.act(_server(), "tournament.create", title="Cup", format="single", team_size=1, game="Glowtrail")
        tid = created.get("id") or created.get("tournament", {}).get("id")
        for client in (self.b, self.c):
            self.act(client, "tournament.join", id=tid)
        self.act(_server(), "tournament.start", id=tid)
        round_id = self.started(self.c)
        heat = self.arena._round["heat"]
        size = self.arena._round["size"]
        self.place(1, 5, 30, 2)
        self.place(2, size - 1, 5, 1)
        self.arena.step(round_id, heat)
        self.assertEqual(self.act(self.b, "glowtrail.record", round=round_id)["message"], "party_manager_required")
        self.assertTrue(self.act(_server(), "glowtrail.record", round=round_id)["ok"])
        self.assertEqual(self.act(_server(), "glowtrail.record", round=round_id)["message"],
                         "party_glowtrail_already_recorded")


if __name__ == "__main__":
    unittest.main()
