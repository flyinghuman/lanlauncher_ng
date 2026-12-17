"""LAN pairing requires a bounded, explicitly issued approval code."""

from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock, patch

from src.core.config.loader import AppConfig
from src.core.service.app import Application
from src.core.service.settings_store import UserSettings
from src.core.sync.lan_discovery import LanDiscoveryServer, LanPairing, PAIRING_LIFETIME_SECONDS, _pair_proof, pair_server, pair_server_capabilities

SERVER = "-".join(["AAAAAAA"] * 8)
CLIENT = "-".join(["BBBBBBB"] * 8)
OTHER = "-".join(["CCCCCCC"] * 8)


def request(code, client=CLIENT, server=SERVER, nonce="a" * 32, peer_addrs=None):
    capabilities = {"peer_addrs": peer_addrs} if peer_addrs is not None else None
    result = {"type": "llng-pair-v1", "nonce": nonce, "server_id": server, "client_id": client,
              "proof": _pair_proof(code, "request", nonce, server, client, capabilities)}
    if peer_addrs is not None:
        result["peer_addrs"] = peer_addrs
    return result


class LanPairingTests(unittest.TestCase):
    def test_renew_replaces_the_code_and_restarts_its_lifetime(self):
        clock = Mock(return_value=100.0)
        pairing = LanPairing(lambda: SERVER, Mock(return_value=True), clock=clock)
        with patch("src.core.sync.lan_discovery.secrets.randbelow", side_effect=[1111, 1111]):
            old_code = pairing.begin()
            new_code = pairing.renew()
        self.assertEqual(old_code, "1111")
        self.assertEqual(new_code, "1112")
        self.assertEqual(pairing.remaining(), PAIRING_LIFETIME_SECONDS)
        self.assertIsNone(pairing.accept(request(old_code)))
        self.assertIsNotNone(pairing.accept(request(new_code)))

    def test_code_reusable_for_three_days_with_temporary_lockout(self):
        clock = Mock(return_value=100.0)
        approve = Mock(return_value=True)
        with TemporaryDirectory() as tmp:
            storage = Path(tmp) / "pairing.json"
            pairing = LanPairing(lambda: SERVER, approve, clock=clock, storage=storage)
            self.assertIsNone(pairing.accept(request("0000")))
            code = pairing.begin()
            self.assertEqual(len(code), 4)
            self.assertEqual(pairing.remaining(), PAIRING_LIFETIME_SECONDS)
            self.assertIsNotNone(pairing.accept(request(code)))
            self.assertIsNotNone(pairing.accept(request(code, OTHER)))
            self.assertEqual(approve.call_count, 2)
            clock.return_value += 2 * 24 * 60 * 60
            restarted = LanPairing(lambda: SERVER, approve, clock=clock, storage=storage)
            self.assertEqual(restarted.begin(), code)
            self.assertIsNotNone(restarted.accept(request(code)))
            wrong = "9999" if code != "9999" else "0000"
            repeated = request(wrong, nonce="b" * 32)
            for _ in range(8):
                self.assertIsNone(restarted.accept(repeated))
            self.assertIsNotNone(restarted.accept(request(code)))
            for index in range(4):
                self.assertIsNone(restarted.accept(request(wrong, nonce=f"{index:032x}")))
            self.assertIsNone(restarted.accept(request(code)))
            self.assertEqual(restarted.begin(), code)
            clock.return_value += 60
            self.assertIsNotNone(restarted.accept(request(code)))
            clock.return_value = 100 + PAIRING_LIFETIME_SECONDS
            self.assertIsNone(restarted.accept(request(code)))
            self.assertEqual(restarted.remaining(), 0)
            with patch("src.core.sync.lan_discovery.secrets.randbelow", return_value=1234):
                self.assertEqual(restarted.begin(), "1234")

    def test_retransmissions_during_a_slow_approval_are_approved_once(self):
        # Each approval issues new party credentials and only a few stay valid,
        # so approving queued retransmissions would revoke the ones in use.
        tokens = []

        def approve(_client):
            time.sleep(1.2)
            tokens.append(f"token-{len(tokens)}")
            return {"party": {"token": tokens[-1]}}

        pairing = LanPairing(lambda: SERVER, approve)
        code = pairing.begin()
        server = LanDiscoveryServer(lambda: {}, pairing=pairing, host="127.0.0.1", port=0)
        server.start()
        try:
            got = pair_server_capabilities("127.0.0.1", SERVER, CLIENT, code, port=server.port, timeout=3)
            time.sleep(0.3)  # let the server work off the queued datagrams
        finally:
            server.close()
        self.assertEqual((got["party"]["token"], tokens), ("token-0", ["token-0"]))
        # A new attempt has a new nonce and is approved again.
        pairing.accept(request(code, nonce="c" * 32))
        self.assertEqual(len(tokens), 2)

    def test_real_udp_pairing_and_failed_code(self):
        approve = Mock(return_value=True)
        pairing = LanPairing(lambda: SERVER, approve)
        code = pairing.begin()
        server = LanDiscoveryServer(lambda: {"device_id": SERVER}, pairing=pairing, host="127.0.0.1", port=0)
        server.start()
        try:
            self.assertTrue(pair_server("127.0.0.1", SERVER, CLIENT, code, port=server.port, timeout=.3))
            self.assertTrue(pair_server("127.0.0.1", SERVER, CLIENT, code, port=server.port, timeout=.3))
            self.assertTrue(pair_server("127.0.0.1", SERVER, OTHER, code, port=server.port, timeout=.3))
            self.assertEqual(approve.call_count, 3)
        finally:
            server.close()

    def test_real_udp_pairing_returns_integrity_protected_capabilities(self):
        payload = {"catalog_token": "read-only-token"}
        pairing = LanPairing(lambda: SERVER, Mock(return_value=payload))
        code = pairing.begin()
        server = LanDiscoveryServer(lambda: {"device_id": SERVER}, pairing=pairing, host="127.0.0.1", port=0)
        server.start()
        try:
            result = pair_server_capabilities("127.0.0.1", SERVER, CLIENT, code, port=server.port, timeout=.3)
            self.assertEqual(result, payload)
            self.assertTrue(pair_server("127.0.0.1", SERVER, CLIENT, code, port=server.port, timeout=.3))
        finally:
            server.close()

    def test_server_issues_the_catalog_token_and_client_stores_it(self):
        with TemporaryDirectory() as tmp:
            app = Application(AppConfig(bind_port=0, db_path=str(Path(tmp) / "state.db"), library_path=tmp))
            self.addCleanup(app._server.server_close)
            app._state.user_settings = UserSettings(
                nickname="Host", theme="dark", log_level="WARNING", auto_start_sync=True,
                library_path_initialized=True, windows_game_drive_letter="D",
                linux_install_path=tmp, lan_mode="server",
            )
            token = "llng1:" + "ab" * 64
            provider = Mock()
            provider.publish_folder.return_value = token
            provider.node_id.return_value = "cd" * 32
            provider.listen_port.return_value = 4433
            with patch.object(app, "_share_provider", return_value=provider):
                issued = app._lan_pairing_issue_capabilities(CLIENT)
            self.assertEqual(issued, {"catalog_token": token, "seed": {"id": "cd" * 32, "port": 4433}})
            self.assertTrue(app._lan_pair_access_save(SERVER, token, "10.1.2.3", issued["seed"]))
            saved = app._lan_pair_access_read()
            self.assertEqual(saved["catalog_token"], token)
            self.assertEqual(saved["seeds"], [{"id": "cd" * 32, "addrs": ["10.1.2.3:4433"]}])


