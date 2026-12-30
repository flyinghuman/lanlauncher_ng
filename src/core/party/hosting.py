"""Minigames run by the player who opens them (ADR-0005, LLNG-394).

The party server stays the meeting point: it lists every game, hands out
tickets and carries the traffic of players who cannot reach a host. The game
itself runs on the machine of the player who opened it:

* The host starts a game-only listener (TCP 28385) and registers with the
  server, which checks that it can reach the listener (the host proves the key
  it registered). Without that the game is opened on the server as before.
* A player who opens such a game gets a ticket from the server, signed with the
  host's key: client id, nickname, manager flag, expiry. The host checks the
  ticket on every request; it needs no pairing with the other players.
* The player's core sends actions straight to the host and reads the host's
  game stream. When that fails it falls back to the server, which passes the
  actions on and republishes the host's events to the players who need them.
  The window does not notice which path is used.

Tickets use the host's clock: the server learns the offset when the host
registers, so clocks that differ between LAN machines do not matter.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
import json
import logging
import re
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Callable
from urllib.parse import quote

from src.core.party.connections import ConnectionPool
from src.core.party.game_socket import GameSocketUnavailable
from src.core.party.events import AUDIENCE_KEY, GAME_BUS_CAPACITY, GAME_RESYNC_EVENT, PartyEventBus
from src.core.party.identity import PartyClient
from src.core.party.masking import MaskedHTTPConnection
from src.core.party.relay import MAX_RESPONSE_BYTES, PartyAccess, PartyRelay
from src.core.party.rooms import PartyGameRooms
from src.core.party.server import API_PREFIX, GAME_EVENTS_PATH, HOST_HELLO_PATH, PARTY_PORT, PartyLanServer
from src.core.party.service import PartyService

TICKET_SECONDS = 600.0
RENEW_BEFORE_SECONDS = 120.0
PROBE_TIMEOUT = 2.0
DIRECT_TIMEOUT = 2.0
FORWARD_TIMEOUT = 4.0
# After a failed direct request the player uses the server for a while.
DIRECT_RETRY_SECONDS = 30.0
REGISTER_RETRY_SECONDS = 60.0
# A host without games closes its listener after this long.
UNHOST_AFTER_SECONDS = 60.0
MAX_HOST_ROOMS = 4  # per minigame and host
ROOM_ID_PATTERN = re.compile(r"^[a-f0-9]{8,24}$")
GAME_STATUSES = {"lobby", "running", "finished"}
PLAYER_LEFT_EVENT = "games.player_left"


# -- tickets ------------------------------------------------------------------
def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _mac(key: bytes, text: str) -> str:
    return _b64(hmac.new(key, text.encode("ascii"), hashlib.sha256).digest())


def make_ticket(key: bytes, *, host: str, client: PartyClient, manager: bool, expires: float,
                relay: bool = False) -> str:
    """``relay`` marks the party server's own stream: it gets every event with its audience."""
    fields = {"h": host, "c": client.client_id, "n": client.nickname, "m": bool(manager), "x": round(expires)}
    if relay:
        fields["s"] = True
    body = _b64(json.dumps(fields, separators=(",", ":")).encode("utf-8"))
    return f"{body}.{_mac(key, body)}"


def read_ticket(key: bytes | None, ticket: object, *, host: str, now: float) -> PartyClient | None:
    """The player a valid ticket names, else None (wrong key, other host, expired, malformed)."""
    parsed = _parse_ticket(key, ticket, host=host, now=now)
    return parsed[0] if parsed else None


def _parse_ticket(key: bytes | None, ticket: object, *, host: str, now: float) -> tuple[PartyClient, bool] | None:
    """The player and whether the ticket is the party server's relay ticket."""
    if key is None or not isinstance(ticket, str) or len(ticket) > 1024 or ticket.count(".") != 1:
        return None
    body, _, mac = ticket.partition(".")
    try:
        if not hmac.compare_digest(mac, _mac(key, body)):
            return None
        data = json.loads(_unb64(body).decode("utf-8"))
    except (ValueError, UnicodeError, TypeError):  # TypeError: a non-ASCII signature
        return None
    if not isinstance(data, dict) or data.get("h") != host or type(data.get("x")) is not int or data["x"] <= now:
        return None
    client_id, nickname = data.get("c"), data.get("n")
    if not isinstance(client_id, str) or not 1 <= len(client_id) <= 80 or not isinstance(nickname, str):
        return None
    return PartyClient(client_id=client_id, nickname=nickname[:32], admin=data.get("m") is True), data.get("s") is True


def hello_proof(key: bytes, nonce: str) -> str:
    return _mac(key, f"hello:{nonce}")


class TicketRegistry:
    """What the host's listener uses instead of pairing tokens: the players' tickets."""

    def __init__(self, key: Callable[[], bytes | None], host_id: Callable[[], str], *,
                 clock: Callable[[], float] = time.time) -> None:
        self._key = key
        self._host_id = host_id
        self._clock = clock
        self._lock = threading.Lock()
        self._seen: dict[str, PartyClient] = {}

    def authenticate(self, token: object) -> PartyClient | None:
        client = read_ticket(self._key(), token, host=self._host_id(), now=self._clock())
        if client is not None:
            with self._lock:
                self._seen[client.client_id] = client
                while len(self._seen) > 256:
                    self._seen.pop(next(iter(self._seen)))
        return client

    def get(self, client_id: str) -> PartyClient | None:
        # A stream stays open while the host has a key; tickets are checked when it opens.
        if self._key() is None:
            return None
        with self._lock:
            return self._seen.get(client_id)

    def is_relay_ticket(self, token: object) -> bool:
        """The ticket of the party server's stream, which passes events on to other players."""
        parsed = _parse_ticket(self._key(), token, host=self._host_id(), now=self._clock())
        return bool(parsed and parsed[1])

    def clients(self) -> list[PartyClient]:
        with self._lock:
            return list(self._seen.values())


