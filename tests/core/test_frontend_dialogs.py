"""Questions and notices use LLNG's own dialogs (LLNG-616)."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2] / "src" / "frontend"


class DialogTests(unittest.TestCase):
    def sources(self):
        for path in sorted(FRONTEND.rglob("*.js")):
            if path.name != "dialog.js":
                yield path, path.read_text(encoding="utf-8")

    def test_no_browser_boxes(self) -> None:
        native = re.compile(r"(?:window\.|(?<![\w.]))(?:confirm|alert|prompt)\s*\(")
        for path, source in self.sources():
            code = [line for line in source.splitlines() if not line.lstrip().startswith(("//", "*"))]
            self.assertEqual([], [line.strip() for line in code if native.search(line)], path.name)

    def test_every_question_is_awaited(self) -> None:
        """Without await the answer is a promise, which counts as yes: the delete would run unasked."""
        call = re.compile(r"(?<![\w.])(?:askConfirm|confirmDriveSpace|ask|window\.LLNGDialog\.(?:confirm|prompt))\s*\(")
        allowed = re.compile(r"(?:await |return |=> |\? |function )$")
        found = 0
        for path, source in self.sources():
            if path.name not in {"app.js", "controls.js", "colony-ui.js"}:
                continue
            for match in call.finditer(source):
                found += 1
                before = source[: match.start()]
                self.assertRegex(before[before.rfind("\n") + 1 :], allowed, f"{path.name}:{before.count(chr(10)) + 1}")
        self.assertGreater(found, 20)


if __name__ == "__main__":
    unittest.main()
