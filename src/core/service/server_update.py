"""The update of a headless server, asked for from an admin client (LLNG-599).

The service runs without any privileges, so it cannot install anything itself. It writes a request file;
a systemd path unit (installed by ``install-headless.sh``) then starts ``update-headless.sh`` as root. The
content of the file is never read: version and package come only from the signed manifest.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable

from src.core.version import APP_VERSION

PATH_UNIT = Path("/etc/systemd/system/llng-headless-update.path")
SERVICE_UNIT = "llng-headless-update.service"


def unit_status(unit: str = SERVICE_UNIT) -> tuple[str, str]:
    """``(ActiveState, Result)`` of the update service; asking needs no rights."""
    try:
        output = subprocess.run(
            ["systemctl", "show", unit, "--property=ActiveState", "--property=Result"],
            capture_output=True, text=True, timeout=5, check=False,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return "", ""
    values = dict(line.split("=", 1) for line in output.splitlines() if "=" in line)
    return values.get("ActiveState", ""), values.get("Result", "")


class ServerUpdate:
    def __init__(
        self,
        *,
        headless: bool,
        check: Callable[[], dict],
        request_path: Path,
        path_unit: Path = PATH_UNIT,
        status: Callable[[], tuple[str, str]] = unit_status,
    ) -> None:
        self._headless = headless
        self._check = check
        self._request = Path(request_path)
        self._path_unit = Path(path_unit)
        self._status = status

    def state(self) -> dict:
        """``installer``: the button can work. ``progress``: "", "installing" or "failed"."""
        result = self._check()
        available = str(result.get("target_version", "")) if result.get("update_available") else ""
        installer = self._headless and self._path_unit.is_file()
        progress = ""
        if installer and available:
            active, outcome = self._status()
            if self._request.exists() or active in ("activating", "active"):
                progress = "installing"
            elif outcome and outcome != "success":
                progress = "failed"
        return {"version": APP_VERSION, "available": available, "installer": installer, "progress": progress}

    def install(self) -> dict:
        state = self.state()
        if not state["installer"]:
            return {"ok": False, "message": "server_update_unavailable"}
        if not state["available"]:
            return {"ok": False, "message": "server_update_none"}
        if state["progress"] != "installing":
            try:
                self._request.parent.mkdir(parents=True, exist_ok=True)
                self._request.touch()
            except OSError:
                return {"ok": False, "message": "server_update_failed_request"}
        return {"ok": True, "message": "ok", "update": {**state, "progress": "installing"}}
