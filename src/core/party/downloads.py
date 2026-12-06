"""Who has which game (LLNG-348): clients report their library, the server sums it up."""

from __future__ import annotations

import threading
from typing import Callable

from src.core.party.activity import GAME_ID_MAX_LENGTH, TITLE_MAX_LENGTH
from src.core.party.identity import PartyClient
from src.core.party.service import PartyService

# Bounded so a report fits the 16 KiB request limit of ordinary clients.
MAX_GAMES_PER_REPORT = 400
MAX_REPORT_BYTES = 14 * 1024


def _game_id(value: object) -> str:
    if (
        not isinstance(value, str)
        or not value
        or len(value) > GAME_ID_MAX_LENGTH
        or value != value.strip()
        or value in {".", ".."}
        or any(char in value for char in "/\\:")
    ):
        raise ValueError("party_action_invalid")
    return value


def fit_report(installed: list[str], update: list[str], downloading: dict[str, int]) -> dict:
    """Build a report that stays below the size limit; downloads matter most."""
    report: dict = {"shared": True, "installed": [], "update": [], "downloading": {}}
    size, count = 64, 0
    entries = (
        [("downloading", game_id) for game_id in downloading]
        + [("update", game_id) for game_id in update]
        + [("installed", game_id) for game_id in installed]
    )
    for kind, game_id in entries:
        size += len(game_id.encode("unicode_escape")) + 10
        count += 1
        if size > MAX_REPORT_BYTES or count > MAX_GAMES_PER_REPORT:
            break
        if kind == "downloading":
            report[kind][game_id] = downloading[game_id]
        else:
            report[kind].append(game_id)
    return report


class PartyDownloads:
    def __init__(
        self,
        service: PartyService,
        *,
        title_of: Callable[[str], str] = lambda game_id: game_id,
        size_of: Callable[[str], float] = lambda _game_id: 0.0,
    ) -> None:
        self._service = service
        self._title_of = title_of
        self._size_of = size_of
        self._lock = threading.Lock()
        self._reports: dict[str, dict] = {}
        service.register_action("downloads.report", self._report)
        service.register_action("downloads.state", self._state)
        service.add_offline_listener(self._offline)

    def _report(self, client: PartyClient, payload: dict) -> dict:
        shared = payload.get("shared") is not False
        installed, update, downloading = (payload.get(k, d) for k, d in (("installed", []), ("update", []), ("downloading", {})))
        if (
            not isinstance(installed, list)
            or not isinstance(update, list)
            or not isinstance(downloading, dict)
            or len(installed) + len(update) + len(downloading) > MAX_GAMES_PER_REPORT
        ):
            return {"ok": False, "message": "party_action_invalid"}
        games: dict[str, tuple[str, int]] = {}
        for kind, ids in (("installed", installed), ("update", update)):
            for value in ids:
                games[_game_id(value)] = (kind, 100)
        for value, progress in downloading.items():
            if type(progress) is not int or not 0 <= progress <= 100:
                return {"ok": False, "message": "party_action_invalid"}
            games[_game_id(value)] = ("downloading", progress)
        report = {"shared": shared, "games": games if shared else {}}
        with self._lock:
            changed = self._reports.get(client.client_id) != report
            self._reports[client.client_id] = report
        if changed:
            self._service.bus.publish("downloads.changed", {})
        return {"ok": True, "message": "ok"}

    def _state(self, _client: PartyClient, _payload: dict) -> dict:
        online = {item["client_id"]: item["nickname"] for item in self._service.online_clients() if item.get("online")}
        with self._lock:
            reports = {key: value for key, value in self._reports.items() if key in online}
        games: dict[str, dict] = {}
        for client_id, report in reports.items():
            for game_id, (kind, progress) in report["games"].items():
                entry = games.setdefault(game_id, {"installed": [], "update": [], "downloading": []})
                name = online[client_id]
                entry[kind].append({"name": name, "progress": progress} if kind == "downloading" else name)
        listed = []
        for game_id, entry in games.items():
            try:
                title = str(self._title_of(game_id) or game_id)[:TITLE_MAX_LENGTH]
            except Exception:  # noqa: BLE001 - an unknown game is shown by its id
                title = game_id
            listed.append({"game_id": game_id, "title": title, "size_gb": self._game_size(game_id), **entry})
        listed.sort(key=lambda game: (-len(game["installed"]), game["title"].casefold()))
        sharing = [online[key] for key, value in reports.items() if value["shared"]]
        return {
            "ok": True,
            "message": "ok",
            "games": listed,
            "players": sorted(sharing, key=str.casefold),
            # Every complete copy (current or awaiting an update) can feed peers.
            "shared_gb": round(sum(game["size_gb"] * (len(game["installed"]) + len(game["update"])) for game in listed), 1),
            # Without a report nothing is known about a device, which is not "has nothing".
            "unknown": sorted(
                (name for key, name in online.items() if not reports.get(key, {}).get("shared")), key=str.casefold
            ),
        }

    def _game_size(self, game_id: str) -> float:
        try:
            size = float(self._size_of(game_id) or 0)
        except Exception:  # noqa: BLE001 - an unknown game counts as zero
            return 0.0
        return size if 0 < size < 1e6 else 0.0

    def _offline(self, client_id: str) -> None:
        with self._lock:
            removed = self._reports.pop(client_id, None)
        if removed is not None and not self._service.bus.closed:
            self._service.bus.publish("downloads.changed", {})
