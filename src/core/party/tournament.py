"""LAN party tournaments: sign-up, results entered by admins, history (LLNG-346)."""

from __future__ import annotations

import json
import os
import random
import secrets
import tempfile
import threading
import time
import unicodedata
from pathlib import Path
from typing import Callable

from src.core.party import bracket
from src.core.party.identity import PartyClient
from src.core.party.service import PartyService

MAX_TOURNAMENTS = 30
MAX_ENTRANTS = {"single": 32, "double": 32, "round_robin": 16}
MIN_ENTRANTS = {"single": 2, "double": 3, "round_robin": 2}
MAX_TEAM_SIZE = 16
MAX_SCORE = 9999
TITLE_MAX_LENGTH = 60
NAME_MAX_LENGTH = 32


def _clean_text(value: object, limit: int, error: str, *, required: bool = True) -> str:
    if not isinstance(value, str):
        raise ValueError(error)
    text = unicodedata.normalize("NFC", " ".join(value.split()))
    if len(text) > limit or (required and not text):
        raise ValueError(error)
    if any(unicodedata.category(char) in {"Cc", "Cf", "Cs", "Co", "Cn"} for char in text):
        raise ValueError(error)
    return text


class PartyTournaments:
    def __init__(
        self,
        service: PartyService,
        state_dir: Path | None,
        *,
        clock: Callable[[], float] = time.time,
        shuffle: Callable[[list], None] = random.shuffle,
    ) -> None:
        self._service = service
        self._clock = clock
        self._shuffle = shuffle
        self._storage = state_dir / "party-tournaments.json" if state_dir is not None else None
        self._lock = threading.RLock()
        self._tournaments: list[dict] = self._load()
        for name, handler, manager_only in (
            ("tournament.state", self._get_state, False),
            ("tournament.join", self._join, False),
            ("tournament.leave", self._leave, False),
            ("tournament.create", self._create, True),
            ("tournament.add_entrant", self._add_entrant, True),
            ("tournament.remove_entrant", self._remove_entrant, True),
            ("tournament.start", self._start, True),
            ("tournament.set_result", self._set_result, True),
            ("tournament.clear_result", self._clear_result, True),
            ("tournament.delete", self._delete, True),
            ("tournament.update", self._update, True),
            ("tournament.reopen", self._reopen, True),
        ):
            service.register_action(name, handler, manager_only=manager_only)

    # -- persistence --------------------------------------------------------
    def _load(self) -> list[dict]:
        if self._storage is None:
            return []
        try:
            data = json.loads(self._storage.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return []
        loaded = []
        for item in data[:MAX_TOURNAMENTS] if isinstance(data, list) else []:
            try:
                # Building the view proves the record is usable.
                self._view(item, PartyClient("", "", False))
            except (KeyError, TypeError, ValueError, IndexError, StopIteration):
                continue
            loaded.append(item)
        return loaded

    def _changed_locked(self, tournament_id: str) -> None:
        if self._storage is not None:
            self._storage.parent.mkdir(parents=True, exist_ok=True)
            fd, name = tempfile.mkstemp(prefix=".party-tournaments-", dir=self._storage.parent)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump(self._tournaments, handle, ensure_ascii=False)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(name, self._storage)
            finally:
                Path(name).unlink(missing_ok=True)
        self._service.bus.publish("tournament.changed", {"id": tournament_id})

    # -- views --------------------------------------------------------------
    @staticmethod
    def _schedule(item: dict) -> tuple[list[bracket.Match], dict[str, dict]]:
        if item["status"] == "signup":
            return [], {}
        matches = bracket.build_matches(item["format"], len(item["seeds"]))
        return matches, bracket.resolve(matches, item["seeds"], item["results"])

    @staticmethod
    def _entrant_of(item: dict, client_id: str) -> dict | None:
        # Guests have no device and therefore an empty id.
        if not client_id:
            return None
        return next(
            (e for e in item["entrants"] if any(member["client_id"] == client_id for member in e["members"])), None
        )

    def _view(self, item: dict, client: PartyClient) -> dict:
        matches, states = self._schedule(item)
        mine = self._entrant_of(item, client.client_id)
        match_views = []
        for match in matches:
            state = states[match.id]
            playing = mine is not None and mine["id"] in (state["a"], state["b"])
            match_views.append(
                {
                    "id": match.id,
                    "bracket": match.bracket,
                    "round": match.round,
                    "mine": playing,
                    **{key: state[key] for key in ("a", "b", "winner", "status", "score_a", "score_b")},
                }
            )
        table = bracket.standings(item["format"], matches, item["seeds"], states) if matches else []
        return {
            **{key: item[key] for key in ("id", "title", "game", "format", "team_size", "status", "created", "finished")},
            "entrants": [
                {
                    "id": entrant["id"],
                    "name": entrant["name"],
                    "members": [member["name"] for member in entrant["members"]],
                    "mine": mine is not None and entrant["id"] == mine["id"],
                }
                for entrant in item["entrants"]
            ],
            "matches": match_views,
            "standings": table,
        }

    def _get_state(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            return {
                "ok": True,
                "message": "ok",
                "tournaments": [self._view(item, client) for item in reversed(self._tournaments)],
                "can_manage": self._service.is_manager(client),
            }

    def _find_locked(self, payload: dict, *, status: str | None = None) -> dict:
        item = next((entry for entry in self._tournaments if entry["id"] == payload.get("id")), None)
        if item is None:
            raise ValueError("party_tournament_unknown")
        if status is not None and item["status"] != status:
            raise ValueError("party_tournament_closed" if status == "signup" else "party_tournament_not_running")
        return item

    # -- setup --------------------------------------------------------------
    def _create(self, _client: PartyClient, payload: dict) -> dict:
        title = _clean_text(payload.get("title"), TITLE_MAX_LENGTH, "party_tournament_title_invalid")
        game = _clean_text(
            payload.get("game", ""), TITLE_MAX_LENGTH, "party_tournament_title_invalid", required=False
        )
        format_name, team_size = payload.get("format"), payload.get("team_size", 1)
        if format_name not in bracket.FORMATS or type(team_size) is not int or not 1 <= team_size <= MAX_TEAM_SIZE:
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            if len(self._tournaments) >= MAX_TOURNAMENTS:
                # The oldest finished one makes room; open ones are never dropped.
                oldest = next((item for item in self._tournaments if item["status"] == "finished"), None)
                if oldest is None:
                    return {"ok": False, "message": "party_tournament_limit_reached"}
                self._tournaments.remove(oldest)
            item = {
                "id": secrets.token_hex(8),
                "title": title,
                "game": game,
                "format": format_name,
                "team_size": team_size,
                "status": "signup",
                "entrants": [],
                "seeds": [],
                "results": {},
                "created": int(self._clock() * 1000),
                "finished": 0,
            }
            self._tournaments.append(item)
            self._changed_locked(item["id"])
        return {"ok": True, "message": "ok", "id": item["id"]}

    def _update(self, _client: PartyClient, payload: dict) -> dict:
        """Change name and game at any time; mode and team size only while sign-up is open."""
        title = _clean_text(payload.get("title"), TITLE_MAX_LENGTH, "party_tournament_title_invalid")
        game = _clean_text(
            payload.get("game", ""), TITLE_MAX_LENGTH, "party_tournament_title_invalid", required=False
        )
        with self._lock:
            item = self._find_locked(payload)
            format_name = payload.get("format", item["format"])
            team_size = payload.get("team_size", item["team_size"])
            if format_name not in bracket.FORMATS or type(team_size) is not int or not 1 <= team_size <= MAX_TEAM_SIZE:
                return {"ok": False, "message": "party_action_invalid"}
            if (format_name, team_size) != (item["format"], item["team_size"]):
                if item["status"] != "signup":
                    return {"ok": False, "message": "party_tournament_closed"}
                if len(item["entrants"]) > MAX_ENTRANTS[format_name]:
                    return {"ok": False, "message": "party_tournament_full"}
                if any(len(entrant["members"]) > team_size for entrant in item["entrants"]):
                    return {"ok": False, "message": "party_tournament_team_full"}
            item.update(title=title, game=game, format=format_name, team_size=team_size)
            self._changed_locked(item["id"])
        return {"ok": True, "message": "ok"}

    def _reopen(self, _client: PartyClient, payload: dict) -> dict:
        """Back to sign-up so that entrants can change; the draw and all results go."""
        with self._lock:
            item = self._find_locked(payload)
            if item["status"] == "signup":
                return {"ok": False, "message": "party_tournament_not_running"}
            item.update(status="signup", seeds=[], results={}, finished=0)
            self._changed_locked(item["id"])
        return {"ok": True, "message": "ok"}

    def _new_entrant_locked(self, item: dict, name: str, members: list[dict]) -> dict:
        if len(item["entrants"]) >= MAX_ENTRANTS[item["format"]]:
            raise ValueError("party_tournament_full")
        if any(entrant["name"].casefold() == name.casefold() for entrant in item["entrants"]):
            raise ValueError("party_tournament_name_taken")
        entrant = {"id": secrets.token_hex(8), "name": name, "members": members}
        item["entrants"].append(entrant)
        return entrant

    def _join(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            item = self._find_locked(payload, status="signup")
            if self._entrant_of(item, client.client_id) is not None:
                return {"ok": False, "message": "party_tournament_already_joined"}
            member = {"client_id": client.client_id, "name": client.nickname}
            if item["team_size"] == 1:
                self._new_entrant_locked(item, client.nickname, [member])
            else:
                name = _clean_text(payload.get("team"), NAME_MAX_LENGTH, "party_tournament_team_invalid")
                team = next((e for e in item["entrants"] if e["name"].casefold() == name.casefold()), None)
                if team is None:
                    self._new_entrant_locked(item, name, [member])
                elif len(team["members"]) >= item["team_size"]:
                    return {"ok": False, "message": "party_tournament_team_full"}
                else:
                    team["members"].append(member)
            self._changed_locked(item["id"])
        return {"ok": True, "message": "ok"}

    def _leave(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            item = self._find_locked(payload, status="signup")
            entrant = self._entrant_of(item, client.client_id)
            if entrant is None:
                return {"ok": False, "message": "party_tournament_unknown_entrant"}
            entrant["members"] = [m for m in entrant["members"] if m["client_id"] != client.client_id]
            if not entrant["members"]:
                item["entrants"].remove(entrant)
            self._changed_locked(item["id"])
        return {"ok": True, "message": "ok"}

    def _add_entrant(self, _client: PartyClient, payload: dict) -> dict:
        """Enter someone without a launcher: alone, as a whole team or into a team."""
        name = _clean_text(payload.get("name"), NAME_MAX_LENGTH, "party_tournament_team_invalid")
        team_name = _clean_text(
            payload.get("team", ""), NAME_MAX_LENGTH, "party_tournament_team_invalid", required=False
        )
        with self._lock:
            item = self._find_locked(payload, status="signup")
            if item["team_size"] == 1 or not team_name:
                self._new_entrant_locked(item, name, [])
            else:
                guest = {"client_id": "", "name": name}
                team = next((e for e in item["entrants"] if e["name"].casefold() == team_name.casefold()), None)
                if team is None:
                    self._new_entrant_locked(item, team_name, [guest])
                elif len(team["members"]) >= item["team_size"]:
                    return {"ok": False, "message": "party_tournament_team_full"}
                else:
                    team["members"].append(guest)
            self._changed_locked(item["id"])
        return {"ok": True, "message": "ok"}

    def _remove_entrant(self, _client: PartyClient, payload: dict) -> dict:
        with self._lock:
            item = self._find_locked(payload, status="signup")
            entrant = next((e for e in item["entrants"] if e["id"] == payload.get("entrant")), None)
            if entrant is None:
                return {"ok": False, "message": "party_tournament_unknown_entrant"}
            item["entrants"].remove(entrant)
            self._changed_locked(item["id"])
        return {"ok": True, "message": "ok"}

    def _start(self, _client: PartyClient, payload: dict) -> dict:
        with self._lock:
            item = self._find_locked(payload, status="signup")
            if len(item["entrants"]) < MIN_ENTRANTS[item["format"]]:
                return {"ok": False, "message": "party_tournament_too_few"}
            seeds = [entrant["id"] for entrant in item["entrants"]]
            self._shuffle(seeds)
            item.update(status="running", seeds=seeds)
            self._changed_locked(item["id"])
        return {"ok": True, "message": "ok"}

    def _delete(self, _client: PartyClient, payload: dict) -> dict:
        with self._lock:
            item = self._find_locked(payload)
            self._tournaments.remove(item)
            self._changed_locked(item["id"])
        return {"ok": True, "message": "ok"}

    def record_game_win(self, winner_client: str, loser_client: str, game: str = "Rowstorm") -> str | None:
        """Enter a minigame duel into the waiting match of these two, if there is one.

        Only single-player tournaments whose game is named like the minigame
        (Rowstorm, Glowtrail) count. Returns the tournament id, or None when no
        match is waiting.
        """
        with self._lock:
            for item in self._tournaments:
                if item["status"] != "running" or item["team_size"] != 1:
                    continue
                if item["game"].casefold() != game.casefold():
                    continue
                winner, loser = (self._entrant_of(item, client) for client in (winner_client, loser_client))
                if winner is None or loser is None:
                    continue
                matches, states = self._schedule(item)
                for match in matches:
                    state = states[match.id]
                    if state["status"] != "ready" or {state["a"], state["b"]} != {winner["id"], loser["id"]}:
                        continue
                    a_won = state["a"] == winner["id"]
                    item["results"][match.id] = {"a": int(a_won), "b": int(not a_won)}
                    self._finish_if_complete_locked(item)
                    self._changed_locked(item["id"])
                    return item["id"]
        return None

    # -- results ------------------------------------------------------------
    def _finish_if_complete_locked(self, item: dict) -> None:
        matches, states = self._schedule(item)
        complete = bracket.is_complete(matches, states)
        finished = item["finished"] or int(self._clock() * 1000)
        item.update(status="finished" if complete else "running", finished=finished if complete else 0)

    def _result_target_locked(self, payload: dict) -> tuple[dict, list[bracket.Match], str, dict]:
        item = self._find_locked(payload)
        if item["status"] == "signup":
            raise ValueError("party_tournament_not_running")
        matches, states = self._schedule(item)
        match_id = payload.get("match")
        if not isinstance(match_id, str) or match_id not in states:
            raise ValueError("party_tournament_match_unknown")
        return item, matches, match_id, states[match_id]

    def _drop_later_locked(self, item: dict, matches: list[bracket.Match], match_id: str, payload: dict) -> bool:
        """Remove results that build on ``match_id``, only if the admin agreed to it."""
        later = bracket.dependants(matches, match_id) & item["results"].keys()
        if later and payload.get("discard_later") is not True:
            return False
        for other in later:
            del item["results"][other]
        return True

    def _set_result(self, _client: PartyClient, payload: dict) -> dict:
        """Enter a result or correct it, also after the tournament has ended."""
        score_a, score_b = payload.get("score_a"), payload.get("score_b")
        if any(type(score) is not int or not 0 <= score <= MAX_SCORE for score in (score_a, score_b)):
            return {"ok": False, "message": "party_tournament_score_invalid"}
        with self._lock:
            item, matches, match_id, state = self._result_target_locked(payload)
            if state["status"] not in ("ready", "done"):
                return {"ok": False, "message": "party_tournament_match_not_open"}
            if score_a == score_b and item["format"] != "round_robin":
                return {"ok": False, "message": "party_tournament_draw_not_allowed"}
            old = item["results"].get(match_id)
            # Later matches only change if someone else now advances.
            if old is not None and (old["a"] > old["b"]) != (score_a > score_b):
                if not self._drop_later_locked(item, matches, match_id, payload):
                    return {"ok": False, "message": "party_tournament_later_results"}
            item["results"][match_id] = {"a": score_a, "b": score_b}
            self._finish_if_complete_locked(item)
            self._changed_locked(item["id"])
        return {"ok": True, "message": "ok"}

    def _clear_result(self, _client: PartyClient, payload: dict) -> dict:
        with self._lock:
            item, matches, match_id, _state = self._result_target_locked(payload)
            if match_id not in item["results"]:
                return {"ok": False, "message": "party_tournament_match_not_open"}
            if not self._drop_later_locked(item, matches, match_id, payload):
                return {"ok": False, "message": "party_tournament_later_results"}
            del item["results"][match_id]
            self._finish_if_complete_locked(item)
            self._changed_locked(item["id"])
        return {"ok": True, "message": "ok"}
