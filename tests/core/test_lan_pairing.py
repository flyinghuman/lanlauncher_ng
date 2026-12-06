"""LAN pairing requires a bounded, explicitly issued approval code."""

from dataclasses import replace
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
        payload = {"catalog_token": "read-only-token", "catalog_hash": "ab" * 20}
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

    def test_pairing_returns_persisted_endpoints_of_previously_paired_clients(self):
        payload = {
            "catalog_token": "read-only-token",
            "catalog_hash": "ab" * 20,
            "peer_addrs": ["quic/0.0.0.0:32100"],
        }
        with TemporaryDirectory() as tmp:
            storage = Path(tmp) / "pairing.json"
            pairing = LanPairing(lambda: SERVER, Mock(return_value=payload), storage=storage)
            code = pairing.begin()
            server = LanDiscoveryServer(
                lambda: {"device_id": SERVER}, pairing=pairing, host="127.0.0.1", port=0
            )
            server.start()
            try:
                first = pair_server_capabilities(
                    "127.0.0.1", SERVER, CLIENT, code, port=server.port,
                    peer_addrs=["quic/0.0.0.0:32101"], timeout=.5,
                )
                self.assertNotIn("known_peer_addrs", first)
                second = pair_server_capabilities(
                    "127.0.0.1", SERVER, OTHER, code, port=server.port,
                    peer_addrs=["quic/0.0.0.0:32102"], timeout=.5,
                )
                self.assertEqual(second["known_peer_addrs"], ["quic/127.0.0.1:32101"])
                self.assertEqual(second["peer_addrs"], ["quic/0.0.0.0:32100"])
            finally:
                server.close()

            restored = LanPairing(lambda: SERVER, Mock(return_value=payload), storage=storage)
            restarted_server = LanDiscoveryServer(
                lambda: {"device_id": SERVER}, pairing=restored, host="127.0.0.1", port=0
            )
            restarted_server.start()
            try:
                third = pair_server_capabilities(
                    "127.0.0.1", SERVER, "-".join(["DDDDDDD"] * 8), code,
                    port=restarted_server.port,
                    peer_addrs=["quic/0.0.0.0:32103"], timeout=.5,
                )
                self.assertEqual(
                    third["known_peer_addrs"],
                    ["quic/127.0.0.1:32101", "quic/127.0.0.1:32102"],
                )
            finally:
                restarted_server.close()

    def test_pairing_peer_endpoints_are_bound_to_the_request_proof(self):
        pairing = LanPairing(lambda: SERVER, Mock(return_value={"catalog_token": "token"}))
        code = pairing.begin()
        signed = request(code, peer_addrs=["quic/0.0.0.0:32101"])
        signed["peer_addrs"] = ["quic/0.0.0.0:32102"]
        self.assertIsNone(pairing.accept(signed, observed_address="10.0.0.1"))

    def test_pairing_capabilities_are_bound_into_response_proof_and_size_limited(self):
        pairing = LanPairing(lambda: SERVER, Mock(return_value={"catalog_token": "token-a"}))
        with patch("src.core.sync.lan_discovery.secrets.randbelow", return_value=1234):
            code = pairing.begin()
        response = pairing.accept(request(code))
        self.assertIsNotNone(response)
        changed = {**response, "capabilities": {"catalog_token": "token-b"}}
        self.assertNotEqual(response["proof"], _pair_proof(code, "response", response["nonce"], SERVER, CLIENT, changed["capabilities"]))

        oversized = LanPairing(lambda: SERVER, Mock(return_value={"token": "x" * 7000}))
        with patch("src.core.sync.lan_discovery.secrets.randbelow", return_value=1234):
            oversized_code = oversized.begin()
        self.assertIsNone(oversized.accept(request(oversized_code)))

    def test_local_actions_require_roles_and_use_ouisync_after_pairing(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        app = Application(AppConfig(bind_port=0, db_path=str(Path(tmp.name) / "state.db")))
        self.addCleanup(app._server.server_close)
        settings = UserSettings(nickname="Host", theme="dark", log_level="WARNING", auto_start_sync=True,
                                library_path_initialized=True, windows_game_drive_letter="D", linux_install_path="library", lan_mode="server")
        app._state.user_settings = settings
        app._lan_discovery = Mock()
        ouisync = Mock()
        ouisync.network_listener_addrs.return_value = []
        with patch.object(app, "_sync_provider_for_type", return_value=ouisync):
            self.assertEqual(len(app._lan_game_share_update({"action": "begin_pairing"})["code"]), 4)
            first_code = app._lan_game_share_update({"action": "begin_pairing"})["code"]
            renewed = app._lan_game_share_update({"action": "renew_pairing"})
            self.assertTrue(renewed["ok"])
            self.assertNotEqual(renewed["code"], first_code)
            self.assertEqual(renewed["expires_in"], PAIRING_LIFETIME_SECONDS)
            app._state.user_settings = replace(settings, lan_mode="client")
            payload = {"action": "pair_server", "address": "127.0.0.1", "device_id": SERVER, "code": "1234"}
            with patch("src.core.service.app.pair_server_capabilities", return_value=None) as pair:
                self.assertEqual(app._lan_game_share_update(payload)["message"], "lan_pair_no_reply")
                pair.assert_called_once()
            with (patch("src.core.service.app.pair_server_capabilities", return_value={
                    "catalog_token": "token", "catalog_hash": "ab" * 20,
                    "peer_addrs": ["quic/127.0.0.1:12345"],
                    "known_peer_addrs": ["quic/10.0.0.5:2345"],
                  }), patch.object(app, "_lan_pair_access_save", return_value=True) as save,
                  patch.object(app, "_ouisync_lan_catalog_cycle") as materialize):
                self.assertTrue(app._lan_game_share_update(payload)["ok"])
                # Ouisync follow-up work runs after the response.
                app._lan_pair_followup_thread.join(timeout=5)
                save.assert_called_once_with(
                    SERVER, "token", "ab" * 20,
                    ["quic/127.0.0.1:12345", "quic/10.0.0.5:2345"],
                )
                materialize.assert_called_once()
                ouisync.add_network_peers.assert_called_with(
                    ["quic/127.0.0.1:12345", "quic/10.0.0.5:2345"]
                )
            with patch("src.core.service.app.pair_server_capabilities", return_value={}):
                self.assertEqual(app._lan_game_share_update(payload)["message"], "lan_pair_catalog_missing")
            self.assertFalse(app._lan_game_share_update({"action": "begin_pairing"})["ok"])

    def test_pairing_capability_issue_and_client_storage(self):
        with TemporaryDirectory() as tmp:
            app = Application(AppConfig(bind_port=0, db_path=str(Path(tmp) / "state.db")))
            self.addCleanup(app._server.server_close)
            app._state.user_settings = replace(
                UserSettings(nickname="Host", theme="dark", log_level="WARNING", auto_start_sync=True,
                             library_path_initialized=True, windows_game_drive_letter="D",
                             linux_install_path="library", lan_mode="server"),
                lan_mode="server",
            )
            publisher = Mock()
            publisher.publish_lan_game.return_value = {"read_token": "secret", "info_hash": "ab" * 20}
            with patch.object(app, "_sync_provider_for_type", return_value=publisher):
                issued = app._lan_pairing_issue_capabilities(CLIENT)
            self.assertEqual(issued, {
                "catalog_token": "secret", "catalog_hash": "ab" * 20, "peer_addrs": []
            })
            catalog_folder = str(Path("library") / "locallansync")
            publisher.publish_lan_game.assert_called_once_with(
                catalog_folder,
                str(
                    Path(catalog_folder).resolve()
                    / ".ouisync"
                    / "lan-repository"
                ),
            )
            self.assertTrue(app._lan_pair_access_save(SERVER, "secret", "ab" * 20))
            saved = app._lan_pair_access_read()
            self.assertEqual(saved["catalog_token"], "secret")
            self.assertEqual(saved["catalog_hash"], "ab" * 20)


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
            publisher.publish_lan_game.return_value = {"read_token": "secret", "info_hash": "ab" * 20}
            publisher.network_listener_addrs.return_value = []
            with patch.object(app, "_sync_provider_for_type", return_value=publisher):
                self.assertNotIn("party", app._lan_pairing_issue_capabilities(CLIENT))
                app._party.refresh(app._party_role())
                issued = app._lan_pairing_issue_capabilities(CLIENT)
            party = issued["party"]
            self.assertEqual(app._party.registry.authenticate(party["token"]).client_id, CLIENT)

        with TemporaryDirectory() as tmp:
            client = self._app(tmp, "client")
            client._party.refresh(client._party_role())
            ouisync = Mock()
            ouisync.network_listener_addrs.return_value = []
            payload = {"action": "pair_server", "address": "127.0.0.1", "device_id": SERVER, "code": "1234"}
            with (patch.object(client, "_sync_provider_for_type", return_value=ouisync),
                  patch("src.core.service.app.pair_server_capabilities", return_value={**issued}),
                  patch.object(client, "_lan_pair_access_save", return_value=True),
                  patch.object(client, "_ouisync_lan_catalog_cycle")):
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
        ouisync = Mock()
        ouisync.network_listener_addrs.side_effect = RuntimeError("ouisync restarting")
        ouisync.add_network_peers.side_effect = lambda _addrs: release.wait(5)
        payload = {"action": "pair_server", "address": "127.0.0.1", "device_id": SERVER, "code": "1234"}
        capabilities = {"catalog_token": "token", "catalog_hash": "ab" * 20, "peer_addrs": ["quic/127.0.0.1:20209"]}
        with (patch.object(app, "_sync_provider_for_type", return_value=ouisync),
              patch("src.core.service.app.pair_server_capabilities", return_value=capabilities) as pair,
              patch.object(app, "_ouisync_lan_catalog_cycle") as cycle):
            started = time.monotonic()
            result = app._lan_game_share_update(payload)
            self.assertTrue(result["ok"])
            self.assertLess(time.monotonic() - started, 2)
            # Our own listener addresses are optional for pairing.
            self.assertEqual(pair.call_args.kwargs["peer_addrs"], [])
            cycle.assert_not_called()
            release.set()
            app._lan_pair_followup_thread.join(timeout=5)
            cycle.assert_called_once()
        self.assertIsNotNone(app._lan_pair_access_read())
