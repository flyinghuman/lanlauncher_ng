"""Space Engineer: blueprints, crew, building rules, economy and bots (LLNG-610)."""

from __future__ import annotations

import random
import tempfile
import unittest
from pathlib import Path

from src.core.party import colony_rules as R
from src.core.party.events import PartyEventBus
from src.core.party.colony import IDLE_SECONDS, ColonyStore, PartyColony
from src.core.party.identity import PartyClient


class _Bus:
    closed = False

    def __init__(self) -> None:
        self.events: list[tuple[str, dict]] = []

    def publish(self, event_type, data=None, **_kwargs):
        self.events.append((event_type, data or {}))


class _Service:
    def __init__(self) -> None:
        self.game_bus = _Bus()
        self.actions = {}

    def register_game_action(self, name, handler, **_kwargs):
        self.actions[name] = handler

    def add_offline_listener(self, listener):
        self.offline = listener

    def is_manager(self, _client):
        return False


def _client(name: str) -> PartyClient:
    return PartyClient(client_id=name, nickname=name)


class BlueprintTests(unittest.TestCase):
    def test_every_blueprint_can_be_built_in_support_order(self) -> None:
        for seed in range(60):
            for building in R.BUILDING_KINDS:
                parts = R.blueprint(building, seed)
                for level in range(2, 5):
                    parts = R.extension(parts, building, level, seed)
                pending = list(parts)
                while pending:
                    ready = [part for part in pending if R.placeable(parts, part)]
                    self.assertTrue(ready, (building, seed))
                    for part in ready:
                        part["done"] = True
                    pending = [part for part in pending if not part["done"]]
                places = {(p["x"], p["y"], p["z"]) for p in parts}
                self.assertEqual(len(places), len(parts), (building, seed))

    def test_part_types_are_shared_out(self) -> None:
        for count in range(2, R.MAX_PLAYERS + 1):
            hands = R.deal([str(i) for i in range(count)])
            self.assertEqual(sorted(sum(hands.values(), [])), sorted(R.KINDS))
            self.assertTrue(all(len(hand) < len(R.KINDS) for hand in hands.values()))


class EconomyTests(unittest.TestCase):
    def test_the_colony_recovers_from_nothing_in_winter(self) -> None:
        colony = R.new_colony(1)
        colony["time"] = R.SEASON_SECONDS
        colony["stock"] = {name: 0.0 for name in colony["stock"]}
        for _ in range(200):
            report = R.step_economy(colony, 1.0)
        self.assertGreater(colony["stock"]["iron"], 100)
        self.assertGreaterEqual(colony["population"], R.CAPSULE_PEOPLE)
        self.assertEqual(report["supplied"], 1.0)

    def test_surplus_becomes_hydrogen_and_covers_a_dark_time(self) -> None:
        colony = R.new_colony(1)
        for kind in ("solar", "solar", "hydrogen"):
            colony["buildings"].append({"id": len(colony["buildings"]) + 1, "kind": kind, "level": 1,
                                        "damaged": False, "project": "", "parts": [], "plot": 0})
        for _ in range(100):
            R.step_economy(colony, 1.0)
        self.assertGreater(colony["stock"]["hydrogen"], 300)


class TubeTests(unittest.TestCase):
    def test_the_crew_lays_one_tube_after_the_other_without_any_builder(self) -> None:
        colony = R.new_colony(1)
        for number, kind in ((1, "mine"), (2, "solar")):
            colony["buildings"].append({"id": number, "kind": kind, "level": 1, "plot": number, "damaged": False,
                                        "project": "", "parts": []})
        R.step_economy(colony, 1.0)
        self.assertEqual(len(colony["tubes"]), 1)
        self.assertLess(colony["tubes"][0][2], 1.0)
        for _ in range(200):
            R.step_economy(colony, 1.0)
        self.assertEqual(R.connected(colony), {1, 2})

    def test_a_tube_raises_what_a_works_makes(self) -> None:
        def mined(tubes):
            colony = R.new_colony(1)
            colony["buildings"].append({"id": 1, "kind": "mine", "level": 1, "plot": 0, "damaged": False,
                                        "project": "", "parts": []})
            colony["tubes"] = tubes
            R.step_economy(colony, 1.0)
            return colony["stock"]["ore"]

        self.assertAlmostEqual(mined([[1, 0, 1.0]]), mined([[1, 0, 0.0]]) * R.TUBE_BONUS, delta=0.2)

    def test_a_colony_of_an_earlier_version_loads(self) -> None:
        colony = R.new_colony(1)
        for key in ("depot", "tubes", "launched", "fuelled"):
            del colony[key]
        for name in ("alloy", "fuel", "machines", "research"):
            del colony["stock"][name]
        colony["buildings"].append({"id": 1, "kind": "habitat", "level": 2, "plot": 0, "damaged": False,
                                    "project": "", "parts": []})
        R.step_economy(R.normalise(colony), 1.0)
        self.assertEqual(R.connected(colony), {1})
        self.assertEqual(colony["depot"], [0.0, 0.0])

    def test_a_warehouse_adds_room_once(self) -> None:
        colony = R.new_colony(1)
        colony["buildings"].append({"id": 1, "kind": "warehouse", "level": 2, "plot": 0, "damaged": False,
                                    "project": "", "parts": []})
        colony["stock"]["iron"] = 10 ** 9
        R.step_economy(colony, 0.0)
        holds = R.BUILDINGS["warehouse"]["holds"]["iron"]
        self.assertEqual(colony["stock"]["iron"], R.STOCK_LIMIT["iron"] * R.factor(2) + holds * R.factor(2))


class GameTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = 100.0
        self.service = _Service()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.game = PartyColony(self.service, clock=lambda: self.now, start_loop=lambda _target: None,
                                rng=random.Random(3), store=ColonyStore(self.folder))

    def act(self, name: str, who: str = "ada", **payload):
        if self.game._round is not None:
            payload.setdefault("round", self.game._round["id"])
        return self.service.actions[f"colony.{name}"](_client(who), payload)

    def begin(self) -> None:
        self.act("create")
        self.act("start")

    def players(self):
        return self.game._round["players"]

    def tick(self) -> None:
        self.now += 0.1
        self.game.step(self.game._round["id"], self.game._round["generation"])

    def holder(self, kind: str) -> str:
        return next(key for key, p in self.players().items() if kind in p["kinds"])

    def test_bots_fill_the_crew_and_give_way_to_people(self) -> None:
        self.begin()
        self.assertEqual(sorted(p["bot"] for p in self.players().values()), [False, True, True])
        self.act("join", "bo")
        self.act("join", "cy")
        self.assertFalse(any(p["bot"] for p in self.players().values()))
        self.act("leave", "bo")
        self.assertEqual(sum(p["bot"] for p in self.players().values()), 1)
        self.assertEqual(sorted(sum((p["kinds"] for p in self.players().values()), [])), sorted(R.KINDS))

    def test_the_round_ends_when_no_person_is_left(self) -> None:
        self.begin()
        self.service.offline("ada")
        self.assertEqual(self.game._round["status"], "finished")

    def test_bots_alone_do_not_keep_a_game_running(self) -> None:
        cleared = []
        self.game._playing = lambda client_id, title: cleared.append((client_id, title))
        self.begin()
        for _ in range(5):
            self.now += IDLE_SECONDS / 2
            self.act("alive")
            self.tick()
        self.assertEqual(self.game._round["status"], "running")
        self.now += IDLE_SECONDS + 1
        self.tick()
        self.assertEqual(self.game._round["status"], "finished")
        self.assertEqual(cleared[-1], ("ada", ""))
        self.assertIsNotNone(ColonyStore(self.folder).load("ada"))

    def test_a_paused_game_nobody_has_open_ends_too(self) -> None:
        self.begin()
        self.act("pause", paused=True)
        self.now += IDLE_SECONDS + 1
        self.tick()
        self.assertEqual(self.game._round["status"], "finished")

    def test_leaving_ends_the_round_although_bots_are_in(self) -> None:
        self.begin()
        self.act("leave")
        self.assertEqual(self.game._round["status"], "finished")

    def test_the_landing_zone_moves_and_parts_are_fetched_there(self) -> None:
        self.begin()
        self.act("plan", kind="habitat")
        x, z = R.plot_position(self.game._round["colony"]["buildings"][0]["plot"])
        self.assertEqual(self.act("depot", x=x, z=z)["message"], "party_colony_depot_blocked")
        self.assertTrue(self.act("depot", x=50, z=50)["ok"])
        kind = self.players()["ada"]["kinds"][0]
        self.assertEqual(self.act("take", kind=kind)["message"], "party_colony_depot_far")
        self.players()["ada"].update(x=51.0, y=1.0, z=50.0)
        self.assertTrue(self.act("take", kind=kind)["ok"])
        self.assertEqual(self.act("state")["board"]["depot"], [50.0, 50.0])

    def test_a_locked_building_needs_its_predecessors_and_research(self) -> None:
        self.begin()
        colony = self.game._round["colony"]
        colony["stock"].update(iron=10_000, wood=10_000)
        self.assertEqual(self.act("plan", kind="alloyworks")["message"], "party_colony_locked")
        for number, kind in ((101, "smelter"), (102, "lab")):
            colony["buildings"].append({"id": number, "kind": kind, "level": 1, "plot": number - 90,
                                        "damaged": False, "project": "", "parts": []})
        self.assertEqual(self.act("plan", kind="alloyworks")["message"], "party_colony_locked")
        colony["stock"]["research"] = 60
        self.assertTrue(self.act("plan", kind="alloyworks")["ok"])

    def test_the_building_view_names_every_condition_of_an_upgrade(self) -> None:
        self.begin()
        colony = self.game._round["colony"]
        colony["buildings"].append({"id": 5, "kind": "habitat", "level": 3, "plot": 2, "damaged": False,
                                    "project": "", "parts": R.blueprint("habitat", 1)})
        rows = {row[0]: row for row in self.act("inspect", building=5)["upgrade"]}
        self.assertEqual(rows["lab"], ["lab", 0, 1, False])
        self.assertIn("iron", rows)
        self.assertEqual(self.act("plan", building=5)["message"], "party_colony_locked")

    def test_the_ship_launches_when_built_and_fuelled(self) -> None:
        self.begin()
        colony = self.game._round["colony"]
        colony["buildings"].append({"id": 9, "kind": "shipyard", "level": len(R.SHIP_STAGES), "plot": 3,
                                    "damaged": False, "project": "", "parts": []})
        self.assertEqual(self.act("launch")["message"], "party_colony_ship_not_ready")
        colony["stock"]["fuel"] = R.SHIP_FUEL
        for _ in range(100):
            R.step_economy(colony, 1.0)
        self.assertTrue(self.act("launch")["ok"])
        self.assertTrue(colony["launched"])
        self.assertIn("colony.launch", [event for event, _data in self.service.game_bus.events])

    def test_the_others_learn_when_an_idle_person_is_dropped(self) -> None:
        for paused in (False, True):
            with self.subTest(paused=paused):
                self.game._round = None
                self.begin()
                self.act("join", "bo")
                if paused:
                    self.act("pause", paused=True)
                self.now += IDLE_SECONDS + 1
                self.act("alive")
                self.service.game_bus.events.clear()
                self.tick()
                self.assertNotIn("bo", self.players())
                told = [data for event, data in self.service.game_bus.events if event == "colony.round"]
                self.assertTrue(told)
                self.assertEqual(self.game._round["status"], "running")

    def test_a_full_colony_can_still_reach_both_goals(self) -> None:
        colony = R.new_colony(1)
        for number in range(R.MAX_BUILDINGS):
            colony["buildings"].append({"id": number + 1, "kind": "habitat", "level": 1, "plot": number,
                                        "damaged": False, "project": "", "parts": []})
        self.assertIsNone(R.next_plot(colony, "habitat"))
        for number, kind in enumerate(R.ESSENTIAL):
            plot = R.next_plot(colony, kind)
            self.assertIsNotNone(plot, kind)
            colony["buildings"].append({"id": 100 + number, "kind": kind, "level": 1, "plot": plot,
                                        "damaged": False, "project": "", "parts": []})
            self.assertIsNone(R.next_plot(colony, kind))

    def test_the_building_view_shows_what_really_happens(self) -> None:
        self.begin()
        colony = self.game._round["colony"]
        colony["buildings"].append({"id": 5, "kind": "smelter", "level": 1, "plot": 2, "damaged": False,
                                    "project": "", "parts": []})
        colony["stock"]["ore"] = 0.0
        self.game._round["report"] = R.step_economy(colony, 0.0)
        made = self.act("inspect", building=5)["production"]
        self.assertEqual(made["makes"]["iron"], 0.0)
        self.assertEqual(made["reasons"], ["missing:ore"])
        colony["stock"].update(ore=100.0, iron=10 ** 6)
        self.game._round["report"] = R.step_economy(colony, 0.0)
        self.assertEqual(self.act("inspect", building=5)["production"]["reasons"], ["full"])
        colony["buildings"][0]["project"] = "upgrade"
        self.assertEqual(self.act("inspect", building=5)["upgrade"], [])
        self.assertNotIn("works", self.act("state")["economy"])

    def test_a_part_needs_type_turn_support_and_reach(self) -> None:
        self.act("create")
        self.act("join", "bo")
        self.act("join", "cy")
        self.act("start")
        self.assertTrue(self.act("plan", kind="habitat")["ok"])
        building = self.game._round["colony"]["buildings"][0]
        roof = next(p for p in building["parts"] if p["kind"] == "roof")
        who = self.holder("roof")
        person = self.players()[who]
        self.assertEqual(self.act("take", who, kind="roof")["message"], "ok")

        def place(part, turn=None):
            return self.act("place", who, building=building["id"], part=part["id"],
                            turn=part["turn"] if turn is None else turn)["message"]

        self.assertEqual(place(roof), "party_colony_no_support")
        for part in building["parts"]:
            part["done"] = part["id"] < roof["id"]
        self.assertEqual(place(roof, (roof["turn"] + 1) % 4), "party_colony_wrong_turn")
        self.assertEqual(place(roof), "party_colony_slot_far")
        person["x"], person["y"], person["z"] = R.world_position(building["plot"], roof)
        self.assertEqual(place(roof), "ok")
        self.assertEqual(person["carry"], "")
        other = next(kind for kind in R.KINDS if kind not in person["kinds"])
        self.assertEqual(self.act("take", who, kind=other)["message"], "party_colony_not_your_part")

    def test_a_reported_position_cannot_jump(self) -> None:
        self.begin()
        self.act("input", x=0, y=1, z=0, seq=1)
        self.now += 0.1
        self.act("input", x=100, y=1, z=0, seq=2)
        self.assertLess(self.players()["ada"]["x"], 10)

    def test_pause_freezes_the_colony(self) -> None:
        self.begin()
        self.act("pause", paused=True)
        before = self.game._round["colony"]["time"]
        for _ in range(30):
            self.tick()
        self.assertEqual(self.game._round["colony"]["time"], before)

    def test_bots_build_their_share_and_the_colony_is_saved(self) -> None:
        self.begin()
        self.act("plan", kind="solar")
        building = self.game._round["colony"]["buildings"][0]
        mine = self.players()["ada"]["kinds"]
        for _ in range(3000):
            self.act("alive")
            self.tick()
            for part in building["parts"]:
                if part["kind"] in mine and R.placeable(building["parts"], part):
                    part["done"] = True
            if building["level"] or all(p["done"] for p in building["parts"]):
                break
        self.assertTrue(all(p["done"] for p in building["parts"]))
        self.act("stop")
        saved = ColonyStore(self.folder).load("ada")
        self.assertEqual(saved["buildings"][0]["kind"], "solar")

    def test_a_meteor_only_takes_parts_that_can_be_put_back(self) -> None:
        colony = R.new_colony(5)
        for number in range(1, 5):
            parts = R.blueprint("habitat", number)
            for part in parts:
                part["done"] = True
            colony["buildings"].append({"id": number, "kind": "habitat", "level": 1, "damaged": False,
                                        "project": "", "parts": parts, "plot": number})
        hit = R.meteor(colony, 0.0, random.Random(1))
        self.assertFalse(hit["held"])
        building = next(b for b in colony["buildings"] if b["id"] == hit["building"])
        missing = [p for p in building["parts"] if not p["done"]]
        self.assertTrue(missing)
        self.assertTrue(all(R.placeable(building["parts"], p) for p in missing))


