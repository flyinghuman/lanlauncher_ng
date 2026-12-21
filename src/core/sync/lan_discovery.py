"""Bounded UDP discovery and explicit pairing for LANLauncherNG servers."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import math
import os
import re
import secrets
import logging
import socket
import struct
import threading
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

DISCOVERY_PORT = 28384
# Clients send broadcast searches from this port so a firewall can allow the
# unicast replies: conntrack does not match replies to broadcast requests.
DISCOVERY_REPLY_PORT = 28386
_MAX_PACKET = 8192
_MAX_CAPABILITIES = 6144
_ID = re.compile(r"^(?:[A-Z2-7]{7}-){7}[A-Z2-7]{7}$")


def _pair_proof(
    code: str,
    kind: str,
    nonce: str,
    server_id: str,
    client_id: str,
    capabilities: dict | None = None,
) -> str:
    fields = [kind, nonce, server_id, client_id]
    if capabilities is not None:
        fields.append(json.dumps(capabilities, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False))
    message = "\n".join(fields).encode("ascii")
    return hmac.new(code.encode("ascii"), message, hashlib.sha256).hexdigest()


PAIRING_LIFETIME_SECONDS = 3 * 24 * 60 * 60
_PAIRING_LOCKOUT_SECONDS = 60
# A client resends its request until it is answered; keep answers long enough for that.
_PAIRING_ANSWER_SECONDS = 30
_MAX_PAIRING_ANSWERS = 128


class LanPairing:
    """Persist a reusable, expiring LAN-party code and bound online guesses."""

    def __init__(self, server_id: Callable[[], str], approve: Callable[[str], bool | dict], *,
                 clock=time.time, storage: Path | None = None):
        self._server_id = server_id
        self._approve = approve
        self._clock = clock
        self._storage = storage
        self._lock = threading.Lock()
        self._code = ""
        self._expires = 0.0
        self._attempts = 0
        self._locked_until = 0.0
        self._failed_proofs: set[tuple[str, str]] = set()
        self._answers: dict[tuple[str, str, str], tuple[float, dict]] = {}
        self._open = False
        self._open_attempts: list[tuple[float, str, str]] = []
        self._load()

    def _load(self) -> None:
        if self._storage is None:
            return
        self._open = self._storage.with_name("open-pairing.json").is_file()
        try:
            data = json.loads(self._storage.read_text(encoding="utf-8"))
            code, expires = data["code"], float(data["expires_at"])
            if isinstance(code, str) and re.fullmatch(r"[0-9]{4}", code) and self._clock() < expires <= self._clock() + PAIRING_LIFETIME_SECONDS:
                self._code, self._expires = code, expires
        except (OSError, ValueError, TypeError, KeyError, OverflowError):
            pass

    def _save(self, code: str, expires: float) -> None:
        if self._storage is None:
            return
        self._storage.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".lan-pairing-", dir=self._storage.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(
                    {"code": code, "expires_at": expires},
                    handle,
                    separators=(",", ":"),
                )
            os.replace(name, self._storage)
        finally:
            Path(name).unlink(missing_ok=True)

    # -- pairing without a code (LLNG-514) --
    # Off unless the admin allows it: then a client that finds exactly this one server connects without typing the
    # code. Nobody authenticates the answer then, so this is meant for a LAN party where everybody is welcome.
    @property
    def open(self) -> bool:
        with self._lock:
            return self._open

    def set_open(self, enabled: bool) -> None:
        with self._lock:
            self._open = bool(enabled)
            self._open_attempts.clear()
            if self._storage is not None:
                path = self._storage.with_name("open-pairing.json")
                if self._open:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text('{"open":true}', encoding="utf-8")
                else:
                    path.unlink(missing_ok=True)

    def accept_open(self, request: dict) -> dict | None:
        nonce, server_id, client_id = (request.get(key) for key in ("nonce", "server_id", "client_id"))
        if not all(isinstance(value, str) for value in (nonce, server_id, client_id)):
            return None
        if not re.fullmatch(r"[a-f0-9]{32}", nonce) or not _ID.fullmatch(server_id) or not _ID.fullmatch(client_id) or server_id == client_id:
            return None
        with self._lock:
            now = self._clock()
            if not self._open:
                return None
            try:
                if self._server_id() != server_id:
                    return None
            except Exception:
                return None
            # UDP retries of one request are one attempt; a flood of new requests is bounded.
            self._open_attempts = [stamp for stamp in self._open_attempts if now - stamp[0] < 60]
            if (nonce, client_id) not in {stamp[1:] for stamp in self._open_attempts}:
                if len(self._open_attempts) >= 20:
                    return None
                self._open_attempts.append((now, nonce, client_id))
            key = (client_id, nonce, "open")
            if key in self._answers and now - self._answers[key][0] < _PAIRING_ANSWER_SECONDS:
                return self._answers[key][1]
            try:
                approval = self._approve(client_id)
            except Exception:
                return None
            if not approval:
                return None
            response = {"type": "llng-paired-v1", "nonce": nonce, "server_id": server_id, "client_id": client_id,
                        "open": True, "capabilities": dict(approval) if isinstance(approval, dict) else {}}
            while len(self._answers) >= _MAX_PAIRING_ANSWERS:
                self._answers.pop(next(iter(self._answers)))
            self._answers[key] = (self._clock(), response)
            return response

    def begin(self) -> str:
        with self._lock:
            now = self._clock()
            if self._code and now < self._expires:
                return self._code
            return self._renew_locked(now)

    def renew(self) -> str:
        """Replace the current code immediately and restart its three-day lifetime."""
        with self._lock:
            return self._renew_locked(self._clock())

    def _renew_locked(self, now: float) -> str:
        previous_code = self._code if now < self._expires else ""
        if previous_code:
            candidate = secrets.randbelow(9999)
            previous_number = int(previous_code)
            if candidate >= previous_number:
                candidate += 1
        else:
            candidate = secrets.randbelow(10000)
        code = f"{candidate:04d}"
        expires = now + PAIRING_LIFETIME_SECONDS
        self._save(code, expires)
        self._code, self._expires = code, expires
        self._attempts = 0
        self._locked_until = 0
        self._failed_proofs.clear()
        return code

    def remaining(self) -> int:
        with self._lock:
            return max(0, math.ceil(self._expires - self._clock())) if self._code else 0

    def accept(self, request: dict) -> dict | None:
        nonce, server_id, client_id, proof = (request.get(key) for key in ("nonce", "server_id", "client_id", "proof"))
        if not all(isinstance(value, str) for value in (nonce, server_id, client_id, proof)):
            return None
        if not re.fullmatch(r"[a-f0-9]{32}", nonce) or not _ID.fullmatch(server_id) or not _ID.fullmatch(client_id) or server_id == client_id or not re.fullmatch(r"[a-f0-9]{64}", proof):
            return None
        with self._lock:
            now = self._clock()
            if not self._code or now >= self._expires or now < self._locked_until:
                return None
            if self._locked_until:
                self._locked_until = 0
                self._attempts = 0
                self._failed_proofs.clear()
            try:
                if self._server_id() != server_id:
                    return None
            except Exception:
                return None
            if not hmac.compare_digest(
                proof,
                _pair_proof(
                    self._code,
                    "request",
                    nonce,
                    server_id,
                    client_id,
                ),
            ):
                # UDP retries of one failed request count as one attempt.
                attempt = (nonce, proof)
                if attempt not in self._failed_proofs:
                    self._failed_proofs.add(attempt)
                    self._attempts += 1
                    if self._attempts >= 5:
                        self._locked_until = now + _PAIRING_LOCKOUT_SECONDS
                return None
            # Approving issues new credentials. Retransmissions that queued up
            # behind a slow approval must not replace the ones the client got first.
            self._answers = {
                key: value for key, value in self._answers.items() if now - value[0] < _PAIRING_ANSWER_SECONDS
            }
            request_key = (client_id, nonce, proof)
            if request_key in self._answers:
                return self._answers[request_key][1]
            try:
                approval = self._approve(client_id)
                if isinstance(approval, dict):
                    capabilities = dict(approval)
                elif approval:
                    capabilities = None
                else:
                    return None
            except Exception:
                return None
            response = {"type": "llng-paired-v1", "nonce": nonce, "server_id": server_id,
                        "client_id": client_id}
            if capabilities is not None:
                try:
                    encoded = json.dumps(capabilities, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")
                except (TypeError, ValueError, UnicodeError):
                    return None
                if len(encoded) > _MAX_CAPABILITIES:
                    return None
                response["capabilities"] = capabilities
            response["proof"] = _pair_proof(self._code, "response", nonce, server_id, client_id, capabilities)
            while len(self._answers) >= _MAX_PAIRING_ANSWERS:
                self._answers.pop(next(iter(self._answers)))
            # Timed from now: the approval itself may have taken seconds.
            self._answers[request_key] = (self._clock(), response)
            return response


def pair_server_capabilities(
    address: str,
    server_id: str,
    client_id: str,
    code: str,
    *,
    port: int = DISCOVERY_PORT,
    timeout: float = 3.0,
) -> dict | None:
    """Pair with a server and return its code-authenticated capability payload."""
    target = ipaddress.ip_address(address)
    if target.version != 4 or target.is_multicast or target.is_unspecified or str(target) == "255.255.255.255":
        raise ValueError("lan_pair_address_invalid")
    if not _ID.fullmatch(server_id) or not _ID.fullmatch(client_id) or server_id == client_id or not re.fullmatch(r"[0-9]{4}", code):
        raise ValueError("lan_pair_invalid")
    nonce = secrets.token_hex(16)
    request = {"type": "llng-pair-v1", "nonce": nonce, "server_id": server_id, "client_id": client_id,
               "proof": _pair_proof(code, "request", nonce, server_id, client_id)}
    deadline = time.monotonic() + max(0.1, min(timeout, 5.0))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect((str(target), port))
        while time.monotonic() < deadline:
            sock.send(json.dumps(request).encode("utf-8"))
            sock.settimeout(min(0.5, max(0.01, deadline - time.monotonic())))
            try:
                raw = sock.recv(_MAX_PACKET + 1)
                if len(raw) > _MAX_PACKET:
                    continue
                reply = json.loads(raw.decode("utf-8"))
            except socket.timeout:
                continue
            except (ValueError, UnicodeError):
                continue
            if not isinstance(reply, dict) or reply.get("type") != "llng-paired-v1" or reply.get("nonce") != nonce:
                continue
            if reply.get("server_id") != server_id or reply.get("client_id") != client_id:
                continue
            capabilities = reply.get("capabilities")
            if capabilities is not None and not isinstance(capabilities, dict):
                continue
            try:
                expected = _pair_proof(code, "response", nonce, server_id, client_id, capabilities)
            except (TypeError, ValueError, UnicodeError):
                continue
            if isinstance(reply.get("proof"), str) and hmac.compare_digest(reply["proof"], expected):
                return capabilities or {}
    return None


def pair_server_open(address: str, server_id: str, client_id: str, *, port: int = DISCOVERY_PORT, timeout: float = 3.0) -> dict | None:
    """Pair with a server that allows pairing without a code; returns its capability payload."""
    target = ipaddress.ip_address(address)
    if target.version != 4 or target.is_multicast or target.is_unspecified or str(target) == "255.255.255.255":
        raise ValueError("lan_pair_address_invalid")
    if not _ID.fullmatch(server_id) or not _ID.fullmatch(client_id) or server_id == client_id:
        raise ValueError("lan_pair_invalid")
    nonce = secrets.token_hex(16)
    request = {"type": "llng-pair-open-v1", "nonce": nonce, "server_id": server_id, "client_id": client_id}
    deadline = time.monotonic() + max(0.1, min(timeout, 5.0))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect((str(target), port))
        while time.monotonic() < deadline:
            sock.send(json.dumps(request).encode("utf-8"))
            sock.settimeout(min(0.5, max(0.01, deadline - time.monotonic())))
            try:
                reply = json.loads(sock.recv(_MAX_PACKET + 1).decode("utf-8"))
            except (socket.timeout, ValueError, UnicodeError):
                continue
            if (isinstance(reply, dict) and reply.get("type") == "llng-paired-v1" and reply.get("open") is True
                    and reply.get("nonce") == nonce and reply.get("server_id") == server_id
                    and reply.get("client_id") == client_id and isinstance(reply.get("capabilities"), dict)):
                return reply["capabilities"]
    return None


def pair_server(address: str, server_id: str, client_id: str, code: str, *, port: int = DISCOVERY_PORT, timeout: float = 3.0) -> bool:
    return pair_server_capabilities(address, server_id, client_id, code, port=port, timeout=timeout) is not None


_IP_PKTINFO = getattr(socket, "IP_PKTINFO", None)


def reply_source_address(ancdata: list) -> str:
    """Pick the local address a reply must come from, from IP_PKTINFO data.

    struct in_pktinfo is (ifindex, spec_dst, addr). For unicast requests the
    header destination ``addr`` is what the client asked for; for broadcasts
    ``spec_dst`` is this host's address on the receiving interface.
    """
    for level, kind, data in ancdata:
        if level != socket.IPPROTO_IP or kind != _IP_PKTINFO or len(data) < 12:
            continue
        spec_dst = ipaddress.IPv4Address(data[4:8])
        header_dst = ipaddress.IPv4Address(data[8:12])
        if header_dst.is_multicast or str(header_dst).endswith(".255") or header_dst.is_unspecified:
            return "" if spec_dst.is_unspecified else str(spec_dst)
        return str(header_dst)
    return ""


class LanDiscoveryServer:
    def __init__(
        self,
        info: Callable[[], dict | None],
        *,
        pairing: LanPairing | None = None,
        host: str = "0.0.0.0",
        port: int = DISCOVERY_PORT,
    ):
        self._info = info
        self._pairing = pairing
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self._socket.bind((host, port))
        except OSError:
            self._socket.close()
            raise
        self._socket.settimeout(0.25)
        # A host with several networks (Docker, VPN, Hyper-V) would otherwise
        # answer from whichever address the route picks; a client firewall then
        # drops the reply because it does not match the address it asked.
        self._pktinfo = False
        if _IP_PKTINFO is not None and hasattr(self._socket, "recvmsg"):
            try:
                self._socket.setsockopt(socket.IPPROTO_IP, _IP_PKTINFO, 1)
                self._pktinfo = True
            except OSError:
                self._pktinfo = False
        self.port = int(self._socket.getsockname()[1])
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run, daemon=True, name="lan-discovery"
        )

    def start(self) -> None:
        self._thread.start()

    def close(self) -> None:
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=2)
        self._socket.close()

    def _receive(self) -> tuple[bytes, tuple, str]:
        if self._pktinfo:
            packet, ancdata, _flags, address = self._socket.recvmsg(
                _MAX_PACKET + 1, socket.CMSG_SPACE(12)
            )
            return packet, address, reply_source_address(ancdata)
        packet, address = self._socket.recvfrom(_MAX_PACKET + 1)
        return packet, address, ""

    def _reply(self, data: bytes, address: tuple, source: str) -> None:
        if self._pktinfo and source:
            info = struct.pack("=I4s4s", 0, socket.inet_aton(source), b"\0\0\0\0")
            try:
                self._socket.sendmsg([data], [(socket.IPPROTO_IP, _IP_PKTINFO, info)], 0, address)
                return
            except OSError:
                pass
        self._socket.sendto(data, address)

    def _run(self) -> None:
        logger = logging.getLogger(__name__)
        while not self._stop.is_set():
            try:
                packet, address, source = self._receive()
            except socket.timeout:
                continue
            except ConnectionResetError:
                # Windows reports an ICMP "port unreachable" from an earlier reply
                # on the next receive; that must not end discovery for everyone.
                continue
            except OSError:
                if self._stop.is_set():
                    return
                logger.warning("lan_discovery_receive_failed", exc_info=True)
                time.sleep(0.25)
                continue
            if len(packet) > _MAX_PACKET:
                continue
            try:
                request = json.loads(packet.decode("utf-8"))
                if not isinstance(request, dict):
                    continue
                if request.get("type") == "llng-pair-open-v1":
                    if self._pairing is not None:
                        response = self._pairing.accept_open(request)
                        if response is not None:
                            self._reply(json.dumps(response).encode("utf-8"), address, source)
                    continue
                if request.get("type") == "llng-pair-v1":
                    if self._pairing is not None:
                        response = self._pairing.accept(request)
                        if response is not None:
                            self._reply(json.dumps(response).encode("utf-8"), address, source)
                    continue
                if request.get("type") != "llng-discover-v1":
                    continue
                nonce = request.get("nonce")
                if not isinstance(nonce, str) or not re.fullmatch(
                    r"[a-f0-9]{32}", nonce
                ):
                    continue
                try:
                    info = self._info()
                except Exception:
                    continue
                if not isinstance(info, dict) or not _ID.fullmatch(
                    str(info.get("device_id", ""))
                ):
                    continue
                response = {
                    "type": "llng-server-v1",
                    "nonce": nonce,
                    "name": str(info.get("name") or "LANLauncherNG")[:80],
                    "device_id": info["device_id"],
                    "catalog_folder_id": "locallansync",
                    "tcp_port": info.get("tcp_port", 22000),
                    "pair_open": bool(self._pairing is not None and self._pairing.open),
                }
                if type(response["tcp_port"]) is not int or not 1 <= response["tcp_port"] <= 65535:
                    continue
                self._reply(json.dumps(response).encode("utf-8"), address, source)
                logger.info(
                    "lan_discovery_answered client=%s:%s via=%s",
                    address[0], address[1], source or "-",
                )
            except (ValueError, UnicodeError, OSError):
                continue


LAUNCHER_HOST = "launcher.lan"


def resolve_fallback_address(host: str = LAUNCHER_HOST, resolver: Callable[[str], str] | None = None) -> str:
    """The IPv4 address the LAN's name server gives for the launcher host, or "" (LLNG-513)."""
    try:
        address = ipaddress.ip_address((resolver or socket.gethostbyname)(host))
    except (OSError, ValueError, UnicodeError):
        return ""
    if address.version != 4 or address.is_multicast or address.is_unspecified or address.is_loopback:
        return ""
    return str(address)


