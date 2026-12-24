"""The page hands its tray texts to the Windows WebView2 window program (ADR-0006)."""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
APP_JS = REPO_ROOT / "src" / "frontend" / "app" / "app.js"


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class WindowShellTextTests(unittest.TestCase):
    def _run(self, has_shell: bool) -> list[str]:
        source = APP_JS.read_text(encoding="utf-8")
        start = source.index("  function sendWindowShellTexts()")
        end = source.index("  function applyStaticText()", start)
        texts = {"window.tray_open": "Öffnen", "window.tray_quit": "Beenden", "window.tray_hidden": "Läuft\nweiter", "window.update_title": "Update"}
        script = f"""
const sent = [];
const window = {{chrome: {"{webview: {postMessage: (m) => sent.push(m)}}" if has_shell else "undefined"}}};
const texts = {json.dumps(texts, ensure_ascii=False)};
const t = (key, fallback) => texts[key] ?? fallback;
{source[start:end]}
sendWindowShellTexts();
console.log(JSON.stringify(sent));
"""
        result = subprocess.run(["node", "-"], input=script, check=True, capture_output=True, text=True)
        return json.loads(result.stdout)

    def test_texts_go_to_the_window_program_one_per_line(self) -> None:
        sent = self._run(True)
        self.assertEqual(len(sent), 1)
        lines = sent[0].split("\n")
        self.assertEqual(lines[:10], [
            "llng-window:texts", "Öffnen", "Beenden", "Läuft weiter", "Update",
            "Installing the update. Please wait...", "Update installed. LANLauncherNG is starting...",
            "The update failed. The previous version is restored where possible.", "Close",
            "Update installed. Start LANLauncherNG to use it.",
        ])
        # Nine step texts for the update log follow (LLNG-499); the backend reads them by position.
        self.assertEqual(len(lines), 10 + 10)
        self.assertEqual(lines[10], "Starting the update")

    def test_nothing_is_sent_in_a_browser(self) -> None:
        self.assertEqual(self._run(False), [])


if __name__ == "__main__":
    unittest.main()
