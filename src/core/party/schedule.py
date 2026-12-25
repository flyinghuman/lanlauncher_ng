"""LAN party schedule (LLNG-425, LLNG-426, LLNG-427): a calendar of games and breaks, edited by admins.

The server keeps one plan, saved across restarts. Times are UTC epoch milliseconds; the
frontend shows them in local time. Entries may overlap (parallel games); lanes are a
display matter and are worked out by the frontend.
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Callable

from src.core.party.activity import TITLE_MAX_LENGTH
from src.core.party.identity import PartyClient
from src.core.party.service import PartyService
from src.core.party.vote import INSTALL_STATES, TimerFactory, _default_timer, _game_option

GRID_CHOICES = (120, 60, 30, 15)
REMIND_CHOICES = (0, 5, 10, 15, 30)
KINDS = ("game", "break", "food", "ceremony", "other")
MAX_ENTRIES = 300
MAX_SPAN_MS = 7 * 24 * 3600 * 1000
MAX_SHIFT_MINUTES = 720
MAX_INSTALL_GAMES = 100
NOTE_MAX_LENGTH = 500
MINUTE_MS = 60_000
# A start or reminder missed by more than this (server was down) is not announced late.
LATE_GRACE_MS = 90_000
# The timer wakes at least this often, so a clock jump never leaves an entry unannounced for long.
TICK_MAX_SECONDS = 30.0
COLOR_PATTERN = re.compile(r"^#[0-9a-fA-F]{6}$")
REF_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
ID_PATTERN = re.compile(r"^[0-9a-f]{16}$")
# A planned minigame ("glowtrail", "cards:skat"). Only the shape is checked: an entry must not be lost
# because a later version renamed or removed a minigame.
MINIGAME_PATTERN = re.compile(r"^[a-z]{1,20}(:[a-z]{1,20})?$")


def _int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _text(value: object, limit: int, *, multiline: bool = False) -> str | None:
    if not isinstance(value, str):
        return None
    kept = "".join(char for char in value if char >= " " or (multiline and char == "\n"))
    return (kept.strip() if multiline else " ".join(kept.split()))[:limit]


class PartySchedule:
    """One plan per server; the ticker that announces reminders and starts runs only while serving."""

    def __init__(
        self,
        service: PartyService,
        state_dir: Path | None,
        *,
        clock: Callable[[], float] = time.time,
        timer_factory: TimerFactory = _default_timer,
        ready_start: Callable[[dict], dict] | None = None,
    ) -> None:
        self._service = service
        self._clock = clock
        self._timer_factory = timer_factory
        self._ready_start = ready_start
        self._storage = state_dir / "party-schedule.json" if state_dir is not None else None
        self._lock = threading.RLock()
        self._active = False
        self._closed = False
        self._timer: threading.Timer | None = None
        self._settings = self._default_settings()
        self._entries: list[dict] = []
        # Entries already announced: kept on disk so a restart does not announce them twice.
        self._reminded: set[str] = set()
        self._started: set[str] = set()
        # client_id -> {game_id: install state}, what each device reported for the planned games
        self._install: dict[str, dict[str, str]] = {}
        self._load()
        service.add_offline_listener(self._offline)
        for name, handler, manager_only in (
            ("schedule.state", self._state, False),
            ("schedule.settings", self._set_settings, True),
            ("schedule.add", self._add, True),
            ("schedule.update", self._update, True),
            ("schedule.remove", self._remove, True),
            ("schedule.shift", self._shift, True),
            ("schedule.install_report", self._install_report, False),
        ):
            service.register_action(name, handler, manager_only=manager_only)

    # -- helpers --------------------------------------------------------------
    def _now_ms(self) -> int:
        return int(self._clock() * 1000)

    def _default_settings(self) -> dict:
        hour = 3600 * 1000
        start = self._now_ms() // hour * hour
        return {"start_ms": start, "end_ms": start + 12 * hour, "grid_minutes": 60, "remind_minutes": 10, "auto_ready": False}

    @staticmethod
    def _valid_settings(raw: dict, base: dict) -> dict:
        """Merge ``raw`` over ``base``; any bad value rejects the whole change."""
        merged = dict(base)
        for key in ("start_ms", "end_ms"):
            if key in raw:
                value = _int(raw[key])
                if value is None or value < 0:
                    raise ValueError("party_schedule_invalid")
                merged[key] = value - value % MINUTE_MS
        if "grid_minutes" in raw:
            if _int(raw["grid_minutes"]) not in GRID_CHOICES:
                raise ValueError("party_schedule_invalid")
            merged["grid_minutes"] = _int(raw["grid_minutes"])
        if "remind_minutes" in raw:
            if _int(raw["remind_minutes"]) not in REMIND_CHOICES:
                raise ValueError("party_schedule_invalid")
            merged["remind_minutes"] = _int(raw["remind_minutes"])
        if "auto_ready" in raw:
            if not isinstance(raw["auto_ready"], bool):
                raise ValueError("party_schedule_invalid")
            merged["auto_ready"] = raw["auto_ready"]
        if merged["end_ms"] <= merged["start_ms"] or merged["end_ms"] - merged["start_ms"] > MAX_SPAN_MS:
            raise ValueError("party_schedule_range")
        return merged

    def _snap(self, value: int, settings: dict | None = None) -> int:
        """Round to the grid, which starts at the plan's own start (so odd start minutes stay aligned)."""
        settings = settings or self._settings
        step = settings["grid_minutes"] * MINUTE_MS
        base = settings["start_ms"]
        return base + (value - base + step // 2) // step * step

    def _clean_entry(self, raw: dict, entry_id: str) -> dict:
        """Validate a whole entry (times are checked against the plan by the caller)."""
        start, end = _int(raw.get("start_ms")), _int(raw.get("end_ms"))
        kind = raw.get("kind", "game" if raw.get("game_id") else "other")
        if start is None or end is None or kind not in KINDS:
            raise ValueError("party_schedule_invalid")
        game_id, title = "", _text(raw.get("title", ""), TITLE_MAX_LENGTH)
        if kind == "game":
            # The game is optional: without one the entry is a free-text slot and every feature that
            # needs a game (start, join, install check, ready check, list highlight) is left out.
            raw_game = raw.get("game_id", "")
            if not isinstance(raw_game, str):
                raise ValueError("party_schedule_invalid")
            if raw_game.strip():
                option = _game_option({"game_id": raw_game, "title": raw.get("title") or ""})
                if option is None:
                    raise ValueError("party_schedule_invalid")
                game_id, title = option["game_id"], option["title"]
        # A minigame needs no installation, so it is kept apart from game_id and none of the features above apply.
        minigame = raw.get("minigame", "") if kind == "game" and not game_id else ""
        if not isinstance(minigame, str) or (minigame and not MINIGAME_PATTERN.fullmatch(minigame)):
            raise ValueError("party_schedule_invalid")
        if not title:
            raise ValueError("party_schedule_invalid")
        note = _text(raw.get("note", ""), NOTE_MAX_LENGTH, multiline=True)
        color = raw.get("color", "")
        tournament = raw.get("tournament_id", "")
        if note is None or not isinstance(color, str) or not isinstance(tournament, str):
            raise ValueError("party_schedule_invalid")
        if color and not COLOR_PATTERN.fullmatch(color):
            raise ValueError("party_schedule_invalid")
        if tournament and not REF_PATTERN.fullmatch(tournament):
            raise ValueError("party_schedule_invalid")
        return {
            "id": entry_id, "kind": kind, "game_id": game_id, "title": title, "note": note,
            "minigame": minigame, "color": color.lower(), "tournament_id": tournament, "start_ms": start, "end_ms": end,
        }

    def _in_range(self, entry: dict, settings: dict) -> bool:
        return settings["start_ms"] <= entry["start_ms"] < entry["end_ms"] <= settings["end_ms"]

    # -- persistence --------------------------------------------------------
    def _load(self) -> None:
        if self._storage is None:
            return
        try:
            data = json.loads(self._storage.read_text(encoding="utf-8"))
            settings = self._valid_settings(data["settings"], self._settings)
            entries = []
            for item in data["entries"]:
                try:
                    entry = self._clean_entry(item, str(item["id"]))
                except (ValueError, KeyError, TypeError):
                    continue  # one damaged entry must not cost the whole plan
                if self._in_range(entry, settings) and ID_PATTERN.fullmatch(entry["id"]):
                    entries.append(entry)
            reminded, started = set(map(str, data.get("reminded", []))), set(map(str, data.get("started", [])))
        except (OSError, UnicodeError, ValueError, KeyError, TypeError, AttributeError):
            return
        self._settings, self._entries = settings, entries[:MAX_ENTRIES]
        ids = {entry["id"] for entry in self._entries}
        self._reminded, self._started = reminded & ids, started & ids

    def _save_locked(self) -> None:
        if self._storage is None:
            return
        ids = {entry["id"] for entry in self._entries}
        self._reminded &= ids
        self._started &= ids
        temp = self._storage.with_name(self._storage.name + ".tmp")
        try:
            self._storage.parent.mkdir(parents=True, exist_ok=True)
            temp.write_text(
                json.dumps(
                    {
                        "settings": self._settings,
                        "entries": self._entries,
                        "reminded": sorted(self._reminded),
                        "started": sorted(self._started),
                    }
                ),
                encoding="utf-8",
            )
            os.replace(temp, self._storage)
        except OSError as exc:
            logging.getLogger(__name__).warning("party_schedule_save_failed error=%s", exc)

    def _changed_locked(self) -> None:
        self._entries.sort(key=lambda entry: (entry["start_ms"], entry["end_ms"], entry["id"]))
        self._save_locked()
        self._reschedule_locked()
        self._service.bus.publish("schedule.changed", {})

    # -- ticker ---------------------------------------------------------------
    def set_active(self, active: bool) -> None:
        """Announce reminders and starts only on the machine that serves the party."""
        with self._lock:
            if self._closed or self._active == active:
                return
            self._active = active
            self._reschedule_locked()

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._active = False
            self._reschedule_locked()

    def _next_due_locked(self) -> int | None:
        remind = self._settings["remind_minutes"] * MINUTE_MS
        due = []
        for entry in self._entries:
            if entry["id"] in self._started:
                continue
            due.append(entry["start_ms"])
            if remind and entry["id"] not in self._reminded:
                due.append(entry["start_ms"] - remind)
        return min(due) if due else None

    def _reschedule_locked(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        if not self._active or self._closed:
            return
        due = self._next_due_locked()
        if due is None:
            return
        delay = min(max((due - self._now_ms()) / 1000, 0.05), TICK_MAX_SECONDS)
        self._timer = self._timer_factory(delay, self._tick)
        self._timer.start()

    def _process_due_locked(self, now: int) -> tuple[list[tuple[str, dict]], list[dict]]:
        events: list[tuple[str, dict]] = []
        auto_ready: list[dict] = []
        remind = self._settings["remind_minutes"] * MINUTE_MS
        for entry in self._entries:
            entry_id, start = entry["id"], entry["start_ms"]
            if entry_id in self._started:
                continue
            if now >= start:
                self._started.add(entry_id)
                self._reminded.add(entry_id)
                if now - start <= LATE_GRACE_MS:
                    events.append(("schedule.started", {"entry": dict(entry)}))
                    if entry["kind"] == "game" and entry["game_id"] and self._settings["auto_ready"]:
                        auto_ready.append(dict(entry))
            elif remind and entry_id not in self._reminded and now >= start - remind:
                self._reminded.add(entry_id)
                minutes = max(1, -(-(start - now) // MINUTE_MS))
                events.append(("schedule.reminder", {"entry": dict(entry), "minutes": minutes}))
        return events, auto_ready

    def _tick(self) -> None:
        with self._lock:
            if not self._active or self._closed:
                return
            self._timer = None
            events, auto_ready = self._process_due_locked(self._now_ms())
            if events:
                self._save_locked()
            self._reschedule_locked()
        for name, data in events:
            self._service.bus.publish(name, data)
        for entry in auto_ready:
            self._auto_ready(entry)

    def _auto_ready(self, entry: dict) -> None:
        if self._ready_start is None:
            return
        try:
            result = self._ready_start({"game_id": entry["game_id"], "title": entry["title"]})
        except Exception as exc:  # noqa: BLE001 - a failing ready check must not stop the ticker
            logging.getLogger(__name__).warning("party_schedule_ready_failed error=%s", type(exc).__name__)
            return
        # "party_ready_active": another check is open; the players are already being asked.
        if not result.get("ok") and result.get("message") != "party_ready_active":
            logging.getLogger(__name__).warning("party_schedule_ready_failed message=%s", result.get("message"))

    # -- install reports --------------------------------------------------------
    def _offline(self, client_id: str) -> None:
        with self._lock:
            known = self._install.pop(client_id, None) is not None
        if known:
            self._service.bus.publish("schedule.install", {})

    def _install_report(self, client: PartyClient, payload: dict) -> dict:
        states = payload.get("states")
        if not isinstance(states, dict) or len(states) > MAX_INSTALL_GAMES:
            return {"ok": False, "message": "party_action_invalid"}
        clean: dict[str, str] = {}
        for game_id, state in states.items():
            option = _game_option({"game_id": game_id})
            if option is None or state not in INSTALL_STATES:
                return {"ok": False, "message": "party_action_invalid"}
            clean[option["game_id"]] = state
        with self._lock:
            if self._install.get(client.client_id) == clean:
                return {"ok": True, "message": "ok"}
            self._install[client.client_id] = clean
        self._service.bus.publish("schedule.install", {})
        return {"ok": True, "message": "ok"}

    def _install_view_locked(self) -> dict:
        view = {}
        for game_id in sorted({entry["game_id"] for entry in self._entries if entry["game_id"]}):
            reported = [states[game_id] for states in self._install.values() if game_id in states]
            view[game_id] = {"installed": reported.count("installed"), "total": len(reported)}
        return view

    # -- actions ------------------------------------------------------------
    def _state(self, client: PartyClient, _payload: dict) -> dict:
        now = self._now_ms()
        with self._lock:
            entries = [dict(entry) for entry in self._entries]
            settings = dict(self._settings)
            install = self._install_view_locked()
        upcoming = [entry for entry in entries if entry["start_ms"] > now]
        return {
            "ok": True,
            "message": "ok",
            "can_manage": self._service.is_manager(client),
            "settings": settings,
            "entries": entries,
            "now_ms": now,
            "current": [entry["id"] for entry in entries if entry["start_ms"] <= now < entry["end_ms"]],
            "next": upcoming[0]["id"] if upcoming else "",
            "install": install,
        }

    def _set_settings(self, _client: PartyClient, payload: dict) -> dict:
        with self._lock:
            settings = self._valid_settings(payload, self._settings)
            if any(not self._in_range(entry, settings) for entry in self._entries):
                raise ValueError("party_schedule_range")
            self._settings = settings
            self._changed_locked()
        return {"ok": True, "message": "ok"}

    def _fit(self, entry: dict, *, snap_start: bool = True, snap_end: bool = True) -> dict:
        """Snap the times that are new to the grid and make sure the entry lies inside the plan."""
        if snap_start:
            entry["start_ms"] = self._snap(entry["start_ms"])
        if snap_end:
            entry["end_ms"] = self._snap(entry["end_ms"])
        if entry["end_ms"] <= entry["start_ms"]:
            raise ValueError("party_schedule_invalid")
        if not self._in_range(entry, self._settings):
            raise ValueError("party_schedule_range")
        return entry

    def _add(self, _client: PartyClient, payload: dict) -> dict:
        with self._lock:
            if len(self._entries) >= MAX_ENTRIES:
                raise ValueError("party_schedule_full")
            entry = self._fit(self._clean_entry(payload, secrets.token_hex(8)))
            self._entries.append(entry)
            self._changed_locked()
        return {"ok": True, "message": "ok", "id": entry["id"]}

    def _find_locked(self, payload: dict) -> dict:
        entry = next((item for item in self._entries if item["id"] == payload.get("id")), None)
        if entry is None:
            raise ValueError("party_schedule_not_found")
        return entry

    def _update(self, _client: PartyClient, payload: dict) -> dict:
        with self._lock:
            current = self._find_locked(payload)
            merged = {**current, **{key: value for key, value in payload.items() if key != "id"}}
            if merged.get("kind") != "game":
                merged["game_id"] = ""
            # The editor sends both times with every save. A time that did not change stays as it is:
            # after a delay (not a grid multiple) or a grid change, editing a note must not move the entry.
            fitted = self._clean_entry(merged, current["id"])
            fitted = self._fit(
                fitted, snap_start=fitted["start_ms"] != current["start_ms"], snap_end=fitted["end_ms"] != current["end_ms"]
            )
            if (fitted["start_ms"], fitted["kind"]) != (current["start_ms"], current["kind"]):
                # Moved to another time: announce it again.
                self._reminded.discard(current["id"])
                self._started.discard(current["id"])
            current.clear()
            current.update(fitted)
            self._changed_locked()
        return {"ok": True, "message": "ok"}

    def _remove(self, _client: PartyClient, payload: dict) -> dict:
        with self._lock:
            self._entries.remove(self._find_locked(payload))
            self._changed_locked()
        return {"ok": True, "message": "ok"}

    def _shift(self, _client: PartyClient, payload: dict) -> dict:
        """Delay everything that starts at or after ``from_ms`` (the plan has slipped)."""
        from_ms, minutes = _int(payload.get("from_ms")), _int(payload.get("minutes"))
        if from_ms is None or minutes is None or minutes == 0 or abs(minutes) > MAX_SHIFT_MINUTES:
            raise ValueError("party_schedule_invalid")
        delta = minutes * MINUTE_MS
        with self._lock:
            moved = [entry for entry in self._entries if entry["start_ms"] >= from_ms]
            if not moved:
                return {"ok": True, "message": "ok", "moved": 0}
            if delta < 0 and min(entry["start_ms"] for entry in moved) + delta < self._settings["start_ms"]:
                raise ValueError("party_schedule_range")
            settings = dict(self._settings)
            if delta > 0:
                settings["end_ms"] = max(settings["end_ms"], max(entry["end_ms"] for entry in moved) + delta)
                if settings["end_ms"] - settings["start_ms"] > MAX_SPAN_MS:
                    raise ValueError("party_schedule_range")
            for entry in moved:
                entry["start_ms"] += delta
                entry["end_ms"] += delta
                self._reminded.discard(entry["id"])
                self._started.discard(entry["id"])
            self._settings = settings
            self._changed_locked()
        return {"ok": True, "message": "ok", "moved": len(moved)}


def export_ics(entries: list[dict], *, stamp_ms: int, name: str = "LAN party") -> str:
    """The plan as an iCalendar file (RFC 5545): UTC times, folded lines, escaped text."""

    def escape(value: str) -> str:
        return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")

    def stamp(value: int) -> str:
        return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(value / 1000))

    def fold(line: str) -> list[str]:
        # Lines are limited to 75 octets, continuation lines start with one space.
        data, parts = line.encode("utf-8"), []
        limit = 75
        while len(data) > limit:
            cut = limit
            while cut > 0 and (data[cut] & 0xC0) == 0x80:  # never split a UTF-8 character
                cut -= 1
            parts.append(data[:cut].decode("utf-8"))
            data, limit = data[cut:], 74
        parts.append(data.decode("utf-8"))
        return [parts[0]] + [" " + part for part in parts[1:]]

    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//LANLauncherNG//Schedule//EN", "CALSCALE:GREGORIAN",
             f"X-WR-CALNAME:{escape(name)}"]
    for entry in entries:
        lines += [
            "BEGIN:VEVENT",
            f"UID:{entry['id']}@lanlauncherng",
            f"DTSTAMP:{stamp(stamp_ms)}",
            f"DTSTART:{stamp(entry['start_ms'])}",
            f"DTEND:{stamp(entry['end_ms'])}",
            f"SUMMARY:{escape(entry['title'])}",
        ]
        if entry.get("note"):
            lines.append(f"DESCRIPTION:{escape(entry['note'])}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "".join(part + "\r\n" for line in lines for part in fold(line))
