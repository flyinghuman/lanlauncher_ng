#!/usr/bin/env python3
"""Clean smoke test for the LLNG test lab (LLNG-362).

Runs against the instances started by ``tools/lab/lab.sh`` and checks, in order:
health and version, LAN server role, server discovery, pairing, party connection,
chat delivery in both directions, and chat delivery again after a server restart.
Uses only the standard library and the launcher's local HTTP API.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent
SERVER_ADDRESS = "10.77.0.10"
CLIENT_ADDRESSES = {"client-debian": "10.77.0.11", "client-ubuntu": "10.77.0.12"}


@dataclass
class Instance:
    name: str
    port: int
    events: list[tuple[str, dict]] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.port}"


SERVER = Instance("server", 18081)
CLIENTS = [Instance("client-debian", 18082), Instance("client-ubuntu", 18083)]


class SmokeFailure(Exception):
    pass


def call(instance: Instance, path: str, body: dict | None = None, timeout: float = 40.0) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        instance.base + path, data=data, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as exc:
        payload = json.load(exc)
    # POST routes wrap their answer in {"result": ...}.
    if isinstance(payload, dict) and isinstance(payload.get("result"), dict):
        return payload["result"]
    return payload


def wait_for(description: str, check, timeout: float, interval: float = 1.0):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        try:
            last = check()
        except (OSError, ValueError) as exc:
            last = exc
        else:
            if last:
                return last
        time.sleep(interval)
    raise SmokeFailure(f"timeout after {timeout:.0f}s: {description} (last: {last!r})")


def step(title: str) -> None:
    print(f"--- {title}", flush=True)


def follow_events(instance: Instance, stop: threading.Event) -> None:
    """Read the instance's local party event stream and record every event.

    Reconnects after stream errors, as the frontend does, so events after a
    server restart are seen as well.
    """
    while not stop.is_set():
        try:
            request = urllib.request.Request(instance.base + "/party/events")
            with urllib.request.urlopen(request, timeout=30) as response:
                event_type, data_lines = "", []
                for raw in response:
                    if stop.is_set():
                        return
                    line = raw.decode("utf-8").rstrip("\n")
                    if line.startswith("event:"):
                        event_type = line[6:].strip()
                    elif line.startswith("data:"):
                        data_lines.append(line[5:].strip())
                    elif not line:
                        if event_type and data_lines:
                            try:
                                data = json.loads("\n".join(data_lines))
                            except ValueError:
                                data = {"raw": "\n".join(data_lines)}
                            with instance.lock:
                                instance.events.append((event_type, data))
                        event_type, data_lines = "", []
        except (OSError, ValueError):
            time.sleep(1)


def chat_seen(instance: Instance, text: str) -> bool:
    with instance.lock:
        return any(
            kind == "chat.message" and json.dumps(data).find(text) >= 0
            for kind, data in instance.events
        )


def check_chat(sender: Instance, receivers: list[Instance], label: str) -> None:
    text = f"smoke {label} {uuid.uuid4().hex[:8]}"
    started = time.monotonic()
    result = call(sender, "/party/action", {"type": "chat.send", "payload": {"text": text}})
    if not result.get("ok"):
        raise SmokeFailure(f"{sender.name} chat.send failed: {result}")
    for receiver in receivers:
        wait_for(f"{receiver.name} receives chat from {sender.name}", lambda r=receiver: chat_seen(r, text), 15, 0.2)
        print(f"    {sender.name} -> {receiver.name}: {time.monotonic() - started:.2f}s")
    history = call(SERVER, "/party/action", {"type": "chat.history", "payload": {}})
    if text not in json.dumps(history):
        raise SmokeFailure(f"server chat history misses {text!r}")


def run(args: argparse.Namespace) -> None:
    if args.windows:
        CLIENTS.append(Instance("client-windows", 18084))
    instances = [SERVER, *CLIENTS]

    step("health and version")
    for instance in instances:
        wait_for(f"{instance.name} health", lambda i=instance: call(i, "/health", timeout=3).get("status") == "ok", 180, 2)
        version = call(instance, "/version")
        print(f"    {instance.name}: {version.get('version')}")

    step("roles and nicknames")
    result = call(SERVER, "/settings", {"lan_mode": "server", "nickname": "lab-server", "log_level": "INFO"})
    if not result.get("ok"):
        raise SmokeFailure(f"server settings: {result}")
    for instance in CLIENTS:
        settings = {"lan_mode": "client", "nickname": f"lab-{instance.name}", "log_level": "INFO"}
        if instance.name == "client-windows":
            # The lab VM has only drive C: (the default game drive is D:).
            settings["windows_game_drive_letter"] = "C"
        result = call(instance, "/settings", settings)
        if not result.get("ok"):
            raise SmokeFailure(f"{instance.name} settings: {result}")
    wait_for("server party role", lambda: call(SERVER, "/party/status").get("state") == "serving", 30)

    step("discovery and pairing")
    # LAN discovery starts with the next background cycle after the role change.
    def begin_pairing():
        result = call(SERVER, "/lan/games", {"action": "begin_pairing"})
        return result if result.get("ok") else None

    code = wait_for("pairing code", begin_pairing, 30)
    for instance in CLIENTS:
        def find_server(i=instance):
            servers = call(i, "/lan/games", {"action": "discover_servers"}).get("servers") or []
            # The host itself also answers on the lab bridge; only the lab server counts.
            return next((s for s in servers if s.get("address") == SERVER_ADDRESS), None)

        server = wait_for(f"{instance.name} discovers {SERVER_ADDRESS}", find_server, 30, 2)
        result = call(instance, "/lan/games", {
            "action": "pair_server",
            "address": server["address"],
            "device_id": server["device_id"],
            "code": code["code"],
        })
        if not result.get("ok"):
            raise SmokeFailure(f"{instance.name} pair_server: {result}")
        print(f"    {instance.name} paired")

    step("party connection")
    for instance in CLIENTS:
        wait_for(f"{instance.name} party connected", lambda i=instance: call(i, "/party/status").get("state") == "connected", 60)
    stop = threading.Event()
    for instance in instances:
        threading.Thread(target=follow_events, args=(instance, stop), daemon=True).start()
    time.sleep(2)

    step("chat delivery")
    for sender in CLIENTS:
        check_chat(sender, [SERVER, *[c for c in CLIENTS if c is not sender]], sender.name)
    check_chat(SERVER, CLIENTS, "server")

    step("chat after server restart")
    subprocess.run(
        ["docker", "compose", "-p", "llng-lab", "-f", str(LAB_DIR / "compose.yaml"), "restart", "server"],
        check=True, capture_output=True,
    )
    wait_for("server health after restart", lambda: call(SERVER, "/health", timeout=3).get("status") == "ok", 120, 2)
    started = time.monotonic()
    for instance in CLIENTS:
        wait_for(f"{instance.name} reconnects", lambda i=instance: call(i, "/party/status").get("state") == "connected", args.reconnect_timeout)
    print(f"    clients reconnected after {time.monotonic() - started:.1f}s")
    time.sleep(2)
    for sender in CLIENTS:
        check_chat(sender, [SERVER, *[c for c in CLIENTS if c is not sender]], f"{sender.name}-after-restart")

    step("chat sent while a client is cut off")
    # Disconnecting the network drops packets without closing the TCP stream, like a
    # Wi-Fi or switch outage; the message must arrive once the client is back.
    cut_off = CLIENTS[1]
    container = f"llng-lab-{cut_off.name}-1"
    subprocess.run(["docker", "network", "disconnect", "llng-lab", container], check=True)
    try:
        text = f"smoke offline {uuid.uuid4().hex[:8]}"
        result = call(CLIENTS[0], "/party/action", {"type": "chat.send", "payload": {"text": text}})
        if not result.get("ok"):
            raise SmokeFailure(f"chat.send while {cut_off.name} is offline: {result}")
        time.sleep(args.outage_seconds)
    finally:
        subprocess.run(
            ["docker", "network", "connect", "--ip", CLIENT_ADDRESSES[cut_off.name], "llng-lab", container],
            check=True,
        )
    started = time.monotonic()
    wait_for(f"{cut_off.name} receives the message sent while offline", lambda: chat_seen(cut_off, text), args.reconnect_timeout, 0.5)
    print(f"    delivered {time.monotonic() - started:.1f}s after the network came back")
    stop.set()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reconnect-timeout", type=float, default=60.0)
    parser.add_argument("--outage-seconds", type=float, default=20.0)
    parser.add_argument("--windows", action="store_true", help="include the Windows VM client (UI tunnel on 18084)")
    args = parser.parse_args()
    started = time.monotonic()
    try:
        run(args)
    except SmokeFailure as exc:
        print(f"SMOKE FAILED: {exc}", file=sys.stderr)
        print("Logs: tools/lab/lab.sh logs <server|client-debian|client-ubuntu>", file=sys.stderr)
        return 1
    print(f"SMOKE OK ({time.monotonic() - started:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
