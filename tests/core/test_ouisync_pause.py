"""Stopping a busy Ouisync repository (LLNG-442)."""

from __future__ import annotations

import asyncio
import tempfile
import threading
import unittest
from pathlib import Path

from src.core.sync.ouisync_provider import OuisyncSyncProvider


class _Repository:
    def __init__(self) -> None:
        self.release = threading.Event()
        self.calls: list[str] = []

    async def set_sync_enabled(self, enabled: bool) -> None:
        while not self.release.is_set():
            await asyncio.sleep(0.01)
        self.calls.append(f"enabled={enabled}")

    async def close(self) -> None:
        self.calls.append("closed")


class OuisyncPauseTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.provider = OuisyncSyncProvider(
            binary_path="ouisync",
            config_dir=str(self.root),
            log_path=str(self.root / "ouisync.log"),
            request_timeout_seconds=0.1
        )
        self.provider._start_event_loop()
        self.addCleanup(self.provider._stop_event_loop)
        self.repository = _Repository()

        async def find(path=None, info_hash=""):
            return self.repository

        self.provider._find_repository = find

    def _settle(self) -> None:
        self.provider._submit(asyncio.sleep(0.05), timeout=2)

    def test_a_slow_pause_is_accepted_and_finishes_in_the_background(self) -> None:
        result = self.provider.pause_folder_sync(str(self.root / "demo"))
        self.assertEqual(result, (True, "ouisync_repository_pause_pending"))
        self.repository.release.set()
        self._settle()
        self.assertEqual(self.repository.calls, ["enabled=False", "closed"])
        self.assertEqual(self.provider._pending_pauses, {})

    def test_a_new_start_cancels_a_pause_that_is_still_running(self) -> None:
        folder = str(self.root / "demo")
        self.provider.pause_folder_sync(folder)
        self.provider._abort_pending_pause(self.provider._repository_path(folder))
        self.repository.release.set()
        self._settle()
        self.assertEqual(self.repository.calls, [])

    def test_enabling_the_repository_again_cancels_the_pending_pause(self) -> None:
        folder = str(self.root / "demo")
        self.provider.pause_folder_sync(folder)
        self.provider._register_store_dir = lambda _path: None
        async def enable_only(enabled: bool) -> None:
            self.repository.calls.append(f"enabled={enabled}")

        pending = next(iter(self.provider._pending_pauses.values()))
        self.repository.set_sync_enabled = enable_only
        self.assertTrue(self.provider.ensure_folder_synced(folder, "token")[0])
        self._settle()
        self.assertTrue(pending.cancelled())
        self.assertEqual(self.repository.calls, ["enabled=True"])

    def test_the_pause_callback_does_not_need_the_provider_lock(self) -> None:
        self.provider.pause_folder_sync(str(self.root / "demo"))
        with self.provider._lock:
            self.repository.release.set()
            self._settle()
        self.assertEqual(self.provider._pending_pauses, {})

    def test_a_quick_pause_reports_paused(self) -> None:
        self.repository.release.set()
        result = self.provider.pause_folder_sync(str(self.root / "demo"))
        self.assertEqual(result, (True, "ouisync_repository_paused"))


if __name__ == "__main__":
    unittest.main()
