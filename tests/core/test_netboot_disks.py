"""Disk and LAN folder detection of the netboot image (ADR-0008, LLNG-504)."""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[2] / "tools/netboot/overlay/usr/local/lib/llng-netboot/mount-disks.py"


def load():
    spec = importlib.util.spec_from_file_location("llng_mount_disks", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class MountDisksTests(unittest.TestCase):
    def setUp(self) -> None:
        self.module = load()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_the_lan_folder_is_recognised_by_its_content_or_name(self) -> None:
        (self.root / "Games" / "ng_provider").mkdir(parents=True)
        (self.root / "Other" / "locallansync").mkdir(parents=True)
        (self.root / "LAN").mkdir()
        (self.root / "Documents").mkdir()
        (self.root / ".hidden" / "ng_provider").mkdir(parents=True)
        found = sorted(Path(path).name for path in self.module.find_lan_folders(str(self.root)))
        self.assertEqual(found, ["Games", "LAN", "Other"])

    def test_a_disk_that_is_the_lan_folder_itself_counts(self) -> None:
        (self.root / "ng_provider").mkdir()
        self.assertEqual(self.module.find_lan_folders(str(self.root)), [str(self.root)])

    def test_one_folder_is_set_once_and_the_users_choice_is_kept(self) -> None:
        lan = self.root / "disk" / "LAN"
        lan.mkdir(parents=True)
        mine = self.root / "mine"
        mine.mkdir()
        settings = self.root / "data" / "settings.json"
        with patch.object(self.module, "SETTINGS", settings), patch.object(self.module.os, "chown"):
            self.assertEqual(self.module.update_settings([str(lan)]), "set")
            data = json.loads(settings.read_text(encoding="utf-8"))
            self.assertEqual(data["linux_install_path"], str(lan))
            self.assertTrue(data["library_path_initialized"])
            self.assertEqual(data["linux_windows_runtime"], "proton")
            # The player picks another folder: the next start must not override it.
            data["linux_install_path"] = str(mine)
            settings.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual(self.module.update_settings([str(lan)]), "kept")
            self.assertEqual(json.loads(settings.read_text(encoding="utf-8"))["linux_install_path"], str(mine))

    def test_a_vanished_choice_is_replaced_and_several_folders_are_not_guessed(self) -> None:
        settings = self.root / "settings.json"
        first, second = self.root / "a" / "LAN", self.root / "b" / "LAN"
        first.mkdir(parents=True)
        second.mkdir(parents=True)
        settings.write_text(json.dumps({"linux_install_path": str(self.root / "gone"), "library_path_initialized": True}), encoding="utf-8")
        with patch.object(self.module, "SETTINGS", settings), patch.object(self.module.os, "chown"):
            self.assertEqual(self.module.update_settings([str(first), str(second)]), "ask")
            self.assertEqual(self.module.update_settings([]), "kept")  # the suggestion above now exists
            settings.write_text(json.dumps({"linux_install_path": str(self.root / "gone"), "library_path_initialized": True}), encoding="utf-8")
            self.assertEqual(self.module.update_settings([str(first)]), "set")

    def test_the_wizard_gets_a_suggestion_when_nothing_is_decided(self) -> None:
        settings = self.root / "settings.json"
        first, second = self.root / "a" / "LAN", self.root / "b" / "LAN"
        with patch.object(self.module, "SETTINGS", settings), patch.object(self.module.os, "chown"):
            self.assertEqual(self.module.update_settings([str(first), str(second)]), "ask")
            data = json.loads(settings.read_text(encoding="utf-8"))
            self.assertEqual(data["linux_install_path"], str(first))
            self.assertNotIn("library_path_initialized", data)
            settings.unlink()
            self.assertEqual(self.module.update_settings([], "/run/media/llng/LANDISK"), "none")
            self.assertEqual(json.loads(settings.read_text(encoding="utf-8"))["linux_install_path"], "/run/media/llng/LANDISK")

    def test_mount_options_own_the_disk_for_the_player(self) -> None:
        self.assertEqual(self.module.mount_options("ntfs", True)[0], "ntfs3")
        self.assertIn("uid=1000", self.module.mount_options("ntfs", False)[1])
        self.assertTrue(self.module.mount_options("ext4", True)[1].startswith("ro"))
        self.assertEqual(self.module.safe_name({"label": "My Disk/../x"}), "My_Disk_.._x".strip("._"))


class ScriptSyntaxTests(unittest.TestCase):
    """The shell scripts of the image and the lab are not run by the suite; at least they must parse."""

    def test_scripts_parse(self) -> None:
        import shutil
        import subprocess

        repo = Path(__file__).resolve().parents[2]
        overlay = repo / "tools/netboot/overlay"
        shells = {
            "sh": [overlay / "usr/lib/initcpio/hooks/llng-netboot", overlay / "usr/lib/initcpio/install/llng-netboot",
                   overlay / "usr/local/lib/llng-netboot/release-net.sh"],
            "bash": [*(repo / "tools/netboot").glob("*.sh"), *(repo / "tools/lab/pxe").glob("*.sh"),
                     repo / "tools/scripts/build-netboot-deps.sh"],
        }
        for shell, files in shells.items():
            if shutil.which(shell) is None:
                continue
            for path in files:
                with self.subTest(path=path.name):
                    result = subprocess.run([shell, "-n", str(path)], capture_output=True, text=True, check=False)
                    self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
