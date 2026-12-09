"""Offers to install the Microsoft Edge WebView2 runtime when it is missing (LLNG-421).

The native window (ADR-0006) needs the Evergreen runtime. Without it the launcher falls
back to a browser app window; on an old machine that is an outdated Edge. At the first
start the user is asked once; a yes starts the installer with an administrator request
(UAC). An offline installer is preferred (offline LAN parties keep one ready, see the
packaging docs); otherwise Microsoft's small online bootstrapper is downloaded.
"""

from __future__ import annotations

import ctypes
import json
import logging
import os
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Callable, Iterable

_LOG = logging.getLogger(__name__)

# Evergreen runtime client id in the EdgeUpdate registry (documented by Microsoft).
_CLIENT_KEY = r"SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
BOOTSTRAPPER_URL = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"
OFFLINE_INSTALLER_NAMES = ("MicrosoftEdgeWebView2RuntimeInstallerX64.exe",)
DECLINED_MARKER = Path("data") / "webview2-install-declined"
_DOWNLOAD_LIMIT = 20 * 1024 * 1024  # the bootstrapper is about 2 MB
_UAC_CANCELLED = 1223


def runtime_installed() -> bool:
    """True when an Evergreen WebView2 runtime is registered (per machine or per user)."""
    if sys.platform != "win32":
        return False
    import winreg

    for hive, view in (
        (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY),
        (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY),
        (winreg.HKEY_CURRENT_USER, 0),
    ):
        try:
            with winreg.OpenKey(hive, _CLIENT_KEY, 0, winreg.KEY_READ | view) as key:
                version, _ = winreg.QueryValueEx(key, "pv")
            if str(version).strip() not in ("", "0.0.0.0"):
                return True
        except OSError:
            continue
    return False


def find_offline_installer(folders: Iterable[Path]) -> Path | None:
    """First offline (standalone) installer in the given folders, by its official name."""
    for folder in folders:
        for name in OFFLINE_INSTALLER_NAMES:
            candidate = Path(folder) / name
            if candidate.is_file():
                return candidate
    return None


def installer_folders(root: Path, library: Path | None) -> list[Path]:
    folders = [root / "vendor" / "installers", root / "data" / "installers"]
    if library is not None:
        # Same place as the other offline helper tools of a LAN party (protontricks).
        folders.append(library / "ng_provider" / "tools" / "webview2")
    return folders


def download_bootstrapper(target_dir: Path, opener: Callable = urllib.request.urlopen) -> Path:
    """Downloads Microsoft's bootstrapper; raises OSError when offline."""
    target = target_dir / "MicrosoftEdgeWebview2Setup.exe"
    try:
        with opener(BOOTSTRAPPER_URL, timeout=30) as response:
            data = response.read(_DOWNLOAD_LIMIT + 1)
    except Exception as exc:  # urllib raises several types for "no network"
        raise OSError(f"webview2_download_failed:{type(exc).__name__}") from exc
    if not data.startswith(b"MZ") or len(data) > _DOWNLOAD_LIMIT:
        raise OSError("webview2_download_invalid")
    target.write_bytes(data)
    return target


def run_elevated(installer: Path, arguments: str = "/silent /install") -> int:
    """Runs the installer with an administrator request and waits; returns its exit code.

    Raises OSError(1223) when the user cancels the UAC prompt.
    """
    from ctypes import wintypes

    class SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("fMask", wintypes.ULONG),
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

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)  # type: ignore[attr-defined]
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(SHELLEXECUTEINFOW)]
    shell32.ShellExecuteExW.restype = wintypes.BOOL
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    info = SHELLEXECUTEINFOW()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = 0x00000040  # SEE_MASK_NOCLOSEPROCESS
    info.lpVerb = "runas"
    info.lpFile = str(installer)
    info.lpParameters = arguments
    info.nShow = 0  # SW_HIDE: the installer shows no window of its own
    if not shell32.ShellExecuteExW(ctypes.byref(info)):
        raise OSError(ctypes.get_last_error() or 1, "shell_execute_failed")
    try:
        kernel32.WaitForSingleObject(info.hProcess, 0xFFFFFFFF)
        code = wintypes.DWORD(1)
        kernel32.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
        return int(code.value)
    finally:
        kernel32.CloseHandle(info.hProcess)


def ui_language_is_german() -> bool:
    """Windows display language, for the one prompt that is shown before the page exists."""
    try:
        lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        return False
    return (lang_id & 0x3FF) == 0x07


