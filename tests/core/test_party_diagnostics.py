"""Tests for LAN diagnostics (LLNG-347)."""

from __future__ import annotations

import tempfile
import threading
import time
import unittest
from pathlib import Path

from src.core.party.diagnostics import SESSION_SECONDS, PartyDiagnostics
from src.core.party.events import PartyEventBus
from src.core.party.hub import PartyHub
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.netprobe import ProbeListener, run_probe
from src.core.party.service import PartyService
from src.core.platform.common.netinfo import route_info

ADMIN_ID = "-".join(["AAAAAAA"] * 8)
CLIENTS = ["-".join([letter * 7] * 8) for letter in "BC"]


def _server() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class ProbeTests(unittest.TestCase):
    def measure(self, token: str, seconds: float, peer: str = "127.0.0.1"):
        listener = ProbeListener(0, host="127.0.0.1")
        served = []
        thread = threading.Thread(target=lambda: served.append(listener.serve(peer, "right", accept_timeout=2)))
        thread.start()
        try:
            return run_probe("127.0.0.1", listener.port, token, seconds), served, thread
        except (OSError, ConnectionError):
            return None, served, thread

    def test_latency_and_both_directions(self) -> None:
        result, served, thread = self.measure("right", 0.2)
        thread.join(5)
        self.assertEqual(served, [True])
        self.assertGreater(result["up_mbit"], 1)
        self.assertGreater(result["down_mbit"], 1)
        self.assertLess(result["latency_ms"], 500)

    def test_wrong_token_or_peer_is_refused(self) -> None:
        for token, peer in (("wrong", "127.0.0.1"), ("right", "10.9.9.9")):
            result, served, thread = self.measure(token, 0, peer)
            thread.join(5)
            self.assertIsNone(result)
            self.assertEqual(served, [False])

    def test_route_info_names_the_local_address(self) -> None:
        self.assertEqual(route_info("127.0.0.1", 14)["local_address"], "127.0.0.1")


class DiagnosticsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = 1000.0
        self.registry = PartyClientRegistry(None, admin_identity=_server)
        for client_id in CLIENTS:
            self.registry.issue(client_id)
        self.bus = PartyEventBus()
        self.service = PartyService(self.registry, self.bus, admin_identity=_server)
        self.diag = PartyDiagnostics(self.service, clock=lambda: self.now)
        self.b, self.c = (self.registry.get(client_id) for client_id in CLIENTS)
        for client, address in ((self.b, "10.0.0.2"), (self.c, "10.0.0.2")):
            self.service.note_address(client.client_id, address)
            self.service.stream_opened(client)

    def act(self, client, action, /, **payload) -> dict:
        return self.service.perform(client, action, payload)

    def events(self, name: str) -> list:
        return [event for event in self.bus.wait(0, 0) if event.type == name]

    def test_only_managers_see_addresses_and_hints(self) -> None:
        self.act(self.b, "diag.report", server_ms=1.5, mtu=1400, local_address="10.0.0.2")
        admin = self.act(_server(), "diag.state")
        self.assertEqual(
            {hint["type"] for hint in admin["hints"]}, {"duplicate_ip", "low_mtu"}
        )
        own = self.act(self.c, "diag.state")
        self.assertEqual(own["hints"], [])
        other = next(d for d in own["devices"] if d["client_id"] == self.b.client_id)
        self.assertNotIn("address", other)
        self.assertEqual(self.act(self.b, "diag.collect")["message"], "party_manager_required")

    def test_the_peer_that_is_not_the_server_listens(self) -> None:
        self.assertEqual(
            self.act(self.b, "diag.test", source=self.c.client_id, target=ADMIN_ID)["message"],
            "party_manager_required",
        )
        session = self.act(self.b, "diag.test", target=ADMIN_ID)["id"]
        listen = self.events("diag.listen")[-1]
        self.assertEqual((listen.data["for"], listen.data["peer"]), (self.b.client_id, ""))
        self.assertTrue(listen.visible_to(self.b.client_id))
        self.assertFalse(listen.visible_to(self.c.client_id))
        self.assertEqual(self.act(_server(), "diag.test", target=self.c.client_id)["message"], "party_diag_busy")
        self.assertEqual(self.act(self.c, "diag.ready", id=session)["message"], "party_diag_session_unknown")
        self.assertTrue(self.act(self.b, "diag.ready", id=session)["ok"])
        connect = self.events("diag.connect")[-1]
        self.assertEqual((connect.data["for"], connect.data["address"]), (ADMIN_ID, "10.0.0.2"))
        self.assertTrue(
            self.act(_server(), "diag.result", id=session, latency_ms=1, up_mbit=900, down_mbit=100)["ok"]
        )
        # The server connected, but "up" is seen from the client that asked.
        result = self.act(self.b, "diag.state")["results"][0]
        self.assertEqual((result["up_mbit"], result["down_mbit"]), (100, 900))
        self.assertEqual(self.act(self.c, "diag.state")["results"], [])

    def test_unanswered_tests_expire(self) -> None:
        self.assertTrue(self.act(self.b, "diag.test", target=self.c.client_id)["ok"])
        self.now += SESSION_SECONDS + 1
        state = self.act(self.b, "diag.state")
        self.assertIsNone(state["running"])
        self.assertEqual(state["results"][0]["reason"], "timeout")


class HubDiagnosticsTests(unittest.TestCase):
    def test_the_server_device_carries_out_a_test_as_connector(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hub = PartyHub(Path(tmp), device_id=lambda: ADMIN_ID, nickname=lambda: "Host")
            self.addCleanup(hub.close)
            hub._role = "server"  # noqa: SLF001 - no LAN listener needed
            hub.registry.issue(CLIENTS[0])
            peer = hub.registry.get(CLIENTS[0])
            hub.service.note_address(peer.client_id, "127.0.0.1")
            hub.service.stream_opened(peer)
            hub.service.stream_opened(hub.admin_identity())
            listener = ProbeListener(0, host="127.0.0.1")
            hub._probe_port = listener.port  # noqa: SLF001
            session = hub.service.perform(hub.admin_identity(), "diag.test", {"target": peer.client_id})["id"]
            token = hub.diagnostics._session["token"]  # noqa: SLF001
            thread = threading.Thread(target=listener.serve, args=("127.0.0.1", token))
            thread.start()
            self.assertTrue(hub.service.perform(peer, "diag.ready", {"id": session})["ok"])
            deadline = time.monotonic() + 15
            results: list = []
            while not results and time.monotonic() < deadline:
                time.sleep(0.1)
                results = hub.service.perform(peer, "diag.state", {})["results"]
            thread.join(5)
            self.assertTrue(results and results[0]["ok"], results)
            self.assertGreater(results[0]["up_mbit"], 0)


if __name__ == "__main__":
    unittest.main()
