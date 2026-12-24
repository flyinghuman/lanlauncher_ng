"""What Ouisync left behind goes away once llng-share works (LLNG-467)."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from src.core.service.ouisync_cleanup import SYSTEM_ATTEMPTS, OuisyncCleanup, windows_script


class OuisyncCleanupTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.data, self.library = self.root / "data", self.root / "library"
        for path in (self.data / "ouisync", self.data / "logs", self.library / "demo" / "local",
                     self.library / "demo" / ".ouisync"):
            path.mkdir(parents=True)
        (self.data / "ouisync" / "config.json").write_text("{}")
        (self.data / "logs" / "ouisync.log").write_text("x")
        (self.library / "demo" / ".ouisync" / "demo.ouisyncdb").write_text("x")
        (self.library / "demo" / "local" / "game").write_text("x")
        self.scripts: list[str] = []
        self.answer = 0

    def cleanup(self, *, windows: bool = False) -> OuisyncCleanup:
        def elevate(script: str, _directory: Path) -> int:
            self.scripts.append(script)
            return self.answer

        return OuisyncCleanup(self.data, self.data / "share", self.root,
                              windows=windows, port=4433, elevate=elevate)

    def test_lan_mode_of_ouisync_is_taken_over_once(self) -> None:
        def cleanup(windows: bool = True) -> OuisyncCleanup:
            return OuisyncCleanup(self.data, self.data / "share", self.root, windows=windows,
                                  port=4433, lan_rules=lambda: True)

        self.assertTrue(cleanup().was_lan_only())
        self.assertFalse(cleanup(windows=False).was_lan_only())
        (self.data / "share").mkdir()
        (self.data / "share" / "network").write_text("n0")
        self.assertFalse(cleanup().was_lan_only())

    def test_old_data_goes_and_installed_games_stay(self) -> None:
        external = self.root / "storage"
        (external / "demo" / ".ouisync").mkdir(parents=True)
        self.cleanup().run(self.library, [external])
        self.assertFalse((self.data / "ouisync").exists())
        self.assertFalse((self.data / "logs" / "ouisync.log").exists())
        self.assertFalse((self.library / "demo" / ".ouisync").exists())
        self.assertFalse((external / "demo").exists())
        self.assertTrue((self.library / "demo" / "local" / "game").is_file())
        self.assertEqual(self.scripts, [])

    @unittest.skipUnless(os.name == "posix", "creating links needs no privilege on POSIX")
    def test_links_are_removed_without_their_content(self) -> None:
        content = self.root / "content"
        content.mkdir()
        (content / "keep").write_text("x")
        mount = self.library / "demo" / "ouisyncmount"
        mount.mkdir()
        (mount / "link").symlink_to(content, target_is_directory=True)
        (mount / "dead").symlink_to(self.root / "gone")
        self.cleanup().run(self.library, [])
        self.assertFalse(os.path.lexists(mount))
        self.assertTrue((content / "keep").is_file())

    def test_nothing_happens_where_ouisync_never_was(self) -> None:
        (self.data / "ouisync" / "config.json").unlink()
        (self.data / "ouisync").rmdir()
        self.cleanup(windows=True).run(self.library, [])
        self.cleanup(windows=True).run_system()
        self.assertTrue((self.library / "demo" / ".ouisync").exists())
        self.assertEqual(self.scripts, [])

    def test_windows_asks_once_per_start_until_it_worked(self) -> None:
        self.answer = 1
        cleanup = self.cleanup(windows=True)
        cleanup.run_system()
        cleanup.run_system()
        self.assertEqual(len(self.scripts), 1)
        for _ in range(SYSTEM_ATTEMPTS + 2):
            self.cleanup(windows=True).run_system()
        self.assertEqual(len(self.scripts), SYSTEM_ATTEMPTS)

    def test_windows_is_done_after_success(self) -> None:
        self.cleanup(windows=True).run_system()
        self.cleanup(windows=True).run(self.library, [])
        self.cleanup(windows=True).run_system()
        self.assertEqual(len(self.scripts), 1)

    def test_windows_script_removes_dokan_and_swaps_the_firewall_rules(self) -> None:
        script = windows_script(Path("app's"), 4433)
        for part in ("Dokan Library 2.3.0*", "'/x'", "ouisync.exe", "llng-share.exe",
                     "localport=4433", "localport=28384", "localport=28385", "localport=28386", "localport=28387", "app''s"):
            self.assertIn(part, script)


if __name__ == "__main__":
    unittest.main()
