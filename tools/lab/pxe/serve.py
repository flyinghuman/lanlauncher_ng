#!/usr/bin/env python3
"""Netboot server of the lab (ADR-0008, LLNG-507): runs the real NetbootService of LLNG in a container on the lab bridge.

Environment: LLNG_PXE_IMAGE (folder with netboot.json, mounted at /library/boot-image), LLNG_PXE_MODE (proxy|full).
Writes its status to /status/netboot-status.json every second so the smoke test can read what the VM fetched.
"""

from __future__ import annotations

import json
import os
import signal
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, "/src")

from src.core.netboot.service import NetbootService  # noqa: E402

STATUS = Path(os.environ.get("LLNG_PXE_STATUS", "/status/netboot-status.json"))
stop = False


def main() -> int:
    mode = os.environ.get("LLNG_PXE_MODE", "proxy")
    data = Path(tempfile.mkdtemp(prefix="llng-pxe-"))
    service = NetbootService(
        data_dir=data,
        repo_root=Path("/src"),
        library_supplier=lambda: Path("/library"),
        tools_supplier=lambda: [],
        platform_name="linux",
    )
    raw = {"enabled": True, "image_id": "boot-image", "interface": "eth0", "dns_enabled": True, "dns_upstream": "1.1.1.1"}
    if mode == "full":
        raw.update(dhcp_mode="full", dhcp_range_start="10.77.0.60", dhcp_range_end="10.77.0.80", dhcp_gateway="10.77.0.1")
    result = service.update_settings(raw)
    print(json.dumps({k: v for k, v in result.items() if k != "state"}), flush=True)
    if not result.get("ok"):
        return 1

    def handle(_signum, _frame):
        global stop
        stop = True

    signal.signal(signal.SIGTERM, handle)
    signal.signal(signal.SIGINT, handle)
    while not stop:
        STATUS.parent.mkdir(parents=True, exist_ok=True)
        state = service.status()
        state["dnsmasq_log"] = ""
        log = data / "logs" / "dnsmasq.log"
        if log.is_file():
            state["dnsmasq_log"] = "\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-60:])
        STATUS.write_text(json.dumps(state), encoding="utf-8")
        time.sleep(1)
    service.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
