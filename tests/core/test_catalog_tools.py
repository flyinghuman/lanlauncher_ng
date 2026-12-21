"""Catalog entries of kind "tool" (LLNG-501)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.core.catalog.metadata import GameMetadata, coerce_kind
from src.core.catalog.repository import CatalogRepository, ListQuery
from src.core.db.store import open_database


def _entry(game_id: str, **extra) -> GameMetadata:
    return GameMetadata(
        game_id=game_id,
        title=game_id,
        key="TOKEN" + game_id,
        game_provider_type="iroh",
        distribution_provider="iroh",
        **extra,
    )


class ToolKindTests(unittest.TestCase):
    def test_only_known_tool_types_make_a_tool(self) -> None:
        self.assertEqual(coerce_kind("tool", "netboot-image"), ("tool", "netboot-image"))
        self.assertEqual(coerce_kind("TOOL", " Netboot-Image "), ("tool", "netboot-image"))
        self.assertEqual(coerce_kind("tool", "unknown"), ("game", ""))
        self.assertEqual(coerce_kind("", "netboot-image"), ("game", ""))
        self.assertEqual(coerce_kind(None, None), ("game", ""))

    def test_tools_are_listed_apart_from_the_games(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = open_database(str(Path(tmp) / "catalog.db"))
            repo = CatalogRepository(db.connection)
            repo.reconcile_game_index_catalog(
                [
                    _entry("doom"),
                    _entry("netboot", kind="tool", tool_type="netboot-image"),
                ]
            )
            games = repo.list_games(ListQuery(page_size=0))
            tools = repo.list_games(ListQuery(page_size=0, kind="tool"))
            self.assertEqual([item["id"] for item in games["items"]], ["doom"])
            self.assertEqual([item["id"] for item in tools["items"]], ["netboot"])
            self.assertEqual(tools["items"][0]["kind"], "tool")
            self.assertEqual(tools["items"][0]["tool_type"], "netboot-image")
            self.assertEqual(games["items"][0]["kind"], "game")
            self.assertEqual(repo.tool_ids(), {"netboot"})
            db.connection.close()

    def test_an_entry_that_turns_into_a_tool_leaves_the_game_list(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = open_database(str(Path(tmp) / "catalog.db"))
            repo = CatalogRepository(db.connection)
            repo.reconcile_game_index_catalog([_entry("thing")])
            repo.reconcile_game_index_catalog([_entry("thing", kind="tool", tool_type="netboot-image")])
            self.assertEqual(repo.list_games(ListQuery(page_size=0))["items"], [])
            self.assertEqual(len(repo.list_games(ListQuery(page_size=0, kind="tool"))["items"]), 1)
            db.connection.close()


if __name__ == "__main__":
    unittest.main()
