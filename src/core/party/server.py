"""LAN-facing party listener: authenticated SSE stream and JSON actions (ADR-0004)."""

from __future__ import annotations

import json
import logging
import socket
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from typing import Callable
from urllib.parse import parse_qs, quote, urlparse

from src.core.api.http_server import ExclusiveThreadingHTTPServer
from src.core.api.websocket import WebSocket, accept_key, valid_client_key
from src.core.party import masking
from src.core.party.events import AUDIENCE_KEY, GAME_RESYNC_EVENT, RESYNC_EVENT
from src.core.party.game_socket import serve_game_socket
from src.core.party.files import CHUNK_BYTES, FILE_ID_PATTERN
from src.core.party.identity import PartyClient
from src.core.party.netprobe import ProbeGate
from src.core.party.service import HEARTBEAT_SECONDS, PartyService, RateLimiter, stream_events

PARTY_PORT = 28385
MAX_REQUEST_BYTES = 16 * 1024
# Admins save whole info pages; 20,000 escaped characters need up to 240 KiB.
MAX_MANAGER_REQUEST_BYTES = 256 * 1024
MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_STREAMS = 128
MAX_TRANSFERS = 16
FILE_NAME_HEADER = "X-LLNG-File-Name"
API_PREFIX = "/party/v1"
GAME_EVENTS_PATH = f"{API_PREFIX}/games"
# Minigame actions and events on one WebSocket (LLNG-415); the two paths above stay for
# launchers that do not know it.
GAME_SOCKET_PATH = f"{API_PREFIX}/games/ws"
# A player's machine that runs minigames proves its key here (ADR-0005).
HOST_HELLO_PATH = f"{API_PREFIX}/host/hello"
# Game input (key changes, card moves) has its own budget next to the core actions.
GAME_RATE_PER_SECOND = 40.0
GAME_BURST = 80.0


class _PartyHttpServer(ExclusiveThreadingHTTPServer):
    # Every action is its own connection; the default backlog of 5 drops or refuses
    # connections as soon as a few players act at the same moment.
    request_queue_size = 128


