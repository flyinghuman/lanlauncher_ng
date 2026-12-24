"""The netboot service of the LLNG server (ADR-0008, LLNG-505): dnsmasq as a child process and the HTTP boot server.

Linux only. The settings live in ``data/netboot.json``; the image is a catalog tool downloaded to the library.
Ports below 1024 (DHCP 67, TFTP 69, DNS 53) need file capabilities on the bundled dnsmasq, granted once with
polkit; LLNG itself never runs as root.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import subprocess
import tempfile
import threading
import time
from dataclasses import replace
from pathlib import Path
from typing import Callable

from src.core.netboot import dhcp_probe
from src.core.netboot.config import (
    NetbootConfigError,
    NetbootSettings,
    NetworkInfo,
    check_range_in_network,
    normalize_settings,
    render_dnsmasq_config,
)
from src.core.netboot.events import NetbootEvents
from src.core.netboot.http import NetbootHttpServer
from src.core.netboot.image import NetbootImage, load_image, locate_image

LOGGER = logging.getLogger(__name__)
CAPABILITIES = "cap_net_bind_service,cap_net_raw,cap_net_admin+ep"
LOG_MAX_BYTES = 8 * 1024 * 1024  # dnsmasq.log is cut when it grows past this (a long party with DNS)


# How often a blocked DHCP server is looked for again.
DHCP_RETRY_SECONDS = 30.0
# How often an own, running DHCP server looks for a second one (each look shows up in the console).
DHCP_WATCH_SECONDS = 120.0


def list_interfaces() -> list[NetworkInfo]:
    """IPv4 interfaces that could serve a network (no loopback, no addresses of containers' bridges is not filtered)."""
    try:
        result = subprocess.run(["ip", "-j", "-4", "addr", "show"], capture_output=True, text=True, timeout=5, check=False)
        data = json.loads(result.stdout or "[]")
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    found: list[NetworkInfo] = []
    for item in data:
        name = str(item.get("ifname") or "")
        if not name or name == "lo" or "UP" not in (item.get("flags") or []):
            continue
        for addr in item.get("addr_info") or []:
            if addr.get("family") == "inet" and addr.get("local"):
                found.append(NetworkInfo(name, str(addr["local"]), int(addr.get("prefixlen") or 24)))
                break
    return found


def default_route_interface() -> str:
    try:
        result = subprocess.run(["ip", "-j", "-4", "route", "show", "default"], capture_output=True, text=True, timeout=5, check=False)
        routes = json.loads(result.stdout or "[]")
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""
    return str(routes[0].get("dev") or "") if routes else ""


# CAP_NET_BIND_SERVICE (10), CAP_NET_ADMIN (12), CAP_NET_RAW (13)
_NEEDED_CAPABILITY_BITS = (1 << 10) | (1 << 12) | (1 << 13)


def _ambient_capabilities(status_path: str = "/proc/self/status") -> int:
    """The ambient capability set of this process (a systemd service can hand these to its children)."""
    try:
        for line in Path(status_path).read_text(encoding="ascii").splitlines():
            if line.startswith("CapAmb:"):
                return int(line.split(":", 1)[1].strip(), 16)
    except (OSError, ValueError):
        pass
    return 0


def has_capabilities(path: Path) -> bool:
    """True when dnsmasq can open the DHCP, TFTP and DNS ports: it carries file capabilities, our service has them as
    ambient capabilities (the systemd unit of LLNG Headless), or we are root and need none."""
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return True
    if _ambient_capabilities() & _NEEDED_CAPABILITY_BITS == _NEEDED_CAPABILITY_BITS:
        return True
    try:
        return bool(os.getxattr(path, "security.capability"))
    except (OSError, AttributeError):
        return False


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


class NetbootService:
    def __init__(
        self,
        *,
        data_dir: Path,
        repo_root: Path,
        library_supplier: Callable[[], Path],
        tools_supplier: Callable[[], list[dict]],
        platform_name: str = "linux",
    ) -> None:
        self._data_dir = Path(data_dir)
        self._repo_root = Path(repo_root)
        self._library = library_supplier
        self._tools = tools_supplier
        self._platform = platform_name
        self._lock = threading.RLock()
        self._settings_path = self._data_dir / "netboot.json"
        self._state_dir = self._data_dir / "netboot"
        self._settings = self._load()
        # What happens at this start of the launcher (LLNG-593): with autostart a set-up network boot runs, also
        # after it was stopped, so DNS and DHCP are there after a reboot; without it only a click starts it.
        configured = bool(self._settings.image_id) or self._serves_network(self._settings)
        self._settings = replace(self._settings, enabled=self._settings.autostart and configured)
        self._process: subprocess.Popen | None = None
        # Another DHCP server answered: DNS runs alone until it is gone (LLNG-596).
        self._dhcp_blocked = False
        self._dhcp_retry_at = 0.0
        self._dhcp_retry: threading.Thread | None = None
        self._dhcp_others: list[str] = []  # addresses of other DHCP servers seen last (LLNG-600)
        self._http: NetbootHttpServer | None = None
        self._image: NetbootImage | None = None
        self._network: NetworkInfo | None = None
        self._error = ""
        self._warnings: list[str] = []
        self._started_at = 0.0
        # The console (LLNG-519): the lines of dnsmasq and of the image server, newest last.
        self.events = NetbootEvents()
        self._tail_stop = threading.Event()

    # --- settings -----------------------------------------------------------------------------------------

    @staticmethod
    def _serves_network(settings: NetbootSettings) -> bool:
        """DNS and an own DHCP server run without an image too (LLNG-594)."""
        return settings.dns_enabled or settings.dhcp_mode == "full"

    @property
    def supported(self) -> bool:
        return self._platform == "linux"

    @property
    def dnsmasq_path(self) -> Path:
        return self._repo_root / "vendor" / "bin" / "linux-x64" / "dnsmasq"

    @property
    def tftp_root(self) -> Path:
        return self._repo_root / "vendor" / "bin" / "linux-x64" / "netboot"

    def _load(self) -> NetbootSettings:
        try:
            raw = json.loads(self._settings_path.read_text(encoding="utf-8"))
            return normalize_settings(raw)
        except (OSError, ValueError, NetbootConfigError):
            return NetbootSettings()

    def _save(self, settings: NetbootSettings) -> None:
        self._data_dir.mkdir(parents=True, exist_ok=True)
        handle, temp_name = tempfile.mkstemp(dir=self._data_dir, prefix=".netboot-", suffix=".tmp")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                json.dump(settings.as_dict(), stream, indent=2)
            os.replace(temp_name, self._settings_path)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)

    def settings(self) -> NetbootSettings:
        return self._settings

    def image_waiting(self) -> bool:
        """True while DNS or DHCP run without the chosen image although it is usable by now."""
        if not self.running or self._dhcp_blocked or self._image is not None or not self._settings.image_id:
            return False
        try:
            self._resolve_image(self._settings)
        except NetbootConfigError:
            return False
        return True

    def retry_dhcp(self) -> None:
        """Looks for other DHCP servers now and then, in the background since the look takes seconds.

        While DHCP is blocked this waits for the other server to leave; while our own DHCP server runs it
        notices a second one that was switched on later.
        """
        if not self.running or time.monotonic() < self._dhcp_retry_at:
            return
        if not (self._dhcp_blocked or self._settings.dhcp_mode == "full"):
            return
        if self._dhcp_retry is not None and self._dhcp_retry.is_alive():
            return
        network = self._network
        if network is None:
            return

        def look() -> None:
            others = dhcp_probe.probe(network.address, interface=network.interface)
            with self._lock:
                blocked = self._dhcp_blocked
                self._dhcp_retry_at = time.monotonic() + (DHCP_RETRY_SECONDS if blocked else DHCP_WATCH_SECONDS)
                # Unknown says nothing; neither does a look at a service that was stopped or changed meanwhile.
                if others is None or not self.running or self._network != network:
                    return
                # Our own server answers the look too.
                others = [address for address in others if address != network.address]
                if others and others != self._dhcp_others:
                    self.events.add("system", "sys_dhcp_other", ", ".join(others))
                self._dhcp_others = others
                if blocked and not others:
                    self.stop()
                    self.start()

        self._dhcp_retry = threading.Thread(target=look, name="netboot-dhcp-retry", daemon=True)
        self._dhcp_retry.start()

    def update_settings(self, raw: dict) -> dict:
        """Stores new settings; a running service restarts with them, a switch to ``enabled`` starts it."""
        if not self.supported:
            return {"ok": False, "message": "netboot_unsupported"}
        with self._lock:
            try:
                settings = normalize_settings(raw, self._settings)
            except NetbootConfigError as exc:
                return {"ok": False, "message": str(exc)}
            self._save(settings)
            self._settings = settings
            was_running = self.running
            if was_running:
                self.stop()
            if settings.enabled:
                result = self.start()
                if not result.get("ok"):
                    return result
            return {"ok": True, "message": "ok", "state": self.status()}

    # --- helpers ------------------------------------------------------------------------------------------

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def _resolve_network(self, settings: NetbootSettings) -> NetworkInfo:
        wanted = settings.interface or default_route_interface()
        interfaces = list_interfaces()
        for info in interfaces:
            if info.interface == wanted:
                return info
        raise NetbootConfigError("netboot_interface_missing")

    def _resolve_image(self, settings: NetbootSettings) -> NetbootImage:
        if not settings.image_id:
            raise NetbootConfigError("netboot_image_not_chosen")
        folder = locate_image(self._library() / settings.image_id)
        if folder is None:
            raise NetbootConfigError("netboot_image_missing")
        try:
            return load_image(folder)
        except ValueError as exc:
            raise NetbootConfigError(str(exc)) from exc

    def _verify_binary(self) -> None:
        path = self.dnsmasq_path
        if not path.is_file():
            raise NetbootConfigError("netboot_dnsmasq_missing")
        expected = ""
        # Installed packages keep the sources, and with them the manifest, below app/.
        for folder in (self._repo_root / "tools", self._repo_root / "app" / "tools"):
            try:
                manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
                expected = next(t["sha256"] for t in manifest["tools"]
                                if t["name"] == "dnsmasq" and t["platform"] == "linux-x64")
                break
            except (OSError, ValueError, StopIteration, KeyError):
                continue
        # No known checksum is as bad as a wrong one: the program gets network rights.
        if not expected or _sha256(path).lower() != str(expected).lower():
            raise NetbootConfigError("netboot_dnsmasq_corrupt")
        for name in ("undionly.kpxe", "ipxe.efi"):
            if not (self.tftp_root / name).is_file():
                raise NetbootConfigError("netboot_loader_missing")

    # --- life cycle ---------------------------------------------------------------------------------------

    def start(self) -> dict:
        if not self.supported:
            return {"ok": False, "message": "netboot_unsupported"}
        with self._lock:
            if self.running:
                return {"ok": True, "message": "ok", "state": self.status()}
            settings = self._settings
            self._error = ""
            self._warnings = []
            try:
                self._verify_binary()
                network = self._resolve_network(settings)
                check_range_in_network(settings, network)
                image = None
                try:
                    image = self._resolve_image(settings)
                except NetbootConfigError as exc:
                    if not self._serves_network(settings):
                        raise
                    if settings.image_id:
                        self._warnings.append(str(exc))
                effective, self._dhcp_blocked, self._dhcp_others = settings, False, []
                if not has_capabilities(self.dnsmasq_path):
                    raise NetbootConfigError("netboot_privileges_missing")
                if settings.dhcp_mode == "full":
                    others = dhcp_probe.probe(network.address, interface=network.interface)
                    self._dhcp_others = list(others or [])
                    self._dhcp_retry_at = time.monotonic() + DHCP_WATCH_SECONDS
                    if others and settings.dhcp_force:
                        self.events.add("system", "sys_dhcp_other", ", ".join(others))
                    elif others and settings.dns_enabled:
                        # Handing out addresses would collide, answering names does not: run DNS only.
                        effective, image = replace(settings, dhcp_mode="proxy"), None
                        self._dhcp_blocked = True
                        self._dhcp_retry_at = time.monotonic() + DHCP_RETRY_SECONDS
                        self.events.add("system", "sys_dhcp_blocked")
                    elif others:
                        self._warnings.append("netboot_dhcp_conflict")
                        raise NetbootConfigError("netboot_dhcp_conflict")
                    if others is None:
                        self._warnings.append("netboot_dhcp_probe_unavailable")
                self._state_dir.mkdir(parents=True, exist_ok=True)
                log_path = self._data_dir / "logs" / "dnsmasq.log"
                log_path.parent.mkdir(parents=True, exist_ok=True)
                config = render_dnsmasq_config(
                    effective, network, tftp_root=str(self.tftp_root), state_dir=str(self._state_dir), log_path=str(log_path),
                    boot=image is not None,
                )
                config_path = self._state_dir / "dnsmasq.conf"
                config_path.write_text(config, encoding="utf-8")
                log_path.write_text("", encoding="utf-8")
                self._image = image
                if image is not None:
                    self._http = NetbootHttpServer(network.address, settings, lambda: self._image, events=self.events)
                    self._http.start()
                self._process = subprocess.Popen(
                    [str(self.dnsmasq_path), "--keep-in-foreground", f"--conf-file={config_path}"],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                time.sleep(0.6)
                if self._process.poll() is not None:
                    detail = (self._process.stderr.read() if self._process.stderr else "").strip().splitlines()
                    LOGGER.warning("netboot_dnsmasq_exit detail=%s", detail[-1] if detail else "")
                    self._process = None
                    raise NetbootConfigError("netboot_dnsmasq_failed")
                self._network = network
                self._started_at = time.time()
                self._start_tail(log_path)
                self.events.add("system", "sys_started", network.address)
            except NetbootConfigError as exc:
                self._error = str(exc)
                self.events.add("system", f"sys_start_failed:{exc}")
                self._cleanup()
                return {"ok": False, "message": str(exc)}
            except OSError as exc:
                LOGGER.warning("netboot_start_failed error=%s", exc)
                self._error = "netboot_start_failed"
                self._cleanup()
                return {"ok": False, "message": "netboot_start_failed"}
            return {"ok": True, "message": "ok", "state": self.status()}

    def _start_tail(self, log_path: Path) -> None:
        """Reads what dnsmasq writes (DHCP, PXE, TFTP, DNS) into the console; the file stays small."""
        self._tail_stop.set()
        stop = self._tail_stop = threading.Event()

        def run() -> None:
            position = 0
            while not stop.is_set():
                try:
                    size = log_path.stat().st_size
                    if size < position:
                        position = 0
                    if size > position:
                        with log_path.open("rb") as handle:
                            handle.seek(position)
                            data = handle.read(size - position)
                        cut = data.rfind(b"\n")
                        if cut >= 0:
                            position += cut + 1
                            for line in data[:cut].decode("utf-8", "replace").splitlines():
                                self.events.add_dnsmasq_line(line)
                    if size > LOG_MAX_BYTES:
                        os.truncate(log_path, 0)
                        position = 0
                except OSError:
                    pass
                stop.wait(0.4)

        threading.Thread(target=run, name="netboot-console", daemon=True).start()

    def events_since(self, since: object) -> dict:
        return {"ok": True, "message": "ok", **self.events.since(since if isinstance(since, int) else 0)}

    def _cleanup(self) -> None:
        was_running = self._process is not None
        self._tail_stop.set()
        if was_running:
            self.events.add("system", "sys_stopped")
        if self._http is not None:
            try:
                self._http.stop()
            except OSError:
                pass
            self._http = None
        process, self._process = self._process, None
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
        self._network = None
        self._image = None

    def stop(self) -> dict:
        with self._lock:
            self._cleanup()
            return {"ok": True, "message": "ok", "state": self.status()}

    def shutdown(self) -> None:
        self.stop()

    def setup_privileges(self) -> dict:
        """Grants the capabilities to the bundled dnsmasq once; polkit asks the user for the password."""
        if not self.supported:
            return {"ok": False, "message": "netboot_unsupported"}
        try:
            self._verify_binary()
        except NetbootConfigError as exc:
            return {"ok": False, "message": str(exc)}
        if has_capabilities(self.dnsmasq_path):
            return {"ok": True, "message": "ok", "state": self.status()}
        command = ["pkexec", "setcap", CAPABILITIES, str(self.dnsmasq_path)]
        if os.environ.get("DISPLAY") is None and os.environ.get("WAYLAND_DISPLAY") is None:
            command = ["sudo", "-n", "setcap", CAPABILITIES, str(self.dnsmasq_path)]
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
        except (OSError, subprocess.SubprocessError):
            return {"ok": False, "message": "netboot_privileges_failed"}
        if result.returncode != 0 or not has_capabilities(self.dnsmasq_path):
            return {"ok": False, "message": "netboot_privileges_failed"}
        return {"ok": True, "message": "ok", "state": self.status()}

    # --- status -------------------------------------------------------------------------------------------

    def delete_lease(self, mac: str) -> dict:
        """Removes a lease; dnsmasq only reads its lease file at the start, so a running service restarts."""
        mac = str(mac or "").strip().lower()
        path = self._state_dir / "dnsmasq.leases"
        with self._lock:
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except OSError:
                lines = []
            kept = [line for line in lines if not (len(line.split()) > 1 and line.split()[1].lower() == mac)]
            if len(kept) == len(lines):
                return {"ok": False, "message": "netboot_lease_not_found"}
            was_running = self.running
            if was_running:
                self._cleanup()
            path.write_text("".join(line + "\n" for line in kept), encoding="utf-8")
            if was_running:
                result = self.start()
                if not result.get("ok"):
                    return result
            return {"ok": True, "message": "ok", "state": self.status()}

    def _leases(self) -> list[dict]:
        try:
            lines = (self._state_dir / "dnsmasq.leases").read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        leases = []
        for line in lines:
            parts = line.split()
            if len(parts) >= 4:
                leases.append({"expires": int(parts[0]) if parts[0].isdigit() else 0, "mac": parts[1], "ip": parts[2], "name": "" if parts[3] == "*" else parts[3]})
        return leases

    def status(self) -> dict:
        settings = self._settings
        image_state, image_info = "none", None
        if settings.image_id:
            try:
                image = self._image or self._resolve_image(settings)
                image_state, image_info = "ready", image.as_dict()
            except NetbootConfigError as exc:
                image_state = str(exc)
        interfaces = [{"name": i.interface, "address": i.address, "prefix": i.prefix} for i in list_interfaces()] if self.supported else []
        binary_ok = self.supported and self.dnsmasq_path.is_file()
        return {
            "supported": self.supported,
            "enabled": settings.enabled,
            "running": self.running,
            "boot": self.running and self._image is not None,
            "dhcp_blocked": self.running and self._dhcp_blocked,
            "dhcp_others": list(self._dhcp_others) if self.running or self._error == "netboot_dhcp_conflict" else [],
            "settings": settings.as_dict(),
            "interfaces": interfaces,
            "image": image_info,
            "image_state": image_state,
            "tools": self._tools(),
            "privileges": {
                "available": binary_ok,
                "granted": binary_ok and has_capabilities(self.dnsmasq_path),
            },
            "server": {"address": self._network.address if self._network else "", "interface": self._network.interface if self._network else "", "http_port": settings.http_port},
            "clients": self._http.activity.snapshot() if self._http else [],
            "leases": self._leases(),
            "error": self._error,
            "warnings": list(self._warnings),
            "started_at": self._started_at,
        }
