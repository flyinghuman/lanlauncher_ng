"""Game vote and ready check (LLNG-345)."""

from __future__ import annotations

import secrets
import threading
import time
from typing import Callable

from src.core.party.activity import GAME_ID_MAX_LENGTH, TITLE_MAX_LENGTH
from src.core.party.identity import PartyClient
from src.core.party.service import PartyService

MIN_OPTIONS = 2
MAX_OPTIONS = 8
VOTE_DURATION_DEFAULT = 120
VOTE_DURATION_MIN = 30
VOTE_DURATION_MAX = 900
READY_TIMEOUT_SECONDS = 180
INSTALL_STATES = ("installed", "update", "missing", "unknown")
TimerFactory = Callable[[float, Callable[[], None]], threading.Timer]


def _game_option(value: object) -> dict | None:
    if not isinstance(value, dict):
        return None
    game_id, title = value.get("game_id"), value.get("title", "")
    if not isinstance(game_id, str) or not isinstance(title, str):
        return None
    game_id = game_id.strip()
    if (
        not game_id
        or len(game_id) > GAME_ID_MAX_LENGTH
        or any(char in game_id for char in "/\\:")
        or game_id in {".", ".."}
    ):
        return None
    return {"game_id": game_id, "title": " ".join(title.split())[:TITLE_MAX_LENGTH] or game_id}


def _default_timer(delay: float, callback: Callable[[], None]) -> threading.Timer:
    timer = threading.Timer(delay, callback)
    timer.daemon = True
    return timer


