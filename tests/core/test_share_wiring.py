from __future__ import annotations

import unittest

from src.core.catalog.game_index import _parse_llng_distribution
from src.core.config.loader import _default_share_binary_path, _native_bundled_path
from src.core.sync.provider import NoopSyncProvider
from src.core.sync.router import DualSyncProviderRouter, _ProviderPair

TOKEN = "llng1:" + "0f" * 64


class ShareWiringTests(unittest.TestCase):
    def test_index_distribution_with_a_token(self) -> None:
        def parse(**distribution):
            return _parse_llng_distribution(
                {"schema_version": 1, "distribution": {"provider": "iroh", **distribution}}
            )

        self.assertEqual(
            parse(token=TOKEN, editable_files=["game.ini"]),
            ("iroh", TOKEN, "", ["game.ini"]),
        )
        self.assertIsNone(parse())
        self.assertIsNone(parse(token="llng1:short"))
        self.assertIsNone(parse(token=TOKEN, editable_files=["../x"]))

    def test_iroh_games_never_fall_back_to_another_provider(self) -> None:
        resilio, share = NoopSyncProvider(), NoopSyncProvider()

        def router(iroh):
            return DualSyncProviderRouter(
                _ProviderPair(resilio=resilio, iroh=iroh),
                default_provider_type="ouisync",
                resolve_game_provider_type=lambda _game: "iroh",
            )

        self.assertIs(router(share).provider_for_game("demo"), share)
        self.assertIsNot(router(None).provider_for_game("demo"), resilio)

    def test_another_providers_failure_is_not_hidden(self) -> None:
        class Removal(NoopSyncProvider):
            def __init__(self, result):
                self.result = result

            def remove_folder_sync_by_secret(self, secret):
                return self.result

        router = DualSyncProviderRouter(
            _ProviderPair(
                resilio=Removal((False, "resilio_api_unreachable")),
                iroh=Removal((True, "share_channel_not_found")),
            ),
            default_provider_type="resilio",
            resolve_game_provider_type=lambda _game: None,
        )
        self.assertEqual(
            router.remove_folder_sync_by_secret("secret"), (False, "resilio_api_unreachable")
        )

    def test_the_other_platforms_binary_is_never_used(self) -> None:
        self.assertEqual(
            _native_bundled_path(
                "vendor/bin/linux-x64/llng-share", _default_share_binary_path("windows")
            ),
            "vendor/bin/windows-amd64/llng-share.exe",
        )


if __name__ == "__main__":
    unittest.main()
