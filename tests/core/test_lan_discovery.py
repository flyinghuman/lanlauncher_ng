"""Discovery remains separate from the loopback control API."""

import json
import socket
import struct
import threading
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from src.core.config.loader import AppConfig
from src.core.service.app import Application
from src.core.service.settings_store import UserSettings
from src.core.sync.lan_discovery import LanDiscoveryServer, discover_servers

DEVICE = "-".join(["AAAAAAA"] * 8)


class DiscoveryTests(unittest.TestCase):
    def test_finds_server_over_loopback_and_closes_listener(self):
        server = LanDiscoveryServer(
            lambda: {"name": "Test LAN", "device_id": DEVICE}, host="127.0.0.1", port=0
        )
        server.start()
        try:
            found = discover_servers(target="127.0.0.1", port=server.port, timeout=0.2)
            self.assertEqual(
                found,
                [
                    {
                        "name": "Test LAN",
                        "device_id": DEVICE,
                        "address": "127.0.0.1",
                        "catalog_folder_id": "locallansync",
                        "tcp_port": 22000,
                    }
                ],
            )
        finally:
            server.close()
        self.assertFalse(server._thread.is_alive())

    def test_search_sends_from_the_reply_port_and_falls_back_when_taken(self):
        seen_ports = []
        responder = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        responder.bind(("127.0.0.1", 0))
        responder.settimeout(2)
        self.addCleanup(responder.close)

        def answer_once():
            # The client resends its request, so answer everything for a while.
            responder.settimeout(0.6)
            while True:
                try:
                    packet, sender = responder.recvfrom(8192)
                except (TimeoutError, OSError):
                    return
                seen_ports.append(sender[1])
                nonce = json.loads(packet)["nonce"]
                reply = {"type": "llng-server-v1", "nonce": nonce, "name": "LAN", "device_id": DEVICE,
                         "catalog_folder_id": "locallansync", "tcp_port": 22000}
                responder.sendto(json.dumps(reply).encode(), sender)

        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("127.0.0.1", 0))
            reply_port = probe.getsockname()[1]
        port = responder.getsockname()[1]

        thread = threading.Thread(target=answer_once)
        thread.start()
        found = discover_servers(target="127.0.0.1", port=port, timeout=0.5, reply_port=reply_port)
        thread.join()
        self.assertEqual((len(found), seen_ports[-1]), (1, reply_port))

        # A busy reply port must not break the search.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as blocker:
            blocker.bind(("0.0.0.0", reply_port))
            thread = threading.Thread(target=answer_once)
            thread.start()
            found = discover_servers(target="127.0.0.1", port=port, timeout=0.5, reply_port=reply_port)
            thread.join()
        self.assertEqual(len(found), 1)
        self.assertNotEqual(seen_ports[-1], reply_port)

    def test_reply_source_follows_the_address_the_client_asked(self):
        from src.core.sync.lan_discovery import _IP_PKTINFO, reply_source_address

        if _IP_PKTINFO is None:
            self.skipTest("IP_PKTINFO is not available on this platform")

        def pktinfo(spec_dst, header_dst):
            return [(socket.IPPROTO_IP, _IP_PKTINFO, struct.pack("=I4s4s", 3, socket.inet_aton(spec_dst), socket.inet_aton(header_dst)))]

        self.assertEqual(reply_source_address(pktinfo("172.17.0.1", "10.0.1.40")), "10.0.1.40")
        self.assertEqual(reply_source_address(pktinfo("10.0.1.40", "255.255.255.255")), "10.0.1.40")
        self.assertEqual(reply_source_address(pktinfo("10.0.1.40", "10.0.1.255")), "10.0.1.40")
        self.assertEqual(reply_source_address(pktinfo("0.0.0.0", "255.255.255.255")), "")
        self.assertEqual(reply_source_address([]), "")

    def test_server_survives_icmp_errors_and_client_resends(self):
        server = LanDiscoveryServer(
            lambda: {"name": "Test LAN", "device_id": DEVICE}, host="127.0.0.1", port=0
        )
        real_receive = server._receive
        calls = {"n": 0}

        def flaky_receive():
            calls["n"] += 1
            if calls["n"] == 1:
                raise ConnectionResetError(10054, "port unreachable")
            if calls["n"] == 2:
                # Swallow the first request: the client must resend.
                real_receive()
                raise socket.timeout
            return real_receive()

        server._receive = flaky_receive
        server.start()
        try:
            found = discover_servers(target="127.0.0.1", port=server.port, timeout=0.6)
            self.assertEqual([item["name"] for item in found], ["Test LAN"])
            self.assertTrue(server._thread.is_alive())
        finally:
            server.close()

    def test_ignores_malformed_and_non_discovery_requests(self):
        server = LanDiscoveryServer(
            lambda: {"name": "Test", "device_id": DEVICE}, host="127.0.0.1", port=0
        )
        server.start()
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
                client.settimeout(0.2)
                for payload in (
                    b"not json",
                    json.dumps({"type": "pair", "nonce": "a" * 32}).encode(),
                    b"x" * 1025,
                ):
                    client.sendto(payload, ("127.0.0.1", server.port))
                with self.assertRaises(socket.timeout):
                    client.recvfrom(1024)
        finally:
            server.close()

    def test_a_failing_netboot_does_not_stop_discovery(self):
        app = Application(AppConfig(bind_port=0))
        self.addCleanup(app._server.server_close)
        app._state.user_settings = UserSettings(
            nickname="Host", theme="dark", log_level="WARNING", auto_start_sync=True, library_path_initialized=True,
            windows_game_drive_letter="D", linux_install_path="library", lan_mode="server",
        )
        server = Mock()
        with patch.object(app, "_refresh_netboot", side_effect=RuntimeError("boom")), patch(
            "src.core.service.app.LanDiscoveryServer", return_value=server
        ):
            app._refresh_lan_discovery()
        server.start.assert_called_once()

    def test_the_lan_role_is_applied_before_the_watchdog_runs(self):
        """The window asks for the party status as soon as it opens; the role must not wait for the first round."""
        import inspect

        source = inspect.getsource(Application.bootstrap)
        self.assertLess(source.index("self._party.refresh(self._party_role())"), source.index("Thread(\n            target=self._run_sync_watchdog"))
        loop = inspect.getsource(Application._run_sync_watchdog)
        self.assertLess(loop.index("self._party.refresh("), loop.index("self._refresh_lan_discovery()"))

    def test_client_action_and_server_lifecycle_follow_role(self):
        app = Application(AppConfig(bind_port=0))
        self.addCleanup(app._server.server_close)
        settings = UserSettings(
            nickname="Host",
            theme="dark",
            log_level="WARNING",
            auto_start_sync=True,
            library_path_initialized=True,
            windows_game_drive_letter="D",
            linux_install_path="library",
            lan_mode="server",
        )
        app._state.user_settings = settings
        server = Mock()
        with patch("src.core.service.app.LanDiscoveryServer", return_value=server):
            app._refresh_lan_discovery()
            server.start.assert_called_once()
            app._state.user_settings = replace(
                settings, lan_mode="client"
            )
            app._refresh_lan_discovery()
            server.close.assert_called_once()
        with patch(
            "src.core.service.app.discover_servers",
            return_value=[{"address": "127.0.0.1"}],
        ) as discover:
            result = app._lan_game_share_update(
                {"action": "discover_servers", "address": "127.0.0.1"}
            )
        self.assertTrue(result["ok"])
        self.assertEqual(result["servers"], [{"address": "127.0.0.1"}])
        discover.assert_called_once_with(target="127.0.0.1")

    def test_start_failure_closes_listener_and_is_backed_off(self):
        app = Application(AppConfig(bind_port=0))
        self.addCleanup(app._server.server_close)
        app._state.user_settings = UserSettings(
            nickname="Host",
            theme="dark",
            log_level="WARNING",
            auto_start_sync=True,
            library_path_initialized=True,
            windows_game_drive_letter="D",
            linux_install_path="library",
            lan_mode="server",
        )
        listener = Mock()
        listener.start.side_effect = RuntimeError("thread unavailable")
        with patch(
            "src.core.service.app.LanDiscoveryServer", return_value=listener
        ) as factory:
            app._refresh_lan_discovery()
            app._refresh_lan_discovery()
        factory.assert_called_once()
        listener.close.assert_called_once()
        self.assertIsNone(app._lan_discovery)


class PartyMenuStartupTests(unittest.TestCase):
    def test_the_window_asks_again_while_the_core_has_not_applied_the_role(self):
        from pathlib import Path

        source = (Path(__file__).resolve().parents[2] / "src" / "frontend" / "app" / "app.js").read_text(encoding="utf-8")
        branch = source.split("disconnectPartyEvents();\n      // A computer set to server or client mode", 1)[1].split("}\n  }", 1)[0]
        self.assertIn("partyOffRetries < 20", branch)
        self.assertIn("scheduleLanPartyStatusRefresh();", branch)
