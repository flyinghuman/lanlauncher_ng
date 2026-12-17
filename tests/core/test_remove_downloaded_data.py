"""Removing downloaded Ouisync data leaves the game like a clean one (LLNG-453)."""

from __future__ import annotations

import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from src.core.service.app import Application
from src.core.sync.ouisync_provider import OuisyncSyncProvider


class ProviderForgetsTheJobTests(unittest.TestCase):
    def test_only_the_job_of_the_removed_game_is_cancelled_and_forgotten(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            provider = OuisyncSyncProvider(
                binary_path="ouisync",
                config_dir=str(Path(tmp) / "config"),
                log_path=str(Path(tmp) / "ouisync.log"),
                repo_root=tmp,
                orphan_reaper=lambda _path: None,
            )
            jobs = {
                name: {"phase": "complete", "completed": 1, "total": 1, "cancelled": threading.Event()}
                for name in ("removed", "other")
            }
            provider._materializations.update(jobs)

            def submit(coroutine, **_kwargs):
                coroutine.close()
                return True

            with (
                mock.patch.object(provider, "status", return_value=mock.Mock(state="running")),
                mock.patch.object(provider, "_submit", side_effect=submit),
            ):
                provider._session = object()
                ok, _message = provider.delete_game_repository(str(Path(tmp) / "r"), "removed")

            self.assertTrue(ok)
            self.assertEqual(provider.game_materialization_status("removed")["phase"], "idle")
            self.assertEqual(provider.game_materialization_status("other")["phase"], "complete")
            self.assertFalse(jobs["other"]["cancelled"].is_set())


class ServiceResetsTheStateTests(unittest.TestCase):
    def test_game_is_not_wanted_any_more_before_the_repository_is_deleted(self) -> None:
        service = Application.__new__(Application)
        calls = mock.Mock()
        calls.repo.get_game.return_value = {
            "game_provider_type": "ouisync",
            "install_state": "installing",
            "installed_version": "",
        }
        calls.remove.return_value = (True, "ouisync_repository_removed")
        service._state = mock.Mock(repository=calls.repo, install_failed_archive_signatures={"demo": "x"})
        service._ouisync_download_resume = {"demo": (0.0, 1.0)}
        provider = mock.Mock(delete_game_repository=calls.remove)
        with (
            mock.patch.object(service, "_sync_provider_for_game", return_value=provider),
            mock.patch.object(service, "_ouisync_game_repository_path", return_value=Path("r")),
            mock.patch.object(service, "_effective_library_path", return_value="library"),
            mock.patch("src.core.service.app.remove_repository_assets"),
        ):
            result = service._remove_ouisync_game_data("demo")

        self.assertTrue(result["ok"], result)
        names = [entry[0] for entry in calls.mock_calls]
        self.assertLess(names.index("repo.set_install_state"), names.index("remove"))
        calls.repo.set_install_state.assert_called_once_with("demo", "missing", "")
        self.assertEqual(service._ouisync_download_resume, {})
        self.assertEqual(service._state.install_failed_archive_signatures, {})


class DetailPageFeedbackTests(unittest.TestCase):
    def test_result_is_shown_on_the_detail_page(self) -> None:
        script = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = script.index("async function onSyncRemoveData()")
        body = script[start:script.index("async function onInstallAnyway()", start)]
        self.assertIn("showDetailActionStatus", body)
        self.assertNotIn("settingsStatus", body)


if __name__ == "__main__":
    unittest.main()
