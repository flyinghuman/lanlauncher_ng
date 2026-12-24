"""Global LAN party admin password that grants clients management rights (LLNG-368).

The server machine always has these rights. A client gets them by entering the
password and keeps them until it logs out or the password changes. Actions that
concern the server machine itself (passwords, storage folder, revoking devices)
stay ``admin_only`` and are not granted here.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable

from src.core.party.food import hash_password, verify_password
from src.core.party.identity import CLIENT_ID_PATTERN, PartyClient
from src.core.party.service import PartyService

PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 64
LOGIN_MAX_FAILURES = 5
LOGIN_MAX_FAILURES_TOTAL = 30
LOGIN_LOCKOUT_SECONDS = 300


class PartyAdmin:
    """Password record and the clients that logged in with it, persisted on the server."""

    def __init__(
        self,
        service: PartyService,
        state_dir: Path | None,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._service = service
        self._clock = clock
        self._storage = state_dir / "party-admin.json" if state_dir is not None else None
        self._lock = threading.RLock()
        self._failures: dict[str, tuple[int, float]] = {}
        self._total_failures: tuple[int, float] = (0, 0.0)
        # No default password: these rights delete other people's data.
        self._password: dict | None = None
        self._admins: set[str] = set()
        # Set by kids mode (LLNG-475): a child's device gets no rights.
        self.is_child: Callable[[str], bool] = lambda _client_id: False
        self._load()
        for name, handler, admin_only in (
            ("admin.state", self._get_state, False),
            ("admin.login", self._login, False),
            ("admin.logout", self._logout, False),
        ):
            service.register_action(name, handler, admin_only=admin_only)
        service.register_action("admin.set_password", self._set_password, server_admin=True)
        service.add_manager_source(self.has_rights)
        service.add_presence_extension(lambda client_id: {"manager": self.has_rights(client_id)})
        service.add_revoke_listener(self._forget)

    def _load(self) -> None:
        if self._storage is None:
            return
        try:
            data = json.loads(self._storage.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return
        password = data.get("password")
        if not isinstance(password, dict) or not {"salt", "hash", "iterations"} <= set(password):
            return
        self._password = password
        admins = data.get("admins")
        if isinstance(admins, list):
            self._admins = {item for item in admins if isinstance(item, str) and CLIENT_ID_PATTERN.fullmatch(item)}

    def _save_locked(self) -> None:
        if self._storage is None:
            return
        self._storage.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".party-admin-", dir=self._storage.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"password": self._password, "admins": sorted(self._admins)}, handle)
                handle.flush()
                os.fsync(handle.fileno())
            try:
                os.chmod(name, 0o600)
            except OSError:
                pass
            os.replace(name, self._storage)
        finally:
            Path(name).unlink(missing_ok=True)

    def bootstrap_password(self, password: str) -> bool:
        """Set the first password of a headless server (LLNG-510); never replaces an existing one."""
        with self._lock:
            if self._password is not None:
                return False
            self._password = hash_password(password)
            self._save_locked()
            return True

    def has_rights(self, client_id: str) -> bool:
        with self._lock:
            return client_id in self._admins and not self.is_child(client_id)

    def forget(self, client_id: str) -> None:
        self._forget(client_id)

    def _announce(self, client_id: str = "") -> None:
        # Everyone re-reads their own state; an empty id means all rights changed.
        self._service.bus.publish("admin.changed", {"client_id": client_id})

    def _public_state(self, client: PartyClient) -> dict:
        with self._lock:
            return {
                "ok": True,
                "message": "ok",
                "is_manager": client.admin or client.client_id in self._admins,
                "password_set": self._password is not None,
                "headless": self._service.headless,
            }

    def _get_state(self, client: PartyClient, _payload: dict) -> dict:
        return self._public_state(client)

    def _login(self, client: PartyClient, payload: dict) -> dict:
        password = payload.get("password")
        now = self._clock()
        if self.is_child(client.client_id):
            return {"ok": False, "message": "party_admin_child"}
        with self._lock:
            if self._password is None:
                return {"ok": False, "message": "party_admin_password_unset"}
            # Count failures per client in a window starting at the first failure.
            failures, first = self._failures.get(client.client_id, (0, now))
            if now - first >= LOGIN_LOCKOUT_SECONDS:
                failures, first = 0, now
            # Pairing again gives a new client id, so the failures of all of them count as well.
            total, total_first = self._total_failures
            if now - total_first >= LOGIN_LOCKOUT_SECONDS:
                total, total_first = 0, now
            if failures >= LOGIN_MAX_FAILURES or total >= LOGIN_MAX_FAILURES_TOTAL:
                return {"ok": False, "message": "party_admin_login_locked"}
            if (
                not isinstance(password, str)
                or len(password) > PASSWORD_MAX_LENGTH
                or not verify_password(password, self._password)
            ):
                self._failures[client.client_id] = (failures + 1, first)
                self._total_failures = (total + 1, total_first)
                return {"ok": False, "message": "party_admin_password_wrong"}
            self._failures.pop(client.client_id, None)
            if not client.admin:
                self._admins.add(client.client_id)
                self._save_locked()
        self._announce(client.client_id)
        return self._public_state(client)

    def _logout(self, client: PartyClient, _payload: dict) -> dict:
        self._forget(client.client_id)
        return self._public_state(client)

    def _forget(self, client_id: str) -> None:
        with self._lock:
            if client_id not in self._admins:
                return
            self._admins.discard(client_id)
            self._save_locked()
        self._announce(client_id)

    def _set_password(self, client: PartyClient, payload: dict) -> dict:
        """Set a new password, or remove it with an empty string."""
        password = payload.get("password")
        if not isinstance(password, str) or (
            password
            and (
                not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH
                or password != password.strip()
            )
        ):
            return {"ok": False, "message": "party_admin_password_invalid"}
        if not password and not client.admin:
            # Without a password nobody could ever manage a headless server again.
            return {"ok": False, "message": "party_admin_password_invalid"}
        with self._lock:
            self._password = hash_password(password) if password else None
            # Every login made with the old password ends.
            self._admins.clear()
            if not client.admin:
                self._admins.add(client.client_id)  # whoever changes it stays logged in
            self._failures.clear()
            self._total_failures = (0, 0.0)
            self._save_locked()
        self._announce()
        return self._public_state(client)
