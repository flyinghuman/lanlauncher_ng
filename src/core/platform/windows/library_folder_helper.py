"""Elevated helper that creates the game library folder (LLNG-476).

Started by the Windows adapter through one UAC prompt:
``python -m src.core.platform.windows.library_folder_helper D``.
It only ever handles ``<drive>:\\LAN``: it creates the folder and lets the
Users group change it, so the launcher itself keeps running without
administrator rights.
"""

from __future__ import annotations

import os
import re
import stat
import subprocess
import sys
from pathlib import Path

FOLDER_NAME = "LAN"
_DRIVE = re.compile(r"^[A-Za-z]$")
# The well-known SID of the Users group; its name depends on the system language.
_USERS_MODIFY = "*S-1-5-32-545:(OI)(CI)M"


def library_folder(drive: str) -> Path:
    if not _DRIVE.fullmatch(drive):
        raise ValueError(drive)
    return Path(f"{drive.upper()}:\\{FOLDER_NAME}")


def _is_link(path: Path) -> bool:
    """True for symlinks and junctions, which could point anywhere."""
    attributes = getattr(os.lstat(path), "st_file_attributes", 0)
    return path.is_symlink() or bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def create(folder: Path) -> int:
    try:
        folder.mkdir(exist_ok=True)
        if _is_link(folder):
            return 3
    except OSError:
        return 4
    icacls = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "icacls.exe"
    completed = subprocess.run(  # noqa: S603 - fixed system tool and validated arguments
        # /L changes a link itself, should one replace the folder after the check.
        [str(icacls), str(folder), "/grant", _USERS_MODIFY, "/L"],
        capture_output=True,
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return 0 if completed.returncode == 0 else 1


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        return 2
    try:
        folder = library_folder(argv[0])
    except ValueError:
        return 2
    return create(folder)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
