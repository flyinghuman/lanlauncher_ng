"""The console of the network boot section (LLNG-519): who asks for what.

dnsmasq reports DHCP, PXE, TFTP and DNS requests on its standard error; the HTTP server of the image reports
what it hands out. Both go into one small ring buffer that the UI reads with ``since`` (a sequence number), so a
client controlling a headless server (LLNG-518) sees the same lines as the server itself.
"""

from __future__ import annotations

import re
import threading
import time
from collections import deque

KINDS = ("dhcp", "dns", "tftp", "http", "system")
CAPACITY = 600
MAX_TEXT = 300

# dnsmasq[123]: ..., dnsmasq-dhcp[123]: ..., dnsmasq-tftp[123]: ... (optionally with a syslog time before it)
_LINE = re.compile(r"^(?:\w{3}\s+\d+\s+[\d:]+\s+)?dnsmasq(?:-(?P<part>dhcp|tftp|script))?(?:\[\d+\])?:\s*(?P<message>.*)$")
_DHCP_MESSAGES = ("DHCP", "PXE", "RTR-ADVERT", "BOOTP")
# Answers and cache notes would double every query line.
_DNS_QUERY = re.compile(r"^query\[(?P<type>[A-Z0-9]+)\]\s+(?P<name>\S+)\s+from\s+(?P<client>\S+)$")


def parse_dnsmasq_line(line: str) -> tuple[str, str, str] | None:
    """(kind, text, client address) for a line worth showing, else None."""
    match = _LINE.match(line.strip())
    if match is None:
        return None
    part, message = match.group("part"), match.group("message").strip()
    if not message:
        return None
    if part == "dhcp":
        # With log-dhcp every line of an exchange starts with its transaction number.
        message = re.sub(r"^\d+\s+", "", message)
        if message.startswith(_DHCP_MESSAGES):
            # "DHCPACK(eth0) 10.77.0.90 52:54:00:..." the address of the computer is the second word.
            words = message.split()
            client = words[1] if len(words) > 1 and re.fullmatch(r"\d+\.\d+\.\d+\.\d+", words[1]) else ""
            return "dhcp", message[:MAX_TEXT], client
        return None
    if part == "tftp":
        found = re.search(r"\bto\s+(\d+\.\d+\.\d+\.\d+)\s*$", message)
        return "tftp", message[:MAX_TEXT], found.group(1) if found else ""
    if part is None:
        query = _DNS_QUERY.match(message)
        if query:
            return "dns", f"{query.group('type')} {query.group('name')}"[:MAX_TEXT], query.group("client")
    return None


class NetbootEvents:
    """The latest lines, newest last. ``seq`` only grows; a reader keeps the last one it saw."""

    def __init__(self, capacity: int = CAPACITY, clock=time.time) -> None:
        self._lock = threading.Lock()
        self._items: deque[dict] = deque(maxlen=capacity)
        self._seq = 0
        self._clock = clock

    def add(self, kind: str, text: str, client: str = "") -> int:
        if kind not in KINDS:
            kind = "system"
        with self._lock:
            self._seq += 1
            self._items.append({"seq": self._seq, "ts": round(self._clock(), 3), "kind": kind, "text": str(text)[:MAX_TEXT], "client": str(client)[:64]})
            return self._seq

    def add_dnsmasq_line(self, line: str) -> None:
        parsed = parse_dnsmasq_line(line)
        if parsed is not None:
            self.add(*parsed)

    def since(self, seq: int = 0, limit: int = 300) -> dict:
        try:
            seq = max(0, int(seq))
        except (TypeError, ValueError):
            seq = 0
        with self._lock:
            newer = [dict(item) for item in self._items if item["seq"] > seq]
            last = self._seq
        # A reader that is far behind (or came before a restart) gets the latest lines and the current end.
        return {"seq": last, "events": newer[-limit:]}

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
