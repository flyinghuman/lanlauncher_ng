"""Minimal WebSocket (RFC 6455) for the launcher window's minigame channel (LLNG-415).

A browser opens at most six HTTP connections to the launcher. Status polls, sync
requests and the event streams share them, so a game's key reports waited in the
browser's queue behind slow answers. A WebSocket is not counted against that pool and
carries requests and events both ways on one connection. Only what the window needs
is implemented: text frames, fragments, ping/pong and close; no extensions.
"""

from __future__ import annotations

import base64
import hashlib
import os
import struct
import threading
from typing import BinaryIO

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX_MESSAGE_BYTES = 1024 * 1024

OP_CONTINUATION = 0x0
OP_TEXT = 0x1
OP_BINARY = 0x2
OP_CLOSE = 0x8
OP_PING = 0x9
OP_PONG = 0xA


class WebSocketClosed(Exception):
    """The peer closed the connection, broke the protocol, or the socket ended."""


def accept_key(key: str) -> str:
    digest = hashlib.sha1((key.strip() + GUID).encode("ascii")).digest()  # noqa: S324 - fixed by RFC 6455
    return base64.b64encode(digest).decode("ascii")


def valid_client_key(key: str | None) -> bool:
    try:
        return key is not None and len(base64.b64decode(key.strip(), validate=True)) == 16
    except (ValueError, TypeError):
        return False


def encode_frame(opcode: int, payload: bytes = b"", *, mask: bytes | None = None) -> bytes:
    """One final frame. Servers send unmasked; ``mask`` is for clients (tests)."""
    head = bytearray([0x80 | opcode])
    mask_bit = 0x80 if mask is not None else 0
    length = len(payload)
    if length < 126:
        head.append(mask_bit | length)
    elif length < 1 << 16:
        head.append(mask_bit | 126)
        head += struct.pack("!H", length)
    else:
        head.append(mask_bit | 127)
        head += struct.pack("!Q", length)
    if mask is not None:
        head += mask
        payload = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
    return bytes(head) + payload


def _read_exact(stream: BinaryIO, size: int) -> bytes:
    data = b""
    while len(data) < size:
        try:
            chunk = stream.read(size - len(data))
        except (OSError, ValueError) as exc:  # reset by the peer, or our own shutdown
            raise WebSocketClosed(str(exc)) from exc
        if not chunk:
            raise WebSocketClosed("eof")
        data += chunk
    return data


def read_frame(stream: BinaryIO, *, require_mask: bool = True) -> tuple[bool, int, bytes]:
    """Read one frame: (final, opcode, unmasked payload)."""
    first, second = _read_exact(stream, 2)
    if first & 0x70:
        raise WebSocketClosed("reserved_bits")
    final = bool(first & 0x80)
    opcode = first & 0x0F
    masked = bool(second & 0x80)
    if require_mask and not masked:
        raise WebSocketClosed("unmasked_client_frame")
    length = second & 0x7F
    if length == 126:
        (length,) = struct.unpack("!H", _read_exact(stream, 2))
    elif length == 127:
        (length,) = struct.unpack("!Q", _read_exact(stream, 8))
    if opcode >= OP_CLOSE and (length > 125 or not final):
        raise WebSocketClosed("bad_control_frame")
    if length > MAX_MESSAGE_BYTES:
        raise WebSocketClosed("too_large")
    mask = _read_exact(stream, 4) if masked else b""
    payload = _read_exact(stream, length)
    if masked:
        payload = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
    return final, opcode, payload


class WebSocket:
    """One connection; ``client`` masks what it sends, as RFC 6455 asks of clients.

    Sends are thread-safe; one thread reads.
    """

    def __init__(self, rfile: BinaryIO, wfile: BinaryIO, *, client: bool = False) -> None:
        self._rfile = rfile
        self._wfile = wfile
        self._client = client
        self._send_lock = threading.Lock()
        self.closed = threading.Event()

    def _send(self, opcode: int, payload: bytes) -> None:
        if self.closed.is_set() and opcode != OP_CLOSE:
            raise WebSocketClosed("closed")
        with self._send_lock:
            try:
                self._wfile.write(encode_frame(opcode, payload, mask=os.urandom(4) if self._client else None))
                self._wfile.flush()
            except (OSError, ValueError) as exc:
                self.closed.set()
                raise WebSocketClosed(str(exc)) from exc

    def send_text(self, text: str) -> None:
        self._send(OP_TEXT, text.encode("utf-8"))

    def ping(self) -> None:
        self._send(OP_PING, b"")

    def close(self, code: int = 1000) -> None:
        if self.closed.is_set():
            return
        self.closed.set()
        try:
            self._send(OP_CLOSE, struct.pack("!H", code))
        except WebSocketClosed:
            pass

    def receive(self) -> str:
        """The next text message; answers pings on the way. Raises WebSocketClosed at the end."""
        parts: list[bytes] = []
        size = 0
        while True:
            final, opcode, payload = read_frame(self._rfile, require_mask=not self._client)
            if opcode == OP_PING:
                self._send(OP_PONG, payload)
                continue
            if opcode == OP_PONG:
                continue
            if opcode == OP_CLOSE:
                self.close()
                raise WebSocketClosed("peer_closed")
            if opcode == OP_BINARY or (opcode == OP_CONTINUATION) != bool(parts):
                self.close(1003 if opcode == OP_BINARY else 1002)
                raise WebSocketClosed("unexpected_frame")
            size += len(payload)
            if size > MAX_MESSAGE_BYTES:
                self.close(1009)
                raise WebSocketClosed("too_large")
            parts.append(payload)
            if final:
                try:
                    return b"".join(parts).decode("utf-8")
                except UnicodeDecodeError as exc:
                    self.close(1007)
                    raise WebSocketClosed("bad_text") from exc
