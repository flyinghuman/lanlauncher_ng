"""LAN diagnostics on the party server: device reports, hints and peer tests (LLNG-347)."""

from __future__ import annotations

import secrets
import threading
import time
from collections import deque
from typing import Callable

from src.core.party.activity import valid_join_address
from src.core.party.identity import PartyClient
from src.core.party.service import PartyService

SESSION_SECONDS = 40
TEST_SECONDS = 2
MAX_RESULTS = 50
NORMAL_MTU = 1500
FAILURES = ("listen_failed", "connect_failed")


def _number(value: object, limit: float) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= limit:
        return None
    return round(float(value), 2)


class PartyDiagnostics:
    """Reports and test results are kept in memory only; they describe the moment."""

    def __init__(self, service: PartyService, *, clock: Callable[[], float] = time.time) -> None:
        self._service = service
        self._clock = clock
        self._lock = threading.Lock()
        self._reports: dict[str, dict] = {}
        self._results: deque[dict] = deque(maxlen=MAX_RESULTS)
        self._session: dict | None = None
        for name, handler, manager_only in (
            ("diag.state", self._state, False),
            ("diag.report", self._report, False),
            ("diag.collect", self._collect, True),
            ("diag.test", self._test, False),
            ("diag.ready", self._ready, False),
            ("diag.result", self._result, False),
            ("diag.failed", self._failed, False),
        ):
            service.register_action(name, handler, manager_only=manager_only)

    def _now_ms(self) -> int:
        return int(self._clock() * 1000)

    def _changed(self) -> None:
        self._service.bus.publish("diag.changed", {})

    def _online(self) -> dict[str, dict]:
        return {item["client_id"]: item for item in self._service.online_clients() if item.get("online")}

    # -- reports ------------------------------------------------------------
    def _report(self, client: PartyClient, payload: dict) -> dict:
        mtu = payload.get("mtu")
        report = {
            "server_ms": _number(payload.get("server_ms"), 60_000),
            "mtu": mtu if type(mtu) is int and 500 <= mtu <= 65535 else None,
            "local_address": valid_join_address(payload.get("local_address")),
            "time": self._now_ms(),
        }
        with self._lock:
            self._reports[client.client_id] = report
        self._changed()
        return {"ok": True, "message": "ok"}

    def _collect(self, _client: PartyClient, _payload: dict) -> dict:
        self._service.bus.publish("diag.collect", {"id": secrets.token_hex(8)})
        return {"ok": True, "message": "ok"}

    def _hints(self, devices: list[dict]) -> list[dict]:
        hints: list[dict] = []
        by_address: dict[str, list[str]] = {}
        for device in devices:
            address = device["address"] or device["local_address"]
            if device["online"] and address:
                by_address.setdefault(address, []).append(device["nickname"])
        for address, names in sorted(by_address.items()):
            if len(names) > 1:
                hints.append({"type": "duplicate_ip", "address": address, "names": names})
        for device in devices:
            if device["mtu"] and device["mtu"] < NORMAL_MTU:
                hints.append({"type": "low_mtu", "names": [device["nickname"]], "mtu": device["mtu"]})
        return hints

    def _state(self, client: PartyClient, _payload: dict) -> dict:
        manager = self._service.is_manager(client)
        everyone = self._service.online_clients()
        with self._lock:
            self._expire_locked()
            reports = dict(self._reports)
            results = list(reversed(self._results))
            running = None
            if self._session is not None:
                running = {key: self._session[key] for key in ("source", "target")}
        devices = []
        for item in everyone:
            report = reports.get(item["client_id"], {})
            device = {
                "client_id": item["client_id"],
                "nickname": item["nickname"],
                "online": bool(item.get("online")),
                "server": bool(item.get("admin")),
            }
            if manager or item["client_id"] == client.client_id:
                device.update(
                    address=self._service.address_of(item["client_id"]),
                    local_address=report.get("local_address", ""),
                    server_ms=report.get("server_ms"),
                    mtu=report.get("mtu"),
                    reported=report.get("time", 0),
                )
            devices.append(device)
        return {
            "ok": True,
            "message": "ok",
            "can_manage": manager,
            "client_id": client.client_id,
            "devices": devices,
            "hints": self._hints(devices) if manager else [],
            "results": [r for r in results if manager or client.client_id in (r["source"], r["target"])],
            "running": running,
        }

    # -- peer tests ---------------------------------------------------------
    def _expire_locked(self) -> None:
        if self._session is not None and self._clock() - self._session["started"] > SESSION_SECONDS:
            self._finish_locked({"ok": False, "reason": "timeout"})

    def _finish_locked(self, outcome: dict) -> None:
        session = self._session
        assert session is not None
        self._results.append(
            {
                "source": session["source"],
                "target": session["target"],
                "source_name": session["source_name"],
                "target_name": session["target_name"],
                "time": self._now_ms(),
                **outcome,
            }
        )
        self._session = None

    def _test(self, client: PartyClient, payload: dict) -> dict:
        source = payload.get("source") or client.client_id
        target = payload.get("target")
        throughput = payload.get("throughput", True)
        if not isinstance(source, str) or not isinstance(target, str) or not isinstance(throughput, bool):
            return {"ok": False, "message": "party_action_invalid"}
        if source != client.client_id and not self._service.is_manager(client):
            return {"ok": False, "message": "party_manager_required"}
        online = self._online()
        if source == target or source not in online or target not in online:
            return {"ok": False, "message": "party_diag_peer_unavailable"}
        # The server's party port is taken, so the other side listens on it.
        listener = source if online[target].get("admin") else target
        connector = target if listener == source else source
        listener_address = self._service.address_of(listener)
        if not listener_address:
            return {"ok": False, "message": "party_diag_peer_unavailable"}
        with self._lock:
            self._expire_locked()
            if self._session is not None:
                return {"ok": False, "message": "party_diag_busy"}
            session = self._session = {
                "id": secrets.token_hex(8),
                "token": secrets.token_hex(16),
                "started": self._clock(),
                "source": source,
                "target": target,
                "source_name": online[source]["nickname"],
                "target_name": online[target]["nickname"],
                "listener": listener,
                "connector": connector,
                "listener_address": listener_address,
                "seconds": TEST_SECONDS if throughput else 0,
                "ready": False,
            }
        self._service.bus.publish(
            "diag.listen",
            {
                "id": session["id"],
                "for": listener,
                "token": session["token"],
                # Empty means the server machine; the listener knows its address.
                "peer": self._service.address_of(connector),
            },
            audience={listener},
        )
        self._changed()
        return {"ok": True, "message": "ok", "id": session["id"]}

    def _session_locked(self, payload: dict, client: PartyClient, *roles: str) -> dict:
        self._expire_locked()
        session = self._session
        if (
            session is None
            or session["id"] != payload.get("id")
            or client.client_id not in [session[role] for role in roles]
        ):
            raise ValueError("party_diag_session_unknown")
        return session

    def _ready(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            session = self._session_locked(payload, client, "listener")
            if session["ready"]:
                return {"ok": True, "message": "ok"}
            session["ready"] = True
            # The listener answers on its party listener, which holds the port (LLNG-410).
            session["shared"] = payload.get("shared") is True
        self._service.bus.publish(
            "diag.connect",
            {
                "id": session["id"],
                "for": session["connector"],
                "token": session["token"],
                "address": session["listener_address"],
                "seconds": session["seconds"],
                "shared": session["shared"],
            },
            audience={session["connector"]},
        )
        return {"ok": True, "message": "ok"}

    def _result(self, client: PartyClient, payload: dict) -> dict:
        values = [_number(payload.get(key), 1_000_000) for key in ("latency_ms", "up_mbit", "down_mbit")]
        if any(value is None for value in values):
            return {"ok": False, "message": "party_action_invalid"}
        latency, up, down = values
        with self._lock:
            session = self._session_locked(payload, client, "connector")
            # "Up" is always from the source towards the target.
            if session["connector"] != session["source"]:
                up, down = down, up
            self._finish_locked(
                {"ok": True, "latency_ms": latency, "up_mbit": up, "down_mbit": down,
                 "throughput": bool(session["seconds"])}
            )
        self._changed()
        return {"ok": True, "message": "ok"}

    def _failed(self, client: PartyClient, payload: dict) -> dict:
        reason = payload.get("reason")
        if reason not in FAILURES:
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            self._session_locked(payload, client, "listener", "connector")
            self._finish_locked({"ok": False, "reason": reason})
        self._changed()
        return {"ok": True, "message": "ok"}
