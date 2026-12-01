"""Tests for install script resolution."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from src.core.catalog.install_support import InstallSupport


class InstallSupportTests(unittest.TestCase):
    def test_install_script_resolution_with_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            win_dir = root / "windows"
            win_dir.mkdir(parents=True, exist_ok=True)
            fallback = win_dir / "install-game.ps1"
            fallback.write_text("Write-Host fallback", encoding="utf-8")

            support = InstallSupport(str(root))
            info = support.install_script_for("demo", "windows")
            self.assertTrue(info.exists)
            self.assertTrue(info.path.endswith("install-game.ps1"))

if __name__ == "__main__":
    unittest.main()
