"""Netboot service of the LLNG server (ADR-0008, LLNG-505/506)."""

from __future__ import annotations

import time
import hashlib
import json
import subprocess
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.core.netboot import dhcp_probe
from src.core.netboot.config import (
    NetbootConfigError,
    NetbootSettings,
    NetworkInfo,
    check_range_in_network,
    ipxe_script,
    normalize_settings,
    render_dnsmasq_config,
)
from src.core.netboot.http import NetbootHttpServer
from src.core.netboot.image import IMAGE_FILES, load_image, locate_image
from src.core.netboot.service import NetbootService

REPO = Path(__file__).resolve().parents[2]
NETWORK = NetworkInfo("eth0", "192.168.1.10", 24)


def make_image(folder: Path, version: str = "1.0", sizes=(5, 7, 4096)) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, size in zip(IMAGE_FILES, sizes):
        data = (name.encode() * size)[:size]
        (folder / name).write_bytes(data)
        files[name] = {"size": size, "sha256": hashlib.sha256(data).hexdigest()}
    (folder / "netboot.json").write_text(
        json.dumps({"schema_version": 1, "type": "netboot-image", "version": version, "llng_version": "0.8", "base": "cachyos", "files": files}),
        encoding="utf-8",
    )
    return folder


class SettingsTests(unittest.TestCase):
    def test_defaults_are_proxy_dhcp_without_dns(self) -> None:
        settings = normalize_settings({})
        self.assertEqual((settings.dhcp_mode, settings.dns_enabled, settings.enabled), ("proxy", False, False))

    def test_full_dhcp_needs_a_valid_range(self) -> None:
        with self.assertRaisesRegex(NetbootConfigError, "netboot_dhcp_range_required"):
            normalize_settings({"dhcp_mode": "full"})
        with self.assertRaisesRegex(NetbootConfigError, "netboot_invalid_dhcp_range"):
            normalize_settings({"dhcp_mode": "full", "dhcp_range_start": "10.0.0.9", "dhcp_range_end": "10.0.0.2"})
        with self.assertRaisesRegex(NetbootConfigError, "netboot_invalid_dhcp_range"):
            normalize_settings({"dhcp_mode": "full", "dhcp_range_start": "nonsense", "dhcp_range_end": "10.0.0.2"})

    def test_values_that_would_break_the_configuration_are_refused(self) -> None:
        for raw, key in (
            ({"interface": "eth0\nport=53"}, "netboot_invalid_interface"),
            ({"dns_domain": "lan\nserver=1.1.1.1"}, "netboot_invalid_dns_name"),
            ({"dns_hostname": "a.b"}, "netboot_invalid_dns_name"),
            ({"dns_upstream": "8.8.8.8, evil"}, "netboot_invalid_dns_upstream"),
            ({"dhcp_lease": "12h\nport=1"}, "netboot_invalid_dhcp_lease"),
            ({"http_port": 80}, "netboot_invalid_http_port"),
            ({"dhcp_mode": "bridge"}, "netboot_invalid_dhcp_mode"),
            ({"image_id": "../x"}, "netboot_invalid_image"),
            ({"dns_upstream": "::1"}, "netboot_invalid_dns_upstream"),
        ):
            with self.subTest(raw=raw), self.assertRaisesRegex(NetbootConfigError, key):
                normalize_settings(raw)

    def test_upstream_accepts_text_and_lists(self) -> None:
        self.assertEqual(normalize_settings({"dns_upstream": "1.1.1.1, 9.9.9.9"}).dns_upstream, ("1.1.1.1", "9.9.9.9"))
        self.assertEqual(normalize_settings({"dns_upstream": ["1.1.1.1"]}).dns_upstream, ("1.1.1.1",))

    def test_range_must_lie_in_the_network(self) -> None:
        settings = normalize_settings({"dhcp_mode": "full", "dhcp_range_start": "10.0.0.5", "dhcp_range_end": "10.0.0.9"})
        with self.assertRaisesRegex(NetbootConfigError, "outside_network"):
            check_range_in_network(settings, NETWORK)
        inside = normalize_settings({"dhcp_mode": "full", "dhcp_range_start": "192.168.1.100", "dhcp_range_end": "192.168.1.150"})
        check_range_in_network(inside, NETWORK)


