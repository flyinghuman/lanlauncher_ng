import os
import unittest
from pathlib import Path

from src.core.sync.ouisync_orphans import ProcessEntry, find_orphans, reap_orphaned_ouisync

BINARY = Path("vendor/bin/linux-x64/ouisync").resolve()


class OuisyncOrphanTests(unittest.TestCase):
    def test_only_own_binary_without_living_parent_is_an_orphan(self) -> None:
        own = os.getpid()
        entries = [
            ProcessEntry(10, 999, str(BINARY)),  # parent 999 is gone -> orphan
            ProcessEntry(11, 20, str(BINARY)),  # parent 20 alive -> belongs to a launcher
            ProcessEntry(20, 1, "/usr/bin/python"),
            ProcessEntry(1, 0, "/sbin/init"),
            ProcessEntry(12, 999, "/usr/bin/other"),  # foreign image
            ProcessEntry(13, own, str(BINARY)),  # our own child
            ProcessEntry(14, 998, ""),  # unreadable image
        ]
        self.assertEqual(find_orphans(BINARY, entries, own), [10])

    def test_reap_kills_orphans_and_survives_errors(self) -> None:
        killed: list[int] = []

        def kill(pid: int) -> None:
            if pid == 2:
                raise OSError("denied")
            killed.append(pid)

        entries = [
            ProcessEntry(1, 900, str(BINARY)),
            ProcessEntry(2, 901, str(BINARY)),
            ProcessEntry(3, 902, str(BINARY)),
        ]
        ended = reap_orphaned_ouisync(BINARY, list_processes=lambda: entries, kill=kill)
        self.assertEqual(ended, [1, 3])
        self.assertEqual(killed, [1, 3])

    def test_scan_failure_does_not_block_start(self) -> None:
        def broken() -> list[ProcessEntry]:
            raise RuntimeError("boom")

        self.assertEqual(reap_orphaned_ouisync(BINARY, list_processes=broken, kill=lambda p: None), [])

    @unittest.skipUnless(os.name == "posix", "needs /proc")
    def test_linux_listing_sees_this_process(self) -> None:
        from src.core.sync.ouisync_orphans import _list_linux

        pids = {entry.pid for entry in _list_linux()}
        self.assertIn(os.getpid(), pids)


if __name__ == "__main__":
    unittest.main()