class PartyLanServer:
    """Serve the party API to paired clients; only runs in LAN server mode."""

    def __init__(
        self,
        service: PartyService,
        *,
        host: str = "0.0.0.0",
        port: int = PARTY_PORT,
        max_streams: int = MAX_STREAMS,
        heartbeat_seconds: float = HEARTBEAT_SECONDS,
        rate_limiter: RateLimiter | None = None,
        game_rate_limiter: RateLimiter | None = None,
        games_only: bool = False,
        hello: Callable[[str], dict] | None = None,
    ) -> None:
        # games_only: the listener of a player who hosts minigames (ADR-0005) serves
        # the game stream, game actions and the key proof, nothing else.
        self.service = service
        self._games_only = bool(games_only)
        self._hello = hello
        self._stop = threading.Event()
        self._streams = threading.BoundedSemaphore(max(1, int(max_streams)))
        self._game_streams = threading.BoundedSemaphore(max(1, int(max_streams)))
        self._heartbeat = float(heartbeat_seconds)
        self._transfers = threading.BoundedSemaphore(MAX_TRANSFERS)
        self._limiter = rate_limiter or RateLimiter()
        self._game_limiter = game_rate_limiter or RateLimiter(GAME_RATE_PER_SECOND, GAME_BURST)
        # Connection tests for a machine whose party port this listener holds (LLNG-410).
        self.probes = ProbeGate()
        self._httpd = _PartyHttpServer((host, port), self._handler_class())
        self._httpd.daemon_threads = True
        self.port = int(self._httpd.server_address[1])
        self._thread = threading.Thread(
            target=self._httpd.serve_forever,
            kwargs={"poll_interval": 0.5},
            daemon=True,
            name="party-lan-server",
        )

    def start(self) -> None:
        self._thread.start()

    def close(self) -> None:
        self._stop.set()
        # Wake streams blocked in bus.wait() so they see the stop flag right away.
        self.service.bus.wake()
        self.service.game_bus.wake()
        if self._thread.is_alive():
            self._httpd.shutdown()
        self._httpd.server_close()
        if self._thread.is_alive():
            self._thread.join(timeout=2)

    def _handler_class(self) -> type[BaseHTTPRequestHandler]:
        owner = self

        class PartyHandler(BaseHTTPRequestHandler):
            server_version = "LLNG-Party/1"
            # Keep-alive (LLNG-400): actions arrive over reused connections instead of a new
            # connection and thread each. Every answer has a length or closes the connection;
            # an idle connection ends with the socket timeout below.
            protocol_version = "HTTP/1.1"
            # Events are small and frequent: with Nagle's algorithm each one waits for
            # the reader's (delayed) ACK of the one before, which arrives in bursts.
            disable_nagle_algorithm = True
            # Socket timeout for reads and each write; longer than the heartbeat.
            timeout = HEARTBEAT_SECONDS * 2 + 5

            def setup(self) -> None:
                super().setup()
                self.probe_served = owner.probes.take(self.connection, self.client_address[0])
                if self.probe_served:
                    return
                # Launchers mask the connection so HTTP scanners leave it alone (LLNG-401);
                # plain HTTP from older ones is answered as before.
                masking.accept(self)

            def handle(self) -> None:
                # A client that drops a kept-open connection ends it with a reset on
                # Windows; that is the normal end of a connection, not an error to report.
                if self.probe_served:
                    return  # a connection test, not HTTP
                try:
                    super().handle()
                except ConnectionError:
                    self.close_connection = True

            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                logging.getLogger(__name__).debug("party_http " + format, *args)

            def _send(self, payload: dict, status: int = HTTPStatus.OK) -> None:
                encoded = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(encoded)))
                self.send_header("Cache-Control", "no-store")
                if self.close_connection:
                    self.send_header("Connection", "close")
                self.end_headers()
                try:
                    self.wfile.write(encoded)
                except OSError:
                    self.close_connection = True

            def _client(self) -> PartyClient | None:
                header = self.headers.get("Authorization", "")
                scheme, _, token = header.partition(" ")
                if scheme.lower() != "bearer":
                    return None
                client = owner.service.registry.authenticate(token.strip())
                if client is not None:
                    owner.service.note_address(client.client_id, self.client_address[0])
                return client

            def do_GET(self) -> None:  # noqa: N802 - stdlib API signature
                parsed = urlparse(self.path)
                route = parsed.path
                if route == HOST_HELLO_PATH and owner._hello is not None:
                    nonce = parse_qs(parsed.query).get("nonce", [""])[0]
                    self._send(owner._hello(nonce) if 16 <= len(nonce) <= 128 else {"ok": False, "message": "party_action_invalid"})
                    return
                client = self._client()
                if client is None:
                    self._send({"ok": False, "message": "party_unauthorized"}, HTTPStatus.UNAUTHORIZED)
                    return
                if owner._games_only and route not in {GAME_EVENTS_PATH, GAME_SOCKET_PATH}:
                    self._send({"ok": False, "message": "party_not_found"}, HTTPStatus.NOT_FOUND)
                    return
                if route == f"{API_PREFIX}/hello":
                    admin = owner.service.admin()
                    self._send(
                        {
                            "ok": True,
                            "message": "ok",
                            "client": client.public(),
                            "server": {"client_id": admin.client_id, "nickname": admin.nickname},
                            "epoch": owner.service.bus.epoch,
                        }
                    )
                    return
                if route == f"{API_PREFIX}/events":
                    self._stream(client)
                    return
                if route == GAME_EVENTS_PATH:
                    self._stream(client, games=True)
                    return
                if route == GAME_SOCKET_PATH:
                    self._game_socket(client)
                    return
                if route.startswith(f"{API_PREFIX}/shared/"):
                    self._send_shared(route[len(f"{API_PREFIX}/shared/") :])
                    return
                prefix, _, item_id = route.rpartition("/")
                if prefix.startswith(f"{API_PREFIX}/files/"):
                    kind = prefix[len(f"{API_PREFIX}/files/") :]
                    found = owner.service.download(client, kind, item_id)
                    if found is None:
                        self._send({"ok": False, "message": "party_not_found"}, HTTPStatus.NOT_FOUND)
                        return
                    data, content_type = found
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", content_type)
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.send_header("Cache-Control", "private, max-age=86400, immutable")
                    self.end_headers()
                    try:
                        self.wfile.write(data)
                    except OSError:
                        self.close_connection = True
                    return
                self._send({"ok": False, "message": "party_not_found"}, HTTPStatus.NOT_FOUND)

            def _stream(self, client: PartyClient, *, games: bool = False) -> None:
                # The game stream neither counts for presence nor shares the stream slots.
                slots = owner._game_streams if games else owner._streams
                if not slots.acquire(blocking=False):
                    self._send({"ok": False, "message": "party_stream_limit"}, HTTPStatus.SERVICE_UNAVAILABLE)
                    return
                self.close_connection = True
                # A host's listener gives the party server's stream every event (ADR-0005).
                token = self.headers.get("Authorization", "").partition(" ")[2].strip()
                relay = games and getattr(owner.service.registry, "is_relay_ticket", lambda _token: False)(token)
                try:
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Connection", "close")  # no length: the stream ends with the connection
                    self.end_headers()
                    if not games:
                        owner.service.stream_opened(client)
                    logger = logging.getLogger(__name__)
                    logger.info(
                        "party_stream_opened client=%s channel=%s last_event_id=%s",
                        client.client_id[:7], "games" if games else "core", self.headers.get("Last-Event-ID") or "-",
                    )
                    try:
                        stream_events(
                            self._write,
                            owner.service.game_bus if games else owner.service.bus,
                            client_id=client.client_id,
                            last_event_id=self.headers.get("Last-Event-ID"),
                            stop=owner._stop,
                            # Revoked clients lose their open stream at the next event or heartbeat.
                            authorized=lambda: owner.service.registry.get(client.client_id) is not None,
                            heartbeat_seconds=owner._heartbeat,
                            resync_event=GAME_RESYNC_EVENT if games else RESYNC_EVENT,
                            relay=relay,
                        )
                    except OSError:
                        pass
                    finally:
                        if not games:
                            owner.service.stream_closed(client)
                        logger.info("party_stream_closed client=%s channel=%s", client.client_id[:7],
                                    "games" if games else "core")
                finally:
                    slots.release()

            def _game_socket(self, client: PartyClient) -> None:
                """Game actions and the game stream of one player or relay on one WebSocket (LLNG-415)."""
                key = self.headers.get("Sec-WebSocket-Key")
                if (
                    (self.headers.get("Upgrade") or "").strip().lower() != "websocket"
                    or (self.headers.get("Sec-WebSocket-Version") or "").strip() != "13"
                    or not valid_client_key(key)
                ):
                    self.close_connection = True
                    self._send({"ok": False, "message": "party_socket_invalid"}, HTTPStatus.BAD_REQUEST)
                    return
                slots = owner._game_streams
                if not slots.acquire(blocking=False):
                    self.close_connection = True
                    self._send({"ok": False, "message": "party_stream_limit"}, HTTPStatus.SERVICE_UNAVAILABLE)
                    return
                self.close_connection = True
                token = self.headers.get("Authorization", "").partition(" ")[2].strip()
                # A host's listener gives the party server's socket every event (ADR-0005).
                relay = getattr(owner.service.registry, "is_relay_ticket", lambda _token: False)(token)
                service = owner.service

                def encode(event) -> str | None:
                    if relay and event.audience is not None:
                        return json.dumps({**event.data, AUDIENCE_KEY: sorted(event.audience)},
                                          ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                    return event.encoded if (relay or event.visible_to(client.client_id)) else None

                def perform(message: dict) -> dict:
                    # The party server passes actions on for players who cannot reach the host
                    # directly; each one carries that player's ticket.
                    player = client
                    if message.get("token") is not None:
                        # Nobody else may act under another ticket over their own connection.
                        if not relay:
                            return {"ok": False, "message": "party_unauthorized", "unauthorized": True}
                        player = service.registry.authenticate(message.get("token"))
                        if player is None:
                            return {"ok": False, "message": "party_unauthorized", "unauthorized": True}
                    name = message.get("type")
                    if not service.is_game_action(name):
                        return {"ok": False, "message": "party_action_unknown"}
                    if not owner._game_limiter.allow(player.client_id):
                        return {"ok": False, "message": "party_rate_limited"}
                    return service.perform(player, name, message.get("payload"))

                connection = self.connection

                def shutdown() -> None:
                    try:
                        connection.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass

                logger = logging.getLogger(__name__)
                try:
                    self.send_response(HTTPStatus.SWITCHING_PROTOCOLS)
                    self.send_header("Upgrade", "websocket")
                    self.send_header("Connection", "Upgrade")
                    self.send_header("Sec-WebSocket-Accept", accept_key(key or ""))
                    self.end_headers()
                    logger.info("party_stream_opened client=%s channel=games_socket last_event_id=%s",
                                client.client_id[:7], self.headers.get("Last-Event-ID") or "-")
                    serve_game_socket(
                        WebSocket(self.rfile, self.wfile),
                        bus=service.game_bus,
                        encode=encode,
                        last_event_id=self.headers.get("Last-Event-ID"),
                        perform=perform,
                        stop=owner._stop,
                        # Revoked clients lose their socket at the next event or ping.
                        authorized=lambda: service.registry.get(client.client_id) is not None,
                        shutdown=shutdown,
                        max_request_chars=MAX_REQUEST_BYTES,
                    )
                except OSError:
                    pass
                finally:
                    slots.release()
                    logger.info("party_stream_closed client=%s channel=games_socket", client.client_id[:7])

            def _write(self, data: bytes) -> None:
                self.wfile.write(data)
                self.wfile.flush()

            def _upload(self, client: PartyClient, kind: str) -> None:
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    length = -1
                if length <= 0 or length > MAX_UPLOAD_BYTES:
                    self.close_connection = True
                    self._send({"ok": False, "message": "party_food_flyer_too_large"}, HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                    return
                if not owner._limiter.allow(client.client_id):
                    self._send({"ok": False, "message": "party_rate_limited"}, HTTPStatus.TOO_MANY_REQUESTS)
                    return
                data = self.rfile.read(length)
                params = {key: values[0] for key, values in parse_qs(urlparse(self.path).query).items()}
                self._send(owner.service.upload(client, kind, data, params))

            def _send_shared(self, file_id: str) -> None:
                files = owner.service.shared_files
                if not owner._transfers.acquire(blocking=False):
                    self._send({"ok": False, "message": "party_files_busy"}, HTTPStatus.SERVICE_UNAVAILABLE)
                    return
                try:
                    found = (
                        files.open_file(file_id)
                        if files is not None and FILE_ID_PATTERN.fullmatch(file_id)
                        else None
                    )
                    if found is None:
                        self._send({"ok": False, "message": "party_not_found"}, HTTPStatus.NOT_FOUND)
                        return
                    handle, size, name = found
                    with handle:
                        self.send_response(HTTPStatus.OK)
                        self.send_header("Content-Type", "application/octet-stream")
                        self.send_header("Content-Length", str(size))
                        self.send_header("X-Content-Type-Options", "nosniff")
                        self.send_header(FILE_NAME_HEADER, quote(name, safe=""))
                        self.end_headers()
                        try:
                            while chunk := handle.read(CHUNK_BYTES):
                                self.wfile.write(chunk)
                        except OSError:
                            self.close_connection = True
                finally:
                    owner._transfers.release()

            def _receive_shared(self, client: PartyClient) -> None:
                # Rejections close the connection because the body stays unread.
                self.close_connection = True
                try:
                    length = int(self.headers.get("Content-Length", "-1"))
                except ValueError:
                    length = -1
                files = owner.service.shared_files
                if files is None or length < 0:
                    self._send({"ok": False, "message": "party_action_invalid"}, HTTPStatus.BAD_REQUEST)
                    return
                # No rate limit here: a refusal would arrive while the body is still
                # being sent. Concurrency, quota and file count bound uploads instead.
                if not owner._transfers.acquire(blocking=False):
                    self._send({"ok": False, "message": "party_files_busy"}, HTTPStatus.SERVICE_UNAVAILABLE)
                    return
                try:
                    query = parse_qs(urlparse(self.path).query)
                    name = query.get("name", [""])[0]
                    folder = query.get("folder", [""])[0]
                    self._send(files.receive(client, name, length, self.rfile, folder))
                finally:
                    owner._transfers.release()

            def do_POST(self) -> None:  # noqa: N802 - stdlib API signature
                route = urlparse(self.path).path
                # Only an action whose body was read keeps the connection: an unread body
                # would be taken for the next request.
                keep = not self.close_connection
                self.close_connection = True
                client = self._client()
                if client is None:
                    self._send({"ok": False, "message": "party_unauthorized"}, HTTPStatus.UNAUTHORIZED)
                    return
                if owner._games_only and route != f"{API_PREFIX}/actions":
                    self._send({"ok": False, "message": "party_not_found"}, HTTPStatus.NOT_FOUND)
                    return
                if route == f"{API_PREFIX}/shared":
                    self._receive_shared(client)
                    return
                if route.startswith(f"{API_PREFIX}/upload/"):
                    self._upload(client, route[len(f"{API_PREFIX}/upload/") :])
                    return
                if route != f"{API_PREFIX}/actions":
                    self._send({"ok": False, "message": "party_not_found"}, HTTPStatus.NOT_FOUND)
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    length = -1
                limit = MAX_MANAGER_REQUEST_BYTES if owner.service.is_manager(client) else MAX_REQUEST_BYTES
                if length < 0 or length > limit:
                    self._send({"ok": False, "message": "party_request_too_large"}, HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                    return
                raw = self.rfile.read(length) if length else b""
                self.close_connection = not keep or len(raw) != length
                try:
                    body = json.loads(raw.decode("utf-8") if length else "{}")
                except (UnicodeError, json.JSONDecodeError):
                    body = None
                if not isinstance(body, dict):
                    # Count malformed requests against the core budget, too.
                    owner._limiter.allow(client.client_id)
                    self._send({"ok": False, "message": "party_action_invalid"}, HTTPStatus.BAD_REQUEST)
                    return
                game = owner.service.is_game_action(body.get("type"))
                if owner._games_only and not game:
                    self._send({"ok": False, "message": "party_action_unknown"}, HTTPStatus.NOT_FOUND)
                    return
                limiter = owner._game_limiter if game else owner._limiter
                if not limiter.allow(client.client_id):
                    self._send({"ok": False, "message": "party_rate_limited"}, HTTPStatus.TOO_MANY_REQUESTS)
                    return
                self._send(owner.service.perform(client, body.get("type"), body.get("payload")))

        return PartyHandler
