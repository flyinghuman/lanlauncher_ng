"""Lower the CPU and disk priority of the transfer program (LLNG-542).

A fast download writes to the library drive as quickly as the network delivers. When that
drive also holds the game images, the catalog database and the launcher's own files, every
read of the launcher waits behind the writes and the window stalls. The transfer program
loses nothing noticeable by yielding: on an idle machine its priority does not matter.
"""

from __future__ import annotations

import logging
import os
import platform
import subprocess

NICE_INCREMENT = 5
BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
# Linux ioprio_set(2): class "best effort" at its lowest level.
_IOPRIO_WHO_PROCESS = 1
_IOPRIO_CLASS_BE = 2
_IOPRIO_LEVEL_LOWEST = 7
_IOPRIO_SYSCALL = {"x86_64": 251, "amd64": 251, "aarch64": 30, "arm64": 30, "i386": 289, "i686": 289}
# Windows NtSetInformationProcess(ProcessIoPriority, IoPriorityLow).
_PROCESS_IO_PRIORITY = 33
_IO_PRIORITY_LOW = 1


def creation_flags() -> int:
    """Extra ``creationflags`` for the child: below normal CPU priority on Windows."""
    return BELOW_NORMAL_PRIORITY_CLASS if os.name == "nt" else 0


def lower(process: subprocess.Popen) -> None:
    """Best effort: a failure only means the program keeps the normal priority."""
    try:
        if os.name == "nt":
            _lower_windows(process)
        else:
            _lower_posix(process.pid)
    except Exception as exc:  # noqa: BLE001 priority is an optimisation, never a reason to fail
        logging.getLogger(__name__).info("share_priority_not_lowered error=%s", exc)


def _lower_posix(pid: int) -> None:
    current = os.getpriority(os.PRIO_PROCESS, pid)
    os.setpriority(os.PRIO_PROCESS, pid, min(19, current + NICE_INCREMENT))
    number = _IOPRIO_SYSCALL.get(platform.machine().lower())
    if number is None:
        return
    import ctypes

    libc = ctypes.CDLL(None, use_errno=True)
    value = (_IOPRIO_CLASS_BE << 13) | _IOPRIO_LEVEL_LOWEST
    # Schedulers that ignore I/O priorities (many NVMe setups) make this a no-op; it is harmless there.
    libc.syscall(number, _IOPRIO_WHO_PROCESS, pid, value)


def _lower_windows(process: subprocess.Popen) -> None:
    import ctypes

    handle = ctypes.c_void_p(int(process._handle))  # noqa: SLF001 the only handle Popen offers
    level = ctypes.c_ulong(_IO_PRIORITY_LOW)
    ctypes.windll.ntdll.NtSetInformationProcess(
        handle, _PROCESS_IO_PRIORITY, ctypes.byref(level), ctypes.sizeof(level)
    )
