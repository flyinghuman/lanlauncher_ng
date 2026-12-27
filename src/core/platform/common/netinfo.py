"""Local address and path MTU towards a LAN host, shared by the platform adapters."""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import time

ADDRESS_CACHE_SECONDS = 15.0
# Interfaces of containers and virtual machines: not where other players reach this computer.
_VIRTUAL_PREFIXES = ("lo", "docker", "veth", "br-", "virbr", "vnet")
_addresses: tuple[float, list[str]] = (float("-inf"), [])


def _interface_addresses() -> list[str]:
    if sys.platform.startswith("linux"):
        # The host name often resolves to 127.0.1.1 only, so ask the interfaces.
        try:
            result = subprocess.run(["ip", "-j", "-4", "addr", "show"], capture_output=True, text=True,
                                    timeout=5, check=False)
            data = json.loads(result.stdout or "[]")
        except (OSError, ValueError, subprocess.SubprocessError):
            return []
        return [str(address.get("local") or "")
                for item in data
                if "UP" in (item.get("flags") or []) and not str(item.get("ifname") or "").startswith(_VIRTUAL_PREFIXES)
                for address in item.get("addr_info") or [] if address.get("family") == "inet"]
    try:
        return [info[4][0] for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        return []


def local_addresses() -> list[str]:
    """The IPv4 addresses of this computer in the network, cached as the status is asked often."""
    global _addresses
    now = time.monotonic()
    if now - _addresses[0] >= ADDRESS_CACHE_SECONDS:
        found = [address for address in _interface_addresses()
                 if address and not address.startswith(("127.", "169.254."))]
        _addresses = (now, list(dict.fromkeys(found)))
    return list(_addresses[1])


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
