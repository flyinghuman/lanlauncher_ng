"""Tests for moving the game library while syncs exist (LLNG-606)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from src.core.service.app import Application
from src.core.sync.provider import is_below
from src.core.sync.resilio_provider import ResilioSyncProvider
from src.core.sync.share_provider import ShareSyncProvider

TOKEN = "llng1:" + "a" * 128


class LibraryRelocationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for library in ("old", "new"):
            (self.root / library / "bar").mkdir(parents=True)
        self.old_game = str(self.root / "old" / "bar")
        self.new_game = str(self.root / "new" / "bar")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_is_below(self) -> None:
        self.assertTrue(is_below(self.old_game, str(self.root / "old") + "/"))
        self.assertFalse(is_below(self.old_game, str(self.root / "ol")))
        self.assertFalse(is_below(str(self.root / "old"), str(self.root / "old")))

    def test_share_forgets_channels_outside_the_library(self) -> None:
        provider = ShareSyncProvider(
            binary_path="missing", state_dir=str(self.root / "state"), log_path=str(self.root / "share.log")
        )
        provider.ensure_folder_synced(self.old_game + "/.iroh", TOKEN)
        provider.ensure_folder_synced(self.new_game + "/.iroh", TOKEN)
        self.assertEqual(provider.keep_only_below(str(self.root / "new")), 1)
        self.assertIsNone(provider.wanted(self.old_game + "/.iroh"))
        self.assertIsNotNone(provider.wanted(self.new_game + "/.iroh"))
        self.assertTrue(Path(self.old_game).is_dir())

    def _resilio(self, folders: list[dict]) -> ResilioSyncProvider:
        provider = ResilioSyncProvider.__new__(ResilioSyncProvider)
        provider._folder_secret_cache = {}
        provider._refresh_api_settings_from_config = lambda: None
        provider._request_api = MagicMock(return_value={"folders": folders})
        provider._request_api_raw = MagicMock()
        return provider

    def test_resilio_drops_the_old_library_only(self) -> None:
        provider = self._resilio([
            {"dir": self.old_game, "secret": "S1"}, {"dir": self.new_game, "secret": "S2"},
        ])
        self.assertEqual(provider.remove_folders_below(str(self.root / "old")), 1)
        provider._request_api_raw.assert_called_once_with("remove_folder", [("dir", self.old_game), ("secret", "S1")])

    def test_resilio_does_not_take_the_old_folder_for_the_new_one(self) -> None:
        provider = self._resilio([{"dir": self.old_game, "secret": "S1"}])
        self.assertEqual(provider._existing_folder_secret(self.new_game), "")
        # The same share still registered at the old place is removed before it is added again.
        provider._remove_same_share_elsewhere(self.new_game, "S1")
        provider._request_api_raw.assert_called_once_with("remove_folder", [("dir", self.old_game), ("secret", "S1")])

    def test_share_restarts_the_channel_a_dropped_folder_had_taken(self) -> None:
        for order in (("old", "new"), ("new", "old")):
            provider = ShareSyncProvider(
                binary_path="missing", state_dir=str(self.root / "-".join(order)), log_path=str(self.root / "s.log")
            )
            for library in order:
                provider.ensure_folder_synced(str(self.root / library / "bar"), TOKEN)
            with patch.object(provider, "_apply") as apply, patch.object(provider, "_alive", return_value=False):
                provider.keep_only_below(str(self.root / "new"))
            apply.assert_called_once()

    def test_adding_at_the_new_place_removes_the_old_entry(self) -> None:
        for old_exists in (True, False):
            for status_first in (True, False):
                folders = [{"dir": str(self.root / "gone" / "bar") if not old_exists else self.old_game, "secret": "S1"}]
                provider = self._resilio(folders)
                provider._request_api_raw = MagicMock(side_effect=lambda command, *_a: folders.clear()
                                                      if command == "remove_folder" else None)
                provider._request_api = MagicMock(side_effect=lambda *_a: {"folders": list(folders)})
                new_game = str(self.root / "new" / "bar")
                if status_first:
                    provider._existing_folder_secret(new_game)
                with patch.object(provider, "_request_api_with_params", return_value={}, create=True):
                    provider.ensure_folder_synced(new_game, "S1")
                commands = [call.args[0] for call in provider._request_api_raw.call_args_list]
                self.assertEqual(commands[0], "remove_folder", (old_exists, status_first))

    def test_relocation_sets_up_the_new_library(self) -> None:
        app = SimpleNamespace(
            _state=SimpleNamespace(sync_provider=MagicMock()),
            _apply_all_extra_sync_items=MagicMock(),
            _ensure_resilio_folder_sync_rescan=MagicMock(),
        )
        Application._relocate_library_sync(app, "/a", "/b")
        app._state.sync_provider.relocate_library.assert_called_once_with("/a", "/b")
        app._apply_all_extra_sync_items.assert_called_once_with()
        app._ensure_resilio_folder_sync_rescan.assert_not_called()

    def test_moving_the_library_drops_wanted_downloads(self) -> None:
        states = {"bar": "downloading", "old": "installed", "new": "installing"}
        repo = SimpleNamespace(
            list_sync_targets=lambda: [{"id": game} for game in states],
            current_install_state=states.get,
            set_install_state=lambda game, state, _version: states.__setitem__(game, state),
        )
        Application._forget_wanted_downloads(SimpleNamespace(_state=SimpleNamespace(repository=repo)))
        self.assertEqual(states, {"bar": "missing", "old": "installed", "new": "missing"})

    def test_an_installed_game_is_not_added_to_sync_by_itself(self) -> None:
        provider = MagicMock()
        provider.download_ready.return_value = False
        provider.channel_status.return_value = None
        app = SimpleNamespace(
            _share_provider=lambda: provider, _share_folder=lambda _game: self.root / "new" / "bar" / ".iroh",
            _share_access=lambda _game: SimpleNamespace(token=TOKEN),
        )
        game = {"install_state": "installed", "needs_update": True}
        self.assertFalse(Application._share_download_ready(app, "bar", game))
        provider.ensure_folder_synced.assert_not_called()

    def test_sync_again_uses_each_games_program(self) -> None:
        (Path(self.new_game) / ".iroh").mkdir()
        (Path(self.new_game) / ".iroh" / "bar.tar.gz").write_bytes(b"x")
        archive = self.root / "new" / "old.eti"
        archive.write_bytes(b"x")
        provider, share = MagicMock(), MagicMock()
        provider.ensure_folder_synced_for_game.return_value = (True, "ok")
        share.ensure_folder_synced.return_value = (True, "ok")
        targets = [{"id": "bar", "key": "", "title": "BAR"}, {"id": "old", "key": "KEY", "title": "Old"}]
        app = SimpleNamespace(
            _state=SimpleNamespace(
                rescan_sync_progress={}, repository=SimpleNamespace(list_sync_targets=lambda: targets),
                sync_provider=provider, game_manager=SimpleNamespace(archive_path=lambda _game: archive),
            ),
            _effective_library_path=lambda: str(self.root / "new"),
            _is_game_disabled=lambda _game: False, _paused_games=lambda: set(), _is_lan_catalog_game=lambda _game: False,
            _resolve_game_provider_type=lambda game: "iroh" if game == "bar" else "resilio",
            _share_provider=lambda: share, _share_access=lambda _game: SimpleNamespace(token=TOKEN),
            _share_folder=lambda game: self.root / "new" / game / ".iroh",
        )
        with patch("src.core.service.app.time.sleep"):
            Application._run_resilio_folder_sync_rescan(app)
        self.assertEqual(app._state.rescan_sync_progress["added"], 2)
        share.ensure_folder_synced.assert_called_once_with(str(self.root / "new" / "bar" / ".iroh"), TOKEN)
        provider.ensure_folder_synced_for_game.assert_called_once()


if __name__ == "__main__":
    unittest.main()
