"""Own the party foundation per LAN role and expose it to the local API."""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable

from src.core.party.activity import PartyActivity, valid_join_address
from src.core.party.chat import PartyChat
from src.core.party.food import PartyFood, sniff_image_type
from src.core.party.events import PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry, default_nickname
from src.core.party.relay import PartyAccess, PartyRelay
from src.core.party.server import PARTY_PORT, PartyLanServer
from src.core.party.service import PartyService
from src.core.party.tally import PartyTally
from src.core.party.vote import PartyVote

SERVER_RETRY_SECONDS = 30.0


class PartyHub:
    """Run the LAN listener in server mode or the relay in client mode.

    The local frontend always talks to this hub over the loopback API: on the
    server it acts as the admin client directly on the server bus, on a client
    it reads the relay's local bus and forwards actions with the stored token.
    """

    def __init__(
        self,
        state_dir: Path,
        *,
        device_id: Callable[[], str],
        nickname: Callable[[], str],
        host: str = "0.0.0.0",
        port: int = PARTY_PORT,
        join_game: Callable[[str, str], dict] | None = None,
        game_install_state: Callable[[str], str] | None = None,
        server_factory: Callable[..., PartyLanServer] = PartyLanServer,
        relay_factory: Callable[..., PartyRelay] = PartyRelay,
    ) -> None:
        self._state_dir = Path(state_dir)
        self._device_id = device_id
        self._nickname = nickname
        self._host = host
        self._port = port
        self._server_factory = server_factory
        self._join_game = join_game
        self._game_install_state = game_install_state
        self._last_activity: tuple[str, str] | None = None
        self._prefs_lock = threading.Lock()
        self._share_activity = self._read_prefs().get("share_activity", True) is not False
        self._lock = threading.RLock()
        self._role = "off"
        self._server: PartyLanServer | None = None
        self._server_retry_at = 0.0
        self._server_error = ""
        self.stop_event = threading.Event()
        self.registry = PartyClientRegistry(
            self._state_dir / "party-clients.json", admin_identity=self.admin_identity
        )
        self.service = PartyService(
            self.registry, PartyEventBus(), admin_identity=self.admin_identity
        )
        self.chat = PartyChat(self.service, self._state_dir / "party-chat.json")
        self.activity = PartyActivity(self.service)
        self.vote = PartyVote(self.service)
        self.food = PartyFood(self.service, self._state_dir)
        self.tally = PartyTally(self.service, self.food, self._state_dir)
        self._file_cache: dict[tuple[str, str], tuple[bytes, str]] = {}
        self.local_bus = PartyEventBus()
        self.relay = relay_factory(
            self.local_bus, nickname=self._nickname, on_connected=self._forget_reported_activity
        )

    # -- identity -----------------------------------------------------------
    def admin_identity(self) -> PartyClient:
        client_id = self._device_id()
        nickname = str(self._nickname() or "").strip() or default_nickname(client_id)
        return PartyClient(client_id=client_id, nickname=nickname[:32], admin=True)

    @property
    def role(self) -> str:
        with self._lock:
            return self._role

    # -- lifecycle ----------------------------------------------------------
    def refresh(self, role: str) -> None:
        """Apply the LAN role ("server", "client" or "off"); safe to call repeatedly."""
        role = role if role in {"server", "client"} else "off"
        with self._lock:
            self._role = role
            if role != "server":
                self._stop_server_locked()
            elif self._server is None and time.monotonic() >= self._server_retry_at:
                try:
                    server = self._server_factory(self.service, host=self._host, port=self._port)
                    server.start()
                    self._server = server
                    self._server_error = ""
                except OSError as exc:
                    self._server_retry_at = time.monotonic() + SERVER_RETRY_SECONDS
                    self._server_error = "party_listener_unavailable"
                    logging.getLogger(__name__).warning("party_listener_start_failed error=%s", exc)
        self.relay.configure(self.read_access() if role == "client" else None)
        if role == "client":
            self.relay.sync_nickname()

    def _stop_server_locked(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server = None

    def close(self) -> None:
        self.stop_event.set()
        with self._lock:
            self._stop_server_locked()
            self._role = "off"
        self.relay.close()
        self.vote.close()
        self.local_bus.close()
        self.service.bus.close()

    # -- pairing ------------------------------------------------------------
    def issue_capability(self, client_id: str) -> dict | None:
        """Return the party part of a pairing reply, or None when not serving."""
        with self._lock:
            server = self._server
        if server is None:
            return None
        try:
            token = self.registry.issue(client_id)
        except (OSError, ValueError):
            return None
        return {"port": server.port, "token": token}

    def _access_path(self) -> Path:
        return self._state_dir / "party-access.json"

    def read_access(self) -> PartyAccess | None:
        try:
            data = json.loads(self._access_path().read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return None
        return PartyAccess.parse(data)

    def save_access(self, server_id: str, address: str, capability: object) -> bool:
        """Store the token a server issued during pairing; ignore servers without party support."""
        if not isinstance(capability, dict):
            return False
        access = PartyAccess.parse(
            {
                "server_id": server_id,
                "address": str(address or "").strip(),
                "port": capability.get("port"),
                "token": capability.get("token"),
            }
        )
        if access is None:
            return False
        path = self._access_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".party-access-", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(access.to_dict(), handle, separators=(",", ":"))
                handle.flush()
                os.fsync(handle.fileno())
            try:
                os.chmod(name, 0o600)
            except OSError:
                pass
            os.replace(name, path)
        finally:
            Path(name).unlink(missing_ok=True)
        if self.role == "client":
            self.relay.configure(access)
        return True

    # -- who plays what (LLNG-344) ------------------------------------------
    def _prefs_path(self) -> Path:
        return self._state_dir / "party-prefs.json"

    def _read_prefs(self) -> dict:
        try:
            data = json.loads(self._prefs_path().read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    @property
    def share_activity(self) -> bool:
        with self._prefs_lock:
            return self._share_activity

    def set_share_activity(self, enabled: bool) -> None:
        with self._prefs_lock:
            self._share_activity = bool(enabled)
            path = self._prefs_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, name = tempfile.mkstemp(prefix=".party-prefs-", dir=path.parent)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump({"share_activity": self._share_activity}, handle)
                os.replace(name, path)
            finally:
                Path(name).unlink(missing_ok=True)

    def _forget_reported_activity(self) -> None:
        # After a reconnect the server has dropped our activity; report it again.
        self._last_activity = None

    def report_activity(self, game_id: str, title: str) -> None:
        """Send the running game (or none) to the server when it changed."""
        if not self.share_activity:
            game_id, title = "", ""
        role = self.role
        key = (role, game_id)
        if key == self._last_activity:
            return
        payload = {"game_id": game_id, "title": title}
        if role == "server":
            result = self.service.perform(self.admin_identity(), "activity.set", payload)
        elif role == "client" and self.relay.status().get("state") == "connected":
            result = self.relay.post_action("activity.set", payload)
        else:
            return
        if result.get("ok"):
            self._last_activity = key

    def _join(self, payload: dict) -> dict:
        target_id = payload.get("client_id")
        role = self.role
        if not isinstance(target_id, str) or not target_id:
            return {"ok": False, "message": "party_action_invalid"}
        if target_id == self._device_id():
            return {"ok": False, "message": "party_join_self"}
        if role == "server":
            members = self.service.online_clients()
        else:
            presence = self.relay.post_action("presence.list")
            if not presence.get("ok"):
                return presence
            members = presence.get("clients") if isinstance(presence.get("clients"), list) else []
        member = next((item for item in members if isinstance(item, dict) and item.get("client_id") == target_id), None)
        activity = member.get("activity") if isinstance(member, dict) else None
        if not isinstance(activity, dict) or not activity.get("game_id"):
            return {"ok": False, "message": "party_join_not_playing"}
        address = valid_join_address(activity.get("address"))
        if not address and member.get("admin") and role == "client":
            # The server reports no address for itself; clients reach it at the paired address.
            access = self.read_access()
            address = access.address if access is not None else ""
        if self._join_game is None:
            return {"ok": False, "message": "party_join_unavailable"}
        return self._join_game(str(activity["game_id"]), address)

    def _ready_respond(self, payload: dict) -> dict:
        """Answer a ready check, adding this device's install state for the game."""
        game_id = payload.get("game_id")
        ready = payload.get("ready")
        if not isinstance(game_id, str) or (ready is not None and not isinstance(ready, bool)):
            return {"ok": False, "message": "party_action_invalid"}
        install = "unknown"
        if self._game_install_state is not None:
            try:
                install = self._game_install_state(game_id)
            except Exception:  # noqa: BLE001 - an unreadable catalog is reported as unknown
                install = "unknown"
        forwarded = {"check_id": payload.get("check_id"), "ready": ready, "install": install}
        if self.role == "server":
            return self.service.perform(self.admin_identity(), "ready.respond", forwarded)
        return self.relay.post_action("ready.respond", forwarded)

    # -- binary files (flyers) ------------------------------------------------
    def upload(self, kind: str, data: bytes, params: dict) -> dict:
        role = self.role
        if role == "server":
            return self.service.upload(self.admin_identity(), kind, data, params)
        if role == "client":
            return self.relay.upload(kind, data, params)
        return {"ok": False, "message": "party_disabled"}

    def download(self, kind: str, item_id: str) -> tuple[bytes, str] | None:
        role = self.role
        if role == "server":
            return self.service.download(self.admin_identity(), kind, item_id)
        if role != "client":
            return None
        key = (kind, item_id)
        cached = self._file_cache.get(key)
        if cached is not None:
            return cached
        found = self.relay.download(kind, item_id)
        if found is None:
            return None
        data, _header_type = found
        # Re-derive the type locally instead of trusting the server's header.
        content_type = sniff_image_type(data)
        if not content_type:
            return None
        if len(self._file_cache) >= 32:
            self._file_cache.pop(next(iter(self._file_cache)))
        self._file_cache[key] = (data, content_type)
        return data, content_type

    def _local_action(self, name: str, payload: dict) -> dict:
        if name == "local.share_activity":
            enabled = payload.get("enabled")
            if not isinstance(enabled, bool):
                return {"ok": False, "message": "party_action_invalid"}
            self.set_share_activity(enabled)
            self._last_activity = None
            return {"ok": True, "message": "ok", "share_activity": enabled}
        if name == "local.join":
            return self._join(payload)
        if name == "local.ready_respond":
            return self._ready_respond(payload)
        return {"ok": False, "message": "party_action_unknown"}

    # -- local API ----------------------------------------------------------
    def status(self) -> dict:
        role = self.role
        if role == "server":
            with self._lock:
                running = self._server is not None
                port = self._server.port if self._server is not None else self._port
                error = self._server_error
            return {
                "ok": True,
                "message": "ok",
                "role": "server",
                "state": "serving" if running else "failed",
                "port": port,
                "last_error": "" if running else error,
                "client": self.admin_identity().public(),
                "clients": self.service.online_clients(),
                "share_activity": self.share_activity,
            }
        if role == "client":
            relay = self.relay.status()
            return {"ok": True, "message": "ok", "role": "client", **relay, "share_activity": self.share_activity}
        return {"ok": True, "message": "ok", "role": "off", "state": "disabled", "last_error": ""}

    def stream_source(self) -> tuple[PartyEventBus, str, Callable[[], None], Callable[[], None]] | None:
        """Return (bus, client_id, on_open, on_close) for the local frontend stream."""
        role = self.role
        if role == "server":
            admin = self.admin_identity()
            return (
                self.service.bus,
                admin.client_id,
                lambda: self.service.stream_opened(admin),
                lambda: self.service.stream_closed(admin),
            )
        if role == "client":
            return self.local_bus, self._device_id(), lambda: None, lambda: None
        return None

    def action(self, body: object) -> dict:
        if not isinstance(body, dict):
            return {"ok": False, "message": "party_action_invalid"}
        role = self.role
        name = body.get("type")
        if isinstance(name, str) and name.startswith("local.") and role != "off":
            payload = body.get("payload") if body.get("payload") is not None else {}
            if not isinstance(payload, dict):
                return {"ok": False, "message": "party_action_invalid"}
            return self._local_action(name, payload)
        if role == "server":
            return self.service.perform(self.admin_identity(), body.get("type"), body.get("payload"))
        if role == "client":
            name = body.get("type")
            payload = body.get("payload")
            if not isinstance(name, str) or (payload is not None and not isinstance(payload, dict)):
                return {"ok": False, "message": "party_action_invalid"}
            return self.relay.post_action(name, payload)
        return {"ok": False, "message": "party_disabled"}
