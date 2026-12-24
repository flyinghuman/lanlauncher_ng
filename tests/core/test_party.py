"""Tests for the LAN party foundation (LLNG-337, LLNG-338, ADR-0004)."""

from __future__ import annotations

import http.client
import json
import socket
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path

from src.core.party.connections import ConnectionPool
from src.core.party.events import GAME_RESYNC_EVENT, RESYNC_EVENT, PartyEventBus
from src.core.party.hub import PartyHub
from src.core.party.identity import (
    PartyClient,
    PartyClientRegistry,
    default_nickname,
    normalize_nickname,
)
from src.core.party.relay import PartyAccess, PartyRelay
from src.core.party.server import GAME_EVENTS_PATH, MAX_REQUEST_BYTES, PartyLanServer
from src.core.party.service import PartyService, RateLimiter, stream_events

ADMIN_ID = "AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA"
CLIENT_A = "BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB"
CLIENT_B = "CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC"


def _admin() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


def _wait_for(predicate, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


class NicknameTests(unittest.TestCase):
    def test_nicknames_are_trimmed_and_validated(self) -> None:
        self.assertEqual(normalize_nickname("  Neo   the  One "), "Neo the One")
        self.assertEqual(default_nickname(CLIENT_A), "Player-BBBB")
        for value in ("", "   ", "x" * 33, "bad\u0007name", "zero​width", None, 5):
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalize_nickname(value)


class RegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "party-clients.json"
        self.registry = PartyClientRegistry(self.path, admin_identity=_admin)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_tokens_authenticate_rotate_and_persist_only_as_hashes(self) -> None:
        tokens = [self.registry.issue(CLIENT_A) for _ in range(4)]
        # The newest three stay valid: a UDP pairing retry may deliver an older reply.
        self.assertIsNone(self.registry.authenticate(tokens[0]))
        for token in tokens[1:]:
            self.assertEqual(self.registry.authenticate(token).client_id, CLIENT_A)
        self.assertIsNone(self.registry.authenticate("x" * 43))
        self.assertIsNone(self.registry.authenticate(None))
        stored = self.path.read_text(encoding="utf-8")
        self.assertNotIn(tokens[-1], stored)

        reloaded = PartyClientRegistry(self.path, admin_identity=_admin)
        self.assertEqual(reloaded.authenticate(tokens[-1]).nickname, "Player-BBBB")

    def test_issue_rejects_invalid_client_ids(self) -> None:
        with self.assertRaises(ValueError):
            self.registry.issue("not-a-device-id")

    def test_nicknames_are_unique_case_insensitively_including_the_admin(self) -> None:
        self.registry.issue(CLIENT_A)
        self.registry.issue(CLIENT_B)
        self.assertEqual(self.registry.set_nickname(CLIENT_A, "Trinity").nickname, "Trinity")
        with self.assertRaisesRegex(ValueError, "party_nickname_taken"):
            self.registry.set_nickname(CLIENT_B, "TRINITY")
        with self.assertRaisesRegex(ValueError, "party_nickname_taken"):
            self.registry.set_nickname(CLIENT_B, "host")
        # Re-sending one's own nickname is not a collision.
        self.assertEqual(self.registry.set_nickname(CLIENT_A, "trinity").nickname, "trinity")

    def test_revoke_invalidates_every_token(self) -> None:
        token = self.registry.issue(CLIENT_A)
        self.assertTrue(self.registry.revoke(CLIENT_A))
        self.assertIsNone(self.registry.authenticate(token))
        self.assertFalse(self.registry.revoke(CLIENT_A))


class EventBusTests(unittest.TestCase):
    def test_resume_point_replays_or_requests_resync(self) -> None:
        bus = PartyEventBus(capacity=3, epoch="e1")
        events = [bus.publish("chat.message", {"n": index}) for index in range(5)]
        self.assertEqual(bus.event_id(events[-1].seq), "e1:5")
        self.assertEqual(bus.resume_point(None), (5, False))
        self.assertEqual(bus.resume_point("e1:3"), (3, False))
        self.assertEqual(bus.resume_point("e1:2"), (2, False))
        # Older than the ring buffer, another process epoch, or garbage: resync.
        self.assertEqual(bus.resume_point("e1:1"), (5, True))
        self.assertEqual(bus.resume_point("e0:4"), (5, True))
        self.assertEqual(bus.resume_point("e1:9"), (5, True))
        self.assertEqual(bus.resume_point("junk"), (5, True))
        self.assertEqual([event.seq for event in bus.wait(3, 0)], [4, 5])

    def test_publish_validates_type_and_size(self) -> None:
        bus = PartyEventBus()
        for name in ("", "Chat", "chat..x", "a" * 65, "chat message"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "party_event_type_invalid"):
                bus.publish(name, {})
        with self.assertRaisesRegex(ValueError, "party_event_too_large"):
            bus.publish("chat.message", {"text": "x" * 17000})

    def test_wait_returns_only_newer_events_in_order(self) -> None:
        bus = PartyEventBus(capacity=4)
        for number in range(6):
            bus.publish("chat.message", {"n": number})
        self.assertEqual([event.data["n"] for event in bus.wait(0, 0)], [2, 3, 4, 5])  # the buffer holds four
        self.assertEqual([event.seq for event in bus.wait(4, 0)], [5, 6])
        self.assertEqual(bus.wait(6, 0), [])

    def test_wait_wakes_on_publish_and_close(self) -> None:
        bus = PartyEventBus()
        threading.Timer(0.05, lambda: bus.publish("party.ping", {})).start()
        started = time.monotonic()
        self.assertEqual(len(bus.wait(0, 2)), 1)
        self.assertLess(time.monotonic() - started, 1.5)
        threading.Timer(0.05, bus.close).start()
        self.assertEqual(bus.wait(1, 2), [])
        with self.assertRaises(RuntimeError):
            bus.publish("party.ping", {})


class ServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = PartyClientRegistry(None, admin_identity=_admin)
        self.registry.issue(CLIENT_A)
        self.bus = PartyEventBus(epoch="e1")
        self.service = PartyService(self.registry, self.bus, admin_identity=_admin)
        self.client = self.registry.get(CLIENT_A)

    def test_actions_are_validated_and_admin_only_actions_are_refused(self) -> None:
        self.assertEqual(self.service.perform(self.client, "nope", {})["message"], "party_action_invalid")
        self.assertEqual(self.service.perform(self.client, "x.unknown", {})["message"], "party_action_unknown")
        self.assertEqual(self.service.perform(self.client, "party.ping", [])["message"], "party_action_invalid")
        self.assertTrue(self.service.perform(self.client, "party.ping", None)["ok"])
        self.assertEqual(
            self.service.perform(self.client, "identity.revoke", {"client_id": CLIENT_A})["message"],
            "party_admin_required",
        )
        self.assertTrue(self.service.perform(_admin(), "identity.revoke", {"client_id": CLIENT_A})["ok"])
        self.assertEqual(self.bus.wait(0, 0)[-1].type, "identity.revoked")

    def test_broken_handler_returns_a_stable_key(self) -> None:
        def broken(_client, _payload):
            raise RuntimeError("boom")

        self.service.register_action("test.broken", broken)
        self.assertEqual(self.service.perform(self.client, "test.broken", {})["message"], "party_action_failed")

    def test_nickname_change_is_broadcast_and_admin_uses_settings(self) -> None:
        result = self.service.perform(self.client, "identity.set_nickname", {"nickname": "Morpheus"})
        self.assertEqual(result["client"]["nickname"], "Morpheus")
        event = self.bus.wait(0, 0)[-1]
        self.assertEqual((event.type, event.data["nickname"]), ("identity.updated", "Morpheus"))
        self.assertEqual(
            self.service.perform(_admin(), "identity.set_nickname", {"nickname": "X"})["message"],
            "party_nickname_admin_settings",
        )
        self.assertEqual(
            self.service.perform(self.client, "identity.set_nickname", {"nickname": ""})["message"],
            "party_nickname_invalid",
        )

    def test_presence_counts_parallel_streams(self) -> None:
        self.service.stream_opened(self.client)
        self.service.stream_opened(self.client)
        self.service.stream_closed(self.client)
        online = {item["client_id"]: item["online"] for item in self.service.online_clients()}
        self.assertEqual(online, {ADMIN_ID: True, CLIENT_A: True})
        self.service.stream_closed(self.client)
        self.assertEqual([event.type for event in self.bus.wait(0, 0)], ["presence.joined", "presence.left"])

    def test_stream_events_filters_audience_and_sends_resync(self) -> None:
        self.bus.publish("chat.message", {"text": "old"})
        written: list[bytes] = []
        stop = threading.Event()

        def write(data: bytes) -> None:
            written.append(data)
            if b"chat.message" in data or b"keepalive" in data:
                stop.set()

        self.bus.publish("chat.private", {"text": "secret"}, audience={CLIENT_B})
        self.bus.publish("chat.message", {"text": "hi"})
        stream_events(write, self.bus, client_id=CLIENT_A, last_event_id="e0:7", stop=stop, heartbeat_seconds=0.05)
        text = b"".join(written).decode("utf-8")
        self.assertIn(f"event: {RESYNC_EVENT}", text)
        self.assertNotIn("secret", text)

        written.clear()
        stop.clear()
        stream_events(write, self.bus, client_id=CLIENT_A, last_event_id="e1:1", stop=stop, heartbeat_seconds=0.05)
        text = b"".join(written).decode("utf-8")
        self.assertIn('id: e1:3\nevent: chat.message\ndata: {"text":"hi"}', text)
        self.assertNotIn("secret", text)


    def test_relay_streams_carry_every_event_with_its_audience(self) -> None:
        written: list[bytes] = []
        stop = threading.Event()

        def write(data: bytes) -> None:
            written.append(data)
            if b"chat.message" in data:
                stop.set()

        seq = self.bus.head
        self.bus.publish("chat.private", {"text": "secret"}, audience={CLIENT_B})
        self.bus.publish("chat.message", {"text": "hi"})
        stream_events(write, self.bus, client_id=CLIENT_A, last_event_id=self.bus.event_id(seq), stop=stop,
                      heartbeat_seconds=0.05, relay=True)
        text = b"".join(written).decode("utf-8")
        self.assertIn('data: {"text":"secret","_to":["%s"]}' % CLIENT_B, text)
        self.assertIn('data: {"text":"hi"}', text)


class RateLimiterTests(unittest.TestCase):
    def test_bucket_refills_over_time(self) -> None:
        now = [0.0]
        limiter = RateLimiter(rate_per_second=2, burst=2, clock=lambda: now[0])
        self.assertTrue(limiter.allow("a"))
        self.assertTrue(limiter.allow("a"))
        self.assertFalse(limiter.allow("a"))
        self.assertTrue(limiter.allow("b"))
        now[0] = 0.5
        self.assertTrue(limiter.allow("a"))
        self.assertFalse(limiter.allow("a"))


class LanServerRelayIntegrationTests(unittest.TestCase):
    """Real HTTP listener on loopback plus the client relay."""

    def setUp(self) -> None:
        self.registry = PartyClientRegistry(None, admin_identity=_admin)
        self.token = self.registry.issue(CLIENT_A)
        self.service = PartyService(self.registry, PartyEventBus(epoch="srv"), admin_identity=_admin)
        self.server = PartyLanServer(
            self.service, host="127.0.0.1", port=0, max_streams=2, heartbeat_seconds=0.2
        )
        self.server.start()
        # Count server-side stream opens to tell a real reconnect from a still-open stream.
        self.stream_opens = 0
        original_opened = self.service.stream_opened

        def counting_opened(client):
            self.stream_opens += 1
            return original_opened(client)

        self.service.stream_opened = counting_opened
        self.local_bus = PartyEventBus(epoch="local")
        self.relay = PartyRelay(
            self.local_bus, nickname=lambda: "Trinity", heartbeat_seconds=0.2, reconnect_min_seconds=0.05
        )

    def tearDown(self) -> None:
        self.relay.close()
        self.server.close()

    def _request(self, method: str, path: str, *, token: str | None = None, body: bytes | None = None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=3)
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        if body is not None:
            headers["Content-Type"] = "application/json"
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        connection.close()
        return response.status, payload

    def service_stream_count(self) -> int:
        return self.stream_opens

    def _local_types(self) -> list[str]:
        return [event.type for event in self.local_bus.wait(0, 0)]

    def test_requests_without_valid_token_are_rejected(self) -> None:
        self.assertEqual(self._request("GET", "/party/v1/hello")[0], 401)
        self.assertEqual(self._request("GET", "/party/v1/events", token="y" * 43)[0], 401)
        status, payload = self._request("GET", "/party/v1/hello", token=self.token)
        self.assertEqual((status, payload["client"]["client_id"]), (200, CLIENT_A))
        self.assertEqual(payload["server"]["nickname"], "Host")

    def test_actions_enforce_size_and_rate_limits(self) -> None:
        too_large = json.dumps({"type": "party.ping", "payload": {"x": "y" * MAX_REQUEST_BYTES}}).encode()
        status, payload = self._request("POST", "/party/v1/actions", token=self.token, body=too_large)
        self.assertEqual((status, payload["message"]), (413, "party_request_too_large"))
        body = json.dumps({"type": "party.ping"}).encode()
        # The budget's clock stands still: slow loopback requests (Windows) let it refill.
        self.server._limiter = RateLimiter(clock=lambda: 0.0)
        statuses = [
            self._request("POST", "/party/v1/actions", token=self.token, body=body)[0] for _ in range(45)
        ]
        self.assertEqual(statuses[0], 200)
        self.assertIn(429, statuses)

    def test_relay_receives_events_sets_nickname_and_resumes_after_reconnect(self) -> None:
        self.relay.configure(PartyAccess("srv", "127.0.0.1", self.server.port, self.token))
        self.assertTrue(_wait_for(lambda: self.relay.status()["state"] == "connected"))
        self.assertTrue(_wait_for(lambda: self.registry.get(CLIENT_A).nickname == "Trinity"))
        self.assertEqual(self.relay.status()["client"]["nickname"], "Trinity")

        self.service.bus.publish("chat.message", {"text": "one"})
        self.assertTrue(_wait_for(lambda: "chat.message" in self._local_types()))

        # Drop the TCP stream; events published meanwhile arrive after the reconnect.
        opened = self.service_stream_count()
        self.relay._interrupt()
        self.assertTrue(_wait_for(lambda: self.service_stream_count() > opened))
        self.service.bus.publish("chat.message", {"text": "two"})
        self.assertTrue(
            _wait_for(
                lambda: [e.data.get("text") for e in self.local_bus.wait(0, 0) if e.type == "chat.message"]
                == ["one", "two"]
            )
        )
        self.assertNotIn(RESYNC_EVENT, self._local_types())

        result = self.relay.post_action("presence.list")
        self.assertTrue(result["ok"])
        self.assertIn(CLIENT_A, {item["client_id"] for item in result["clients"] if item["online"]})

    def test_games_have_their_own_stream_and_rate_limit(self) -> None:
        """Minigame updates travel on a separate channel and budget (no jams for the core)."""
        self.service.register_game_action("demo.input", lambda _client, _payload: {"ok": True, "message": "ok"})
        self.assertTrue(self.service.is_game_action("demo.input"))
        self.assertFalse(self.service.is_game_action("party.ping"))
        game_bus = PartyEventBus(epoch="local-games")
        game_relay = PartyRelay(game_bus, heartbeat_seconds=0.2, reconnect_min_seconds=0.05,
                                path=GAME_EVENTS_PATH, primary=False)
        self.addCleanup(game_relay.close)
        access = PartyAccess("srv", "127.0.0.1", self.server.port, self.token)
        self.relay.configure(access)
        game_relay.configure(access)
        self.assertTrue(_wait_for(lambda: self.relay.status()["state"] == "connected"))
        self.assertTrue(_wait_for(lambda: game_relay.status()["state"] == "connected"))
        self.assertTrue(_wait_for(lambda: self.service.is_online(CLIENT_A)))
        self.assertEqual(self.stream_opens, 1, "the game stream does not count as presence")
        for tick in range(300):  # more than the game replay buffer holds
            self.service.game_bus.publish("demo.tick", {"tick": tick})
        self.service.bus.publish("chat.message", {"text": "still here"})
        self.assertTrue(_wait_for(lambda: any(e.type == "demo.tick" and e.data["tick"] == 299 for e in game_bus.wait(0, 0))))
        self.assertTrue(_wait_for(lambda: any(e.type == "chat.message" for e in self.local_bus.wait(0, 0))))
        self.assertFalse(any(e.type == "demo.tick" for e in self.local_bus.wait(0, 0)))
        self.assertFalse(any(e.type == "chat.message" for e in game_bus.wait(0, 0)))
        self.assertFalse(any(e.type == "party.connection" for e in game_bus.wait(0, 0)), "only the core relay reports")
        # Game input has its own budget: using it up leaves core actions untouched. The
        # budget's clock stands still: on Windows 90 loopback requests took long enough
        # for it to refill, so the test depended on the machine's speed.
        from src.core.party.server import GAME_BURST, GAME_RATE_PER_SECOND

        self.server._game_limiter = RateLimiter(GAME_RATE_PER_SECOND, GAME_BURST, clock=lambda: 0.0)
        body = json.dumps({"type": "demo.input", "payload": {}}).encode("utf-8")
        statuses = [self._request("POST", "/party/v1/actions", token=self.token, body=body)[0] for _ in range(90)]
        self.assertIn(429, statuses)
        ping = json.dumps({"type": "party.ping", "payload": {}}).encode("utf-8")
        self.assertEqual(self._request("POST", "/party/v1/actions", token=self.token, body=ping)[0], 200)

    def test_game_relay_carries_actions_and_events_on_one_socket(self) -> None:
        # LLNG-415: minigame actions and events between launchers on one WebSocket,
        # inside the masked connection; older listeners keep the stream and requests.
        from src.core.party import relay as relay_module
        from src.core.party.game_socket import GameSocketUnavailable

        self.addCleanup(relay_module.forget_unsupported)
        self.service.register_game_action("demo.input", lambda client, _payload: {"ok": True, "message": "ok",
                                                                                     "who": client.client_id})
        token_b = self.registry.issue(CLIENT_B)
        game_bus = PartyEventBus(epoch="local-games")
        game_relay = PartyRelay(game_bus, heartbeat_seconds=0.2, reconnect_min_seconds=0.05,
                                path=GAME_EVENTS_PATH, primary=False)
        self.addCleanup(game_relay.close)
        game_relay.configure(PartyAccess("srv", "127.0.0.1", self.server.port, self.token))
        self.assertTrue(_wait_for(game_relay.socket_open))
        self.assertEqual(game_relay.request("demo.input", {}, timeout=3)["who"], CLIENT_A)
        self.assertEqual(game_relay.request("party.ping", {}, timeout=3)["message"], "party_action_unknown")
        # Only the party server's own socket may act with another player's ticket.
        self.assertTrue(game_relay.request("demo.input", {}, timeout=3, token=token_b)["unauthorized"])
        self.registry.is_relay_ticket = lambda token: token == self.token
        passing_on = PartyRelay(PartyEventBus(epoch="pass-on"), heartbeat_seconds=0.2, reconnect_min_seconds=0.05,
                                path=GAME_EVENTS_PATH, primary=False)
        self.addCleanup(passing_on.close)
        passing_on.configure(PartyAccess("srv", "127.0.0.1", self.server.port, self.token))
        self.assertTrue(_wait_for(passing_on.socket_open))
        self.assertEqual(passing_on.request("demo.input", {}, timeout=3, token=token_b)["who"], CLIENT_B)
        del self.registry.is_relay_ticket
        self.assertTrue(game_relay.request("demo.input", {}, timeout=3, token="z" * 43)["unauthorized"])
        self.service.game_bus.publish("demo.secret", {"n": 1}, audience={CLIENT_B})
        self.service.game_bus.publish("demo.tick", {"n": 2})
        self.assertTrue(_wait_for(lambda: any(e.type == "demo.tick" for e in game_bus.wait(0, 0))))
        self.assertFalse(any(e.type == "demo.secret" for e in game_bus.wait(0, 0)))
        game_relay.close()
        self.assertFalse(game_relay.socket_open())
        with self.assertRaises(GameSocketUnavailable):
            game_relay.request("demo.input", {}, timeout=1)

    def test_game_relay_falls_back_to_the_stream_for_older_listeners(self) -> None:
        from unittest.mock import patch

        from src.core.party import relay as relay_module
        from src.core.party.game_socket import GameSocketUnavailable

        self.addCleanup(relay_module.forget_unsupported)
        game_bus = PartyEventBus(epoch="local-games")
        game_relay = PartyRelay(game_bus, heartbeat_seconds=0.2, reconnect_min_seconds=0.05,
                                path=GAME_EVENTS_PATH, primary=False)
        self.addCleanup(game_relay.close)
        # A listener that does not know the socket path answers 404.
        with patch.object(relay_module, "GAME_SOCKET_PATH", "/party/v1/not-there"):
            game_relay.configure(PartyAccess("srv", "127.0.0.1", self.server.port, self.token))
            self.assertTrue(_wait_for(lambda: game_relay.status()["state"] == "connected"))
        self.assertFalse(game_relay.socket_open())
        with self.assertRaises(GameSocketUnavailable):
            game_relay.request("demo.input", {}, timeout=1)
        self.service.game_bus.publish("demo.tick", {"n": 3})
        self.assertTrue(_wait_for(lambda: any(e.type == "demo.tick" for e in game_bus.wait(0, 0))))

    def test_game_stream_resync_uses_its_own_event(self) -> None:
        chunks: list[bytes] = []
        bus = PartyEventBus(epoch="games")
        stop = threading.Event()
        stop.set()
        stream_events(chunks.append, bus, client_id=CLIENT_A, last_event_id="old:5", stop=stop,
                      resync_event=GAME_RESYNC_EVENT)
        self.assertIn(b"event: games.resync", b"".join(chunks))

    def test_connection_changes_are_logged_on_client_and_server(self) -> None:
        with self.assertLogs("src.core.party", level="INFO") as logs:
            self.relay.configure(PartyAccess("srv", "127.0.0.1", self.server.port, self.token))
            self.assertTrue(_wait_for(lambda: self.relay.status()["state"] == "connected"))
            self.relay._interrupt()
            self.assertTrue(
                _wait_for(lambda: sum("party_stream_opened" in line for line in logs.output) >= 2)
            )
            # The server notices the dropped stream at its next heartbeat write.
            self.assertTrue(_wait_for(lambda: any("party_stream_closed" in line for line in logs.output)))
        output = "\n".join(logs.output)
        self.assertIn("party_relay_state channel=core state=connected previous=connecting", output)
        self.assertIn(f"party_stream_opened client={CLIENT_A[:7]} channel=core last_event_id=-", output)
        self.assertIn("party_stream_closed", output)
        self.assertIn("party_relay_state channel=core state=connecting previous=connected error=party_server_unreachable", output)

    def test_revoked_client_loses_its_stream_and_reports_unauthorized(self) -> None:
        self.relay.configure(PartyAccess("srv", "127.0.0.1", self.server.port, self.token))
        self.assertTrue(_wait_for(lambda: self.relay.status()["state"] == "connected"))
        self.service.perform(_admin(), "identity.revoke", {"client_id": CLIENT_A})
        self.assertTrue(_wait_for(lambda: self.relay.status()["state"] == "unauthorized"))
        self.assertEqual(self.relay.status()["last_error"], "party_unauthorized")
        self.assertIn("party.connection", self._local_types())

    def test_stream_cap_refuses_extra_streams(self) -> None:
        connections = []
        for _ in range(2):
            connection = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=3)
            connection.request("GET", "/party/v1/events", headers={"Authorization": f"Bearer {self.token}"})
            self.assertEqual(connection.getresponse().status, 200)
            connections.append(connection)
        status, payload = self._request("GET", "/party/v1/events", token=self.token)
        self.assertEqual((status, payload["message"]), (503, "party_stream_limit"))
        for connection in connections:
            connection.close()

    def test_listener_sends_small_events_at_once_and_queues_many_connections(self) -> None:
        # Nagle's algorithm would hold back every second game event until the reader's
        # delayed ACK; the default backlog of 5 refuses connections under load.
        handler = self.server._httpd.RequestHandlerClass
        self.assertTrue(handler.disable_nagle_algorithm)
        self.assertGreaterEqual(self.server._httpd.request_queue_size, 64)

    def _count_connections(self) -> list[int]:
        accepted = [0]
        original = self.server._httpd.get_request

        def counting():
            accepted[0] += 1
            return original()

        self.server._httpd.get_request = counting
        return accepted

    def test_actions_reuse_one_connection(self) -> None:
        # LLNG-400: a connection and a listener thread per action made games that report
        # every key change slow; now the actions of a client share kept-open connections.
        accepted = self._count_connections()
        with self.relay._lock:
            self.relay._access = PartyAccess("srv", "127.0.0.1", self.server.port, self.token)
        for _ in range(5):
            self.assertTrue(self.relay.post_action("party.ping")["ok"])
        self.assertEqual(accepted[0], 1)
        # An answer that leaves the request body unread closes its connection, and the
        # next action still arrives (on a new one).
        self.assertEqual(self.relay.post_action("chat.send", {"text": "x" * 20000})["message"], "party_request_too_large")
        self.assertTrue(self.relay.post_action("party.ping")["ok"])
        self.assertEqual(accepted[0], 2, "the refused request closed the first connection")

    def test_an_action_survives_a_connection_the_listener_closed(self) -> None:
        with self.relay._lock:
            self.relay._access = PartyAccess("srv", "127.0.0.1", self.server.port, self.token)
        self.assertTrue(self.relay.post_action("party.ping")["ok"])
        (_since, pooled), = self.relay._pool._idle[("127.0.0.1", self.server.port)]
        pooled.sock.shutdown(socket.SHUT_RDWR)  # as if the listener's idle timeout had ended it
        self.assertTrue(self.relay.post_action("party.ping")["ok"])

    def test_pool_drops_old_connections_and_keeps_few(self) -> None:
        now = [0.0]
        made = []

        class Fake:
            def __init__(self, *_args, **_kwargs) -> None:
                self.closed = False
                self.sock = None
                made.append(self)

            def request(self, *_args, **_kwargs) -> None:
                pass

            def getresponse(self):
                return types.SimpleNamespace(status=200, will_close=False, read=lambda _limit: b"{}")

            def close(self) -> None:
                self.closed = True

        pool = ConnectionPool(Fake, max_idle=1, idle_seconds=10.0, clock=lambda: now[0])
        self.assertEqual(pool.request("h", 1, "POST", "/x"), (200, b"{}"))
        pool.request("h", 1, "POST", "/x")
        self.assertEqual(len(made), 1, "the idle connection is used again")
        now[0] = 11.0
        pool.request("h", 1, "POST", "/x")
        self.assertEqual((len(made), made[0].closed), (2, True), "too old: closed and replaced")
        extra = Fake()
        pool._give(("h", 1), extra)
        self.assertTrue(extra.closed, "more than max_idle are not kept")
        pool.close()
        self.assertTrue(made[1].closed)

    def test_failed_sends_are_logged(self) -> None:
        relay = PartyRelay(PartyEventBus())
        self.addCleanup(relay.close)
        self.server.close()
        with relay._lock:
            relay._access = PartyAccess("srv", "127.0.0.1", self.server.port, self.token)
        with self.assertLogs("src.core.party.relay", level="INFO") as logs:
            self.assertEqual(relay.post_action("chat.send", {"text": "hi"})["message"], "party_server_unreachable")
        self.assertTrue(any("party_action_send_failed action=chat.send" in line for line in logs.output))

    def test_unreachable_server_reports_a_stable_key(self) -> None:
        port = self.server.port
        self.server.close()
        self.relay.configure(PartyAccess("srv", "127.0.0.1", port, self.token))
        self.assertTrue(_wait_for(lambda: self.relay.status()["last_error"] == "party_server_unreachable"))
        self.assertEqual(self.relay.post_action("party.ping")["message"], "party_server_unreachable")


class PartyHubTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.nickname = "Host"
        self.hub = PartyHub(
            Path(self.temp.name),
            device_id=lambda: ADMIN_ID,
            nickname=lambda: self.nickname,
            host="127.0.0.1",
            port=0,
        )

    def tearDown(self) -> None:
        self.hub.close()
        self.temp.cleanup()

    def test_off_role_serves_nothing(self) -> None:
        self.hub.refresh("off")
        self.assertEqual(self.hub.status()["role"], "off")
        self.assertIsNone(self.hub.issue_capability(CLIENT_A))
        self.assertIsNone(self.hub.stream_source())
        self.assertEqual(self.hub.action({"type": "party.ping"})["message"], "party_disabled")

    def test_server_role_issues_capabilities_and_acts_as_admin(self) -> None:
        self.hub.refresh("server")
        capability = self.hub.issue_capability(CLIENT_A)
        self.assertGreater(capability["port"], 0)
        self.assertEqual(self.hub.registry.authenticate(capability["token"]).client_id, CLIENT_A)
        status = self.hub.status()
        self.assertEqual((status["role"], status["state"]), ("server", "serving"))
        self.assertTrue(status["client"]["admin"])
        result = self.hub.action({"type": "identity.revoke", "payload": {"client_id": CLIENT_A}})
        self.assertTrue(result["ok"])
        self.hub.refresh("client")
        self.assertIsNone(self.hub.issue_capability(CLIENT_A))

    def test_client_role_pairs_with_a_server_hub_end_to_end(self) -> None:
        server_dir = tempfile.TemporaryDirectory()
        self.addCleanup(server_dir.cleanup)
        server = PartyHub(
            Path(server_dir.name), device_id=lambda: CLIENT_B, nickname=lambda: "Server", host="127.0.0.1", port=0
        )
        self.addCleanup(server.close)
        server.refresh("server")
        capability = server.issue_capability(ADMIN_ID)

        self.hub.refresh("client")
        self.assertFalse(self.hub.save_access(CLIENT_B, "127.0.0.1", {"port": "x", "token": "t"}))
        self.assertFalse(self.hub.save_access(CLIENT_B, "not-an-ip", capability))
        self.assertTrue(self.hub.save_access(CLIENT_B, "127.0.0.1", capability))
        self.assertEqual(self.hub.read_access().port, capability["port"])
        self.assertTrue(_wait_for(lambda: self.hub.status().get("state") == "connected"))
        self.assertTrue(_wait_for(lambda: server.registry.get(ADMIN_ID).nickname == "Host"))

        self.nickname = "Hostess"
        self.hub.refresh("client")
        self.assertTrue(_wait_for(lambda: server.registry.get(ADMIN_ID).nickname == "Hostess"))
        self.assertTrue(self.hub.action({"type": "party.ping"})["ok"])
        self.assertEqual(self.hub.action({"type": 5})["message"], "party_action_invalid")
        bus, client_id, _open, _close = self.hub.stream_source()
        self.assertIs(bus, self.hub.local_bus)
        self.assertEqual(client_id, ADMIN_ID)

    def test_kids_mode_follows_the_server_and_holds_without_it(self) -> None:
        server_dir = tempfile.TemporaryDirectory()
        self.addCleanup(server_dir.cleanup)
        server = PartyHub(
            Path(server_dir.name), device_id=lambda: CLIENT_B, nickname=lambda: "Server", host="127.0.0.1", port=0
        )
        self.addCleanup(server.close)
        server.refresh("server")
        capability = server.issue_capability(ADMIN_ID)
        server.action({"type": "kids.set_games", "payload": {"games": ["0ad"]}})

        self.hub.refresh("client")
        self.hub.save_access(CLIENT_B, "127.0.0.1", capability)
        self.assertTrue(_wait_for(lambda: self.hub.status().get("state") == "connected"))
        self.assertIsNone(self.hub.kids_mode.allowed())
        server.action({"type": "kids.set_child", "payload": {"client_id": ADMIN_ID, "child": True}})
        self.assertTrue(_wait_for(lambda: self.hub.kids_mode.allowed() == frozenset({"0ad"})))
        server.action({"type": "kids.set_games", "payload": {"games": ["0ad", "openttd"]}})
        self.assertTrue(_wait_for(lambda: self.hub.kids_mode.allows("openttd")))

        server.close()
        self.hub.refresh("off")
        self.assertEqual(self.hub.kids_mode.status(), {"active": True, "games": ["0ad", "openttd"]})


if __name__ == "__main__":
    unittest.main()