class PartyVote:
    """One open game vote and one ready check at a time, kept in server memory."""

    def __init__(
        self,
        service: PartyService,
        *,
        clock: Callable[[], float] = time.time,
        timer_factory: TimerFactory = _default_timer,
    ) -> None:
        self._service = service
        self._clock = clock
        self._timer_factory = timer_factory
        self._lock = threading.RLock()
        self._poll: dict | None = None
        self._poll_timer: threading.Timer | None = None
        self._ready: dict | None = None
        self._ready_timer: threading.Timer | None = None
        for name, handler in (
            ("vote.start", self._start),
            ("vote.cast", self._cast),
            ("vote.close", self._close),
            ("vote.cancel", self._cancel),
            ("vote.state", self._state),
            ("ready.start", self._ready_start),
            ("ready.respond", self._ready_respond),
            ("ready.cancel", self._ready_cancel),
        ):
            service.register_action(name, handler)
        service.add_offline_listener(self._offline)

    def _now_ms(self) -> int:
        return int(self._clock() * 1000)

    # -- views --------------------------------------------------------------
    def _poll_view_locked(self) -> dict | None:
        poll = self._poll
        if poll is None:
            return None
        counts = {option["game_id"]: 0 for option in poll["options"]}
        for game_id in poll["votes"].values():
            counts[game_id] = counts.get(game_id, 0) + 1
        return {
            "id": poll["id"],
            "creator_id": poll["creator_id"],
            "creator": poll["creator"],
            "options": [{**option, "votes": counts[option["game_id"]]} for option in poll["options"]],
            # Who voted for what is visible: it is a LAN party, not a secret ballot.
            "votes": dict(poll["votes"]),
            "closes_at": poll["closes_at"],
            "status": poll["status"],
            "winner": poll.get("winner"),
        }

    def _ready_view_locked(self) -> dict | None:
        ready = self._ready
        if ready is None:
            return None
        return {
            "id": ready["id"],
            "creator_id": ready["creator_id"],
            "creator": ready["creator"],
            "game_id": ready["game_id"],
            "title": ready["title"],
            "expires_at": ready["expires_at"],
            "status": ready["status"],
            "participants": [dict(item) for item in ready["participants"].values()],
        }

    def _state(self, _client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            return {"ok": True, "message": "ok", "poll": self._poll_view_locked(), "ready": self._ready_view_locked()}

    def _may_manage(self, client: PartyClient, record: dict) -> bool:
        return self._service.is_manager(client) or client.client_id == record["creator_id"]

    # -- vote ---------------------------------------------------------------
    def _start(self, client: PartyClient, payload: dict) -> dict:
        raw_options = payload.get("options")
        if not isinstance(raw_options, list):
            return {"ok": False, "message": "party_action_invalid"}
        options: list[dict] = []
        for raw in raw_options:
            option = _game_option(raw)
            if option is None:
                return {"ok": False, "message": "party_action_invalid"}
            if all(item["game_id"].casefold() != option["game_id"].casefold() for item in options):
                options.append(option)
        if not MIN_OPTIONS <= len(options) <= MAX_OPTIONS:
            return {"ok": False, "message": "party_vote_options_invalid"}
        duration = payload.get("duration_seconds", VOTE_DURATION_DEFAULT)
        if type(duration) is not int or not VOTE_DURATION_MIN <= duration <= VOTE_DURATION_MAX:
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            if self._poll is not None and self._poll["status"] == "open":
                return {"ok": False, "message": "party_vote_active"}
            poll_id = secrets.token_hex(8)
            self._poll = {
                "id": poll_id,
                "creator_id": client.client_id,
                "creator": client.nickname,
                "options": options,
                "votes": {},
                "closes_at": self._now_ms() + duration * 1000,
                "status": "open",
            }
            self._poll_timer = self._timer_factory(duration, lambda: self._close_by_timer(poll_id))
            self._poll_timer.start()
            view = self._poll_view_locked()
        self._service.bus.publish("vote.started", {"poll": view})
        return {"ok": True, "message": "ok", "poll": view}

    def _open_poll_locked(self, poll_id: object) -> dict | None:
        poll = self._poll
        if poll is None or poll["id"] != poll_id or poll["status"] != "open":
            return None
        return poll

    def _cast(self, client: PartyClient, payload: dict) -> dict:
        game_id = payload.get("game_id")
        with self._lock:
            poll = self._open_poll_locked(payload.get("poll_id"))
            if poll is None:
                return {"ok": False, "message": "party_vote_not_open"}
            if not any(option["game_id"] == game_id for option in poll["options"]):
                return {"ok": False, "message": "party_action_invalid"}
            poll["votes"][client.client_id] = game_id
            view = self._poll_view_locked()
        self._service.bus.publish("vote.updated", {"poll": view})
        return {"ok": True, "message": "ok", "poll": view}

    def _finish_locked(self, status: str) -> dict:
        poll = self._poll
        assert poll is not None
        if self._poll_timer is not None:
            self._poll_timer.cancel()
            self._poll_timer = None
        poll["status"] = status
        if status == "closed":
            counts = {option["game_id"]: 0 for option in poll["options"]}
            for game_id in poll["votes"].values():
                counts[game_id] += 1
            # Ties go to the option listed first; no votes means no winner.
            best = max(counts.values(), default=0)
            winner = next((option for option in poll["options"] if best and counts[option["game_id"]] == best), None)
            poll["winner"] = dict(winner) if winner else None
        return self._poll_view_locked() or {}

    def _close(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            poll = self._open_poll_locked(payload.get("poll_id"))
            if poll is None:
                return {"ok": False, "message": "party_vote_not_open"}
            if not self._may_manage(client, poll):
                return {"ok": False, "message": "party_vote_not_allowed"}
            view = self._finish_locked("closed")
        self._service.bus.publish("vote.closed", {"poll": view})
        return {"ok": True, "message": "ok", "poll": view}

    def _close_by_timer(self, poll_id: str) -> None:
        with self._lock:
            if self._open_poll_locked(poll_id) is None:
                return
            view = self._finish_locked("closed")
        if not self._service.bus.closed:
            self._service.bus.publish("vote.closed", {"poll": view})

    def _cancel(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            poll = self._open_poll_locked(payload.get("poll_id"))
            if poll is None:
                return {"ok": False, "message": "party_vote_not_open"}
            if not self._may_manage(client, poll):
                return {"ok": False, "message": "party_vote_not_allowed"}
            view = self._finish_locked("cancelled")
        self._service.bus.publish("vote.cancelled", {"poll": view})
        return {"ok": True, "message": "ok"}

    # -- ready check --------------------------------------------------------
    def _ready_start(self, client: PartyClient, payload: dict) -> dict:
        option = _game_option(payload)
        if option is None:
            return {"ok": False, "message": "party_action_invalid"}
        participants = {
            item["client_id"]: {
                "client_id": item["client_id"],
                "nickname": item["nickname"],
                "ready": None,
                "install": "unknown",
                "online": True,
            }
            for item in self._service.online_clients()
            if item.get("online")
        }
        with self._lock:
            if self._ready is not None and self._ready["status"] == "open":
                return {"ok": False, "message": "party_ready_active"}
            check_id = secrets.token_hex(8)
            self._ready = {
                "id": check_id,
                "creator_id": client.client_id,
                "creator": client.nickname,
                **option,
                "expires_at": self._now_ms() + READY_TIMEOUT_SECONDS * 1000,
                "status": "open",
                "participants": participants,
            }
            self._ready_timer = self._timer_factory(READY_TIMEOUT_SECONDS, lambda: self._ready_expire(check_id))
            self._ready_timer.start()
            view = self._ready_view_locked()
        self._service.bus.publish("ready.started", {"ready": view})
        return {"ok": True, "message": "ok", "ready": view}

    def _ready_finish_locked(self, status: str) -> dict:
        ready = self._ready
        assert ready is not None
        if self._ready_timer is not None:
            self._ready_timer.cancel()
            self._ready_timer = None
        ready["status"] = status
        return self._ready_view_locked() or {}

    def _ready_respond(self, client: PartyClient, payload: dict) -> dict:
        ready_value = payload.get("ready")
        install = payload.get("install", "unknown")
        if ready_value is not None and not isinstance(ready_value, bool):
            return {"ok": False, "message": "party_action_invalid"}
        if install not in INSTALL_STATES:
            return {"ok": False, "message": "party_action_invalid"}
        finished = False
        with self._lock:
            ready = self._ready
            if ready is None or ready["id"] != payload.get("check_id") or ready["status"] != "open":
                return {"ok": False, "message": "party_ready_not_open"}
            participant = ready["participants"].get(client.client_id)
            if participant is None:
                return {"ok": False, "message": "party_ready_not_participant"}
            participant["install"] = install
            if ready_value is not None:
                participant["ready"] = ready_value
            online = [item for item in ready["participants"].values() if item["online"]]
            if online and all(item["ready"] is True for item in online):
                view = self._ready_finish_locked("complete")
                finished = True
            else:
                view = self._ready_view_locked()
        self._service.bus.publish("ready.finished" if finished else "ready.updated", {"ready": view})
        return {"ok": True, "message": "ok", "ready": view}

    def _ready_cancel(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            ready = self._ready
            if ready is None or ready["id"] != payload.get("check_id") or ready["status"] != "open":
                return {"ok": False, "message": "party_ready_not_open"}
            if not self._may_manage(client, ready):
                return {"ok": False, "message": "party_vote_not_allowed"}
            view = self._ready_finish_locked("cancelled")
        self._service.bus.publish("ready.finished", {"ready": view})
        return {"ok": True, "message": "ok"}

    def _ready_expire(self, check_id: str) -> None:
        with self._lock:
            ready = self._ready
            if ready is None or ready["id"] != check_id or ready["status"] != "open":
                return
            view = self._ready_finish_locked("expired")
        if not self._service.bus.closed:
            self._service.bus.publish("ready.finished", {"ready": view})

    def _offline(self, client_id: str) -> None:
        with self._lock:
            ready = self._ready
            if ready is None or ready["status"] != "open" or client_id not in ready["participants"]:
                return
            ready["participants"][client_id]["online"] = False
            online = [item for item in ready["participants"].values() if item["online"]]
            # Whoever left no longer blocks a check the rest already confirmed.
            finished = bool(online) and all(item["ready"] is True for item in online)
            view = self._ready_finish_locked("complete") if finished else self._ready_view_locked()
        if not self._service.bus.closed:
            self._service.bus.publish("ready.finished" if finished else "ready.updated", {"ready": view})

    def close(self) -> None:
        with self._lock:
            for timer in (self._poll_timer, self._ready_timer):
                if timer is not None:
                    timer.cancel()
