"""HUD look-and-feel preferences (LLNG-380): storage, validation and the /settings/ui route."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from src.core.config.loader import AppConfig
from src.core.service.app import Application
from src.core.service.settings_store import (
    SettingsStore,
    UserSettings,
    default_ui_preferences,
    normalize_ui_preferences,
)


def _settings(root: Path, **extra) -> UserSettings:
    return UserSettings(
        nickname="Tester",
        theme="dark",
        log_level="WARNING",
        auto_start_sync=True,
        library_path_initialized=True,
        windows_game_drive_letter="D",
        linux_install_path=str(root / "LAN"),
        **extra,
    )


class NormalizeUiPreferencesTests(unittest.TestCase):
    def test_defaults_enable_every_effect(self) -> None:
        defaults = default_ui_preferences()
        self.assertEqual(defaults["effects"], "high")
        self.assertEqual(defaults["accent"], "cyan")
        self.assertTrue(defaults["seasonal"])
        self.assertFalse(defaults["reduced_motion"])

    def test_merges_over_base_and_ignores_unknown_keys(self) -> None:
        result = normalize_ui_preferences({"effects": "low", "unknown": 1}, {"accent": "lime"})
        self.assertEqual((result["effects"], result["accent"]), ("low", "lime"))
        self.assertNotIn("unknown", result)

    def test_lenient_mode_drops_invalid_values(self) -> None:
        result = normalize_ui_preferences({"effects": "ultra", "sounds": 1}, {"sounds": False})
        self.assertEqual(result["effects"], "high")
        self.assertIs(result["sounds"], False)

    def test_strict_mode_rejects_invalid_values(self) -> None:
        for bad in ({"effects": "ultra"}, {"sounds": 1}, {"accent": None}, "high"):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "invalid_ui_preference"):
                normalize_ui_preferences(bad, strict=True)

    def test_settings_file_round_trip_and_full_save_keeps_preferences(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = SettingsStore(str(root / "settings.json"))
            current = _settings(root, ui_preferences=normalize_ui_preferences({"effects": "off"}))
            store.save(current)
            loaded = store.load(_settings(root))
            self.assertEqual(loaded.ui_preferences["effects"], "off")
            merged = store.merge_and_validate(loaded, {"nickname": "Other"})
            self.assertEqual(merged.ui_preferences["effects"], "off")

    def test_old_settings_file_without_preferences_gets_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "settings.json"
            path.write_text(json.dumps({"nickname": "A", "theme": "dark", "log_level": "INFO",
                                        "windows_game_drive_letter": "D", "linux_install_path": "/x"}), encoding="utf-8")
            loaded = SettingsStore(str(path)).load(_settings(root))
            self.assertEqual(loaded.ui_preferences, default_ui_preferences())


class UiPreferencesServiceTests(unittest.TestCase):
    def _app(self, root: Path) -> Application:
        app = Application(AppConfig(bind_port=0))
        app._state.platform_adapter = SimpleNamespace(platform_name=lambda: "linux")  # noqa: SLF001
        app._state.settings_store = SettingsStore(str(root / "settings.json"))  # noqa: SLF001
        app._state.user_settings = _settings(root)  # noqa: SLF001
        return app

    def test_update_saves_and_returns_preferences(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = self._app(root)
            try:
                result = app._ui_preferences_update({"ui_preferences": {"accent": "amber", "sounds": False}})  # noqa: SLF001
                bad = app._ui_preferences_update({"ui_preferences": {"accent": "pink"}})  # noqa: SLF001
            finally:
                app._server.server_close()  # noqa: SLF001
            self.assertTrue(result["ok"])
            self.assertEqual(result["settings"]["ui_preferences"]["accent"], "amber")
            stored = json.loads((root / "settings.json").read_text(encoding="utf-8"))
            self.assertEqual(stored["ui_preferences"]["accent"], "amber")
            self.assertIs(stored["ui_preferences"]["sounds"], False)
            self.assertEqual((bad["ok"], bad["message"]), (False, "invalid_ui_preference"))
            self.assertEqual(bad["settings"]["ui_preferences"]["accent"], "amber")

    def test_update_without_settings_reports_stable_key(self) -> None:
        app = Application(AppConfig(bind_port=0))
        try:
            result = app._ui_preferences_update({"ui_preferences": {}})  # noqa: SLF001
        finally:
            app._server.server_close()  # noqa: SLF001
        self.assertEqual((result["ok"], result["message"]), (False, "settings_unavailable"))


if __name__ == "__main__":
    unittest.main()
