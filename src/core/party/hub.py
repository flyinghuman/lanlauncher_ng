"""Own the party foundation per LAN role and expose it to the local API."""

from __future__ import annotations

import json
import logging
import os
import platform
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable

from src.core.party.beamer import BEAMER_PORT, BeamerDisplays, BeamerServer
from src.core.party.activity import PartyActivity, valid_join_address
from src.core.party.admin import PartyAdmin
from src.core.party.server_admin import PartyServerAdmin
from src.core.party.kids import PartyKids
from src.core.party.kids_mode import KidsMode
from src.core.party.cards import PartyCards
from src.core.party.chat import PartyChat
from src.core.party.diagnostics import PartyDiagnostics
from src.core.party.downloads import PartyDownloads, fit_report
from src.core.party.food import PartyFood, sniff_image_type
from src.core.party.pulseball import PartyPulseball
from src.core.party.pages import PartyPages
from src.core.party import techtree
from src.core.party import colony, colony_rules
from src.core.party.colony import PartyColony
from src.core.party.tournament import PartyTournaments
from src.core.party.events import GAME_BUS_CAPACITY, PartyEventBus
from src.core.party.files import FILE_ID_PATTERN, PartyFiles, clean_file_name
from src.core.party.netprobe import ProbeGate, ProbeListener, run_probe
from src.core.party.jukebox import PartyJukebox
from src.core.party.identity import PartyClient, PartyClientRegistry, default_nickname
from src.core.party.relay import PartyAccess, PartyRelay
from src.core.party.game_socket import GameSocketUnavailable
from src.core.party.server import GAME_EVENTS_PATH, PARTY_PORT, PartyLanServer
from src.core.party.glowtrail import PartyGlowtrail
from src.core.party.turfline import PartyTurfline
from src.core.party.bulwark import PartyBulwark
from src.core.party.coop import CoopRoom, GAMES as COOP_GAMES
from src.core.party.swarmwatch import PartySwarmwatch
from src.core.party.arcfall import PartyArcfall
from src.core.party import arcfall, bulwark, glowtrail, masking, pulseball, rowstorm, skidfire, swarmwatch, turfline
from src.core.party.hosting import GameHosting, GameSpec, PartyGameHosts
from src.core.party.rooms import PartyGameRooms
from src.core.party.rowstorm import PartyRowstorm
from src.core.party.skidfire import PartySkidfire
from src.core.party.schedule import PartySchedule
from src.core.party.seats import PartySeats
from src.core.party.service import PartyService
from src.core.party.tally import PartyTally
from src.core.party.trace import PartyTrace, TraceCollector, clean_line
from src.core.party.vote import PartyVote

SERVER_RETRY_SECONDS = 30.0
# As long as an action request to the server may take (PartyRelay.post_action).
ACTION_TIMEOUT_SECONDS = 5.0
# How long a test answered on the own party listener may take (accept, pings, throughput both ways).
PROBE_SHARED_SECONDS = 30.0

