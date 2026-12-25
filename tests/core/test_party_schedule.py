"""Tests for the LAN party schedule (LLNG-425, LLNG-426, LLNG-427, LLNG-428)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from src.core.party.events import PartyEventBus
from src.core.party.hub import PartyHub
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.schedule import MAX_ENTRIES, PartySchedule, export_ics
from src.core.party.service import PartyService

ADMIN_ID = "AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA"
CLIENT_A = "BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB"
CLIENT_B = "CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC"
HOUR = 3600 * 1000
MIN = 60 * 1000
START = 1_800_000_000_000 - 1_800_000_000_000 % HOUR  # a whole hour
END = START + 12 * HOUR


def _admin() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class FakeTimer:
    def __init__(self, delay, callback):
        self.delay, self.callback, self.cancelled, self.started = delay, callback, False, False

    def start(self):
        self.started = True

    def cancel(self):
        self.cancelled = True

    def fire(self):
        if not self.cancelled:
            self.callback()


class ScheduleCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.registry = PartyClientRegistry(None, admin_identity=_admin)
        for client_id in (CLIENT_A, CLIENT_B):
            self.registry.issue(client_id)
        self.bus = PartyEventBus()
        self.service = PartyService(self.registry, self.bus, admin_identity=_admin)
        self.service.add_manager_source(lambda client_id: client_id == CLIENT_B)  # logged in with the admin password
        self.a, self.b = self.registry.get(CLIENT_A), self.registry.get(CLIENT_B)
        self.now = START / 1000
        self.timers: list[FakeTimer] = []
        self.ready = Mock(return_value={"ok": True, "message": "ok"})
        self.schedule = self._make()
        self.perform(_admin(), "schedule.settings", {"start_ms": START, "end_ms": END, "grid_minutes": 30})

    def _make(self, state_dir=None) -> PartySchedule:
        def timer_factory(delay, callback):
            timer = FakeTimer(delay, callback)
            self.timers.append(timer)
            return timer

        return PartySchedule(
            self.service, state_dir or Path(self.tmp.name), clock=lambda: self.now,
            timer_factory=timer_factory, ready_start=self.ready,
        )

    def perform(self, client, name, payload=None) -> dict:
        return self.service.perform(client, name, payload or {})

    def add(self, start=START + HOUR, end=START + 2 * HOUR, client=None, **extra) -> dict:
        body = {"kind": "game", "game_id": "openttd", "title": "OpenTTD", "start_ms": start, "end_ms": end, **extra}
        return self.perform(client or _admin(), "schedule.add", body)

    def state(self) -> dict:
        return self.perform(self.a, "schedule.state")

    def events(self, *prefixes: str) -> list[str]:
        return [event.type for event in self.bus.wait(0, 0) if event.type.startswith(prefixes or ("schedule.",))]


class RightsAndValidationTests(ScheduleCase):
    def test_everyone_reads_but_only_server_and_admin_login_edit(self) -> None:
        entry = self.add()["id"]
        self.assertEqual(self.add(client=self.a)["message"], "party_manager_required")
        self.assertEqual(
            self.perform(self.a, "schedule.update", {"id": entry, "title": "x"})["message"], "party_manager_required"
        )
        self.assertEqual(self.perform(self.a, "schedule.remove", {"id": entry})["message"], "party_manager_required")
        self.assertEqual(self.perform(self.a, "schedule.shift", {"from_ms": 0, "minutes": 5})["message"], "party_manager_required")
        self.assertEqual(
            self.perform(self.a, "schedule.settings", {"grid_minutes": 15})["message"], "party_manager_required"
        )
        self.assertEqual([item["id"] for item in self.state()["entries"]], [entry])
        self.assertFalse(self.state()["can_manage"])
        self.assertTrue(self.perform(self.b, "schedule.state")["can_manage"])
        self.assertTrue(self.add(client=self.b)["ok"])

    def test_times_snap_to_the_grid_and_stay_inside_the_plan(self) -> None:
        added = self.add(start=START + HOUR + 12 * MIN, end=START + 2 * HOUR + 20 * MIN)
        item = self.state()["entries"][0]
        self.assertEqual((item["start_ms"], item["end_ms"]), (START + HOUR, START + 2 * HOUR + 30 * MIN))
        self.assertEqual(self.add(start=START - HOUR, end=START + HOUR)["message"], "party_schedule_range")
        self.assertEqual(self.add(start=END - HOUR, end=END + HOUR)["message"], "party_schedule_range")
        # Both ends snap to the same slot: nothing left of the entry.
        self.assertEqual(self.add(start=START + HOUR, end=START + HOUR + 10 * MIN)["message"], "party_schedule_invalid")
        self.assertTrue(added["ok"])

    def test_bad_input_is_rejected(self) -> None:
        for extra in (
            {"kind": "party"}, {"game_id": "../x"}, {"game_id": 5}, {"game_id": "", "title": ""}, {"color": "red"}, {"tournament_id": "a b"},
            {"start_ms": "soon"}, {"start_ms": True}, {"note": 5},
        ):
            with self.subTest(extra=extra):
                self.assertEqual(self.add(**extra)["message"], "party_schedule_invalid")
        self.assertEqual(
            self.perform(_admin(), "schedule.add", {"kind": "break", "title": "  ", "start_ms": START, "end_ms": START + HOUR})["message"],
            "party_schedule_invalid",
        )
        self.assertEqual(self.perform(_admin(), "schedule.update", {"id": "nope"})["message"], "party_schedule_not_found")
        self.assertEqual(self.perform(_admin(), "schedule.remove", {"id": "nope"})["message"], "party_schedule_not_found")

    def test_entry_kinds_and_overlap(self) -> None:
        # Parallel games and entries without a game (break, meal) are fine.
        self.assertTrue(self.add()["ok"])
        self.assertTrue(self.add(game_id="teeworlds", title="Teeworlds")["ok"])
        pause = self.perform(
            _admin(), "schedule.add",
            {"kind": "break", "game_id": "openttd", "title": "Pause", "note": "Pizza\nkommt", "color": "#AABBCC",
             "start_ms": START + HOUR, "end_ms": START + 2 * HOUR},
        )
        self.assertTrue(pause["ok"])
        stored = next(item for item in self.state()["entries"] if item["id"] == pause["id"])
        self.assertEqual((stored["game_id"], stored["color"], stored["note"]), ("", "#aabbcc", "Pizza\nkommt"))
        self.assertEqual(len(self.state()["entries"]), 3)

    def test_a_game_entry_may_have_no_game_and_then_has_no_game_features(self) -> None:
        free = self.perform(
            _admin(), "schedule.add",
            {"kind": "game", "title": "Mystery round", "start_ms": START + HOUR, "end_ms": START + 2 * HOUR},
        )
        self.assertTrue(free["ok"])
        item = self.state()["entries"][0]
        self.assertEqual((item["kind"], item["game_id"], item["title"]), ("game", "", "Mystery round"))
        self.assertEqual(self.state()["install"], {})
        # Switching an entry between a game and no game, in both directions.
        self.assertTrue(self.perform(_admin(), "schedule.update", {"id": free["id"], "game_id": "openttd", "title": "OpenTTD"})["ok"])
        self.assertEqual(self.state()["entries"][0]["game_id"], "openttd")
        self.assertTrue(self.perform(_admin(), "schedule.update", {"id": free["id"], "game_id": ""})["ok"])
        self.assertEqual(self.state()["entries"][0]["game_id"], "")

    def test_entry_limit(self) -> None:
        for _ in range(MAX_ENTRIES):
            self.assertTrue(self.add()["ok"])
        self.assertEqual(self.add()["message"], "party_schedule_full")

    def test_update_moves_resizes_and_changes_kind(self) -> None:
        entry = self.add()["id"]
        self.assertTrue(self.perform(_admin(), "schedule.update", {"id": entry, "start_ms": START + 3 * HOUR, "end_ms": START + 5 * HOUR})["ok"])
        item = self.state()["entries"][0]
        self.assertEqual((item["start_ms"], item["end_ms"], item["title"]), (START + 3 * HOUR, START + 5 * HOUR, "OpenTTD"))
        self.perform(_admin(), "schedule.update", {"id": entry, "kind": "food", "title": "Pizza"})
        item = self.state()["entries"][0]
        self.assertEqual((item["kind"], item["game_id"], item["title"]), ("food", "", "Pizza"))
        self.assertEqual(
            self.perform(_admin(), "schedule.update", {"id": entry, "start_ms": END, "end_ms": END + HOUR})["message"],
            "party_schedule_range",
        )

    def test_saving_without_a_time_change_keeps_the_times(self) -> None:
        # The editor sends both times with every save; after a delay they are off the grid on purpose.
        self.perform(_admin(), "schedule.settings", {"grid_minutes": 60})
        entry = self.add(start=START + HOUR, end=START + 2 * HOUR)["id"]
        self.perform(_admin(), "schedule.shift", {"from_ms": START, "minutes": 15})
        shifted = self.state()["entries"][0]
        self.assertEqual(shifted["start_ms"], START + HOUR + 15 * MIN)
        saved = self.perform(
            _admin(), "schedule.update",
            {"id": entry, "note": "bring chairs", "start_ms": shifted["start_ms"], "end_ms": shifted["end_ms"]},
        )
        self.assertTrue(saved["ok"])
        item = self.state()["entries"][0]
        self.assertEqual((item["start_ms"], item["end_ms"], item["note"]), (shifted["start_ms"], shifted["end_ms"], "bring chairs"))
        # Only a time that really changed is snapped: the end moves, the start stays.
        self.perform(_admin(), "schedule.update", {"id": entry, "start_ms": shifted["start_ms"], "end_ms": shifted["end_ms"] + 20 * MIN})
        item = self.state()["entries"][0]
        self.assertEqual((item["start_ms"], item["end_ms"]), (shifted["start_ms"], START + 3 * HOUR))

    def test_changing_the_grid_moves_nothing_that_exists(self) -> None:
        entry = self.add(start=START + 30 * MIN, end=START + 90 * MIN)["id"]  # grid is 30 min here
        self.perform(_admin(), "schedule.settings", {"grid_minutes": 120})
        item = self.state()["entries"][0]
        self.assertEqual((item["start_ms"], item["end_ms"]), (START + 30 * MIN, START + 90 * MIN))
        self.perform(
            _admin(), "schedule.update",
            {"id": entry, "color": "#112233", "start_ms": item["start_ms"], "end_ms": item["end_ms"]},
        )
        item = self.state()["entries"][0]
        self.assertEqual((item["start_ms"], item["end_ms"], item["color"]), (START + 30 * MIN, START + 90 * MIN, "#112233"))

    def test_settings_validation(self) -> None:
        for bad in ({"grid_minutes": 45}, {"remind_minutes": 7}, {"auto_ready": "yes"}, {"end_ms": START}, {"start_ms": END}):
            with self.subTest(bad=bad):
                self.assertFalse(self.perform(_admin(), "schedule.settings", bad)["ok"])
        # The plan may not shrink below an entry.
        self.add(start=START + 10 * HOUR, end=START + 11 * HOUR)
        self.assertEqual(self.perform(_admin(), "schedule.settings", {"end_ms": START + 8 * HOUR})["message"], "party_schedule_range")
        self.assertEqual(
            self.perform(_admin(), "schedule.settings", {"end_ms": START + 8 * 24 * HOUR})["message"], "party_schedule_range"
        )
        self.assertTrue(self.perform(_admin(), "schedule.settings", {"grid_minutes": 120, "remind_minutes": 0})["ok"])
        self.assertEqual(self.state()["settings"]["grid_minutes"], 120)

    def test_plan_may_span_midnight_and_several_days(self) -> None:
        self.perform(_admin(), "schedule.settings", {"end_ms": START + 3 * 24 * HOUR})
        self.assertTrue(self.add(start=START + 23 * HOUR, end=START + 26 * HOUR)["ok"])
        self.assertTrue(self.add(start=START + 2 * 24 * HOUR, end=START + 2 * 24 * HOUR + HOUR)["ok"])


class PersistenceTests(ScheduleCase):
    def test_plan_survives_a_restart_and_damaged_entries_are_skipped(self) -> None:
        entry = self.add()["id"]
        reloaded = self._make()
        self.assertEqual([item["id"] for item in reloaded._state(_admin(), {})["entries"]], [entry])
        self.assertEqual(reloaded._state(_admin(), {})["settings"]["grid_minutes"], 30)
        path = Path(self.tmp.name) / "party-schedule.json"
        path.write_text(path.read_text(encoding="utf-8").replace('"kind": "game"', '"kind": "nope"'), encoding="utf-8")
        self.assertEqual(self._make()._state(_admin(), {})["entries"], [])
        path.write_text("not json", encoding="utf-8")
        self.assertEqual(self._make()._state(_admin(), {})["entries"], [])

    def test_changes_are_published(self) -> None:
        self.add()
        self.assertIn("schedule.changed", self.events())


class ShiftTests(ScheduleCase):
    def test_shift_moves_later_entries_and_grows_the_plan(self) -> None:
        early = self.add(start=START + HOUR, end=START + 2 * HOUR)["id"]
        late = self.add(start=START + 3 * HOUR, end=START + 4 * HOUR)["id"]
        result = self.perform(_admin(), "schedule.shift", {"from_ms": START + 2 * HOUR, "minutes": 15})
        self.assertEqual(result["moved"], 1)
        entries = {item["id"]: item for item in self.state()["entries"]}
        self.assertEqual(entries[early]["start_ms"], START + HOUR)
        self.assertEqual((entries[late]["start_ms"], entries[late]["end_ms"]), (START + 3 * HOUR + 15 * MIN, START + 4 * HOUR + 15 * MIN))
        self.perform(_admin(), "schedule.update", {"id": late, "start_ms": START + 11 * HOUR, "end_ms": END})
        self.perform(_admin(), "schedule.shift", {"from_ms": START + 11 * HOUR, "minutes": 30})
        self.assertEqual(self.state()["settings"]["end_ms"], END + 30 * MIN)

    def test_shift_backwards_and_bad_input(self) -> None:
        self.add(start=START, end=START + HOUR)
        self.assertEqual(self.perform(_admin(), "schedule.shift", {"from_ms": 0, "minutes": -15})["message"], "party_schedule_range")
        for bad in ({"from_ms": 0, "minutes": 0}, {"from_ms": 0, "minutes": 9999}, {"from_ms": "x", "minutes": 5}, {"minutes": 5}):
            with self.subTest(bad=bad):
                self.assertEqual(self.perform(_admin(), "schedule.shift", bad)["message"], "party_schedule_invalid")
        self.assertEqual(self.perform(_admin(), "schedule.shift", {"from_ms": END, "minutes": 5})["moved"], 0)


class TickerTests(ScheduleCase):
    def setUp(self) -> None:
        super().setUp()
        self.perform(_admin(), "schedule.settings", {"remind_minutes": 10})

    def test_nothing_is_announced_while_not_serving(self) -> None:
        self.add(start=START + HOUR, end=START + 2 * HOUR)
        self.assertEqual(self.timers, [])
        self.now = (START + HOUR) / 1000
        self.schedule._tick()
        self.assertEqual(self.events("schedule.reminder", "schedule.started"), [])

    def test_reminder_then_start_once_each(self) -> None:
        self.schedule.set_active(True)
        entry = self.add(start=START + HOUR, end=START + 2 * HOUR)["id"]
        timer = self.timers[-1]
        self.assertTrue(timer.started)
        self.assertEqual(timer.delay, 30.0)  # capped, wakes again before the reminder
        self.now = (START + HOUR - 10 * MIN) / 1000
        self.schedule._tick()
        self.assertEqual(self.events("schedule.reminder", "schedule.started"), ["schedule.reminder"])
        event = next(e for e in self.bus.wait(0, 0) if e.type == "schedule.reminder")
        self.assertEqual((event.data["entry"]["id"], event.data["minutes"]), (entry, 10))
        self.schedule._tick()
        self.assertEqual(self.events("schedule.reminder"), ["schedule.reminder"])
        self.now = (START + HOUR) / 1000
        self.schedule._tick()
        self.schedule._tick()
        self.assertEqual(self.events("schedule.reminder", "schedule.started"), ["schedule.reminder", "schedule.started"])
        self.ready.assert_not_called()  # auto ready check is off by default

    def test_announcements_are_not_repeated_after_a_restart_or_made_up_late(self) -> None:
        self.schedule.set_active(True)
        self.add(start=START + HOUR, end=START + 2 * HOUR)
        self.now = (START + HOUR) / 1000
        self.schedule._tick()
        self.schedule.close()
        before = len(self.events("schedule.started"))
        again = self._make()
        again.set_active(True)
        again._tick()
        self.assertEqual(len(self.events("schedule.started")), before)
        # A start long missed while the server was down is marked done silently.
        self.schedule.set_active(False)
        self.now = (START + 5 * HOUR) / 1000
        late = self.perform(_admin(), "schedule.add", {"kind": "break", "title": "Pause", "start_ms": START + 3 * HOUR, "end_ms": START + 4 * HOUR})
        self.assertTrue(late["ok"])
        third = self._make()
        third.set_active(True)
        third._tick()
        self.assertEqual(len(self.events("schedule.started")), before)

    def test_auto_ready_check_starts_for_games_only(self) -> None:
        self.schedule.set_active(True)
        self.perform(_admin(), "schedule.settings", {"auto_ready": True})
        self.add(start=START + HOUR, end=START + 2 * HOUR)
        self.perform(
            _admin(), "schedule.add",
            {"kind": "food", "title": "Pizza", "start_ms": START + HOUR, "end_ms": START + 2 * HOUR},
        )
        self.now = (START + HOUR) / 1000
        self.schedule._tick()
        self.ready.assert_called_once_with({"game_id": "openttd", "title": "OpenTTD"})
        self.assertEqual(self.events("schedule.started"), ["schedule.started", "schedule.started"])

    def test_auto_ready_check_needs_a_game(self) -> None:
        self.schedule.set_active(True)
        self.perform(_admin(), "schedule.settings", {"auto_ready": True})
        self.perform(
            _admin(), "schedule.add",
            {"kind": "game", "title": "Mystery round", "start_ms": START + HOUR, "end_ms": START + 2 * HOUR},
        )
        self.now = (START + HOUR) / 1000
        self.schedule._tick()
        self.ready.assert_not_called()
        self.assertEqual(self.events("schedule.started"), ["schedule.started"])

    def test_auto_ready_survives_an_open_check_and_errors(self) -> None:
        self.schedule.set_active(True)
        self.perform(_admin(), "schedule.settings", {"auto_ready": True})
        self.add(start=START + HOUR, end=START + 2 * HOUR)
        self.add(start=START + HOUR, end=START + 2 * HOUR, game_id="quake", title="Quake")
        self.ready.side_effect = [{"ok": False, "message": "party_ready_active"}, RuntimeError("boom")]
        self.now = (START + HOUR) / 1000
        with self.assertLogs("src.core.party.schedule", "WARNING") as logs:
            self.schedule._tick()
        self.assertEqual(self.ready.call_count, 2)
        self.assertEqual(len(logs.records), 1)  # the open-check answer is expected, the crash is logged

    def test_moving_an_entry_announces_it_again(self) -> None:
        self.schedule.set_active(True)
        entry = self.add(start=START + HOUR, end=START + 2 * HOUR)["id"]
        self.now = (START + HOUR) / 1000
        self.schedule._tick()
        self.perform(_admin(), "schedule.update", {"id": entry, "start_ms": START + 3 * HOUR, "end_ms": START + 4 * HOUR})
        self.now = (START + 3 * HOUR) / 1000
        self.schedule._tick()
        self.assertEqual(self.events("schedule.started"), ["schedule.started", "schedule.started"])

    def test_shift_announces_the_new_times(self) -> None:
        self.schedule.set_active(True)
        self.add(start=START + HOUR, end=START + 2 * HOUR)
        self.now = (START + HOUR - 10 * MIN) / 1000
        self.schedule._tick()
        self.perform(_admin(), "schedule.shift", {"from_ms": START, "minutes": 30})
        self.now = (START + HOUR + 20 * MIN) / 1000
        self.schedule._tick()
        self.assertEqual(self.events("schedule.reminder"), ["schedule.reminder", "schedule.reminder"])

    def test_deactivating_stops_the_timer(self) -> None:
        self.schedule.set_active(True)
        self.add()
        timer = self.timers[-1]
        self.schedule.set_active(False)
        self.assertTrue(timer.cancelled)


class InstallReportTests(ScheduleCase):
    def test_reports_are_counted_per_planned_game_and_dropped_when_offline(self) -> None:
        self.add()
        self.add(game_id="teeworlds", title="Teeworlds")
        report = lambda client, states: self.perform(client, "schedule.install_report", {"states": states})  # noqa: E731
        self.assertTrue(report(self.a, {"openttd": "installed", "teeworlds": "missing"})["ok"])
        self.assertTrue(report(self.b, {"openttd": "update", "other": "installed"})["ok"])
        install = self.state()["install"]
        self.assertEqual(install["openttd"], {"installed": 1, "total": 2})
        self.assertEqual(install["teeworlds"], {"installed": 0, "total": 1})
        self.assertNotIn("other", install)
        for bad in ({"openttd": "great"}, {"../x": "installed"}, "x", {str(i): "installed" for i in range(101)}):
            with self.subTest(bad=bad):
                self.assertEqual(report(self.a, bad)["message"], "party_action_invalid")
        self.schedule._offline(CLIENT_A)
        self.assertEqual(self.state()["install"]["openttd"]["total"], 1)


class StateTests(ScheduleCase):
    def test_state_names_current_and_next_entries(self) -> None:
        first = self.add(start=START + HOUR, end=START + 3 * HOUR)["id"]
        second = self.add(start=START + 4 * HOUR, end=START + 5 * HOUR)["id"]
        state = self.state()
        self.assertEqual((state["current"], state["next"]), ([], first))
        self.now = (START + 2 * HOUR) / 1000
        state = self.state()
        self.assertEqual((state["current"], state["next"], state["now_ms"]), ([first], second, START + 2 * HOUR))
        self.now = (START + 6 * HOUR) / 1000
        self.assertEqual((self.state()["current"], self.state()["next"]), ([], ""))


class IcsTests(unittest.TestCase):
    def test_export_is_valid_utc_calendar_with_escaping_and_folding(self) -> None:
        entries = [
            {"id": "0123456789abcdef", "title": "Tag; eins, \\ Ä", "note": "a\nb", "start_ms": 0, "end_ms": 3600 * 1000},
            {"id": "fedcba9876543210", "title": "ü" * 80, "note": "", "start_ms": 86_400_000, "end_ms": 90_000_000},
        ]
        text = export_ics(entries, stamp_ms=1_000_000)
        self.assertTrue(text.startswith("BEGIN:VCALENDAR\r\n") and text.endswith("END:VCALENDAR\r\n"))
        self.assertIn("DTSTART:19700101T000000Z\r\n", text)
        self.assertIn("DTEND:19700101T010000Z\r\n", text)
        self.assertIn("DTSTAMP:19700101T001640Z\r\n", text)
        self.assertIn("SUMMARY:Tag\\; eins\\, \\\\ Ä\r\n", text)
        self.assertIn("DESCRIPTION:a\\nb\r\n", text)
        for line in text.split("\r\n"):
            self.assertLessEqual(len(line.encode("utf-8")), 75)
        # Unfolding gives back the full title, and no character was cut in half.
        unfolded = text.replace("\r\n ", "")
        self.assertIn("SUMMARY:" + "ü" * 80 + "\r\n", unfolded)
        self.assertEqual(text.count("BEGIN:VEVENT"), 2)


class HubScheduleTests(unittest.TestCase):
    def test_hub_serves_the_plan_and_reports_install_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hub = PartyHub(
                Path(tmp), device_id=lambda: ADMIN_ID, nickname=lambda: "Host", host="127.0.0.1", port=0,
                game_install_state=lambda game_id: "installed" if game_id == "openttd" else "missing",
            )
            self.addCleanup(hub.close)
            hub.refresh("server")
            self.assertTrue(hub.schedule._active)
            start = hub.action({"type": "schedule.state"})["settings"]["start_ms"]
            added = hub.action({
                "type": "schedule.add",
                "payload": {"kind": "game", "game_id": "openttd", "title": "OpenTTD", "start_ms": start, "end_ms": start + HOUR},
            })
            self.assertTrue(added["ok"])
            result = hub.action({"type": "local.schedule_install", "payload": {"game_ids": ["openttd", "quake"]}})
            self.assertEqual(result["states"], {"openttd": "installed", "quake": "missing"})
            self.assertEqual(hub.action({"type": "schedule.state"})["install"]["openttd"], {"installed": 1, "total": 1})
            self.assertEqual(
                hub.action({"type": "local.schedule_install", "payload": {"game_ids": "x"}})["message"], "party_action_invalid"
            )
            hub.refresh("client")
            self.assertFalse(hub.schedule._active)
            hub.relay.post_action = Mock(return_value={"ok": True})
            hub.action({"type": "local.schedule_install", "payload": {"game_ids": ["quake"]}})
            hub.relay.post_action.assert_called_with("schedule.install_report", {"states": {"quake": "missing"}})


if __name__ == "__main__":
    unittest.main()


class MinigameEntryTests(ScheduleCase):
    """A planned minigame is kept apart from the library games (LLNG-613)."""

    def entry(self) -> dict:
        return self.state()["entries"][0]

    def test_minigame_entry_survives_a_restart_and_a_move(self) -> None:
        added = self.add(kind="game", game_id="", title="Skat", minigame="cards:skat")
        self.assertTrue(added["ok"], added)
        self.perform(_admin(), "schedule.update", {"id": added["id"], "start_ms": START + 3 * HOUR, "end_ms": START + 4 * HOUR})
        self.assertEqual(("cards:skat", ""), (self.entry()["minigame"], self.entry()["game_id"]))
        self.schedule = self._make()
        self.assertEqual("cards:skat", self.entry()["minigame"])

    def test_a_library_game_or_another_kind_drops_the_minigame(self) -> None:
        added = self.add(kind="game", game_id="", title="Round", minigame="glowtrail")

        def update(**fields):
            return self.perform(_admin(), "schedule.update", {"id": added["id"], **fields})

        update(game_id="openttd")
        self.assertEqual(("", "openttd"), (self.entry()["minigame"], self.entry()["game_id"]))
        update(game_id="", minigame="glowtrail")
        self.assertEqual("glowtrail", self.entry()["minigame"])
        update(kind="break")
        self.assertEqual("", self.entry()["minigame"])

    def test_the_shape_of_the_key_is_checked(self) -> None:
        for bad in ("Glow Trail", "../x", "a:b:c", 5):
            self.assertFalse(self.add(kind="game", game_id="", title="Round", minigame=bad)["ok"], bad)
