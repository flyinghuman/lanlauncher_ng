"""Windows drive counters (LLNG-490), with a stand-in for kernel32."""

from __future__ import annotations

import ctypes
import struct
import unittest
from unittest.mock import patch

from src.core.platform.windows import disk_io
from src.core.service import app


class _Kernel32:
    """``answers`` maps (device, control code) to the bytes Windows would return."""

    def __init__(self, answers: dict, volume_name: str = "", root: str = "C:\\") -> None:
        self.root = root
        self.answers = answers
        self.volume_name = volume_name
        self.handles: list[str] = []
        self.access: set[int] = set()
        self.closed = 0

    def GetVolumePathNameW(self, _path, root, _size) -> int:
        root.value = self.root
        return 1

    def GetVolumeNameForVolumeMountPointW(self, _root, name, _size) -> int:
        name.value = self.volume_name
        return 1 if self.volume_name else 0

    def CreateFileW(self, device, access, *_rest):
        self.access.add(access)
        self.handles.append(device)
        return len(self.handles)

    def DeviceIoControl(self, handle, code, _in, _in_size, buffer, size, _returned, _overlapped) -> int:
        data = self.answers.get((self.handles[handle - 1], code))
        if data is None:
            return 0
        ctypes.memmove(buffer, data, min(size, len(data)))
        return 1

    def CloseHandle(self, _handle) -> int:
        self.closed += 1
        return 1


def _performance(read: int, written: int) -> bytes:
    return struct.pack("<qq", read, written).ljust(88, b"\0")


class WindowsDiskCounterTests(unittest.TestCase):
    def test_volume_counters_need_no_access_rights(self) -> None:
        kernel32 = _Kernel32({("\\\\.\\C:", disk_io.IOCTL_DISK_PERFORMANCE): _performance(5_000_000_000, 42)})
        self.assertEqual(disk_io.read_disk_bytes("C:\\LAN", kernel32), (5_000_000_000, 42))
        self.assertEqual(kernel32.access, {0})
        self.assertEqual(kernel32.closed, 1)

    def test_physical_disk_is_asked_when_the_volume_has_no_counters(self) -> None:
        volume = "\\\\?\\Volume{1234}"
        extents = struct.pack("<II", 1, 0) + struct.pack("<I", 3).ljust(24, b"\0")
        kernel32 = _Kernel32(
            {
                (volume, disk_io.IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS): extents,
                ("\\\\.\\PhysicalDrive3", disk_io.IOCTL_DISK_PERFORMANCE): _performance(7, 8),
            },
            volume_name=volume + "\\",
            root="C:\\mounted\\",
        )
        self.assertEqual(disk_io.read_disk_bytes("C:\\LAN", kernel32), (7, 8))
        self.assertEqual(kernel32.closed, 3)

    def test_no_counters_at_all(self) -> None:
        self.assertIsNone(disk_io.read_disk_bytes("C:\\LAN", _Kernel32({})))

    def test_windows_sample_uses_the_library_drive(self) -> None:
        with patch.object(app.os, "name", "nt"), patch.object(app, "read_disk_bytes", return_value=(10, 20)) as read:
            sample = app.collect_local_disk_io_sample("C:/LAN", process_pid=1)
        read.assert_called_once_with("C:/LAN")
        self.assertEqual((sample.read_bytes, sample.write_bytes), (10, 20))


if __name__ == "__main__":
    unittest.main()