class HostGameService(PartyService):
    """The party service of a host: game actions only, players come with tickets."""

    def __init__(self, registry: TicketRegistry, *, admin_identity: Callable[[], PartyClient]) -> None:
        super().__init__(registry, PartyEventBus(), admin_identity=admin_identity,
                         game_bus=PartyEventBus(GAME_BUS_CAPACITY))
        self._gone: set[str] = set()
        self._gone_lock = threading.Lock()

    def is_online(self, client_id: str) -> bool:
        if client_id == self.admin().client_id:
            return True
        with self._gone_lock:
            return client_id not in self._gone

    def player_left(self, client_id: str) -> None:
        """The server saw the player go offline: the games give their seat to a bot."""
        with self._gone_lock:
            self._gone.add(client_id)
        for listener in list(self._offline_listeners):
            try:
                listener(client_id)
            except Exception:  # noqa: BLE001 - one game must not block the others
                logging.getLogger(__name__).warning("party_host_offline_listener_failed")

    def perform(self, client: PartyClient, name: object, payload: object) -> dict:
        with self._gone_lock:
            self._gone.discard(client.client_id)
        return super().perform(client, name, payload)


@dataclass(frozen=True)
class GameSpec:
    """One minigame: its prefix, engine factory (view, record_win, playing) and room options."""

    prefix: str
    factory: Callable
    options: dict


# Actions between hosts, players and the party server reuse connections (LLNG-400).
_POOL = ConnectionPool()


