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
    "beamer_view",
    "beamer_language",
)


# What a remote admin may ask of the network boot service of the server (LLNG-518). Not "setup-privileges": that
# opens a password dialog on the server's own screen; a headless server gets its rights from the systemd unit.
NETBOOT_REMOTE = {
    ("GET", "state"), ("POST", "settings"), ("POST", "start"), ("POST", "stop"), ("POST", "delete-lease"), ("POST", "events"),
    ("POST", "download"),
}
# The other things the window of a server does, by name; the local API itself stays closed to the LAN.
SERVER_CALLS = (
    "lan_get", "lan_set", "pairing", "games", "game_download", "game_stop", "folders", "folder_share", "folder_metadata",
    "update_state", "update_install",
)


class PartyServerAdmin:
    def __init__(
        self,
        service: PartyService,
        *,
        read: Callable[[], dict],
        apply: Callable[[dict], dict],
        netboot: Callable[[str, str, dict], dict] | None = None,
        calls: dict[str, Callable[[dict], dict]] | None = None,
    ) -> None:
        self._service = service
        self._read = read
        self._apply = apply
        self._netboot = netboot
        self._calls = {name: handler for name, handler in (calls or {}).items() if name in SERVER_CALLS}
        service.register_action("server.settings_get", self._get, server_admin=True)
        service.register_action("server.settings_set", self._set, server_admin=True)
        if self._calls:
            service.register_action("server.call", self._server_call, server_admin=True)
        if netboot is not None:
            service.register_action("netboot.call", self._netboot_call, server_admin=True)

    def _server_call(self, _client: PartyClient, payload: dict) -> dict:
        name, body = payload.get("call"), payload.get("body") or {}
        handler = self._calls.get(name) if isinstance(name, str) else None
        if handler is None or not isinstance(body, dict):
            return {"ok": False, "message": "party_action_unknown"}
        return handler(body)

    def _netboot_call(self, _client: PartyClient, payload: dict) -> dict:
        method, path, body = payload.get("method"), payload.get("path"), payload.get("body") or {}
        if (method, path) not in NETBOOT_REMOTE or not isinstance(body, dict):
            return {"ok": False, "message": "party_netboot_call_unknown"}
        assert self._netboot is not None
        return self._netboot(str(method), str(path), body)

    def _view(self) -> dict:
        data = self._read()
        return {key: data.get(key) for key in (*REMOTE_SETTINGS, "beamer", "platform", "effective_library_path", "version")}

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
