"""WebSocket framing of the window's minigame channel (LLNG-415)."""

from __future__ import annotations

import io
import struct
import unittest

from src.core.api.websocket import (
    MAX_MESSAGE_BYTES,
    OP_CLOSE,
    OP_CONTINUATION,
    OP_PING,
    OP_PONG,
    OP_TEXT,
    WebSocket,
    WebSocketClosed,
    accept_key,
    encode_frame,
    read_frame,
    valid_client_key,
)

MASK = b"\x01\x02\x03\x04"


def client_frame(opcode: int, payload: bytes, *, final: bool = True) -> bytes:
    frame = bytearray(encode_frame(opcode, payload, mask=MASK))
    if not final:
        frame[0] &= 0x7F
    return bytes(frame)


class WebSocketFrameTests(unittest.TestCase):
    def test_handshake_key_matches_the_rfc_example(self) -> None:
        self.assertEqual(accept_key("dGhlIHNhbXBsZSBub25jZQ=="), "s3pPLMBiTxaQ9kYGzzhZRbK+xOo=")
        self.assertTrue(valid_client_key("dGhlIHNhbXBsZSBub25jZQ=="))
        self.assertFalse(valid_client_key("short"))
        self.assertFalse(valid_client_key(None))

    def test_lengths_round_trip(self) -> None:
        for size in (0, 125, 126, 65535, 65536):
            with self.subTest(size=size):
                payload = bytes(index % 251 for index in range(size))
                final, opcode, data = read_frame(io.BytesIO(client_frame(OP_TEXT, payload)))
                self.assertEqual((final, opcode, data), (True, OP_TEXT, payload))

    def test_receive_joins_fragments_and_answers_pings(self) -> None:
        incoming = io.BytesIO(
            client_frame(OP_TEXT, b'{"a":', final=False)
            + client_frame(OP_PING, b"x")
            + client_frame(OP_CONTINUATION, b"1}")
        )
        outgoing = io.BytesIO()
        ws = WebSocket(incoming, outgoing)
        self.assertEqual(ws.receive(), '{"a":1}')
        self.assertEqual(read_frame(io.BytesIO(outgoing.getvalue()), require_mask=False), (True, OP_PONG, b"x"))

    def test_protocol_errors_end_the_connection(self) -> None:
        cases = {
            "unmasked": encode_frame(OP_TEXT, b"hi"),
            "stray continuation": client_frame(OP_CONTINUATION, b"hi"),
            "too large": bytes([0x81, 0xFF]) + struct.pack("!Q", MAX_MESSAGE_BYTES + 1),
            "eof": client_frame(OP_TEXT, b"hello")[:4],
            "bad utf-8": client_frame(OP_TEXT, b"\xff"),
        }
        for name, data in cases.items():
            with self.subTest(name):
                with self.assertRaises(WebSocketClosed):
                    WebSocket(io.BytesIO(data), io.BytesIO()).receive()

    def test_close_is_answered_and_sending_stops(self) -> None:
        outgoing = io.BytesIO()
        ws = WebSocket(io.BytesIO(client_frame(OP_CLOSE, struct.pack("!H", 1000))), outgoing)
        with self.assertRaises(WebSocketClosed):
            ws.receive()
        self.assertEqual(read_frame(io.BytesIO(outgoing.getvalue()), require_mask=False)[1], OP_CLOSE)
        with self.assertRaises(WebSocketClosed):
            ws.send_text("late")


if __name__ == "__main__":
    unittest.main()
