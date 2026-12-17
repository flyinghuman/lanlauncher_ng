"""Tests for the automatic version bump and update publication helpers."""

from __future__ import annotations

import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path("tools/scripts/build_and_publish_update.py").resolve()
SPEC = importlib.util.spec_from_file_location("build_and_publish_update", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class BuildAndPublishUpdateTests(unittest.TestCase):
    def test_window_program_carries_the_launcher_version(self) -> None:
        version = Path("VERSION").read_text(encoding="utf-8").strip()
        cargo = Path("native/llng-window/Cargo.toml").read_text(encoding="utf-8")
        numeric = ".".join(str(int(part)) for part in version.split("."))
        self.assertEqual(re.search(r'^version = "([^"]+)"', cargo, re.M).group(1), numeric)
        manifest = json.loads(Path("tools/manifest.json").read_text(encoding="utf-8"))
        entry = next(tool for tool in manifest["tools"] if tool["name"] == "llng-window")
        self.assertEqual(entry["version"], version)
        notices = Path("vendor/licenses/llng-window/THIRD-PARTY-NOTICES.txt").read_text(encoding="utf-8")
        self.assertTrue(notices.startswith(f"llng-window {version} "))

    def test_window_program_rebuild_is_skipped_without_a_rust_toolchain(self) -> None:
        with patch.object(MODULE.shutil, "which", return_value=None), patch.object(MODULE.subprocess, "run") as run:
            self.assertFalse(MODULE.rebuild_window_program(MODULE.repo_root()))
        run.assert_not_called()

    def test_window_program_is_rebuilt_after_the_version_bump(self) -> None:
        with patch.object(MODULE.shutil, "which", return_value="/usr/bin/tool"), patch.object(MODULE.subprocess, "run") as run:
            self.assertTrue(MODULE.rebuild_window_program(MODULE.repo_root()))
        self.assertTrue(run.call_args.args[0][1].endswith("build-llng-window.sh"))

    def test_bump_patch_version(self) -> None:
        self.assertEqual(MODULE.bump_patch_version("0.7.841"), "0.7.842")
        self.assertEqual(MODULE.bump_patch_version("0.8.000"), "0.8.001")
        self.assertEqual(MODULE.bump_patch_version("0.7.999"), "0.8.000")

    def test_bump_patch_version_rejects_non_semver(self) -> None:
        with self.assertRaises(ValueError):
            MODULE.bump_patch_version("0.7")

    def test_dotenv_value_is_unquoted_and_process_environment_wins(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".env").write_text('LLNGUPDATEFOLDER="from-file"\n', encoding="utf-8")
            self.assertEqual(
                MODULE.resolve_update_folder(root, environ={"LLNGUPDATEFOLDER": "from-env"}),
                Path("from-env").resolve(),
            )

    def test_publish_artifacts_replaces_payload_and_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            target = root / "target"
            source.mkdir()
            payload = source / "lanlauncherng-update-1.0.1.zip"
            manifest = source / "update-manifest.json"
            payload.write_bytes(b"zip")
            manifest.write_text('{"version":"1.0.1"}\n', encoding="utf-8")
            published = MODULE.publish_artifacts(payload, manifest, target)
            self.assertEqual(
                [path.read_bytes() for path in published],
                [payload.read_bytes(), manifest.read_bytes()],
            )


if __name__ == "__main__":
    unittest.main()