class EventSizeTests(unittest.TestCase):
    def test_board_events_of_the_largest_colony_fit_the_event_limit(self) -> None:
        """Every plot used at the highest level: published through the real bus (it refuses big events)."""
        service = _Service()
        service.game_bus = PartyEventBus(64)
        engine = PartyColony(service, start_loop=lambda target: None, store=ColonyStore())
        client = _client("a")
        service.actions["colony.create"](client, {})
        colony = engine._round["colony"]
        for index in range(R.MOST_BUILDINGS):
            kind = R.BUILDING_KINDS[index % len(R.BUILDING_KINDS)]
            parts = R.blueprint(kind, index)
            for level in range(2, R.MAX_LEVEL + 1):
                parts = R.extension(parts, kind, level, index)
            colony["buildings"].append({"id": index + 1, "kind": kind, "level": R.MAX_LEVEL, "plot": index,
                                        "damaged": True, "project": "repair", "parts": parts})
            colony["tubes"].append([index + 1, index, 0.55])
        for name in colony["stock"]:
            colony["stock"][name] = 10 ** 8
        for number in range(1, R.MAX_PLAYERS):
            service.actions["colony.join"](_client(f"player-{number}-with-a-very-long-nickname"),
                                           {"round": engine._round["id"]})
        engine._round["report"] = R.step_economy(colony, 0.0)
        engine._publish_board()


if __name__ == "__main__":
    unittest.main()
