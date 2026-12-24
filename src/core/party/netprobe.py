"""Bounded TCP latency and throughput measurement between two LAN devices (LLNG-347).

The listening side opens a socket only for one test, accepts only the expected
peer with a one-time token, and gives up after a few seconds.
"""

from __future__ import annotations

import hmac
import socket
import struct
import threading
import time

CHUNK = 64 * 1024
MAX_SECONDS = 5
# Upper bound per direction, so a broken peer cannot keep a test running.
MAX_BYTES = 4 * 1024**3
ACCEPT_TIMEOUT = 15.0
IO_TIMEOUT = 10.0
PINGS = 10
# First bytes of a test that arrives on a party listener instead of an own socket (LLNG-410).
SHARED_PREFIX = b"LLNG-PROBE/1 "
_LENGTH = struct.Struct("!I")


def _read_exact(sock: socket.socket, count: int) -> bytes:
    data = bytearray()
    while len(data) < count:
        part = sock.recv(count - len(data))
        if not part:
            raise ConnectionError("probe_closed")
        data += part
    return bytes(data)


def _read_line(sock: socket.socket) -> str:
    data = bytearray()
    while not data.endswith(b"\n"):
        if len(data) > 128:
            raise ConnectionError("probe_protocol")
        data += _read_exact(sock, 1)
    return data[:-1].decode("ascii", "replace")


def _send_for(sock: socket.socket, seconds: float) -> None:
    frame = _LENGTH.pack(CHUNK) + bytes(CHUNK)
    deadline, sent = time.monotonic() + seconds, 0
    while time.monotonic() < deadline and sent < MAX_BYTES:
        sock.sendall(frame)
        sent += CHUNK
    sock.sendall(_LENGTH.pack(0))


def _receive_stream(sock: socket.socket) -> tuple[int, float]:
    total, started = 0, time.monotonic()
    while True:
        size = _LENGTH.unpack(_read_exact(sock, _LENGTH.size))[0]
        if size == 0:
            return total, max(time.monotonic() - started, 1e-6)
        if size > CHUNK or total > MAX_BYTES or time.monotonic() - started > MAX_SECONDS + IO_TIMEOUT:
            raise ConnectionError("probe_protocol")
        _read_exact(sock, size)
        total += size


def _serve(connection: socket.socket) -> None:
    connection.sendall(b"OK\n")
    for _ in range(PINGS + 8):
        command, _, argument = _read_line(connection).partition(" ")
        if command == "PING":
            connection.sendall(b"PONG\n")
        elif command == "UP":
            total, elapsed = _receive_stream(connection)
            connection.sendall(f"{total} {elapsed:.6f}\n".encode("ascii"))
        elif command == "DOWN":
            _send_for(connection, min(float(argument), MAX_SECONDS))
        else:
            return


class ProbeGate:
    """Tests answered on a party listener that already holds the port (LLNG-410).

    A server, and a player who hosts minigames, listen on the party port
    themselves; a second socket for the test cannot be opened there. Their
    listener hands a connection that starts with ``SHARED_PREFIX`` to this
    gate, which serves it when a test with that one-time token is expected.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._expected: dict[str, tuple[str, threading.Event]] = {}

    def expect(self, peer: str, token: str) -> threading.Event:
        done = threading.Event()
        with self._lock:
            self._expected[token] = (peer, done)
        return done

    def forget(self, token: str) -> None:
        with self._lock:
            self._expected.pop(token, None)

    def take(self, connection: socket.socket, address: str) -> bool:
        """True when the connection was a test (served or refused); False leaves it untouched."""
        with self._lock:
            if not self._expected:
                return False
        try:
            seen = b""
            deadline = time.monotonic() + 3.0
            while len(seen) < len(SHARED_PREFIX):
                seen = connection.recv(len(SHARED_PREFIX), socket.MSG_PEEK)
                if not seen or seen != SHARED_PREFIX[:len(seen)]:
                    return False
                if len(seen) < len(SHARED_PREFIX):
                    if time.monotonic() > deadline:
                        return False
                    time.sleep(0.005)
            connection.settimeout(IO_TIMEOUT)
            token = _read_line(connection)[len(SHARED_PREFIX):]
            with self._lock:
                peer, done = self._expected.get(token, ("", None))
                if done is None or (peer and address != peer):
                    return True
                del self._expected[token]
            try:
                _serve(connection)
            finally:
                done.set()
        except (OSError, ValueError, struct.error):
            pass
        return True


class ProbeListener:
    """One measurement session on the receiving device."""

    def __init__(self, port: int, host: str = "0.0.0.0") -> None:
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            # Allows a new test while the last connection is in TIME_WAIT. Not on
            # Windows, where the option would let a second program take the port.
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._socket.bind((host, port))
            self._socket.listen(2)
        except OSError:
            self._socket.close()
            raise
        self.port = int(self._socket.getsockname()[1])

    def close(self) -> None:
        self._socket.close()

    def serve(self, peer: str, token: str, *, accept_timeout: float = ACCEPT_TIMEOUT) -> bool:
        deadline = time.monotonic() + accept_timeout
        try:
            while time.monotonic() < deadline:
                self._socket.settimeout(max(0.05, deadline - time.monotonic()))
                connection, address = self._socket.accept()
                with connection:
                    connection.settimeout(IO_TIMEOUT)
                    if peer and address[0] != peer:
                        continue
                    try:
                        if not hmac.compare_digest(_read_line(connection), token):
                            continue
                        self._handle(connection)
                    except (OSError, ValueError, TypeError, struct.error):
                        return False
                    return True
        except OSError:
            return False
        finally:
            self.close()
        return False

    _handle = staticmethod(_serve)


def run_probe(address: str, port: int, token: str, seconds: float, *, shared: bool = False) -> dict:
    """Measure from the connecting side; ``seconds`` 0 measures latency only.

    ``shared``: the other side answers on its party listener (see ProbeGate).
    """
    seconds = max(0.0, min(float(seconds), MAX_SECONDS))
    with socket.create_connection((address, port), timeout=IO_TIMEOUT) as connection:
        connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        connection.sendall((SHARED_PREFIX if shared else b"") + token.encode("ascii") + b"\n")
        if _read_line(connection) != "OK":
            raise ConnectionError("probe_protocol")
        samples = []
        for _ in range(PINGS):
            started = time.monotonic()
            connection.sendall(b"PING\n")
            _read_line(connection)
            samples.append((time.monotonic() - started) * 1000)
        result = {"latency_ms": round(sorted(samples)[len(samples) // 2], 2), "up_mbit": 0.0, "down_mbit": 0.0}
        if seconds:
            connection.sendall(b"UP 0\n")
            _send_for(connection, seconds)
            # The receiver's numbers count what really arrived.
            total, elapsed = _read_line(connection).split()
            result["up_mbit"] = round(int(total) * 8 / float(elapsed) / 1e6, 1)
            connection.sendall(f"DOWN {seconds}\n".encode("ascii"))
            total_bytes, elapsed_down = _receive_stream(connection)
            result["down_mbit"] = round(total_bytes * 8 / elapsed_down / 1e6, 1)
        connection.sendall(b"BYE\n")
    return result
