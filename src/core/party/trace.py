"""Client debugging switched on from the server (LLNG-409).

A LAN problem that shows on one machine only (late chat, a game that lags)
cannot be found from the server's own log. With debugging switched on, every
connected launcher collects extended log lines about its party connection
(how long each action took and which way it went, what its event streams do,
a probe that times the way to the server and back, and what its window
measures) and sends them to the server, which writes one file per device.

Lines name actions, never their contents: no chat text, no passwords.
"""

from __future__ import annotations

import logging
import re
import secrets
import threading
import time
from collections import deque
from pathlib import Path
from typing import Callable

from src.core.party.identity import PartyClient
from src.core.party.service import PartyService

MAX_LINE_CHARS = 400
MAX_REPORT_LINES = 200
MAX_FILE_BYTES = 8 * 1024 * 1024
BUFFER_LINES = 4000
FLUSH_SECONDS = 3.0
PROBE_SECONDS = 5.0
PROBE_LOST_SECONDS = 10.0
SLOW_ACTION_MS = 100.0
# Sent with every action when debugging is on would be a flood: these are timed
# only when they are slow.
FREQUENT_ACTIONS = re.compile(r"\.(input|update|state|rooms|tick|steer|aim)$")
_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")


def clean_line(value: object) -> str:
    return _CONTROL.sub(" ", str(value))[:MAX_LINE_CHARS]


class PartyTrace:
    """Server side: the switch, and the files the clients' lines go to."""

    def __init__(self, service: PartyService, state_dir: Path, *, wall: Callable[[], float] = time.time) -> None:
        self._service = service
        self._dir = Path(state_dir) / "party-debug"
        self._wall = wall
        self._lock = threading.Lock()
        self._enabled = False
        self._full: set[str] = set()
        service.register_action("debug.state", self._state)
        service.register_action("debug.set", self._set, manager_only=True)
        service.register_action("debug.report", self._report)
        service.register_action("debug.echo", self._echo)

    @property
    def enabled(self) -> bool:
        with self._lock:
            return self._enabled

    def _state(self, client: PartyClient, _payload: dict) -> dict:
        result = {"ok": True, "message": "ok", "enabled": self.enabled, "can_manage": self._service.is_manager(client)}
        if client.admin:  # the server itself: where the files are, and how many
            result["folder"] = str(self._dir)
            result["files"] = self.files()
        return result

    def files(self) -> list[dict]:
        try:
            found = sorted(self._dir.glob("*.log"))
        except OSError:
            return []
        result = []
        for path in found:
            try:
                result.append({"name": path.name, "bytes": path.stat().st_size})
            except OSError:
                continue
        return result

    def _set(self, client: PartyClient, payload: dict) -> dict:
        enabled = payload.get("enabled")
        if not isinstance(enabled, bool):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            changed = self._enabled != enabled
            self._enabled = enabled
            self._full.clear()
        if changed:
            logging.getLogger(__name__).info("party_debug_switched enabled=%s by=%s", enabled, client.client_id[:8])
            self._service.bus.publish("debug.state", {"enabled": enabled})
        return {"ok": True, "message": "ok", "enabled": enabled}

    def _path(self, client: PartyClient) -> Path:
        name = _UNSAFE.sub("_", client.nickname).strip("._")[:24] or "device"
        return self._dir / f"{re.sub(r'[^A-Za-z0-9]', '', client.client_id)[:8]}-{name}.log"

    def _report(self, client: PartyClient, payload: dict) -> dict:
        lines = payload.get("lines")
        if not isinstance(lines, list) or len(lines) > MAX_REPORT_LINES or not all(isinstance(line, str) for line in lines):
            return {"ok": False, "message": "party_action_invalid"}
        if not self.enabled:
            return {"ok": True, "message": "ok", "enabled": False}
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(self._wall()))
        text = "".join(f"{stamp} {clean_line(line)}\n" for line in lines)
        path = self._path(client)
        with self._lock:
            try:
                self._dir.mkdir(parents=True, exist_ok=True)
                size = path.stat().st_size if path.exists() else 0
                if size + len(text) > MAX_FILE_BYTES:
                    # One device must not fill the server's disk; the first megabytes tell the story.
                    if path.name not in self._full:
                        self._full.add(path.name)
                        with path.open("a", encoding="utf-8") as handle:
                            handle.write(f"{stamp} file_full further lines are dropped\n")
                    return {"ok": True, "message": "ok", "enabled": True}
                with path.open("a", encoding="utf-8") as handle:
                    handle.write(text)
            except OSError as exc:
                logging.getLogger(__name__).warning("party_debug_write_failed error=%s", type(exc).__name__)
                return {"ok": False, "message": "party_action_failed"}
        return {"ok": True, "message": "ok", "enabled": True}

    def _echo(self, client: PartyClient, payload: dict) -> dict:
        """The probe: answered at once, and sent back once more over the event stream."""
        nonce = payload.get("nonce")
        if not isinstance(nonce, str) or not re.fullmatch(r"[a-f0-9]{8,32}", nonce):
            return {"ok": False, "message": "party_action_invalid"}
        if self.enabled:
            self._service.bus.publish("debug.echo", {"nonce": nonce}, audience={client.client_id})
        return {"ok": True, "message": "ok", "enabled": self.enabled}