def discover_servers_with_fallback(
    *,
    target: str = "255.255.255.255",
    resolver: Callable[[str], str] | None = None,
    **options,
) -> list[dict]:
    """Broadcast search; when nothing answers (blocked broadcast, Wi-Fi isolation) ask the host `launcher.lan` directly.

    Only the default broadcast search falls back: an address typed in by the user is asked as it is.
    """
    servers = discover_servers(target=target, **options)
    if servers or target != "255.255.255.255":
        return servers
    address = resolve_fallback_address(resolver=resolver)
    if not address:
        return []
    logging.getLogger(__name__).info("lan_discovery_fallback target=%s", address)
    return discover_servers(target=address, **options)


def discover_servers(
    *,
    target: str = "255.255.255.255",
    port: int = DISCOVERY_PORT,
    timeout: float = 1.0,
    reply_port: int = DISCOVERY_REPLY_PORT,
) -> list[dict]:
    """Discover servers via IPv4 broadcast or a manually supplied IPv4 address."""
    address = ipaddress.ip_address(target)
    if address.version != 4:
        raise ValueError("lan_discovery_address_invalid")
    nonce = secrets.token_hex(16)
    request = json.dumps({"type": "llng-discover-v1", "nonce": nonce}).encode("utf-8")
    found: dict[tuple[str, str], dict] = {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        try:
            sock.bind(("0.0.0.0", reply_port))
        except OSError:
            # Another search or program holds the port; replies still arrive
            # where the firewall allows them (for example manual IP searches).
            sock.bind(("0.0.0.0", 0))
        sock_port = sock.getsockname()[1]
        deadline = time.monotonic() + max(0.1, min(timeout, 3.0))
        # UDP may drop single packets (Wi-Fi, ARP warm-up); resend a few times.
        resend_every = max(0.05, (deadline - time.monotonic()) / 3)
        next_send = time.monotonic()
        while time.monotonic() < deadline:
            if time.monotonic() >= next_send:
                try:
                    sock.sendto(request, (str(address), port))
                except OSError as exc:
                    logging.getLogger(__name__).info("lan_discovery_send_failed target=%s error=%s", address, exc)
                next_send = time.monotonic() + resend_every
            sock.settimeout(max(0.01, min(next_send, deadline) - time.monotonic()))
            try:
                packet, sender = sock.recvfrom(_MAX_PACKET + 1)
            except socket.timeout:
                continue
            except ConnectionResetError:
                # Windows: ICMP "port unreachable" for an earlier send.
                continue
            if len(packet) > _MAX_PACKET:
                continue
            if sender[1] != port:
                continue
            try:
                item = json.loads(packet.decode("utf-8"))
                if (
                    not isinstance(item, dict)
                    or item.get("type") != "llng-server-v1"
                    or item.get("nonce") != nonce
                ):
                    continue
                device_id = item.get("device_id")
                if (
                    not isinstance(device_id, str)
                    or not _ID.fullmatch(device_id)
                    or item.get("catalog_folder_id") != "locallansync"
                ):
                    continue
                name = item.get("name")
                tcp_port = item.get("tcp_port", 22000)
                if not isinstance(name, str) or len(name) > 80 or type(tcp_port) is not int or not 1 <= tcp_port <= 65535:
                    continue
                found[(device_id, sender[0])] = {
                    "name": name,
                    "device_id": device_id,
                    "address": sender[0],
                    "catalog_folder_id": "locallansync",
                    "tcp_port": tcp_port,
                    "pair_open": item.get("pair_open") is True,
                }
            except (ValueError, UnicodeError):
                continue
    logging.getLogger(__name__).info(
        "lan_discovery_search target=%s reply_port=%s servers=%s",
        address, sock_port, ",".join(f"{item['address']}" for item in found.values()) or "-",
    )
    return sorted(
        found.values(), key=lambda item: (item["name"].casefold(), item["address"])
    )
