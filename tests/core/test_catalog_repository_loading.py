"""First start: the placeholder tile for the repository that carries the game list."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.core.config.loader import AppConfig
from src.core.service.app import Application

APP_JS = Path("src/frontend/app/app.js")


class _Provider:
    def __init__(self, status: dict, materialization: dict | None = None) -> None:
        self._status = status
        self._materialization = materialization

    def folder_sync_status(self, folder: str) -> dict:
        return self._status

    def game_materialization_status(self, game_id: str) -> dict:
        return self._materialization or {}


class CatalogRepositoryLoadingTests(unittest.TestCase):
    def _status(self, provider: _Provider, *, index: bool = False) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            if index:
                (root / "update").mkdir()
                (root / "update" / "index.json").write_text("{}", encoding="utf-8")
            app = Application(AppConfig(bind_port=0))
            try:
                app._state.sync_provider = provider  # noqa: SLF001
                with (
                    patch.object(app, "_provider_root_path", return_value=root),
                    patch.object(app, "_sync_provider_for_game", return_value=provider),
                ):
                    return app._game_sync_status_payload("ng_provider")  # noqa: SLF001
            finally:
                app._server.server_close()  # noqa: SLF001

    def test_percentage_is_the_share_of_local_blocks(self) -> None:
        result = self._status(_Provider({"active": True, "progress_percent": 37, "repository_present": True}))
        self.assertTrue(result["ok"])
        self.assertEqual(result["progress_percent"], 37)
        self.assertFalse(result["index_available"])

    def test_materialization_progress_wins_while_it_runs(self) -> None:
        result = self._status(
            _Provider({"active": False, "progress_percent": 0}, {"phase": "syncing", "progress_percent": 64})
        )
        self.assertEqual(result["progress_percent"], 64)
        self.assertTrue(result["active"])

    def test_a_present_index_is_reported(self) -> None:
        result = self._status(_Provider({"progress_percent": 100}, {"phase": "complete"}), index=True)
        self.assertTrue(result["index_available"])
        self.assertEqual(result["progress_percent"], 100)

    def test_missing_provider_is_not_an_error(self) -> None:
        app = Application(AppConfig(bind_port=0))
        try:
            app._state.sync_provider = None  # noqa: SLF001
            result = app._game_sync_status_payload("ng_provider")  # noqa: SLF001
            self.assertTrue(result["ok"])
            self.assertEqual(result["progress_percent"], 0)
        finally:
            app._server.server_close()  # noqa: SLF001


class CatalogRepositoryLoadingFrontendTests(unittest.TestCase):
    def test_tile_shows_only_for_an_empty_catalog_with_default_filters(self) -> None:
        source = APP_JS.read_text(encoding="utf-8")
        self.assertIn("if (!items.length && catalogRepositoryLoadingVisible())", source)
        self.assertIn('!state.query && state.genreId === "all" && state.installed === "all"', source)
        self.assertIn('"/catalog/games/ng_provider/sync-status"', source)
        self.assertIn("`${percent} %`", source)
        # The game index arriving loads the catalog again.
        self.assertIn("loadCatalog().catch(() => {});", source.split("async function pollCatalogRepositoryLoading", 1)[1])


if __name__ == "__main__":
    unittest.main()