# Every minigame with its engine and room options; the same list runs on the
# server and, for games a player hosts (ADR-0005), on that player's machine.
GAME_SPECS = (
    *(GameSpec(key, lambda view, _record, playing, rules=rules: CoopRoom(view, playing, rules),
               {"max_players": rules.limit}) for key, rules in COOP_GAMES.items()),
    GameSpec("rowstorm", lambda view, record, playing: PartyRowstorm(view, record_win=record, playing=playing),
             {"max_players": rowstorm.MAX_PLAYERS}),
    GameSpec("glowtrail", lambda view, record, playing: PartyGlowtrail(view, record_win=record, playing=playing),
             {"max_players": glowtrail.MAX_PLAYERS}),
    GameSpec("turfline", lambda view, record, playing: PartyTurfline(view, record_win=record, playing=playing),
             {"max_players": turfline.MAX_PLAYERS}),
    GameSpec("cards", lambda view, _record, playing: PartyCards(view, playing=playing),
             {"max_players": 4, "view_key": "table", "variant_key": "game", "change_types": ("cards.changed",)}),
    GameSpec("pulseball", lambda view, record, playing: PartyPulseball(view, record_win=record, playing=playing),
             {"max_players": pulseball.MAX_PER_TEAM * 2}),
    GameSpec("skidfire", lambda view, record, playing: PartySkidfire(view, record_win=record, playing=playing),
             {"max_players": skidfire.MAX_PLAYERS}),
    GameSpec("arcfall", lambda view, record, playing: PartyArcfall(view, record_win=record, playing=playing),
             {"max_players": arcfall.MAX_PLAYERS}),
    GameSpec("bulwark", lambda view, record, playing: PartyBulwark(view, record_win=record, playing=playing),
             {"max_players": bulwark.MAX_PLAYERS}),
    GameSpec("colony", lambda view, record, playing: PartyColony(view, record_win=record, playing=playing),
             {"max_players": colony_rules.MAX_PLAYERS}),
    GameSpec("swarmwatch", lambda view, record, playing: PartySwarmwatch(view, record_win=record, playing=playing),
             {"max_players": swarmwatch.MAX_PLAYERS}),
)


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
        route_info: Callable[[str], dict] | None = None,
        game_title: Callable[[str], str] | None = None,
        game_size: Callable[[str], float] | None = None,
        probe_port: int = PARTY_PORT,
        server_factory: Callable[..., PartyLanServer] = PartyLanServer,
        relay_factory: Callable[..., PartyRelay] = PartyRelay,
        headless: bool = False,
        server_settings: Callable[[], dict] | None = None,
        apply_server_settings: Callable[[dict], dict] | None = None,
        netboot_call: Callable[[str, str, dict], dict] | None = None,
        server_calls: dict[str, Callable[[dict], dict]] | None = None,
        beamer_settings: Callable[[], tuple[bool, str]] | None = None,
        beamer_port: int = BEAMER_PORT,
    ) -> None:
        self._state_dir = Path(state_dir)
        self._beamer_settings = beamer_settings or (lambda: (False, ""))
        self._beamer_port = beamer_port
        self._beamer: BeamerServer | None = None
        self._beamer_retry_at = 0.0
        self._beamer_failed = False
        self._beamer_address = (0.0, "")
        self._device_id = device_id
        self._nickname = nickname
        self._host = host
        self._port = port
        self._server_factory = server_factory
        self._join_game = join_game
        self._game_install_state = game_install_state
        self._route_info = route_info
        self._probe_port = probe_port
        self._handled_events: dict[str, float] = {}
        self._window_streams = 0
        self._last_activity: tuple[str, str] | None = None
        self._last_downloads: tuple[str, str] | None = None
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
            self.registry, PartyEventBus(), admin_identity=self.admin_identity,
            game_bus=PartyEventBus(GAME_BUS_CAPACITY),
        )
        self.service.headless = bool(headless)
        self.admin_rights = PartyAdmin(self.service, self._state_dir)
        if server_settings is not None and apply_server_settings is not None:
            self.server_admin = PartyServerAdmin(
                self.service, read=server_settings, apply=apply_server_settings, netboot=netboot_call, calls=server_calls
            )
        self.kids = PartyKids(self.service, self._state_dir)
        self.admin_rights.is_child = self.kids.is_child
        self.kids.add_child_listener(self.admin_rights.forget)
        # What the server we are a client of decided for this device; holds offline too.
        self.kids_mode = KidsMode(self._state_dir)
        self.chat = PartyChat(self.service, self._state_dir / "party-chat.json")
        self.activity = PartyActivity(self.service)
        self.vote = PartyVote(self.service)
        self.food = PartyFood(self.service, self._state_dir)
        self.tally = PartyTally(self.service, self.food, self._state_dir)
        self.files = PartyFiles(self.service, self._state_dir)
        self.jukebox = PartyJukebox(self.service, shared_name=self.files.name_of, shared_files=self.files.names)
        self.displays = BeamerDisplays()
        self.jukebox.displays = self.displays
        self.displays.on_change = self.jukebox.display_changed
        self.displays.keep = lambda: self.jukebox.player
        self.pages = PartyPages(self.service, self._state_dir)
        self.tournaments = PartyTournaments(self.service, self._state_dir)
        # The upgrade trees of the cooperative minigames live next to the other party data (LLNG-532).
        techtree.configure(self._state_dir)
        # The saved colonies of Space Engineer (LLNG-610).
        colony.configure(self._state_dir)
        # Many games of each kind at once (LLNG-392): one engine per room. Rooms that
        # players' machines run are listed and reached through game_hosts (ADR-0005).
        record, playing = self.tournaments.record_game_win, self.activity.set_minigame
        self.game_hosts = PartyGameHosts(self.service, record_win=record, playing=playing)
        game_rooms: list[PartyGameRooms] = []

        def end_running_games(client_id: str) -> None:
            for other in game_rooms:
                other.end_running(client_id)

        for spec in GAME_SPECS:
            rooms = PartyGameRooms(
                self.service, spec.prefix,
                lambda view, spec=spec: spec.factory(view, record, playing), hosts=self.game_hosts,
                before_create=end_running_games, playing=playing, **spec.options,
            )
            game_rooms.append(rooms)
            setattr(self, spec.prefix, rooms)
        self.diagnostics = PartyDiagnostics(self.service)
        # Client debugging the server switches on (LLNG-409): the switch and the files here...
        self.trace = PartyTrace(self.service, self._state_dir)
        self.seats = PartySeats(self.service, self._state_dir, server_address=self._own_address)
        self.schedule = PartySchedule(
            self.service, self._state_dir,
            ready_start=lambda option: self.service.perform(self.admin_identity(), "ready.start", option),
        )
        self.downloads = PartyDownloads(
            self.service, title_of=game_title or (lambda game_id: game_id), size_of=game_size or (lambda _game_id: 0.0)
        )
        self._file_cache: dict[tuple[str, str], tuple[bytes, str]] = {}
        # Image requests run on HTTP threads; eviction iterates the dict and must not race.
        self._file_cache_lock = threading.Lock()
        self.local_bus = PartyEventBus()
        self.relay = relay_factory(
            self.local_bus, nickname=self._nickname, on_connected=self._server_connected
        )
        # Minigames stream on their own channel (see events.GAME_BUS_CAPACITY).
        self.local_game_bus = PartyEventBus(GAME_BUS_CAPACITY)
        # Games this player hosts, and the direct way to other players' games (ADR-0005).
        self._host_games = self._read_prefs().get("host_games", True) is not False
        self.hosting = GameHosting(
            identity=self._player_identity, specs=GAME_SPECS, server_action=self.relay.post_action,
            local_bus=self.local_game_bus, host=host, port=port, server_factory=server_factory,
        )
        self.game_relay = relay_factory(self.hosting.server_tap(), path=GAME_EVENTS_PATH, primary=False)
        # ...and what this launcher collects and sends when it is a client.
        self.tracer = TraceCollector(self._trace_send, about=self._trace_about, state=self._trace_state)
        for bus, role in ((self.service.bus, "server"), (self.local_bus, "client")):
            threading.Thread(
                target=self._watch_events, args=(bus, role), daemon=True, name=f"party-{role}-events"
            ).start()

    # -- identity -----------------------------------------------------------
    def admin_identity(self) -> PartyClient:
        client_id = self._device_id()
        nickname = str(self._nickname() or "").strip() or default_nickname(client_id)
        return PartyClient(client_id=client_id, nickname=nickname[:32], admin=True)

    def _player_identity(self) -> PartyClient:
        """This machine as a player in the games it hosts (the server knows it by its device id)."""
        client = self.admin_identity()
        return PartyClient(client_id=client.client_id, nickname=client.nickname, admin=False)

    def _server_connected(self) -> None:
        self._forget_reported_activity()
        self.sync_kids_mode()
        self.hosting.server_reconnected()
        # An older server does not know the question; then debugging stays off.
        self.tracer.set_enabled(self.role == "client" and self.relay.post_action("debug.state").get("enabled") is True)

    # -- kids mode (LLNG-475) ----------------------------------------------
    def sync_kids_mode(self) -> None:
        """Ask the server about this device and keep the answer."""
        access = self.read_access()
        if self.role != "client" or access is None:
            return
        result = self.relay.post_action("kids.state")
        # An older server does not know the question, and the pairing may have changed meanwhile.
        if not result.get("ok") or self.read_access() != access:
            return
        try:
            changed = self.kids_mode.apply(access.server_id, result.get("is_child") is True, result.get("games"))
        except OSError as exc:
            logging.getLogger(__name__).warning("kids_mode_save_failed error=%s", exc)
            return
        if changed:
            self.local_bus.publish("kids.local_changed", {})

    # -- client debugging (LLNG-409) -------------------------------------------
    def _trace_send(self, name: str, payload: dict) -> dict:
        if self.role != "client":
            return {"ok": True, "message": "ok", "enabled": False}
        return self.relay.post_action(name, payload)

    def _trace_about(self) -> dict:
        from src.core.version import APP_VERSION  # noqa: PLC0415 - only read when debugging starts

        return {"version": APP_VERSION, "system": platform.platform(), "python": platform.python_version()}

    def _trace_state(self) -> dict:
        relay, games = self.relay.status(), self.game_relay.status()
        access = self.read_access()
        hosting = self.hosting.status()
        return {
            "stream": relay.get("state"), "stream_error": relay.get("last_error") or "-",
            "game_stream": games.get("state"),
            # True when the server did not answer the masked greeting and plain HTTP is used (LLNG-401).
            "plain_http": bool(access and masking._known_plain((access.address, int(access.port)))),  # noqa: SLF001
            "hosting": hosting.get("state"), "windows": self._window_streams,
        }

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
            self.schedule.set_active(role == "server")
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
            self._refresh_beamer_locked(role)
        access = self.read_access() if role == "client" else None
        self.relay.configure(access)
        self.game_relay.configure(access)
        self.hosting.set_active(role == "client" and self.host_games)
        if role == "client":
            self.relay.sync_nickname()

    def _refresh_beamer_locked(self, role: str) -> None:
        """Big screen view (LLNG-597): its own listener, so that a taken port leaves the party running."""
        if role != "server" or not self._beamer_settings()[0]:
            self._stop_beamer_locked()
            return
        if self._beamer is not None:
            self.displays.sweep()
            return
        if time.monotonic() < self._beamer_retry_at:
            return
        try:
            beamer = BeamerServer(
                self.service, displays=self.displays, frontend_dir=Path(__file__).resolve().parents[2] / "frontend",
                language=lambda: self._beamer_settings()[1], player=lambda: self.jukebox.player,
                ended=self.jukebox.display_ended, host=self._host, port=self._beamer_port,
            )
            beamer.start()
            self._beamer, self._beamer_failed = beamer, False
        except OSError as exc:
            self._beamer_retry_at = time.monotonic() + SERVER_RETRY_SECONDS
            self._beamer_failed = True
            logging.getLogger(__name__).warning("beamer_listener_start_failed error=%s", exc)

    def _stop_beamer_locked(self) -> None:
        if self._beamer is not None:
            self._beamer.close()
            self._beamer = None
        self._beamer_failed, self._beamer_retry_at = False, 0.0

    def beamer_status(self) -> dict:
        """State and address of the big screen view, as this server's settings show them."""
        with self._lock:
            beamer, failed = self._beamer, self._beamer_failed
        if beamer is None:
            return {"state": "failed" if failed else "off", "url": ""}
        # Asked with every read of the settings; looking the address up may start a program.
        checked, address = self._beamer_address
        if not address or time.monotonic() - checked > 30:
            address = self._own_address()
            self._beamer_address = (time.monotonic(), address)
        return {"state": "serving", "url": f"http://{address}:{beamer.port}/" if address else ""}

    def _stop_server_locked(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server = None

    def close(self) -> None:
        self.stop_event.set()
        with self._lock:
            self._stop_server_locked()
            self._stop_beamer_locked()
            self._role = "off"
        self.tracer.close()
        self.hosting.close()
        self.game_hosts.close()
        self.relay.close()
        self.game_relay.close()
        self.vote.close()
        self.schedule.close()
        self.local_bus.close()
        self.local_game_bus.close()
        self.service.bus.close()
        self.service.game_bus.close()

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

    @property
    def host_games(self) -> bool:
        with self._prefs_lock:
            return self._host_games

    def _write_prefs_locked(self) -> None:
        path = self._prefs_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".party-prefs-", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"share_activity": self._share_activity, "host_games": self._host_games}, handle)
            os.replace(name, path)
        finally:
            Path(name).unlink(missing_ok=True)

    def set_share_activity(self, enabled: bool) -> None:
        with self._prefs_lock:
            self._share_activity = bool(enabled)
            self._write_prefs_locked()

    def set_host_games(self, enabled: bool) -> None:
        """Host own minigames on this machine (ADR-0005); off opens them on the server."""
        with self._prefs_lock:
            self._host_games = bool(enabled)
            self._write_prefs_locked()
        self.hosting.set_active(self.role == "client" and bool(enabled))

    def _forget_reported_activity(self) -> None:
        # After a reconnect the server has dropped our activity; report it again.
        self._last_activity = None
        self._last_downloads = None

    def report_activity(self, game_id: str, title: str) -> None:
        """Send the running game (or none) to the server when it changed."""
        hidden = not self.share_activity
        if hidden:
            game_id, title = "", ""
        role = self.role
        key = (role, game_id, hidden)
        if key == self._last_activity:
            return
        # "hidden" also keeps running minigames out of the lobby.
        payload = {"game_id": game_id, "title": title, **({"hidden": True} if hidden else {})}
        if role == "server":
            result = self.service.perform(self.admin_identity(), "activity.set", payload)
        elif role == "client" and self.relay.status().get("state") == "connected":
            result = self.relay.post_action("activity.set", payload)
        else:
            return
        if result.get("ok"):
            self._last_activity = key

    def report_downloads(self, installed: list[str], update: list[str], downloading: dict[str, int]) -> None:
        """Send this device's library (or the opt-out) when it changed (LLNG-348)."""
        payload = fit_report(installed, update, downloading) if self.share_activity else {"shared": False}
        role = self.role
        key = (role, json.dumps(payload, sort_keys=True))
        if key == self._last_downloads:
            return
        if role == "server":
            result = self.service.perform(self.admin_identity(), "downloads.report", payload)
        elif role == "client" and self.relay.status().get("state") == "connected":
            result = self.relay.post_action("downloads.report", payload)
        else:
            return
        if result.get("ok"):
            self._last_downloads = key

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
        if activity.get("minigame"):
            return {"ok": False, "message": "party_join_unavailable"}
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

    def _schedule_install(self, payload: dict) -> dict:
        """Look up this device's install state of the planned games and tell the server (LLNG-426)."""
        game_ids = payload.get("game_ids")
        if not isinstance(game_ids, list) or len(game_ids) > 100 or not all(isinstance(item, str) for item in game_ids):
            return {"ok": False, "message": "party_action_invalid"}
        states = {}
        for game_id in game_ids:
            state = "unknown"
            if self._game_install_state is not None:
                try:
                    state = self._game_install_state(game_id)
                except Exception:  # noqa: BLE001 - an unreadable catalog is reported as unknown
                    state = "unknown"
            states[game_id] = state
        forwarded = {"states": states}
        if self.role == "server":
            self.service.perform(self.admin_identity(), "schedule.install_report", forwarded)
        elif self.role == "client":
            self.relay.post_action("schedule.install_report", forwarded)
        return {"ok": True, "message": "ok", "states": states}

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
        with self._file_cache_lock:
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
        with self._file_cache_lock:
            if len(self._file_cache) >= 32:
                self._file_cache.pop(next(iter(self._file_cache)))
            self._file_cache[key] = (data, content_type)
        return data, content_type

    # -- shared files (LLNG-342) --------------------------------------------
    def upload_shared(self, name: str, size: int, source, folder: str = "") -> dict:
        role = self.role
        if role == "server":
            return self.files.receive(self.admin_identity(), name, size, source, folder)
        if role == "client":
            return self.relay.upload_shared(name, size, source, folder)
        return {"ok": False, "message": "party_disabled"}

    def open_shared(self, file_id: str):
        """Return (reader, size, safe name) or None; the caller closes the reader."""
        role = self.role
        if role not in {"server", "client"} or not FILE_ID_PATTERN.fullmatch(file_id or ""):
            return None
        if role == "server":
            return self.files.open_file(file_id)
        found = self.relay.open_shared(file_id)
        if found is None:
            return None
        reader, size, name = found
        # The name ends up in a response header; do not trust the server's value.
        try:
            name = clean_file_name(name)
        except ValueError:
            name = file_id
        return reader, size, name

    def _server_game_action(self, name: str, payload: dict | None) -> tuple[str, dict | None]:
        """A minigame action over the game socket to the server (LLNG-415); None: send it as a request."""
        if not self.hosting.owns(name.partition(".")[0]):
            return "server", None
        try:
            result = self.game_relay.request(name, payload, timeout=ACTION_TIMEOUT_SECONDS)
        except GameSocketUnavailable:
            return "server", None
        return "server_socket", result if result is not None else {"ok": False, "message": "party_server_unreachable"}

    def _local_action(self, name: str, payload: dict) -> dict:
        if name == "local.share_activity":
            enabled = payload.get("enabled")
            if not isinstance(enabled, bool):
                return {"ok": False, "message": "party_action_invalid"}
            self.set_share_activity(enabled)
            self._last_activity = None
            return {"ok": True, "message": "ok", "share_activity": enabled}
        if name == "local.host_games":
            enabled = payload.get("enabled")
            if not isinstance(enabled, bool):
                return {"ok": False, "message": "party_action_invalid"}
            self.set_host_games(enabled)
            return {"ok": True, "message": "ok", "host_games": enabled}
        if name == "local.diag_check":
            return self._diag_collect()
        if name == "local.debug_ping":
            # The window times this answer and the event that follows it on its stream.
            nonce = payload.get("nonce")
            if not isinstance(nonce, str) or len(nonce) > 32:
                return {"ok": False, "message": "party_action_invalid"}
            bus = self.local_bus if self.role == "client" else self.service.bus
            if self.tracer.enabled and not bus.closed:
                bus.publish("debug.local_echo", {"nonce": nonce}, audience={self._device_id()})
            return {"ok": True, "message": "ok", "enabled": self.tracer.enabled}
        if name == "local.debug_log":
            lines = payload.get("lines")
            if not isinstance(lines, list) or len(lines) > 100:
                return {"ok": False, "message": "party_action_invalid"}
            for line in lines:
                self.tracer.add("window", text=clean_line(line))
            return {"ok": True, "message": "ok", "enabled": self.tracer.enabled}
        if name == "local.join":
            return self._join(payload)
        if name == "local.ready_respond":
            return self._ready_respond(payload)
        if name == "local.schedule_install":
            return self._schedule_install(payload)
        return {"ok": False, "message": "party_action_unknown"}

    # -- requests the server makes of this device (LLNG-347) ----------------
    def _watch_events(self, bus: PartyEventBus, role: str) -> None:
        seq = bus.head
        while not bus.closed and not self.stop_event.is_set():
            for event in bus.wait(seq, 1.0):
                seq = event.seq
                if role == "client" and self.role == role and event.type in {"kids.changed", "party.resync"}:
                    self.sync_kids_mode()
                    continue
                if role == "client" and self.role == role and event.type.startswith("debug."):
                    if event.type == "debug.state":
                        self.tracer.set_enabled(event.data.get("enabled") is True)
                    elif event.type == "debug.echo":
                        self.tracer.echoed(event.data.get("nonce"))
                    continue
                if self.role != role or not event.type.startswith("diag."):
                    continue
                handler = {"diag.listen": self._diag_listen, "diag.connect": self._diag_connect,
                           "diag.collect": self._diag_collect}.get(event.type)
                if handler is None:
                    continue
                data = event.data
                if event.type != "diag.collect" and data.get("for") != self._device_id():
                    continue
                # A reconnect may replay events; each request is carried out once.
                key = f"{event.type}:{data.get('id')}"
                if key in self._handled_events:
                    continue
                self._handled_events[key] = time.monotonic()
                while len(self._handled_events) > 200:
                    self._handled_events.pop(next(iter(self._handled_events)))
                threading.Thread(target=handler, args=(dict(data),), daemon=True, name="party-diag").start()

    def _server_action(self, name: str, payload: dict) -> dict:
        if self.role == "server":
            return self.service.perform(self.admin_identity(), name, payload)
        return self.relay.post_action(name, payload)

    def _server_address(self) -> str:
        access = self.read_access()
        return access.address if access is not None and self.role == "client" else ""

    def _own_address(self) -> str:
        """This machine's LAN address, as shown on the seat plan for the server."""
        if self._route_info is None:
            return ""
        try:
            return str(self._route_info("10.255.255.255").get("local_address") or "")
        except Exception:  # noqa: BLE001 - the plan works without the address
            logging.getLogger(__name__).warning("party_diag_route_info_failed")
            return ""

    def _diag_listen(self, data: dict) -> None:
        peer = valid_join_address(data.get("peer")) or self._server_address()
        token = str(data.get("token") or "")
        try:
            listener = ProbeListener(self._probe_port)
        except OSError as exc:
            # The port is taken, usually by this launcher itself: as the party server, or
            # as the host of a minigame. Then that listener answers the test (LLNG-410).
            gate = self._own_probe_gate()
            if gate is None:
                logging.getLogger(__name__).warning("party_diag_listen_failed error=%s", exc)
                self._server_action("diag.failed", {"id": data.get("id"), "reason": "listen_failed"})
                return
            done = gate.expect(peer, token)
            try:
                if self._server_action("diag.ready", {"id": data.get("id"), "shared": True}).get("ok"):
                    done.wait(PROBE_SHARED_SECONDS)
            finally:
                gate.forget(token)
            return
        if not self._server_action("diag.ready", {"id": data.get("id")}).get("ok"):
            listener.close()
            return
        listener.serve(peer, token)

    def _own_probe_gate(self) -> ProbeGate | None:
        with self._lock:
            server = self._server
        if server is None:
            server = self.hosting.listener()
        if server is None or getattr(server, "port", None) != self._probe_port:
            return None
        return getattr(server, "probes", None)

    def _diag_connect(self, data: dict) -> None:
        address = valid_join_address(data.get("address"))
        try:
            if not address:
                raise ConnectionError("party_diag_address_invalid")
            result = run_probe(address, self._probe_port, str(data.get("token") or ""), float(data.get("seconds") or 0),
                               shared=data.get("shared") is True)
        except (OSError, ValueError, TypeError) as exc:
            logging.getLogger(__name__).info("party_diag_connect_failed error=%s", exc)
            self._server_action("diag.failed", {"id": data.get("id"), "reason": "connect_failed"})
            return
        self._server_action("diag.result", {"id": data.get("id"), **result})

    def _diag_collect(self, _data: dict | None = None) -> dict:
        """Report this device's latency to the server and its route."""
        report: dict = {}
        target = self._server_address()
        if self.role == "client":
            samples = []
            for _ in range(5):
                started = time.monotonic()
                if self.relay.post_action("party.ping").get("ok"):
                    samples.append((time.monotonic() - started) * 1000)
            if not samples:
                return {"ok": False, "message": "party_server_unreachable"}
            report["server_ms"] = round(sorted(samples)[len(samples) // 2], 2)
        if self._route_info is not None:
            try:
                # The server has no peer to ask about; any private address shows its LAN route.
                report.update(self._route_info(target or "10.255.255.255"))
            except Exception:  # noqa: BLE001 - the latency is still worth reporting
                logging.getLogger(__name__).warning("party_diag_route_info_failed")
        return self._server_action("diag.report", report)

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
            return {"ok": True, "message": "ok", "role": "client", **relay, "share_activity": self.share_activity,
                    "host_games": self.host_games, "hosting": self.hosting.status(), "debug": self.tracer.enabled}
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
            return self.local_bus, self._device_id(), lambda: self._count_window(1), lambda: self._count_window(-1)
        return None

    def _count_window(self, change: int) -> None:
        with self._lock:
            self._window_streams = max(0, self._window_streams + change)
        self.tracer.add("window_stream", open=self._window_streams)

    def game_stream_source(self) -> tuple[PartyEventBus, str] | None:
        """Return (bus, client_id) for the local frontend's minigame stream."""
        role = self.role
        if role == "server":
            return self.service.game_bus, self.admin_identity().client_id
        if role == "client":
            return self.local_game_bus, self._device_id()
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
            started = time.monotonic()
            handled = self.hosting.handle(name, payload or {})
            if handled is not None:
                self.tracer.action(name, "game_host", time.monotonic() - started, handled)
                return handled
            route, result = self._server_game_action(name, payload)
            if result is None:
                route, result = "server", self.relay.post_action(name, payload)
            self.tracer.action(name, route, time.monotonic() - started, result)
            self.hosting.learn(name, payload or {}, result)
            return result
        return {"ok": False, "message": "party_disabled"}
