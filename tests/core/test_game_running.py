"""LLNG-523: the window leaves the game controller to a running game."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch

from src.core.config.loader import AppConfig
from src.core.service.app import Application


class GameRunningTests(unittest.TestCase):
    def test_status_reports_a_running_game_and_the_scan_is_throttled(self) -> None:
        app = Application(AppConfig(bind_port=0))
        self.addCleanup(app._server.server_close)
        self.assertFalse(app._sync_status()["game_running"])
        with patch.object(app, "_detect_running_game", return_value="supertuxkart") as scan, \
                patch("src.core.service.app.time.monotonic", side_effect=[100.0, 101.0, 104.0]):
            app._refresh_game_running()
            self.assertTrue(app._sync_status()["game_running"])
            app._refresh_game_running()  # within three seconds: no second scan
            self.assertEqual(scan.call_count, 1)
            scan.return_value = ""
            app._refresh_game_running()
            self.assertFalse(app._sync_status()["game_running"])

    def test_the_menu_navigation_stays_quiet_while_a_game_runs(self) -> None:
        fx = Path("src/frontend/app/fx/fx-ui.js").read_text(encoding="utf-8")
        poll = fx[fx.index("function pollGamepads"):fx.index("function bindInput")]
        self.assertIn("window.LLNGGameRunning", poll)
        self.assertLess(poll.index("window.LLNGGameRunning"), poll.index("gamepadDirection"))
        app = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        self.assertIn("globalThis.LLNGGameRunning = Boolean(sync?.game_running)", app)


if __name__ == "__main__":
    unittest.main()
