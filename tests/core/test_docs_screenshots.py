"""Documentation screenshots: demo content, doc references and automatic refresh."""

from __future__ import annotations

import json
import os
import re
import unittest
from pathlib import Path
from urllib.request import urlopen

from src.core.platform.browser import find_browser_executable
from tools.docs import screenshots
from tools.docs.demo_backend import GAMES, DemoBackend

REPO_ROOT = Path(__file__).resolve().parents[2]
DOC_PAGES = {
    "en": ["using-lanlauncher.md", "sync-provider.md", "frontend-ui.md"],
    "de": ["lanlauncher-nutzen.md", "sync-provider.md", "frontend-ui.md"],
}


class DemoBackendTests(unittest.TestCase):
    def test_demo_content_seeds_through_real_api(self) -> None:
        # Every seed step uses a real party action; a failing one raises here,
        # so API changes that break the demo show up in the normal suite.
        for locale in screenshots.LOCALES:
            backend = DemoBackend(locale).start()
            try:
                base = f"http://127.0.0.1:{backend.port}"
                games = json.loads(urlopen(f"{base}/catalog/games?locale={locale}&page_size=50").read())["items"]
                self.assertEqual({game["id"] for game in games}, {game[0] for game in GAMES})
                status = json.loads(urlopen(f"{base}/party/status").read())
                self.assertEqual(status["role"], "server")
                self.assertGreaterEqual(sum(1 for client in status["clients"] if client["online"]), 7)
                state = backend.hub.service.perform(backend.hub.admin_identity(), "tournament.state", {})
                self.assertEqual(len(state["tournaments"]), 2)
                self.assertTrue(urlopen(f"{base}/media/image/0ad").read().startswith(b"<svg"))
            finally:
                backend.close()


class DocReferenceTests(unittest.TestCase):
    def test_every_screenshot_is_used_in_both_languages(self) -> None:
        for locale, pages in DOC_PAGES.items():
            text = "\n".join((REPO_ROOT / "docs" / locale / page).read_text(encoding="utf-8") for page in pages)
            used = set(re.findall(rf"\.\./assets/screenshots/{locale}/([a-z-]+)\.webp", text))
            self.assertEqual(used, set(screenshots.SHOTS), locale)


class ScreenshotFreshnessTests(unittest.TestCase):
    def test_screenshots_match_current_sources(self) -> None:
        """Re-render the screenshots when the frontend or party code changed."""
        if screenshots.is_current():
            return
        if os.environ.get("LLNG_SKIP_DOCS_SCREENSHOTS") == "1":
            self.skipTest("docs screenshots are stale; refresh skipped by LLNG_SKIP_DOCS_SCREENSHOTS=1")
        browser = os.environ.get("LLNG_DOCS_BROWSER") or find_browser_executable()
        if not browser:
            self.skipTest("docs screenshots are stale and no Chromium-based browser is installed")
        screenshots.render(browser=browser)
        self.assertTrue(screenshots.is_current())


if __name__ == "__main__":
    unittest.main()
