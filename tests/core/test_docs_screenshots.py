"""Documentation screenshots: demo content and doc references.

The images themselves are not rendered by the suite (too slow for every run); they are
refreshed by hand with tools/docs/screenshots.py, selectively, when the UI changes.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
from urllib.request import urlopen

from tools.docs import screenshots
from tools.docs.demo_backend import GAMES, DemoBackend

REPO_ROOT = Path(__file__).resolve().parents[2]
DOC_PAGES = {
    "en": ["using-lanlauncher.md", "sync-provider.md", "frontend-ui.md", "netboot.md", "headless.md", "big-screen.md"],
    "de": ["lanlauncher-nutzen.md", "sync-provider.md", "frontend-ui.md", "netboot.md", "headless.md", "beamer.md"],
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


if __name__ == "__main__":
    unittest.main()
