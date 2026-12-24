"""Tests for firewall rule checks, repair and installer rules (LLNG-355)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.core.platform.base import ActionResult
from src.core.platform.common.firewall import INSTALLER_RULES, FirewallRule, required_rules
from src.core.platform.linux.adapter import LinuxPlatformAdapter
from src.core.platform.windows.adapter import WindowsPlatformAdapter


class RequiredRulesTests(unittest.TestCase):
    def test_rules_follow_role_party_flag_and_share_port(self) -> None:
        specs = lambda rules: [rule.spec for rule in rules]  # noqa: E731
        self.assertEqual(specs(required_rules("server", party_enabled=True, share_port=4433)), ["28384/udp", "28385/tcp", "4433/udp"])
        self.assertEqual(specs(required_rules("server", party_enabled=True, share_port=0, beamer=True)),
                         ["28384/udp", "28385/tcp", "28387/tcp"])
        self.assertEqual(specs(required_rules("client", party_enabled=True, share_port=0, beamer=True)),
                         ["28386/udp", "28385/tcp"])
        self.assertEqual(specs(required_rules("server", party_enabled=False, share_port=31000)), ["28384/udp", "31000/udp"])
        # A party client listens on the party port: hosted minigames (ADR-0005), connection test (LLNG-410).
        self.assertEqual(specs(required_rules("client", party_enabled=True, share_port=0)), ["28386/udp", "28385/tcp"])
        self.assertEqual(specs(required_rules("client", party_enabled=True, share_port=0, host_games=True)),
                         ["28386/udp", "28385/tcp"])
        self.assertEqual(specs(required_rules("client", party_enabled=False, share_port=0, host_games=True)), ["28386/udp"])
        self.assertEqual(FirewallRule("udp", 4433).name, "LANLauncherNG UDP 4433")


class WindowsFirewallTests(unittest.TestCase):
    RULES = [FirewallRule("udp", 28384), FirewallRule("tcp", 28385)]
    VALUES = [
        "v2.30|Action=Allow|Active=TRUE|Dir=In|Protocol=17|LPort=28384|Name=LANLauncherNG UDP 28384|",
        "v2.30|Action=Allow|Active=FALSE|Dir=In|Protocol=6|LPort=28385|Name=LANLauncherNG TCP 28385|",
        "v2.30|Action=Block|Active=TRUE|Dir=In|Name=Other|",
    ]

    def test_registry_rules_are_parsed_without_any_process(self) -> None:
        from src.core.platform.windows.adapter import parse_firewall_rule_values

        self.assertEqual(parse_firewall_rule_values(self.VALUES + [None, "garbage"]), {"LANLauncherNG UDP 28384"})
        adapter = WindowsPlatformAdapter()
        with patch("src.core.platform.windows.adapter._read_firewall_registry", return_value=(True, self.VALUES)), patch(
            "src.core.platform.windows.adapter.subprocess.run"
        ) as run:
            status = adapter.firewall_status(self.RULES)
        run.assert_not_called()
        # The disabled TCP rule counts as missing.
        self.assertEqual((status["active"], status["verifiable"], status["missing"]), (True, True, ["28385/tcp"]))
        with patch("src.core.platform.windows.adapter._read_firewall_registry", return_value=(False, [])):
            self.assertFalse(adapter.firewall_status(self.RULES)["active"])

    def test_a_block_rule_for_the_launcher_program_makes_every_rule_missing(self) -> None:
        from src.core.platform.windows.adapter import program_is_blocked

        program = r"C:\Program Files\LANLauncherNG\vendor\bin\windows-amd64\python\python.exe"
        block = f"v2.30|Action=Block|Active=TRUE|Dir=In|App={program.upper()}|Name=python|"
        self.assertTrue(program_is_blocked([block], [program]))
        for other in (block.replace("Block", "Allow"), block.replace("TRUE", "FALSE"), block.replace("Dir=In", "Dir=Out"),
                      block.replace("PYTHON.EXE", "OTHER.EXE"), None):
            self.assertFalse(program_is_blocked([other], [program]), other)
        allowed = [value.replace("Active=FALSE", "Active=TRUE") for value in self.VALUES]
        adapter = WindowsPlatformAdapter()
        with patch("src.core.platform.windows.adapter._read_firewall_registry", return_value=(True, allowed + [block])), patch(
            "src.core.platform.windows.adapter._launcher_programs", return_value=[program]
        ):
            status = adapter.firewall_status(self.RULES)
        self.assertEqual((status["blocked"], status["missing"]), (True, ["28384/udp", "28385/tcp"]))
        with patch("src.core.platform.windows.adapter._read_firewall_registry", return_value=(True, allowed)):
            self.assertEqual(adapter.firewall_status(self.RULES)["missing"], [])

    def test_netsh_fallback_uses_exit_codes(self) -> None:
        adapter = WindowsPlatformAdapter()
        with patch("src.core.platform.windows.adapter._read_firewall_registry", side_effect=OSError("denied")), patch(
            "src.core.platform.windows.adapter.subprocess.run",
            side_effect=[SimpleNamespace(returncode=0), SimpleNamespace(returncode=1)],
        ) as run:
            status = adapter.firewall_status(self.RULES)
        self.assertEqual(status["missing"], ["28385/tcp"])
        self.assertEqual(run.call_args_list[0].args[0], ["netsh", "advfirewall", "firewall", "show", "rule", "name=LANLauncherNG UDP 28384"])
        self.assertNotIn("powershell", " ".join(map(str, run.call_args_list)).lower())

    def test_open_runs_the_helper_elevated_and_maps_results(self) -> None:
        adapter = WindowsPlatformAdapter()
        cancelled = OSError("cancelled")
        cancelled.winerror = 1223
        for outcome, message in ((0, "firewall_rules_added"), (1, "firewall_repair_failed"), (cancelled, "firewall_repair_cancelled")):
            kwargs = {"side_effect": outcome} if isinstance(outcome, Exception) else {"return_value": outcome}
            with self.subTest(outcome=outcome), patch("src.core.platform.windows.adapter._shell_execute_elevated", **kwargs) as elevated:
                self.assertEqual(adapter.firewall_open(self.RULES).message, message)
        executable, parameters, directory = elevated.call_args.args
        self.assertEqual(parameters, "-m src.core.platform.windows.firewall_helper add udp:28384 tcp:28385")
        self.assertTrue(Path(directory, "src", "core", "platform").is_dir())
        self.assertIn("python", Path(executable).name.lower())


class WindowsFirewallHelperTests(unittest.TestCase):
    def test_helper_validates_specs_and_calls_netsh_like_the_installer(self) -> None:
        from src.core.platform.windows import firewall_helper

        for bad in ([], ["remove", "udp:1"], ["add", "udp:0"], ["add", "icmp:5"], ["add", "udp:1;calc"]):
            with self.subTest(argv=bad):
                self.assertEqual(firewall_helper.main(bad), 2)
        with patch("src.core.platform.windows.firewall_helper.subprocess.run", return_value=SimpleNamespace(returncode=0)) as run:
            self.assertEqual(firewall_helper.main(["add", "udp:4433"]), 0)
        # First the block rule Windows may have kept for the launcher's own program goes (LLNG-410).
        cleared = [call.args[0] for call in run.call_args_list[:2]]
        self.assertEqual([call[:7] for call in cleared], [["netsh", "advfirewall", "firewall", "delete", "rule", "name=all", "dir=in"]] * 2)
        self.assertEqual([call[7].rsplit("python", 1)[1] for call in cleared], [".exe", "w.exe"])
        # Then the sync programs are allowed by program rule, block rules first (LLNG-412).
        trusted = [call.args[0] for call in run.call_args_list[2:6]]
        self.assertEqual([call[3] for call in trusted], ["delete", "add", "delete", "add"])
        self.assertEqual([call[-1] if call[3] == "delete" else call[5] for call in trusted],
                         [trusted[0][-1], "name=LANLauncherNG Share", trusted[2][-1], "name=LANLauncherNG Resilio Sync"])
        for delete, add, file_name in ((trusted[0], trusted[1], "llng-share.exe"), (trusted[2], trusted[3], "btsync.exe")):
            self.assertEqual(delete[4:7], ["rule", "name=all", "dir=in"])
            self.assertTrue(delete[7].startswith("program=") and delete[7].endswith(file_name), delete)
            self.assertEqual(add[6:], ["dir=in", "action=allow", delete[7], "profile=any"])
        self.assertEqual(
            [call.args[0] for call in run.call_args_list[6:]],
            [
                ["netsh", "advfirewall", "firewall", "delete", "rule", "name=LANLauncherNG UDP 4433"],
                ["netsh", "advfirewall", "firewall", "add", "rule", "name=LANLauncherNG UDP 4433", "dir=in",
                 "action=allow", "protocol=UDP", "localport=4433", "profile=any"],
            ],
        )
        with patch("src.core.platform.windows.firewall_helper.subprocess.run", return_value=SimpleNamespace(returncode=1)):
            self.assertEqual(firewall_helper.main(["add", "tcp:28385"]), 1)
        # Without a port only the program rules are refreshed.
        with patch("src.core.platform.windows.firewall_helper.subprocess.run", return_value=SimpleNamespace(returncode=0)) as run:
            self.assertEqual(firewall_helper.main(["add"]), 0)
        self.assertEqual(len(run.call_args_list), 6)

    def test_sync_programs_without_an_allow_rule_are_reported(self) -> None:
        # LLNG-412: Windows asks "allow access?" for a program no inbound allow rule names.
        from src.core.platform.windows.adapter import untrusted_programs

        folder = "C:\\Program Files\\LANLauncherNG\\vendor\\bin\\windows-amd64\\"
        programs = [folder + "llng-share.exe", folder + "btsync.exe"]
        allow = "v2.30|Action=Allow|Active=TRUE|Dir=In|App={}|Name=x|"
        self.assertEqual(untrusted_programs([], programs), ["llng-share.exe", "btsync.exe"])
        self.assertEqual(untrusted_programs([allow.format(programs[0].upper())], programs), ["btsync.exe"])
        both = [allow.format(program) for program in programs]
        self.assertEqual(untrusted_programs(both, programs), [])
        for broken in (both[1].replace("TRUE", "FALSE"), both[1].replace("Dir=In", "Dir=Out"), None):
            self.assertEqual(untrusted_programs([both[0], broken], programs), ["btsync.exe"], broken)
        # A block rule wins over an allow rule for the same program.
        self.assertEqual(untrusted_programs(both + [both[1].replace("Allow", "Block")], programs), ["btsync.exe"])
        adapter = WindowsPlatformAdapter()
        with patch("src.core.platform.windows.adapter._read_firewall_registry", return_value=(True, [both[0]])), patch(
            "src.core.platform.windows.adapter._trusted_programs", return_value=programs
        ):
            self.assertEqual(adapter.firewall_status([FirewallRule("udp", 28384)])["programs"], ["btsync.exe"])


class WindowsInstallerProgramRuleTests(unittest.TestCase):
    def test_installer_replaces_and_removes_the_ouisync_program_rule(self) -> None:
        script = Path("packaging/windows/inno/lanlauncherng.iss").read_text(encoding="utf-8-sig")
        run, uninstall = script.split("\n[Run]")[1].split("\n[UninstallRun]")
        program = 'program=""{app}\\vendor\\bin\\windows-amd64\\llng-share.exe""'
        delete = f"delete rule name=all dir=in {program}"
        add = f'add rule name=""LANLauncherNG Share"" dir=in action=allow {program} profile=any'
        # Deleting first drops an earlier block rule, which would win over the new one.
        self.assertLess(run.index(delete), run.index(add))
        self.assertIn(delete, uninstall)

    def test_setup_updater_and_repair_trust_the_same_sync_programs(self) -> None:
        # LLNG-412: btsync.exe (Resilio Sync) is trusted in advance like Ouisync.
        from src.core.platform.common.firewall import TRUSTED_PROGRAMS

        self.assertEqual(TRUSTED_PROGRAMS, (("LANLauncherNG Share", "llng-share.exe"), ("LANLauncherNG Resilio Sync", "btsync.exe")))
        script = Path("packaging/windows/inno/lanlauncherng.iss").read_text(encoding="utf-8-sig")
        run, uninstall = script.split("\n[Run]")[1].split("\n[UninstallRun]")
        updater = Path("scripts/wrappers/windows/llng-updater.ps1").read_text(encoding="utf-8-sig")
        body = updater.split("function Repair-FirewallRules", 1)[1].split("\nfunction ", 1)[0]
        for name, file_name in TRUSTED_PROGRAMS:
            program = f'program=""{{app}}\\vendor\\bin\\windows-amd64\\{file_name}""'
            delete = f"delete rule name=all dir=in {program}"
            add = f'add rule name=""{name}"" dir=in action=allow {program} profile=any'
            self.assertLess(run.index(delete), run.index(add), file_name)
            self.assertIn(delete, uninstall)
            self.assertIn(f'@("{name}", "{file_name}")', body)
        self.assertIn('Join-Path $targetPath "vendor\\bin\\windows-amd64\\$($trusted[1])"', body)
        self.assertLess(body.index('delete rule name=all dir=in "program=$program" | Out-Null\n            & $netsh advfirewall firewall add rule "name=$($trusted[0])"'.replace("\n", "\r\n" if "\r\n" in body else "\n")), len(body))
        self.assertIn('add rule "name=$($trusted[0])" dir=in action=allow "program=$program" profile=any', body)


class LinuxFirewallTests(unittest.TestCase):
    RULES = [FirewallRule("udp", 4433), FirewallRule("udp", 28386)]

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
                    return SimpleNamespace(stdout="4433/udp 8080/tcp\n", returncode=0)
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
                "/usr/bin/firewall-cmd --permanent --add-port=4433/udp && "
                "/usr/bin/firewall-cmd --permanent --add-port=28386/udp && /usr/bin/firewall-cmd --reload",
            )

    def test_ufw_is_unverifiable_without_root_and_parsed_as_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            adapter = self._adapter(tmp, ufw_enabled=True)
            which = lambda name: {"ufw": "/usr/sbin/ufw", "pkexec": "/usr/bin/pkexec"}.get(name)  # noqa: E731
            status_output = "Status: active\n\nTo Action From\n4433/udp ALLOW Anywhere\n4433/udp (v6) ALLOW Anywhere (v6)\n"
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
                "/usr/sbin/ufw allow 4433/udp comment LANLauncherNG && /usr/sbin/ufw allow 28386/udp comment LANLauncherNG",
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
            self.assertEqual(status["required"], ["28384/udp", "28385/tcp", "4433/udp"])
            self.assertEqual(status["missing"], ["28385/tcp"])
            adapter.firewall_open.return_value = ActionResult(ok=True, message="firewall_rules_added")
            result = app._firewall_repair()
            self.assertTrue(result["ok"])
            self.assertEqual([rule.spec for rule in adapter.firewall_open.call_args.args[0]], ["28385/tcp"])

            # Windows: a sync program without an allow rule is repaired also when no port is missing.
            adapter.firewall_status.return_value = {"backend": "windows", "active": True, "verifiable": True, "missing": [],
                                                    "programs": ["btsync.exe"]}
            self.assertEqual(app._firewall_status()["programs"], ["btsync.exe"])
            adapter.firewall_open.reset_mock()
            app._firewall_repair()
            self.assertEqual(adapter.firewall_open.call_args.args[0], [])
            adapter.firewall_status.return_value = {"backend": "windows", "active": True, "verifiable": True, "missing": []}
            adapter.firewall_open.reset_mock()
            self.assertEqual(app._firewall_repair()["message"], "firewall_rules_present")
            adapter.firewall_open.assert_not_called()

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
