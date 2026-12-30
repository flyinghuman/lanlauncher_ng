"""Server side of the co-op building game "Space Engineer" (LLNG-610).

The crew builds one blueprint after another on an alien planet. Everybody holds
only some part types, fetches a part at the landing pad, turns it and sets it
into its place. Finished buildings run the colony (``colony_rules``).

A window moves its own astronaut and reports where it is; the server bounds that
and decides about taking and placing parts, runs the bots and the economy, and
saves the colony of the player who opened the game.
"""

from __future__ import annotations

import json
import logging
import math
import os
import random
import secrets
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable

from src.core.party import colony_rules as R
from src.core.party import gameflow
from src.core.party.identity import PartyClient
from src.core.party.service import PartyService

TITLE = "Space Engineer"
FILE_NAME = "colonies.json"
TICK_SECONDS = 0.1
ECONOMY_EVERY = 10
SAVE_EVERY = 100
BOT_SPEED = 9.0
BOT_PLACE_SECONDS = 0.8
BOT_NAMES = ("Nova", "Orbit", "Pulsar", "Comet", "Quasar", "Vega")
# Nobody of the crew has had the game open for this long: it ends, bots or not (LLNG-617).
IDLE_SECONDS = 90.0


class ColonyStore:
    """Saved colonies per player; ``directory`` None keeps them in memory only."""

    def __init__(self, directory: Path | None = None) -> None:
        self._path = Path(directory) / FILE_NAME if directory is not None else None
        self._lock = threading.Lock()
        self._data: dict[str, dict] = {}
        if self._path is not None:
            try:
                raw = json.loads(self._path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                raw = {}
            if isinstance(raw, dict):
                self._data = {str(key): value for key, value in raw.items() if isinstance(value, dict)}

    def load(self, owner: str) -> dict | None:
        with self._lock:
            saved = self._data.get(owner)
            return json.loads(json.dumps(saved)) if saved else None

    def save(self, owner: str, colony: dict) -> None:
        with self._lock:
            self._data[owner] = json.loads(json.dumps(colony))
            if self._path is None:
                return
            try:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                handle, temporary = tempfile.mkstemp(dir=self._path.parent, prefix=".colonies-")
                with os.fdopen(handle, "w", encoding="utf-8") as stream:
                    json.dump(self._data, stream)
                os.replace(temporary, self._path)
            except OSError as exc:
                logging.getLogger(__name__).warning("colony_save_failed: %s", exc)


_shared = ColonyStore()


def configure(directory: Path | None) -> None:
    global _shared
    _shared = ColonyStore(directory)


def shared() -> ColonyStore:
    return _shared


def _start_thread(target: Callable[[], None]) -> None:
    threading.Thread(target=target, daemon=True, name="party-colony").start()


def _number(value, low: float, high: float) -> float:
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("party_action_invalid")
    return max(low, min(high, float(value)))


def _astronaut(name: str, slot: int, bot: bool = False) -> dict:
    angle = math.tau * slot / R.MAX_PLAYERS
    return {"name": name, "slot": slot, "bot": bot, "x": 5 * math.cos(angle), "y": 1.0, "z": 5 * math.sin(angle),
            "yaw": 0.0, "carry": "", "turn": 0, "kinds": [], "placed": 0, "seen": 0.0, "goal": None,
            "wait": 0.0, "input_seq": 0, "alive": 0.0}


class PartyColony:
    """One game of one room."""

    def __init__(
        self,
        service: PartyService,
        *,
        record_win: Callable[[str, str, str], str | None] = lambda _winner, _loser, _game: None,
        playing: Callable[[str, str], None] = lambda _client_id, _title: None,
        clock: Callable[[], float] = time.monotonic,
        start_loop: Callable[[Callable[[], None]], None] = _start_thread,
        rng: random.Random | None = None,
        store: ColonyStore | None = None,
    ) -> None:
        # A cooperative game: there is no loser to enter into a tournament.
        self._service = service
        self._playing = playing
        self._clock = clock
        self._start_loop = start_loop
        self._rng = rng or random.Random()
        self._store = store
        self._lock = threading.RLock()
        self._round: dict | None = None
        for name, handler in (
            ("colony.state", self._state), ("colony.create", self._create), ("colony.join", self._join),
            ("colony.leave", self._leave), ("colony.start", self._start), ("colony.input", self._input),
            ("colony.take", self._take), ("colony.drop", self._drop), ("colony.place", self._place),
            ("colony.plan", self._plan), ("colony.cancel", self._cancel), ("colony.pause", self._pause),
            ("colony.stop", self._stop), ("colony.reset", self._reset), ("colony.alive", self._alive),
            ("colony.depot", self._move_depot), ("colony.inspect", self._inspect), ("colony.launch", self._launch),
        ):
            service.register_game_action(name, handler)
        service.add_offline_listener(self._offline)

    @property
    def _colonies(self) -> ColonyStore:
        return self._store or shared()

    # -- views ------------------------------------------------------------------
    def _humans(self, game: dict) -> list[str]:
        return [key for key, player in game["players"].items() if not player["bot"]]

    def _players_locked(self, game: dict) -> list[dict]:
        keys = ("name", "slot", "bot", "carry", "turn", "kinds", "placed")
        return [{**{key: player[key] for key in keys}, "client_id": client_id,
                 "x": round(player["x"], 2), "y": round(player["y"], 2), "z": round(player["z"], 2),
                 "yaw": round(player["yaw"], 2)}
                for client_id, player in sorted(game["players"].items(), key=lambda item: item[1]["slot"])]

    def _view_locked(self) -> dict | None:
        game = self._round
        if game is None:
            return None
        return {
            **gameflow.view(game, self._clock()), "id": game["id"], "status": game["status"],
            "creator_id": game["creator_id"], "max_players": R.MAX_PLAYERS, "players": self._players_locked(game),
        }

    @staticmethod
    def _board_locked(game: dict) -> dict:
        colony = game["colony"]
        buildings = []
        for building in colony["buildings"]:
            x, z = R.plot_position(building["plot"])
            buildings.append({
                "id": building["id"], "kind": building["kind"], "level": building["level"], "x": x, "z": z,
                "project": building["project"], "damaged": building["damaged"],
                "parts": [[p["id"], p["kind"], p["x"], p["y"], p["z"], p["turn"], p["done"], p["tier"],
                           R.placeable(building["parts"], p)] for p in building["parts"]],
            })
        options = {kind: {"cost": R.cost_of(kind, 1), "missing": [row for row in R.requirements(colony, kind)
                          if row[0] == "research" or row[0].startswith("building:") if not row[3]]}
                   for kind in R.BUILDING_KINDS}
        upgrades = [b["id"] for b in colony["buildings"]
                    if not b["project"] and 0 < b["level"] < R.max_level(b["kind"])]
        return {"buildings": buildings, "options": options, "upgrades": upgrades, "depot": list(colony["depot"]),
                "full": [kind for kind in R.BUILDING_KINDS if R.next_plot(colony, kind) is None]}

    @staticmethod
    def _economy_locked(game: dict) -> dict:
        colony = game["colony"]
        return {
            **{key: value for key, value in game["report"].items() if key != "works"},
            "population": int(colony["population"]), "best": colony["best"],
            "goal": R.GOAL, "won": colony["won"],
            "stock": {name: int(value) for name, value in colony["stock"].items()},
        }

    def _changed(self) -> None:
        with self._lock:
            view = self._view_locked()
        self._service.game_bus.publish("colony.round", {"round": view})

    def _update_locked(self, game: dict) -> dict:
        """The board without its shapes. An event holds only a few KiB, a grown colony far more:
        each part is one digit (0 open, 1 built, 2 open and supported), the window keeps the rest."""
        board = self._board_locked(game)
        board["buildings"] = [[b["id"], b["level"], b["project"], b["damaged"], len(b["parts"]),
                               "" if all(p[6] for p in b["parts"]) else "".join("1" if p[6] else "2" if p[8] else "0" for p in b["parts"])]
                              for b in board["buildings"]]
        # The prices are fixed and the window has them; only what is locked changes.
        board["locked"] = {kind: item["missing"] for kind, item in board.pop("options").items() if item["missing"]}
        return board

    def _publish_board(self) -> None:
        with self._lock:
            game = self._round
            if game is None:
                return
            data = {"round": game["id"], "update": self._update_locked(game), "players": self._players_locked(game),
                    "economy": self._economy_locked(game)}
        self._service.game_bus.publish("colony.board", data)

    def _state(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            game = self._round
            result = {
                "ok": True, "message": "ok", "round": self._view_locked(), "client_id": client.client_id,
                "can_manage": self._service.is_manager(client),
                "rules": {"specs": R.BUILDINGS, "hub": list(R.HUB), "level_factor": R.LEVEL_FACTOR,
                          "tube_bonus": R.TUBE_BONUS, "cell": R.CELL, "plinth": R.PLINTH, "kinds": list(R.KINDS), "turning": sorted(R.TURNING), "reach": R.REACH,
                          "depot": list(R.DEPOT), "depot_reach": R.DEPOT_REACH, "half": R.WORLD_HALF,
                          "top": R.WORLD_TOP, "max_speed": R.MAX_SPEED, "goal": R.GOAL},
            }
            if game is not None:
                result["board"] = self._board_locked(game)
                result["economy"] = self._economy_locked(game)
                result["terrain"] = R.terrain(game["colony"]["seed"])
            return result

    # -- lobby --------------------------------------------------------------------
    def _current_locked(self, payload: dict, *statuses: str) -> dict:
        game = self._round
        if game is None or game["id"] != payload.get("round") or game["status"] not in statuses:
            raise ValueError("party_colony_round_gone")
        return game

    def _member_locked(self, client: PartyClient, payload: dict) -> tuple[dict, dict]:
        game = self._current_locked(payload, "running")
        player = game["players"].get(client.client_id)
        if player is None:
            raise ValueError("party_colony_not_playing")
        if gameflow.paused(game):
            raise ValueError("party_colony_paused")
        return game, player

    def _may_steer_locked(self, client: PartyClient, game: dict) -> bool:
        return client.client_id == game["creator_id"] or self._service.is_manager(client)

    def _free_slot_locked(self, game: dict) -> int:
        taken = {player["slot"] for player in game["players"].values()}
        return next((slot for slot in range(1, R.MAX_PLAYERS + 1) if slot not in taken), 0)

    def _crew_locked(self, game: dict) -> None:
        """Fill up with bots, send surplus bots home and deal the part types again."""
        humans = self._humans(game)
        bots = [key for key, player in game["players"].items() if player["bot"]]
        wanted = max(0, R.MIN_CREW - len(humans)) if humans else 0
        for key in bots[wanted:]:
            del game["players"][key]
        for index in range(len(bots), wanted):
            taken = {player["name"].casefold() for player in game["players"].values()}
            name = next((name for name in BOT_NAMES if name.casefold() not in taken), BOT_NAMES[0])
            game["players"][f"bot-{index}"] = _astronaut(name, self._free_slot_locked(game), bot=True)
            self._to_depot(game, game["players"][f"bot-{index}"])
        if not game["players"]:
            return
        order = sorted(game["players"], key=lambda key: game["players"][key]["slot"])
        for key, kinds in R.deal(order).items():
            player = game["players"][key]
            player["kinds"] = kinds
            if player["carry"] not in kinds:
                player["carry"], player["goal"] = "", None

    @staticmethod
    def _depot(game: dict) -> tuple[float, float, float]:
        x, z = game["colony"]["depot"]
        return (x, R.DEPOT[1], z)

    def _to_depot(self, game: dict, player: dict) -> None:
        angle = math.tau * player["slot"] / R.MAX_PLAYERS
        x, _y, z = self._depot(game)
        player["x"], player["y"], player["z"] = x + 5 * math.cos(angle), 1.0, z + 5 * math.sin(angle)

    def _create(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            if self._round is not None and self._round["status"] != "finished":
                return {"ok": False, "message": "party_colony_busy"}
            colony = R.normalise(self._colonies.load(client.client_id) or R.new_colony(self._rng.randrange(1, 10**9)))
            self._round = {
                "id": secrets.token_hex(8), "status": "lobby", "creator_id": client.client_id, "owner": client.client_id, "colony": colony,
                "players": {client.client_id: _astronaut(client.nickname, 1)}, "generation": 0, "ticks": 0,
                "report": {}, **gameflow.fresh(),
            }
            self._to_depot(self._round, self._round["players"][client.client_id])
            self._round["report"] = R.step_economy(colony, 0.0)
            self._crew_locked(self._round)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _join(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "lobby", "running", "finished")
            if client.client_id not in game["players"]:
                # A bot makes room for a person.
                if len(self._humans(game)) >= R.MAX_PLAYERS:
                    return {"ok": False, "message": "party_colony_full"}
                if not self._free_slot_locked(game):
                    del game["players"][next(key for key, p in game["players"].items() if p["bot"])]
                game["players"][client.client_id] = _astronaut(client.nickname, self._free_slot_locked(game))
                game["players"][client.client_id]["alive"] = self._clock()
                self._to_depot(game, game["players"][client.client_id])
                self._crew_locked(game)
                if game["status"] == "running":
                    self._playing(client.client_id, TITLE)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _remove_locked(self, game: dict, client_id: str) -> None:
        player = game["players"].pop(client_id, None)
        if player is None:
            return
        if not player["bot"]:
            self._playing(client_id, "")
        if not self._humans(game):
            self._end_locked(game)
        else:
            # Between games somebody else takes over as host; the colony stays its owner's.
            if game["status"] != "running" and game["creator_id"] == client_id:
                game["creator_id"] = self._humans(game)[0]
            self._crew_locked(game)

    def _end_locked(self, game: dict, *, stopped: bool = False) -> None:
        for key in self._humans(game):
            self._playing(key, "")
        self._colonies.save(game["owner"], game["colony"])
        gameflow.clear(game, stopped=stopped)
        game["status"] = "finished"
        game["generation"] += 1

    def _leave(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "lobby", "running", "finished")
            between = game["status"] != "running"
            self._remove_locked(game, client.client_id)
            if between and not self._humans(game):
                self._round = None
        self._changed()
        return {"ok": True, "message": "ok"}

    def _offline(self, client_id: str) -> None:
        with self._lock:
            game = self._round
            if game is None or client_id not in game["players"]:
                return
            # Their part types must not stay with somebody who is gone.
            self._remove_locked(game, client_id)
        self._changed()

    def _start(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "lobby", "finished")
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            gameflow.clear(game)  # also the mark of a stopped game
            game["status"] = "running"
            game["generation"] += 1
            generation = game["generation"]
            for key in self._humans(game):
                game["players"][key]["alive"] = self._clock()
                self._playing(key, TITLE)
        self._changed()
        self._publish_board()
        self._start_loop(lambda: self._run(game["id"], generation))
        return {"ok": True, "message": "ok"}

    def _alive(self, client: PartyClient, payload: dict) -> dict:
        """The window says that the game is still open; also while paused or while nothing moves."""
        with self._lock:
            game = self._current_locked(payload, "lobby", "running")
            if client.client_id in game["players"]:
                game["players"][client.client_id]["alive"] = self._clock()
        return {"ok": True, "message": "ok"}

    def _move_depot(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game, _player = self._member_locked(client, payload)
            x = round(_number(payload.get("x"), -R.WORLD_HALF, R.WORLD_HALF), 1)
            z = round(_number(payload.get("z"), -R.WORLD_HALF, R.WORLD_HALF), 1)
            if not R.depot_fits(game["colony"], x, z):
                return {"ok": False, "message": "party_colony_depot_blocked"}
            game["colony"]["depot"] = [x, z]
            self._colonies.save(game["owner"], game["colony"])
        self._publish_board()
        return {"ok": True, "message": "ok"}

    def _inspect(self, client: PartyClient, payload: dict) -> dict:
        """What the window shows about one building, or about a kind that could be planned."""
        with self._lock:
            game = self._current_locked(payload, "running")
            colony = game["colony"]
            supplied = game["report"].get("supplied", 1.0)
            building = next((b for b in colony["buildings"] if b["id"] == payload.get("building")), None)
            if building is None:
                return {"ok": False, "message": "party_colony_no_slot"}
            level = building["level"]
            # A running project is already paid: there is no next level to list until it stands.
            more = 0 < level < R.max_level(building["kind"]) and not building["project"]
            pace = game["report"].get("works", {}).get(building["id"], (1.0, ""))
            return {"ok": True, "message": "ok", "id": building["id"], "kind": building["kind"], "level": level,
                    "max_level": R.max_level(building["kind"]), "damaged": building["damaged"],
                    "project": building["project"], "connected": building["id"] in R.connected(colony),
                    "production": R.production(colony, building, supplied, *pace),
                    "upgrade": R.requirements(colony, building["kind"], building, supplied) if more else []}

    def _launch(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game, _player = self._member_locked(client, payload)
            state = R.ship(game["colony"])
            if state["launched"] or not state["ready"]:
                return {"ok": False, "message": "party_colony_ship_not_ready"}
            game["colony"]["launched"] = True
            game["report"] = R.step_economy(game["colony"], 0.0)
            self._colonies.save(game["owner"], game["colony"])
        self._service.game_bus.publish("colony.launch", {"round": game["id"], "by": client.nickname})
        self._publish_board()
        return {"ok": True, "message": "ok"}

    # -- flying and building --------------------------------------------------------
    def _input(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game, player = self._member_locked(client, payload)
            if not gameflow.newer_input(player, payload):
                return {"ok": True, "message": "ok"}
            now = self._clock()
            target = (_number(payload.get("x"), -R.WORLD_HALF, R.WORLD_HALF),
                      _number(payload.get("y"), 0.0, R.WORLD_TOP),
                      _number(payload.get("z"), -R.WORLD_HALF, R.WORLD_HALF))
            here = (player["x"], player["y"], player["z"])
            # No jumps across the map: at most what the jetpack flies since the last report.
            allowed = R.MAX_SPEED * min(1.0, now - player["seen"]) + 1.0 if player["seen"] else R.MAX_SPEED
            distance = math.dist(here, target)
            if distance > allowed:
                target = tuple(a + (b - a) * allowed / distance for a, b in zip(here, target))
            player["x"], player["y"], player["z"] = target
            player["yaw"] = _number(payload.get("yaw", 0), -1000.0, 1000.0)
            turn = payload.get("turn", player["turn"])
            player["turn"] = turn % 4 if type(turn) is int else player["turn"]
            player["seen"] = player["alive"] = now
        return {"ok": True, "message": "ok"}

    def _take(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game, player = self._member_locked(client, payload)
            kind = payload.get("kind")
            if kind not in player["kinds"]:
                return {"ok": False, "message": "party_colony_not_your_part"}
            if math.dist((player["x"], player["y"], player["z"]), self._depot(game)) > R.DEPOT_REACH:
                return {"ok": False, "message": "party_colony_depot_far"}
            player["carry"] = kind
        self._publish_tick()
        return {"ok": True, "message": "ok"}

    def _drop(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            _game, player = self._member_locked(client, payload)
            player["carry"] = ""
        self._publish_tick()
        return {"ok": True, "message": "ok"}

    def _place(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game, player = self._member_locked(client, payload)
            building = next((b for b in game["colony"]["buildings"] if b["id"] == payload.get("building")), None)
            index = payload.get("part")
            if building is None or type(index) is not int or not 0 <= index < len(building["parts"]):
                return {"ok": False, "message": "party_colony_no_slot"}
            turn = payload.get("turn", player["turn"])
            message = self._set_part_locked(game, player, building, building["parts"][index],
                                            turn % 4 if type(turn) is int else 0)
            if message:
                return {"ok": False, "message": message}
        self._publish_board()
        return {"ok": True, "message": "ok"}

    def _set_part_locked(self, game: dict, player: dict, building: dict, part: dict, turn: int) -> str:
        if part["done"]:
            return "party_colony_no_slot"
        if player["carry"] != part["kind"]:
            return "party_colony_wrong_part"
        if not R.placeable(building["parts"], part):
            return "party_colony_no_support"
        if part["kind"] in R.TURNING and turn != part["turn"]:
            return "party_colony_wrong_turn"
        if math.dist((player["x"], player["y"], player["z"]), R.world_position(building["plot"], part)) > R.REACH:
            return "party_colony_slot_far"
        part["done"] = True
        player["carry"], player["goal"] = "", None
        player["placed"] += 1
        if all(other["done"] for other in building["parts"]):
            if building["project"] in ("build", "upgrade"):
                building["level"] += 1
            building["project"], building["damaged"] = "", False
            game["report"] = R.step_economy(game["colony"], 0.0)
            self._colonies.save(game["owner"], game["colony"])
        return ""

    def _plan(self, client: PartyClient, payload: dict) -> dict:
        """Start a new building or an upgrade; its material is paid now."""
        with self._lock:
            game, _player = self._member_locked(client, payload)
            message = self._plan_locked(game, payload.get("kind"), payload.get("building"))
            if message:
                return {"ok": False, "message": message}
        self._publish_board()
        return {"ok": True, "message": "ok"}

    def _plan_locked(self, game: dict, kind, building_id=None) -> str:
        colony = game["colony"]
        upgraded = None
        if building_id is not None:
            upgraded = next((b for b in colony["buildings"] if b["id"] == building_id), None)
            if upgraded is None or upgraded["project"] or upgraded["level"] >= R.max_level(upgraded["kind"]):
                return "party_colony_no_upgrade"
            kind = upgraded["kind"]
        elif kind not in R.BUILDINGS:
            return "party_action_invalid"
        elif kind == "shipyard" and any(b["kind"] == kind for b in colony["buildings"]):
            return "party_colony_one_shipyard"
        missing = [row[0] for row in R.requirements(colony, kind, upgraded, game["report"].get("supplied", 1.0))
                   if not row[3]]
        if missing:
            if "sites" in missing:
                return "party_colony_site_busy"
            if set(missing) - {"iron", "wood", "alloy", "machines"}:
                return "party_colony_locked"
            return "party_colony_no_material"
        plot = None
        if upgraded is None:
            plot = R.next_plot(colony, kind)
            if plot is None:
                return "party_colony_no_plot"
        level = upgraded["level"] + 1 if upgraded else 1
        for name, amount in R.cost_of(kind, level).items():
            colony["stock"][name] -= amount
        if upgraded is not None:
            upgraded["parts"] = R.extension(upgraded["parts"], kind, level, colony["seed"] + upgraded["id"])
            upgraded["project"] = "upgrade"
        else:
            number = colony["next_id"]
            colony["next_id"] += 1
            colony["buildings"].append({"id": number, "kind": kind, "level": 0, "plot": plot, "damaged": False,
                                        "project": "build", "parts": R.blueprint(kind, colony["seed"] + number)})
        return ""

    def _cancel(self, client: PartyClient, payload: dict) -> dict:
        """Tear down an unfinished new building; its material comes back."""
        with self._lock:
            game, _player = self._member_locked(client, payload)
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            colony = game["colony"]
            building = next((b for b in colony["buildings"] if b["id"] == payload.get("building")), None)
            if building is None or building["project"] != "build":
                return {"ok": False, "message": "party_colony_no_slot"}
            colony["buildings"].remove(building)
            for name, amount in R.cost_of(building["kind"], 1).items():
                colony["stock"][name] += amount
        self._publish_board()
        return {"ok": True, "message": "ok"}

    # -- flow -------------------------------------------------------------------------
    def _pause(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "running")
            if client.client_id not in game["players"] and not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_colony_not_playing"}
            gameflow.set_paused(game, bool(payload.get("paused", True)), self._clock(), client.nickname)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _stop(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "lobby", "running")
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            self._end_locked(game, stopped=True)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _reset(self, client: PartyClient, payload: dict) -> dict:
        """Give up this colony and land on a new planet."""
        with self._lock:
            game = self._current_locked(payload, "running", "finished")
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            game["colony"] = R.new_colony(self._rng.randrange(1, 10**9))
            game["report"] = R.step_economy(game["colony"], 0.0)
            gameflow.clear(game)
            self._colonies.save(game["owner"], game["colony"])
            restart = game["status"] == "finished"
            if restart:
                game["status"] = "lobby"
            for player in game["players"].values():
                player["carry"], player["goal"], player["placed"] = "", None, 0
                self._to_depot(game, player)
            self._crew_locked(game)
        self._changed()
        self._publish_board()
        return {"ok": True, "message": "ok"}

    # -- loop ---------------------------------------------------------------------------
    def _run(self, round_id: str, generation: int) -> None:
        deadline = self._clock()
        while not self._service.game_bus.closed:
            deadline += TICK_SECONDS
            time.sleep(max(0.0, deadline - self._clock()))
            try:
                if not self.step(round_id, generation):
                    return
            except RuntimeError:  # the room was closed under the loop
                return

    def step(self, round_id: str, generation: int, seconds: float = TICK_SECONDS) -> bool:
        """One tick; False ends the loop (tests call it directly)."""
        board = economy = removed = False
        event = None
        with self._lock:
            game = self._round
            if (game is None or game["id"] != round_id or game["generation"] != generation
                    or game["status"] != "running"):
                return False
            # Bots alone do not keep a game going: without anybody who has it open, it ends.
            for key in [key for key in self._humans(game)
                        if self._clock() - game["players"][key]["alive"] > IDLE_SECONDS]:
                self._remove_locked(game, key)
                removed = True
            ended = game["status"] != "running"
            frozen = not ended and gameflow.frozen(game, self._clock())
            if not ended and not frozen:
                game["ticks"] += 1
                colony = game["colony"]
                for player in game["players"].values():
                    if player["bot"]:
                        board = self._bot_locked(game, player, seconds) or board
                if game["ticks"] % ECONOMY_EVERY == 0:
                    passed = seconds * ECONOMY_EVERY
                    game["report"] = R.step_economy(colony, passed)
                    economy = True
                    colony["meteor_in"] -= passed
                    if colony["meteor_in"] <= 0:
                        colony["meteor_in"] = self._rng.uniform(45.0, 90.0)
                        event = R.meteor(colony, game["report"]["shield"], self._rng)
                        board = board or bool(event and not event["held"])
                    if not colony["won"] and colony["population"] >= R.GOAL:
                        colony["won"] = True
                        self._colonies.save(game["owner"], colony)
                if game["ticks"] % SAVE_EVERY == 0:
                    self._colonies.save(game["owner"], colony)
        # Also when others stay: their part types were dealt again.
        if removed:
            self._changed()
        if ended:
            return False
        if frozen:
            return True
        if event:
            self._service.game_bus.publish("colony.meteor", {"round": round_id, **event})
        if board:
            self._publish_board()
        elif economy:
            with self._lock:
                data = self._economy_locked(game)
            self._service.game_bus.publish("colony.economy", {"round": round_id, "economy": data})
        self._publish_tick()
        return True

    def _publish_tick(self) -> None:
        with self._lock:
            game = self._round
            if game is None:
                return
            data = {"round": game["id"], "players": [
                [key, round(p["x"], 2), round(p["y"], 2), round(p["z"], 2), round(p["yaw"], 2), p["carry"], p["turn"]]
                for key, p in game["players"].items()]}
        self._service.game_bus.publish("colony.tick", data)

    # -- bots -----------------------------------------------------------------------------
    def _open_slot_locked(self, game: dict, player: dict, kinds: list[str]) -> tuple[dict, dict] | None:
        """A part of these types that can go in now and no other bot is after."""
        claimed = {(p["goal"][0], p["goal"][1]) for p in game["players"].values()
                   if p is not player and p["goal"]}
        for building in game["colony"]["buildings"]:
            if not building["project"]:
                continue
            for part in building["parts"]:
                if (part["kind"] in kinds and R.placeable(building["parts"], part)
                        and (building["id"], part["id"]) not in claimed):
                    return building, part
        return None

    def _bot_locked(self, game: dict, player: dict, seconds: float) -> bool:
        """Fetch a part, fly to its place, set it. True when a part went in."""
        buildings = {b["id"]: b for b in game["colony"]["buildings"]}
        goal = player["goal"]
        building = buildings.get(goal[0]) if goal else None
        part = building["parts"][goal[1]] if building and goal[1] < len(building["parts"]) else None
        if part is None or part["done"]:
            found = self._open_slot_locked(game, player, player["kinds"])
            player["carry"] = player["carry"] if found and player["carry"] == found[1]["kind"] else ""
            if not found:
                player["goal"] = None
                x, _y, z = self._depot(game)
                self._fly(player, (x + 4 * player["slot"] - 12, 1.0, z + 6.0), seconds)
                return False
            building, part = found
            player["goal"] = [building["id"], part["id"]]
        if player["carry"] != part["kind"]:
            if self._fly(player, self._depot(game), seconds):
                player["carry"], player["wait"] = part["kind"], BOT_PLACE_SECONDS
            return False
        if not self._fly(player, R.world_position(building["plot"], part), seconds):
            return False
        player["wait"] -= seconds
        if player["wait"] > 0:
            return False
        player["wait"] = BOT_PLACE_SECONDS
        return not self._set_part_locked(game, player, building, part, part["turn"])

    @staticmethod
    def _fly(player: dict, target: tuple[float, float, float], seconds: float) -> bool:
        here = (player["x"], player["y"], player["z"])
        distance = math.dist(here, target)
        step = BOT_SPEED * seconds
        if distance <= max(step, 1.0):
            return True
        player["yaw"] = math.atan2(target[0] - here[0], target[2] - here[2])
        player["x"], player["y"], player["z"] = (a + (b - a) * step / distance for a, b in zip(here, target))
        return False
