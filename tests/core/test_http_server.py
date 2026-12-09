"""The launcher's HTTP servers claim their port exclusively on Windows."""

from __future__ import annotations

import importlib
import socket
import unittest
from http.server import BaseHTTPRequestHandler
from unittest.mock import patch

from src.core.api import http_server


class ExclusiveBindTests(unittest.TestCase):
    def test_windows_binds_exclusively_and_without_address_reuse(self) -> None:
        # A second launcher must fail to bind instead of sharing a listening port
        # where it never gets a connection (blank window after a quick restart).
        options: list[tuple[int, int, int]] = []
        with patch("os.name", "nt"), patch.object(socket, "SO_EXCLUSIVEADDRUSE", 0x7FFF, create=True):
            module = importlib.reload(http_server)
            self.assertFalse(module.ExclusiveThreadingHTTPServer.allow_reuse_address)
            server = module.ExclusiveThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler, bind_and_activate=False)
            real = server.socket
            with patch.object(server, "socket") as fake:
                fake.setsockopt.side_effect = lambda *args: options.append(args)
                fake.bind.side_effect = real.bind
                fake.getsockname.side_effect = real.getsockname
                server.server_bind()
            real.close()
        importlib.reload(http_server)  # back to this system's behaviour
        self.assertIn((socket.SOL_SOCKET, 0x7FFF, 1), options)
        self.assertNotIn(socket.SO_REUSEADDR, [option[1] for option in options])

    def test_other_systems_keep_address_reuse(self) -> None:
        self.assertTrue(http_server.ExclusiveThreadingHTTPServer.allow_reuse_address)


if __name__ == "__main__":
    unittest.main()
