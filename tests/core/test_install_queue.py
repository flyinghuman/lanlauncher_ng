"""Installation order, waiting state and "download only" (LLNG-492, LLNG-493)."""

from __future__ import annotations

import tempfile
import threading
import time
import unittest
from pathlib import Path

from src.core.catalog.repository import CatalogRepository
from src.core.config.loader import AppConfig
from src.core.db.store import open_database
from src.core.service.app import Application
from src.core.service.install_queue import InstallQueue, InstallSlot
from src.core.service.settings_store import UserSettings
from tests.core.test_application_auto_install_watchdog import (
    _FakeGameManager,
    _FakeSyncProvider,
    _LinuxAdapter,
)


class InstallSlotTests(unittest.TestCase):
    def test_waiting_installations_are_served_in_order(self) -> None:
        slot = InstallSlot()
        self.assertTrue(slot.acquire("first", blocking=False))
        served: list[str] = []
        threads = []
        for name in ("second", "third", "fourth"):
            def work(game_id: str = name) -> None:
                slot.acquire(game_id)
                served.append(game_id)
                slot.release()

            thread = threading.Thread(target=work, daemon=True)
            thread.start()
            threads.append(thread)
            deadline = time.monotonic() + 5
            while name not in slot.waiting() and time.monotonic() < deadline:
                time.sleep(0.001)
        self.assertEqual(slot.waiting(), ["second", "third", "fourth"])
        self.assertFalse(slot.acquire("late", blocking=False))
        slot.release()
        for thread in threads:
            thread.join(5)
        self.assertEqual(served, ["second", "third", "fourth"])
        self.assertEqual(slot.waiting(), [])


class InstallQueueTests(unittest.TestCase):
    def test_games_keep_their_place_until_they_stop_waiting(self) -> None:
        queue = InstallQueue()
        for game_id in ("Beta", "alpha"):
            queue.note(game_id, True)
        queue.note("beta", True)
        self.assertEqual((queue.position("beta", []), queue.position("alpha", [])), (1, 2))
        self.assertEqual(queue.position("alpha", ["manual"]), 3)
        self.assertEqual(queue.position("manual", ["manual"]), 1)
        queue.note("BETA", False)
        self.assertEqual(queue.position("alpha", []), 1)
        self.assertIsNone(queue.position("beta", []))


class DownloadOnlyAndWaitingTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        database = open_database(str(self.root / "catalog.db"))
        self.addCleanup(database.connection.close)
        with database.connection:
            for game_id in ("alpha", "beta"):
                database.connection.execute(
                    "INSERT INTO game_catalog(id, title_en, title_de, key, size_gb, version)"
                    " VALUES (?, ?, ?, 'KEY', 1.0, '1')",
                    (game_id, game_id, game_id),
                )
                folder = self.root / "LAN" / game_id
                folder.mkdir(parents=True)
                (folder / f"{game_id}.eti").write_bytes(b"data")
        self.app = Application(AppConfig(bind_port=0))
        self.addCleanup(self.app._server.server_close)
        self.app._lan_state_dir = self.root
        self.app._download_only._path = self.root / "download-only.json"
        self.manager = _FakeGameManager()
        self.app._state.repository = CatalogRepository(database.connection)
        self.app._state.game_manager = self.manager
        self.app._state.sync_provider = _FakeSyncProvider(progress_percent=100)
        self.app._state.platform_adapter = _LinuxAdapter()
        self.app._state.user_settings = UserSettings(
            nickname="Tester", theme="dark", log_level="WARNING", auto_start_sync=True,
            library_path_initialized=True, windows_game_drive_letter="D",
            linux_install_path=str(self.root / "LAN"),
        )

    def status(self, game_id: str) -> dict:
        return self.app._game_sync_status_payload(game_id)

    def test_a_download_only_game_is_not_installed(self) -> None:
        self.assertTrue(self.app._set_download_only("alpha", True))
        status = self.status("alpha")
        self.assertEqual(status["sync_state"], "ready_to_install")
        self.assertEqual(
            (status["install_waiting"], status["install_queue_position"], status["download_only"]),
            (True, None, True),
        )
        self.app._run_auto_install_watchdog_cycle()
        self.assertEqual(self.manager.installs, ["beta"])
        self.assertEqual(self.app._download_only.read(), ["alpha"])

    def test_waiting_games_are_numbered_and_installed_in_that_order(self) -> None:
        self.manager.installed_versions.update(alpha="1", beta="1")
        second = self.status("beta")
        first = self.status("alpha")
        self.assertEqual((second["install_queue_position"], first["install_queue_position"]), (1, 2))
        self.app._run_auto_install_watchdog_cycle()
        self.assertEqual(self.manager.installs, ["beta", "alpha"])
        local = self.root / "LAN" / "alpha" / "local"
        local.mkdir()
        (local.parent / "game_start.sh").write_text("run")
        self.assertFalse(self.status("alpha")["install_waiting"])

    def test_a_failed_download_only_start_leaves_no_mark(self) -> None:
        result = self.app._game_download_start("missing-game")
        self.assertFalse(result["ok"])
        self.assertEqual(self.app._download_only.read(), [])

    def test_installing_by_hand_ends_download_only(self) -> None:
        self.app._set_download_only("alpha", True)
        self.app._game_action("alpha", "install")
        self.assertEqual(self.app._download_only.read(), [])


if __name__ == "__main__":
    unittest.main()
