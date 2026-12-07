"""Masked party connections (LLNG-401): nothing on the wire looks like HTTP."""

from __future__ import annotations

import http.client
import json
import socket
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from src.core.party import masking
from src.core.party.events import PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.relay import PartyAccess, PartyRelay
from src.core.party.server import PartyLanServer
from src.core.party.service import PartyService

ADMIN_ID = "-".join(["A" * 7] * 8)
CLIENT_A = "-".join(["B" * 7] * 8)


def _admin() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class _Tap(threading.Thread):
    """A TCP forwarder between client and listener that records both directions."""

    def __init__(self, target_port: int) -> None:
        super().__init__(daemon=True)
        self._target = target_port
        self._listener = socket.create_server(("127.0.0.1", 0))
        self.port = self._listener.getsockname()[1]
        self.sent = bytearray()
        self.received = bytearray()

    def run(self) -> None:
        while True:
            try:
                client, _address = self._listener.accept()
            except OSError:
                return
            upstream = socket.create_connection(("127.0.0.1", self._target))
            for source, sink, log in ((client, upstream, self.sent), (upstream, client, self.received)):
                threading.Thread(target=self._pump, args=(source, sink, log), daemon=True).start()

    @staticmethod
    def _pump(source: socket.socket, sink: socket.socket, log: bytearray) -> None:
        try:
            while chunk := source.recv(65536):
                log.extend(chunk)
                sink.sendall(chunk)
        except OSError:
            pass
        finally:
            for sock in (source, sink):
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def close(self) -> None:
        self._listener.close()


class MaskTests(unittest.TestCase):
    def test_the_mask_continues_across_calls_and_undoes_itself(self) -> None:
        nonce = bytes(range(16))
        data = bytes(range(256)) * 3
        whole = masking._Mask(nonce, b"c").apply(data)
        pieces = masking._Mask(nonce, b"c")
        self.assertEqual(b"".join(pieces.apply(data[start:start + 37]) for start in range(0, len(data), 37)), whole)
        self.assertEqual(masking._Mask(nonce, b"c").apply(whole), data)
        self.assertNotEqual(masking._Mask(nonce, b"s").apply(data), whole, "each direction has its own key")
        self.assertEqual(masking._Mask(nonce, b"c").apply(b""), b"")


class MaskedChannelTests(unittest.TestCase):
    def setUp(self) -> None:
        masking.forget_plain()
        self.addCleanup(masking.forget_plain)
        self.registry = PartyClientRegistry(None, admin_identity=_admin)
        self.token = self.registry.issue(CLIENT_A)
        self.service = PartyService(self.registry, PartyEventBus(epoch="srv"), admin_identity=_admin)
        self.server = PartyLanServer(self.service, host="127.0.0.1", port=0, heartbeat_seconds=0.2)
        self.server.start()
        self.addCleanup(self.server.close)
        self.tap = _Tap(self.server.port)
        self.tap.start()
        self.addCleanup(self.tap.close)

    def test_actions_and_events_cross_the_lan_without_looking_like_http(self) -> None:
        local = PartyEventBus(epoch="local")
        relay = PartyRelay(local, nickname=lambda: "Trinity", heartbeat_seconds=0.2, reconnect_min_seconds=0.05)
        self.addCleanup(relay.close)
        relay.configure(PartyAccess("srv", "127.0.0.1", self.tap.port, self.token))
        deadline = threading.Event()
        for _ in range(100):
            if relay.status()["state"] == "connected":
                break
            deadline.wait(0.05)
        self.assertEqual(relay.status()["state"], "connected")
        self.assertTrue(relay.post_action("party.ping")["ok"])
        self.service.bus.publish("test.hello", {"text": "hi"})
        for _ in range(100):
            if any(event.type == "test.hello" for event in local.wait(0, 0)):
                break
            deadline.wait(0.05)
        self.assertTrue(any(event.type == "test.hello" for event in local.wait(0, 0)))
        relay.close()
        sent, received = bytes(self.tap.sent), bytes(self.tap.received)
        self.assertTrue(sent.startswith(masking.PREFIX))
        self.assertTrue(received.startswith(masking.ACK))
        for marker in (b"HTTP/1.", b"POST ", b"GET ", b"Authorization", b"Content-Type", b"text/event-stream",
                       self.token.encode("ascii"), b"test.hello"):
            self.assertNotIn(marker, sent, marker)
            self.assertNotIn(marker, received, marker)

    def test_plain_http_from_an_older_launcher_is_still_answered(self) -> None:
        connection = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=3)
        self.addCleanup(connection.close)
        connection.request("GET", "/party/v1/hello", headers={"Authorization": f"Bearer {self.token}"})
        response = connection.getresponse()
        self.assertEqual((response.status, json.loads(response.read())["ok"]), (200, True))

    def test_a_masked_connection_is_kept_open_for_the_next_request(self) -> None:
        connection = masking.MaskedHTTPConnection("127.0.0.1", self.server.port, timeout=3)
        self.addCleanup(connection.close)
        for _ in range(3):
            connection.request("GET", "/party/v1/hello", headers={"Authorization": f"Bearer {self.token}"})
            response = connection.getresponse()
            self.assertEqual((response.status, json.loads(response.read())["ok"]), (200, True))
            self.assertFalse(response.will_close)
        self.assertTrue(connection.masked)

    def test_a_dropped_connection_is_not_reported_as_an_error(self) -> None:
        # Windows ends a dropped keep-alive connection with a reset in the listener's read.
        handler = self.server._httpd.RequestHandlerClass
        reported = []
        self.server._httpd.handle_error = lambda *_args: reported.append(1)
        original = handler.handle_one_request

        def reset(_self) -> None:
            raise ConnectionResetError(10054, "reset")

        handler.handle_one_request = reset
        self.addCleanup(setattr, handler, "handle_one_request", original)
        with socket.create_connection(("127.0.0.1", self.server.port), timeout=3) as sock:
            sock.sendall(b"GET /party/v1/hello HTTP/1.1\r\n\r\n")
            self.assertEqual(sock.recv(64), b"")
        self.assertEqual(reported, [])

    def test_a_broken_first_line_ends_the_connection(self) -> None:
        with socket.create_connection(("127.0.0.1", self.server.port), timeout=3) as sock:
            sock.sendall(masking.PREFIX + b"z" * masking.NONCE_HEX + b"\n")
            self.assertEqual(sock.recv(64), b"")


class OlderListenerTests(unittest.TestCase):
    """A listener without masking, as launchers before this change run it."""

    def setUp(self) -> None:
        masking.forget_plain()
        self.addCleanup(masking.forget_plain)

        class Plain(BaseHTTPRequestHandler):
            def log_message(self, *_args) -> None:
                pass

            def do_GET(self) -> None:  # noqa: N802 - stdlib API signature
                body = b'{"ok": true}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Plain)
        self.httpd.daemon_threads = True
        threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def test_the_client_falls_back_to_plain_http_and_remembers_it(self) -> None:
        port = self.httpd.server_address[1]
        for _ in range(2):
            connection = masking.MaskedHTTPConnection("127.0.0.1", port, timeout=3)
            connection.request("GET", "/x")
            response = connection.getresponse()
            self.assertEqual((response.status, response.read()), (200, b'{"ok": true}'))
            self.assertFalse(connection.masked)
            connection.close()
        self.assertTrue(masking._known_plain(("127.0.0.1", port)))


if __name__ == "__main__":
    unittest.main()
