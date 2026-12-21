"""Regression tests for Windows updater wrapper edge cases."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path


class WindowsUpdaterWrapperTests(unittest.TestCase):
    def setUp(self) -> None:
        self.script_path = (
            Path.cwd() / "scripts" / "wrappers" / "windows" / "llng-updater.ps1"
        )

    def test_wrapper_uses_parent_exit_handoff(self) -> None:
        script = self.script_path.read_text(encoding="utf-8")
        self.assertIn("ParentProcessId", script)
        self.assertIn("Wait-ForParentExit", script)

    def test_wrapper_strips_nested_update_state_from_preserved_data(self) -> None:
        script = self.script_path.read_text(encoding="utf-8")
        self.assertIn("Remove-StaleUpdaterStateFromBackup", script)
        self.assertIn('Join-Path $backupCurrentPath "data\\update"', script)
        self.assertIn('Join-Path $toPath "update"', script)
        self.assertNotIn("Refresh-DefaultExtraSyncItemsConfig", script)
        self.assertNotIn("Restore-DefaultExtraSyncItemsConfig", script)

    def _functions(self, *names: str) -> str:
        script = self.script_path.read_text(encoding="utf-8-sig")
        parts = []
        for name in names:
            start = script.index(f"function {name}")
            parts.append(script[start:script.index("\n}\n", start) + 3])
        return "\n".join(parts)

    def test_an_update_refreshes_the_firewall_rules_like_the_setup(self) -> None:
        # LLNG-410: updates never touched the firewall, so old installs stayed without rules.
        script = Path("scripts/wrappers/windows/llng-updater.ps1").read_text(encoding="utf-8-sig")
        body = script.split("function Repair-FirewallRules", 1)[1].split("\nfunction ", 1)[0]
        self.assertIn("if (-not (Test-IsAdministrator)) {\n        return", body.replace("\r\n", "\n"))
        for protocol, port in (("UDP", 28384), ("TCP", 28385), ("UDP", 4433), ("UDP", 28386)):
            self.assertIn(f'@("{protocol}", {port})', body)
        self.assertIn('"name=$name" dir=in action=allow', body)
        self.assertIn("delete rule name=all dir=in", body, "the block rule Windows may keep for the launcher program")
        self.assertIn("} catch {", body, "never a reason for the update to fail")
        self.assertIn("Repair-FirewallRules $resolvedTargetPath", script.split("function Repair-FirewallRules", 1)[1])
        setup = Path("packaging/windows/inno/lanlauncherng.iss").read_text(encoding="utf-8-sig")
        for exe in ("python.exe", "pythonw.exe"):
            self.assertIn(f'delete rule name=all dir=in program=""{{app}}\\vendor\\bin\\windows-amd64\\python\\{exe}""', setup)

    def test_elevation_names_llng_updater_and_reports_steps(self) -> None:
        # LLNG-499: the administrator prompt names the staged "LLNG Updater" program, not
        # PowerShell, and the update window gets its steps as LLNG-STEP lines.
        script = self.script_path.read_text(encoding="utf-8-sig")
        self.assertIn("$env:LLNG_UPDATER_EXE", script)
        self.assertIn("--elevated-run --log", script)
        self.assertIn("-Verb RunAs -PassThru", script)
        for key in ("start", "verify", "elevate", "elevated", "stage", "swap", "health", "rollback", "done"):
            self.assertIn(f'Write-Step "{key}"', script)
        for lang in ("en", "de"):
            catalog = json.loads(
                (Path.cwd() / "src" / "frontend" / "app" / "locales" / lang / "ui.json").read_text(encoding="utf-8-sig")
            )
            for key in ("start", "verify", "elevate", "elevated", "stage", "swap", "health", "rollback", "done"):
                self.assertTrue(catalog.get(f"window.update_step_{key}"), (lang, key))

    def test_elevation_does_not_depend_on_a_folder_next_to_the_install_root(self) -> None:
        # LLNG-402: with UAC the unelevated updater died before the prompt, because it
        # created its journal folder under "Program Files"; and a swapped-in data
        # folder lost the write access the installer had granted.
        script = self.script_path.read_text(encoding="utf-8-sig")
        start = script.index('Write-Output "[updater] requesting elevation')
        branch = script[start:script.index("} else {", start)]
        self.assertNotIn("New-Item", branch)
        self.assertNotIn("Write-Journal ", branch)
        self.assertIn('Write-UnelevatedJournal "elevate" "failed" "elevation_denied"', branch)
        self.assertNotIn("-ArgumentList $args", script)
        self.assertIn("Restore-LauncherWriteAccess $resolvedTargetPath", script)
        self.assertIn('/grant "*S-1-5-32-545:(OI)(CI)M"', script)
        self.assertIn("Remove-Item -LiteralPath $externalSessionRoot -Recurse", script)

    def test_updater_moves_old_shortcuts_and_runs_quietly_in_the_update_window(self) -> None:
        script = self.script_path.read_text(encoding="utf-8-sig")
        # Shortcuts that still start run.bat get the native window (ADR-0006) as target.
        self.assertIn("function Update-LauncherShortcuts", script)
        self.assertIn('-ieq "run.bat"', script)
        self.assertLess(
            script.index("Update-LauncherShortcuts $resolvedTargetPath"),
            script.index("Repair-FirewallRules $resolvedTargetPath"),
        )
        # The elevated child opens no console window, and no waits for a closing window
        # happen when the update window shows the progress (LLNG-418).
        self.assertIn("-Verb RunAs -Wait -PassThru -WindowStyle Hidden", script)
        self.assertIn("$env:LLNG_UPDATE_WINDOW", script)

    @unittest.skipUnless(shutil.which("pwsh") or shutil.which("powershell"), "PowerShell is needed")
    def test_elevated_argument_line_keeps_paths_with_spaces_and_drops_empty_values(self) -> None:
        # Start-Process neither quotes array elements nor accepts empty ones.
        shell = shutil.which("pwsh") or shutil.which("powershell")
        program = self._functions("ConvertTo-QuotedArgument", "Get-ElevatedArgumentLine") + r'''
$scriptPath = 'C:\Users\Max Power\AppData\Local\Temp\llng-updater-runtime\1\llng-updater.ps1'
$ManifestPath = 'D:\LAN Games\ng_provider\update\update-manifest.json'
$CurrentVersion = '0.7.975'; $TargetVersion = '0.7.976'; $SessionId = '42'
$PayloadPath = 'D:\LAN Games\ng_provider\update\u.zip'; $PayloadSha256 = 'abc'
$InstallMode = 'directory_swap'; $InstallTargetPath = 'C:\Program Files\LANLauncherNG\'
$PreservePathsCsv = 'data,.venv-runtime-lin'; $HealthCheckType = 'none'; $HealthCheckPath = ''
$RepoRoot = 'C:\Program Files\LANLauncherNG'; $ParentProcessId = 4711
Get-ElevatedArgumentLine
ConvertTo-QuotedArgument 'say "hi"\'
'''
        result = subprocess.run([shell, "-NoProfile", "-Command", program], capture_output=True, text=True, timeout=60,
                                check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        line, quoted = result.stdout.strip().splitlines()
        self.assertIn('-File "C:\\Users\\Max Power\\AppData\\Local\\Temp\\llng-updater-runtime\\1\\llng-updater.ps1"', line)
        self.assertIn('-InstallTargetPath "C:\\Program Files\\LANLauncherNG\\\\"', line, "a trailing backslash must not eat the quote")
        self.assertIn('-RepoRoot "C:\\Program Files\\LANLauncherNG"', line)
        self.assertIn("-PreservePathsCsv data,.venv-runtime-lin", line)
        self.assertIn("-ParentProcessId 4711", line)
        self.assertNotIn("-HealthCheckPath", line)
        self.assertTrue(line.endswith("-ElevatedChild"))
        self.assertEqual(quoted, '"say \\"hi\\"\\\\"')

    @unittest.skipUnless(os.name == "nt", "Windows wrapper test requires Windows")
    @unittest.skipIf(
        os.environ.get("LLNG_TEST_WINE") == "1",
        "Wine does not provide the Windows PowerShell host used by this integration test",
    )
    def test_directory_swap_waits_for_parent_and_promotes_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "app"
            payload_dir = root / "payload-content" / "lanlauncherng-new"
            payload_zip = root / "payload.zip"
            manifest = root / "update-manifest.json"
            external_wrapper = root / "runtime-helper" / "llng-updater.ps1"
            external_wrapper.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self.script_path, external_wrapper)

            (target / "data").mkdir(parents=True, exist_ok=True)
            (target / "config").mkdir(parents=True, exist_ok=True)
            (target / "data" / "persist.txt").write_text("keep-me", encoding="utf-8")
            (target / "old.txt").write_text("old-build", encoding="utf-8")
            hold_script = target / "hold.ps1"
            hold_script.write_text("Start-Sleep -Seconds 2\n", encoding="utf-8")

            payload_dir.mkdir(parents=True, exist_ok=True)
            (payload_dir / "new.txt").write_text("new-build", encoding="utf-8")
            (payload_dir / "health.txt").write_text("ok", encoding="utf-8")

            with zipfile.ZipFile(
                payload_zip, "w", compression=zipfile.ZIP_DEFLATED
            ) as archive:
                for path in payload_dir.rglob("*"):
                    if path.is_file():
                        archive.write(path, path.relative_to(payload_dir.parent))

            checksum = hashlib.sha256(payload_zip.read_bytes()).hexdigest()
            manifest.write_text("{}", encoding="utf-8")

            hold_proc = subprocess.Popen(  # noqa: S603
                [
                    "powershell",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(hold_script),
                ],
                cwd=str(target),
            )
            try:
                command = [
                    "powershell",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(external_wrapper),
                    "-ManifestPath",
                    str(manifest),
                    "-CurrentVersion",
                    "0.4.3",
                    "-TargetVersion",
                    "0.4.4",
                    "-SessionId",
                    "sess-self-hosted",
                    "-PayloadPath",
                    str(payload_zip),
                    "-PayloadSha256",
                    checksum,
                    "-InstallMode",
                    "directory_swap",
                    "-InstallTargetPath",
                    str(target),
                    "-PreservePathsCsv",
                    "data",
                    "-HealthCheckType",
                    "file_exists",
                    "-HealthCheckPath",
                    "health.txt",
                    "-RepoRoot",
                    str(target),
                    "-ParentProcessId",
                    str(hold_proc.pid),
                ]
                result = subprocess.run(  # noqa: S603
                    command,
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
            finally:
                hold_proc.wait(timeout=10)

            if result.returncode != 0:
                self.fail(
                    "Windows updater wrapper failed unexpectedly:\n"
                    f"stdout:\n{result.stdout}\n"
                    f"stderr:\n{result.stderr}"
                )

            self.assertIn("waiting for parent process", result.stdout)
            self.assertIn("update completed successfully", result.stdout)
            self.assertIn("this window will close in 10 seconds", result.stdout)
            self.assertTrue((target / "new.txt").is_file())
            self.assertTrue((target / "health.txt").is_file())
            self.assertEqual(
                (target / "data" / "persist.txt").read_text(encoding="utf-8"),
                "keep-me",
            )

            journal_path = target / "data" / "update" / "session-sess-self-hosted.json"
            self.assertTrue(journal_path.is_file())
            journal = json.loads(journal_path.read_text(encoding="utf-8-sig"))
            self.assertEqual(journal["phase"], "apply")
            self.assertEqual(journal["status"], "ok")

            backup_current = (
                target / "data" / "update" / "backup" / "sess-self-hosted" / "current"
            )
            self.assertTrue(backup_current.is_dir())
            self.assertTrue((backup_current / "old.txt").is_file())


if __name__ == "__main__":
    unittest.main()
