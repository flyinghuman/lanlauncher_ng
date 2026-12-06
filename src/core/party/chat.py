"""LAN party chat and admin announcements (LLNG-339)."""

from __future__ import annotations

import json
import os
import secrets
import tempfile
import threading
import time
import unicodedata
from collections import deque
from pathlib import Path
from typing import Callable

from src.core.party.identity import CLIENT_ID_PATTERN, PartyClient
from src.core.party.service import PartyService, RateLimiter

CHAT_TEXT_MAX_LENGTH = 500
ANNOUNCEMENT_TEXT_MAX_LENGTH = 300
CHAT_HISTORY_SIZE = 200
ANNOUNCEMENT_HISTORY_SIZE = 20
ANNOUNCEMENT_LEVELS = ("info", "important")
_MAX_LINES = 10


def normalize_message(value: object, max_length: int) -> str:
    """Return trimmed message text or raise ``party_chat_text_invalid``.

    Newlines are kept (at most ten lines); every other control or format
    character is rejected so messages cannot spoof layout or direction.
    """
    if not isinstance(value, str):
        raise ValueError("party_chat_text_invalid")
    lines = [" ".join(line.split()) for line in value.replace("\r\n", "\n").split("\n")]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    text = unicodedata.normalize("NFC", "\n".join(lines))
    if not 1 <= len(text) <= max_length or len(lines) > _MAX_LINES:
        raise ValueError("party_chat_text_invalid")
    if any(
        char != "\n" and unicodedata.category(char) in {"Cc", "Cf", "Cs", "Co", "Cn"}
        for char in text
    ):
        raise ValueError("party_chat_text_invalid")
    return text


