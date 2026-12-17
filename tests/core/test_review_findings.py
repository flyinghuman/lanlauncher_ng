"""Findings of the code review: folder deletion, update health, statistics, links."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.core.catalog.game_ids import is_safe_game_id
from src.core.service.app import Application


class GameFolderDeletionTests(unittest.TestCase):
    def test_ids_that_leave_the_library_are_refused(self) -> None:
        for game_id in ("", ".", "..", "a/b", "a\\b", "C:x", "game.", ".. ", " x"):
            self.assertFalse(is_safe_game_id(game_id), repr(game_id))
        for game_id in ("demo", "0ad", "open-ttd_1.2"):
            self.assertTrue(is_safe_game_id(game_id), game_id)

    def test_nothing_is_removed_for_bad_or_unknown_ids(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp) / "library"
            (library / "other").mkdir(parents=True)
            (library / "unknown").mkdir()
            beside = Path(tmp) / "beside.txt"
            beside.write_text("keep", encoding="utf-8")
            app = Application.__new__(Application)
            app._state = mock.Mock(sync_provider=None)
            app._state.repository.get_game.return_value = None
            with (
                mock.patch.object(app, "_effective_library_path", return_value=str(library)),
                mock.patch.object(app, "_is_game_disabled", return_value=False),
            ):
                for game_id in ("", "..", "unknown"):
                    self.assertFalse(app._delete_game_action(game_id)["ok"], repr(game_id))
                    self.assertFalse(app._run_game_action(game_id, "delete")["ok"], repr(game_id))
            self.assertTrue((library / "other").is_dir())
            self.assertTrue((library / "unknown").is_dir())
            self.assertTrue(beside.is_file())


class ExtraItemDeletionTests(unittest.TestCase):
    def test_wipe_removes_nothing_for_ids_outside_the_entries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp) / "library"
            (library / "other").mkdir(parents=True)
            app = Application.__new__(Application)
            app._state = mock.Mock(sync_provider=None)
            app._state.database.connection.execute.return_value.fetchone.return_value = None
            with (
                mock.patch.object(app, "_effective_library_path", return_value=str(library)),
                mock.patch.object(app, "_is_extra_sync_item_locked", return_value=False),
                mock.patch.object(app, "_extra_sync_items_read", return_value={"items": []}),
            ):
                for game_id in ("..", ".", "other", "a/b"):
                    self.assertFalse(app._extra_sync_item_wipe({"game_id": game_id})["ok"], game_id)
            self.assertTrue((library / "other").is_dir())


class StatisticsSwitchTests(unittest.TestCase):
    def test_nothing_is_sent_when_switched_off(self) -> None:
        app = Application.__new__(Application)
        app._state = mock.Mock()
        app._state.user_settings.send_lan_statistics = False
        with mock.patch("src.core.service.app.Thread") as thread:
            app._schedule_stats_report(force=True)
        thread.assert_not_called()


class DetailPageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.script = Path("src/frontend/app/app.js").read_text(encoding="utf-8")

    def test_install_now_reports_on_the_game_page(self) -> None:
        start = self.script.index("async function onInstallAnyway()")
        body = self.script[start:self.script.index("\n  async function ", start + 10)]
        self.assertNotIn("settingsStatus", body)

    def test_external_links_are_filtered(self) -> None:
        self.assertGreaterEqual(self.script.count("isSafeLinkTarget("), 3)


if __name__ == "__main__":
    unittest.main()
