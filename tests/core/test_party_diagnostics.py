"""Tests for LAN diagnostics (LLNG-347)."""

from __future__ import annotations

import http.client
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
from src.core.party.server import PartyLanServer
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


class SharedListenerTests(unittest.TestCase):
    """A machine whose party port its own listener holds answers the test there (LLNG-410)."""

    def setUp(self) -> None:
        registry = PartyClientRegistry(None, admin_identity=_server)
        self.service = PartyService(registry, PartyEventBus(), admin_identity=_server)
        self.server = PartyLanServer(self.service, host="127.0.0.1", port=0)
        self.server.start()
        self.addCleanup(self.service.bus.close)
        self.addCleanup(self.server.close)

    def test_the_party_listener_serves_an_expected_test_and_nothing_else(self) -> None:
        done = self.server.probes.expect("127.0.0.1", "right")
        with self.assertRaises((OSError, ConnectionError)):
            run_probe("127.0.0.1", self.server.port, "wrong", 0, shared=True)
        self.assertFalse(done.is_set())
        result = run_probe("127.0.0.1", self.server.port, "right", 0.2, shared=True)
        self.assertTrue(done.wait(5))
        self.assertGreater(result["up_mbit"], 0)
        self.assertGreater(result["down_mbit"], 0)
        # Used once; and without an expected test the listener is plain HTTP as before.
        with self.assertRaises((OSError, ConnectionError)):
            run_probe("127.0.0.1", self.server.port, "right", 0, shared=True)
        connection = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=5)
        self.addCleanup(connection.close)
        connection.request("GET", "/nothing")
        self.assertIn(connection.getresponse().status, (401, 404))

    def test_a_test_from_another_address_is_refused(self) -> None:
        done = self.server.probes.expect("10.9.9.9", "right")
        with self.assertRaises((OSError, ConnectionError)):
            run_probe("127.0.0.1", self.server.port, "right", 0, shared=True)
        self.assertFalse(done.is_set())


class HubDiagnosticsTests(unittest.TestCase):
    def test_a_device_that_holds_the_party_port_listens_on_its_own_listener(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hub = PartyHub(Path(tmp), device_id=lambda: ADMIN_ID, nickname=lambda: "Host", host="127.0.0.1", port=0)
            self.addCleanup(hub.close)
            hub.refresh("server")
            port = hub._server.port  # noqa: SLF001
            hub._probe_port = port  # noqa: SLF001 - the port the listener holds
            calls: list = []
            hub._server_action = lambda name, payload: calls.append((name, payload)) or {"ok": True}  # noqa: SLF001
            thread = threading.Thread(target=hub._diag_listen, args=({"id": "s1", "token": "tok", "peer": "127.0.0.1"},))  # noqa: SLF001
            thread.start()
            deadline = time.monotonic() + 5
            while not calls and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertEqual(calls, [("diag.ready", {"id": "s1", "shared": True})])
            self.assertGreaterEqual(run_probe("127.0.0.1", port, "tok", 0, shared=True)["latency_ms"], 0)
            thread.join(5)
            self.assertFalse(thread.is_alive())

    def test_the_connector_learns_that_the_listener_shares_its_port(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hub = PartyHub(Path(tmp), device_id=lambda: ADMIN_ID, nickname=lambda: "Host")
            self.addCleanup(hub.close)
            hub._role = "server"  # noqa: SLF001
            hub.registry.issue(CLIENTS[0])
            peer = hub.registry.get(CLIENTS[0])
            hub.service.note_address(peer.client_id, "127.0.0.1")
            hub.service.stream_opened(peer)
            hub.service.stream_opened(hub.admin_identity())
            hub._diag_connect = lambda data: None  # noqa: SLF001 - only the event is looked at
            seq = hub.service.bus.head
            session = hub.service.perform(hub.admin_identity(), "diag.test", {"target": peer.client_id})["id"]
            self.assertTrue(hub.service.perform(peer, "diag.ready", {"id": session, "shared": True})["ok"])
            event = next(item for item in hub.service.bus.wait(seq, 0) if item.type == "diag.connect")
            self.assertIs(event.data["shared"], True)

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