class DnsmasqConfigTests(unittest.TestCase):
    def render(self, **raw) -> str:
        return render_dnsmasq_config(
            normalize_settings(raw), NETWORK, tftp_root="/t", state_dir="/s", log_path="/s/log"
        )

    def test_proxy_mode_never_hands_out_addresses(self) -> None:
        text = self.render()
        self.assertIn("dhcp-range=192.168.1.0,proxy", text)
        self.assertIn("pxe-service=tag:!ipxe,x86PC", text)
        self.assertIn("pxe-service=tag:!ipxe,X86-64_EFI", text)
        self.assertNotIn("dhcp-authoritative", text)
        self.assertIn("port=0", text)  # no DNS unless asked for
        self.assertIn("interface=eth0", text)
        self.assertIn("bind-interfaces", text)

    def test_full_mode_with_gateway_and_dns(self) -> None:
        text = self.render(
            dhcp_mode="full", dhcp_range_start="192.168.1.100", dhcp_range_end="192.168.1.150",
            dhcp_gateway="192.168.1.1", dns_enabled=True, dns_upstream="1.1.1.1",
        )
        self.assertIn("dhcp-range=192.168.1.100,192.168.1.150,255.255.255.0,12h", text)
        self.assertIn("dhcp-option=option:router,192.168.1.1", text)
        self.assertIn("dhcp-option=option:dns-server,192.168.10.10".replace("168.10.10", "168.1.10"), text)
        self.assertIn("server=1.1.1.1", text)
        self.assertIn("no-resolv", text)
        self.assertIn("address=/llng-server.lan/192.168.1.10", text)
        self.assertNotIn("port=0", text)

    def test_the_loader_files_follow_the_client_type(self) -> None:
        text = self.render()
        self.assertIn("undionly.kpxe", text)
        self.assertIn("ipxe.efi", text)
        self.assertIn("http://192.168.1.10:28390/netboot/boot.ipxe", text)

    @unittest.skipUnless((REPO / "vendor/bin/linux-x64/dnsmasq").is_file(), "dnsmasq is not bundled here")
    def test_dnsmasq_accepts_the_generated_configuration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for name, raw in (
                ("proxy", {}),
                ("full", {"dhcp_mode": "full", "dhcp_range_start": "192.168.1.100", "dhcp_range_end": "192.168.1.150", "dns_enabled": True}),
            ):
                conf = Path(tmp) / f"{name}.conf"
                conf.write_text(
                    render_dnsmasq_config(normalize_settings(raw), NETWORK, tftp_root=tmp, state_dir=tmp, log_path=f"{tmp}/log"),
                    encoding="utf-8",
                )
                result = subprocess.run(
                    [str(REPO / "vendor/bin/linux-x64/dnsmasq"), "--test", f"--conf-file={conf}"],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(result.returncode, 0, (name, result.stderr))


class ManualDnsTests(unittest.TestCase):
    def test_records_are_validated_and_rendered(self) -> None:
        settings = normalize_settings({"dns_enabled": True, "dns_records": [{"name": "NAS", "address": "192.168.1.20"}, {"name": "tv.example.lan", "address": "192.168.1.21"}]})
        self.assertEqual(settings.dns_records, (("nas", "192.168.1.20"), ("tv.example.lan", "192.168.1.21")))
        text = render_dnsmasq_config(settings, NETWORK, tftp_root="/t", state_dir="/s", log_path="/s/log")
        self.assertIn("host-record=nas.lan,192.168.1.20", text)
        self.assertIn("host-record=tv.example.lan,192.168.1.21", text)
        self.assertEqual(settings.as_dict()["dns_records"][0], {"name": "nas", "address": "192.168.1.20"})

    def test_bad_records_are_refused(self) -> None:
        for records in (
            [{"name": "a b", "address": "192.168.1.2"}],
            [{"name": "x\nport=1", "address": "192.168.1.2"}],
            [{"name": "nas", "address": "not-an-ip"}],
            [{"name": "nas", "address": ""}],
            [{"name": "nas", "address": "192.168.1.2"}, {"name": "NAS", "address": "192.168.1.3"}],
        ):
            with self.subTest(records=records), self.assertRaisesRegex(NetbootConfigError, "netboot_(invalid_dns_record|invalid_dns_record)"):
                normalize_settings({"dns_records": records})


class DhcpDnsTests(unittest.TestCase):
    def test_dns_servers_for_the_clients(self) -> None:
        raw = {"dhcp_mode": "full", "dhcp_range_start": "192.168.1.100", "dhcp_range_end": "192.168.1.150", "dns_enabled": True}
        auto = render_dnsmasq_config(normalize_settings(raw), NETWORK, tftp_root="/t", state_dir="/s", log_path="/s/log")
        self.assertIn("option:dns-server,192.168.1.10", auto)
        own = render_dnsmasq_config(normalize_settings({**raw, "dhcp_dns": "9.9.9.9, 1.1.1.1"}), NETWORK, tftp_root="/t", state_dir="/s", log_path="/s/log")
        self.assertIn("dhcp-option=option:dns-server,9.9.9.9,1.1.1.1", own)
        with self.assertRaisesRegex(NetbootConfigError, "netboot_invalid_dhcp_dns"):
            normalize_settings({**raw, "dhcp_dns": "nope"})


class LeaseTests(unittest.TestCase):
    def test_a_lease_can_be_deleted_and_an_unknown_one_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            service = ServiceTests().make(tmp)
            leases = Path(tmp) / "data/netboot/dnsmasq.leases"
            leases.parent.mkdir(parents=True, exist_ok=True)
            leases.write_text("1 aa:bb:cc:dd:ee:01 10.0.0.5 pc1 *\n1 aa:bb:cc:dd:ee:02 10.0.0.6 pc2 *\n", encoding="utf-8")
            self.assertEqual(service.delete_lease("AA:BB:CC:DD:EE:01")["ok"], True)
            self.assertEqual([lease["name"] for lease in service.status()["leases"]], ["pc2"])
            self.assertEqual(service.delete_lease("aa:bb:cc:dd:ee:09")["message"], "netboot_lease_not_found")


class ImageTests(unittest.TestCase):
    def test_a_complete_image_loads(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            game = Path(tmp) / "img"
            make_image(game / ".iroh", version="2.5")
            image = load_image(locate_image(game))
            self.assertEqual(image.version, "2.5")
            self.assertEqual(set(image.sizes), set(IMAGE_FILES))

    def test_missing_or_short_files_and_bad_manifests_are_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = make_image(Path(tmp) / "a")
            (folder / "rootfs.sfs").write_bytes(b"short")
            with self.assertRaisesRegex(ValueError, "netboot_image_incomplete"):
                load_image(folder)
            (folder / "netboot.json").write_text("{not json", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "netboot_image_invalid"):
                load_image(folder)
            self.assertIsNone(locate_image(Path(tmp) / "nothing"))

    def test_verify_detects_a_changed_squashfs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = make_image(Path(tmp) / "a")
            load_image(folder, verify=True)
            data = bytearray((folder / "rootfs.sfs").read_bytes())
            data[0] ^= 0xFF
            (folder / "rootfs.sfs").write_bytes(bytes(data))
            with self.assertRaisesRegex(ValueError, "netboot_image_corrupt"):
                load_image(folder, verify=True)

    def test_the_menu_script_names_server_image_and_hash(self) -> None:
        script = ipxe_script(NetbootSettings(), host="192.168.1.10:28390", image_version="1.0", sha256="ab" * 32)
        self.assertIn("kernel http://192.168.1.10:28390/netboot/image/1.0/vmlinuz", script)
        self.assertIn("llng_sha256=" + "ab" * 32, script)
        self.assertIn("root=llng-netboot", script)
        self.assertIn("llng_reset=1", script)


class HttpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        folder = make_image(Path(self.tmp.name) / "img", version="3.1", sizes=(10, 20, 5000))
        self.image = load_image(folder)
        settings = normalize_settings({"http_port": 28391})
        self.server = NetbootHttpServer("127.0.0.1", settings, lambda: self.image)
        self.server.start()
        self.addCleanup(self.server.stop)
        self.base = f"http://127.0.0.1:{self.server.port}"

    def get(self, path: str, headers=None):
        request = urllib.request.Request(self.base + path, headers=headers or {})
        return urllib.request.urlopen(request, timeout=5)

    def test_boot_script_uses_the_host_the_client_asked_for(self) -> None:
        body = self.get("/netboot/boot.ipxe", {"Host": "10.1.2.3:28390"}).read().decode()
        self.assertIn("http://10.1.2.3:28390/netboot/image/3.1/vmlinuz", body)

    def test_files_and_ranges(self) -> None:
        full = self.get("/netboot/image/3.1/rootfs.sfs").read()
        self.assertEqual(len(full), 5000)
        part = self.get("/netboot/image/3.1/rootfs.sfs", {"Range": "bytes=100-199"})
        self.assertEqual(part.status, 206)
        self.assertEqual(part.read(), full[100:200])
        self.assertEqual(part.headers["Content-Range"], "bytes 100-199/5000")
        tail = self.get("/netboot/image/3.1/rootfs.sfs", {"Range": "bytes=4990-"}).read()
        self.assertEqual(tail, full[4990:])
        suffix = self.get("/netboot/image/3.1/rootfs.sfs", {"Range": "bytes=-10"}).read()
        self.assertEqual(suffix, full[-10:])

    def test_bad_ranges_and_unknown_paths_are_refused(self) -> None:
        for path, headers, code in (
            ("/netboot/image/3.1/rootfs.sfs", {"Range": "bytes=9000-"}, 416),
            ("/netboot/image/3.1/rootfs.sfs", {"Range": "bytes=abc"}, 416),
            ("/netboot/image/9.9/rootfs.sfs", {}, 404),
            ("/netboot/image/3.1/netboot.json", {}, 404),
            ("/netboot/image/3.1/../../etc/passwd", {}, 404),
            ("/etc/passwd", {}, 404),
        ):
            with self.subTest(path=path, headers=headers), self.assertRaises(urllib.error.HTTPError) as caught:
                self.get(path, headers)
            self.assertEqual(caught.exception.code, code)

    def test_downloads_show_up_as_client_activity(self) -> None:
        self.get("/netboot/image/3.1/vmlinuz").read()
        # The server notes the progress after it has sent the bytes, so it may lag behind.
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            clients = self.server.activity.snapshot()
            if clients and "vmlinuz" in clients[0]["files"]:
                break
            time.sleep(0.01)
        self.assertEqual(clients[0]["address"], "127.0.0.1")
        self.assertEqual(clients[0]["files"]["vmlinuz"], {"sent": 10, "total": 10})


class ProbeTests(unittest.TestCase):
    def test_offer_is_recognised_by_transaction_id(self) -> None:
        xid = 0x1234
        offer = bytearray(240) + bytes([53, 1, 2, 54, 4, 192, 168, 1, 1, 255])
        offer[0] = 2
        offer[4:8] = xid.to_bytes(4, "big")
        offer[236:240] = b"\x63\x82\x53\x63"
        self.assertEqual(dhcp_probe.parse_offer(bytes(offer), xid), "192.168.1.1")
        self.assertIsNone(dhcp_probe.parse_offer(bytes(offer), xid + 1))
        self.assertIsNone(dhcp_probe.parse_offer(b"short", xid))

    def test_discover_is_a_broadcast_request(self) -> None:
        packet = dhcp_probe.build_discover(7, b"\x02" * 6)
        self.assertEqual(packet[0], 1)
        self.assertEqual(packet[4:8], (7).to_bytes(4, "big"))
        self.assertEqual(packet[240:243], bytes([53, 1, 1]))

    def test_without_the_client_port_the_result_is_unknown(self) -> None:
        sock = MagicMock()
        sock.bind.side_effect = PermissionError
        with patch("src.core.netboot.dhcp_probe.socket.socket", return_value=sock):
            self.assertIsNone(dhcp_probe.probe("192.168.1.10"))


class ServiceTests(unittest.TestCase):
    def make(self, tmp: str, platform_name="linux") -> NetbootService:
        root = Path(tmp) / "app"
        (root / "vendor/bin/linux-x64/netboot").mkdir(parents=True, exist_ok=True)
        (root / "tools").mkdir(exist_ok=True)
        binary = root / "vendor/bin/linux-x64/dnsmasq"
        binary.write_bytes(b"#!/bin/sh\nsleep 30\n")
        binary.chmod(0o755)
        for loader in ("undionly.kpxe", "ipxe.efi"):
            (root / "vendor/bin/linux-x64/netboot" / loader).write_bytes(b"x")
        (root / "tools/manifest.json").write_text(
            json.dumps({"tools": [{"name": "dnsmasq", "platform": "linux-x64", "sha256": hashlib.sha256(binary.read_bytes()).hexdigest()}]}),
            encoding="utf-8",
        )
        library = Path(tmp) / "library"
        make_image(library / "boot-image" / ".iroh", version="1.0")
        return NetbootService(
            data_dir=Path(tmp) / "data", repo_root=root, library_supplier=lambda: library,
            tools_supplier=lambda: [], platform_name=platform_name,
        )

    def test_a_program_without_a_known_checksum_is_not_started(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make(tmp)
            (Path(tmp) / "app/tools/manifest.json").write_text('{"tools": []}', encoding="utf-8")
            with self.assertRaises(Exception):
                service._verify_binary()  # noqa: SLF001

    def test_the_checksum_is_found_in_the_installed_layout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make(tmp)
            manifest = Path(tmp) / "app/tools/manifest.json"
            (Path(tmp) / "app/app/tools").mkdir(parents=True)
            manifest.rename(Path(tmp) / "app/app/tools/manifest.json")
            service._verify_binary()  # noqa: SLF001

    def test_it_is_refused_off_linux(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make(tmp, platform_name="other")
            self.assertEqual(service.update_settings({"enabled": True})["message"], "netboot_unsupported")
            self.assertFalse(service.status()["supported"])

    def test_start_needs_an_image_the_privileges_and_an_interface(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make(tmp)
            interfaces = [NetworkInfo("eth0", "127.0.0.1", 24)]
            with patch("src.core.netboot.service.list_interfaces", return_value=interfaces), patch(
                "src.core.netboot.service.default_route_interface", return_value="eth0"
            ):
                self.assertEqual(service.update_settings({"enabled": True})["message"], "netboot_image_not_chosen")
                self.assertEqual(
                    service.update_settings({"enabled": True, "image_id": "boot-image"})["message"], "netboot_privileges_missing"
                )
                with patch("src.core.netboot.service.has_capabilities", return_value=True):
                    result = service.update_settings({"enabled": True, "interface": "wlan9"})
                    self.assertEqual(result["message"], "netboot_interface_missing")
                    result = service.update_settings({"enabled": True, "interface": "eth0", "http_port": 28392})
                    self.assertTrue(result["ok"], result)
                    state = service.status()
                    self.assertTrue(state["running"])
                    self.assertEqual(state["server"]["address"], "127.0.0.1")
                    config = (Path(tmp) / "data/netboot/dnsmasq.conf").read_text(encoding="utf-8")
                    self.assertIn("interface=eth0", config)
                    self.assertTrue(service.stop()["ok"])
                    self.assertFalse(service.running)

    def test_dns_and_dhcp_run_without_an_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make(tmp)
            with patch("src.core.netboot.service.list_interfaces", return_value=[NetworkInfo("eth0", "127.0.0.1", 24)]), patch(
                "src.core.netboot.service.has_capabilities", return_value=True
            ):
                result = service.update_settings({"enabled": True, "interface": "eth0", "dns_enabled": True})
                self.assertTrue(result["ok"], result)
                state = service.status()
                self.assertEqual((state["running"], state["boot"], state["warnings"]), (True, False, []))
                config = (Path(tmp) / "data/netboot/dnsmasq.conf").read_text(encoding="utf-8")
                self.assertIn("port=53", config)
                for absent in ("enable-tftp", "dhcp-boot", "pxe-service", "dhcp-range"):
                    self.assertNotIn(absent, config)
                self.assertTrue(self.make(tmp).settings().enabled, "starts again with the server")
                # A chosen image that is not there yet does not hold the services back.
                self.assertTrue(service.update_settings({"image_id": "later", "http_port": 28393})["ok"])
                self.assertEqual(service.status()["warnings"], ["netboot_image_missing"])
                self.assertFalse(service.image_waiting())
                make_image(Path(tmp) / "library" / "later" / ".iroh", version="1.0")
                self.assertTrue(service.image_waiting())
                service.stop()

    def test_dns_runs_and_dhcp_is_tried_again_beside_another_server(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make(tmp)
            raw = {"enabled": True, "image_id": "boot-image", "interface": "eth0", "dhcp_mode": "full", "dns_enabled": True,
                   "dhcp_range_start": "127.0.0.50", "dhcp_range_end": "127.0.0.60", "http_port": 28394}
            config = Path(tmp) / "data/netboot/dnsmasq.conf"
            with patch("src.core.netboot.service.list_interfaces", return_value=[NetworkInfo("eth0", "127.0.0.1", 24)]), patch(
                "src.core.netboot.service.has_capabilities", return_value=True
            ), patch("src.core.netboot.service.dhcp_probe.probe", return_value=["192.168.1.1"]) as probe:
                self.assertTrue(service.update_settings(raw)["ok"])
                state = service.status()
                self.assertEqual((state["running"], state["dhcp_blocked"], state["boot"]), (True, True, False))
                self.assertNotIn("dhcp-range", config.read_text(encoding="utf-8"))
                self.assertFalse(service.image_waiting())

                def look() -> None:
                    service._dhcp_retry_at = 0.0  # noqa: SLF001
                    service.retry_dhcp()
                    service._dhcp_retry.join(5)  # noqa: SLF001

                for answer in (["192.168.1.1"], None):
                    probe.return_value = answer
                    look()
                    self.assertTrue(service.status()["dhcp_blocked"])
                probe.return_value = []
                look()
                state = service.status()
                self.assertEqual((state["running"], state["dhcp_blocked"], state["boot"]), (True, False, True))
                self.assertIn("dhcp-range=127.0.0.50", config.read_text(encoding="utf-8"))
                service.stop()

    def test_forced_dhcp_runs_and_a_later_second_server_is_named(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make(tmp)
            raw = {"enabled": True, "image_id": "boot-image", "interface": "eth0", "dhcp_mode": "full", "dns_enabled": True,
                   "dhcp_force": True, "dhcp_range_start": "127.0.0.50", "dhcp_range_end": "127.0.0.60", "http_port": 28395}
            config = Path(tmp) / "data/netboot/dnsmasq.conf"
            with patch("src.core.netboot.service.list_interfaces", return_value=[NetworkInfo("eth0", "127.0.0.1", 24)]), patch(
                "src.core.netboot.service.has_capabilities", return_value=True
            ), patch("src.core.netboot.service.dhcp_probe.probe", return_value=["192.168.1.1"]) as probe:
                self.assertTrue(service.update_settings(raw)["ok"])
                state = service.status()
                self.assertEqual((state["running"], state["dhcp_blocked"], state["boot"]), (True, False, True))
                self.assertEqual(state["dhcp_others"], ["192.168.1.1"])
                self.assertIn("dhcp-range=127.0.0.50", config.read_text(encoding="utf-8"))
                # The look at a running server: its own answer does not count.
                for answer, expected in ((["127.0.0.1"], []), (["127.0.0.1", "192.168.1.9"], ["192.168.1.9"])):
                    probe.return_value = answer
                    service._dhcp_retry_at = 0.0  # noqa: SLF001
                    service.retry_dhcp()
                    service._dhcp_retry.join(5)  # noqa: SLF001
                    self.assertEqual(service.status()["dhcp_others"], expected)
                    self.assertTrue(service.running)
                service.stop()

    def test_a_corrupt_or_missing_program_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make(tmp)
            service.dnsmasq_path.write_bytes(b"changed")
            self.assertEqual(service.update_settings({"enabled": True, "image_id": "boot-image"})["message"], "netboot_dnsmasq_corrupt")
            service.dnsmasq_path.unlink()
            self.assertEqual(service.update_settings({"enabled": True})["message"], "netboot_dnsmasq_missing")

    def test_full_dhcp_does_not_start_beside_another_server(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make(tmp)
            raw = {"enabled": True, "image_id": "boot-image", "interface": "eth0", "dhcp_mode": "full",
                   "dhcp_range_start": "127.0.0.50", "dhcp_range_end": "127.0.0.60"}
            with patch("src.core.netboot.service.list_interfaces", return_value=[NetworkInfo("eth0", "127.0.0.1", 24)]), patch(
                "src.core.netboot.service.has_capabilities", return_value=True
            ), patch("src.core.netboot.service.dhcp_probe.probe", return_value=["192.168.1.1"]):
                self.assertEqual(service.update_settings(raw)["message"], "netboot_dhcp_conflict")
                self.assertFalse(service.running)

    def test_settings_survive_a_new_service_object(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            service = self.make(tmp)
            service.update_settings({"image_id": "boot-image", "dns_upstream": "1.1.1.1"})
            again = self.make(tmp)
            self.assertEqual(again.settings().image_id, "boot-image")
            self.assertEqual(again.settings().dns_upstream, ("1.1.1.1",))

    def test_a_set_up_network_boot_starts_with_the_server_unless_switched_off(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(self.make(tmp).settings().enabled, "nothing is set up yet")
            service = self.make(tmp)
            service.update_settings({"image_id": "boot-image"})
            service.update_settings({"enabled": False})  # stopped by hand
            self.assertTrue(self.make(tmp).settings().enabled)
            service.update_settings({"autostart": False, "enabled": True})  # fails to start here, stays stored
            again = self.make(tmp)
            self.assertEqual((again.settings().autostart, again.settings().enabled), (False, False))


if __name__ == "__main__":
    unittest.main()


class ConsoleTests(unittest.TestCase):
    """The console of the netboot section (LLNG-519)."""

    def test_dnsmasq_lines_become_console_lines(self) -> None:
        from src.core.netboot.events import parse_dnsmasq_line

        self.assertEqual(parse_dnsmasq_line("dnsmasq[7]: query[A] pc.lan from 10.0.0.2"), ("dns", "A pc.lan", "10.0.0.2"))
        self.assertEqual(
            parse_dnsmasq_line("Dec 21 10:00:00 dnsmasq-dhcp[7]: DHCPACK(eth0) 10.0.0.9 52:54:00:00:00:01 pc")[0:3:2],
            ("dhcp", "10.0.0.9"),
        )
        # The form dnsmasq really writes with log-dhcp: a transaction number first.
        self.assertEqual(
            parse_dnsmasq_line("Dec 21 10:00:00 dnsmasq-dhcp[7]: 2901834 DHCPOFFER(eth0) 10.0.0.9 52:54:00:00:00:01"),
            ("dhcp", "DHCPOFFER(eth0) 10.0.0.9 52:54:00:00:00:01", "10.0.0.9"),
        )
        self.assertEqual(parse_dnsmasq_line("dnsmasq-tftp[7]: sent /srv/ipxe.efi to 10.0.0.9"), ("tftp", "sent /srv/ipxe.efi to 10.0.0.9", "10.0.0.9"))
        # Noise stays out: answers, cache notes, option lists.
        for noise in ("dnsmasq[7]: config pc.lan is 10.0.0.5", "dnsmasq-dhcp[7]: tags: eth0", "dnsmasq[7]: cleared cache", "other: x", ""):
            self.assertIsNone(parse_dnsmasq_line(noise), noise)

    def test_a_reader_only_gets_what_is_new(self) -> None:
        from src.core.netboot.events import NetbootEvents

        events = NetbootEvents(capacity=3)
        for index in range(5):
            events.add("dns", f"A host{index}", "10.0.0.2")
        first = events.since(0)
        self.assertEqual([item["text"] for item in first["events"]], ["A host2", "A host3", "A host4"])
        events.add("http", "rootfs.sfs: 10 %", "10.0.0.9")
        later = events.since(first["seq"])
        self.assertEqual([item["kind"] for item in later["events"]], ["http"])
        self.assertEqual(events.since("x")["seq"], later["seq"])
        events.add("nonsense", "x")
        self.assertEqual(events.since(later["seq"])["events"][0]["kind"], "system")

    def test_queries_are_logged_only_when_dns_is_on(self) -> None:
        raw = {"enabled": True, "interface": "eth0", "dhcp_mode": "proxy", "dns_enabled": False}
        self.assertNotIn("log-queries", render_dnsmasq_config(normalize_settings(raw), NETWORK, tftp_root="/t", state_dir="/s", log_path="/s/log"))
        raw["dns_enabled"] = True
        self.assertIn("log-queries", render_dnsmasq_config(normalize_settings(raw), NETWORK, tftp_root="/t", state_dir="/s", log_path="/s/log"))

    def test_the_image_server_reports_what_it_hands_out(self) -> None:
        from src.core.netboot.events import NetbootEvents

        with tempfile.TemporaryDirectory() as tmp:
            image = load_image(make_image(Path(tmp) / "img", version="3.2", sizes=(10, 20, 5000)))
            events = NetbootEvents()
            server = NetbootHttpServer("127.0.0.1", normalize_settings({"http_port": 28392}), lambda: image, events=events)
            server.start()
            self.addCleanup(server.stop)
            base = f"http://127.0.0.1:{server.port}"
            urllib.request.urlopen(f"{base}/netboot/image/3.2/vmlinuz", timeout=5).read()
            urllib.request.urlopen(urllib.request.Request(f"{base}/netboot/boot.ipxe", headers={"Host": "10.0.0.1:28390"}), timeout=5).read()
            texts = [item["text"] for item in events.since(0)["events"]]
            self.assertIn("boot.ipxe", texts)
            self.assertTrue(any(text.startswith("vmlinuz: download started") for text in texts), texts)
            self.assertIn("vmlinuz: complete", texts)


class ConsoleTailTests(unittest.TestCase):
    def test_the_service_reads_what_dnsmasq_writes(self) -> None:
        import time

        with tempfile.TemporaryDirectory() as tmp:
            service = NetbootService(
                data_dir=Path(tmp) / "data", repo_root=Path(tmp), library_supplier=lambda: Path(tmp),
                tools_supplier=lambda: [], platform_name="linux",
            )
            log = Path(tmp) / "dnsmasq.log"
            log.write_text("", encoding="utf-8")
            service._start_tail(log)  # noqa: SLF001
            self.addCleanup(service._tail_stop.set)  # noqa: SLF001
            with log.open("a", encoding="utf-8") as handle:
                handle.write("dnsmasq[1]: query[A] games.lan from 10.0.0.7\n")
                handle.write("dnsmasq-dhcp[1]: DHCPDISCOVER(eth0) 52:54:00:00:00:02\n")
                handle.write("dnsmasq[1]: query[AAAA] half-a-li")  # no newline yet: not read as a line
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and len(service.events.since(0)["events"]) < 2:
                time.sleep(0.1)
            texts = [item["text"] for item in service.events_since(0)["events"]]
            self.assertEqual(texts, ["A games.lan", "DHCPDISCOVER(eth0) 52:54:00:00:00:02"])
