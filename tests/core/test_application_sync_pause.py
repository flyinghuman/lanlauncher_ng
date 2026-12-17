from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.core.catalog.lan_shares import LanShareStore

from src.core.config.loader import AppConfig
from src.core.service.app import Application


class ApplicationSyncPauseTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.app = Application(AppConfig(bind_port=0, library_path=temporary.name))
        self.addCleanup(self.app._server.server_close)
        # Never write the state of the working copy.
        self.app._distribution_pauses = LanShareStore(Path(temporary.name) / "paused.json")
        self.share = Mock()
        self.resilio = Mock()
        self.services = Mock()
        self.app._state.sync_provider = self.services
        self.app._state.desired_sync_running = True
        self.app._state.sync_watchdog_paused = False
        for name, value in (("_share_provider", self.share), ("_sync_provider_for_type", self.resilio)):
            patcher = patch.object(self.app, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        provider_type = patch.object(self.app, "_resolve_game_provider_type", return_value="iroh")
        provider_type.start()
        self.addCleanup(provider_type.stop)

    def test_pause_takes_channels_offline_and_resume_brings_them_back(self) -> None:
        self.assertTrue(self.app._pause_sync_for_play())
        self.share.set_network_paused.assert_called_with(True)
        self.share.stop.assert_not_called()  # an installation may still read from it
        self.resilio.stop.assert_called_once_with()
        self.assertTrue(self.app._state.sync_watchdog_paused)
        with patch.object(self.app, "_apply_all_extra_sync_items"):
            self.app._resume_sync_after_play()
        self.share.set_network_paused.assert_called_with(False)
        self.services.start.assert_called_once_with()

    def test_starting_a_game_by_hand_during_a_pause_is_kept(self) -> None:
        self.app._play_pause.paused = self.app._pause_sync_for_play()
        with (
            patch.object(self.app, "_apply_all_extra_sync_items"),
            patch.object(self.app, "_game_sync_start_result", return_value={"ok": True}),
        ):
            self.app._game_sync_start("demo")
        self.assertFalse(self.app._play_pause.paused)
        self.assertFalse(self.app._state.sync_watchdog_paused)
        self.services.start.assert_called_once_with()

    def test_a_manually_stopped_sync_is_left_alone(self) -> None:
        self.app._state.desired_sync_running = False
        self.assertFalse(self.app._pause_sync_for_play())
        self.services.stop.assert_not_called()

    def test_pausing_a_game_is_stored_and_starting_it_by_hand_lifts_it(self) -> None:
        repo = Mock()
        repo.get_game.return_value = {"id": "demo", "install_state": "installed"}
        self.app._state.repository = repo
        with (
            patch.object(self.app, "_share_set_distributed") as distributed,
            patch.object(self.app, "_game_sync_stop") as stop,
        ):
            self.assertTrue(self.app._set_distribution_paused("demo", True)["ok"])
            stop.assert_called_once_with("demo")
            distributed.assert_called_with("demo", False)
            self.assertIn("demo", self.app._paused_games())
            with patch.object(self.app, "_game_sync_start_result", return_value={"ok": False}):
                self.app._game_sync_start("demo")
            distributed.assert_called_with("demo", True)
        self.assertNotIn("demo", self.app._paused_games())


if __name__ == "__main__":
    unittest.main()
