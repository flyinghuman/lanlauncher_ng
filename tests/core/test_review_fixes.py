"""Regression tests for the findings of the full code review (LLNG-603)."""

from __future__ import annotations

import hashlib
import os
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.core.catalog.scanner import InstallStateScanner
from src.core.config.loader import AppConfig
from src.core.db import migrations, rollback
from src.core.db.store import open_database
from src.core.party.hosting import make_ticket, read_ticket
from src.core.party.identity import PartyClient
from src.core.service.app import Application
from src.core.service.launcher_site import build_snapshot_from_ini
from src.core.service.settings_store import SettingsStore, UserSettings


def _settings(**changes: object) -> UserSettings:
    values = {"nickname": "Tester", "theme": "dark", "log_level": "WARNING", "auto_start_sync": True,
              "library_path_initialized": True, "windows_game_drive_letter": "D",
              "linux_install_path": "/srv/lan", "linux_windows_runtime": "wine"}
    return UserSettings(**{**values, **changes})


class CatalogAndStorageTests(unittest.TestCase):
    def test_a_percent_sign_in_a_version_file_is_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "game").mkdir()
            (Path(tmp) / "game" / "version.ini").write_text("[version]\nlocal = 100%\n", encoding="utf-8")
            scanner = InstallStateScanner(mock.Mock(), tmp)
            self.assertEqual(scanner._installed_version("game"), "100%")  # noqa: SLF001

    def test_nicknames_lose_shell_characters(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = SettingsStore(str(Path(tmp) / "settings.json"))
            merged = store.merge_and_validate(_settings(), {"nickname": 'x" & calc | ^%PATH%'})
            for character in '"&|<>^%':
                self.assertNotIn(character, merged.nickname)

    def test_a_broken_settings_file_is_kept_aside(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text('{"nickname": "trunc', encoding="utf-8")
            defaults = _settings()
            self.assertEqual(SettingsStore(str(path)).load(defaults), defaults)
            self.assertTrue(path.with_name("settings.json.corrupt").is_file())

    def test_backups_of_the_same_second_do_not_overwrite_each_other(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = str(Path(tmp) / "app.db")
            open_database(db_path).connection.close()
            with mock.patch.object(rollback.time, "strftime", return_value="20260101-000000"):
                first, second = rollback.create_db_backup(db_path), rollback.create_db_backup(db_path)
            self.assertNotEqual(first, second)

    def test_a_failing_migration_leaves_no_half_step_behind(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            connection = sqlite3.connect(str(Path(tmp) / "app.db"))
            self.addCleanup(connection.close)
            steps = {1: ["CREATE TABLE a (x)"], 2: ["ALTER TABLE a ADD COLUMN y", "THIS IS NOT SQL"]}
            with mock.patch.object(migrations, "MIGRATION_SQL", steps), mock.patch.object(migrations, "SCHEMA_VERSION", 2):
                with self.assertRaises(sqlite3.OperationalError):
                    migrations.apply_migrations(connection)
                self.assertEqual([row[1] for row in connection.execute("PRAGMA table_info(a)")], ["x"])
                steps[2].pop()
                self.assertEqual(migrations.apply_migrations(connection), 2)

    def test_launcher_ini_cannot_bring_script_links(self) -> None:
        for bad in ("javascript:1/alert(1)", "javascript:0?0:alert(1)", "data:1"):
            self.assertEqual(build_snapshot_from_ini("lan_url{\n%s\n}\n" % bad, "http://lan/x", 0.0).links, [], bad)
        kept = build_snapshot_from_ini("lan_url{\nlauncher.lan:8080/page\n}\n", "http://lan/x", 0.0).links
        self.assertEqual([link["url"] for link in kept], ["launcher.lan:8080/page"])
        ini = "lan_url{\njavascript:alert(1)\n}\nlink_1{\nFiles|file:///etc/passwd\n}\nlink_2{\nSite|https://example.org\n}\n"
        links = build_snapshot_from_ini(ini, "http://lan/launcher.ini", 0.0).links
        self.assertEqual([link["url"] for link in links], ["https://example.org"])


class ApplicationRequestTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.app = Application(AppConfig(bind_port=0))

    def test_prefix_dependencies_refuse_a_folder_outside_the_library(self) -> None:
        for game_id in ("..", "../other", "a/b"):
            result = self.app._manage_game_prefix_wine_dependencies(game_id, {})  # noqa: SLF001
            self.assertEqual(result["message"], "invalid_game_id", game_id)

    def test_a_rejected_settings_change_does_not_stay(self) -> None:
        store = SettingsStore(str(self.root / "settings.json"))
        before = _settings()
        store.save(before)
        self.app._state.settings_store = store  # noqa: SLF001
        self.app._state.user_settings = before  # noqa: SLF001
        with mock.patch.object(self.app, "_validate_linux_runtime_settings", return_value="linux_proton_path_invalid"):
            result = self.app._settings_update({"nickname": "Other"})  # noqa: SLF001
        self.assertFalse(result["ok"])
        self.assertEqual(self.app._state.user_settings, before)  # noqa: SLF001
        self.assertEqual(store.load(_settings(nickname="Default")).nickname, "Tester")

    def test_a_local_game_size_must_be_a_number(self) -> None:
        self.app._state.database = self.app._state.repository = mock.Mock()  # noqa: SLF001
        for size in ("nan", "inf", -1):
            item = {"game_id": "demo", "title_en": "Demo", "size_gb": size}
            result = self.app._local_game_settings_update({"item": item})  # noqa: SLF001
            self.assertEqual(result["message"], "local_game_size_invalid", size)


class TicketTests(unittest.TestCase):
    def test_a_signature_with_other_characters_is_just_invalid(self) -> None:
        key = hashlib.sha256(b"key").digest()
        ticket = make_ticket(key, host="h", client=PartyClient("c", "n"), manager=False, expires=100)
        self.assertIsNotNone(read_ticket(key, ticket, host="h", now=1))
        self.assertIsNone(read_ticket(key, ticket.partition(".")[0] + ".ü", host="h", now=1))


@unittest.skipUnless(os.name == "posix", "Linux wrapper test requires POSIX shell")
class UpdaterChecksumTests(unittest.TestCase):
    def test_no_payload_is_installed_without_a_checksum(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "manifest.json").write_text("{}", encoding="utf-8")
            (root / "payload.tar").write_bytes(b"")
            for payload, checksum, code in (("payload.tar", "", 6), (".", "0" * 64, 4)):
                result = subprocess.run(
                    ["sh", str(Path.cwd() / "scripts/wrappers/linux/llng-updater.sh"),
                     "--manifest-path", str(root / "manifest.json"), "--payload-path", str(root / payload),
                     "--payload-sha256", checksum, "--repo-root", str(root)],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
