"""Pause, stop, reset and sound for every minigame (LLNG-387)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from src.core.party import gameflow

MINIGAMES = Path("src/frontend/app/minigames")
INDEX = Path("src/frontend/app/index.html")
GAMES = ("rowstorm", "glowtrail", "pulseball", "cards")
UI_FILES = {"rowstorm": "rowstorm-ui.js", "glowtrail": "glowtrail-ui.js", "pulseball": "pulseball-ui.js", "cards": "cards-ui.js",
            "skidfire": "skidfire-ui.js", "arcfall": "arcfall-ui.js",
            "bulwark": "bulwark-ui.js", "swarmwatch": "swarmwatch-ui.js", "colony": "colony-ui.js", "turfline": "turfline-ui.js"}
BACKENDS = {"rowstorm": "rowstorm.py", "glowtrail": "glowtrail.py", "pulseball": "pulseball.py", "cards": "cards.py",
            "skidfire": "skidfire.py", "arcfall": "arcfall.py", "turfline": "turfline.py",
            "bulwark": "bulwark.py", "swarmwatch": "swarmwatch.py", "colony": "colony.py"}


class GameflowTests(unittest.TestCase):
    def test_pause_resume_shifts_timestamps_and_holds_a_moment(self) -> None:
        game = {"start_at": 10.0, "phase_until": 12.0, **gameflow.fresh()}
        self.assertFalse(gameflow.frozen(game, 5.0))
        self.assertTrue(gameflow.set_paused(game, True, 5.0, "Ada"))
        self.assertFalse(gameflow.set_paused(game, True, 6.0, "Bob"), "already paused")
        self.assertTrue(gameflow.frozen(game, 100.0))
        self.assertEqual(gameflow.view(game, 7.0), {"paused": True, "paused_by": "Ada", "resume_ms": 0, "stopped": False})
        self.assertTrue(gameflow.set_paused(game, False, 9.0, shift=("start_at", "phase_until")))
        held = 9.0 + gameflow.RESUME_SECONDS - 5.0
        self.assertEqual((game["start_at"], game["phase_until"]), (10.0 + held, 12.0 + held))
        self.assertTrue(gameflow.frozen(game, 9.0 + gameflow.RESUME_SECONDS - 0.01))
        self.assertFalse(gameflow.frozen(game, 9.0 + gameflow.RESUME_SECONDS))
        self.assertEqual(gameflow.view(game, 10.0)["resume_ms"], 500)
        self.assertFalse(gameflow.set_paused(game, False, 11.0), "already running")

    def test_turn_based_resume_has_no_delay_and_clear_marks_a_stop(self) -> None:
        game = gameflow.fresh()
        gameflow.set_paused(game, True, 1.0, "Ada")
        gameflow.set_paused(game, False, 2.0, resume_delay=0.0)
        self.assertFalse(gameflow.frozen(game, 2.0))
        gameflow.set_paused(game, True, 3.0)
        gameflow.clear(game, stopped=True)
        self.assertEqual(gameflow.view(game, 3.0), {"paused": False, "paused_by": "", "resume_ms": 0, "stopped": True})

    def test_every_game_registers_pause_stop_and_reset(self) -> None:
        for game, name in BACKENDS.items():
            source = (Path("src/core/party") / name).read_text(encoding="utf-8")
            for action in ("pause", "stop", "reset"):
                self.assertRegex(source, rf'"{game}\.{action}"', f"{game}.{action}")
            self.assertIn("gameflow.view(", source, game)


SCRIPT = r"""
const assert = require("assert");
const store = {};
global.window = { localStorage: { getItem: (key) => (key in store ? store[key] : null), setItem: (key, value) => { store[key] = String(value); } } };
const S = require(process.argv[1]);
const C = require(process.argv[2]);
const t = (_key, fallback) => fallback;

// Sound: on by default, one switch, remembered, and silent without an AudioContext.
assert.strictEqual(S.enabled(), true);
const heard = [];
S.onChange((on) => heard.push(on));
assert.strictEqual(S.toggle(), false);
assert.strictEqual(store[S.STORAGE_KEY], "0");
assert.strictEqual(S.play("hit"), false, "off: nothing plays");
S.setEnabled(true);
assert.deepStrictEqual(heard, [false, true]);
assert.strictEqual(S.play("hit"), false, "no AudioContext in Node");
assert.strictEqual(S.play("nope"), false);
for (const [name, notes] of Object.entries(S.CUES)) {
  assert.ok(notes.length > 0, name);
  for (const [start, length, from, to, wave, volume] of notes) {
    assert.ok(start >= 0 && length > 0 && length < 1 && from > 0 && to > 0, name);
    assert.ok(["sine", "square", "triangle", "sawtooth"].includes(wave), name);
    assert.ok(volume > 0 && volume <= 0.25, `${name} stays quiet`);
  }
}

