"""Windows-specific platform adapter."""

from __future__ import annotations

import base64
import ctypes
import json
import os
import subprocess
from ctypes import wintypes
from pathlib import Path

from src.core.platform.base import ActionResult, StorageValidation
from src.core.platform.common.paths import normalize_user_path


class WindowsPlatformAdapter:
    def platform_name(self) -> str:
        return "windows"

    def normalize_path(self, raw_path: str) -> str:
        return str(normalize_user_path(raw_path))

    def validate_storage_path(self, raw_path: str) -> StorageValidation:
        normalized = normalize_user_path(raw_path)
        exists = normalized.exists()
        is_directory = normalized.is_dir()
        writable = False

        if exists and is_directory:
            try:
                test_file = normalized / ".llng_write_test"
                test_file.write_text("ok", encoding="utf-8")
                test_file.unlink(missing_ok=True)
                writable = True
            except OSError:
                writable = False

        ok = exists and is_directory and writable
        message = "ok" if ok else "path_invalid_or_not_writable"

        return StorageValidation(
            path=str(normalized),
            exists=exists,
            writable=writable,
            is_directory=is_directory,
            ok=ok,
            message=message,
        )

    def open_folder(self, raw_path: str) -> ActionResult:
        normalized = normalize_user_path(raw_path)
        if not normalized.exists():
            return ActionResult(ok=False, message="path_not_found")

        try:
            os.startfile(str(normalized))  # type: ignore[attr-defined]
            return ActionResult(ok=True, message="opened")
        except OSError as exc:
            return ActionResult(ok=False, message=str(exc))

    def firewall_status(self, rules: list) -> dict:
        """Report which rules exist; works without administrator rights."""
        names = ", ".join(f"'{rule.name}'" for rule in rules)
        script = (
            "$ErrorActionPreference = 'SilentlyContinue'\n"
            "$enabled = @(Get-NetFirewallProfile -PolicyStore ActiveStore | Where-Object { $_.Enabled -eq $true }).Count\n"
            f"$names = @({names})\n"
            "$found = @(Get-NetFirewallRule -DisplayName $names | Where-Object { "
            "[string]$_.Enabled -eq 'True' -and [string]$_.Direction -eq 'Inbound' -and [string]$_.Action -eq 'Allow' "
            "} | ForEach-Object { $_.DisplayName })\n"
            "[pscustomobject]@{ enabled = $enabled; found = $found } | ConvertTo-Json -Compress\n"
        )
        try:
            completed = subprocess.run(  # noqa: S603 - fixed PowerShell script, names built from integers
                _powershell_command(script),
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            payload = json.loads(completed.stdout.strip() or "{}")
        except (OSError, subprocess.TimeoutExpired, ValueError):
            return {"backend": "windows", "active": True, "verifiable": False, "missing": []}
        found = payload.get("found") if isinstance(payload, dict) else None
        # PowerShell 5.1 may serialize a one-element array as a plain string.
        found_names = {found} if isinstance(found, str) else set(found or [])
        return {
            "backend": "windows",
            "active": int(payload.get("enabled") or 0) > 0,
            "verifiable": True,
            "missing": [rule.spec for rule in rules if rule.name not in found_names],
        }

    def firewall_open(self, rules: list) -> ActionResult:
        """Create inbound rules after one UAC prompt; replaces rules of the same name."""
        lines = ["$ErrorActionPreference = 'Stop'"]
        for rule in rules:
            lines.append(f"Remove-NetFirewallRule -DisplayName '{rule.name}' -ErrorAction SilentlyContinue")
            lines.append(
                f"New-NetFirewallRule -DisplayName '{rule.name}' -Direction Inbound -Action Allow "
                f"-Protocol {rule.protocol.upper()} -LocalPort {int(rule.port)} -Profile Any | Out-Null"
            )
        inner = _encode_powershell("\n".join(lines))
        # Start-Process -Verb RunAs raises the UAC prompt; a declined prompt throws.
        outer = (
            "try { $process = Start-Process -FilePath 'powershell.exe' -Verb RunAs -Wait -PassThru "
            "-WindowStyle Hidden -ArgumentList '-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass',"
            f"'-EncodedCommand','{inner}'; exit $process.ExitCode }} catch {{ exit 1223 }}"
        )
        try:
            completed = subprocess.run(  # noqa: S603 - fixed PowerShell script
                _powershell_command(outer),
                capture_output=True,
                text=True,
                timeout=300,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return ActionResult(ok=False, message="firewall_repair_failed", detail=str(exc))
        if completed.returncode == 0:
            return ActionResult(ok=True, message="firewall_rules_added")
        if completed.returncode == 1223:
            return ActionResult(ok=False, message="firewall_repair_cancelled")
        return ActionResult(ok=False, message="firewall_repair_failed", detail=completed.stderr.strip()[-500:])

    def running_process_paths(self) -> list[str]:
        """Return the image paths of processes this user may query."""
        try:
            psapi = ctypes.WinDLL("psapi", use_last_error=True)  # type: ignore[attr-defined]
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
        except (AttributeError, OSError):
            return []
        return enumerate_process_images(psapi, kernel32)

    def launch_executable(
        self, executable_path: str, args: list[str] | None = None
    ) -> ActionResult:
        exe = Path(executable_path)
        if not exe.exists():
            return ActionResult(ok=False, message="executable_not_found")

        normalized_args = args or []
        is_cmd_script = exe.suffix.lower() in {".cmd", ".bat"}
        cmd = [str(exe), *normalized_args]
        popen_kwargs: dict = {}
        if is_cmd_script:
            # .cmd/.bat scripts need a dedicated console window to preserve interactive prompts.
            cmd = ["cmd.exe", "/c", str(exe), *normalized_args]
            popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
        else:
            popen_kwargs["stdout"] = subprocess.DEVNULL
            popen_kwargs["stderr"] = subprocess.DEVNULL
        try:
            subprocess.Popen(cmd, **popen_kwargs)  # noqa: S603
            return ActionResult(ok=True, message="launched")
        except OSError as exc:
            return ActionResult(ok=False, message=str(exc))

    def list_storage_locations(self) -> list[dict[str, str]]:
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        except OSError:
            return []

        drive_mask = kernel32.GetLogicalDrives()
        if drive_mask == 0:
            return []

        try:
            kernel32.GetVolumeInformationW.argtypes = [
                wintypes.LPCWSTR,
                wintypes.LPWSTR,
                wintypes.DWORD,
                ctypes.POINTER(wintypes.DWORD),
                ctypes.POINTER(wintypes.DWORD),
                ctypes.POINTER(wintypes.DWORD),
                wintypes.LPWSTR,
                wintypes.DWORD,
            ]
            kernel32.GetVolumeInformationW.restype = wintypes.BOOL
        except AttributeError:
            # Test doubles may expose plain Python callables without ctypes metadata.
            pass

        locations: list[dict[str, str]] = []
        for index in range(26):
            if not (drive_mask & (1 << index)):
                continue

            letter = chr(ord("A") + index)
            root = f"{letter}:\\"

            # Querying labels via WinAPI keeps behavior stable even when paths are not mounted in explorer.
            volume_name = ctypes.create_unicode_buffer(261)
            filesystem_name = ctypes.create_unicode_buffer(261)
            serial_number = wintypes.DWORD(0)
            max_component_length = wintypes.DWORD(0)
            filesystem_flags = wintypes.DWORD(0)
            has_label = bool(
                kernel32.GetVolumeInformationW(
                    root,
                    volume_name,
                    len(volume_name),
                    ctypes.byref(serial_number),
                    ctypes.byref(max_component_length),
                    ctypes.byref(filesystem_flags),
                    filesystem_name,
                    len(filesystem_name),
                )
            )
            label = volume_name.value.strip() if has_label else ""
            display = f"{letter}: ({label})" if label else f"{letter}:"
            locations.append(
                {
                    "id": letter,
                    "path": root,
                    "label": label,
                    "display": display,
                }
            )
        return locations

    def configure_sync_network_mode(
        self,
        script_path: str,
        sync_binary_path: str,
        mode: str,
    ) -> ActionResult:
        script = Path(script_path)
        if not script.exists():
            return ActionResult(ok=False, message="firewall_script_not_found")

        # LAN mode rules target the configured sync executable; internet mode only removes rules.
        if mode == "lan":
            binary = Path(sync_binary_path)
            if not binary.exists():
                return ActionResult(ok=False, message="sync_binary_not_found")

        command = [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            "-Mode",
            mode,
            "-ProgramPath",
            str(Path(sync_binary_path)),
        ]
        try:
            completed = subprocess.run(
                command, capture_output=True, text=True, check=False
            )  # noqa: S603
        except OSError as exc:
            return ActionResult(
                ok=False, message="firewall_apply_failed", detail=str(exc)
            )

        detail = "\n".join(
            [
                line
                for line in [completed.stdout.strip(), completed.stderr.strip()]
                if line
            ]
        ).strip()
        if completed.returncode != 0:
            return ActionResult(
                ok=False, message="firewall_apply_failed", detail=detail
            )
        return ActionResult(ok=True, message="network_mode_applied", detail=detail)

    def set_local_network_private(self, script_path: str) -> ActionResult:
        script = Path(script_path)
        if not script.exists():
            return ActionResult(ok=False, message="network_profile_script_not_found")

        command = [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
        ]
        try:
            completed = subprocess.run(
                command, capture_output=True, text=True, check=False
            )  # noqa: S603
        except OSError as exc:
            return ActionResult(
                ok=False, message="network_profile_apply_failed", detail=str(exc)
            )

        detail = "\n".join(
            [
                line
                for line in [completed.stdout.strip(), completed.stderr.strip()]
                if line
            ]
        ).strip()
        if completed.returncode != 0:
            if "admin_prompt_cancelled" in detail.lower():
                return ActionResult(
                    ok=False, message="admin_prompt_cancelled", detail=detail
                )
            if "admin_required" in detail.lower():
                return ActionResult(ok=False, message="admin_required", detail=detail)
            return ActionResult(
                ok=False, message="network_profile_apply_failed", detail=detail
            )
        return ActionResult(ok=True, message="network_profile_applied", detail=detail)

    def install_common_wine_dependencies(
        self,
        packages: list[str],
        *,
        winetricks_path: str = "",
        cache_path: str = "",
    ) -> ActionResult:
        _ = packages
        _ = winetricks_path
        _ = cache_path
        return ActionResult(ok=False, message="not_supported_on_platform")

    def install_common_wine_dependencies_for_prefix(
        self,
        prefix_path: str,
        packages: list[str],
        *,
        winetricks_path: str = "",
        cache_path: str = "",
    ) -> ActionResult:
        _ = prefix_path
        _ = packages
        _ = winetricks_path
        _ = cache_path
        return ActionResult(ok=False, message="not_supported_on_platform")

    def open_wine_prefix_uninstaller(self, prefix_path: str) -> ActionResult:
        _ = prefix_path
        return ActionResult(ok=False, message="not_supported_on_platform")


_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def enumerate_process_images(psapi, kernel32, *, max_processes: int = 65536) -> list[str]:
    """List process image paths via EnumProcesses/QueryFullProcessImageNameW.

    Protected or other-user processes cannot be opened and are skipped. The PID
    buffer grows until EnumProcesses no longer fills it completely.
    """
    psapi.EnumProcesses.argtypes = [ctypes.POINTER(wintypes.DWORD), wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    psapi.EnumProcesses.restype = wintypes.BOOL
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    capacity = 1024
    while True:
        pids = (wintypes.DWORD * capacity)()
        needed = wintypes.DWORD(0)
        if not psapi.EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(needed)):
            return []
        count = needed.value // ctypes.sizeof(wintypes.DWORD)
        if count < capacity or capacity >= max_processes:
            break
        capacity *= 2
    own_pid = os.getpid()
    paths: list[str] = []
    for pid in list(pids)[:count]:
        if not pid or pid == own_pid:
            continue
        handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            continue
        try:
            size = wintypes.DWORD(32768)
            buffer = ctypes.create_unicode_buffer(size.value)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                paths.append(buffer.value)
        finally:
            kernel32.CloseHandle(handle)
    return paths


def _encode_powershell(script: str) -> str:
    return base64.b64encode(script.encode("utf-16-le")).decode("ascii")


def _powershell_command(script: str) -> list[str]:
    return [
        "powershell.exe",
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-EncodedCommand",
        _encode_powershell(script),
    ]
