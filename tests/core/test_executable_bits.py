"""Files that are run on Linux are tracked as executable (LLNG-489)."""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path


class ExecutableBitTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("git") and Path(".git").exists(), "needs the Git checkout")
    def test_scripts_and_linux_programs_are_executable(self) -> None:
        listed = subprocess.run(
            ["git", "ls-files", "-s", "--", "*.sh", ".githooks/*", "vendor/bin/linux-x64/*"],
            capture_output=True, text=True, timeout=30, check=True,
        ).stdout.splitlines()
        self.assertTrue(listed)
        self.assertEqual([line.split("\t", 1)[1] for line in listed if not line.startswith("100755")], [])


if __name__ == "__main__":
    unittest.main()
