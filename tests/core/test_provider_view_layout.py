from __future__ import annotations

import unittest
from pathlib import Path


class ProviderViewLayoutTests(unittest.TestCase):
    def test_settings_are_collapsed_below_the_repository_contents(self) -> None:
        html = Path("src/frontend/app/index.html").read_text(encoding="utf-8")
        contents = html.index("ouisync-directory-card")
        settings = html.index('<details class="ouisync-inventory-card ouisync-settings-card')
        self.assertLess(contents, settings)
        # The copy feedback must stay visible while the settings are closed.
        self.assertLess(contents, html.index('id="ouisync-copy-target"'))
        self.assertLess(html.index('id="ouisync-copy-status"'), settings)

    def test_repository_list_gets_two_thirds_of_the_width(self) -> None:
        css = Path("src/frontend/styles/main.css").read_text(encoding="utf-8")
        self.assertIn("grid-template-columns: minmax(220px, 1fr) minmax(0, 2fr);", css)


if __name__ == "__main__":
    unittest.main()
