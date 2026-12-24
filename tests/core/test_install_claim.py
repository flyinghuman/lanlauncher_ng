"""One installation per game, and no install before the archive is there (LLNG-607)."""

from __future__ import annotations

import threading
import unittest
from types import SimpleNamespace

from tests.core import test_install_queue as queue_tests


class InstallClaimTests(unittest.TestCase):
    setUp = queue_tests.DownloadOnlyAndWaitingTests.setUp
    status = queue_tests.DownloadOnlyAndWaitingTests.status

    def _block_first_install(self) -> tuple[threading.Event, threading.Event]:
        entered, release = threading.Event(), threading.Event()
        original = self.manager.install

        def install(game_id, *args, **kwargs):
            if game_id == "alpha":
                entered.set()
                release.wait(5)
            return original(game_id, *args, **kwargs)

        self.manager.install = install
        self.addCleanup(release.set)
        return entered, release

    def test_the_watchdog_leaves_a_manual_installation_alone(self) -> None:
        self.manager.installed_versions.update(alpha="1", beta="1")
        entered, release = self._block_first_install()
        manual = threading.Thread(target=self.app._game_action, args=("alpha", "install"), daemon=True)
        manual.start()
        self.assertTrue(entered.wait(5))

        self.app._run_auto_install_watchdog_cycle()
        second = self.app._game_action("alpha", "install")

        self.assertEqual(second["message"], "game_install_running")
        self.assertEqual(self.manager.installs, ["beta"])
        self.assertEqual(self.app._state.repository.current_install_state("alpha"), "installing")
        self.assertFalse(self.status("alpha")["install_waiting"])
        self.assertNotIn("alpha", self.app._state.install_failed_archive_signatures or {})
        release.set()
        manual.join(5)
        self.assertEqual(self.manager.installs, ["beta", "alpha"])

    def test_a_click_during_the_automatic_installation_is_refused(self) -> None:
        self.manager.installed_versions.update(alpha="1", beta="1")
        entered, release = self._block_first_install()
        watchdog = threading.Thread(target=self.app._run_auto_install_watchdog_cycle, daemon=True)
        watchdog.start()
        self.assertTrue(entered.wait(5))

        self.assertEqual(self.app._game_action("alpha", "install")["message"], "game_install_running")

        release.set()
        watchdog.join(5)
        self.assertEqual(self.manager.installs.count("alpha"), 1)
        self.assertFalse(self.app._install_running("alpha"))

    def _make_share_game(self) -> None:
        repo = self.app._state.repository
        original = repo.get_game

        def get_game(game_id, **kwargs):
            game = original(game_id, **kwargs)
            if game and game_id == "alpha":
                game["game_provider_type"] = "iroh"
            return game

        repo.get_game = get_game
        self.app._share_archive_signature = lambda _game: "1"
        self.app._share_download_ready = lambda game_id, _game: game_id == "alpha"

    def test_a_shared_game_is_installed_once_under_the_claim(self) -> None:
        self._make_share_game()
        claimed = []

        def run(game_id, action, *args):
            claimed.append((game_id, self.app._install_running(game_id)))
            return {"ok": True, "message": "installed", "details": {}}

        self.app._run_game_action = run
        self.app._run_auto_install_watchdog_cycle()
        self.assertEqual([entry for entry in claimed if entry[0] == "alpha"], [("alpha", True)])
        self.assertFalse(self.app._install_running("alpha"))

        claimed.clear()
        self.assertTrue(self.app._claim_install("alpha"))
        self.app._run_auto_install_watchdog_cycle()
        self.assertNotIn("alpha", [entry[0] for entry in claimed])

    def test_a_complete_download_waits_for_its_archive_file(self) -> None:
        present = []
        self.manager.channel_archive_exists = lambda _game, _folder: bool(present)
        provider = SimpleNamespace(download_ready=lambda _folder: True)
        self.app._share_provider = lambda: provider
        game = {"install_state": "downloading"}

        self.assertFalse(self.app._share_download_ready("alpha", game))
        present.append(True)
        self.assertTrue(self.app._share_download_ready("alpha", game))


if __name__ == "__main__":
    unittest.main()
