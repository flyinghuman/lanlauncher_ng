"""Tests for sync provider factory selection."""

from __future__ import annotations

import unittest

from src.core.config.loader import AppConfig
from src.core.sync.factory import create_sync_provider
from src.core.sync.resilio_provider import ResilioSyncProvider
from src.core.sync.share_provider import ShareSyncProvider


class SyncFactoryTests(unittest.TestCase):
    def test_removed_providers_select_llng_share(self) -> None:
        for name in ("ouisync", "syncthing", "iroh"):
            provider = create_sync_provider(AppConfig(sync_provider=name))
            self.assertIsInstance(provider, ShareSyncProvider)

    def test_creates_llng_share_by_default(self) -> None:
        self.assertIsInstance(create_sync_provider(AppConfig()), ShareSyncProvider)

    def test_creates_resilio_when_selected(self) -> None:
        provider = create_sync_provider(AppConfig(sync_provider="resilio"))

        self.assertIsInstance(provider, ResilioSyncProvider)


if __name__ == "__main__":
    unittest.main()
