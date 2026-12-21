"""Looks for another DHCP server on the network before this one starts (ADR-0008, LLNG-506).

Two DHCP servers on one network hand out conflicting addresses, so the full DHCP mode only starts when none
answers a DISCOVER. Receiving the answers needs the DHCP client port 68, which an unprivileged process cannot
open; then the probe reports ``None`` (unknown) and the interface warns instead of blocking.
"""

from __future__ import annotations

import os
import socket
import struct
import time

_MAGIC = b"\x63\x82\x53\x63"


def build_discover(xid: int, mac: bytes) -> bytes:
    """A broadcast DHCPDISCOVER for ``mac`` (6 bytes)."""
    if len(mac) != 6:
        raise ValueError("mac must be 6 bytes")
    header = struct.pack(
        "!BBBBIHH4s4s4s4s16s64s128s",
        1, 1, 6, 0, xid, 0, 0x8000, b"\0" * 4, b"\0" * 4, b"\0" * 4, b"\0" * 4, mac.ljust(16, b"\0"), b"", b"",
    )
    options = _MAGIC + bytes([53, 1, 1]) + bytes([55, 3, 1, 3, 6]) + bytes([255])
    return header + options


def parse_offer(packet: bytes, xid: int) -> str | None:
    """The server identifier of a DHCPOFFER for ``xid``, else None."""
    if len(packet) < 240 or packet[0] != 2 or struct.unpack("!I", packet[4:8])[0] != xid or packet[236:240] != _MAGIC:
        return None
    index, message_type, server = 240, None, None
    while index < len(packet):
        code = packet[index]
        if code == 255:
            break
        if code == 0:
            index += 1
            continue
        if index + 1 >= len(packet):
            break
        length = packet[index + 1]
        value = packet[index + 2 : index + 2 + length]
        if code == 53 and value:
            message_type = value[0]
        elif code == 54 and len(value) == 4:
            server = socket.inet_ntoa(value)
        index += 2 + length
    return (server or "unknown") if message_type == 2 else None


def probe(address: str, timeout: float = 6.0, interface: str = "") -> list[str] | None:
    """Servers that offered an address, ``[]`` when none did, ``None`` when the probe cannot run here.

    Port 68 is below 1024: without the right to open it the answer is ``None`` (unknown). Servers that only answer
    known computers do not show up. Some servers (dnsmasq) ping the address before they offer it, which takes up to
    three seconds, hence the long wait.
    """
    xid = int.from_bytes(os.urandom(4), "big")
    mac = b"\x02" + os.urandom(5)
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    except OSError:
        return None
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        if interface:
            try:
                # Send and receive on the chosen network only (needs CAP_NET_RAW on older kernels; skipped when refused).
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, interface.encode() + b"\0")
            except OSError:
                pass
        try:
            # Offers come back as broadcasts to port 68, which a socket bound to one unicast address would not see.
            sock.bind(("", 68))
        except OSError:
            return None
        packet = build_discover(xid, mac)
        deadline = time.monotonic() + timeout
        servers: list[str] = []
        # Like a real client the request is repeated once a second: the first packet can get lost while a link comes up.
        next_send = 0.0
        while True:
            now = time.monotonic()
            if now >= deadline:
                break
            if now >= next_send:
                sock.sendto(packet, ("255.255.255.255", 67))
                next_send = now + 1.0
            sock.settimeout(max(0.05, min(deadline, next_send) - time.monotonic()))
            try:
                data, _peer = sock.recvfrom(1500)
            except socket.timeout:
                continue
            except OSError:
                break
            server = parse_offer(data, xid)
            if server and server not in servers:
                servers.append(server)
        return servers
    finally:
        sock.close()
