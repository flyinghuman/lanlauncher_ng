"""Local address and path MTU towards a LAN host, shared by the platform adapters."""

from __future__ import annotations

import socket


def route_info(target: str, ip_mtu_option: int) -> dict:
    """Ask the routing table without sending anything: connect() on UDP is local."""
    result: dict = {"local_address": "", "mtu": None}
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect((target, 9))
            result["local_address"] = sock.getsockname()[0]
            try:
                result["mtu"] = sock.getsockopt(socket.IPPROTO_IP, ip_mtu_option) or None
            except OSError:
                pass
    except OSError:
        pass
    return result
