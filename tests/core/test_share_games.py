"""Game actions for games distributed by llng-share (LLNG-467)."""

from __future__ import annotations

import json
import tarfile
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.core.catalog.game_index import ShareAccess
from src.core.config.loader import AppConfig
from src.core.catalog.repository import CatalogRepository
from src.core.db.store import open_database
from src.core.launcher.game_manager import GameActionResult, GameLifecycleManager
from src.core.catalog.install_support import InstallSupport
from src.core.platform.linux.adapter import LinuxPlatformAdapter
from src.core.service.app import Application
from src.core.sync.share_assets import copy_channel_assets
from src.core.sync.share_provider import ShareError, ShareSyncProvider

TOKEN = "llng1:" + "0f" * 64


class ShareGameActionTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.library = Path(temporary.name)
        self.app = Application(AppConfig(bind_port=0, library_path=temporary.name))
        self.addCleanup(self.app._server.server_close)
        self.game = {
            "game_provider_type": "iroh",
            "install_state": "missing",
            "installed_version": "",
        }
        self.repo = Mock()
        self.repo.get_game.return_value = self.game
        self.repo.current_install_state.side_effect = lambda _id: self.game["install_state"]
        self.app._state.repository = self.repo
        self.app._state.game_manager = Mock()
        self.provider = Mock(spec=ShareSyncProvider)
        self.provider.status.return_value = Mock(state="running")
        self.folder = self.library / "demo" / ".iroh"
        for name, value in (
            ("_share_provider", self.provider),
            ("_share_access", ShareAccess("demo", TOKEN, ("game.ini",))),
        ):
            patcher = patch.object(self.app, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_start_subscribes_into_the_hidden_folder(self) -> None:
        self.provider.ensure_folder_synced.return_value = (True, "ok")
        with patch.object(self.app, "_game_sync_status_payload", return_value={}):
            result = self.app._share_start("demo", self.game)
        self.assertTrue(result["ok"], result)
        self.provider.ensure_folder_synced.assert_called_once_with(str(self.folder), TOKEN)
        self.repo.set_install_state.assert_called_once_with("demo", "downloading", "")

    def test_install_unpacks_from_the_held_channel(self) -> None:
        self.folder.mkdir(parents=True)
        (self.folder / "metadata.json").write_text(json.dumps({"game_id": "demo"}))
        (self.folder / "game.ini").write_text("new")
        (self.folder / "game_start.sh").write_text("run")
        self.provider.run_with_held_folder.side_effect = lambda path, call: call(Path(path))
        manager = self.app._state.game_manager
        manager.install.return_value = GameActionResult(True, "install", "demo", "installed", {})

        result = self.app._share_run_install("demo", "install", print)

        self.assertTrue(result.ok, result)
        manager.install.assert_called_once_with(
            "demo", output_callback=print, archive_source_root=self.folder
        )
        self.assertEqual((self.folder.parent / "game.ini").read_text(), "new")
        self.assertEqual((self.folder.parent / "game_start.sh").read_text(), "run")

    def test_install_unpacks_the_archive_from_the_channel(self) -> None:
        self.folder.mkdir(parents=True)
        payload = self.library / "payload"
        payload.mkdir()
        (payload / "game.bin").write_bytes(b"game")
        with tarfile.open(self.folder / "demo.tar.gz", "w:gz") as archive:
            archive.add(payload / "game.bin", arcname="game.bin")
        (self.folder / "metadata.json").write_text(
            json.dumps({"game_id": "demo", "title": {"en": "Demo"}, "version": "2"})
        )
        database = open_database(str(self.library / "catalog.db"))
        self.addCleanup(database.connection.close)
        self.app._state.game_manager = GameLifecycleManager(
            repo=CatalogRepository(database.connection, metadata_root=self.library / "meta"),
            platform_adapter=LinuxPlatformAdapter(),
            install_support=InstallSupport(str(self.library / "scripts")),
            library_path=str(self.library),
            unrar_path="unrar",
            windows_drive_letter="D",
            windows_lan_root="LAN",
            linux_cmd_wrapper_path="wrapper.sh",
        )
        self.provider.run_with_held_folder.side_effect = lambda path, call: call(Path(path))
        self.provider.channel_status.return_value = {"revision": 3}

        result = self.app._share_run_install("demo", "install", lambda _line: None)

        self.assertTrue(result.ok, result)
        self.assertEqual((self.folder.parent / "local" / "game.bin").read_bytes(), b"game")
        self.assertEqual((self.folder / ".installed-revision").read_text(), "3")
        self.assertTrue((self.folder / "demo.tar.gz").is_file())

    def test_install_reports_why_the_channel_cannot_be_held(self) -> None:
        self.provider.run_with_held_folder.side_effect = ShareError("share_channel_incomplete")
        result = self.app._share_run_install("demo", "install", print)
        self.assertEqual((result.ok, result.message), (False, "share_install_interrupted"))
        self.provider.run_with_held_folder.side_effect = ShareError("share_binary_missing")
        result = self.app._share_run_install("demo", "install", print)
        self.assertEqual(result.message, "share_binary_missing")

    def test_an_update_waits_for_the_files_of_the_new_version(self) -> None:
        self.game.update(install_state="installed", needs_update=True)
        self.folder.mkdir(parents=True)
        (self.folder / ".installed-revision").write_text("7")
        self.provider.download_ready.return_value = True
        self.provider.channel_status.return_value = {"revision": 7}
        self.assertFalse(self.app._share_download_ready("demo", self.game))
        self.provider.check_for_update.assert_called_once_with(str(self.folder))
        self.provider.channel_status.return_value = {"revision": 8}
        self.assertTrue(self.app._share_download_ready("demo", self.game))

    def test_remove_downloaded_data_keeps_the_installed_game(self) -> None:
        self.game.update(install_state="installed", installed_version="1")
        self.folder.mkdir(parents=True)
        (self.folder / "demo.eti").write_bytes(b"x")
        (self.folder.parent / "local").mkdir()
        self.provider.remove_folder_sync.return_value = (True, "removed")

        with patch.object(self.app, "_installed_game_ready", return_value=True):
            result = self.app._share_remove_data("demo")

        self.assertTrue(result["ok"], result)
        self.assertFalse(self.folder.exists())
        self.assertTrue((self.folder.parent / "local").is_dir())
        self.repo.set_install_state.assert_called_once_with("demo", "installed", "1")

    def test_a_forgotten_wanted_download_is_asked_for_again(self) -> None:
        self.game["install_state"] = "downloading"
        self.provider.download_ready.return_value = False
        self.provider.channel_status.return_value = None
        self.assertFalse(self.app._share_download_ready("demo", self.game))
        self.provider.ensure_folder_synced.assert_called_once_with(str(self.folder), TOKEN)
        self.provider.download_ready.return_value = True
        self.assertTrue(self.app._share_download_ready("demo", self.game))

    def test_assets_of_another_game_are_refused(self) -> None:
        self.folder.mkdir(parents=True)
        (self.folder / "metadata.json").write_text(json.dumps({"game_id": "other"}))
        with self.assertRaisesRegex(ValueError, "share_game_id_mismatch"):
            copy_channel_assets(self.folder, self.folder.parent, game_id="demo")

    def test_game_index_is_read_as_soon_as_the_provider_folder_is_complete(self) -> None:
        item = {"game_id": "ng_provider", "sync_enabled": True, "game_key": TOKEN}
        self.provider.wanted.return_value = {"token": TOKEN}
        with (
            patch.object(self.app, "_provider_root_path", return_value=self.library / "ng_provider"),
            patch.object(self.app, "_extra_sync_items_read", return_value={"items": [item]}),
            patch.object(self.app, "_refresh_game_index_if_changed") as refresh,
            patch.object(self.app, "_remove_ouisync_leftovers") as cleanup,
        ):
            self.provider.download_ready.return_value = False
            self.app._share_watch_ng_provider()
            refresh.assert_not_called()
            self.provider.download_ready.return_value = True
            self.app._share_watch_ng_provider()
        refresh.assert_called_once()
        cleanup.assert_called_once()

    def test_the_server_hands_on_where_the_publisher_is(self) -> None:
        # LLNG-642: a client that cannot find the publisher itself learns its address.
        publisher = {"id": "ab" * 32, "addrs": ["192.0.2.7:4434"]}
        catalog = self.library / "locallansync" / ".iroh"
        self.provider.publishers_nearby.return_value = [publisher, {"id": "x", "addrs": ["nonsense"]}]
        self.provider.publish_folder.return_value = TOKEN
        self.app._share_publish_catalog()
        self.assertEqual(json.loads((catalog / "nearby.json").read_text()), [publisher])

        seed = {"id": "cd" * 32, "addrs": ["192.0.2.7:4433"]}
        access = {"server_id": "s", "catalog_token": TOKEN, "seeds": [seed]}
        self.provider.wanted.return_value = {"token": TOKEN}
        with patch.object(self.app, "_lan_pair_access_read", return_value=access):
            self.app._share_lan_catalog_cycle()
        self.provider.set_seeds.assert_called_with([seed, publisher])

    def test_only_publishers_of_wanted_channels_are_handed_on(self) -> None:
        nearby = [{"id": "ab" * 32, "addrs": ["192.0.2.7:4434"]}, {"id": "ee" * 32, "addrs": ["192.0.2.9:4433"]}]
        provider = SimpleNamespace(
            _wanted={"c": {"kind": "subscribe", "token": "llng1:" + "0f" * 32 + "ab" * 32}},
            _call=lambda command: {"nearby": nearby},
        )
        self.assertEqual(ShareSyncProvider.publishers_nearby(provider), nearby[:1])


if __name__ == "__main__":
    unittest.main()