class LanPartyPairingTests(unittest.TestCase):
    """Pairing hands out LAN party access only while the listener runs (LLNG-337)."""

    def _app(self, tmp, lan_mode, *, party_enabled=True):
        from src.core.party.hub import PartyHub
        from src.core.service.feature_flags import FeatureFlags

        app = Application(AppConfig(bind_port=0, db_path=str(Path(tmp) / "state.db")))
        self.addCleanup(app._server.server_close)
        app._state.user_settings = UserSettings(
            nickname="Host", theme="dark", log_level="WARNING", auto_start_sync=True,
            library_path_initialized=True, windows_game_drive_letter="D",
            linux_install_path="library", lan_mode=lan_mode,
        )
        app._feature_flags = FeatureFlags({"lan_party": party_enabled}, "")
        app._party.close()
        app._party = PartyHub(
            Path(tmp) / "lan", device_id=app._lan_device_id, nickname=app._party_nickname,
            host="127.0.0.1", port=0,
        )
        self.addCleanup(app._party.close)
        return app

    def test_party_role_follows_feature_flag_and_lan_mode(self):
        with TemporaryDirectory() as tmp:
            app = self._app(tmp, "server", party_enabled=False)
            self.assertEqual(app._party_role(), "off")
            app._feature_flags = type(app._feature_flags)({"lan_party": True}, "")
            self.assertEqual(app._party_role(), "server")

    def test_server_adds_party_capability_and_client_stores_it(self):
        with TemporaryDirectory() as tmp:
            app = self._app(tmp, "server")
            publisher = Mock()
            publisher.publish_folder.return_value = "llng1:" + "ab" * 64
            publisher.node_id.return_value = "cd" * 32
            publisher.listen_port.return_value = 4433
            with patch.object(app, "_share_provider", return_value=publisher):
                self.assertNotIn("party", app._lan_pairing_issue_capabilities(CLIENT))
                app._party.refresh(app._party_role())
                issued = app._lan_pairing_issue_capabilities(CLIENT)
            party = issued["party"]
            self.assertEqual(app._party.registry.authenticate(party["token"]).client_id, CLIENT)

        with TemporaryDirectory() as tmp:
            client = self._app(tmp, "client")
            client._party.refresh(client._party_role())
            payload = {"action": "pair_server", "address": "127.0.0.1", "device_id": SERVER, "code": "1234"}
            with (patch("src.core.service.app.pair_server_capabilities", return_value={**issued}),
                  patch.object(client, "_lan_pair_access_save", return_value=True),
                  patch.object(client, "_share_lan_catalog_cycle")):
                self.assertTrue(client._lan_game_share_update(payload)["ok"])
            access = client._party.read_access()
            self.assertEqual((access.server_id, access.address, access.token), (SERVER, "127.0.0.1", party["token"]))


