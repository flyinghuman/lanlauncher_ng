import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.core.platform.windows import library_folder_helper as helper
from src.core.platform.windows.adapter import WindowsPlatformAdapter


class LibraryFolderTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.adapter = WindowsPlatformAdapter()

    def test_missing_folder_is_created(self) -> None:
        target = self.root / "LAN"
        self.assertTrue(self.adapter.ensure_library_folder(str(target)).ok)
        self.assertTrue(target.is_dir())

    def test_refusal_is_told_apart(self) -> None:
        with mock.patch.object(Path, "mkdir", side_effect=PermissionError):
            result = self.adapter.ensure_library_folder(str(self.root / "LAN"))
        self.assertEqual(result.message, "library_folder_denied")

    def test_elevation_takes_only_a_drive_letter(self) -> None:
        for drive in ("", "CD", "C:\\Windows", "1"):
            self.assertEqual(self.adapter.create_library_folder_elevated(drive).message, "library_drive_missing")
        for argv in ([], ["C", "D"], ["C:\\"], ["..\\x"]):
            self.assertEqual(helper.main(argv), 2)
        self.assertEqual(str(helper.library_folder("d")), "D:\\LAN")

    def test_elevated_helper_creates_and_grants_without_following_links(self) -> None:
        with mock.patch.object(helper.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
            self.assertEqual(helper.create(self.root / "LAN"), 0)
        command = run.call_args.args[0]
        self.assertEqual(command[2:], ["/grant", "*S-1-5-32-545:(OI)(CI)M", "/L"])
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        try:
            (self.root / "link").symlink_to(elsewhere, target_is_directory=True)
        except OSError:
            self.skipTest("links need extra rights here")
        with mock.patch.object(helper.subprocess, "run") as run:
            self.assertEqual(helper.create(self.root / "link"), 3)
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