class PartyChat:
    """Keep chat and announcement history on the server and broadcast changes."""

    def __init__(
        self,
        service: PartyService,
        storage: Path | None,
        *,
        clock: Callable[[], float] = time.time,
        rate_limiter: RateLimiter | None = None,
    ) -> None:
        self._service = service
        self._storage = storage
        self._clock = clock
        # Stricter than the listener-wide limit: chat floods are visible to everyone.
        self._limiter = rate_limiter or RateLimiter(rate_per_second=1.0, burst=5.0)
        self._lock = threading.Lock()
        self._messages: deque[dict] = deque(maxlen=CHAT_HISTORY_SIZE)
        self._announcements: deque[dict] = deque(maxlen=ANNOUNCEMENT_HISTORY_SIZE)
        self._muted: set[str] = set()
        self._load()
        service.register_action("chat.send", self._send)
        service.register_action("chat.history", self._history)
        service.register_action("chat.delete", self._delete, manager_only=True)
        service.register_action("chat.mute", self._mute, manager_only=True)
        service.register_action("announcement.send", self._announce, manager_only=True)

    # -- persistence --------------------------------------------------------
    def _load(self) -> None:
        if self._storage is None:
            return
        try:
            data = json.loads(self._storage.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return
        for item in data.get("messages", []) if isinstance(data.get("messages"), list) else []:
            message = self._valid_record(item, CHAT_TEXT_MAX_LENGTH)
            if message is not None:
                self._messages.append(message)
        for item in data.get("announcements", []) if isinstance(data.get("announcements"), list) else []:
            announcement = self._valid_record(item, ANNOUNCEMENT_TEXT_MAX_LENGTH)
            if announcement is not None and item.get("level") in ANNOUNCEMENT_LEVELS:
                self._announcements.append({**announcement, "level": item["level"]})
        muted = data.get("muted")
        if isinstance(muted, list):
            self._muted = {item for item in muted if isinstance(item, str) and CLIENT_ID_PATTERN.fullmatch(item)}

    @staticmethod
    def _valid_record(item: object, max_length: int) -> dict | None:
        if not isinstance(item, dict):
            return None
        try:
            text = normalize_message(item.get("text"), max_length)
        except ValueError:
            return None
        record_id, client_id, nickname, ts = (
            item.get("id"),
            item.get("client_id"),
            item.get("nickname"),
            item.get("ts"),
        )
        if not isinstance(record_id, str) or len(record_id) != 16:
            return None
        if not isinstance(client_id, str) or not CLIENT_ID_PATTERN.fullmatch(client_id):
            return None
        if not isinstance(nickname, str) or not nickname or type(ts) is not int:
            return None
        return {
            "id": record_id,
            "client_id": client_id,
            "nickname": nickname[:32],
            "admin": bool(item.get("admin")),
            "text": text,
            "ts": ts,
        }

    def _save_locked(self) -> None:
        if self._storage is None:
            return
        self._storage.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".party-chat-", dir=self._storage.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "version": 1,
                        "messages": list(self._messages),
                        "announcements": list(self._announcements),
                        "muted": sorted(self._muted),
                    },
                    handle,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
            os.replace(name, self._storage)
        finally:
            Path(name).unlink(missing_ok=True)

    # -- actions ------------------------------------------------------------
    def _record(self, client: PartyClient, text: str) -> dict:
        return {
            "id": secrets.token_hex(8),
            "client_id": client.client_id,
            "nickname": client.nickname,
            "admin": client.admin,
            "text": text,
            "ts": int(self._clock() * 1000),
        }

    def _send(self, client: PartyClient, payload: dict) -> dict:
        text = normalize_message(payload.get("text"), CHAT_TEXT_MAX_LENGTH)
        with self._lock:
            if client.client_id in self._muted and not self._service.is_manager(client):
                return {"ok": False, "message": "party_chat_muted"}
        if not self._limiter.allow(client.client_id):
            return {"ok": False, "message": "party_chat_rate_limited"}
        message = self._record(client, text)
        with self._lock:
            self._messages.append(message)
            self._save_locked()
        self._service.bus.publish("chat.message", message)
        return {"ok": True, "message": "ok", "chat_message": message}

    def _history(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            return {
                "ok": True,
                "message": "ok",
                "messages": list(self._messages),
                "announcements": list(self._announcements),
                "muted": sorted(self._muted),
                "self_muted": client.client_id in self._muted,
            }

    def _delete(self, _client: PartyClient, payload: dict) -> dict:
        message_id = payload.get("message_id")
        with self._lock:
            remaining = [item for item in self._messages if item["id"] != message_id]
            if len(remaining) == len(self._messages):
                return {"ok": False, "message": "party_chat_message_unknown"}
            self._messages = deque(remaining, maxlen=CHAT_HISTORY_SIZE)
            self._save_locked()
        self._service.bus.publish("chat.deleted", {"id": message_id})
        return {"ok": True, "message": "ok"}

    def _mute(self, actor: PartyClient, payload: dict) -> dict:
        client_id = payload.get("client_id")
        muted = payload.get("muted")
        if not isinstance(muted, bool) or not isinstance(client_id, str):
            return {"ok": False, "message": "party_action_invalid"}
        target = self._service.resolve(client_id)
        if target is None or target.admin:
            return {"ok": False, "message": "party_client_invalid"}
        # Admin logins cannot silence each other; only the server can.
        if muted and not actor.admin and self._service.is_manager(target):
            return {"ok": False, "message": "party_admin_required"}
        with self._lock:
            if muted:
                self._muted.add(client_id)
            else:
                self._muted.discard(client_id)
            self._save_locked()
        self._service.bus.publish("chat.muted", {"client_id": client_id, "muted": muted})
        return {"ok": True, "message": "ok"}

    def _announce(self, client: PartyClient, payload: dict) -> dict:
        text = normalize_message(payload.get("text"), ANNOUNCEMENT_TEXT_MAX_LENGTH)
        level = payload.get("level", "info")
        if level not in ANNOUNCEMENT_LEVELS:
            return {"ok": False, "message": "party_action_invalid"}
        announcement = {**self._record(client, text), "level": level}
        with self._lock:
            self._announcements.append(announcement)
            self._save_locked()
        self._service.bus.publish("announcement.posted", announcement)
        return {"ok": True, "message": "ok", "announcement": announcement}
