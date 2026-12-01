"""Tests for firewall rule checks, repair and installer rules (LLNG-355)."""

from __future__ import annotations

import base64
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.core.platform.base import ActionResult
from src.core.platform.common.firewall import INSTALLER_RULES, FirewallRule, required_rules
from src.core.platform.linux.adapter import LinuxPlatformAdapter
from src.core.platform.windows.adapter import WindowsPlatformAdapter


def _decode(command: list[str]) -> str:
    return base64.b64decode(command[command.index("-EncodedCommand") + 1]).decode("utf-16-le")


class RequiredRulesTests(unittest.TestCase):
    def test_rules_follow_role_party_flag_and_ouisync_port(self) -> None:
        specs = lambda rules: [rule.spec for rule in rules]  # noqa: E731
        self.assertEqual(specs(required_rules("server", party_enabled=True, ouisync_port=20209)), ["28384/udp", "28385/tcp", "20209/udp"])
        self.assertEqual(specs(required_rules("server", party_enabled=False, ouisync_port=31000)), ["28384/udp", "31000/udp"])
        self.assertEqual(specs(required_rules("client", party_enabled=True, ouisync_port=0)), ["28386/udp"])
        self.assertEqual(FirewallRule("udp", 20209).name, "LANLauncherNG UDP 20209")


class WindowsFirewallTests(unittest.TestCase):
    RULES = [FirewallRule("udp", 28384), FirewallRule("tcp", 28385)]

    def test_status_parses_found_rules_and_profile_state(self) -> None:
        adapter = WindowsPlatformAdapter()
        outputs = [
            '{"enabled":3,"found":["LANLauncherNG UDP 28384"]}',
            '{"enabled":3,"found":"LANLauncherNG TCP 28385"}',
            '{"enabled":0,"found":[]}',
            "garbage",
        ]
        commands = []

        def run(command, **_kwargs):
            commands.append(command)
            return SimpleNamespace(stdout=outputs[len(commands) - 1], returncode=0)

        with patch("src.core.platform.windows.adapter.subprocess.run", side_effect=run):
            first = adapter.firewall_status(self.RULES)
            second = adapter.firewall_status(self.RULES)
            off = adapter.firewall_status(self.RULES)
            broken = adapter.firewall_status(self.RULES)
        self.assertEqual((first["active"], first["missing"]), (True, ["28385/tcp"]))
        self.assertEqual(second["missing"], ["28384/udp"])
        self.assertFalse(off["active"])
        self.assertFalse(broken["verifiable"])
        script = _decode(commands[0])
        self.assertIn("Get-NetFirewallRule -DisplayName $names", script)
        self.assertIn("'LANLauncherNG UDP 28384', 'LANLauncherNG TCP 28385'", script)

    def test_open_runs_one_elevated_script_and_maps_exit_codes(self) -> None:
        adapter = WindowsPlatformAdapter()
        for code, ok, message in ((0, True, "firewall_rules_added"), (1223, False, "firewall_repair_cancelled"), (5, False, "firewall_repair_failed")):
            with self.subTest(code=code), patch(
                "src.core.platform.windows.adapter.subprocess.run",
                return_value=SimpleNamespace(returncode=code, stdout="", stderr="denied"),
            ) as run:
                result = adapter.firewall_open(self.RULES)
            self.assertEqual((result.ok, result.message), (ok, message))
        outer = _decode(run.call_args.args[0])
        self.assertIn("-Verb RunAs", outer)
        inner = base64.b64decode(re.search(r"'-EncodedCommand','([^']+)'", outer).group(1)).decode("utf-16-le")
        self.assertIn(
            "New-NetFirewallRule -DisplayName 'LANLauncherNG TCP 28385' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 28385 -Profile Any",
            inner,
        )
        self.assertIn("Remove-NetFirewallRule -DisplayName 'LANLauncherNG UDP 28384'", inner)
        with patch("src.core.platform.windows.adapter.subprocess.run", side_effect=subprocess.TimeoutExpired("x", 1)):
            self.assertEqual(adapter.firewall_open(self.RULES).message, "firewall_repair_failed")


