"""Quit in the tray of the Windows window installs a waiting update (LLNG-602)."""

from __future__ import annotations

import unittest
from threading import Thread
from unittest.mock import patch

from src.core.config.loader import AppConfig
from src.core.service.app import Application


class QuitFromWindowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app = Application(AppConfig(bind_port=0))
        self.addCleanup(self.app._server.server_close)  # noqa: SLF001

    def quit(self, phase: str, ending: bool = False, state: dict | None = None) -> tuple:
        self.app._state.shutdown_update_state = state  # noqa: SLF001
        self.app._state.shutdown_update_thread = None  # noqa: SLF001
        with patch.object(self.app, "_app_shutdown_prepare", return_value={"phase": phase, "session_id": "7"}) as prepare, patch.object(
            self.app, "_app_shutdown_apply"
        ) as apply, patch.object(self.app, "stop") as stop:
            self.app.quit_from_window(lambda: ending)
        stop.assert_called_once_with()
        return prepare, apply

    def test_a_waiting_update_is_installed_without_restart(self) -> None:
        _, apply = self.quit("ready")
        apply.assert_called_once_with("7", "start", restart=False)

    def test_nothing_is_installed_without_update_or_after_an_interrupted_one(self) -> None:
        for phase in ("no_update", "recovery_required", "error"):
            _, apply = self.quit(phase)
            apply.assert_not_called()

    def test_logging_off_and_a_running_update_of_the_page_start_nothing(self) -> None:
        for kwargs in ({"ending": True}, {"state": {"phase": "handoff"}}):
            prepare, apply = self.quit("ready", **kwargs)
            prepare.assert_not_called()
            apply.assert_not_called()

    def test_the_update_of_the_page_is_waited_for(self) -> None:
        done: list[str] = []
        self.app._state.shutdown_update_state = {"phase": "running"}  # noqa: SLF001
        thread = Thread(target=lambda: done.append("updated"))
        thread.start()
        self.app._state.shutdown_update_thread = thread  # noqa: SLF001
        with patch.object(self.app, "stop", side_effect=lambda: done.append("stopped")):
            self.app.quit_from_window(lambda: False)
        self.assertEqual(done, ["updated", "stopped"])


    def test_only_the_tray_quit_installs_and_nothing_cuts_it_off(self) -> None:
        with patch.object(self.app, "quit_from_window") as quit_, patch.object(self.app, "stop") as stop:
            self.app._app_shutdown_request()  # noqa: SLF001
            self.assertEqual((quit_.call_count, stop.call_count), (0, 1))
            self.app._app_shutdown_request(True)  # noqa: SLF001
            self.app._app_shutdown_request()  # noqa: SLF001
            self.assertEqual((quit_.call_count, stop.call_count), (1, 1))

    def test_the_route_tells_the_tray_apart(self) -> None:
        import urllib.request

        server = self.app._server  # noqa: SLF001
        serving = Thread(target=server.serve_forever, daemon=True)
        serving.start()
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_address[1]}/app/shutdown"
        with patch.object(self.app, "quit_from_window") as quit_, patch.object(self.app, "stop") as stop:
            urllib.request.urlopen(f"{base}?reason=tray_quit", timeout=5).read()  # noqa: S310 - loopback
        self.assertEqual((quit_.call_count, stop.call_count), (1, 0))


if __name__ == "__main__":
    unittest.main()