class _LogTap(logging.Handler):
    """Copies the party log lines of this launcher into the collector."""

    def __init__(self, collector: "TraceCollector") -> None:
        super().__init__(logging.INFO)
        self._collector = collector

    def emit(self, record: logging.LogRecord) -> None:
        if record.name == __name__:
            return
        try:
            self._collector.add("log", level=record.levelname, text=record.getMessage())
        except Exception:  # noqa: BLE001 - logging must never fail the caller
            return


class TraceCollector:
    """Client side: collects lines while the server asks for them and sends them there."""

    def __init__(self, send: Callable[[str, dict], dict], *, about: Callable[[], dict] | None = None,
                 state: Callable[[], dict] | None = None, clock: Callable[[], float] = time.monotonic, wall: Callable[[], float] = time.time,
                 start_thread: bool = True) -> None:
        self._send = send
        self._about = about or (lambda: {})
        self._state = state or (lambda: {})
        self._clock = clock
        self._wall = wall
        self._lock = threading.Lock()
        self._lines: deque[str] = deque(maxlen=BUFFER_LINES)
        self._dropped = 0
        self._enabled = False
        self._probes: dict[str, float] = {}
        self._tap = _LogTap(self)
        self._stop = threading.Event()
        self._wake = threading.Event()
        if start_thread:
            threading.Thread(target=self._run, daemon=True, name="party-debug").start()

    @property
    def enabled(self) -> bool:
        with self._lock:
            return self._enabled

    def close(self) -> None:
        self._stop.set()
        self._wake.set()
        logging.getLogger("src.core.party").removeHandler(self._tap)

    def set_enabled(self, enabled: bool) -> None:
        with self._lock:
            if self._enabled == bool(enabled):
                return
            self._enabled = bool(enabled)
            if not enabled:
                self._lines.clear()
                self._probes.clear()
        party_log = logging.getLogger("src.core.party")
        if enabled:
            party_log.addHandler(self._tap)
            self.add("start", **self._about())
        else:
            party_log.removeHandler(self._tap)
        self._wake.set()

    def add(self, kind: str, **fields: object) -> None:
        with self._lock:
            if not self._enabled:
                return
            if len(self._lines) == self._lines.maxlen:
                self._dropped += 1
            # The device's own clock in milliseconds: the server stamps arrival, this orders the lines.
            stamp = f"{self._wall() % 86400:09.3f}"
            parts = " ".join(f"{key}={clean_line(value).replace(' ', '_') if key != 'text' else clean_line(value)}"
                             for key, value in fields.items())
            self._lines.append(clean_line(f"{stamp} {kind} {parts}"))

    def action(self, name: str, route: str, seconds: float, result: object) -> None:
        """One action of the window: where it went and how long this launcher waited for it."""
        if not self.enabled:
            return
        ms = seconds * 1000
        if FREQUENT_ACTIONS.search(name) and ms < SLOW_ACTION_MS:
            return
        ok = isinstance(result, dict) and result.get("ok")
        self.add("action", name=name, route=route, ms=f"{ms:.1f}",
                 result="ok" if ok else (result.get("message") if isinstance(result, dict) else "none"))

    # -- the probe: to the server and back, as an answer and as an event --------
    def probe(self) -> None:
        nonce = secrets.token_hex(8)
        self.add("state", **self._state())
        started = self._clock()
        with self._lock:
            for old, since in list(self._probes.items()):
                if started - since > PROBE_LOST_SECONDS:
                    del self._probes[old]
                    self._lines.append(clean_line(f"{self._wall() % 86400:09.3f} probe_event_lost nonce={old}"))
            self._probes[nonce] = started
        result = self._send("debug.echo", {"nonce": nonce})
        self.add("probe_answer", nonce=nonce, ms=f"{(self._clock() - started) * 1000:.1f}",
                 result="ok" if isinstance(result, dict) and result.get("ok") else str((result or {}).get("message")))
        if isinstance(result, dict) and result.get("ok") and result.get("enabled") is False:
            self.set_enabled(False)

    def echoed(self, nonce: object) -> None:
        with self._lock:
            started = self._probes.pop(nonce, None) if isinstance(nonce, str) else None
        if started is not None:
            self.add("probe_event", nonce=nonce, ms=f"{(self._clock() - started) * 1000:.1f}")

    def flush(self) -> bool:
        """Send what is collected; False when the server did not take it (kept for the next try)."""
        while True:
            with self._lock:
                if not self._enabled or not self._lines:
                    return True
                batch = [self._lines.popleft() for _ in range(min(MAX_REPORT_LINES - 1, len(self._lines)))]
                if self._dropped:
                    batch.append(f"dropped lines={self._dropped}")
                    self._dropped = 0
            result = self._send("debug.report", {"lines": batch})
            if not (isinstance(result, dict) and result.get("ok")):
                with self._lock:
                    self._lines.extendleft(reversed(batch))
                return False
            if result.get("enabled") is False:
                self.set_enabled(False)
                return True

    def _run(self) -> None:
        last_probe = 0.0
        while not self._stop.is_set():
            self._wake.wait(FLUSH_SECONDS)
            self._wake.clear()
            if self._stop.is_set() or not self.enabled:
                continue
            try:
                if self._clock() - last_probe >= PROBE_SECONDS:
                    last_probe = self._clock()
                    self.probe()
                self.flush()
            except Exception:  # noqa: BLE001 - debugging must not take the launcher down
                continue
