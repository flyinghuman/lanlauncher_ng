"""Read-only big screen view of the LAN party for a projector or TV (LLNG-597, ADR-0009).

The page needs no pairing: anyone in the LAN may open it, so ``snapshot`` copies single, named fields and never
passes a record of the party features through. The only thing a screen may do is play the jukebox, and only the
one an administrator chose: it proves that with the random id its page made up, which is never published.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, urlparse

from src.core.api.http_server import ExclusiveThreadingHTTPServer
from src.core.party.files import CHUNK_BYTES, FILE_ID_PATTERN
from src.core.party.identity import PartyClient
from src.core.party.service import PartyService, RateLimiter

BEAMER_PORT = 28387
HANDLE_PREFIX = "display:"
SECRET_PATTERN = re.compile(r"^[a-f0-9]{32}$")
HANDLE_PATTERN = re.compile(r"^display:[a-f0-9]{12}$")
MAX_DISPLAYS = 16
DISPLAY_TIMEOUT_SECONDS = 10.0
CACHE_SECONDS = 1.0
CHAT_LINES = 12
ANNOUNCEMENTS = 5
SCHEDULE_ENTRIES = 6
QUEUE_LINES = 5
MAX_BODY_BYTES = 1024
# The viewer the party features are asked as: no administrator, no orders, no votes of its own.
_VIEWER = PartyClient(client_id="beamer-view", nickname="Beamer", admin=False)
_PAGE_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/beamer.js": ("beamer.js", "text/javascript; charset=utf-8"),
    "/beamer.css": ("beamer.css", "text/css; charset=utf-8"),
}
_AUDIO_TYPES = {
    ".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".oga": "audio/ogg", ".opus": "audio/ogg",
    ".m4a": "audio/mp4", ".aac": "audio/aac", ".flac": "audio/flac", ".wav": "audio/wav",
}


class BeamerDisplays:
    """The screens that show the page now. A screen is known to others only by a handle derived from its secret."""

    def __init__(self, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._seen: dict[str, float] = {}
        self.on_change: Callable[[str], None] = lambda _handle: None
        # The chosen screen gets a place even when made-up ids fill the list.
        self.keep: Callable[[], str] = lambda: ""

    @staticmethod
    def handle(secret: str) -> str:
        return HANDLE_PREFIX + hashlib.sha256(secret.encode("ascii")).hexdigest()[:12]

    @staticmethod
    def name(handle: str) -> str:
        return f"Beamer {handle[len(HANDLE_PREFIX):][:4]}"

    def seen(self, secret: str) -> str:
        handle = self.handle(secret)
        with self._lock:
            now = self._clock()
            # A full list takes no newcomers: pushing others out would let made-up ids make every client reload.
            if handle not in self._seen and len(self._seen) >= MAX_DISPLAYS and handle != self.keep():
                return handle
            new = now - self._seen.get(handle, -DISPLAY_TIMEOUT_SECONDS * 2) > DISPLAY_TIMEOUT_SECONDS
            self._seen[handle] = now
        if new:
            self.on_change(handle)
        return handle

    def is_online(self, handle: str) -> bool:
        with self._lock:
            return self._clock() - self._seen.get(handle, -DISPLAY_TIMEOUT_SECONDS * 2) <= DISPLAY_TIMEOUT_SECONDS

    def resolve(self, handle: str) -> PartyClient | None:
        """Any screen handle has a name, also one that is offline; whether it is there is ``is_online``."""
        if not HANDLE_PATTERN.fullmatch(handle):
            return None
        return PartyClient(client_id=handle, nickname=self.name(handle), admin=False)

    def listing(self) -> list[dict]:
        with self._lock:
            now = self._clock()
            online = sorted(handle for handle, at in self._seen.items() if now - at <= DISPLAY_TIMEOUT_SECONDS)
        return [{"client_id": handle, "nickname": self.name(handle), "online": True} for handle in online]

    def sweep(self) -> None:
        """Forget screens that stopped asking and report each once; they cannot say goodbye."""
        with self._lock:
            now = self._clock()
            gone = [handle for handle, at in self._seen.items() if now - at > DISPLAY_TIMEOUT_SECONDS]
            for handle in gone:
                del self._seen[handle]
        for handle in gone:
            self.on_change(handle)


def _ask(service: PartyService, action: str) -> dict:
    result = service.perform(_VIEWER, action, {})
    return result if result.get("ok") else {}


def _schedule(data: dict) -> list[dict]:
    now = data.get("now_ms", 0)
    entries = sorted((e for e in data.get("entries", []) if e["end_ms"] > now), key=lambda e: e["start_ms"])
    return [
        {"title": e.get("title", ""), "kind": e.get("kind", ""), "start_ms": e["start_ms"], "end_ms": e["end_ms"],
         "running": e["start_ms"] <= now}
        for e in entries[:SCHEDULE_ENTRIES]
    ]


def _playing(service: PartyService) -> list[dict]:
    games: dict[str, dict] = {}
    for member in service.online_clients():
        activity = member.get("activity") if member.get("online") else None
        if not activity or not activity.get("game_id"):
            continue
        game = games.setdefault(
            str(activity["game_id"]).lower(),
            {"title": str(activity.get("title") or activity["game_id"]), "minigame": bool(activity.get("minigame")),
             "players": []},
        )
        game["players"].append(str(member.get("nickname", "")))
    return sorted(games.values(), key=lambda game: (-len(game["players"]), game["title"].casefold()))


def _tournament(item: dict) -> dict:
    names = {entrant["id"]: entrant["name"] for entrant in item.get("entrants", [])}
    return {
        "title": item.get("title", ""), "status": item.get("status", ""), "format": item.get("format", ""),
        "entrants": list(names.values()),
        "matches": [
            {"bracket": m.get("bracket", ""), "round": m.get("round", 0), "status": m.get("status", ""),
             "a": names.get(m.get("a"), ""), "b": names.get(m.get("b"), ""),
             "score_a": m.get("score_a"), "score_b": m.get("score_b")}
            for m in item.get("matches", [])
        ],
        "standings": [
            {"name": names.get(row.get("entrant"), ""), "wins": row.get("wins", 0), "losses": row.get("losses", 0),
             "draws": row.get("draws", 0), "points": row.get("points")}
            for row in item.get("standings", [])
        ],
    }


def _poll(poll: dict | None) -> dict | None:
    if not poll or poll.get("status") != "open":
        return None
    return {
        "closes_at": poll.get("closes_at"),
        "options": [{"title": o.get("title", ""), "votes": o.get("votes", 0)} for o in poll.get("options", [])],
    }


def _ready(ready: dict | None) -> dict | None:
    if not ready or ready.get("status") != "open":
        return None
    return {
        "title": ready.get("title", ""), "expires_at": ready.get("expires_at"),
        "participants": [
            {"name": p.get("nickname", ""), "ready": p.get("ready")}
            for p in ready.get("participants", []) if p.get("online", True)
        ],
    }


def snapshot(service: PartyService) -> dict:
    """Everything a screen shows, the same for every screen."""
    schedule = _ask(service, "schedule.state")
    chat = _ask(service, "chat.history")
    vote = _ask(service, "vote.state")
    jukebox = _ask(service, "jukebox.state")
    current = jukebox.get("current")
    return {
        "name": service.admin().nickname,
        "food": _ask(service, "food.state").get("food", {}).get("status", "closed"),
        "schedule": _schedule(schedule),
        "playing": _playing(service),
        "tournaments": [
            _tournament(item) for item in _ask(service, "tournament.state").get("tournaments", [])
            if item.get("status") in {"signup", "running"}
        ],
        "poll": _poll(vote.get("poll")),
        "ready": _ready(vote.get("ready")),
        "chat": [
            {"name": m.get("nickname", ""), "text": m.get("text", ""), "admin": bool(m.get("admin"))}
            for m in chat.get("messages", [])[-CHAT_LINES:]
        ],
        "announcements": [
            {"id": a.get("id", ""), "text": a.get("text", ""), "level": a.get("level", "info"), "ts": a.get("ts", 0)}
            for a in chat.get("announcements", [])[-ANNOUNCEMENTS:]
        ],
        "jukebox": {
            "current": {"id": current["id"], "title": current["title"], "requester": current["requester"],
                        "file_id": current["file_id"] or "", "random": bool(current.get("random"))} if current else None,
            "queue": [
                {"title": s["title"], "requester": s["requester"], "votes": s["votes"]}
                for s in jukebox.get("queue", [])[:QUEUE_LINES]
            ],
            "queued": len(jukebox.get("queue", [])),
            "paused": bool(jukebox.get("paused")),
            "random_ready": bool(jukebox.get("random_ready")),
            "volume": jukebox.get("volume", 0),
        },
    }


def _strings(frontend_dir: Path, language: str) -> dict:
    path = frontend_dir / "app" / "locales" / ("de" if language == "de" else "en") / "ui.json"
    values = json.loads(path.read_text(encoding="utf-8"))
    return {key: value for key, value in values.items() if key.startswith("beamer.")}


class BeamerServer:
    """The HTTP listener of the big screen view; separate from the party API, which needs a paired device."""

    def __init__(
        self,
        service: PartyService,
        *,
        displays: BeamerDisplays,
        frontend_dir: Path,
        language: Callable[[], str] = lambda: "",
        player: Callable[[], str] = lambda: "",
        ended: Callable[[str, str], dict] = lambda _handle, _after: {"ok": False},
        host: str = "0.0.0.0",
        port: int = BEAMER_PORT,
    ) -> None:
        self.service = service
        self.displays = displays
        self._frontend = Path(frontend_dir)
        self._language = language
        self._player = player
        self._ended = ended
        self._limiter = RateLimiter(10.0, 40.0)
        self._cache: tuple[float, dict] | None = None
        self._cache_lock = threading.Lock()
        self._httpd = ExclusiveThreadingHTTPServer((host, port), self._handler_class())
        self._httpd.daemon_threads = True
        self.port = int(self._httpd.server_address[1])
        self._thread = threading.Thread(
            target=self._httpd.serve_forever, kwargs={"poll_interval": 0.5}, daemon=True, name="beamer-server"
        )

    def start(self) -> None:
        self._thread.start()

    def close(self) -> None:
        if self._thread.is_alive():
            self._httpd.shutdown()
        self._httpd.server_close()
        if self._thread.is_alive():
            self._thread.join(timeout=2)

    def data(self, secret: str) -> dict:
        with self._cache_lock:
            now = time.monotonic()
            if self._cache is None or now - self._cache[0] >= CACHE_SECONDS:
                self._cache = (now, snapshot(self.service))
            shared = self._cache[1]
        handle = self.displays.seen(secret) if SECRET_PATTERN.fullmatch(secret) else ""
        return {
            **shared,
            "utc_offset_min": int(datetime.now().astimezone().utcoffset().total_seconds() // 60),
            "language": self._language(),
            "display": {"name": self.displays.name(handle) if handle else "",
                        "is_player": bool(handle) and handle == self._player()},
        }

    def may_play(self, secret: str, file_id: str) -> bool:
        """Only the chosen screen gets audio, and only the song that is on now."""
        if not SECRET_PATTERN.fullmatch(secret) or self.displays.handle(secret) != self._player():
            return False
        current = _ask(self.service, "jukebox.state").get("current")
        return bool(current) and current.get("file_id") == file_id

    def _handler_class(self) -> type[BaseHTTPRequestHandler]:
        owner = self

        class BeamerHandler(BaseHTTPRequestHandler):
            server_version = "LLNG-Beamer/1"
            timeout = 30

            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                pass  # every screen asks every two seconds, and the address carries its secret

            def _head(self, status: int, content_type: str, length: int, extra: dict | None = None) -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(length))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Security-Policy", "default-src 'self'")
                self.send_header("Referrer-Policy", "no-referrer")
                for name, value in {"Cache-Control": "no-store", **(extra or {})}.items():
                    self.send_header(name, value)
                self.end_headers()

            def _body(self, body: bytes, content_type: str, status: int = HTTPStatus.OK,
                      extra: dict | None = None) -> None:
                self._head(status, content_type, len(body), extra)
                self.wfile.write(body)

            def _json(self, payload: dict, status: int = HTTPStatus.OK) -> None:
                self._body(json.dumps(payload).encode("utf-8"), "application/json", status)

            def do_GET(self) -> None:  # noqa: N802 - stdlib API signature
                try:
                    self._get()
                except OSError:
                    pass  # the screen went away

            def _get(self) -> None:
                if not owner._limiter.allow(self.client_address[0]):
                    self._json({"ok": False, "message": "party_rate_limited"}, HTTPStatus.TOO_MANY_REQUESTS)
                    return
                parsed = urlparse(self.path)
                query = parse_qs(parsed.query)
                secret = query.get("d", [""])[0]
                if parsed.path in _PAGE_FILES:
                    name, content_type = _PAGE_FILES[parsed.path]
                    self._body((owner._frontend / "beamer" / name).read_bytes(), content_type)
                    return
                if parsed.path == "/strings":
                    self._json(_strings(owner._frontend, query.get("lang", [""])[0]))
                    return
                if parsed.path == "/data":
                    data = owner.data(secret)
                    body = json.dumps(data).encode("utf-8")
                    etag = f'"{hashlib.sha256(body).hexdigest()[:20]}"'
                    # The server's clock goes beside the body: a TV stick's own clock is often wrong.
                    extra = {"ETag": etag, "X-Server-Time": str(int(time.time() * 1000))}
                    if self.headers.get("If-None-Match") == etag:
                        self._head(HTTPStatus.NOT_MODIFIED, "application/json", 0, extra)
                        return
                    self._body(body, "application/json", extra=extra)
                    return
                if parsed.path.startswith("/audio/"):
                    self._audio(parsed.path[len("/audio/"):], secret)
                    return
                self._json({"ok": False, "message": "party_not_found"}, HTTPStatus.NOT_FOUND)

            def _audio(self, file_id: str, secret: str) -> None:
                files = owner.service.shared_files
                found = None
                if files is not None and FILE_ID_PATTERN.fullmatch(file_id) and owner.may_play(secret, file_id):
                    found = files.open_file(file_id)
                if found is None:
                    self._json({"ok": False, "message": "party_not_found"}, HTTPStatus.NOT_FOUND)
                    return
                handle, size, name = found
                with handle:
                    start, end, status, extra = 0, size - 1, HTTPStatus.OK, {"Accept-Ranges": "bytes"}
                    wanted = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
                    if wanted and any(wanted.groups()):
                        first, last = wanted.groups()
                        start = int(first) if first else max(0, size - int(last))
                        end = min(int(last), size - 1) if first and last else size - 1
                        if start > end:
                            self._head(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE, "text/plain", 0,
                                       {"Content-Range": f"bytes */{size}"})
                            return
                        status = HTTPStatus.PARTIAL_CONTENT
                        extra["Content-Range"] = f"bytes {start}-{end}/{size}"
                    content_type = _AUDIO_TYPES.get(Path(name).suffix.lower(), "application/octet-stream")
                    self._head(status, content_type, end - start + 1, extra)
                    handle.seek(start)
                    left = end - start + 1
                    while left > 0 and (chunk := handle.read(min(CHUNK_BYTES, left))):
                        self.wfile.write(chunk)
                        left -= len(chunk)

            def do_POST(self) -> None:  # noqa: N802 - stdlib API signature
                try:
                    if not owner._limiter.allow(self.client_address[0]):
                        self._json({"ok": False, "message": "party_rate_limited"}, HTTPStatus.TOO_MANY_REQUESTS)
                        return
                    length = int(self.headers.get("Content-Length", "-1"))
                    if urlparse(self.path).path != "/ended" or not 0 <= length <= MAX_BODY_BYTES:
                        self._json({"ok": False, "message": "party_not_found"}, HTTPStatus.NOT_FOUND)
                        return
                    payload = json.loads(self.rfile.read(length))
                    secret, after = payload.get("display"), payload.get("after")
                    if not isinstance(secret, str) or not SECRET_PATTERN.fullmatch(secret) or not isinstance(after, str):
                        raise ValueError("party_action_invalid")
                    with owner._cache_lock:
                        owner._cache = None
                    self._json(owner._ended(owner.displays.handle(secret), after))
                except (ValueError, AttributeError):
                    self._json({"ok": False, "message": "party_action_invalid"}, HTTPStatus.BAD_REQUEST)
                except OSError:
                    logging.getLogger(__name__).debug("beamer_post_dropped")

        return BeamerHandler
