"""Threading HTTP server that claims its port exclusively on Windows."""

from __future__ import annotations

import os
import socket
from http.server import ThreadingHTTPServer


class ExclusiveThreadingHTTPServer(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets a second launcher bind a port another one still
    # listens on; the new socket then gets no connections and the UI stays blank.
    # SO_EXCLUSIVEADDRUSE makes that second bind fail instead (startup_failed).
    allow_reuse_address = os.name != "nt"

    def server_bind(self) -> None:
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()