def _post(address: str, port: int, token: str, name: str, payload: dict, timeout: float) -> dict | None:
    """One game action on a host; None when the host cannot be reached."""
    body = json.dumps({"type": name, "payload": payload}).encode("utf-8")
    try:
        status, raw = _POOL.request(address, port, "POST", f"{API_PREFIX}/actions", body=body, timeout=timeout,
                                    limit=MAX_RESPONSE_BYTES,
                                    headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        result = json.loads(raw.decode("utf-8"))
    except (OSError, http.client.HTTPException, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(result, dict):
        return None
    if status == 401:
        return {"ok": False, "message": "party_unauthorized", "unauthorized": True}
    return result


def probe_host(address: str, port: int, nonce: str, timeout: float = PROBE_TIMEOUT) -> dict | None:
    connection = MaskedHTTPConnection(address, port, timeout=timeout)
    try:
        connection.request("GET", f"{HOST_HELLO_PATH}?nonce={quote(nonce)}")
        response = connection.getresponse()
        result = json.loads(response.read(4096).decode("utf-8"))
    except (OSError, http.client.HTTPException, UnicodeError, json.JSONDecodeError):
        return None
    finally:
        connection.close()
    return result if isinstance(result, dict) and response.status == 200 else None


class _TicketRelay(PartyRelay):
    """A game stream to a host whose ticket is renewed before every connect."""

    def __init__(self, bus, renew: Callable[[], str | None], **kwargs) -> None:
        super().__init__(bus, path=GAME_EVENTS_PATH, primary=False, **kwargs)
        self._renew = renew

    def _stream_once(self, access: PartyAccess) -> str:
        token = self._renew()
        if not token:
            return "failed"
        return super()._stream_once(PartyAccess(access.server_id, access.address, access.port, token))


class _Tap:
    """A bus stand-in for a relay: decides per event whether and how to publish it."""

    def __init__(self, target: PartyEventBus, publish: Callable[[str, dict, set[str] | None], None]) -> None:
        self._target = target
        self._publish = publish

    @property
    def closed(self) -> bool:
        return self._target.closed

    def publish(self, event_type: str, data: dict | None = None, *, audience: set[str] | None = None):
        self._publish(event_type, dict(data or {}), audience)


def _text(value: object, limit: int) -> str:
    return value[:limit] if isinstance(value, str) else ""


def _count(value: object) -> int:
    return value if type(value) is int and 0 <= value <= 64 else 0


# -- the party server's side ---------------------------------------------------
class PartyGameHosts:
    """On the party server: players' machines that run games, their rooms and the fallback path."""

    def __init__(
        self,
        service: PartyService,
        *,
        record_win: Callable[[str, str, str], str | None] = lambda _w, _l, _g: None,
        playing: Callable[[str, str], None] = lambda _client_id, _title: None,
        probe: Callable[[str, int, str], dict | None] = probe_host,
        post: Callable[[str, int, str, str, dict, float], dict | None] = _post,
        relay_factory: Callable[..., PartyRelay] = _TicketRelay,
        wall: Callable[[], float] = time.time,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._service = service
        self._record_win = record_win
        self._playing = playing
        self._probe = probe
        self._post = post
        self._relay_factory = relay_factory
        self._wall = wall
        self._clock = clock
        self._lock = threading.Lock()
        self._games: set[str] = set()
        self._hosts: dict[str, dict] = {}
        self._room_index: dict[str, str] = {}
        self._ended: set[str] = set()  # ended by a manager while their host did not answer
        for name, handler in (
            ("games.host", self._register), ("games.unhost", self._unregister), ("games.host_rooms", self._host_rooms),
            ("games.ticket", self._ticket), ("games.via_server", self._via_server),
            ("games.host_record", self._host_record), ("games.host_playing", self._host_playing),
        ):
            service.register_game_action(name, handler)
        service.add_offline_listener(self._offline)

    def attach(self, prefix: str) -> None:
        self._games.add(prefix)

    # -- registration --------------------------------------------------------
    def _register(self, client: PartyClient, payload: dict) -> dict:
        key, port, their_time = payload.get("key"), payload.get("port"), payload.get("time")
        if (client.admin or not isinstance(key, str) or not re.fullmatch(r"[a-f0-9]{64}", key)
                or type(port) is not int or not 1 <= port <= 65535 or not isinstance(their_time, (int, float))):
            return {"ok": False, "message": "party_action_invalid"}
        address = self._service.address_of(client.client_id)
        if not address:
            return {"ok": False, "message": "party_game_host_unreachable"}
        nonce = secrets.token_hex(16)
        answer = self._probe(address, port, nonce)
        secret = bytes.fromhex(key)
        if not answer or not hmac.compare_digest(str(answer.get("proof", "")), hello_proof(secret, nonce)):
            logging.getLogger(__name__).info("party_game_host_unreachable client=%s", client.client_id[:7])
            return {"ok": False, "message": "party_game_host_unreachable"}
        with self._lock:
            old = self._hosts.get(client.client_id)
            same = old is not None and old["key"] == secret and (old["address"], old["port"]) == (address, port)
            if old is not None and not same:
                self._drop_locked(client.client_id)
            if not same:
                self._hosts[client.client_id] = {
                    "id": client.client_id, "name": client.nickname, "address": address, "port": port, "key": secret,
                    "offset": float(their_time) - self._wall(), "rooms": {}, "fallback": set(), "direct": set(),
                    "link": None,
                }
            else:
                old["offset"] = float(their_time) - self._wall()
        if old is not None and not same and old["link"] is not None:
            old["link"].close()
        logging.getLogger(__name__).info("party_game_host_registered client=%s", client.client_id[:7])
        return {"ok": True, "message": "ok", "hosting": True}

    def _unregister(self, client: PartyClient, _payload: dict) -> dict:
        self._remove(client.client_id)
        return {"ok": True, "message": "ok"}

    def _remove(self, host_id: str) -> None:
        with self._lock:
            host = self._drop_locked(host_id)
        if host is None:
            return
        if host["link"] is not None:
            host["link"].close()
        for game in host["rooms"]:
            self._announce(game)

    def _drop_locked(self, host_id: str) -> dict | None:
        host = self._hosts.pop(host_id, None)
        if host is not None:
            for room_id in [room for room, owner in self._room_index.items() if owner == host_id]:
                del self._room_index[room_id]
        return host

    def _announce(self, game: str) -> None:
        if not self._service.game_bus.closed:
            self._service.game_bus.publish("games.rooms", {"game": game})

    def _host_rooms(self, client: PartyClient, payload: dict) -> dict:
        game, rooms = payload.get("game"), payload.get("rooms")
        if game not in self._games or not isinstance(rooms, list) or len(rooms) > MAX_HOST_ROOMS:
            return {"ok": False, "message": "party_action_invalid"}
        clean = []
        for room in rooms:
            if not isinstance(room, dict) or not ROOM_ID_PATTERN.fullmatch(str(room.get("room", ""))):
                return {"ok": False, "message": "party_action_invalid"}
            members = room.get("members") if isinstance(room.get("members"), list) else []
            names = room.get("names") if isinstance(room.get("names"), list) else []
            clean.append({
                "room": room["room"], "host": _text(room.get("host"), 32), "host_id": _text(room.get("host_id"), 80),
                "status": room.get("status") if room.get("status") in GAME_STATUSES else "lobby",
                "players": _count(room.get("players")), "humans": _count(room.get("humans")), "max": _count(room.get("max")),
                "names": [_text(name, 32) for name in names[:16]], "variant": _text(room.get("variant"), 16),
                "title": _text(room.get("title"), 32), "paused": room.get("paused") is True,
                "members": [_text(member, 80) for member in members[:16]],
            })
        with self._lock:
            host = self._hosts.get(client.client_id)
            if host is None:
                return {"ok": False, "message": "party_game_host_gone"}
            # A room id belongs to the first host that names it; nobody can take over another's game.
            if any(self._room_index.get(room["room"], client.client_id) != client.client_id for room in clean):
                return {"ok": False, "message": "party_action_invalid"}
            for room in host["rooms"].get(game, []):
                self._room_index.pop(room["room"], None)
            now = self._clock()
            known = {room["room"]: room.get("since", now) for room in host["rooms"].get(game, [])}
            clean = [room for room in clean if room["room"] not in self._ended]
            for room in clean:
                room.update(since=known.get(room["room"], now), runs_on=host["name"], runs_on_id=host["id"], remote=True)
                self._room_index[room["room"]] = client.client_id
            host["rooms"][game] = clean
        self._announce(game)
        return {"ok": True, "message": "ok"}

    # -- lists and routing ---------------------------------------------------
    def rooms(self, game: str) -> list[dict]:
        with self._lock:
            return [{key: value for key, value in room.items() if key != "since"}
                    for host in self._hosts.values() for room in host["rooms"].get(game, [])]

    def discard(self, game: str, room_id: str) -> None:
        """Take a game off the list whose host no longer answers for it."""
        with self._lock:
            self._ended.add(room_id)  # stays away, should its host come back to life
            host = self._hosts.get(self._room_index.pop(room_id, ""))
            if host is not None:
                host["rooms"][game] = [room for room in host["rooms"].get(game, []) if room["room"] != room_id]
        self._announce(game)

    def room_for(self, game: str, client: PartyClient, payload: dict) -> str:
        """The host of the room the payload names, else of the newest remote room the client plays in."""
        with self._lock:
            room_id = payload.get("room")
            if isinstance(room_id, str) and room_id:
                host_id = self._room_index.get(room_id, "")
                return host_id if host_id and any(room["room"] == room_id for room in self._hosts[host_id]["rooms"].get(game, [])) else ""
            best = None
            for host in self._hosts.values():
                for room in host["rooms"].get(game, []):
                    if client.client_id in room["members"] or room["host_id"] == client.client_id:
                        if best is None or room["since"] > best[0]:
                            best = (room["since"], host["id"])
            return best[1] if best else ""

    def _ticket_locked(self, host: dict, client: PartyClient, *, relay: bool = False) -> tuple[str, float]:
        expires = self._wall() + host["offset"] + TICKET_SECONDS
        ticket = make_ticket(host["key"], host=host["id"], client=client, manager=self._service.is_manager(client),
                             expires=expires, relay=relay)
        return ticket, TICKET_SECONDS

    def forward(self, host_id: str, client: PartyClient, name: str, payload: dict) -> dict:
        """Pass an action on to the host (the fallback path); its events then reach this player via the server."""
        with self._lock:
            host = self._hosts.get(host_id)
            if host is None:
                return {"ok": False, "message": "party_game_room_gone"}
            ticket, _seconds = self._ticket_locked(host, client)
            address, port = host["address"], host["port"]
            if client.client_id not in host["direct"]:
                host["fallback"].add(client.client_id)
            start = host["link"] is None and bool(host["fallback"])
            link = host["link"]
        if start:
            self._start_link(host_id)
        try:
            # Over the game socket of the host's stream, with the player's ticket (LLNG-415).
            if link is None:
                raise GameSocketUnavailable()
            result = link.request(name, payload, timeout=FORWARD_TIMEOUT, token=ticket)
        except GameSocketUnavailable:
            result = self._post(address, port, ticket, name, payload, FORWARD_TIMEOUT)
        if result is None:
            return {"ok": False, "message": "party_game_host_unreachable"}
        result.pop("unauthorized", None)
        return {**result, "host": host_id}

    def _start_link(self, host_id: str) -> None:
        """Read the host's game stream and republish it to the players on the fallback path."""

        def renew() -> str | None:
            with self._lock:
                host = self._hosts.get(host_id)
                return self._ticket_locked(host, self._service.admin(), relay=True)[0] if host is not None else None

        def republish(event_type: str, data: dict, _audience: set[str] | None = None) -> None:
            with self._lock:
                host = self._hosts.get(host_id)
                audience = set(host["fallback"]) if host is not None else set()
            # The host names the players of an event that is not for everyone in the game.
            only = data.pop(AUDIENCE_KEY, None)
            if isinstance(only, list):
                audience &= {item for item in only if isinstance(item, str)}
            # Only the host's own game events; the stream's resync makes the windows reload.
            if not audience or (event_type != GAME_RESYNC_EVENT and data.get("host") != host_id):
                return
            if event_type.startswith("games.") and event_type not in (GAME_RESYNC_EVENT, "games.rooms"):
                return
            try:
                self._service.game_bus.publish(event_type, data, audience=audience)
            except (ValueError, RuntimeError):
                return

        link = self._relay_factory(_Tap(self._service.game_bus, republish), renew)
        with self._lock:
            host = self._hosts.get(host_id)
            if host is None or host["link"] is not None:
                link = None
            else:
                host["link"] = link
                access = PartyAccess(host_id, host["address"], host["port"], "-")
        if link is not None:
            link.configure(access)

    def _ticket(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            host = self._hosts.get(payload.get("host"))
            if host is None:
                return {"ok": False, "message": "party_game_host_gone"}
            ticket, seconds = self._ticket_locked(host, client)
            return {"ok": True, "message": "ok", "ticket": ticket, "address": host["address"], "port": host["port"],
                    "expires_in": seconds}

    def _via_server(self, client: PartyClient, payload: dict) -> dict:
        on = payload.get("on")
        if not isinstance(on, bool):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            host = self._hosts.get(payload.get("host"))
            if host is None:
                return {"ok": False, "message": "party_game_host_gone"}
            (host["fallback"].add if on else host["fallback"].discard)(client.client_id)
            (host["direct"].discard if on else host["direct"].add)(client.client_id)
            start = on and host["link"] is None
        if start:
            self._start_link(payload["host"])
        return {"ok": True, "message": "ok"}

    # -- what a host asks of the server -------------------------------------
    def _members_locked(self, host_id: str, game: str | None = None) -> set[str]:
        host = self._hosts.get(host_id)
        if host is None:
            return set()
        return {member for prefix, rooms in host["rooms"].items() if game is None or prefix == game
                for room in rooms for member in room["members"]}

    def _host_record(self, client: PartyClient, payload: dict) -> dict:
        winner, loser, title = payload.get("winner"), payload.get("loser"), payload.get("game")
        if not all(isinstance(value, str) and value for value in (winner, loser, title)):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            members = self._members_locked(client.client_id)
        # A host can only enter duels of players who play in one of its games.
        if winner not in members or loser not in members:
            return {"ok": False, "message": "party_manager_required"}
        tournament = self._record_win(winner, loser, title[:32])
        return {"ok": True, "message": "ok", "tournament": tournament or ""}

    def _host_playing(self, client: PartyClient, payload: dict) -> dict:
        player, title = payload.get("client_id"), payload.get("title")
        if not isinstance(player, str) or not isinstance(title, str):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            members = self._members_locked(client.client_id)
        if title and player not in members:
            return {"ok": False, "message": "party_action_invalid"}
        self._playing(player, title[:32])
        return {"ok": True, "message": "ok"}

    def _offline(self, client_id: str) -> None:
        with self._lock:
            hosting = client_id in self._hosts
            for host in self._hosts.values():
                host["fallback"].discard(client_id)
                host["direct"].discard(client_id)
            audience = {host_id for host_id in self._hosts if client_id in self._members_locked(host_id)}
        if hosting:
            self._remove(client_id)  # the host left: its games end
        audience.discard(client_id)
        if audience and not self._service.game_bus.closed:
            self._service.game_bus.publish(PLAYER_LEFT_EVENT, {"client_id": client_id}, audience=audience)

    def close(self) -> None:
        with self._lock:
            links = [host["link"] for host in self._hosts.values() if host["link"] is not None]
        for link in links:
            link.close()

    def status(self) -> list[dict]:
        with self._lock:
            return [{"id": host["id"], "name": host["name"], "rooms": sum(len(rooms) for rooms in host["rooms"].values()),
                     "fallback": len(host["fallback"]), "direct": len(host["direct"])} for host in self._hosts.values()]


# -- the player's side -----------------------------------------------------------
class _HostLink:
    """A player's way to one host: a ticket, the direct game stream and the direct/fallback choice."""

    def __init__(self, owner: GameHosting, host_id: str) -> None:
        self.owner = owner
        self.host_id = host_id
        self.address = ""
        self.port = 0
        self.ticket = ""
        self.ticket_name = ""
        self.stream_name = ""  # the name the open stream signed in with
        self.reopened_for = ""
        self.renew_at = 0.0
        self.failed_until = 0.0
        self.via_server: bool | None = None
        self.needs_probe = False
        self.probing = False
        self.lock = threading.Lock()
        self.relay: PartyRelay | None | bool = None  # False while it is being opened

    def fresh_ticket(self) -> str | None:
        # The ticket carries the player's name: after a rename the old one is not used on (LLNG-639).
        name = self.owner._identity().nickname
        with self.lock:
            if self.ticket and name == self.ticket_name and self.owner._clock() < self.renew_at:
                return self.ticket
        result = self.owner._server_action("games.ticket", {"host": self.host_id})
        if not result.get("ok") or not isinstance(result.get("ticket"), str):
            if result.get("message") == "party_game_host_gone":
                self.owner._forget_host(self.host_id)
            return None
        with self.lock:
            self.ticket = result["ticket"]
            self.ticket_name = name
            self.address = str(result.get("address") or "")
            self.port = int(result.get("port") or 0)
            seconds = float(result.get("expires_in") or TICKET_SECONDS)
            self.renew_at = self.owner._clock() + max(5.0, seconds - RENEW_BEFORE_SECONDS)
            return self.ticket

    def connected(self) -> bool:
        relay = self.relay
        return bool(relay) and relay.status().get("state") == "connected"

    def use_direct(self) -> bool:
        """The direct path may be used; after a failure only once a probe reached the host again."""
        if self.owner._clock() < self.failed_until:
            return False
        with self.lock:
            if not self.needs_probe:
                return True
            start = not self.probing
            self.probing = True
        if start:
            threading.Thread(target=self._probe, daemon=True, name="party-game-probe").start()
        return False

    def _probe(self) -> None:
        # Trying the direct path with a player's action would make that one action
        # wait for the timeout every time the retry is due; this asks in the background.
        reached = bool(self.address) and self.owner._probe(self.address, self.port, secrets.token_hex(16)) is not None
        with self.lock:
            self.probing = False
            self.needs_probe = not reached
        if not reached:
            self.failed_until = self.owner._clock() + DIRECT_RETRY_SECONDS

    def direct(self) -> bool:
        """Events come over the direct stream (a failed request counts more than a stream that looks open)."""
        return self.use_direct() and self.connected()

    def set_via_server(self, on: bool) -> None:
        with self.lock:
            if self.via_server == on:
                return
            self.via_server = on
        threading.Thread(target=self.owner._server_action, args=("games.via_server", {"host": self.host_id, "on": on}),
                         daemon=True, name="party-game-path").start()

    def failed(self) -> None:
        self.failed_until = self.owner._clock() + DIRECT_RETRY_SECONDS
        with self.lock:
            self.needs_probe = True
        self.set_via_server(True)
        # A stream to an unreachable host can look open until its heartbeat times out;
        # drop it, so it reconnects (or reports the failure) right away.
        relay = self.relay
        if relay:
            relay._interrupt()

    def close(self) -> None:
        if self.relay:
            self.relay.close()


class GameHosting:
    """On a player's machine: run own games for the others, reach other hosts directly, else the server."""

    def __init__(
        self,
        *,
        identity: Callable[[], PartyClient],
        specs: tuple[GameSpec, ...],
        server_action: Callable[[str, dict], dict],
        local_bus: PartyEventBus,
        host: str = "0.0.0.0",
        port: int = PARTY_PORT,
        server_factory: Callable[..., PartyLanServer] = PartyLanServer,
        relay_factory: Callable[..., PartyRelay] = _TicketRelay,
        post: Callable[[str, int, str, str, dict, float], dict | None] = _post,
        probe: Callable[[str, int, str], dict | None] = probe_host,
        clock: Callable[[], float] = time.monotonic,
        wall: Callable[[], float] = time.time,
    ) -> None:
        self._identity = identity
        self._probe = probe
        self._server_action_raw = server_action
        self._local_bus = local_bus
        self._listen_host = host
        self._listen_port = port
        self._server_factory = server_factory
        self._relay_factory = relay_factory
        self._post = post
        self._clock = clock
        self._wall = wall
        self._lock = threading.RLock()
        self._active = False
        self._key: bytes | None = None
        self._listener: PartyLanServer | None = None
        self._state = "idle"
        self._retry_at = 0.0
        self._empty_since: float | None = None
        # Engines report changes while holding their own lock: this lock is never held
        # around anything else, so no lock order can close a circle.
        self._queue_lock = threading.Lock()
        self._dirty: set[str] = set()
        self._outbox: list[tuple[str, dict]] = []
        self._wake = threading.Event()
        self._closed = threading.Event()
        self._worker: threading.Thread | None = None
        self._links: dict[str, _HostLink] = {}
        self._remote: dict[str, str] = {}  # room -> host id
        self.registry = TicketRegistry(lambda: self._key, lambda: self._identity().client_id, clock=wall)
        self.service = HostGameService(self.registry, admin_identity=identity)
        tee = _Tap(self.service.game_bus, self._publish_local)
        tags = lambda: {"host": self._identity().client_id}  # noqa: E731 - tiny callback
        self.rooms: dict[str, PartyGameRooms] = {}
        for spec in specs:
            def factory(view, spec=spec):
                return spec.factory(view, self._record, self._playing)

            self.rooms[spec.prefix] = PartyGameRooms(self.service, spec.prefix, factory, game_bus=tee, tags=tags,
                                                     on_rooms_changed=self._rooms_changed,
                                                     before_create=self._end_running_games,
                                                     playing=self._playing, **spec.options)

    # -- small helpers ---------------------------------------------------------
    def _end_running_games(self, client_id: str) -> None:
        for rooms in self.rooms.values():
            rooms.end_running(client_id)

    def _publish_local(self, event_type: str, data: dict, audience: set[str] | None = None) -> None:
        # Own games: to the players on the listener and to this machine's window.
        if not self.service.game_bus.closed:
            self.service.game_bus.publish(event_type, data, audience=audience)
        if not self._local_bus.closed and (audience is None or self._me().client_id in audience):
            self._local_bus.publish(event_type, data)

    def _server_action(self, name: str, payload: dict) -> dict:
        try:
            return self._server_action_raw(name, payload)
        except Exception:  # noqa: BLE001 - the server path reports its own errors
            return {"ok": False, "message": "party_server_unreachable"}

    def _me(self) -> PartyClient:
        return self._identity()

    def owns(self, prefix: str) -> bool:
        return prefix in self.rooms

    # -- settings and lifecycle --------------------------------------------------
    def set_active(self, active: bool) -> None:
        """Hosting is allowed (client role and the player's setting)."""
        with self._lock:
            changed = self._active != active
            self._active = active
        if changed and not active:
            self._stop_hosting(tell_server=True)

    def close(self) -> None:
        self._closed.set()
        self._wake.set()
        self._stop_hosting(tell_server=False)
        with self._lock:
            links, self._links = list(self._links.values()), {}
        for link in links:
            link.close()
        self.service.game_bus.close()
        self.service.bus.close()

    def status(self) -> dict:
        with self._lock:
            links = list(self._links.values())
            listening, state, active = self._listener is not None, self._state, self._active
        hosted = sum(len(rooms.room_ids()) for rooms in self.rooms.values()) if listening else 0
        return {"state": state if active else "off", "rooms": hosted,
                "direct": sum(1 for link in links if link.direct()),
                "via_server": sum(1 for link in links if link.via_server)}

    def _start_worker_locked(self) -> None:
        if self._worker is None or not self._worker.is_alive():
            self._worker = threading.Thread(target=self._work, daemon=True, name="party-game-host")
            self._worker.start()

    def _ensure_hosting(self) -> bool:
        """Listener up and registered with the server; False means: open the game on the server."""
        with self._lock:
            if not self._active:
                return False
            if self._listener is not None and self._state == "hosting":
                return True
            if self._clock() < self._retry_at:
                return False
            # A listener whose registration failed stays for the running games; only register again.
            fresh = self._listener is None
            if fresh:
                key = secrets.token_bytes(32)
                try:
                    listener = self._server_factory(
                        self.service, host=self._listen_host, port=self._listen_port, games_only=True,
                        hello=lambda nonce: {"ok": True, "message": "ok", "proof": hello_proof(self._key, nonce)}
                        if self._key else {"ok": False, "message": "party_game_host_gone"},
                    )
                    listener.start()
                except OSError as exc:
                    logging.getLogger(__name__).info("party_game_host_listen_failed error=%s", exc)
                    self._state, self._retry_at = "port_busy", self._clock() + REGISTER_RETRY_SECONDS
                    return False
                self._key, self._listener = key, listener
        result = self._register()
        with self._lock:
            if result.get("ok"):
                self._state, self._empty_since = "hosting", None
                self._start_worker_locked()
                return True
            self._state = "unreachable" if result.get("message") == "party_game_host_unreachable" else "idle"
            self._retry_at = self._clock() + REGISTER_RETRY_SECONDS
        if fresh:
            self._stop_listener()
        return False

    def _register(self) -> dict:
        with self._lock:
            if self._key is None or self._listener is None:
                return {"ok": False, "message": "party_game_host_gone"}
            payload = {"key": self._key.hex(), "port": self._listener.port, "time": self._wall()}
        return self._server_action("games.host", payload)

    def server_reconnected(self) -> None:
        """The server may have restarted and forgotten this host: register again and resend the rooms."""
        with self._lock:
            hosting = self._state == "hosting" and self._listener is not None
            links, self._links = list(self._links.values()), {}
        if hosting:
            with self._queue_lock:
                self._dirty |= set(self.rooms)
        for link in links:
            link.close()
        if hosting:
            threading.Thread(target=self._reregister, daemon=True, name="party-game-host-register").start()

    def _reregister(self) -> None:
        if not self._register().get("ok"):
            with self._lock:
                self._state = "unreachable"
            # Games already running here go on for the players with a direct connection.
        self._wake.set()

    def listener(self) -> PartyLanServer | None:
        """The open game listener, if this machine hosts right now."""
        with self._lock:
            return self._listener

    def _stop_listener(self) -> None:
        with self._lock:
            listener, self._listener, self._key = self._listener, None, None
        if listener is not None:
            listener.close()

    def _stop_hosting(self, *, tell_server: bool) -> None:
        """Close the listener; the games running here end (nobody could reach them any more)."""
        with self._lock:
            hosting = self._listener is not None
            if self._state == "hosting":
                self._state = "idle"
        if hosting and tell_server:
            self._server_action("games.unhost", {})
        self._stop_listener()
        for rooms in self.rooms.values():
            rooms.close_all()

    # -- the worker: send room lists and player activity to the server -----------
    def _rooms_changed(self, prefix: str) -> None:
        with self._queue_lock:
            self._dirty.add(prefix)
        self._wake.set()

    def _playing(self, client_id: str, title: str) -> None:
        # Called inside the engine's lock: queue it, never wait for the network there.
        with self._queue_lock:
            self._outbox.append(("games.host_playing", {"client_id": client_id, "title": title}))
        self._wake.set()

    def _record(self, winner: str, loser: str, game: str) -> str | None:
        result = self._server_action("games.host_record", {"winner": winner, "loser": loser, "game": game})
        return (result.get("tournament") or None) if result.get("ok") else None

    def _work(self) -> None:
        while not self._closed.is_set():
            self._wake.wait(5.0)
            self._wake.clear()
            with self._lock:
                listening = self._listener is not None
            if not listening:
                continue
            with self._queue_lock:
                dirty, self._dirty = self._dirty, set()
            for prefix in sorted(dirty):
                rooms = [{key: value for key, value in room.items()} for room in self.rooms[prefix].summaries()]
                result = self._server_action("games.host_rooms", {"game": prefix, "rooms": rooms[:MAX_HOST_ROOMS]})
                if not result.get("ok") and result.get("message") != "party_action_invalid":
                    with self._queue_lock:
                        self._dirty.add(prefix)  # try again with the next wake-up
            with self._queue_lock:
                outbox, self._outbox = self._outbox, []
            for name, payload in outbox:
                self._server_action(name, payload)
            # Nothing hosted for a while: close the listener again.
            empty = not any(rooms.summaries() for rooms in self.rooms.values())
            with self._lock:
                if not empty:
                    self._empty_since = None
                    continue
                self._empty_since = self._empty_since or self._clock()
                idle = self._clock() - self._empty_since >= UNHOST_AFTER_SECONDS
            if idle:
                self._stop_hosting(tell_server=True)

    # -- routing the window's actions ------------------------------------------------
    def handle(self, name: str, payload: dict) -> dict | None:
        """Run a game action here or on its host; None means: send it to the server as usual."""
        prefix, _, verb = name.partition(".")
        rooms = self.rooms.get(prefix)
        if rooms is None or verb == "rooms":
            return None
        me = self._me()
        room = payload.get("room")
        if isinstance(room, str) and room:
            if room in rooms.room_ids():
                return self._local(name, payload, me)
            with self._lock:
                host_id = self._remote.get(room)
            if host_id and host_id != me.client_id:
                return self._direct(host_id, name, payload)
            return None
        if verb == "create":
            # One open game per player: if one runs here already, use it.
            if rooms.has_room_for(me, payload) or self._ensure_hosting():
                return self._local(name, payload, me)
            return None
        if rooms.has_room_for(me, payload):
            return self._local(name, payload, me)
        return None

    def _local(self, name: str, payload: dict, me: PartyClient) -> dict:
        result = self.service.perform(me, name, payload)
        return {**result, "host": me.client_id} if result.get("room") else result

    def _link(self, host_id: str) -> _HostLink:
        with self._lock:
            link = self._links.get(host_id)
            if link is None:
                link = self._links[host_id] = _HostLink(self, host_id)
            start = link.relay is None
        if start:
            self._open_stream(link)
        return link

    def _open_stream(self, link: _HostLink) -> None:
        with link.lock:
            if link.relay is not None:
                return
            link.relay = False  # being opened
        if link.fresh_ticket() is None:
            with link.lock:
                link.relay = None
            return

        def deliver(event_type: str, data: dict, _audience: set[str] | None = None) -> None:
            if event_type == GAME_RESYNC_EVENT or data.get("host") == link.host_id:
                if not self._local_bus.closed:
                    self._local_bus.publish(event_type, data)

        def renew() -> str | None:
            token = link.fresh_ticket()
            link.stream_name = link.ticket_name
            return token

        relay = self._relay_factory(_Tap(self._local_bus, deliver), renew)
        with link.lock:
            link.relay = relay
        relay.configure(PartyAccess(link.host_id, link.address, link.port, link.ticket))
        threading.Thread(target=self._watch_link, args=(link,), daemon=True, name="party-game-link").start()

    def _watch_link(self, link: _HostLink) -> None:
        """Tell the server whether this player needs the host's events through it."""
        deadline = self._clock() + DIRECT_TIMEOUT
        while not self._closed.is_set():
            with self._lock:
                if self._links.get(link.host_id) is not link:
                    return
            if link.direct():
                link.set_via_server(False)
            elif link.via_server is False or self._clock() >= deadline:
                link.set_via_server(True)
            self._closed.wait(0.5)

    def _direct(self, host_id: str, name: str, payload: dict) -> dict | None:
        link = self._link(host_id)
        if not link.use_direct():
            return None
        ticket = link.fresh_ticket()
        if ticket is None:
            return None
        relay = link.relay
        if relay and link.stream_name != link.ticket_name:
            # The open socket still acts under the old name: sign in again, this action goes by HTTP.
            if link.reopened_for != link.ticket_name:
                link.reopened_for = link.ticket_name
                relay.reconnect()
            relay = None
        try:
            # The game socket of the direct stream carries the action too (LLNG-415).
            if not relay:
                raise GameSocketUnavailable()
            result = relay.request(name, payload, timeout=DIRECT_TIMEOUT)
        except GameSocketUnavailable:
            result = self._post(link.address, link.port, ticket, name, payload, DIRECT_TIMEOUT)
        if result is not None and result.get("unauthorized"):
            with link.lock:
                link.renew_at = 0.0
            ticket = link.fresh_ticket()
            result = self._post(link.address, link.port, ticket, name, payload, DIRECT_TIMEOUT) if ticket else None
            if result is not None and result.get("unauthorized"):
                return None
        if result is None:
            logging.getLogger(__name__).info("party_game_direct_failed host=%s", host_id[:7])
            link.failed()
            return None
        return {**result, "host": host_id}

    def learn(self, name: str, payload: dict, result: dict) -> None:
        """Remember which rooms run on players' machines (from the server's answers)."""
        prefix, _, verb = name.partition(".")
        if prefix not in self.rooms or not isinstance(result, dict):
            return
        me = self._me().client_id
        if verb == "rooms":
            with self._lock:
                for room in result.get("rooms") or []:
                    if isinstance(room, dict) and room.get("remote") and isinstance(room.get("runs_on_id"), str):
                        self._remote[str(room.get("room"))] = room["runs_on_id"]
                while len(self._remote) > 512:
                    self._remote.pop(next(iter(self._remote)))
            return
        host_id, room = result.get("host"), result.get("room")
        if isinstance(host_id, str) and host_id and host_id != me and isinstance(room, str) and room:
            with self._lock:
                self._remote[room] = host_id
            self._link(host_id)

    def _forget_host(self, host_id: str) -> None:
        with self._lock:
            link = self._links.pop(host_id, None)
            for room in [room for room, owner in self._remote.items() if owner == host_id]:
                del self._remote[room]
        if link is not None:
            link.close()

    # -- events from the server ---------------------------------------------------------
    def server_tap(self) -> _Tap:
        """Where the server's game stream goes: skip what arrives directly, handle host notices."""

        def deliver(event_type: str, data: dict, _audience: set[str] | None = None) -> None:
            if event_type == PLAYER_LEFT_EVENT:
                if isinstance(data.get("client_id"), str):
                    self.service.player_left(data["client_id"])
                return
            host_id = data.get("host")
            if isinstance(host_id, str) and host_id:
                if host_id == self._me().client_id:
                    return
                with self._lock:
                    link = self._links.get(host_id)
                if link is not None and link.direct():
                    return
            if not self._local_bus.closed:
                self._local_bus.publish(event_type, data)

        return _Tap(self._local_bus, deliver)


__all__ = [
    "GameHosting", "GameSpec", "HostGameService", "PartyGameHosts", "TicketRegistry", "hello_proof", "make_ticket",
    "probe_host", "read_ticket",
]
