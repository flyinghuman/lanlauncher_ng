from __future__ import annotations

import unittest
from pathlib import Path


class InstallRetryUiTests(unittest.TestCase):
    def test_complete_but_not_installed_game_offers_an_install_button(self) -> None:
        app = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = app.index("const manualInstallNeeded =")
        condition = app[start:app.index(";", start)]
        # Offered outside sync-only mode too: the only way on after a failed install.
        self.assertNotIn("syncOnlyMode &&\n      syncProgress", condition)
        self.assertIn("syncProgress >= 100", condition)
        self.assertIn("!gameInstalled", condition)
        self.assertIn('t("game.install_again"', app)


if __name__ == "__main__":
    unittest.main()
