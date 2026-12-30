"""The game controller in the minigames (LLNG-522), run under Node."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
APP = REPO / "src" / "frontend" / "app"
GAMEPAD_JS = APP / "minigames" / "gamepad.js"
ACTION_GAMES = ("rowstorm", "glowtrail", "pulseball", "skidfire", "arcfall", "bulwark", "swarmwatch", "colony", "turfline")


def _node(script: str):
    result = subprocess.run(["node", "-"], input=script, check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class GamepadMappingTests(unittest.TestCase):
    def test_stick_dpad_and_buttons_become_the_keys_of_the_game(self) -> None:
        out = _node(
            f"""
const g = require({json.dumps(str(GAMEPAD_JS))});
const none = Array(16).fill(false);
const press = (...i) => none.map((_, n) => i.includes(n));
const keys = (p, axes, pressed) => [...g.intents(g.PROFILES[p], axes, pressed).keys].sort();
console.log(JSON.stringify([
  keys("pulseball", [-0.9, 0, 0, 0], none),
  keys("pulseball", [0, 0.2, 0, 0], none),
  keys("rowstorm", [0, 0, 0, 0], press(15, 3)),
  keys("glowtrail", [0, 0.9, 0, 0], none),
  keys("arcfall", [0, 0, 0, 0], press(0, 6)),
  g.intents(g.PROFILES.arcfall, [0, 0, 0, 0], press(6)).shift,
  keys("skidfire", [0.1, -0.8, 0, 0], press(9)),
]));
"""
        )
        self.assertEqual(out[0], ["ArrowLeft"])
        self.assertEqual(out[1], [])  # inside the dead zone
        self.assertEqual(out[2], [" ", "ArrowRight"])
        self.assertEqual(out[3], ["ArrowDown"])  # for steering by the map
        self.assertEqual(out[4], [" "])
        self.assertTrue(out[5])
        self.assertEqual(out[6], ["ArrowUp", "p"])

    def test_the_right_stick_aims_and_the_trigger_fires_only_in_shooters(self) -> None:
        out = _node(
            f"""
const g = require({json.dumps(str(GAMEPAD_JS))});
const none = Array(16).fill(false);
const trigger = none.map((_, n) => n === 7);
const shooter = g.intents(g.PROFILES.swarmwatch, [0, 0, 0.8, -0.6], trigger);
const driver = g.intents(g.PROFILES.skidfire, [0, 0, 0.8, -0.6], trigger);
const idle = g.intents(g.PROFILES.bulwark, [0, 0, 0.1, 0.1], none);
console.log(JSON.stringify([shooter.aim, shooter.fire, driver.aim, driver.fire, idle.aim]));
"""
        )
        self.assertEqual(out, [[0.8, -0.6], True, None, False, None])

    def test_only_what_changed_is_pressed_or_lifted(self) -> None:
        out = _node(
            f"""
const g = require({json.dumps(str(GAMEPAD_JS))});
console.log(JSON.stringify(g.diff(new Set(["ArrowLeft", " "]), new Set([" ", "ArrowUp"]))));
"""
        )
        self.assertEqual(out, {"down": ["ArrowUp"], "up": ["ArrowLeft"]})

    def test_every_key_of_a_profile_is_one_the_game_listens_to(self) -> None:
        # The games read event.key in lower case; a typo here would silently do nothing.
        known = {
            "rowstorm": {"arrowleft", "arrowright", "arrowup", "arrowdown", "z", "c", " ", "p"},
            "glowtrail": {"arrowleft", "arrowright", "arrowup", "arrowdown", " ", "v", "f", "p"},
            "pulseball": {"arrowleft", "arrowright", "arrowup", " ", "p"},
            "skidfire": {"arrowleft", "arrowright", "arrowup", "arrowdown", " ", "q", "e", "v", "p"},
            "arcfall": {"arrowleft", "arrowright", "arrowup", "arrowdown", " ", "1", "2", "3", "4", "5", "p"},
            "turfline": {"arrowleft", "arrowright", "arrowup", "arrowdown", "p"},
            "swarmwatch": {"arrowleft", "arrowright", "arrowup", "arrowdown", " ", "1", "2", "3", "p"},
            "colony": {"w", "a", "s", "d", " ", "shift", "e", "r", "x", "1", "2", "arrowleft", "arrowright", "p"},
            "bulwark": {"arrowleft", "arrowright", "arrowup", "arrowdown", " ", "q", "v", "r", "7", "tool", "p"},
        }
        profiles = _node(f"console.log(JSON.stringify(require({json.dumps(str(GAMEPAD_JS))}).PROFILES));")
        self.assertEqual(set(profiles), set(known))
        for name, profile in profiles.items():
            keys = {key.lower() for key in profile["buttons"].values()} | {
                profile.get("moveKeys", {"left": "arrowleft", "right": "arrowright", "up": "arrowup", "down": "arrowdown"})[d] for d in profile["move"]
            }
            self.assertLessEqual(keys, known[name], name)

    def test_every_action_game_reports_when_a_round_runs_and_the_menu_steps_aside(self) -> None:
        for name in ACTION_GAMES:
            source = (APP / "minigames" / f"{name}-ui.js").read_text(encoding="utf-8")
            self.assertIn("ctx.registerPlaying?.(", source, name)
            # What it registers must exist in that game: an unknown name stops bind() and the game tabs stop working.
            argument = re.search(r"ctx\.registerPlaying\?\.\((\w+)\)", source)
            if argument:
                self.assertRegex(source, rf"(const|function) {argument.group(1)}\b", name)
        self.assertIn("/app/minigames/gamepad.js", (APP / "index.html").read_text(encoding="utf-8"))
        self.assertIn("LLNGGamepadBridge?.claims()", (APP / "fx" / "fx-ui.js").read_text(encoding="utf-8"))
        self.assertIn("registerPlaying:", (APP / "app.js").read_text(encoding="utf-8"))
