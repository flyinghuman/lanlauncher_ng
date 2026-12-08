"""Minigame traffic over one WebSocket per connection (LLNG-415).

Used on every hop a minigame takes: the launcher window to its launcher, a player to
the party server, a player to the player who hosts the game, and the party server to
that host for players who cannot reach it directly. On the LAN the socket runs inside
the masked connection (LLNG-401), so scanners see no HTTP there either.

Messages are JSON text. A request ``{"id": n, "type": ..., "payload": {...}}`` (on the
LAN optionally with ``"token"``, the ticket of the player the action is for) gets
``{"reply": n, "result": {...}}``; events come as ``{"event": type, "id":
"<epoch>:<seq>", "data": {...}}``. A reconnecting side passes the last event id it
saw, as an event stream does with Last-Event-ID.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from src.core.api.websocket import WebSocket, WebSocketClosed, accept_key
from src.core.party.events import GAME_RESYNC_EVENT, PartyEvent, PartyEventBus

PING_SECONDS = 15.0
WAIT_SECONDS = 1.0
# Actions run beside each other, as separate requests did; key reports carry a
# running number (gameflow.newer_input), so one overtaking another does no harm.
ACTION_WORKERS = 4
MAX_ID_CHARS = 32
MAX_HEADER_LINES = 64


class GameSocketUnavailable(Exception):
    """No socket is open: the request was not sent and may go another way."""


def serve_game_socket(
    ws: WebSocket,
    *,
    bus: PartyEventBus,
    encode: Callable[[PartyEvent], str | None],
    last_event_id: str | None,
    perform: Callable[[dict], dict],
    stop: threading.Event,
    authorized: Callable[[], bool],
    shutdown: Callable[[], None],
    max_request_chars: int = 0,
    clock: Callable[[], float] = time.monotonic,
) -> None:
    """Serve one peer until it leaves, ``authorized`` turns false or ``stop`` is set.

    ``encode`` returns an event's JSON data for this peer, or None when it is not for it.
    ``perform`` gets the request (type, payload and an optional token) and returns the result.
    """
    pool = ThreadPoolExecutor(max_workers=ACTION_WORKERS, thread_name_prefix="party-ws")

    def push_events() -> None:
        try:
            seq, resync = bus.resume_point(last_event_id)
            if resync:
                ws.send_text(json.dumps({"event": GAME_RESYNC_EVENT, "id": bus.event_id(seq), "data": {"epoch": bus.epoch}}))
            last_ping = clock()
            while not ws.closed.is_set() and not stop.is_set() and not bus.closed and authorized():
                for event in bus.wait(seq, WAIT_SECONDS):
                    seq = event.seq
                    data = encode(event)
                    if data is not None:
                        head = json.dumps({"event": event.type, "id": bus.event_id(event.seq)})
                        ws.send_text(f'{head[:-1]},"data":{data}}}')
                if clock() - last_ping >= PING_SECONDS:
                    # A peer that vanished without closing shows up as a write error here.
                    ws.ping()
                    last_ping = clock()
        except WebSocketClosed:
            pass
        finally:
            # Ends the reader below, which waits on the socket.
            ws.close(1001 if stop.is_set() else 1000)
            shutdown()

    def answer(request_id: object, message: dict) -> None:
        try:
            result = perform(message)
        except Exception:  # noqa: BLE001 - one failed action must not end the channel
            logging.getLogger(__name__).exception("party_socket_action_failed type=%s", str(message.get("type"))[:60])
            result = {"ok": False, "message": "party_action_failed"}
        try:
            ws.send_text(json.dumps({"reply": request_id, "result": result}, ensure_ascii=False, allow_nan=False))
        except (WebSocketClosed, ValueError, TypeError):
            pass

    pusher = threading.Thread(target=push_events, daemon=True, name="party-ws-events")
    pusher.start()
    try:
        while True:
            text = ws.receive()
            try:
                message = json.loads(text)
            except ValueError:
                message = None
            request_id = message.get("id") if isinstance(message, dict) else None
            if not isinstance(request_id, (int, str)) or isinstance(request_id, bool) or len(str(request_id)) > MAX_ID_CHARS:
                continue  # nothing to answer to
            if max_request_chars and len(text) > max_request_chars:
                pool.submit(lambda rid=request_id: ws.send_text(json.dumps(
                    {"reply": rid, "result": {"ok": False, "message": "party_request_too_large"}})))
                continue
            request = {"type": message.get("type"), "payload": message.get("payload"), "token": message.get("token")}
            try:
                pool.submit(answer, request_id, request)
            except RuntimeError:
                break
    except WebSocketClosed:
        pass
    finally:
        ws.closed.set()
        pool.shutdown(wait=False, cancel_futures=True)
        pusher.join(timeout=WAIT_SECONDS * 2)


class _SocketWriter:
    def __init__(self, sock) -> None:
        self._sock = sock

    def write(self, data: bytes) -> int:
        self._sock.sendall(data)
        return len(data)

    def flush(self) -> None:
        pass


class GameSocketClient:
    """The connecting side of a LAN game socket (player or party server)."""

    def __init__(self, connection, reader) -> None:
        self._connection = connection
        self.sock = connection.sock
        self._ws = WebSocket(reader, _SocketWriter(connection.sock), client=True)
        self._lock = threading.Lock()
        self._next = 0
        self._pending: dict[int, list] = {}

    @classmethod
    def connect(
        cls, connection_factory, address: str, port: int, path: str, token: str, *, last_event_id: str, timeout: float,
    ) -> tuple[str, GameSocketClient | None]:
        """Open the socket: ("open", client), or ("unauthorized" | "unsupported" | "failed", None)."""
        try:
            connection = connection_factory(address, port, timeout=timeout)
        except OSError:
            return "failed", None
        try:
            connection.connect()
            key = base64.b64encode(os.urandom(16)).decode("ascii")
            lines = [
                f"GET {path} HTTP/1.1", f"Host: {address}:{port}", "Upgrade: websocket", "Connection: Upgrade",
                f"Sec-WebSocket-Key: {key}", "Sec-WebSocket-Version: 13", f"Authorization: Bearer {token}",
            ]
            if last_event_id:
                lines.append(f"Last-Event-ID: {last_event_id}")
            connection.sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("utf-8"))
            reader = connection.sock.makefile("rb")
            status_line = reader.readline(1024).decode("latin-1")
            headers: dict[str, str] = {}
            for _ in range(MAX_HEADER_LINES):
                line = reader.readline(8192).decode("latin-1").strip()
                if not line:
                    break
                name, _, value = line.partition(":")
                headers[name.strip().lower()] = value.strip()
            parts = status_line.split()
            status = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
        except (OSError, ValueError):
            connection.close()
            return "failed", None
        if status == 101 and headers.get("sec-websocket-accept") == accept_key(key):
            return "open", cls(connection, reader)
        connection.close()
        if status == 401:
            return "unauthorized", None
        # An older launcher does not know the path (404) or reads it as a plain request.
        return ("unsupported", None) if status in {400, 404, 405} else ("failed", None)

    def request(self, message: dict, timeout: float) -> dict | None:
        """Send one request and wait for its answer; None when none came in time."""
        if self._ws.closed.is_set():
            raise GameSocketUnavailable()
        waiter = threading.Event()
        with self._lock:
            self._next += 1
            request_id = self._next
            slot = self._pending[request_id] = [waiter, None]
        try:
            self._ws.send_text(json.dumps({**message, "id": request_id}))
        except WebSocketClosed as exc:
            with self._lock:
                self._pending.pop(request_id, None)
            raise GameSocketUnavailable() from exc
        waiter.wait(timeout)
        with self._lock:
            self._pending.pop(request_id, None)
        return slot[1] if isinstance(slot[1], dict) else None

    def run(self, on_event: Callable[[str, str, dict], None]) -> None:
        """Read until the socket ends: answers go to their requests, events to ``on_event``."""
        try:
            while True:
                try:
                    message = json.loads(self._ws.receive())
                except ValueError:
                    continue
                if not isinstance(message, dict):
                    continue
                if "reply" in message:
                    with self._lock:
                        slot = self._pending.get(message["reply"]) if isinstance(message["reply"], int) else None
                    if slot is not None:
                        slot[1] = message.get("result") if isinstance(message.get("result"), dict) else {}
                        slot[0].set()
                elif isinstance(message.get("event"), str) and isinstance(message.get("data"), dict):
                    on_event(str(message.get("id") or ""), message["event"], message["data"])
        except WebSocketClosed:
            pass
        finally:
            self.close()

    def close(self) -> None:
        self._ws.close()
        with self._lock:
            pending, self._pending = list(self._pending.values()), {}
        for slot in pending:
            slot[0].set()  # answers that will not come: the waiters see None
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self._connection.close()
