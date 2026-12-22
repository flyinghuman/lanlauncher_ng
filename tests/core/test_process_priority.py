"""The transfer program yields the drive and the processor to the launcher (LLNG-542)."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from unittest.mock import patch

from src.core.sync import process_priority


class ProcessPriorityTests(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "nice values are a POSIX concept")
    def test_the_child_gets_a_higher_nice_value(self) -> None:
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        self.addCleanup(child.kill)
        before = os.getpriority(os.PRIO_PROCESS, child.pid)
        process_priority.lower(child)
        self.assertEqual(os.getpriority(os.PRIO_PROCESS, child.pid), min(19, before + process_priority.NICE_INCREMENT))

    def test_a_refusal_is_not_an_error(self) -> None:
        child = subprocess.Popen([sys.executable, "-c", "pass"])
        child.wait()
        with patch.object(process_priority, "_lower_posix", side_effect=PermissionError), \
                patch.object(process_priority, "_lower_windows", side_effect=PermissionError):
            process_priority.lower(child)  # must not raise

    def test_windows_starts_the_child_below_normal(self) -> None:
        with patch("os.name", "nt"):
            self.assertEqual(process_priority.creation_flags(), process_priority.BELOW_NORMAL_PRIORITY_CLASS)
        with patch("os.name", "posix"):
            self.assertEqual(process_priority.creation_flags(), 0)


if __name__ == "__main__":
    unittest.main()
