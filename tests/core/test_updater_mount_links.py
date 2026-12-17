"""A dead Ouisync mount link must not stop an update (LLNG-452)."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from src.core.sync.ouisync_provider import OuisyncSyncProvider

WINDOWS_UPDATER = Path("scripts/wrappers/windows/llng-updater.ps1")


def _tree(root: Path) -> tuple[Path, Path]:
    """A mounts folder with one dead link and one link to real content."""
    mounts = root / "data" / "ouisync" / "mounts"
    mounts.mkdir(parents=True)
    content = root / "content"
    content.mkdir()
    (content / "keep.txt").write_text("keep", encoding="utf-8")
    (mounts / "dead").symlink_to(root / "gone", target_is_directory=True)
    return mounts, content


@unittest.skipUnless(os.name == "posix", "creating links needs no privilege on POSIX")
class DeadMountLinkTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_provider_removes_dead_links_only(self) -> None:
        mounts, content = _tree(self.root)
        (mounts / "live").symlink_to(content, target_is_directory=True)
        provider = OuisyncSyncProvider(
            binary_path="ouisync",
            config_dir=str(self.root / "data" / "ouisync"),
            log_path=str(self.root / "ouisync.log"),
            repo_root=str(self.root),
            orphan_reaper=lambda _path: None,
        )
        provider._remove_dead_mount_links()
        self.assertFalse(os.path.lexists(mounts / "dead"))
        self.assertTrue((mounts / "live" / "keep.txt").is_file())

    def test_provider_removes_a_mounts_folder_that_is_a_dead_link(self) -> None:
        (self.root / "data" / "ouisync").mkdir(parents=True)
        mounts = self.root / "data" / "ouisync" / "mounts"
        mounts.symlink_to(self.root / "gone", target_is_directory=True)
        provider = OuisyncSyncProvider(
            binary_path="ouisync",
            config_dir=str(self.root / "data" / "ouisync"),
            log_path=str(self.root / "ouisync.log"),
            repo_root=str(self.root),
            orphan_reaper=lambda _path: None,
        )
        provider._remove_dead_mount_links()
        self.assertFalse(os.path.lexists(mounts))

    @unittest.skipUnless(shutil.which("pwsh"), "needs PowerShell")
    def test_windows_updater_removes_links_but_not_their_content(self) -> None:
        mounts, content = _tree(self.root)
        (mounts / "live").symlink_to(content, target_is_directory=True)
        script = WINDOWS_UPDATER.read_text(encoding="utf-8-sig")
        start = script.index("function Remove-MountLinks(")
        function = script[start:script.index("function Copy-PreservedPath(", start)]
        command = function + f"Remove-MountLinks '{self.root}'"
        subprocess.run(["pwsh", "-NoProfile", "-Command", command], check=True, capture_output=True)
        self.assertEqual(os.listdir(mounts), [])
        self.assertTrue((content / "keep.txt").is_file())


if __name__ == "__main__":
    unittest.main()
