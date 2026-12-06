"""LAN party client identities and per-client access tokens (server side)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import tempfile
import threading
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

CLIENT_ID_PATTERN = re.compile(r"^(?:[A-Z2-7]{7}-){7}[A-Z2-7]{7}$")
TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9_-]{32,128}$")
NICKNAME_MAX_LENGTH = 32
# Pairing runs over UDP and a client may receive the reply to an earlier retry,
# so the newest few tokens of one client stay valid instead of only the last.
TOKENS_PER_CLIENT = 3


def normalize_nickname(value: object) -> str:
    """Return a display-safe nickname or raise ``party_nickname_invalid``."""
    if not isinstance(value, str):
        raise ValueError("party_nickname_invalid")
    text = unicodedata.normalize("NFC", " ".join(value.split()))
    if not 1 <= len(text) <= NICKNAME_MAX_LENGTH:
        raise ValueError("party_nickname_invalid")
    if any(unicodedata.category(char) in {"Cc", "Cf", "Cs", "Co", "Cn"} for char in text):
        raise ValueError("party_nickname_invalid")
    return text


def default_nickname(client_id: str) -> str:
    return f"Player-{client_id[:4]}"


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


@dataclass(frozen=True)
class PartyClient:
    client_id: str
    nickname: str
    admin: bool = False

    def public(self) -> dict:
        return {
            "client_id": self.client_id,
            "nickname": self.nickname,
            "admin": self.admin,
        }


class PartyClientRegistry:
    """Persist paired party clients with hashed tokens and unique nicknames."""

    def __init__(
        self,
        storage: Path | None,
        *,
        admin_identity: Callable[[], PartyClient],
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._storage = storage
        self._admin_identity = admin_identity
        self._clock = clock
        self._lock = threading.Lock()
        self._clients: dict[str, dict] = {}
        self._token_index: dict[str, str] = {}
        self._load()

    def _load(self) -> None:
        if self._storage is None:
            return
        try:
            data = json.loads(self._storage.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return
        clients = data.get("clients") if isinstance(data, dict) else None
        if not isinstance(clients, dict):
            return
        for client_id, record in clients.items():
            if not isinstance(client_id, str) or not CLIENT_ID_PATTERN.fullmatch(client_id):
                continue
            if not isinstance(record, dict):
                continue
            hashes = [
                item
                for item in record.get("token_hashes", [])
                if isinstance(item, str) and re.fullmatch(r"[a-f0-9]{64}", item)
            ][-TOKENS_PER_CLIENT:]
            if not hashes:
                continue
            try:
                nickname = normalize_nickname(record.get("nickname", ""))
            except ValueError:
                nickname = ""
            self._clients[client_id] = {"token_hashes": hashes, "nickname": nickname}
            if record.get("blocked") is True:
                self._clients[client_id]["blocked"] = True
            for item in hashes:
                self._token_index[item] = client_id

    def _save_locked(self) -> None:
        if self._storage is None:
            return
        self._storage.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".party-clients-", dir=self._storage.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"version": 1, "clients": self._clients}, handle, separators=(",", ":"))
                handle.flush()
                os.fsync(handle.fileno())
            try:
                os.chmod(name, 0o600)
            except OSError:
                pass
            os.replace(name, self._storage)
        finally:
            Path(name).unlink(missing_ok=True)

    def issue(self, client_id: str) -> str:
        """Create a new token for a paired client; older tokens stay valid briefly."""
        if not CLIENT_ID_PATTERN.fullmatch(str(client_id or "")):
            raise ValueError("party_client_invalid")
        token = secrets.token_urlsafe(32)
        digest = _token_hash(token)
        with self._lock:
            record = self._clients.setdefault(client_id, {"token_hashes": [], "nickname": ""})
            record["token_hashes"].append(digest)
            for dropped in record["token_hashes"][:-TOKENS_PER_CLIENT]:
                self._token_index.pop(dropped, None)
            record["token_hashes"] = record["token_hashes"][-TOKENS_PER_CLIENT:]
            self._token_index[digest] = client_id
            self._save_locked()
        return token

    def authenticate(self, token: object) -> PartyClient | None:
        if not isinstance(token, str) or not TOKEN_PATTERN.fullmatch(token):
            return None
        with self._lock:
            client_id = self._token_index.get(_token_hash(token))
            if client_id is None or self._clients[client_id].get("blocked"):
                return None
            return self._client_locked(client_id)

    def _client_locked(self, client_id: str) -> PartyClient:
        nickname = self._clients[client_id].get("nickname") or default_nickname(client_id)
        return PartyClient(client_id=client_id, nickname=nickname)

    def get(self, client_id: str) -> PartyClient | None:
        with self._lock:
            if client_id not in self._clients or self._clients[client_id].get("blocked"):
                return None
            return self._client_locked(client_id)

    def set_nickname(self, client_id: str, value: object) -> PartyClient:
        nickname = normalize_nickname(value)
        key = nickname.casefold()
        admin = self._admin_identity()
        if client_id != admin.client_id and admin.nickname.casefold() == key:
            raise ValueError("party_nickname_taken")
        with self._lock:
            if client_id not in self._clients:
                raise ValueError("party_client_invalid")
            for other_id, record in self._clients.items():
                if other_id != client_id and str(record.get("nickname") or "").casefold() == key:
                    raise ValueError("party_nickname_taken")
            self._clients[client_id]["nickname"] = nickname
            self._save_locked()
            return self._client_locked(client_id)

    def revoke(self, client_id: str) -> bool:
        with self._lock:
            record = self._clients.pop(client_id, None)
            if record is None:
                return False
            for item in record["token_hashes"]:
                self._token_index.pop(item, None)
            self._save_locked()
            return True

    def set_blocked(self, client_id: str, blocked: bool) -> bool:
        """Lock a device out without dropping its tokens, so unblocking needs no pairing.

        Pairing again does not lift the block: it belongs to the device ID.
        """
        with self._lock:
            record = self._clients.get(client_id)
            if record is None:
                return False
            if blocked:
                record["blocked"] = True
            else:
                record.pop("blocked", None)
            self._save_locked()
            return True

    def devices(self) -> list[tuple[PartyClient, bool]]:
        """Every paired device with its blocked flag."""
        with self._lock:
            return [
                (self._client_locked(client_id), bool(self._clients[client_id].get("blocked")))
                for client_id in sorted(self._clients)
            ]

    def clients(self) -> list[PartyClient]:
        """Paired devices that may take part."""
        return [client for client, blocked in self.devices() if not blocked]
