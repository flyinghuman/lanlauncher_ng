"""Settings of the server machine, changed from a client (LLNG-510).

A headless server has no window, so an admin (logged in with the LAN party admin password) changes its
settings from a client. Only the settings below can be changed this way; everything else (paths of
programs, the sync provider, update channels) stays on the machine itself. The actions are
``server_admin``: the machine's own user, and on a headless server a client with the admin login.
"""

from __future__ import annotations

from typing import Callable

from src.core.party.identity import PartyClient
from src.core.party.service import PartyService

# What a remote admin may change: the name in the party, the library folder and the sync behaviour.
REMOTE_SETTINGS = (
    "nickname",
    "linux_install_path",
    "auto_start_sync",
    "sync_only_mode",
    "pause_sync_while_playing",
    "send_lan_statistics",
)


class PartyServerAdmin:
    def __init__(
        self,
        service: PartyService,
        *,
        read: Callable[[], dict],
        apply: Callable[[dict], dict],
    ) -> None:
        self._service = service
        self._read = read
        self._apply = apply
        service.register_action("server.settings_get", self._get, server_admin=True)
        service.register_action("server.settings_set", self._set, server_admin=True)

    def _view(self) -> dict:
        data = self._read()
        return {key: data.get(key) for key in (*REMOTE_SETTINGS, "platform", "effective_library_path", "version")}

    def _get(self, _client: PartyClient, _payload: dict) -> dict:
        return {"ok": True, "message": "ok", "headless": self._service.headless, "settings": self._view()}

    def _set(self, _client: PartyClient, payload: dict) -> dict:
        changes = payload.get("settings")
        if not isinstance(changes, dict):
            return {"ok": False, "message": "party_action_invalid"}
        unknown = [key for key in changes if key not in REMOTE_SETTINGS]
        if unknown:
            return {"ok": False, "message": "party_server_setting_unknown"}
        result = self._apply(dict(changes))
        if not result.get("ok", True):
            return {"ok": False, "message": str(result.get("message") or "party_action_failed")}
        return {"ok": True, "message": "ok", "headless": self._service.headless, "settings": self._view()}
