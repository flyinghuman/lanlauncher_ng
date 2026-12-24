"""Windows-specific platform adapter."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path

from src.core.platform.base import ActionResult, StorageValidation
from src.core.platform.common.netinfo import route_info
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

    def ensure_library_folder(self, raw_path: str) -> ActionResult:
        """Create the game library folder as the current user (LLNG-476)."""
        folder = normalize_user_path(raw_path)
        try:
            if folder.anchor and not Path(folder.anchor).exists():
                return ActionResult(ok=False, message="library_drive_missing")
            folder.mkdir(parents=True, exist_ok=True)
        except PermissionError:
            return ActionResult(ok=False, message="library_folder_denied")
        except OSError as exc:
            return ActionResult(ok=False, message="path_invalid_or_not_writable", detail=str(exc))
        if not self.validate_storage_path(str(folder)).writable:
            return ActionResult(ok=False, message="library_folder_denied")
        return ActionResult(ok=True, message="ok")

    def create_library_folder_elevated(self, drive: str) -> ActionResult:
        """Create ``<drive>:\\LAN`` after one UAC prompt and let users write there."""
        if len(drive) != 1 or not drive.isascii() or not drive.isalpha():
            return ActionResult(ok=False, message="library_drive_missing")
        executable = Path(sys.executable)
        windowless = executable.with_name("pythonw.exe")
        if windowless.is_file():
            executable = windowless
        try:
            code = _shell_execute_elevated(
                str(executable),
                f"-m src.core.platform.windows.library_folder_helper {drive.upper()}",
                str(_PROJECT_ROOT),
            )
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1223:
                return ActionResult(ok=False, message="library_folder_cancelled")
            return ActionResult(ok=False, message="library_folder_failed", detail=str(exc))
        if code != 0:
            return ActionResult(ok=False, message="library_folder_failed", detail=f"exit={code}")
        return ActionResult(ok=True, message="library_folder_created")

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
        """Report which rules exist; reads the firewall's registry data, no admin needed.

        Antivirus heuristics flag hidden PowerShell with encoded commands, so
        this uses the registry and, as a fallback, plain ``netsh`` queries.
        """
        try:
            enabled, values = _read_firewall_registry()
        except OSError:
            return self._firewall_status_via_netsh(rules)
        found = parse_firewall_rule_values(values)
        # A block rule for the launcher's own program wins over every port rule: Windows
        # keeps one when its "allow access?" question was cancelled once (LLNG-410). Then
        # all rules count as missing, and the repair removes the block.
        blocked = program_is_blocked(values, _launcher_programs())
        return {
            "backend": "windows",
            "active": enabled,
            "verifiable": True,
            "blocked": blocked,
            "missing": [rule.spec for rule in rules if blocked or rule.name not in found],
            # Sync programs Windows would still ask about (LLNG-412).
            "programs": untrusted_programs(values, _trusted_programs()),
        }

    def _firewall_status_via_netsh(self, rules: list) -> dict:
        missing = []
        for rule in rules:
            try:
                completed = subprocess.run(  # noqa: S603 - system tool, name built from integers
                    ["netsh", "advfirewall", "firewall", "show", "rule", f"name={rule.name}"],
                    capture_output=True,
                    text=True,
                    timeout=15,
                    check=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except (OSError, subprocess.TimeoutExpired):
                return {"backend": "windows", "active": True, "verifiable": False, "missing": []}
            # netsh exits with 1 when no rule matches; its text output is localized.
            if completed.returncode != 0:
                missing.append(rule.spec)
        return {"backend": "windows", "active": True, "verifiable": True, "missing": missing}

    def firewall_open(self, rules: list) -> ActionResult:
        """Create inbound rules with netsh after one UAC prompt (LLNG helper process)."""
        specs = " ".join(f"{rule.protocol}:{int(rule.port)}" for rule in rules)
        executable = Path(sys.executable)
        windowless = executable.with_name("pythonw.exe")
        if windowless.is_file():
            executable = windowless
        try:
            code = _shell_execute_elevated(
                str(executable),
                f"-m src.core.platform.windows.firewall_helper add {specs}",
                str(_PROJECT_ROOT),
            )
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1223:
                return ActionResult(ok=False, message="firewall_repair_cancelled")
            return ActionResult(ok=False, message="firewall_repair_failed", detail=str(exc))
        if code == 0:
            return ActionResult(ok=True, message="firewall_rules_added")
        return ActionResult(ok=False, message="firewall_repair_failed", detail=f"exit={code}")

    def route_info(self, target: str) -> dict:
        return route_info(target, 73)  # IP_MTU in ws2ipdef.h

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
        provider: str = "resilio",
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
            "-Provider",
            provider,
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


_STILL_ACTIVE = 259


_SYNCHRONIZE = 0x00100000
_INFINITE = 0xFFFFFFFF


def session_ending() -> bool:
    """True while Windows logs off or shuts down (SM_SHUTTINGDOWN)."""
    try:
        return bool(ctypes.windll.user32.GetSystemMetrics(0x2000))
    except (AttributeError, OSError):
        return False


def wait_for_process_exit(pid: int, kernel32=None) -> None:
    """Block until the process ends; return at once when it cannot be opened (gone).

    The launcher window (llng-window.exe, ADR-0006) starts the backend and passes its
    own pid; the backend shuts down when that window program has ended.
    """
    if not isinstance(pid, int) or pid <= 0:
        return
    if kernel32 is None:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    handle = kernel32.OpenProcess(_SYNCHRONIZE, False, pid)
    if not handle:
        return
    try:
        kernel32.WaitForSingleObject(handle, _INFINITE)
    finally:
        kernel32.CloseHandle(handle)


def process_image_path(pid: int, kernel32=None) -> str | None:
    """Image path of a running process, or None when it is gone or cannot be asked.

    Replaces ``os.kill(pid, 0)``, which on Windows is no liveness test: Python sends a
    console Ctrl+C event for signal 0, and that call also succeeds for foreign PIDs.
    A stale pid file then named an unrelated process as running (LLNG-414). Windows
    reuses PIDs quickly, so callers compare the image name as well.
    """
    if not isinstance(pid, int) or pid <= 0:
        return None
    if kernel32 is None:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        code = wintypes.DWORD(0)
        # An exited process stays openable while anyone holds a handle to it.
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value != _STILL_ACTIVE:
            return None
        size = wintypes.DWORD(32768)
        buffer = ctypes.create_unicode_buffer(size.value)
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return None
        return buffer.value
    finally:
        kernel32.CloseHandle(handle)


_PROJECT_ROOT = Path(__file__).resolve().parents[4]
_FIREWALL_POLICY_KEY = r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy"


def parse_firewall_rule_values(values: list[str]) -> set[str]:
    """Return names of enabled inbound allow rules from FirewallRules registry values.

    Values look like ``v2.30|Action=Allow|Active=TRUE|Dir=In|Protocol=17|LPort=20209|Name=...|``.
    """
    names: set[str] = set()
    for value in values:
        if not isinstance(value, str):
            continue
        fields: dict[str, str] = {}
        for part in value.split("|"):
            key, separator, item = part.partition("=")
            if separator and key not in fields:
                fields[key] = item
        if (
            fields.get("Action", "").lower() == "allow"
            and fields.get("Active", "").upper() == "TRUE"
            and fields.get("Dir", "").lower() == "in"
            and fields.get("Name")
        ):
            names.add(fields["Name"])
    return names


def _launcher_programs() -> list[str]:
    """The programs this launcher listens with: its Python, with and without a console."""
    folder = Path(sys.executable).parent
    return [str(folder / name) for name in ("python.exe", "pythonw.exe")]


def _trusted_programs() -> list[str]:
    """The sync programs that are there and need an allow rule of their own."""
    from src.core.platform.common.firewall import TRUSTED_PROGRAMS

    folder = Path(sys.executable).parent.parent
    return [str(folder / file_name) for _name, file_name in TRUSTED_PROGRAMS if (folder / file_name).is_file()]


def untrusted_programs(values: list[str], programs: list[str]) -> list[str]:
    """File names of the programs without an enabled inbound allow rule, or with a block rule."""
    allowed: set[str] = set()
    blocked: set[str] = set()
    for value in values:
        if not isinstance(value, str):
            continue
        fields: dict[str, str] = {}
        for part in value.split("|"):
            key, separator, item = part.partition("=")
            if separator and key not in fields:
                fields[key] = item
        if fields.get("Active", "").upper() != "TRUE" or fields.get("Dir", "").lower() != "in":
            continue
        app = os.path.expandvars(fields.get("App", "")).lower()
        if fields.get("Action", "").lower() == "allow":
            allowed.add(app)
        elif fields.get("Action", "").lower() == "block":
            blocked.add(app)
    return [
        program.replace("\\", "/").rsplit("/", 1)[-1]
        for program in programs
        if program.lower() in blocked or program.lower() not in allowed
    ]


def program_is_blocked(values: list[str], programs: list[str]) -> bool:
    """True when an enabled inbound block rule names one of the programs."""
    wanted = {program.lower() for program in programs}
    for value in values:
        if not isinstance(value, str):
            continue
        fields: dict[str, str] = {}
        for part in value.split("|"):
            key, separator, item = part.partition("=")
            if separator and key not in fields:
                fields[key] = item
        if (
            fields.get("Action", "").lower() == "block"
            and fields.get("Active", "").upper() == "TRUE"
            and fields.get("Dir", "").lower() == "in"
            and fields.get("App", "").lower() in wanted
        ):
            return True
    return False


def _read_firewall_registry() -> tuple[bool, list[str]]:
    """Read profile switches and local rules; raises OSError if unavailable."""
    try:
        import winreg  # noqa: PLC0415 - Windows only
    except ImportError as exc:
        raise OSError("winreg_unavailable") from exc
    enabled = False
    for profile in ("DomainProfile", "StandardProfile", "PublicProfile"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, f"{_FIREWALL_POLICY_KEY}\\{profile}") as key:
                enabled = enabled or int(winreg.QueryValueEx(key, "EnableFirewall")[0]) == 1
        except OSError:
            continue
    values: list[str] = []
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, f"{_FIREWALL_POLICY_KEY}\\FirewallRules") as key:
        index = 0
        while True:
            try:
                _name, data, _kind = winreg.EnumValue(key, index)
            except OSError:
                break
            values.append(str(data))
            index += 1
    return enabled, values


class _ShellExecuteInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("fMask", ctypes.c_ulong),
        ("hwnd", wintypes.HWND),
        ("lpVerb", wintypes.LPCWSTR),
        ("lpFile", wintypes.LPCWSTR),
        ("lpParameters", wintypes.LPCWSTR),
        ("lpDirectory", wintypes.LPCWSTR),
        ("nShow", ctypes.c_int),
        ("hInstApp", wintypes.HINSTANCE),
        ("lpIDList", ctypes.c_void_p),
        ("lpClass", wintypes.LPCWSTR),
        ("hkeyClass", wintypes.HKEY),
        ("dwHotKey", wintypes.DWORD),
        ("hIconOrMonitor", wintypes.HANDLE),
        ("hProcess", wintypes.HANDLE),
    ]


def _shell_execute_elevated(executable: str, parameters: str, directory: str, timeout_ms: int = 300_000) -> int:
    """Run a program with the "runas" verb (UAC prompt), wait, and return its exit code.

    Raises OSError with winerror 1223 when the user declines the prompt.
    """
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)  # type: ignore[attr-defined]
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    info = _ShellExecuteInfo()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = 0x00000040 | 0x00000100  # SEE_MASK_NOCLOSEPROCESS | SEE_MASK_NOASYNC
    info.lpVerb = "runas"
    info.lpFile = executable
    info.lpParameters = parameters
    info.lpDirectory = directory
    info.nShow = 0  # SW_HIDE
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(_ShellExecuteInfo)]
    shell32.ShellExecuteExW.restype = wintypes.BOOL
    if not shell32.ShellExecuteExW(ctypes.byref(info)):
        error = ctypes.get_last_error()  # type: ignore[attr-defined]
        raise ctypes.WinError(error)  # type: ignore[attr-defined]
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    try:
        kernel32.WaitForSingleObject(info.hProcess, timeout_ms)
        code = wintypes.DWORD(1)
        kernel32.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
        return int(code.value)
    finally:
        kernel32.CloseHandle(info.hProcess)