class LinuxFirewallTests(unittest.TestCase):
    RULES = [FirewallRule("udp", 20209), FirewallRule("udp", 28386)]

    def _adapter(self, tmp: str, ufw_enabled: bool = False) -> LinuxPlatformAdapter:
        adapter = LinuxPlatformAdapter()
        config = Path(tmp) / "ufw.conf"
        config.write_text(f"ENABLED={'yes' if ufw_enabled else 'no'}\n", encoding="utf-8")
        adapter._ufw_config_path = str(config)
        return adapter

    def test_firewalld_status_and_open(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            adapter = self._adapter(tmp)

            def run(command, **_kwargs):
                if command[1:] == ["--state"]:
                    return SimpleNamespace(stdout="running\n", returncode=0)
                if command[1:] == ["--list-ports"]:
                    return SimpleNamespace(stdout="20209/udp 8080/tcp\n", returncode=0)
                return SimpleNamespace(stdout="", stderr="", returncode=0)

            which = lambda name: {"firewall-cmd": "/usr/bin/firewall-cmd", "pkexec": "/usr/bin/pkexec"}.get(name)  # noqa: E731
            with patch("src.core.platform.linux.adapter.shutil.which", side_effect=which), patch(
                "src.core.platform.linux.adapter.subprocess.run", side_effect=run
            ) as mocked:
                status = adapter.firewall_status(self.RULES)
                result = adapter.firewall_open(self.RULES)
            self.assertEqual((status["backend"], status["verifiable"], status["missing"]), ("firewalld", True, ["28386/udp"]))
            self.assertTrue(result.ok)
            pkexec_call = mocked.call_args.args[0]
            self.assertEqual(pkexec_call[:3], ["/usr/bin/pkexec", "/bin/sh", "-c"])
            self.assertEqual(
                pkexec_call[3],
                "/usr/bin/firewall-cmd --permanent --add-port=20209/udp && "
                "/usr/bin/firewall-cmd --permanent --add-port=28386/udp && /usr/bin/firewall-cmd --reload",
            )

    def test_ufw_is_unverifiable_without_root_and_parsed_as_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            adapter = self._adapter(tmp, ufw_enabled=True)
            which = lambda name: {"ufw": "/usr/sbin/ufw", "pkexec": "/usr/bin/pkexec"}.get(name)  # noqa: E731
            status_output = "Status: active\n\nTo Action From\n20209/udp ALLOW Anywhere\n20209/udp (v6) ALLOW Anywhere (v6)\n"
            with patch("src.core.platform.linux.adapter.shutil.which", side_effect=which), patch(
                "src.core.platform.linux.adapter.subprocess.run",
                return_value=SimpleNamespace(stdout=status_output, stderr="", returncode=0),
            ) as mocked:
                with patch("src.core.platform.linux.adapter.os.geteuid", return_value=1000):
                    self.assertEqual(adapter.firewall_status(self.RULES), {"backend": "ufw", "active": True, "verifiable": False, "missing": []})
                with patch("src.core.platform.linux.adapter.os.geteuid", return_value=0):
                    self.assertEqual(adapter.firewall_status(self.RULES)["missing"], ["28386/udp"])
                adapter.firewall_open(self.RULES)
            self.assertEqual(
                mocked.call_args.args[0][3],
                "/usr/sbin/ufw allow 20209/udp comment LANLauncherNG && /usr/sbin/ufw allow 28386/udp comment LANLauncherNG",
            )

    def test_no_firewall_and_missing_pkexec_and_cancel(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            adapter = self._adapter(tmp)
            with patch("src.core.platform.linux.adapter.shutil.which", return_value=None):
                self.assertEqual(adapter.firewall_status(self.RULES)["active"], False)
                self.assertEqual(adapter.firewall_open(self.RULES).message, "firewall_not_active")
            adapter = self._adapter(tmp, ufw_enabled=True)
            with patch("src.core.platform.linux.adapter.shutil.which", side_effect=lambda name: "/usr/sbin/ufw" if name == "ufw" else None):
                self.assertEqual(adapter.firewall_open(self.RULES).message, "firewall_elevation_unavailable")
            which = lambda name: {"ufw": "/usr/sbin/ufw", "pkexec": "/usr/bin/pkexec"}.get(name)  # noqa: E731
            with patch("src.core.platform.linux.adapter.shutil.which", side_effect=which), patch(
                "src.core.platform.linux.adapter.subprocess.run",
                return_value=SimpleNamespace(stdout="", stderr="dismissed", returncode=126),
            ):
                self.assertEqual(adapter.firewall_open(self.RULES).message, "firewall_repair_cancelled")


class ApplicationFirewallTests(unittest.TestCase):
    def _app(self, tmp: str):
        from src.core.config.loader import AppConfig
        from src.core.service.app import Application
        from src.core.service.feature_flags import FeatureFlags
        from src.core.service.settings_store import UserSettings

        app = Application(AppConfig(bind_port=0, db_path=str(Path(tmp) / "state.db")))
        self.addCleanup(app._server.server_close)
        self.addCleanup(app._party.close)
        app._feature_flags = FeatureFlags({"lan_party": True}, "")
        app._state.user_settings = UserSettings(
            nickname="Host", theme="dark", log_level="WARNING", auto_start_sync=True,
            library_path_initialized=True, windows_game_drive_letter="D", linux_install_path="library", lan_mode="server",
        )
        app._state.platform_adapter = Mock()
        return app

    def test_status_and_repair_only_open_missing_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app = self._app(tmp)
            adapter = app._state.platform_adapter
            adapter.firewall_status.return_value = {"backend": "windows", "active": True, "verifiable": True, "missing": ["28385/tcp", "1/udp"]}
            status = app._firewall_status()
            self.assertEqual(status["required"], ["28384/udp", "28385/tcp", "20209/udp"])
            self.assertEqual(status["missing"], ["28385/tcp"])
            adapter.firewall_open.return_value = ActionResult(ok=True, message="firewall_rules_added")
            result = app._firewall_repair()
            self.assertTrue(result["ok"])
            self.assertEqual([rule.spec for rule in adapter.firewall_open.call_args.args[0]], ["28385/tcp"])

            adapter.firewall_status.return_value = {"backend": "ufw", "active": True, "verifiable": False, "missing": []}
            app._firewall_repair()
            self.assertEqual(len(adapter.firewall_open.call_args.args[0]), 3)

            adapter.firewall_status.return_value = {"backend": "none", "active": False, "verifiable": True, "missing": []}
            self.assertEqual(app._firewall_repair()["message"], "firewall_not_active")

            app._state.platform_adapter = object()
            self.assertFalse(app._firewall_status()["supported"])
            self.assertEqual(app._firewall_repair()["message"], "firewall_unsupported")


class InstallerRuleTests(unittest.TestCase):
    def test_installers_open_and_remove_the_same_rules(self) -> None:
        iss = Path("packaging/windows/inno/lanlauncherng.iss").read_text(encoding="utf-8")
        install = Path("packaging/linux/install.sh").read_text(encoding="utf-8")
        uninstall = Path("packaging/linux/uninstall.sh").read_text(encoding="utf-8")
        for rule in INSTALLER_RULES:
            with self.subTest(rule=rule.spec):
                self.assertIn(
                    f'add rule name=""{rule.name}"" dir=in action=allow protocol={rule.protocol.upper()} localport={rule.port} profile=any',
                    iss,
                )
                uninstall_section = iss[iss.index("[UninstallRun]"):]
                self.assertIn(f'delete rule name=""{rule.name}""', uninstall_section)
                self.assertIn(f'"{rule.spec}"', install)
                self.assertIn(f'"{rule.spec}"', uninstall)


if __name__ == "__main__":
    unittest.main()
