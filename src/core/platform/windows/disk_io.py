"""Bytes read and written on the drive of a folder, without administrator rights (LLNG-490).

``IOCTL_DISK_PERFORMANCE`` answers on a handle opened with no access at all. The volume
is asked first and the physical disk behind it second; network drives have no counters.
"""

from __future__ import annotations

import ctypes
import struct

IOCTL_DISK_PERFORMANCE = 0x00070020
IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS = 0x00560000
_SHARE_READ_WRITE = 0x3
_OPEN_EXISTING = 3
_PERFORMANCE_SIZE = 88  # DISK_PERFORMANCE
_EXTENTS_SIZE = 8 + 24 * 8  # VOLUME_DISK_EXTENTS with room for eight extents


def _kernel32():
    library = ctypes.WinDLL("kernel32", use_last_error=True)
    handle, dword, text = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_wchar_p
    library.CreateFileW.restype = handle
    library.CreateFileW.argtypes = [text, dword, dword, handle, dword, dword, handle]
    library.DeviceIoControl.argtypes = [handle, dword, handle, dword, handle, dword, ctypes.POINTER(dword), handle]
    library.CloseHandle.argtypes = [handle]
    library.GetVolumePathNameW.argtypes = [text, text, dword]
    library.GetVolumeNameForVolumeMountPointW.argtypes = [text, text, dword]
    return library


def volume_device(kernel32, path: str) -> str:
    """The device name of the volume that holds ``path``; empty when it has none."""
    root = ctypes.create_unicode_buffer(1024)
    if not kernel32.GetVolumePathNameW(path, root, len(root)):
        return ""
    drive = root.value.rstrip("\\")
    if len(drive) == 2 and drive[1] == ":":
        return f"\\\\.\\{drive}"
    # A volume mounted into a folder has no letter of its own.
    name = ctypes.create_unicode_buffer(1024)
    if kernel32.GetVolumeNameForVolumeMountPointW(root.value, name, len(name)):
        return name.value.rstrip("\\")
    return ""


def _query(kernel32, device: str, code: int, size: int) -> bytes | None:
    handle = kernel32.CreateFileW(device, 0, _SHARE_READ_WRITE, None, _OPEN_EXISTING, 0, None)
    if handle is None or handle == ctypes.c_void_p(-1).value:
        return None
    try:
        buffer = ctypes.create_string_buffer(size)
        returned = ctypes.c_uint32()
        if not kernel32.DeviceIoControl(handle, code, None, 0, buffer, size, ctypes.byref(returned), None):
            return None
        return buffer.raw
    finally:
        kernel32.CloseHandle(handle)


def read_disk_bytes(path: str, kernel32=None) -> tuple[int, int] | None:
    """(bytes read, bytes written) since Windows started counting, or None."""
    try:
        kernel32 = kernel32 or _kernel32()
    except (AttributeError, OSError):
        return None
    device = volume_device(kernel32, path)
    if not device:
        return None
    data = _query(kernel32, device, IOCTL_DISK_PERFORMANCE, _PERFORMANCE_SIZE)
    if data is None:
        extents = _query(kernel32, device, IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS, _EXTENTS_SIZE)
        if extents is None or not struct.unpack_from("<I", extents)[0]:
            return None
        number = struct.unpack_from("<I", extents, 8)[0]
        data = _query(kernel32, f"\\\\.\\PhysicalDrive{number}", IOCTL_DISK_PERFORMANCE, _PERFORMANCE_SIZE)
    if data is None:
        return None
    read, written = struct.unpack_from("<qq", data)
    return read, written
