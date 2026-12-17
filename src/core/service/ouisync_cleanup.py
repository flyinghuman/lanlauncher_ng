"""Remove what Ouisync left behind after the switch to llng-share (ADR-0007).

Runs only once llng-share has delivered the NG-Provider folder, so a computer on which the
new program cannot run keeps its old way to receive updates. Installed games stay.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import shutil
import stat
import subprocess
from pathlib import Path
from collections.abc import Callable, Iterable

from src.core.platform.common.firewall import INSTALLER_RULES, SHARE_DEFAULT_PORT

MARKER = "ouisync-cleanup.json"
# A declined administrator prompt is asked again at the next starts, not for ever.
SYSTEM_ATTEMPTS = 3
_GAME_ENTRIES = (".ouisync", "ouisyncmount", ".llng-materialized.json", ".llng-published.json")


def _is_link(path: Path) -> bool:
    return path.is_symlink() or bool(getattr(os.path, "isjunction", lambda _: False)(path))


def remove_tree(path: Path) -> None:
    """Delete a file or folder; a link or junction goes, never what it points to."""
    if _is_link(path):
        try:
            path.unlink()
        except OSError:
            os.rmdir(path)  # a Windows junction
        return
    try:
        is_folder = stat.S_ISDIR(os.lstat(path).st_mode)
    except FileNotFoundError:
        return
    if is_folder:
        for child in list(path.iterdir()):
            remove_tree(child)
        path.rmdir()
        return
    try:
        path.unlink()
    except PermissionError:
        os.chmod(path, stat.S_IWRITE)
        path.unlink()


def _unmount(folder: Path) -> None:
    """Release FUSE mounts that a crashed Ouisync left below ``folder``."""
    tool = shutil.which("fusermount3") or shutil.which("fusermount")
    if os.name == "nt" or not tool:
        return
    try:
        names = os.listdir(folder)
    except OSError:
        return
    for name in names:
        subprocess.run([tool, "-uz", str(folder / name)], capture_output=True, check=False)


def _folders(root: Path) -> list[Path]:
    try:
        return [entry for entry in root.iterdir() if not _is_link(entry) and entry.is_dir()]
    except OSError:
        return []


def remove_files(library: Path, storage_roots: Iterable[Path], data_dir: Path) -> list[str]:
    """Delete replicas, mount folders and state; returns what could not be removed."""
    failed: list[str] = []

    def remove(path: Path) -> None:
        if not os.path.lexists(path):
            return
        try:
            remove_tree(path)
        except OSError as exc:
            failed.append(str(path))
            logging.getLogger(__name__).warning(
                "ouisync_cleanup_failed path=%s error=%s", path, type(exc).__name__
            )

    for game in _folders(library):
        _unmount(game / "ouisyncmount")
        for name in _GAME_ENTRIES:
            remove(game / name)
    for root in storage_roots:
        if root == library:
            continue
        for game in _folders(root):
            remove(game / ".ouisync")
            try:
                game.rmdir()  # only if nothing else is in it
            except OSError:
                pass
    remove(library / ".llng-ouisync-mounts")
    _unmount(data_dir / "ouisync" / "mounts")
    remove(data_dir / "ouisync")
    for log in (data_dir / "logs").glob("ouisync*"):
        remove(log)
    return failed


def windows_script(app_root: Path, port: int) -> str:
    """The one elevated step: Dokan goes, and the firewall rules change programs."""
    binaries = app_root / "vendor" / "bin" / "windows-amd64"
    old, new = str(binaries / "ouisync.exe"), str(binaries / "llng-share.exe")

    def quoted(value: str) -> str:
        return value.replace("'", "''")

    rules = [(rule.name, rule.protocol.upper(), rule.port) for rule in INSTALLER_RULES if rule.port != SHARE_DEFAULT_PORT]
    rules.append((f"LANLauncherNG UDP {port}", "UDP", port))
    port_rules = "\n".join(
        f"& $netsh advfirewall firewall delete rule 'name={name}' | Out-Null\n"
        f"& $netsh advfirewall firewall add rule 'name={name}' dir=in action=allow protocol={protocol} localport={number} profile=any | Out-Null"
        for name, protocol, number in rules
    )

    return f"""$ErrorActionPreference = 'Continue'
