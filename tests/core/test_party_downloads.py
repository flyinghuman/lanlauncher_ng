"""Tests for the download overview (LLNG-348)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.core.party.downloads import MAX_GAMES_PER_REPORT, PartyDownloads, fit_report
from src.core.party.events import PartyEventBus
from src.core.party.hub import PartyHub
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.server import MAX_REQUEST_BYTES
from src.core.party.service import PartyService

ADMIN_ID = "-".join(["AAAAAAA"] * 8)
CLIENTS = ["-".join([letter * 7] * 8) for letter in "BC"]


def _server() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class DownloadsTests(unittest.TestCase):
    def setUp(self) -> None:
        registry = PartyClientRegistry(None, admin_identity=_server)
        for client_id in CLIENTS:
            registry.issue(client_id)
        self.service = PartyService(registry, PartyEventBus(), admin_identity=_server)
        PartyDownloads(self.service, title_of={"cs": "Counter-Strike"}.get, size_of={"cs": 7.5, "ut": "bad"}.get)
        self.b, self.c = (registry.get(client_id) for client_id in CLIENTS)
        for client in (self.b, self.c):
            self.service.stream_opened(client)

    def act(self, client, action, /, **payload) -> dict:
        return self.service.perform(client, action, payload)

    def test_reports_are_summed_per_game_and_dropped_when_offline(self) -> None:
        self.act(self.b, "downloads.report", installed=["cs"], downloading={"ut": 40})
        self.act(self.c, "downloads.report", update=["cs"])
        state = self.act(self.b, "downloads.state")
        first = state["games"][0]
        self.assertEqual((first["title"], first["installed"], first["update"]),
                         ("Counter-Strike", [self.b.nickname], [self.c.nickname]))
        self.assertEqual(state["games"][1]["downloading"], [{"name": self.b.nickname, "progress": 40}])
        self.assertEqual(state["unknown"], ["Host"])
        self.service.stream_closed(self.b)
        self.assertEqual([g["game_id"] for g in self.act(self.c, "downloads.state")["games"]], ["cs"])

    def test_shared_size_counts_every_complete_copy(self) -> None:
        self.act(self.b, "downloads.report", installed=["cs"], downloading={"ut": 40})
        self.act(self.c, "downloads.report", update=["cs"], installed=["ut"])
        state = self.act(self.b, "downloads.state")
        sizes = {game["game_id"]: game["size_gb"] for game in state["games"]}
        self.assertEqual(sizes, {"cs": 7.5, "ut": 0.0})
        self.assertEqual(state["shared_gb"], 15.0)

    def test_opt_out_and_invalid_reports(self) -> None:
        self.act(self.b, "downloads.report", shared=False, installed=["cs"])
        state = self.act(self.c, "downloads.state")
        self.assertEqual(state["games"], [])
        self.assertIn(self.b.nickname, state["unknown"])
        for payload in ({"installed": "cs"}, {"installed": ["../x"]}, {"downloading": {"cs": 101}}):
            self.assertEqual(self.act(self.b, "downloads.report", **payload)["message"], "party_action_invalid")

    def test_a_large_library_still_fits_one_request(self) -> None:
        ids = [f"a_rather_long_game_folder_name_{n:04d}" for n in range(1000)]
        report = fit_report(ids, [], {"loading": 5})
        self.assertEqual(report["downloading"], {"loading": 5})
        body = json.dumps({"type": "downloads.report", "payload": report}).encode()
        self.assertLess(len(body), MAX_REQUEST_BYTES)
        self.assertLessEqual(len(report["installed"]) + 1, MAX_GAMES_PER_REPORT)
        self.assertTrue(self.act(self.b, "downloads.report", **report)["ok"])


class HubReportTests(unittest.TestCase):
    def test_the_hub_sends_changes_only_and_honours_the_opt_out(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hub = PartyHub(Path(tmp), device_id=lambda: ADMIN_ID, nickname=lambda: "Host")
            self.addCleanup(hub.close)
            hub._role = "server"  # noqa: SLF001
            hub.service.stream_opened(hub.admin_identity())
            sent = []
            perform = hub.service.perform
            hub.service.perform = lambda client, name, payload: sent.append(payload) or perform(client, name, payload)
            for _ in range(2):
                hub.report_downloads(["cs"], [], {})
            self.assertEqual(len(sent), 1)
            hub.set_share_activity(False)
            hub.report_downloads(["cs"], [], {})
            self.assertEqual(sent[-1], {"shared": False})


class ApplicationScanTests(unittest.TestCase):
    def test_library_states_are_collected(self) -> None:
        from unittest.mock import Mock

        from src.core.config.loader import AppConfig
        from src.core.service.app import Application

        with tempfile.TemporaryDirectory() as tmp:
            app = Application(AppConfig(bind_port=0, db_path=str(Path(tmp) / "state.db")))
            self.addCleanup(app._server.server_close)
            self.addCleanup(app._party.close)
            library = Path(tmp) / "library"
            (library / "half").mkdir(parents=True)
            app._effective_library_path = lambda: str(library)
            item = lambda game_id, state, update=False: {"id": game_id, "install_state": state, "needs_update": update, "game_provider_type": "ouisync"}  # noqa: E731
            app._state.repository = Mock()
            app._state.repository.list_games.return_value = {
                "items": [item("done", "installed"), item("old", "installed", True), item("half", "missing"),
                          item("none", "missing")]
            }
            app._state.sync_provider = None
            app._game_sync_status_payload = lambda game_id: {"sync_state": "downloading", "progress_percent": 37}
            self.assertEqual(app._party_library_states(), (["done"], ["old"], {"half": 37}))


if __name__ == "__main__":
    unittest.main()
