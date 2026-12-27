"""Client-side relay: keep the server's party stream and re-publish it locally."""

from __future__ import annotations

import http.client
import ipaddress
import json
import logging
import socket
import threading
import time
from dataclasses import dataclass
from typing import Callable

from src.core.party.connections import ConnectionPool
from src.core.party.events import EVENT_TYPE_PATTERN, PartyEventBus
from src.core.party.game_socket import GameSocketClient, GameSocketUnavailable
from src.core.party.identity import TOKEN_PATTERN
from src.core.party.masking import MaskedHTTPConnection
from urllib.parse import quote, unquote, urlencode

from src.core.party.server import (
    API_PREFIX,
    FILE_NAME_HEADER,
    GAME_EVENTS_PATH,
    GAME_SOCKET_PATH,
    MAX_MANAGER_REQUEST_BYTES,
    MAX_REQUEST_BYTES,
    MAX_UPLOAD_BYTES,
)
from src.core.party.service import HEARTBEAT_SECONDS

RECONNECT_MIN_SECONDS = 1.0
RECONNECT_MAX_SECONDS = 30.0
UNAUTHORIZED_RETRY_SECONDS = 60.0
CONNECTION_EVENT = "party.connection"
_MAX_LINE_BYTES = 64 * 1024
# Replies can be much larger than requests, for example a long shared file list.
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
# The server may need a while to flush a large file to disk before it answers.
TRANSFER_TIMEOUT_SECONDS = 120.0
# A listener without the game socket (an older launcher) is asked again after this.
SOCKET_UNSUPPORTED_SECONDS = 300.0

_unsupported_lock = threading.Lock()
_socket_unsupported: dict[tuple[str, int], float] = {}


class RemoteFile:
    """A shared file being streamed from the party server."""

    def __init__(self, response: http.client.HTTPResponse, connection: http.client.HTTPConnection) -> None:
        self._response = response
        self._connection = connection

    def read(self, size: int) -> bytes:
        try:
            return self._response.read(size)
        except http.client.HTTPException as exc:
            raise OSError("party_server_unreachable") from exc

    def close(self) -> None:
        self._response.close()
        self._connection.close()


@dataclass(frozen=True)
class PartyAccess:
    server_id: str
    address: str
    port: int
    token: str

    @classmethod
    def parse(cls, value: object) -> PartyAccess | None:
        if not isinstance(value, dict):
            return None
        server_id, address, port, token = (
            value.get("server_id"),
            value.get("address"),
            value.get("port"),
            value.get("token"),
        )
        if not isinstance(server_id, str) or not server_id:
            return None
        if type(port) is not int or not 1 <= port <= 65535:
            return None
        if not isinstance(token, str) or not TOKEN_PATTERN.fullmatch(token):
            return None
        try:
            parsed = ipaddress.ip_address(str(address))
        except ValueError:
            return None
        if parsed.version != 4 or parsed.is_multicast or parsed.is_unspecified:
            return None
        return cls(server_id=server_id, address=str(parsed), port=port, token=token)

    def to_dict(self) -> dict:
        return {
            "server_id": self.server_id,
            "address": self.address,
            "port": self.port,
            "token": self.token,
        }


