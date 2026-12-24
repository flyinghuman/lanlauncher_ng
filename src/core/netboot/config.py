"""Settings of the netboot service and the configuration it hands to dnsmasq (ADR-0008, LLNG-505/506).

Pure logic, no processes and no files: the service builds on it and the tests cover it.
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import asdict, dataclass, field

DHCP_MODES = ("proxy", "full")
DEFAULT_HTTP_PORT = 28390
# Names are used in dnsmasq's configuration: letters, digits, dots and hyphens only.
_NAME_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9.-]{0,61}[A-Za-z0-9])?$")
_LEASE_RE = re.compile(r"^[0-9]{1,4}[smhd]?$")
_IFACE_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,15}$")


class NetbootConfigError(ValueError):
    """Invalid setting; the message is a stable key for the interface."""


@dataclass(frozen=True)
class NetbootSettings:
    enabled: bool = False
    autostart: bool = True  # start with the launcher, also after a stop; off: only by hand (LLNG-593)
    interface: str = ""  # empty: the interface of the default route
    image_id: str = ""  # catalog id of the netboot-image tool
    dhcp_mode: str = "proxy"  # proxy: the router assigns addresses; full: this server does
    dhcp_range_start: str = ""
    dhcp_range_end: str = ""
    dhcp_gateway: str = ""
    dhcp_lease: str = "12h"
    dhcp_force: bool = False  # hand out addresses although another DHCP server answers (LLNG-600)
    dhcp_dns: tuple[str, ...] = field(default_factory=tuple)  # DNS servers handed to clients; empty: automatic
    dns_enabled: bool = False
    dns_upstream: tuple[str, ...] = field(default_factory=tuple)
    dns_domain: str = "lan"
    dns_hostname: str = "llng-server"
    dns_records: tuple[tuple[str, str], ...] = field(default_factory=tuple)  # manual entries (name, address)
    http_port: int = DEFAULT_HTTP_PORT

    def as_dict(self) -> dict:
        data = asdict(self)
        data["dns_upstream"] = list(self.dns_upstream)
        data["dhcp_dns"] = list(self.dhcp_dns)
        data["dns_records"] = [{"name": name, "address": address} for name, address in self.dns_records]
        return data


def _text(value: object) -> str:
    return str(value if value is not None else "").strip()


def _address(value: str, key: str) -> str:
    if not value:
        return ""
    try:
        parsed = ipaddress.ip_address(value)
    except ValueError as exc:
        raise NetbootConfigError(f"netboot_invalid_{key}") from exc
    if parsed.version != 4:
        raise NetbootConfigError(f"netboot_invalid_{key}")
    return str(parsed)


def normalize_settings(raw: object, base: NetbootSettings | None = None) -> NetbootSettings:
    """Merge ``raw`` into ``base``; raises NetbootConfigError with a stable key for invalid values."""
    base = base or NetbootSettings()
    data = raw if isinstance(raw, dict) else {}

    def pick(key: str, fallback):
        return data[key] if key in data else fallback

    interface = _text(pick("interface", base.interface))
    if interface and not _IFACE_RE.fullmatch(interface):
        raise NetbootConfigError("netboot_invalid_interface")
    mode = _text(pick("dhcp_mode", base.dhcp_mode)).lower()
    if mode not in DHCP_MODES:
        raise NetbootConfigError("netboot_invalid_dhcp_mode")
    lease = _text(pick("dhcp_lease", base.dhcp_lease)) or "12h"
    if not _LEASE_RE.fullmatch(lease):
        raise NetbootConfigError("netboot_invalid_dhcp_lease")
    domain = _text(pick("dns_domain", base.dns_domain)) or "lan"
    hostname = _text(pick("dns_hostname", base.dns_hostname)) or "llng-server"
    if not _NAME_RE.fullmatch(domain) or not _NAME_RE.fullmatch(hostname) or "." in hostname:
        raise NetbootConfigError("netboot_invalid_dns_name")
    upstream_raw = pick("dns_upstream", base.dns_upstream)
    if isinstance(upstream_raw, str):
        upstream_raw = [item for item in re.split(r"[,\s]+", upstream_raw) if item]
    upstream = tuple(_address(_text(item), "dns_upstream") for item in (upstream_raw or ()))
    dhcp_dns_raw = pick("dhcp_dns", base.dhcp_dns)
    if isinstance(dhcp_dns_raw, str):
        dhcp_dns_raw = [item for item in re.split(r"[,\s]+", dhcp_dns_raw) if item]
    dhcp_dns = tuple(_address(_text(item), "dhcp_dns") for item in (dhcp_dns_raw or ()))
    records_raw = pick("dns_records", base.dns_records)
    records: list[tuple[str, str]] = []
    for item in records_raw or ():
        name, address = (item.get("name"), item.get("address")) if isinstance(item, dict) else (item[0], item[1])
        name, address = _text(name).lower().rstrip("."), _text(address)
        if not _NAME_RE.fullmatch(name) or not address or any(existing == name for existing, _ in records):
            raise NetbootConfigError("netboot_invalid_dns_record")
        records.append((name, _address(address, "dns_record")))
    try:
        port = int(pick("http_port", base.http_port))
    except (TypeError, ValueError) as exc:
        raise NetbootConfigError("netboot_invalid_http_port") from exc
    if not 1024 <= port <= 65535:
        raise NetbootConfigError("netboot_invalid_http_port")
    image_id = _text(pick("image_id", base.image_id))
    if image_id and not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", image_id):
        raise NetbootConfigError("netboot_invalid_image")

    settings = NetbootSettings(
        enabled=bool(pick("enabled", base.enabled)),
        autostart=bool(pick("autostart", base.autostart)),
        interface=interface,
        image_id=image_id,
        dhcp_mode=mode,
        dhcp_range_start=_address(_text(pick("dhcp_range_start", base.dhcp_range_start)), "dhcp_range"),
        dhcp_range_end=_address(_text(pick("dhcp_range_end", base.dhcp_range_end)), "dhcp_range"),
        dhcp_gateway=_address(_text(pick("dhcp_gateway", base.dhcp_gateway)), "dhcp_gateway"),
        dhcp_lease=lease,
        dhcp_force=bool(pick("dhcp_force", base.dhcp_force)),
        dhcp_dns=dhcp_dns,
        dns_enabled=bool(pick("dns_enabled", base.dns_enabled)),
        dns_upstream=upstream,
        dns_domain=domain,
        dns_hostname=hostname,
        dns_records=tuple(records),
        http_port=port,
    )
    if settings.dhcp_mode == "full":
        if not (settings.dhcp_range_start and settings.dhcp_range_end):
            raise NetbootConfigError("netboot_dhcp_range_required")
        if ipaddress.ip_address(settings.dhcp_range_start) > ipaddress.ip_address(settings.dhcp_range_end):
            raise NetbootConfigError("netboot_invalid_dhcp_range")
    return settings


@dataclass(frozen=True)
class NetworkInfo:
    """The interface the service listens on."""

    interface: str
    address: str  # the server's IPv4 address
    prefix: int  # length of the network prefix

    @property
    def network(self) -> ipaddress.IPv4Network:
        return ipaddress.ip_network(f"{self.address}/{self.prefix}", strict=False)


def check_range_in_network(settings: NetbootSettings, network: NetworkInfo) -> None:
    """A DHCP range outside the network of the interface could never be reached."""
    if settings.dhcp_mode != "full":
        return
    net = network.network
    for value in (settings.dhcp_range_start, settings.dhcp_range_end):
        if ipaddress.ip_address(value) not in net:
            raise NetbootConfigError("netboot_dhcp_range_outside_network")


def render_dnsmasq_config(
    settings: NetbootSettings,
    network: NetworkInfo,
    *,
    tftp_root: str,
    state_dir: str,
    log_path: str,
    boot: bool = True,
) -> str:
    """The dnsmasq configuration for ``settings`` (ADR-0008).

    proxyDHCP never hands out addresses: it only answers PXE clients with the boot loader. iPXE clients (the
    second stage) get the URL of the boot script; the first stage gets ``undionly.kpxe`` (BIOS) or ``ipxe.efi``
    (UEFI) over TFTP.
    """
    ip = network.address
    url = f"http://{ip}:{settings.http_port}/netboot/boot.ipxe"
    lines = [
        "# Written by LANLauncherNG (netboot service). Changes are overwritten.",
        f"interface={network.interface}",
        "bind-interfaces",
        "except-interface=lo",
        f"pid-file={state_dir}/dnsmasq.pid",
        f"log-facility={log_path}",
        "log-dhcp",
        # The console of the UI shows who asks for what (LLNG-519), also the names the computers look up.
        *(["log-queries"] if settings.dns_enabled else []),
        f"dhcp-leasefile={state_dir}/dnsmasq.leases",
        "# Nothing from the host: no /etc/hosts, no resolv.conf unless DNS is used.",
        "no-hosts",
        "no-poll",
    ]
    if boot:
        lines += [
            "enable-tftp",
            f"tftp-root={tftp_root}",
            "tftp-no-fail",
            "# Which client asks: iPXE (second stage), BIOS or UEFI x64 (first stage).",
            "dhcp-match=set:ipxe,175",
            "dhcp-userclass=set:ipxe,iPXE",
            "dhcp-match=set:bios,option:client-arch,0",
            "dhcp-match=set:efi64,option:client-arch,7",
            "dhcp-match=set:efi64,option:client-arch,9",
        ]
    if settings.dhcp_mode == "full":
        lines += [
            f"dhcp-range={settings.dhcp_range_start},{settings.dhcp_range_end},{_netmask(network)},{settings.dhcp_lease}",
            "dhcp-authoritative",
        ]
        if settings.dhcp_gateway:
            lines.append(f"dhcp-option=option:router,{settings.dhcp_gateway}")
        if settings.dhcp_dns:
            lines.append("dhcp-option=option:dns-server," + ",".join(settings.dhcp_dns))
        elif settings.dns_enabled:
            lines.append(f"dhcp-option=option:dns-server,{ip}")
        elif settings.dns_upstream:
            lines.append("dhcp-option=option:dns-server," + ",".join(settings.dns_upstream))
        if settings.dns_enabled:
            lines.append(f"dhcp-option=option:domain-name,{settings.dns_domain}")
        if boot:
            lines += [
                f"dhcp-boot=tag:ipxe,{url},,{ip}",
                f"dhcp-boot=tag:!ipxe,tag:bios,undionly.kpxe,,{ip}",
                f"dhcp-boot=tag:!ipxe,tag:efi64,ipxe.efi,,{ip}",
            ]
    elif boot:
        # proxyDHCP: the address range names the network only; the router stays the DHCP server.
        lines += [
            f"dhcp-range={network.network.network_address},proxy",
            f'pxe-service=tag:ipxe,x86PC,"LLNG netboot",{url}',
            f'pxe-service=tag:ipxe,X86-64_EFI,"LLNG netboot",{url}',
            f'pxe-service=tag:!ipxe,x86PC,"LLNG netboot (BIOS)",undionly.kpxe,{ip}',
            f'pxe-service=tag:!ipxe,X86-64_EFI,"LLNG netboot (UEFI)",ipxe.efi,{ip}',
        ]
        # dnsmasq in proxy mode also answers with dhcp-boot when pxe-service has no match; both are the same files.
        lines += [
            f"dhcp-boot=tag:ipxe,{url},,{ip}",
            f"dhcp-boot=tag:!ipxe,tag:bios,undionly.kpxe,,{ip}",
            f"dhcp-boot=tag:!ipxe,tag:efi64,ipxe.efi,,{ip}",
        ]
    if settings.dns_enabled:
        lines += [
            "port=53",
            f"domain={settings.dns_domain}",
            f"local=/{settings.dns_domain}/",
            "expand-hosts",
            f"address=/{settings.dns_hostname}.{settings.dns_domain}/{ip}",
            f"host-record={settings.dns_hostname}.{settings.dns_domain},{ip}",
            # Manual entries; a name without a dot belongs to the domain of the party.
            *[
                f"host-record={name if '.' in name else name + '.' + settings.dns_domain},{address}"
                for name, address in settings.dns_records
            ],
            "cache-size=1000",
            "domain-needed",
            "bogus-priv",
        ]
        if settings.dns_upstream:
            lines.append("no-resolv")
            lines += [f"server={address}" for address in settings.dns_upstream]
        else:
            lines.append("resolv-file=/etc/resolv.conf")
    else:
        lines.append("port=0")
    return "\n".join(lines) + "\n"


def _netmask(network: NetworkInfo) -> str:
    return str(network.network.netmask)


def ipxe_script(settings: NetbootSettings, *, host: str, image_version: str, sha256: str, reset: bool = False) -> str:
    """The menu script iPXE chains to (``/netboot/boot.ipxe``). ``host`` is the server as the client reached it."""
    base = f"http://{host}"
    common = (
        f"root=llng-netboot rw quiet "
        f"llng_server={base} llng_image={image_version} llng_sha256={sha256}"
    )
    return "\n".join(
        [
            "#!ipxe",
            "menu LLNG netboot",
            "item --key s start  Start LLNG",
            "item --key n nvidia  Start without the Nvidia driver (nouveau)",
            "item --key r reload  Download the image again",
            "item --key x reset   Reset the settings of this computer",
            "choose --default start --timeout 5000 target && goto ${target}",
            ":start",
            f"kernel {base}/netboot/image/{image_version}/vmlinuz {common}",
            f"initrd {base}/netboot/image/{image_version}/initramfs.img",
            "boot",
            ":nvidia",
            f"kernel {base}/netboot/image/{image_version}/vmlinuz {common} modprobe.blacklist=nvidia,nvidia_drm,nvidia_modeset nouveau.modeset=1",
            f"initrd {base}/netboot/image/{image_version}/initramfs.img",
            "boot",
            ":reload",
            f"kernel {base}/netboot/image/{image_version}/vmlinuz {common} llng_reload=1",
            f"initrd {base}/netboot/image/{image_version}/initramfs.img",
            "boot",
            ":reset",
            f"kernel {base}/netboot/image/{image_version}/vmlinuz {common} llng_reset=1",
            f"initrd {base}/netboot/image/{image_version}/initramfs.img",
            "boot",
            "",
        ]
    )
