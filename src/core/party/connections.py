"""Reused connections for party actions (LLNG-400).

Every action used to open its own TCP connection, and the listener started a
thread for it: for a game that reports each key change this is a handshake
and a thread per report and hop. The pool keeps a few idle connections per
listener and sends the next action over one of them.
"""

from __future__ import annotations

import http.client
import threading
import time
from typing import Callable

from src.core.party.masking import MaskedHTTPConnection

MAX_IDLE = 4
# Well below the listener's socket timeout, so a pooled connection is not one
# the listener has already given up on.
IDLE_SECONDS = 15.0


class ConnectionPool:
    def __init__(
        self,
        factory: Callable[..., http.client.HTTPConnection] = MaskedHTTPConnection,
        *,
        max_idle: int = MAX_IDLE,
        idle_seconds: float = IDLE_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._factory = factory
        self._max_idle = max_idle
        self._idle_seconds = idle_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._idle: dict[tuple[str, int], list[tuple[float, http.client.HTTPConnection]]] = {}

    def _take(self, key: tuple[str, int]) -> http.client.HTTPConnection | None:
        stale = []
        found = None
        with self._lock:
            waiting = self._idle.get(key, [])
            while waiting and found is None:
                since, connection = waiting.pop()
                if self._clock() - since < self._idle_seconds:
                    found = connection
                else:
                    stale.append(connection)
        for connection in stale:
            connection.close()
        return found

    def _give(self, key: tuple[str, int], connection: http.client.HTTPConnection) -> None:
        with self._lock:
            waiting = self._idle.setdefault(key, [])
            if len(waiting) < self._max_idle:
                waiting.append((self._clock(), connection))
                return
        connection.close()

    def request(self, address: str, port: int, method: str, path: str, *, body: bytes | None = None,
                headers: dict | None = None, timeout: float = 5.0, limit: int = 1 << 20) -> tuple[int, bytes]:
        """One request; returns status and body. Raises OSError/HTTPException like http.client."""
        key = (address, int(port))
        connection = self._take(key)
        reused = connection is not None
        while True:
            if connection is None:
                connection = self._factory(address, port, timeout=timeout)
            else:
                connection.timeout = timeout
                if getattr(connection, "sock", None) is not None:
                    connection.sock.settimeout(timeout)
            try:
                connection.request(method, path, body=body, headers=headers or {})
                response = connection.getresponse()
                raw = response.read(limit)
            except (ConnectionError, http.client.BadStatusLine):
                connection.close()
                if not reused:
                    raise
                # The listener closed this idle connection before the request reached it
                # (nothing was answered): send once more on a fresh one. A timeout is not
                # retried, the action may be running.
                connection, reused = None, False
                continue
            except BaseException:
                connection.close()
                raise
            # Fake connections in tests and HTTP/1.0 listeners answer once per connection.
            if getattr(response, "will_close", True) or len(raw) >= limit:
                connection.close()
            else:
                self._give(key, connection)
            return response.status, raw

    def close(self) -> None:
        with self._lock:
            idle, self._idle = self._idle, {}
        for waiting in idle.values():
            for _since, connection in waiting:
                connection.close()