class PartyRelay:
    """Hold one SSE connection to the party server, with reconnect and replay."""

    def __init__(
        self,
        local_bus: PartyEventBus,
        *,
        nickname: Callable[[], str] = lambda: "",
        on_connected: Callable[[], None] = lambda: None,
        heartbeat_seconds: float = HEARTBEAT_SECONDS,
        reconnect_min_seconds: float = RECONNECT_MIN_SECONDS,
        connection_factory: Callable[..., http.client.HTTPConnection] = MaskedHTTPConnection,
        path: str = f"{API_PREFIX}/events",
        primary: bool = True,
    ) -> None:
        # A secondary relay (the game channel) only mirrors its stream: it neither
        # reports the connection state nor sends the nickname.
        self._path = path
        self._primary = primary
        self._bus = local_bus
        self._nickname = nickname
        self._on_connected = on_connected
        self._heartbeat = float(heartbeat_seconds)
        self._reconnect_min = float(reconnect_min_seconds)
        self._connection_factory = connection_factory
        self._pool = ConnectionPool(connection_factory)
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._closed = threading.Event()
        self._access: PartyAccess | None = None
        self._state = "disabled"
        self._last_error = ""
        self._client: dict = {}
        self._sent_nickname = ""
        self._last_event_id = ""
        self._connection: http.client.HTTPConnection | None = None
        self._stream_socket: socket.socket | None = None
        self._game_socket: GameSocketClient | None = None
        self._thread: threading.Thread | None = None

    def configure(self, access: PartyAccess | None) -> None:
        with self._lock:
            if access == self._access:
                return
            self._access = access
            self._last_event_id = ""
            self._sent_nickname = ""
            self._client = {}
            self._set_state_locked("connecting" if access else "disabled", "")
            if access is not None and (self._thread is None or not self._thread.is_alive()):
                name = "party-relay" if self._primary else "party-relay-games"
                self._thread = threading.Thread(target=self._run, daemon=True, name=name)
                self._thread.start()
        self._interrupt()

    def close(self) -> None:
        self._closed.set()
        self._interrupt()
        self._pool.close()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=2)

    def status(self) -> dict:
        with self._lock:
            return {
                "state": self._state,
                "server": self._access.address if self._access else "",
                "last_error": self._last_error,
                "client": dict(self._client),
            }

    def reconnect(self) -> None:
        """Drop the streams; they are opened again at once."""
        self._interrupt()

    def sync_nickname(self) -> None:
        """Send the local nickname again if it changed since the last send."""
        with self._lock:
            connected = self._state == "connected"
        if connected and self._nickname().strip() != self._sent_nickname:
            self._send_nickname()

    def post_action(self, name: str, payload: dict | None = None, *, timeout: float = 5.0) -> dict:
        with self._lock:
            access = self._access
        if access is None:
            return {"ok": False, "message": "party_not_connected"}
        if name in ("server.call", "netboot.call"):
            timeout = max(timeout, 60.0)  # starting network boot or reading a big library takes longer
        body = json.dumps({"type": name, "payload": payload or {}}).encode("utf-8")
        # The server applies the smaller limit to devices without admin rights.
        if len(body) > MAX_MANAGER_REQUEST_BYTES:
            return {"ok": False, "message": "party_request_too_large"}
        try:
            # Actions share a few kept-open connections (LLNG-400) instead of one each.
            status, raw = self._pool.request(
                access.address, access.port, "POST", f"{API_PREFIX}/actions", body=body, timeout=timeout,
                limit=MAX_RESPONSE_BYTES,
                headers={"Authorization": f"Bearer {access.token}", "Content-Type": "application/json"},
            )
            result = json.loads(raw.decode("utf-8"))
        except (OSError, http.client.HTTPException, UnicodeError, json.JSONDecodeError) as exc:
            # Without this line a client that cannot send leaves no trace in its log.
            logging.getLogger(__name__).info("party_action_send_failed action=%s error=%s", name, type(exc).__name__)
            return {"ok": False, "message": "party_server_unreachable"}
        if not isinstance(result, dict):
            return {"ok": False, "message": "party_server_unreachable"}
        if status == 401:
            with self._lock:
                self._set_state_locked("unauthorized", "party_unauthorized")
        return result

    def request(self, name: str, payload: dict | None, *, timeout: float, token: str | None = None) -> dict | None:
        """A game action over this relay's game socket (LLNG-415).

        Raises GameSocketUnavailable when no socket is open (nothing was sent, so the
        action may take the HTTP way); returns None when it was sent but no answer came.
        """
        client = self._game_socket
        if client is None:
            raise GameSocketUnavailable()
        message: dict = {"type": name, "payload": payload or {}}
        if token:
            message["token"] = token
        return client.request(message, timeout)

    def socket_open(self) -> bool:
        return self._game_socket is not None

    def upload(self, kind: str, data: bytes, params: dict, *, timeout: float = 30.0) -> dict:
        with self._lock:
            access = self._access
        if access is None:
            return {"ok": False, "message": "party_not_connected"}
        if not data or len(data) > MAX_UPLOAD_BYTES:
            return {"ok": False, "message": "party_food_flyer_too_large"}
        path = f"{API_PREFIX}/upload/{quote(kind, safe='')}"
        if params:
            path += "?" + urlencode(params)
        connection = self._connection_factory(access.address, access.port, timeout=timeout)
        try:
            connection.request(
                "POST",
                path,
                body=data,
                headers={"Authorization": f"Bearer {access.token}", "Content-Type": "application/octet-stream"},
            )
            response = connection.getresponse()
            result = json.loads(response.read(MAX_REQUEST_BYTES * 4).decode("utf-8"))
        except (OSError, http.client.HTTPException, UnicodeError, json.JSONDecodeError):
            return {"ok": False, "message": "party_server_unreachable"}
        finally:
            connection.close()
        return result if isinstance(result, dict) else {"ok": False, "message": "party_server_unreachable"}

    def download(self, kind: str, item_id: str, *, timeout: float = 30.0) -> tuple[bytes, str] | None:
        with self._lock:
            access = self._access
        if access is None:
            return None
        connection = self._connection_factory(access.address, access.port, timeout=timeout)
        try:
            connection.request(
                "GET",
                f"{API_PREFIX}/files/{quote(kind, safe='')}/{quote(item_id, safe='')}",
                headers={"Authorization": f"Bearer {access.token}"},
            )
            response = connection.getresponse()
            data = response.read(MAX_UPLOAD_BYTES + 1)
            if response.status != 200 or len(data) > MAX_UPLOAD_BYTES:
                return None
            return data, str(response.getheader("Content-Type") or "application/octet-stream")
        except (OSError, http.client.HTTPException):
            return None
        finally:
            connection.close()

    def upload_shared(self, name: str, size: int, source, folder: str = "") -> dict:
        """Stream a shared file to the server without holding it in memory."""
        with self._lock:
            access = self._access
        if access is None:
            return {"ok": False, "message": "party_not_connected"}
        connection = self._connection_factory(access.address, access.port, timeout=TRANSFER_TIMEOUT_SECONDS)
        try:
            connection.putrequest("POST", f"{API_PREFIX}/shared?{urlencode({'name': name, 'folder': folder})}")
            connection.putheader("Authorization", f"Bearer {access.token}")
            connection.putheader("Content-Type", "application/octet-stream")
            connection.putheader("Content-Length", str(size))
            connection.endheaders()
            remaining = size
            while remaining:
                try:
                    chunk = source.read(min(256 * 1024, remaining))
                except OSError:
                    chunk = b""
                if not chunk:
                    # The local browser cancelled; closing makes the server discard the part.
                    return {"ok": False, "message": "party_files_upload_incomplete"}
                try:
                    connection.send(chunk)
                except OSError:
                    # The server rejected the upload early; its reply may still be readable.
                    break
                remaining -= len(chunk)
            response = connection.getresponse()
            result = json.loads(response.read(MAX_REQUEST_BYTES).decode("utf-8"))
        except (OSError, http.client.HTTPException, UnicodeError, json.JSONDecodeError):
            return {"ok": False, "message": "party_server_unreachable"}
        finally:
            connection.close()
        return result if isinstance(result, dict) else {"ok": False, "message": "party_server_unreachable"}

    def open_shared(self, file_id: str) -> tuple[RemoteFile, int, str] | None:
        with self._lock:
            access = self._access
        if access is None:
            return None
        connection = self._connection_factory(access.address, access.port, timeout=TRANSFER_TIMEOUT_SECONDS)
        try:
            connection.request(
                "GET",
                f"{API_PREFIX}/shared/{quote(file_id, safe='')}",
                headers={"Authorization": f"Bearer {access.token}"},
            )
            response = connection.getresponse()
            size = int(response.getheader("Content-Length") or -1)
            if response.status != 200 or size < 0:
                connection.close()
                return None
        except (OSError, ValueError, http.client.HTTPException):
            connection.close()
            return None
        name = unquote(str(response.getheader(FILE_NAME_HEADER) or ""))
        return RemoteFile(response, connection), size, name

    def _set_state_locked(self, state: str, error: str) -> None:
        changed = (state, error) != (self._state, self._last_error)
        if (state, self._state) != ("connecting", "connecting") and state != self._state:
            # Connection changes at INFO make dropped LAN party streams traceable in the log.
            logging.getLogger(__name__).info(
                "party_relay_state channel=%s state=%s previous=%s error=%s last_event_id=%s",
                "core" if self._primary else "games", state, self._state, error or "-", self._last_event_id or "-",
            )
        self._state, self._last_error = state, error
        if changed and self._primary and not self._bus.closed:
            self._bus.publish(CONNECTION_EVENT, {"state": state, "last_error": error})

    def _set_state(self, state: str, error: str = "") -> None:
        with self._lock:
            self._set_state_locked(state, error)

    def _interrupt(self) -> None:
        self._wake.set()
        # http.client drops connection.sock once a streamed response starts (the response
        # keeps the socket), so the relay holds its own reference for the shutdown.
        sock = self._stream_socket
        if sock is not None:
            # shutdown() unblocks a readline() in the relay thread; close() alone does not.
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def _after_connect(self) -> None:
        self._send_nickname()
        try:
            self._on_connected()
        except Exception:  # noqa: BLE001 - a feature callback must not break the relay
            logging.getLogger(__name__).warning("party_relay_on_connected_failed")

    def _send_nickname(self) -> None:
        nickname = self._nickname().strip()
        if not nickname:
            return
        result = self.post_action("identity.set_nickname", {"nickname": nickname})
        with self._lock:
            if result.get("ok"):
                self._sent_nickname = nickname
                client = result.get("client")
                if isinstance(client, dict):
                    self._client = client
                if self._last_error.startswith("party_nickname"):
                    self._set_state_locked(self._state, "")
            elif str(result.get("message", "")).startswith("party_nickname"):
                self._sent_nickname = nickname
                self._set_state_locked(self._state, str(result["message"]))

    def _run(self) -> None:
        delay = self._reconnect_min
        while not self._closed.is_set():
            with self._lock:
                access = self._access
            if access is None:
                return
            self._wake.clear()
            outcome = self._stream_once(access)
            if self._closed.is_set():
                return
            with self._lock:
                if self._access != access:
                    delay = self._reconnect_min
                    continue
            if outcome == "unauthorized":
                self._set_state("unauthorized", "party_unauthorized")
                self._wake.wait(UNAUTHORIZED_RETRY_SECONDS)
                continue
            if outcome == "streamed":
                delay = self._reconnect_min
            self._set_state("connecting", "party_server_unreachable")
            self._wake.wait(delay)
            delay = min(RECONNECT_MAX_SECONDS, delay * 2)

    def _stream_once(self, access: PartyAccess) -> str:
        if self._path == GAME_EVENTS_PATH and not _known_unsupported((access.address, access.port)):
            outcome = self._socket_once(access)
            if outcome != "unsupported":
                return outcome
        return self._sse_once(access)

    def _socket_once(self, access: PartyAccess) -> str:
        """The game channel as a WebSocket: events in, and requests out on the same connection."""
        status, client = GameSocketClient.connect(
            self._connection_factory, access.address, access.port, GAME_SOCKET_PATH, access.token,
            last_event_id=self._last_event_id, timeout=self._heartbeat * 2 + 5,
        )
        if status == "unsupported":
            logging.getLogger(__name__).info("party_game_socket_unsupported address=%s", access.address)
            with _unsupported_lock:
                _socket_unsupported[(access.address, access.port)] = time.monotonic() + SOCKET_UNSUPPORTED_SECONDS
            return "unsupported"
        if client is None:
            return "unauthorized" if status == "unauthorized" else "failed"
        self._stream_socket = client.sock
        self._game_socket = client
        try:
            self._set_state("connected")
            client.run(self._publish)
        finally:
            self._game_socket = None
            self._stream_socket = None
            client.close()
        return "streamed"

    def _sse_once(self, access: PartyAccess) -> str:
        connection = self._connection_factory(
            access.address, access.port, timeout=self._heartbeat * 2 + 5
        )
        self._connection = connection
        streamed = False
        try:
            headers = {"Authorization": f"Bearer {access.token}", "Accept": "text/event-stream"}
            if self._last_event_id:
                headers["Last-Event-ID"] = self._last_event_id
            connection.request("GET", self._path, headers=headers)
            self._stream_socket = connection.sock
            response = connection.getresponse()
            if response.status == 401:
                return "unauthorized"
            if response.status != 200:
                return "failed"
            streamed = True
            self._set_state("connected")
            if self._primary:
                with self._lock:
                    self._sent_nickname = ""
                threading.Thread(target=self._after_connect, daemon=True, name="party-connected").start()
            self._read_events(response)
        except (OSError, http.client.HTTPException, ValueError) as exc:
            logging.getLogger(__name__).info("party_relay_stream_ended error=%s", type(exc).__name__)
        finally:
            self._connection = None
            self._stream_socket = None
            connection.close()
        return "streamed" if streamed else "failed"

    def _read_events(self, response: http.client.HTTPResponse) -> None:
        event_id, event_type, data_lines = "", "", []
        while not self._closed.is_set():
            raw = response.readline(_MAX_LINE_BYTES + 1)
            if not raw:
                return
            if len(raw) > _MAX_LINE_BYTES:
                raise ValueError("party_event_line_too_long")
            line = raw.decode("utf-8").rstrip("\r\n")
            if line == "":
                if data_lines:
                    self._dispatch(event_id, event_type, "\n".join(data_lines))
                event_id, event_type, data_lines = "", "", []
                continue
            if line.startswith(":"):
                continue
            field, _, value = line.partition(":")
            value = value[1:] if value.startswith(" ") else value
            if field == "id":
                event_id = value
            elif field == "event":
                event_type = value
            elif field == "data":
                data_lines.append(value)
                if sum(map(len, data_lines)) > _MAX_LINE_BYTES:
                    raise ValueError("party_event_line_too_long")

    def _dispatch(self, event_id: str, event_type: str, raw_data: str) -> None:
        try:
            data = json.loads(raw_data)
        except json.JSONDecodeError:
            if event_id:
                self._last_event_id = event_id
            return
        self._publish(event_id, event_type, data)

    def _publish(self, event_id: str, event_type: str, data: object) -> None:
        if event_id:
            self._last_event_id = event_id
        if not EVENT_TYPE_PATTERN.fullmatch(event_type or ""):
            return
        if isinstance(data, dict) and not self._bus.closed:
            try:
                self._bus.publish(event_type, data)
            except ValueError:
                return


def _known_unsupported(key: tuple[str, int]) -> bool:
    with _unsupported_lock:
        return _socket_unsupported.get(key, 0.0) > time.monotonic()


def forget_unsupported() -> None:
    """Ask every listener for the game socket again (tests)."""
    with _unsupported_lock:
        _socket_unsupported.clear()
