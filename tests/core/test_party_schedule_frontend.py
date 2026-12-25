"""Frontend checks for the LAN party schedule (LLNG-425, LLNG-426, LLNG-428).

The calendar maths sit between two markers in ``app.js`` and run here under Node without a DOM.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

APP_JS = Path("src/frontend/app/app.js")
INDEX_HTML = Path("src/frontend/app/index.html")
LOCALES = Path("src/frontend/app/locales")


def _maths() -> str:
    source = APP_JS.read_text(encoding="utf-8")
    start = source.index("// schedule-maths-begin")
    return source[start : source.index("// schedule-maths-end", start)]


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class ScheduleMathsTests(unittest.TestCase):
    def _run(self, body: str) -> None:
        script = (
            "const assert = require('node:assert/strict');\n" + _maths()
            + "\n(() => {\n" + body + "\n})();"
        )
        result = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_snap_follows_the_plan_start_and_rounds_to_the_nearest_step(self) -> None:
        self._run(r'''
const MIN = 60000;
const settings = {start_ms: 10 * MIN, end_ms: 1000 * MIN, grid_minutes: 30};
assert.equal(scheduleSnap(10 * MIN, settings), 10 * MIN);
assert.equal(scheduleSnap(24 * MIN, settings), 10 * MIN);      // closer to the first slot
assert.equal(scheduleSnap(25 * MIN, settings), 40 * MIN);      // half a step rounds up
assert.equal(scheduleSnap(70 * MIN, settings), 70 * MIN);
assert.equal(scheduleSnap(-5 * MIN, settings), 10 * MIN);
''')

    def test_days_split_the_plan_at_local_midnight_and_segments_follow(self) -> None:
        self._run(r'''
const HOUR = 3600000;
const start = new Date(2026, 11, 15, 22).getTime();
const end = new Date(2026, 11, 17, 2).getTime();
const settings = {start_ms: start, end_ms: end, grid_minutes: 60};
const days = scheduleDays(settings);
assert.equal(days.length, 3);
assert.equal(days[0].from, start);
assert.equal(days[0].to, new Date(2026, 11, 16).getTime());
assert.equal(days[1].to, new Date(2026, 11, 17).getTime());
assert.equal(days[2].to, end);
const entry = {id: "a", start_ms: new Date(2026, 11, 15, 23).getTime(), end_ms: new Date(2026, 11, 16, 1).getTime()};
const segments = scheduleSegments(entry, days);
assert.deepEqual(segments.map((s) => s.day), [0, 1]);
assert.equal(segments[0].to, days[0].to);
assert.equal(segments[1].from, days[1].from);
assert.deepEqual(scheduleSegments({id: "b", start_ms: days[2].from, end_ms: days[2].from + HOUR}, days).map((s) => s.day), [2]);
// An entry that ends exactly at midnight does not leak into the next day.
assert.deepEqual(scheduleSegments({id: "c", start_ms: days[0].from, end_ms: days[0].to}, days).map((s) => s.day), [0]);
''')

    def test_overlapping_entries_share_the_width_and_later_ones_use_all_of_it(self) -> None:
        self._run(r'''
const H = 3600000;
const lanes = scheduleLanes([
  {id: "a", start_ms: 0, end_ms: 2 * H},
  {id: "b", start_ms: H, end_ms: 3 * H},
  {id: "c", start_ms: 2 * H, end_ms: 4 * H},   // fits the lane "a" left free
  {id: "d", start_ms: 5 * H, end_ms: 6 * H},   // alone
]);
assert.deepEqual(lanes.get("a"), {lane: 0, lanes: 2});
assert.deepEqual(lanes.get("b"), {lane: 1, lanes: 2});
assert.deepEqual(lanes.get("c"), {lane: 0, lanes: 2});
assert.deepEqual(lanes.get("d"), {lane: 0, lanes: 1});
assert.equal(scheduleLanes([]).size, 0);
''')

    def test_move_and_resize_snap_clamp_and_keep_a_minimum_length(self) -> None:
        self._run(r'''
const MIN = 60000;
const settings = {start_ms: 0, end_ms: 600 * MIN, grid_minutes: 30};
const entry = {id: "a", start_ms: 60 * MIN, end_ms: 150 * MIN};
assert.deepEqual(scheduleMoved(entry, 40 * MIN, settings), {start_ms: 90 * MIN, end_ms: 180 * MIN});
assert.deepEqual(scheduleMoved(entry, -500 * MIN, settings), {start_ms: 0, end_ms: 90 * MIN});
assert.deepEqual(scheduleMoved(entry, 9999 * MIN, settings), {start_ms: 510 * MIN, end_ms: 600 * MIN});
assert.deepEqual(scheduleResized(entry, 200 * MIN, settings), {start_ms: 60 * MIN, end_ms: 210 * MIN});
assert.deepEqual(scheduleResized(entry, 0, settings), {start_ms: 60 * MIN, end_ms: 90 * MIN});
assert.deepEqual(scheduleResized(entry, 9999 * MIN, settings), {start_ms: 60 * MIN, end_ms: 600 * MIN});
''')

    def test_marks_name_the_running_and_the_soon_starting_games_only(self) -> None:
        self._run(r'''
const MIN = 60000;
const now = 1000 * MIN;
const marks = scheduleMarks([
  {id: "1", kind: "game", game_id: "openttd", start_ms: now - 10 * MIN, end_ms: now + 50 * MIN},
  {id: "2", kind: "game", game_id: "quake", start_ms: now + 20 * MIN, end_ms: now + 80 * MIN},
  {id: "3", kind: "game", game_id: "doom", start_ms: now + 31 * MIN, end_ms: now + 90 * MIN},
  {id: "4", kind: "break", game_id: "", start_ms: now - MIN, end_ms: now + MIN},
  {id: "5", kind: "game", game_id: "old", start_ms: now - 90 * MIN, end_ms: now},
  // The same game later again: running wins over "soon".
  {id: "6", kind: "game", game_id: "openttd", start_ms: now + 55 * MIN, end_ms: now + 60 * MIN},
  {id: "7", kind: "game", game_id: "tw", start_ms: now + 10 * MIN, end_ms: now + 20 * MIN},
  {id: "8", kind: "game", game_id: "tw", start_ms: now - 5 * MIN, end_ms: now + 5 * MIN},
], now);
assert.deepEqual([...marks].sort(), [["openttd", "now"], ["quake", "soon"], ["tw", "now"]]);
''')

    def test_input_values_round_trip_in_local_time(self) -> None:
        self._run(r'''
const ms = new Date(2026, 11, 15, 9, 5).getTime();
assert.equal(scheduleInputValue(ms), "2026-12-15T09:05");
assert.equal(scheduleInputMs("2026-12-15T09:05"), ms);
assert.equal(scheduleInputMs(""), null);
assert.equal(scheduleInputMs("nonsense"), null);
''')


class ScheduleStaticTests(unittest.TestCase):
    def test_markup_and_wiring_are_present(self) -> None:
        html = INDEX_HTML.read_text(encoding="utf-8")
        app_js = APP_JS.read_text(encoding="utf-8")
        for element in ("tab-schedule-btn", "tab-schedule-badge", "schedule-panel", "schedule-calendar", "schedule-editor",
                        "schedule-now", "schedule-manage", "schedule-export", "schedule-print-btn", "schedule-print"):
            self.assertIn(f'id="{element}"', html)
        # The calendar is edited with Pointer Events; everything else the plan needs goes through party actions.
        for needle in ('"schedule.state"', '"schedule.update"', '"schedule.add"', '"schedule.remove"', '"schedule.shift"',
                       '"schedule.settings"', '"local.schedule_install"', 'onPartyEvent("schedule.reminder"',
                       'onPartyEvent("schedule.started"', "bindScheduleEvents();", "applyScheduleText();",
                       'normalized === "schedule"', "scheduleGameMark(item.id),"):
            self.assertIn(needle, app_js)
        self.assertIn("/party/schedule.ics", html)
        # LLNG-433: export and print belong to the admin tools and are hidden for everyone else.
        share = html.split('id="schedule-share"', 1)[1].split("</div>", 1)[0]
        self.assertIn("hidden", html.split('id="schedule-share"', 1)[1].split(">", 1)[0])
        self.assertIn('id="schedule-export"', share)
        self.assertIn('id="schedule-print-btn"', share)
        self.assertIn('scheduleNode("schedule-share").hidden = !manage;', app_js)

    def test_every_schedule_text_exists_in_both_languages(self) -> None:
        app_js = APP_JS.read_text(encoding="utf-8")
        en = json.loads((LOCALES / "en" / "ui.json").read_text(encoding="utf-8"))
        de = json.loads((LOCALES / "de" / "ui.json").read_text(encoding="utf-8"))
        used = set(re.findall(r'"((?:ui\.schedule_|game\.schedule_)[a-z0-9_]+)"', app_js))
        # Keys built from a kind, a color or a grid size.
        used |= {f"ui.schedule_kind_{kind}" for kind in ("game", "break", "food", "ceremony", "other")}
        used |= {f"ui.schedule_color_{name}" for name in ("default", "red", "orange", "green", "blue", "purple", "pink")}
        used |= {f"ui.schedule_grid_{minutes}" for minutes in (120, 60, 30, 15)}
        for key in sorted(used):
            with self.subTest(key=key):
                self.assertIn(key, en)
                self.assertIn(key, de)
        # Every backend message key the schedule can answer with has a text.
        backend = Path("src/core/party/schedule.py").read_text(encoding="utf-8")
        for message in sorted(set(re.findall(r'"(party_schedule_[a-z_]+)"', backend))):
            with self.subTest(message=message):
                self.assertIn(f"status.error_{message}", en)
                self.assertIn(f"status.error_{message}", de)
        self.assertEqual({k for k in en if "schedule" in k}, {k for k in de if "schedule" in k})


if __name__ == "__main__":
    unittest.main()


class MinigameChoiceTests(unittest.TestCase):
    """The plannable minigames match what the app and the server call them (LLNG-613)."""

    def test_keys_are_tabs_and_names_are_the_ones_results_arrive_with(self) -> None:
        import re
        from src.core.party import arcfall, glowtrail, pulseball, rowstorm, skidfire

        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        block = source[source.index("const MINIGAME_CHOICES = ["):]
        choices = dict(re.findall(r'\["([a-z:]+)", "([^"]+)"\]', block[: block.index("];")]))
        html = Path("src/frontend/app/index.html").read_text(encoding="utf-8")
        tabs = set(re.findall(r'data-minigame="([a-z]+)"', html))
        self.assertEqual(tabs, {key.split(":")[0] for key in choices})
        # A tournament stores the name; record_game_win compares it with the game's TITLE.
        for module in (rowstorm, glowtrail, pulseball, skidfire, arcfall):
            self.assertEqual(module.TITLE, choices[module.__name__.rsplit(".", 1)[1]])
