"""The runner that spreads the test files over all cores (LLNG-645)."""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from tools.scripts.run_tests import main

CASE = """import unittest
class Case(unittest.TestCase):
    def test_it(self):
        {body}
"""


class RunTestsTests(unittest.TestCase):
    def _run(self, **bodies: str) -> tuple[int, str]:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "tests"
            folder.mkdir()
            (folder / "__init__.py").write_text("")
            for name, body in bodies.items():
                (folder / f"test_{name}.py").write_text(CASE.format(body=body))
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(["--root", tmp, "-j", "2"])
            return code, output.getvalue()

    def test_all_files_are_run_and_counted(self) -> None:
        code, output = self._run(one="pass", two="self.skipTest('no')")
        self.assertEqual(code, 0, output)
        self.assertIn("Ran 2 tests", output)
        self.assertIn("OK (skipped=1)", output)

    def test_one_failing_file_fails_the_run_and_is_shown(self) -> None:
        code, output = self._run(one="pass", two="self.fail('broken here')")
        self.assertEqual(code, 1)
        self.assertIn("broken here", output)
        self.assertIn("FAILED files: tests.test_two", output)


if __name__ == "__main__":
    unittest.main()
