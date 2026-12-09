"""Ends bundled Ouisync processes whose launcher is gone.

When the backend dies without stopping its child (crash, Task Manager), the orphaned
ouisync keeps the config directory and its local endpoint, so every later start
fails with ouisync_process_exited. Only our own bundled binary whose parent process
no longer exists is ended; a child of a running launcher is never touched.
"""

from __future__ import annotations

import logging
import os
import signal
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

_LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProcessEntry:
    pid: int
    parent_pid: int
    image: str


def _same_image(left: str, right: str) -> bool:
    return os.path.normcase(os.path.abspath(left)) == os.path.normcase(os.path.abspath(right))


def find_orphans(binary_path: Path, entries: list[ProcessEntry], own_pid: int) -> list[int]:
    alive = {entry.pid for entry in entries}
    return [
        entry.pid
        for entry in entries
        if entry.pid != own_pid
        and entry.parent_pid != own_pid
        and entry.parent_pid not in alive
        and entry.image
        and _same_image(entry.image, str(binary_path))
    ]


def _list_linux(proc_root: str = "/proc") -> list[ProcessEntry]:
    entries: list[ProcessEntry] = []
    try:
        names = os.listdir(proc_root)
    except OSError:
        return entries
    for name in names:
        if not name.isdigit():
            continue
        base = os.path.join(proc_root, name)
        try:
            image = os.readlink(os.path.join(base, "exe"))
            with open(os.path.join(base, "stat"), encoding="utf-8", errors="replace") as stream:
                stat = stream.read()
            # comm may contain spaces and parentheses; the fields start after the last ")".
            parent_pid = int(stat.rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            continue
        # A parent of 1 (or a subreaper) means the original parent is gone, but pid 1 is alive.
        entries.append(ProcessEntry(int(name), parent_pid, image))
    return entries


def _kill_linux(pid: int) -> None:
    os.kill(pid, signal.SIGTERM)


def _list_windows() -> list[ProcessEntry]:
    import ctypes
    from ctypes import wintypes

    from src.core.platform.windows.adapter import process_image_path

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", ctypes.c_wchar * 260),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot = kernel32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if not snapshot or snapshot == wintypes.HANDLE(-1).value:
        return []
    entries: list[ProcessEntry] = []
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while ok:
            # Parent ids are never re-checked against creation time: a reused parent pid
            # only makes an orphan look adopted, which skips the cleanup, never over-kills.
            image = ""
            if entry.szExeFile.lower() == "ouisync.exe":
                image = process_image_path(int(entry.th32ProcessID), kernel32) or ""
            entries.append(
                ProcessEntry(int(entry.th32ProcessID), int(entry.th32ParentProcessID), image)
            )
            ok = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return entries


def _kill_windows(pid: int) -> None:
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel32.OpenProcess(0x0001, False, pid)  # PROCESS_TERMINATE
    if not handle:
        raise OSError("open_process_failed")
    try:
        if not kernel32.TerminateProcess(handle, 1):
            raise OSError("terminate_process_failed")
    finally:
        kernel32.CloseHandle(handle)


def reap_orphaned_ouisync(
    binary_path: Path,
    *,
    list_processes: Callable[[], list[ProcessEntry]] | None = None,
    kill: Callable[[int], None] | None = None,
) -> list[int]:
    """End orphaned copies of ``binary_path``; return the pids that were ended."""
    if list_processes is None:
        list_processes = _list_windows if os.name == "nt" else _list_linux
    if kill is None:
        kill = _kill_windows if os.name == "nt" else _kill_linux
    ended: list[int] = []
    try:
        orphans = find_orphans(binary_path, list_processes(), os.getpid())
    except Exception as exc:  # cleanup must never block the start itself
        _LOG.warning("ouisync_orphan_scan_failed error=%s", exc)
        return ended
    for pid in orphans:
        try:
            kill(pid)
            ended.append(pid)
            _LOG.warning("ouisync_orphan_ended pid=%s", pid)
        except OSError as exc:
            _LOG.warning("ouisync_orphan_end_failed pid=%s error=%s", pid, exc)
    return ended