// A fake AudioContext: every note gets an oscillator, and a repeat within 40 ms is dropped.
let oscillators = 0;
const param = () => ({ setValueAtTime() {}, exponentialRampToValueAtTime() {} });
window.AudioContext = function AudioContext() {
  this.currentTime = 1; this.state = "running"; this.destination = {};
  this.createOscillator = () => { oscillators += 1; return { frequency: param(), connect: (gain) => gain, start() {}, stop() {} }; };
  this.createGain = () => ({ gain: param(), connect: () => ({}) });
};
assert.strictEqual(S.play("line"), true);
assert.strictEqual(oscillators, S.CUES.line.length);
assert.strictEqual(S.play("line"), false, "same moment, same cue: once");
S.setEnabled(false);
assert.strictEqual(S.play("win"), false);
S.setEnabled(true);

// Status words and cues for the shared pause fields.
assert.strictEqual(C.flowText(t, null), "");
assert.strictEqual(C.flowText(t, { paused: true, paused_by: "Ada" }), "Paused by Ada.");
assert.strictEqual(C.flowText(t, { paused: true, paused_by: "" }), "Paused.");
assert.strictEqual(C.flowText(t, { paused: false, resume_ms: 1200 }), "Continues in 2 s.");
assert.strictEqual(C.flowText(t, { paused: false, resume_ms: 1200 }, 0), "");
assert.strictEqual(C.flowText(t, { paused: false, stopped: true }, 0), "The game was stopped.");
assert.strictEqual(C.overlayText(t, { paused: true }, 0), "Paused");
assert.strictEqual(C.overlayText(t, { paused: false }, 900), "1");
assert.strictEqual(C.overlayText(t, { paused: false }, 0), "");
const round = (extra) => ({ id: "r1", paused: false, stopped: false, ...extra });
assert.strictEqual(C.flowCue(round(), round({ paused: true })), "pause");
assert.strictEqual(C.flowCue(round({ paused: true }), round()), "resume");
assert.strictEqual(C.flowCue(round({ paused: true }), round({ stopped: true })), "stop");
assert.strictEqual(C.flowCue(round(), round({ id: "r2", paused: true })), "", "another round: no cue");
assert.strictEqual(C.flowCue(null, round()), "");
console.log("ok");
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class SharedModuleTests(unittest.TestCase):
    def test_sound_switch_cues_and_status_words(self) -> None:
        result = subprocess.run(
            ["node", "-e", SCRIPT, str((MINIGAMES / "sound.js").resolve()), str((MINIGAMES / "controls.js").resolve())],
            capture_output=True, text=True, timeout=30, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "ok")

    def test_game_modules_still_load_in_node(self) -> None:
        for name in UI_FILES.values():
            result = subprocess.run(
                ["node", "-e", "require(process.argv[1]); console.log('ok')", str((MINIGAMES / name).resolve())],
                capture_output=True, text=True, timeout=30, check=False,
            )
            self.assertEqual(result.returncode, 0, f"{name}: {result.stderr}")


class MarkupAndTextTests(unittest.TestCase):
    def test_every_game_has_a_control_bar_wired_to_its_actions(self) -> None:
        html = INDEX.read_text(encoding="utf-8")
        scripts = re.findall(r'<script src="/app/minigames/([\w.-]+)"', html)
        self.assertLess(scripts.index("controls.js"), scripts.index("rowstorm-ui.js"))
        self.assertLess(scripts.index("sound.js"), scripts.index("controls.js"))
        boxes = {game: f"{game}-controls" for game in UI_FILES}
        boxes["cards"] = "cards-flow"  # cards-controls already holds the moves at the table
        ids = re.findall(r'\bid="([^"]+)"', html)
        self.assertEqual(len(ids), len(set(ids)), "element ids are unique")
        for game, name in UI_FILES.items():
            self.assertIn(f'<div id="{boxes[game]}" class="party-toolbar"></div>', html, game)
            source = (MINIGAMES / name).read_text(encoding="utf-8")
            self.assertIn(f'prefix: "{game}"', source, game)
            for callback in ("onPause", "onStop", "onReset", "onGiveUp"):
                self.assertIn(callback, source, f"{game} {callback}")
            self.assertIn("ctx.isActive()) playSound(name)", source, f"{game} plays sounds only in view")

    def test_texts_exist_in_both_languages(self) -> None:
        source = (MINIGAMES / "controls.js").read_text(encoding="utf-8")
        keys = set(re.findall(r'"(ui\.minigame_[a-z_]+)"', source)) | {"status.error_party_cards_paused"}
        self.assertGreaterEqual(len(keys), 15)
        for lang in ("en", "de"):
            texts = json.loads(Path(f"src/frontend/app/locales/{lang}/ui.json").read_text(encoding="utf-8"))
            for key in keys:
                self.assertTrue(texts.get(key), f"{lang}: {key}")
