"""Untranslated keys must never reach the screen where a fallback exists."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path


class ProviderErrorTranslationTests(unittest.TestCase):
    def test_every_provider_error_code_has_a_text(self) -> None:
        source = Path("src/core/sync/resilio_provider.py").read_text(encoding="utf-8")
        codes = set(re.findall(r'last_error(?: =| or)\s*f?"([a-z_]+)', source))
        codes.discard("request_failed")  # only the text of an exception without a cause
        self.assertIn("binary_missing", codes)
        for lang in ("en", "de"):
            texts = json.loads(Path(f"src/frontend/app/locales/{lang}/ui.json").read_text(encoding="utf-8-sig"))
            self.assertEqual({code for code in codes if f"status.error_{code}" not in texts}, set(), lang)

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
    def test_unknown_codes_show_the_original_error(self) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  function t(key, fallback)")
        end = source.index("  function localizedText(", start)
        script = r'''
const assert = require("assert");
const state = { dictionary: { "status.error_known": "Bekannt" } };
''' + source[start:end] + r'''
assert.equal(providerErrorLabel("known:/tmp/x"), "Bekannt (/tmp/x)");
assert.equal(providerErrorLabel("brand_new:/tmp/x"), "brand_new:/tmp/x");
assert.equal(t("missing.key", ""), "");
assert.equal(t("missing.key"), "missing.key");
assert.equal(t("missing.key", "Text"), "Text");
'''
        result = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
