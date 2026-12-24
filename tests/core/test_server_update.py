"""Updating a headless server from an admin client (LLNG-599)."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from src.core.config.loader import AppConfig
from src.core.party.server_admin import SERVER_CALLS
from src.core.service.app import Application
from src.core.service.server_update import ServerUpdate

NEWER = {"ok": True, "update_available": True, "target_version": "9.0.000"}


class ServerUpdateTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.unit = self.root / "llng-headless-update.path"
        self.unit.write_text("", encoding="utf-8")
        self.request = self.root / "data" / "update" / "install-request"
        self.offer = dict(NEWER)
        self.status = ("inactive", "success")

    def updater(self, headless: bool = True) -> ServerUpdate:
        return ServerUpdate(
            headless=headless, check=lambda: self.offer, request_path=self.request,
            path_unit=self.unit, status=lambda: self.status,
        )

    def test_install_writes_the_request_once(self) -> None:
        state = self.updater().state()
        self.assertEqual((state["available"], state["installer"], state["progress"]), ("9.0.000", True, ""))
        result = self.updater().install()
        self.assertTrue(result["ok"])
        self.assertTrue(self.request.is_file())
        self.assertEqual(self.updater().state()["progress"], "installing")

    def test_without_update_or_unit_nothing_is_requested(self) -> None:
        self.assertEqual(self.updater(headless=False).install()["message"], "server_update_unavailable")
        self.offer = {"ok": True, "update_available": False, "target_version": "0.0.001"}
        self.assertEqual(self.updater().state()["available"], "")
        self.assertEqual(self.updater().install()["message"], "server_update_none")
        self.offer = dict(NEWER)
        self.unit.unlink()
        self.assertEqual(self.updater().install()["message"], "server_update_unavailable")
        self.assertFalse(self.request.exists())

    def test_a_running_and_a_failed_update_show(self) -> None:
        self.status = ("activating", "success")
        self.assertEqual(self.updater().state()["progress"], "installing")
        self.status = ("failed", "exit-code")
        self.assertEqual(self.updater().state()["progress"], "failed")

    def test_the_calls_are_open_to_admins_and_the_units_fit(self) -> None:
        self.assertIn("update_state", SERVER_CALLS)
        self.assertIn("update_install", SERVER_CALLS)
        service = Path("tools/scripts/llng-headless-update.service.in").read_text(encoding="utf-8")
        path = Path("tools/scripts/llng-headless-update.path.in").read_text(encoding="utf-8")
        request = "@PREFIX@/data/update/install-request"
        self.assertIn(f"PathExists={request}", path)
        self.assertLess(service.index(f'rm -f "{request}"'), service.index("ExecStart=/usr/bin/env"))

    def test_the_application_offers_both_calls(self) -> None:
        app = Application(AppConfig(bind_port=0))
        try:
            calls = app._server_calls()  # noqa: SLF001
            state = calls["update_state"]({})
            self.assertTrue(state["ok"])
            self.assertFalse(state["update"]["installer"])
            self.assertEqual(calls["update_install"]({})["message"], "server_update_unavailable")
        finally:
            app._server.server_close()  # noqa: SLF001

    @unittest.skipUnless(shutil.which("bash"), "bash is needed")
    def test_the_installer_parses_and_offers_the_button(self) -> None:
        subprocess.run(["bash", "-n", "tools/scripts/install-headless.sh"], check=True)
        help_text = subprocess.run(
            ["bash", "tools/scripts/install-headless.sh", "--help"], capture_output=True, text=True, check=True
        ).stdout
        self.assertIn("--update-button", help_text)
        self.assertIn("--uninstall", help_text)


if __name__ == "__main__":
    unittest.main()