$ok = $true
$netsh = Join-Path $env:SystemRoot 'System32\\netsh.exe'
& $netsh advfirewall firewall delete rule name=all dir=in 'program={quoted(old)}' | Out-Null
& $netsh advfirewall firewall delete rule 'name=LANLauncherNG UDP 20209' | Out-Null
foreach ($direction in 'Inbound', 'Outbound') {{
    & $netsh advfirewall firewall delete rule "name=LANLauncherNG Ouisync LAN $direction Block Non-LAN" | Out-Null
}}
& $netsh advfirewall firewall delete rule name=all dir=in 'program={quoted(new)}' | Out-Null
& $netsh advfirewall firewall add rule 'name=LANLauncherNG Share' dir=in action=allow 'program={quoted(new)}' profile=any | Out-Null
{port_rules}
$keys = 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*', 'HKLM:\\SOFTWARE\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*'
# Only the Dokan version that LANLauncherNG installed.
Get-ItemProperty $keys -ErrorAction SilentlyContinue |
    Where-Object {{ $_.DisplayName -like 'Dokan Library 2.3.0*' -and $_.PSChildName -like '{{*}}' }} |
    ForEach-Object {{
        $run = Start-Process msiexec.exe -ArgumentList '/x', $_.PSChildName, '/qn', '/norestart' -Wait -PassThru
        if (@(0, 1605, 1641, 3010) -notcontains $run.ExitCode) {{ $ok = $false }}
    }}
if ($ok) {{ exit 0 }} else {{ exit 1 }}
"""


def has_lan_rules() -> bool:
    """Ouisync's LAN mode is visible to everybody as its Windows firewall rules."""
    netsh = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "netsh.exe")
    try:
        result = subprocess.run(
            [netsh, "advfirewall", "firewall", "show", "rule",
             "name=LANLauncherNG Ouisync LAN Outbound Block Non-LAN"],
            capture_output=True, check=False, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def run_elevated(script: str, directory: Path) -> int:
    from src.core.platform.windows.adapter import _shell_execute_elevated

    executable = os.path.join(
        os.environ.get("SystemRoot", r"C:\Windows"),
        "System32", "WindowsPowerShell", "v1.0", "powershell.exe",
    )
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    return _shell_execute_elevated(
        executable,
        f"-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -EncodedCommand {encoded}",
        str(directory),
        timeout_ms=600_000,
    )


class OuisyncCleanup:
    def __init__(self, data_dir: Path, state_dir: Path, app_root: Path, *, windows: bool,
                 port: int, elevate: Callable[[str, Path], int] = run_elevated,
                 lan_rules: Callable[[], bool] = has_lan_rules) -> None:
        self._data_dir, self._app_root = data_dir, app_root
        self._marker = state_dir / MARKER
        self._windows, self._port, self._elevate = windows, port, elevate
        self._tried_system = False
        self._lan_rules = lan_rules

    def was_lan_only(self) -> bool:
        """Whether to start llng-share without internet; asked until a choice is stored."""
        return (self._windows and (self._data_dir / "ouisync").is_dir()
                and not (self._marker.parent / "network").exists() and self._lan_rules())

    def _read(self) -> dict:
        try:
            value = json.loads(self._marker.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return value if isinstance(value, dict) else {}

    def _write(self, state: dict) -> None:
        self._marker.parent.mkdir(parents=True, exist_ok=True)
        self._marker.write_text(json.dumps(state), encoding="utf-8")

    def _state(self) -> dict:
        state = self._read()
        if "used" not in state:
            state["used"] = (self._data_dir / "ouisync").is_dir()
            self._write(state)
        return state

    def system_pending(self) -> bool:
        """Whether Windows still needs the administrator step."""
        if not self._windows or self._tried_system:
            return False
        state = self._state()
        return bool(state["used"]) and not state.get("system") and int(state.get("attempts", 0)) < SYSTEM_ATTEMPTS

    def run_system(self) -> None:
        """Dokan and the firewall rules, with one administrator prompt per start."""
        if not self.system_pending():
            return
        self._tried_system = True
        state = self._state()
        state["attempts"] = int(state.get("attempts", 0)) + 1
        self._write(state)
        try:
            code = self._elevate(windows_script(self._app_root, self._port), self._app_root)
        except OSError as exc:
            logging.getLogger(__name__).warning("ouisync_cleanup_elevation_failed error=%s", exc)
            return
        # The files may have been removed meanwhile; keep what was noted about them.
        state = self._state()
        state["system"] = code == 0
        self._write(state)
        logging.getLogger(__name__).info("ouisync_cleanup_system exit=%s", code)

    def run(self, library: Path, storage_roots: Iterable[Path]) -> None:
        """Delete the old data; safe to call again and again until it has worked."""
        state = self._state()
        if not state["used"]:
            return
        if not state.get("files"):
            state["files"] = not remove_files(library, storage_roots, self._data_dir)
            self._write(state)
            logging.getLogger(__name__).info("ouisync_cleanup_files done=%s", state["files"])