def load_texts(root: Path, keys: list[str], german: bool) -> list[str]:
    """Texts from the locale files (English when a key or file is missing)."""
    catalogs: list[dict] = []
    for locale in ("de", "en") if german else ("en",):
        for base in (root / "app", root):
            path = base / "src" / "frontend" / "app" / "locales" / locale / "ui.json"
            try:
                catalogs.append(json.loads(path.read_text(encoding="utf-8-sig")))
                break
            except (OSError, ValueError):
                continue
    if german and len(catalogs) == 1:
        catalogs.append({})  # no English file found next to the German one
    result = []
    for key in keys:
        text = key
        for catalog in catalogs:
            if isinstance(catalog.get(key), str):
                text = catalog[key]
                break
        result.append(text)
    return result


def message_box(title: str, text: str, buttons: int) -> int:
    """MessageBoxW; returns IDYES(6)/IDNO(7)/IDOK(1)."""
    flags = buttons | 0x00040000 | 0x00001000  # MB_TOPMOST | MB_SYSTEMMODAL: no window to attach to
    return int(ctypes.windll.user32.MessageBoxW(None, text, title, flags))  # type: ignore[attr-defined]


def offer_installation(
    root: Path,
    library: Callable[[], Path | None] = lambda: None,
    *,
    installed: Callable[[], bool] = runtime_installed,
    ask: Callable[[str, str], bool] | None = None,
    inform: Callable[[str, str], None] | None = None,
    install: Callable[[Path], int] = run_elevated,
    download: Callable[[Path], Path] = download_bootstrapper,
    german: bool | None = None,
    relaunch: Callable[[], bool] | None = None,
) -> str:
    """The whole flow. Returns "present", "declined", "installed", "cancelled" or "failed"."""
    if installed():
        return "present"
    marker = root / DECLINED_MARKER
    if marker.exists():
        return "declined"
    if german is None:
        german = ui_language_is_german()
    keys = [
        "window.webview2_title",
        "window.webview2_offer",
        "window.webview2_done",
        "window.webview2_failed",
        "window.webview2_cancelled",
        "window.webview2_done_manual",
    ]
    title, offer, done, failed, cancelled, done_manual = load_texts(root, keys, german)
    if ask is None:
        ask = lambda t, m: message_box(t, m, 0x4 | 0x20) == 6  # noqa: E731 YESNO | QUESTION
    if inform is None:
        inform = lambda t, m: message_box(t, m, 0x0 | 0x40)  # noqa: E731,B023 OK | INFORMATION
    if not ask(title, offer):
        # Asked once: the choice is kept; deleting the file brings the question back.
        try:
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text("declined\n", encoding="utf-8")
        except OSError:
            pass
        return "declined"
    installer = find_offline_installer(installer_folders(root, library()))
    try:
        if installer is None:
            installer = download(Path(tempfile.mkdtemp(prefix="llng-webview2-")))
        code = install(installer)
    except OSError as exc:
        if exc.errno == _UAC_CANCELLED:
            inform(title, cancelled)
            return "cancelled"
        _LOG.warning("webview2_install_failed error=%s", exc)
        inform(title, failed)
        return "failed"
    # 0 = installed, 3010/1641 = installed (restart suggested, not needed for the runtime).
    if code in (0, 3010, 1641) and installed():
        # The restart is started before the notice, so the notice only promises what is under way.
        restarting = bool(relaunch()) if relaunch is not None else False
        inform(title, done if restarting else done_manual)
        return "installed"
    _LOG.warning("webview2_install_exit code=%s", code)
    inform(title, failed)
    return "failed"


def relaunch_into_window(window_exe: Path, root: Path, backend_pid: int | None = None) -> bool:
    """Starts the native window once this backend has ended (it starts its own backend)."""
    pid = backend_pid or os.getpid()
    script = (
        f"Wait-Process -Id {pid} -ErrorAction SilentlyContinue; "
        f"Start-Process -FilePath '{str(window_exe).replace(chr(39), chr(39) * 2)}' "
        f"-WorkingDirectory '{str(root).replace(chr(39), chr(39) * 2)}'"
    )
    try:
        subprocess.Popen(  # noqa: S603
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-Command", script],
            # CREATE_NO_WINDOW and DETACHED_PROCESS exclude each other (CreateProcess fails); a
            # new process group keeps the helper alive when this backend ends.
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except OSError as exc:
        _LOG.warning("webview2_relaunch_failed error=%s", exc)
        return False
