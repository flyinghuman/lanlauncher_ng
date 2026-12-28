"""A game folder without write access is reported, not silently ignored (LLNG-646)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.core.config.loader import AppConfig
from src.core.service import folder_access
from src.core.service.app import Application

DENIED = PermissionError(13, "Access is denied")


class WriteProblemTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name) / "library" / "game"

    def test_a_writable_folder_is_created_and_left_empty(self) -> None:
        self.assertIsNone(folder_access.write_problem(self.folder))
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_the_refusing_subfolder_is_named(self) -> None:
        (self.folder / "local").mkdir(parents=True)

        def probe(folder: Path) -> None:
            if folder.name == "local":
                raise DENIED

        with patch.object(folder_access, "_probe", probe):
            self.assertEqual(
                folder_access.write_problem(self.folder),
                (self.folder / "local", "Access is denied", False),
            )

    def test_a_missing_device_is_told_apart_from_missing_rights(self) -> None:
        error = OSError(22, "A device which does not exist was specified")
        error.winerror = 433
        with patch.object(folder_access, "_probe", side_effect=error):
            self.assertIs(folder_access.write_problem(self.folder).drive_missing, True)


class RefusedActionTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.library = Path(temporary.name) / "library"
        (self.library / "game").mkdir(parents=True)
        self.app = Application(AppConfig(
            bind_port=0, library_path=str(self.library), db_path=str(Path(temporary.name) / "data" / "db.sqlite")
        ))
        self.addCleanup(self.app._server.server_close)
        self.app._state.user_settings = None
        repository = Mock()
        repository.get_game.return_value = {"key": "KEY", "game_provider_type": "resilio"}
        repository.lan_game_available.return_value = True
        self.app._state.repository = repository
        self.app._state.sync_provider = Mock()
        self.app._state.game_manager = Mock()
        denied = patch.object(folder_access, "_probe", side_effect=DENIED)
        denied.start()
        self.addCleanup(denied.stop)

    def _assert_noted(self, logged: list[str]) -> None:
        self.assertTrue(any("game_folder_not_writable" in line for line in logged), logged)
        self.assertIn("no write access to", self.app._install_console_snapshot("game")[-1])

    def test_sync_start_says_which_folder_refuses(self) -> None:
        with patch.object(self.app, "_resolve_game_provider_type", return_value="resilio"), \
                self.assertLogs("src.core.service.app", "WARNING") as logs:
            result = self.app._game_sync_start_result("game")
        self.assertEqual(result["message"], "game_folder_not_writable")
        self.assertEqual(Path(result["path"]), self.library / "game")
        self.app._state.sync_provider.ensure_folder_synced_for_game.assert_not_called()
        self._assert_noted(logs.output)

    def test_a_missing_drive_gets_its_own_message(self) -> None:
        with patch.object(folder_access, "drive_missing", return_value=True), \
                self.assertLogs("src.core.service.app", "WARNING"):
            result = self.app._run_game_action("game", "install")
        self.assertEqual(result["message"], "game_folder_drive_missing")
        self.assertIn("not available", self.app._install_console_snapshot("game")[-1])

    def test_install_and_update_do_not_begin(self) -> None:
        for action in ("install", "update"):
            with self.assertLogs("src.core.service.app", "WARNING") as logs:
                result = self.app._run_game_action("game", action)
            self.assertEqual(result["message"], "game_folder_not_writable")
            self.assertEqual(Path(result["details"]["path"]), self.library / "game")
            self._assert_noted(logs.output)
        self.app._state.game_manager.install.assert_not_called()
        self.app._state.repository.set_install_state.assert_not_called()


if __name__ == "__main__":
    unittest.main()
