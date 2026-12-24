"""The topbar names a value for what its chart draws (LLNG-608)."""

from __future__ import annotations

import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "src" / "frontend" / "app"


class TrafficReadoutTests(unittest.TestCase):
    def test_disk_activity_has_its_own_number(self) -> None:
        self.assertIn('id="top-traffic-readout-disk"', (APP / "index.html").read_text(encoding="utf-8"))
        script = (APP / "app.js").read_text(encoding="utf-8")
        self.assertIn("el.topTrafficReadoutDisk.textContent = formatSpeed(current.disk_total_bps)", script)


if __name__ == "__main__":
    unittest.main()
