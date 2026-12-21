"""Jukebox search (LLNG-531): the matching sits between two markers in app.js and runs here under Node."""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path

APP_JS = Path("src/frontend/app/app.js")


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class JukeboxSearchTests(unittest.TestCase):
    def run_script(self, body: str) -> None:
        source = APP_JS.read_text(encoding="utf-8")
        start = source.index("// jukebox-search-begin")
        code = source[start : source.index("// jukebox-search-end", start)]
        script = "const assert = require('node:assert/strict');\n" + code + "\n(() => {\n" + body + "\n})();"
        result = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_all_words_must_match_ignoring_case_accents_and_extension(self) -> None:
        self.run_script(r'''
const files = [
  {id: "1", name: "Daft Punk - Around the World.mp3"},
  {id: "2", name: "Beyoncé - Halo.flac"},
  {id: "3", name: "Around.ogg"},
  {id: "4", name: "world music mix.mp3"},
];
const names = (query) => jukeboxMatches(files, query).map((file) => file.id);
assert.deepEqual(names(""), [], "an empty query lists nothing");
assert.deepEqual(names("   "), []);
assert.deepEqual(names("AROUND world"), ["1"], "every word, any case");
assert.deepEqual(names("beyonce"), ["2"], "accents do not matter");
assert.deepEqual(names("mp3"), [], "the extension is not searched");
assert.deepEqual(names("xyz"), []);
// Names that start with the first word come first, then shorter names.
assert.deepEqual(names("world"), ["4", "1"]);
assert.deepEqual(names("around"), ["3", "1"]);
''')


if __name__ == "__main__":
    unittest.main()
