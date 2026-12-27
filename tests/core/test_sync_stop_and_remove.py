"""A stopped provider stays stopped, and all games can be taken out of sync (LLNG-643/644)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.core.config.loader import AppConfig
from src.core.service.app import Application
from src.core.sync.provider import SyncStatus
from src.core.sync.resilio_provider import ResilioSyncProvider
from src.core.sync.share_provider import ShareSyncProvider

STOPPED = SyncStatus(provider="iroh", running=False, state="stopped")


class _App(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.library = Path(temporary.name) / "library"
        self.library.mkdir()
        self.config = AppConfig(
            bind_port=0, library_path=str(self.library), db_path=str(Path(temporary.name) / "data" / "db.sqlite")
        )
        self.app = self._new_app()

    def _new_app(self) -> Application:
        app = Application(self.config)
        self.addCleanup(app._server.server_close)
        return app


class StoppedProviderTests(_App):
    def _providers(self, app: Application) -> dict:
        providers = {}
        for name, kind in (("iroh", ShareSyncProvider), ("resilio", ResilioSyncProvider)):
            providers[name] = Mock(spec=kind)
            providers[name].stop.return_value = STOPPED
            providers[name].start.return_value = STOPPED
        patcher = patch.object(app, "_sync_provider_for_type", side_effect=providers.get)
        patcher.start()
        self.addCleanup(patcher.stop)
        app._state.sync_provider = Mock()
        app._state.user_settings = None
        return providers

    def test_a_stop_is_remembered_over_a_restart_until_started_again(self) -> None:
        providers = self._providers(self.app)
        self.app._sync_provider_action("iroh", "stop")
        self.assertIs(providers["iroh"].user_stopped, True)

        later = self._new_app()
        again = self._providers(later)
        later._apply_provider_stops()
        self.assertIs(again["iroh"].user_stopped, True)
        self.assertIs(again["resilio"].user_stopped, False)

        later._sync_provider_action("iroh", "start")
        self.assertIs(again["iroh"].user_stopped, False)
        later._apply_provider_stops()
        self.assertIs(again["iroh"].user_stopped, False)

    def test_the_watchdog_leaves_a_stopped_provider_alone(self) -> None:
        stopped = Mock(user_stopped=True)
        stopped.status.return_value = STOPPED
        router = Mock(spec=["provider_for_type"])
        router.provider_for_type.return_value = stopped
        self.app._run_sync_watchdog_provider_cycle(router, Mock(), run_game_tasks=False)
        stopped.start.assert_not_called()

    def test_a_download_does_not_start_a_stopped_provider(self) -> None:
        stopped = Mock(user_stopped=True)
        with patch.object(self.app, "_sync_provider_for_game", return_value=stopped):
            result = self.app._game_sync_start("demo")
        self.assertEqual(result["message"], "sync_provider_stopped")
        stopped.start.assert_not_called()

    def test_the_share_program_is_not_spawned_while_stopped(self) -> None:
        provider = Mock(user_stopped=True)
        ShareSyncProvider.start(provider)
        provider._spawn.assert_not_called()

    def test_resilio_is_not_launched_while_stopped(self) -> None:
        provider = Mock(user_stopped=True)
        self.assertEqual(ResilioSyncProvider.start(provider).state, "stopped")
        provider._start_locked.assert_not_called()


class RemoveAllFromSyncTests(_App):
    def test_every_synced_game_is_stopped_and_files_stay(self) -> None:
        for game_id in ("shared", "classic", "idle"):
            (self.library / game_id).mkdir()
        repo = Mock()
        repo.list_sync_targets.return_value = [{"id": i} for i in ("classic", "idle", "shared")]
        self.app._state.repository = repo
        types = {"shared": "iroh", "idle": "iroh", "classic": "resilio"}
        share = Mock(spec=ShareSyncProvider)
        share.wanted.side_effect = lambda folder: (
            {"kind": "subscribe", "paused": False} if Path(folder).parent.name == "shared" else None
        )
        resilio = Mock(spec=ResilioSyncProvider)
        resilio.status.return_value = SyncStatus(provider="resilio", running=True, state="running")
        resilio.folder_sync_status.return_value = {"active": True}
        with (
            patch.object(self.app, "_resolve_game_provider_type", side_effect=types.get),
            patch.object(self.app, "_share_provider", return_value=share),
            patch.object(self.app, "_sync_provider_for_game", return_value=resilio),
            patch.object(self.app, "_game_sync_stop", return_value={"ok": True}) as stop,
            patch.object(self.app, "_share_set_distributed") as distributed,
        ):
            result = self.app._sync_remove_all()
        self.assertEqual(result, {"ok": True, "removed": 2, "failed": 0, "unreachable": []})
        self.assertEqual(sorted(call.args[0] for call in stop.call_args_list), ["classic", "shared"])
        distributed.assert_called_once_with("shared", False)
        self.assertTrue((self.library / "classic").is_dir())

    def test_a_stopped_resilio_is_reported_instead_of_silently_skipped(self) -> None:
        (self.library / "classic").mkdir()
        repo = Mock()
        repo.list_sync_targets.return_value = [{"id": "classic"}]
        self.app._state.repository = repo
        resilio = Mock(spec=ResilioSyncProvider)
        resilio.status.return_value = SyncStatus(provider="resilio", running=False, state="stopped")
        with (
            patch.object(self.app, "_resolve_game_provider_type", return_value="resilio"),
            patch.object(self.app, "_sync_provider_for_game", return_value=resilio),
        ):
            result = self.app._sync_remove_all()
        self.assertEqual(result["unreachable"], ["resilio"])


if __name__ == "__main__":
    unittest.main()
