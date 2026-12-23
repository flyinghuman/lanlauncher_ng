"""LAN party action dispatch, presence tracking and the shared SSE stream loop."""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from typing import Callable

from src.core.party.events import AUDIENCE_KEY, GAME_BUS_CAPACITY, RESYNC_EVENT, PartyEventBus, format_sse
from src.core.party.identity import PartyClient, PartyClientRegistry

ACTION_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*){1,3}$")
HEARTBEAT_SECONDS = 15.0
ActionHandler = Callable[[PartyClient, dict], dict]


class RateLimiter:
    """Token bucket per key; refuses bursts instead of queueing them."""

    def __init__(
        self,
        rate_per_second: float = 20.0,
        burst: float = 40.0,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._rate = float(rate_per_second)
        self._burst = float(burst)
        self._clock = clock
        self._lock = threading.Lock()
        self._buckets: dict[str, tuple[float, float]] = {}

    def allow(self, key: str) -> bool:
        with self._lock:
            now = self._clock()
            tokens, updated = self._buckets.get(key, (self._burst, now))
            tokens = min(self._burst, tokens + (now - updated) * self._rate)
            if tokens < 1.0:
                self._buckets[key] = (tokens, now)
                return False
            self._buckets[key] = (tokens - 1.0, now)
            return True


def stream_events(
    write: Callable[[bytes], None],
    bus: PartyEventBus,
    *,
    client_id: str,
    last_event_id: str | None,
    stop: threading.Event,
    authorized: Callable[[], bool] = lambda: True,
    heartbeat_seconds: float = HEARTBEAT_SECONDS,
    resync_event: str = RESYNC_EVENT,
    relay: bool = False,
) -> None:
    """Write events visible to ``client_id`` until stop, bus close or write error.

    ``relay`` streams carry every event and name the players of a restricted one
    (``AUDIENCE_KEY``), so the reader can pass each event on to the right players.

    The heartbeat comment makes a dead TCP peer surface as a write error within
    one interval, so streams of vanished clients do not hold a thread forever.
    """
    seq, resync = bus.resume_point(last_event_id)
    write(b"retry: 3000\n\n")
    if resync:
        write(format_sse(bus.event_id(seq), resync_event, json.dumps({"epoch": bus.epoch})))
    while not stop.is_set() and not bus.closed:
        if not authorized():
            return
        events = bus.wait(seq, heartbeat_seconds)
        if stop.is_set():
            return
        if not events:
            write(b": keepalive\n\n")
            continue
        for event in events:
            seq = event.seq
            if relay and event.audience is not None:
                encoded = json.dumps({**event.data, AUDIENCE_KEY: sorted(event.audience)},
                                     ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                write(format_sse(bus.event_id(event.seq), event.type, encoded))
            elif event.visible_to(client_id):
                write(format_sse(bus.event_id(event.seq), event.type, event.encoded))


class PartyService:
    """Server-side party state shared by the LAN listener and the local admin UI."""

    def __init__(
        self,
        registry: PartyClientRegistry,
        bus: PartyEventBus,
        *,
        admin_identity: Callable[[], PartyClient],
        game_bus: PartyEventBus | None = None,
    ) -> None:
        self.registry = registry
        self.bus = bus
        self.game_bus = game_bus or PartyEventBus(GAME_BUS_CAPACITY)
        self._game_actions: set[str] = set()
        self._server_admin_actions: set[str] = set()
        self._admin_identity = admin_identity
        # A headless server (LLNG-510) has no player at its own machine: it is never listed as a player.
        self.headless = False
        self._lock = threading.Lock()
        self._actions: dict[str, tuple[ActionHandler, bool, bool]] = {}
        self._manager_sources: list[Callable[[str], bool]] = []
        self._revoke_listeners: list[Callable[[str], None]] = []
        self._streams: dict[str, int] = {}
        self._addresses: dict[str, str] = {}
        self._presence_extensions: list[Callable[[str], dict]] = []
        self._offline_listeners: list[Callable[[str], None]] = []
        self._uploads: dict[str, Callable[[PartyClient, bytes, dict], dict]] = {}
        self._downloads: dict[str, Callable[[PartyClient, str], tuple[bytes, str] | None]] = {}
        # Set by PartyFiles; streamed transfers bypass the in-memory upload hooks.
        self.shared_files = None
        self.register_action("party.ping", lambda _client, _payload: {"ok": True, "message": "ok"})
        self.register_action("presence.list", self._presence_list)
        self.register_action("identity.set_nickname", self._set_nickname)
        self.register_action("identity.revoke", self._revoke, admin_only=True)
        self.register_action("identity.devices", self._devices, manager_only=True)
        self.register_action("identity.block", self._block, manager_only=True)

    def admin(self) -> PartyClient:
        return self._admin_identity()

    def register_action(
        self,
        name: str,
        handler: ActionHandler,
        *,
        admin_only: bool = False,
        manager_only: bool = False,
        server_admin: bool = False,
    ) -> None:
        """``admin_only`` means the server machine; ``manager_only`` also admits admin logins.

        ``server_admin`` is for settings of the server machine itself: the machine's own user, and on a headless
        server (nobody sits there) also a client logged in with the admin password (LLNG-510)."""
        if not ACTION_NAME_PATTERN.fullmatch(name):
            raise ValueError("party_action_invalid")
        with self._lock:
            self._actions[name] = (handler, admin_only, manager_only)
            if server_admin:
                self._server_admin_actions.add(name)

    def register_game_action(self, name: str, handler: ActionHandler, *, manager_only: bool = False) -> None:
        """A minigame action: limited separately, so game input never slows down the rest of the party."""
        self.register_action(name, handler, manager_only=manager_only)
        with self._lock:
            self._game_actions.add(name)

    def is_game_action(self, name: object) -> bool:
        with self._lock:
            return name in self._game_actions

    def add_manager_source(self, source: Callable[[str], bool]) -> None:
        self._manager_sources.append(source)

    def is_manager(self, client: PartyClient) -> bool:
        """True for the server machine and for clients with the global admin login."""
        return client.admin or any(source(client.client_id) for source in self._manager_sources)

    def is_server_admin(self, client: PartyClient) -> bool:
        """Who may run the server machine: its own user, and on a headless server an admin login."""
        return client.admin or (self.headless and self.is_manager(client))

    def add_revoke_listener(self, listener: Callable[[str], None]) -> None:
        self._revoke_listeners.append(listener)

    def perform(self, client: PartyClient, name: object, payload: object) -> dict:
        if not isinstance(name, str) or not ACTION_NAME_PATTERN.fullmatch(name):
            return {"ok": False, "message": "party_action_invalid"}
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            entry = self._actions.get(name)
        if entry is None:
            return {"ok": False, "message": "party_action_unknown"}
        handler, admin_only, manager_only = entry
        if admin_only and not client.admin:
            return {"ok": False, "message": "party_admin_required"}
        if manager_only and not self.is_manager(client):
            return {"ok": False, "message": "party_manager_required"}
        if name in self._server_admin_actions and not self.is_server_admin(client):
            return {"ok": False, "message": "party_admin_required"}
        try:
            result = handler(client, payload)
        except ValueError as exc:
            key = str(exc)
            return {"ok": False, "message": key if key.startswith("party_") else "party_action_failed"}
        except Exception as exc:  # noqa: BLE001 - one broken action must not take down the listener
            logging.getLogger(__name__).warning(
                "party_action_failed action=%s error=%s", name, type(exc).__name__
            )
            return {"ok": False, "message": "party_action_failed"}
        return result if isinstance(result, dict) else {"ok": True, "message": "ok"}

    def add_presence_extension(self, extension: Callable[[str], dict]) -> None:
        """Merge extra per-client fields (for example activity) into presence lists."""
        self._presence_extensions.append(extension)

    def add_offline_listener(self, listener: Callable[[str], None]) -> None:
        """Call ``listener(client_id)`` when a client's last stream closes."""
        self._offline_listeners.append(listener)

    def register_upload(self, kind: str, handler: Callable[[PartyClient, bytes, dict], dict]) -> None:
        """Accept binary uploads (for example flyer images) under ``kind``."""
        self._uploads[kind] = handler

    def register_download(self, kind: str, handler: Callable[[PartyClient, str], tuple[bytes, str] | None]) -> None:
        self._downloads[kind] = handler

    def upload(self, client: PartyClient, kind: str, data: bytes, params: dict) -> dict:
        handler = self._uploads.get(kind)
        if handler is None:
            return {"ok": False, "message": "party_not_found"}
        try:
            result = handler(client, data, params)
        except ValueError as exc:
            key = str(exc)
            return {"ok": False, "message": key if key.startswith("party_") else "party_action_failed"}
        except Exception as exc:  # noqa: BLE001 - keep the listener alive
            logging.getLogger(__name__).warning("party_upload_failed kind=%s error=%s", kind, type(exc).__name__)
            return {"ok": False, "message": "party_action_failed"}
        return result

    def download(self, client: PartyClient, kind: str, item_id: str) -> tuple[bytes, str] | None:
        handler = self._downloads.get(kind)
        if handler is None or not re.fullmatch(r"[a-f0-9]{16}", str(item_id or "")):
            return None
        try:
            return handler(client, item_id)
        except Exception:  # noqa: BLE001 - a missing file is reported as not found
            return None

    def note_address(self, client_id: str, address: str) -> None:
        with self._lock:
            self._addresses[client_id] = str(address or "")

    def address_of(self, client_id: str) -> str:
        with self._lock:
            return self._addresses.get(client_id, "")

    def _extended(self, public: dict) -> dict:
        for extension in self._presence_extensions:
            try:
                public.update(extension(public["client_id"]))
            except Exception:  # noqa: BLE001 - one extension must not hide the lobby
                logging.getLogger(__name__).warning("party_presence_extension_failed")
        return public

    def resolve(self, client_id: str) -> PartyClient | None:
        admin = self.admin()
        if client_id == admin.client_id:
            return admin
        return self.registry.get(client_id)

    def stream_opened(self, client: PartyClient) -> None:
        with self._lock:
            count = self._streams.get(client.client_id, 0) + 1
            self._streams[client.client_id] = count
        if count == 1:
            self.bus.publish("presence.joined", client.public())

    def stream_closed(self, client: PartyClient) -> None:
        with self._lock:
            count = self._streams.get(client.client_id, 0) - 1
            if count <= 0:
                self._streams.pop(client.client_id, None)
            else:
                self._streams[client.client_id] = count
        if count <= 0:
            for listener in self._offline_listeners:
                try:
                    listener(client.client_id)
                except Exception:  # noqa: BLE001 - cleanup of one feature must not block others
                    logging.getLogger(__name__).warning("party_offline_listener_failed")
            if not self.bus.closed:
                self.bus.publish("presence.left", {"client_id": client.client_id})

    def is_online(self, client_id: str) -> bool:
        if client_id == self.admin().client_id:
            return not self.headless
        with self._lock:
            return client_id in self._streams

    def online_clients(self) -> list[dict]:
        admin = self.admin()
        with self._lock:
            online = set(self._streams)
        result = [] if self.headless else [self._extended({**admin.public(), "online": True})]
        for client in self.registry.clients():
            result.append(self._extended({**client.public(), "online": client.client_id in online}))
        return result

    def _presence_list(self, _client: PartyClient, _payload: dict) -> dict:
        return {"ok": True, "message": "ok", "clients": self.online_clients()}

    def _set_nickname(self, client: PartyClient, payload: dict) -> dict:
        if client.admin:
            # The server's nickname is the launcher nickname from its settings.
            return {"ok": False, "message": "party_nickname_admin_settings"}
        updated = self.registry.set_nickname(client.client_id, payload.get("nickname"))
        if updated.nickname != client.nickname:
            self.bus.publish("identity.updated", updated.public())
        return {"ok": True, "message": "ok", "client": updated.public()}

    def _devices(self, _client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            online = set(self._streams)
        devices = [
            {
                "client_id": client.client_id,
                "nickname": client.nickname,
                "online": client.client_id in online and not blocked,
                "blocked": blocked,
                "manager": self.is_manager(client),
            }
            for client, blocked in self.registry.devices()
        ]
        return {"ok": True, "message": "ok", "devices": devices}

    def _block(self, actor: PartyClient, payload: dict) -> dict:
        client_id = str(payload.get("client_id") or "")
        blocked = payload.get("blocked")
        if not isinstance(blocked, bool):
            return {"ok": False, "message": "party_action_invalid"}
        if client_id == actor.client_id:
            return {"ok": False, "message": "party_block_self"}
        target = next((client for client, _ in self.registry.devices() if client.client_id == client_id), None)
        if target is None:
            return {"ok": False, "message": "party_client_invalid"}
        # As with muting, admin logins cannot act against each other.
        if blocked and not actor.admin and self.is_manager(target):
            return {"ok": False, "message": "party_admin_required"}
        self.registry.set_blocked(client_id, blocked)
        if blocked:
            for listener in self._revoke_listeners:
                listener(client_id)
        # Publishing also makes the blocked device's open stream notice and close.
        self.bus.publish("identity.blocked", {"client_id": client_id, "blocked": blocked})
        return {"ok": True, "message": "ok"}

    def _revoke(self, _client: PartyClient, payload: dict) -> dict:
        client_id = str(payload.get("client_id") or "")
        if not self.registry.revoke(client_id):
            return {"ok": False, "message": "party_client_invalid"}
        for listener in self._revoke_listeners:
            listener(client_id)
        self.bus.publish("identity.revoked", {"client_id": client_id})
        return {"ok": True, "message": "ok"}