class LanPairResponsivenessTests(unittest.TestCase):
    def test_pairing_answers_before_slow_ouisync_follow_up(self):
        import threading
        import time

        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        app = Application(AppConfig(bind_port=0, db_path=str(Path(tmp.name) / "state.db")))
        self.addCleanup(app._server.server_close)
        self.addCleanup(app._party.close)
        app._state.user_settings = UserSettings(nickname="Neo", theme="dark", log_level="WARNING", auto_start_sync=True,
                                                library_path_initialized=True, windows_game_drive_letter="D",
                                                linux_install_path="library", lan_mode="client")
        release = threading.Event()
        payload = {"action": "pair_server", "address": "127.0.0.1", "device_id": SERVER, "code": "1234"}
        capabilities = {"catalog_token": "llng1:" + "ab" * 64}
        with (patch("src.core.service.app.pair_server_capabilities", return_value=capabilities),
              patch.object(app, "_share_lan_catalog_cycle", side_effect=lambda: release.wait(5)) as cycle):
            started = time.monotonic()
            result = app._lan_game_share_update(payload)
            self.assertTrue(result["ok"])
            self.assertLess(time.monotonic() - started, 2)
            release.set()
            app._lan_pair_followup_thread.join(timeout=5)
            cycle.assert_called_once()


if __name__ == "__main__":
    unittest.main()
