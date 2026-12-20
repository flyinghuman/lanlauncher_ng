"""Fill level of the library drive and the warning before installing (LLNG-495/496)."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from src.core.service.app import library_disk_usage

APP = Path(__file__).resolve().parents[2] / "src" / "frontend" / "app"

SCRIPT = """
const assert = require("node:assert");
const D = require(process.argv[1]);
assert.equal(D.fill({}), null);
const drive = D.fill({ library_total_bytes: 100 * D.GIB, library_free_bytes: 25 * D.GIB });
assert.equal(drive.percent, 75);
assert.equal(D.needed(10, 0, { download: true, extract: true }), 20 * D.GIB);
assert.equal(D.needed(10, 100, { download: true, extract: true }), 10 * D.GIB);
assert.equal(D.needed(10, 50, { download: true, extract: false }), 5 * D.GIB);
assert.ok(D.shortfall(drive, 26 * D.GIB));
assert.ok(!D.shortfall(drive, 25 * D.GIB));
assert.ok(!D.shortfall(null, 26 * D.GIB));
"""


class DiskSpaceTests(unittest.TestCase):
    def test_usage_of_a_folder_that_does_not_exist_yet_is_that_of_its_drive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            usage = library_disk_usage(Path(tmp) / "not" / "there")
        self.assertGreater(usage["library_total_bytes"], 0)
        self.assertLessEqual(usage["library_free_bytes"], usage["library_total_bytes"])

    def test_an_unreadable_drive_reports_nothing(self) -> None:
        self.assertEqual(library_disk_usage(""), {})

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_estimate(self) -> None:
        result = subprocess.run(
            ["node", "-e", SCRIPT, str((APP / "disk-space.js").resolve())],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_page_loads_the_module_before_the_app(self) -> None:
        html = (APP / "index.html").read_text(encoding="utf-8")
        self.assertLess(html.index('src="/app/disk-space.js"'), html.index('src="/app/app.js"'))


if __name__ == "__main__":
    unittest.main()
