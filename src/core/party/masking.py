"""Masked party connections (LLNG-401): keep HTTP scanners out of the LAN channel.

Virus scanners with a web shield, and some "security" proxies, read along on
anything that looks like HTTP: they hold event streams back until they have a
whole answer, answer from a cache, or drop requests. The party channel is HTTP
inside, but between two launchers nothing has to look like it.

A masked connection starts with one line that is not HTTP and names a random
value; the listener answers with one line, and from then on every byte in both
directions is XORed with a key made from that value. A scanner sees no request
line, no header and no status line, so it leaves the connection alone.

This is not encryption: the key travels in the clear, and anyone who knows the
scheme reads the traffic as before. It only stops software that recognises
HTTP by its look.

Older launchers stay compatible both ways: a listener takes plain HTTP as
before, and a client that gets no proper answer to its first line falls back
to plain HTTP for that listener and asks again some minutes later.
"""

from __future__ import annotations

import hashlib
import http.client
import io
import secrets
import socket
import threading
import time

PREFIX = b"LLNG-MASK/1 "
NONCE_HEX = 32
HELLO_BYTES = len(PREFIX) + NONCE_HEX + 1
ACK = b"LLNG-MASK/1 ok\n"
# How long a listener that did not answer the first line counts as an older one.
PLAIN_SECONDS = 300.0
NEGOTIATION_TIMEOUT = 3.0

_plain_lock = threading.Lock()
_plain_until: dict[tuple[str, int], float] = {}


class _Mask:
    """XOR with a repeating key, continued across calls."""

    def __init__(self, nonce: bytes, direction: bytes) -> None:
        self._key = hashlib.sha256(nonce + direction).digest()
        self._position = 0

    def apply(self, data: bytes) -> bytes:
        size = len(data)
        if not size:
            return b""
        key = self._key
        offset = self._position % len(key)
        stream = (key[offset:] + key * (size // len(key) + 1))[:size]
        self._position += size
        return (int.from_bytes(data, "big") ^ int.from_bytes(stream, "big")).to_bytes(size, "big")


class _MaskedReader(io.RawIOBase):
    """Unmasks what an unbuffered socket file reads; closing it releases that file only."""

    def __init__(self, raw, mask: _Mask) -> None:
        super().__init__()
        self._raw = raw
        self._mask = mask

    def readable(self) -> bool:
        return True

    def readinto(self, buffer) -> int | None:
        count = self._raw.readinto(buffer)
        if count:
            view = memoryview(buffer)
            view[:count] = self._mask.apply(bytes(view[:count]))
        return count

    def close(self) -> None:
        if not self.closed:
            self._raw.close()
        super().close()


class _MaskedWriter:
    """The handler's ``wfile``: masks and sends at once (unbuffered, like the plain one)."""

    def __init__(self, sock: socket.socket, mask: _Mask) -> None:
        self._sock = sock
        self._mask = mask
        self._lock = threading.Lock()
        self.closed = False

    def write(self, data) -> int:
        data = bytes(data)
        # Masking and sending must not interleave between two writers.
        with self._lock:
            self._sock.sendall(self._mask.apply(data))
        return len(data)

    def flush(self) -> None:
        pass

    def close(self) -> None:
        self.closed = True


class _MaskedSocket:
    """What http.client needs of a socket, masked; everything else goes to the socket."""

    def __init__(self, sock: socket.socket, nonce: bytes) -> None:
        self._sock = sock
        self._out = _Mask(nonce, b"c")
        self._in = _Mask(nonce, b"s")
        self._lock = threading.Lock()

    def sendall(self, data) -> None:
        with self._lock:
            self._sock.sendall(self._out.apply(bytes(data)))

    def send(self, data) -> int:
        self.sendall(data)
        return len(data)

    def makefile(self, mode: str = "rb", buffering: int | None = None, **_kwargs):
        if "r" not in mode or "b" not in mode:
            raise ValueError("masked sockets are read as binary files")
        # The unbuffered socket file keeps the socket open while a response reads it,
        # as the plain makefile() does for streamed answers.
        raw = _MaskedReader(self._sock.makefile("rb", buffering=0), self._in)
        return raw if buffering == 0 else io.BufferedReader(raw)

    def __getattr__(self, name: str):
        return getattr(self._sock, name)


def _read_exact(sock: socket.socket, size: int) -> bytes:
    data = b""
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            break
        data += chunk
    return data


def accept(handler) -> bool:
    """Server side, in the handler's ``setup()``: switch to masked files if the client asks.

    Looks at the first bytes without taking them, so plain HTTP is left untouched.
    """
    sock = handler.connection
    try:
        seen = b""
        deadline = time.monotonic() + NEGOTIATION_TIMEOUT
        while len(seen) < len(PREFIX):
            seen = sock.recv(len(PREFIX), socket.MSG_PEEK)
            if not seen or seen != PREFIX[:len(seen)]:
                return False  # plain HTTP (or nothing at all)
            if len(seen) < len(PREFIX):
                if time.monotonic() > deadline:
                    return False
                time.sleep(0.005)  # the rest of the line is on its way
        hello = _read_exact(sock, HELLO_BYTES)
        nonce_hex = hello[len(PREFIX):-1]
        if len(hello) != HELLO_BYTES or hello[-1:] != b"\n":
            raise ValueError("party_mask_hello_invalid")
        nonce = bytes.fromhex(nonce_hex.decode("ascii"))
        sock.sendall(ACK)
    except (OSError, ValueError):
        # Not a request this listener can answer: the handler finds a closed or silent
        # connection and ends.
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        return False
    handler.rfile.close()
    handler.rfile = io.BufferedReader(_MaskedReader(sock.makefile("rb", buffering=0), _Mask(nonce, b"c")))
    handler.wfile = _MaskedWriter(sock, _Mask(nonce, b"s"))
    return True


def _known_plain(key: tuple[str, int]) -> bool:
    with _plain_lock:
        return _plain_until.get(key, 0.0) > time.monotonic()


def forget_plain() -> None:
    """Ask every listener for masking again (tests)."""
    with _plain_lock:
        _plain_until.clear()


class MaskedHTTPConnection(http.client.HTTPConnection):
    """An HTTP connection to a party listener, masked when the listener can do it."""

    masked = False

    def connect(self) -> None:
        super().connect()
        self.masked = False
        key = (self.host, int(self.port))
        if _known_plain(key):
            return
        nonce = secrets.token_bytes(NONCE_HEX // 2)
        timeout = self.sock.gettimeout()
        try:
            self.sock.settimeout(min(NEGOTIATION_TIMEOUT, timeout) if timeout else NEGOTIATION_TIMEOUT)
            self.sock.sendall(PREFIX + nonce.hex().encode("ascii") + b"\n")
            answer = _read_exact(self.sock, len(ACK))
            self.sock.settimeout(timeout)
        except OSError:
            answer = b""
        if answer == ACK:
            self.sock = _MaskedSocket(self.sock, nonce)
            self.masked = True
            return
        # An older launcher answers the first line with an HTTP error and closes:
        # plain HTTP for this listener, and the question again later.
        with _plain_lock:
            _plain_until[key] = time.monotonic() + PLAIN_SECONDS
        self.sock.close()
        super().connect()
