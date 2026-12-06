from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.core.config.loader import AppConfig
from src.core.service.app import Application

RESILIO_SECRET = "BBTN36V3ZHH7BDVXVGKJJAH5K4DUL6JB7"


class GameProviderTypeTests(unittest.TestCase):
    """Legacy catalog entries without a provider type (LLNG-366)."""

    def _app(self, library: str | None = None) -> Application:
        config = AppConfig(bind_port=0, library_path=library) if library else AppConfig(bind_port=0)
        app = Application(config)
        self.addCleanup(app._server.server_close)
        app._state.repository = Mock()
        return app

    def _resolve(self, game: dict) -> str | None:
        app = self._app()
        app._state.repository.get_game.return_value = game
        return app._resolve_game_provider_type("demo")  # noqa: SLF001

    def test_empty_type_with_resilio_secret_is_resilio(self) -> None:
        self.assertEqual(
            self._resolve({"key": RESILIO_SECRET, "game_provider_type": ""}), "resilio"
        )

    def test_empty_type_without_resilio_secret_keeps_ouisync_default(self) -> None:
        self.assertEqual(self._resolve({"key": "0AD", "game_provider_type": ""}), "ouisync")

    def test_explicit_type_wins_over_key(self) -> None:
        self.assertEqual(
            self._resolve({"key": RESILIO_SECRET, "game_provider_type": "ouisync"}),
            "ouisync",
        )

    def test_metadata_type_is_used_when_entry_type_is_empty(self) -> None:
        self.assertEqual(
            self._resolve(
                {
                    "key": RESILIO_SECRET,
                    "game_provider_type": "",
                    "metadata": {"catalog": {"game_provider_type": "ouisync"}},
                }
            ),
            "ouisync",
        )

    def test_sync_start_of_legacy_resilio_game_uses_resilio_and_logs(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            app = self._app(temporary)
            app._state.repository.get_game.return_value = {
                "key": RESILIO_SECRET,
                "game_provider_type": "",
                "installed_version": "",
            }
            app._state.repository.current_install_state.return_value = "missing"
            app._state.sync_provider = Mock()
            app._state.sync_provider.ensure_folder_synced_for_game.return_value = (True, "ok")
            with (
                patch.object(app, "_is_game_disabled", return_value=False),
                patch.object(app, "_lan_mode", return_value="standalone"),
                patch.object(app, "_effective_library_path", return_value=temporary),
                patch.object(app, "_game_sync_status_payload", return_value={}),
                self.assertLogs("src.core.service.app", level="INFO") as logs,
            ):
                result = app._game_sync_start("blur")  # noqa: SLF001

            self.assertTrue(result["ok"])
            app._state.sync_provider.ensure_folder_synced_for_game.assert_called_once_with(
                "blur", str(Path(temporary) / "blur"), RESILIO_SECRET, "resilio"
            )
            app._state.sync_provider.start_game_materialization.assert_not_called()
            self.assertTrue(
                any(
                    "game_sync_start game_id=blur provider=resilio ok=True" in line
                    for line in logs.output
                ),
                logs.output,
            )

    def test_failed_sync_start_is_logged_with_reason(self) -> None:
        app = self._app()
        app._state.repository.get_game.return_value = {
            "key": "0AD",
            "game_provider_type": "ouisync",
        }
        app._state.sync_provider = Mock()
        app._state.game_index_store = Mock()
        app._state.game_index_store.ouisync_repository_access.return_value = None
        with (
            patch.object(app, "_is_game_disabled", return_value=False),
            patch.object(app, "_lan_mode", return_value="standalone"),
            self.assertLogs("src.core.service.app", level="WARNING") as logs,
        ):
            result = app._game_sync_start("0ad")  # noqa: SLF001

        self.assertFalse(result["ok"])
        self.assertTrue(
            any(
                "game_sync_start game_id=0ad provider=ouisync ok=False "
                "message=ouisync_catalog_access_unavailable" in line
                for line in logs.output
            ),
            logs.output,
        )


if __name__ == "__main__":
    unittest.main()
