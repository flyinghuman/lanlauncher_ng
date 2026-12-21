"""The party image cache is shared by HTTP threads (LLNG-530)."""

from __future__ import annotations

import threading
import types
import unittest

from src.core.party.hub import PartyHub

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


class _FakeRelay:
    def download(self, kind: str, item_id: str):
        return PNG, "application/octet-stream"


class ImageCacheConcurrencyTests(unittest.TestCase):
    def test_concurrent_downloads_keep_the_cache_bounded_and_do_not_fail(self) -> None:
        # The unbound method only reads these attributes, so a stand-in hub is enough.
        fake = types.SimpleNamespace(
            role="client",
            relay=_FakeRelay(),
            _file_cache={},
            _file_cache_lock=threading.Lock(),
        )
        errors: list[BaseException] = []

        def worker(offset: int) -> None:
            try:
                for index in range(40):
                    found = PartyHub.download(fake, "food", f"item-{offset}-{index}")
                    self.assertEqual(found, (PNG, "image/png"))
            except BaseException as exc:  # noqa: BLE001 - reported to the test thread below
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(number,)) for number in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        self.assertEqual(errors, [])
        self.assertLessEqual(len(fake._file_cache), 32)  # noqa: SLF001 - the cache bound is the contract


if __name__ == "__main__":
    unittest.main()
