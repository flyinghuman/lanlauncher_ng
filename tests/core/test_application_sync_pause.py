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
        self.app._play_repositories_path = Path(temporary.name) / "playing.json"
        self.provider = Mock()
        self.provider.busy_with_repository.return_value = False
        self.provider.enabled_repository_paths.return_value = []
        self.services = Mock()
        self.app._state.sync_provider = self.services
        self.app._state.desired_sync_running = True
        self.app._state.sync_watchdog_paused = False
        patcher = patch.object(self.app, "_sync_provider_for_type", return_value=self.provider)
        patcher.start()
        self.addCleanup(patcher.stop)
        provider_type = patch.object(self.app, "_resolve_game_provider_type", return_value="ouisync")
        self.provider_type = provider_type.start()
        self.addCleanup(provider_type.stop)

    def test_pause_takes_repositories_offline_and_resume_brings_them_back(self) -> None:
        self.provider.enabled_repository_paths.return_value = ["/demo/repository"]
        self.assertTrue(self.app._pause_sync_for_play())
        self.provider.switch_repositories.assert_called_with(["/demo/repository"], False)
        self.provider.set_network_paused.assert_called_with(True)
        self.services.stop.assert_called_once_with()
        self.assertTrue(self.app._state.sync_watchdog_paused)
        self.provider.status.return_value.state = "running"
        with patch.object(self.app, "_apply_all_extra_sync_items"):
            self.app._resume_sync_after_play()
        self.services.start.assert_called_once_with()
        self.provider.switch_repositories.assert_called_with(["/demo/repository"], True)
        self.assertFalse(self.app._play_repositories_path.exists())

    def test_repositories_are_restored_after_a_restart_in_a_pause(self) -> None:
        self.app._play_repositories_path.write_text('["/demo/repository"]', encoding="utf-8")
        self.provider.status.return_value.state = "running"
        self.provider.switch_repositories.return_value = False
        self.app._restore_play_repositories()
        self.assertTrue(self.app._play_repositories_path.exists())
        self.provider.switch_repositories.return_value = True
        self.app._restore_play_repositories()
        self.assertFalse(self.app._play_repositories_path.exists())

    def test_starting_a_game_by_hand_during_a_pause_is_kept(self) -> None:
        self.provider.status.return_value.state = "running"
        self.app._play_pause.paused = self.app._pause_sync_for_play()
        with (
            patch.object(self.app, "_apply_all_extra_sync_items"),
            patch.object(self.app, "_game_sync_start_result", return_value={"ok": True}),
        ):
            self.app._game_sync_start("demo")
        self.app._stop_ouisync_when_free()
        self.assertFalse(self.app._play_pause.paused)
        self.assertFalse(self.app._state.sync_watchdog_paused)
        self.services.start.assert_called_once_with()

    def test_a_manually_stopped_sync_is_left_alone(self) -> None:
        self.app._state.desired_sync_running = False
        self.assertFalse(self.app._pause_sync_for_play())
        self.services.stop.assert_not_called()

    def test_ouisync_stays_offline_for_an_installation_and_stops_afterwards(self) -> None:
        self.provider.status.return_value.state = "running"

        def installing(*_args: object) -> dict:
            self.assertTrue(self.app._pause_sync_for_play())
            self.app._stop_ouisync_when_free()
            self.services.stop.assert_not_called()
            return {"ok": True}

        with patch.object(self.app, "_run_game_action", side_effect=installing):
            self.app._game_action("demo", "install")
        self.app._stop_ouisync_when_free()
        self.services.stop.assert_called_once_with()

    def test_resilio_installation_does_not_keep_ouisync_running(self) -> None:
        self.provider_type.return_value = "resilio"

        def installing(*_args: object) -> dict:
            self.assertTrue(self.app._pause_sync_for_play())
            return {"ok": True}

        with patch.object(self.app, "_run_game_action", side_effect=installing):
            self.app._game_action("demo", "install")
        self.services.stop.assert_called_once_with()

    def test_repositories_of_a_paused_game_are_switched_off(self) -> None:
        self.app._distribution_pauses.set_shared("Demo", True)
        self.assertIn("demo", self.app._paused_games())
        self.app._distribution_enforce_next = 0.0
        self.app._enforce_distribution_pauses()
        paths, enabled = self.provider.switch_repositories.call_args.args
        self.assertFalse(enabled)
        self.assertTrue(any("demo" in path for path in paths))

    def test_pausing_a_game_is_stored_and_starting_it_by_hand_lifts_it(self) -> None:
        repo = Mock()
        repo.get_game.return_value = {"id": "demo", "install_state": "installed"}
        self.app._state.repository = repo
        with (
            patch.object(self.app, "_sync_provider_for_game", return_value=self.provider),
            patch.object(self.app, "_game_sync_stop") as stop,
        ):
            self.assertTrue(self.app._set_distribution_paused("demo", True)["ok"])
            stop.assert_called_once_with("demo")
            self.assertIn("demo", self.app._paused_games())
            with patch.object(self.app, "_game_sync_start_result", return_value={"ok": False}):
                self.app._game_sync_start("demo")
        self.assertNotIn("demo", self.app._paused_games())


if __name__ == "__main__":
    unittest.main()
