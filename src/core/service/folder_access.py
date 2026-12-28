"""Find a game folder that cannot be written before something fails in it (LLNG-646)."""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import NamedTuple

# Parts of a game folder that are written on their own and may carry their own permissions.
SUBFOLDERS = ("local", ".iroh")
# Windows: the drive or network share behind a path is not there (433: "a device which does not exist").
MISSING_DRIVE_ERRORS = frozenset({15, 21, 53, 67, 433})


def drive_missing(folder: Path) -> bool:
    # os.path.exists, not Path.exists: the latter raises for some of these errors.
    return bool(folder.anchor) and not os.path.exists(folder.anchor)


class Problem(NamedTuple):
    path: Path
    reason: str
    drive_missing: bool


def _probe(folder: Path) -> None:
    # Not tempfile: on Windows it retries thousands of names when a folder refuses them.
    probe = folder / f".llng-write-test-{os.getpid()}-{threading.get_ident()}"
    probe.write_bytes(b"")
    probe.unlink()


def write_problem(folder: Path) -> Problem | None:
    """Create ``folder`` if needed; the first path that refuses a new file, and why."""
    current = folder
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for current in (folder, *(folder / name for name in SUBFOLDERS)):
            if current == folder or current.is_dir():
                _probe(current)
    except OSError as exc:
        missing = getattr(exc, "winerror", None) in MISSING_DRIVE_ERRORS or drive_missing(folder)
        return Problem(current, exc.strerror or str(exc), missing)
    return None
