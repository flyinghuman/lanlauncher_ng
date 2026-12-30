"""Server side of the minigame Bulwark (LLNG-436).

Cooperative tower defence: the players defend one core against waves of
attackers. Between waves they spend mana on walls, towers and their own
weapon; during a wave they walk around and shoot. The server simulates
everything at 20 Hz and sends a compact snapshot every second tick; windows
only draw it (and predict their own avatar's movement).

Building is possible only between waves, so the attackers' way is fixed while
they run and no wall can appear on top of anybody.
"""

from __future__ import annotations

import math
import random
import secrets
import threading
import time
from typing import Callable

from src.core.party import bulwark_rules as R
from src.core.party import gameflow
from src.core.party import techtree
from src.core.party.identity import PartyClient
from src.core.party.service import PartyService

TITLE = "Bulwark"
MAX_PLAYERS = 8
TICK_SECONDS = 1 / 20
SNAPSHOT_EVERY = 2
FIRST_BUILD_SECONDS = 75.0
BUILD_SECONDS = 45.0
# A window that stops reporting (closed, frozen) must not keep walking and firing.
INPUT_TIMEOUT_TICKS = 30


def _start_thread(target: Callable[[], None]) -> None:
    threading.Thread(target=target, daemon=True, name="party-bulwark").start()


def _number(value, low: float, high: float) -> float:
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("party_action_invalid")
    return max(low, min(high, float(value)))


class PartyBulwark:
    """One game at a time, kept in memory."""

    def __init__(
        self,
        service: PartyService,
        *,
        record_win: Callable[[str, str, str], str | None] = lambda _winner, _loser, _game: None,
        playing: Callable[[str, str], None] = lambda _client_id, _title: None,
        clock: Callable[[], float] = time.monotonic,
        start_loop: Callable[[Callable[[], None]], None] = _start_thread,
        rng: random.Random | None = None,
        tech: techtree.TechStore | None = None,
    ) -> None:
        # record_win: every minigame gets it; a cooperative game has no loser to enter.
        self._tech_store = tech
        self._service = service
        self._playing = playing
        self._clock = clock
        self._start_loop = start_loop
        self._rng = rng or random.Random()
        self._lock = threading.RLock()
        self._round: dict | None = None
        self._offline_ids: set[str] = set()
        for name, handler in (
            ("bulwark.state", self._state),
            ("bulwark.create", self._create),
            ("bulwark.join", self._join),
            ("bulwark.leave", self._leave),
            ("bulwark.start", self._start),
            ("bulwark.rematch", self._rematch),
            ("bulwark.input", self._input),
            ("bulwark.plan", self._plan),
            ("bulwark.build", self._build),
            ("bulwark.upgrade", self._upgrade),
            ("bulwark.sell", self._sell),
            ("bulwark.arm", self._arm),
            ("bulwark.power", self._power),
            ("bulwark.gift", self._gift),
            ("bulwark.shield", self._upgrade_shield),
            ("bulwark.unlock", self._unlock),
            ("bulwark.configure", self._configure),
            ("bulwark.ready", self._ready),
            ("bulwark.pause", self._pause),
            ("bulwark.stop", self._stop),
            ("bulwark.reset", self._reset),
        ):
            service.register_game_action(name, handler)
        service.add_offline_listener(self._offline)

    # -- upgrade tree (LLNG-532) ------------------------------------------------
    @property
    def _tech(self) -> techtree.TechStore:
        return self._tech_store or techtree.shared()

    def _may_build_locked(self, client_id: str, kind: str) -> bool:
        if kind in R.BASE_STRUCTURES:
            return True
        return kind in techtree.unlocked_names(R.TREE, self._tech.unlocked("bulwark", client_id), "structure")

    def _may_arm_locked(self, client_id: str, weapon: str) -> bool:
        if weapon in R.BASE_WEAPONS:
            return True
        return weapon in techtree.unlocked_names(R.TREE, self._tech.unlocked("bulwark", client_id), "weapon")

    def _unlock(self, client: PartyClient, payload: dict) -> dict:
        """Spend a tree point; possible before and after a game, never while it runs."""
        with self._lock:
            game = self._current_locked(payload, "lobby", "finished")
            if client.client_id not in game["players"]:
                return {"ok": False, "message": "party_bulwark_not_playing"}
            try:
                self._tech.unlock("bulwark", client.client_id, R.TREE, payload.get("node"))
            except techtree.TechTreeError as error:
                return {"ok": False, "message": str(error)}
        self._changed()
        return {"ok": True, "message": "ok"}

    # -- views ----------------------------------------------------------------
    def _players_locked(self, game: dict) -> list[dict]:
        entries = []
        for client_id, player in sorted(game["players"].items(), key=lambda item: item[1]["slot"]):
            entry = {key: player[key] for key in ("name", "slot", "mana", "weapon", "power", "ready", "kills")}
            entry.update(client_id=client_id, owned=sorted(player["owned"]), x=player["x"], y=player["y"],
                         aim=player["aim"], bot=False, points=self._tech.points("bulwark", client_id),
                         unlocked=self._tech.unlocked("bulwark", client_id))
            entries.append(entry)
        return entries

    def _board_locked(self, game: dict) -> dict:
        step = self._flow_locked(game)
        wave = game["wave"] + (1 if game["phase"] == "build" else 0)
        return {
            "structures": [
                [x, y, item["kind"], item["level"], item["owner"]]
                for (x, y), item in sorted(game["structures"].items())
            ],
            "routes": [[list(cell) for cell in R.route(step, gate)] for gate in R.open_gates(max(1, wave))],
        }

    @staticmethod
    def _map(key: str = R.DEFAULT_MAP) -> dict:
        lakes, rocks = R.terrain(key)
        return {
            "key": key, "lakes": sorted([x, y] for x, y in lakes), "rocks": sorted([x, y] for x, y in rocks),
            "width": R.WIDTH, "height": R.HEIGHT, "core": [list(cell) for cell in R.CORE_CELLS],
            "gates": [[cell[0], cell[1], first] for cell, first in R.GATES],
            "zones": [list(R.protected_zone(cell)) for cell, _first in R.GATES],
        }

    def _view_locked(self) -> dict | None:
        game = self._round
        if game is None:
            return None
        now = self._clock()
        held = game["paused_at"] if gameflow.paused(game) else now
        left = max(0.0, game["phase_until"] - held) if game["phase"] == "build" and game["status"] == "running" else 0.0
        return {
            **gameflow.view(game, now),
            "id": game["id"], "status": game["status"], "creator_id": game["creator_id"], "phase": game["phase"],
            "wave": game["wave"], "max_wave": R.MAX_WAVE, "core": game["core"], "core_max": R.CORE_HP,
            "result": game["result"], "phase_ms": round(left * 1000), "tick": game["tick"],
            "max_players": MAX_PLAYERS, "map": game["map"], "players": self._players_locked(game),
            "shield": math.ceil(game["shield"]), "shield_max": R.SHIELD_LEVELS[game["shield_level"] - 1]["points"],
            "shield_level": game["shield_level"], "income": game["income"],
            "next_reward": R.wave_reward(game["wave"] + (game["phase"] == "build"), self._team_locked(game), game["income"]),
        }

    def _changed(self) -> None:
        with self._lock:
            view = self._view_locked()
        self._service.game_bus.publish("bulwark.round", {"round": view})

    def _publish_board(self) -> None:
        with self._lock:
            game = self._round
            if game is None:
                return
            data = {
                "round": game["id"], **self._board_locked(game), "players": self._players_locked(game),
                "shield": math.ceil(game["shield"]), "shield_max": R.SHIELD_LEVELS[game["shield_level"] - 1]["points"],
                "shield_level": game["shield_level"],
            }
        self._service.game_bus.publish("bulwark.board", data)

    def _state(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            self._offline_ids.discard(client.client_id)
            game = self._round
            result = {
                "ok": True, "message": "ok", "round": self._view_locked(), "map": self._map(game["map"] if game is not None else R.DEFAULT_MAP),
                "client_id": client.client_id, "can_manage": self._service.is_manager(client),
                "rules": {
                    "structures": R.STRUCTURES, "weapons": R.WEAPONS, "max_level": R.MAX_STRUCTURE_LEVEL,
                    "max_power": R.MAX_POWER, "shield_levels": R.SHIELD_LEVELS, "shield_radius": R.SHIELD_RADIUS,
                    "tree": [{**node, "unlocks": list(node["unlocks"])} for node in R.TREE],
                    "base_structures": list(R.BASE_STRUCTURES), "base_weapons": list(R.BASE_WEAPONS),
                    "income_choices": R.INCOME_CHOICES, "maps": list(R.MAP_KEYS), "avatar_speed": R.AVATAR_SPEED, "avatar_radius": R.AVATAR_RADIUS,
                },
            }
            if game is None:
                step = R.flow_field(set(R.CORE_CELLS) | R.terrain_cells(R.DEFAULT_MAP))
                result["preview"] = {"structures": [], "routes": [[list(c) for c in R.route(step, R.GATES[0][0])]]}
            else:
                result["board"] = self._board_locked(game)
                result["snapshot"] = self._snapshot_locked(game, [])
            return result

    # -- lobby ----------------------------------------------------------------
    def _current_locked(self, payload: dict, *statuses: str) -> dict:
        game = self._round
        if game is None or game["id"] != payload.get("round") or game["status"] not in statuses:
            raise ValueError("party_bulwark_round_gone")
        return game

    def _member_locked(self, client: PartyClient, payload: dict, *, building: bool = False) -> tuple[dict, dict]:
        game = self._current_locked(payload, "running")
        player = game["players"].get(client.client_id)
        if player is None:
            raise ValueError("party_bulwark_not_playing")
        if gameflow.paused(game):
            raise ValueError("party_bulwark_paused")
        if building and game["phase"] != "build":
            raise ValueError("party_bulwark_wave_running")
        return game, player

    def _may_steer_locked(self, client: PartyClient, game: dict) -> bool:
        return client.client_id == game["creator_id"] or self._service.is_manager(client)

    @staticmethod
    def _player(name: str, slot: int, mana: int = R.START_MANA) -> dict:
        return {
            "name": name, "slot": slot, "mana": mana, "weapon": "carbine", "owned": {"carbine"}, "power": 1,
            "ready": False, "kills": 0, "x": 0.0, "y": 0.0, "aim": 0.0, "dist": 5.0, "mx": 0.0, "my": 0.0,
            "fire": False, "cooldown": 0, "input_tick": 0, "input_seq": 0, "jump_id": 0, "jump_until": 0,
        }

    def _free_slot_locked(self, game: dict) -> int:
        taken = {player["slot"] for player in game["players"].values()}
        free = [slot for slot in range(1, MAX_PLAYERS + 1) if slot not in taken]
        if not free:
            raise ValueError("party_bulwark_full")
        return free[0]

    def _place_avatar_locked(self, game: dict, player: dict) -> None:
        """Somewhere free around the core, every slot on its own side."""
        blocked = self._blocked_locked(game)
        for ring in range(3, 9):
            for index in range(MAX_PLAYERS):
                angle = math.tau * (player["slot"] - 1 + index) / MAX_PLAYERS
                x = R.CORE_CENTRE[0] + ring * math.cos(angle)
                y = R.CORE_CENTRE[1] + ring * math.sin(angle)
                if not R.collides(x, y, blocked):
                    player.update(x=x, y=y, mx=0.0, my=0.0, fire=False)
                    return

    def _new_round(self, creator: str, players: dict) -> dict:
        return {
            "id": secrets.token_hex(8), "status": "lobby", "creator_id": creator, "players": players,
            "phase": "build", "phase_until": 0.0, "wave": 0, "core": R.CORE_HP, "result": "", "tick": 0,
            "structures": {}, "enemies": {}, "queue": [], "gates": [], "spawn_wait": 0, "next_enemy": 1,
            "flow": None, "generation": 0, "income": 100, "map": R.DEFAULT_MAP, "paid": [], "team": 1,
            "shield": float(R.SHIELD_LEVELS[0]["points"]), "shield_level": 1, "shield_hit": 0, "boxes": {}, "next_box": 1, **gameflow.fresh(),
        }

    def _create(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            if self._round is not None and self._round["status"] != "finished":
                return {"ok": False, "message": "party_bulwark_busy"}
            previous = self._round
            self._round = self._new_round(client.client_id, {client.client_id: self._player(client.nickname, 1)})
            if previous is not None:
                self._round.update(generation=previous["generation"], income=previous["income"], map=previous["map"])
        self._changed()
        return {"ok": True, "message": "ok"}

    def _join(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            # Latecomers may help in a running game.
            game = self._current_locked(payload, "lobby", "running", "finished")
            if client.client_id not in game["players"]:
                player = self._player(client.nickname, self._free_slot_locked(game))
                game["players"][client.client_id] = player
                if game["status"] == "running":
                    # The start mana of this team size and what the survived waves paid out.
                    player["mana"] = R.start_mana(len(game["players"]), game["income"]) + sum(game["paid"])
                    self._place_avatar_locked(game, player)
                    self._playing(client.client_id, TITLE)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _leave(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            if self._round is None or self._round["id"] != payload.get("round"):
                return {"ok": False, "message": "party_bulwark_round_gone"}
            self._drop_locked(client.client_id)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _start(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "lobby")
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            generation = self._begin_locked(game)
        self._changed()
        self._publish_board()
        self._start_loop(lambda: self._run(game["id"], generation))
        return {"ok": True, "message": "ok"}

    def _rematch(self, client: PartyClient, payload: dict) -> dict:
        return self._restart(client, payload, ("finished",))

    def _reset(self, client: PartyClient, payload: dict) -> dict:
        """Start again from wave one with the same team (LLNG-387)."""
        return self._restart(client, payload, ("running", "finished"))

    def _restart(self, client: PartyClient, payload: dict, statuses: tuple[str, ...]) -> dict:
        with self._lock:
            old = self._current_locked(payload, *statuses)
            if not self._may_steer_locked(client, old):
                return {"ok": False, "message": "party_manager_required"}
            gone = self._offline_ids & set(old["players"])
            away = {key for key in gone if not self._service.is_online(key)}
            if away < set(old["players"]):  # somebody has to be left to play
                for key in away:
                    del old["players"][key]
            if old["creator_id"] not in old["players"]:
                old["creator_id"] = next(iter(old["players"]), client.client_id)
            players = {key: self._player(player["name"], player["slot"]) for key, player in old["players"].items()}
            game = self._new_round(old["creator_id"], players)
            # A new id makes every window drop what it showed of the old game.
            game.update(generation=old["generation"], income=old["income"], map=old["map"])
            self._round = game
            generation = self._begin_locked(game)
        self._changed()
        self._publish_board()
        self._start_loop(lambda: self._run(game["id"], generation))
        return {"ok": True, "message": "ok"}

    def _begin_locked(self, game: dict) -> int:
        gameflow.clear(game)
        game.update(status="running", phase="build", phase_until=self._clock() + FIRST_BUILD_SECONDS,
                    generation=game["generation"] + 1)
        mana = R.start_mana(len(game["players"]), game["income"])
        for client_id, player in game["players"].items():
            player["mana"] = mana
            self._place_avatar_locked(game, player)
            self._playing(client_id, TITLE)
        return game["generation"]

    # -- input ----------------------------------------------------------------
    def _input(self, client: PartyClient, payload: dict) -> dict:
        mx, my = _number(payload.get("x"), -1, 1), _number(payload.get("y"), -1, 1)
        aim = _number(payload.get("aim"), -math.tau, math.tau)
        dist = _number(payload.get("dist"), 0, 40)
        fire = payload.get("fire")
        # The window numbers its jumps; a new number starts one.
        jump = payload.get("jump", 0)
        if not isinstance(fire, bool) or type(jump) is not int:
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game = self._current_locked(payload, "running")
            player = game["players"].get(client.client_id)
            if player is None:
                return {"ok": False, "message": "party_bulwark_not_playing"}
            self._offline_ids.discard(client.client_id)
            if gameflow.newer_input(player, payload):
                player.update(mx=mx, my=my, aim=aim, dist=dist, fire=fire, input_tick=game["tick"])
                if jump > player["jump_id"]:
                    player["jump_id"] = jump
                    if game["tick"] >= player["jump_until"]:
                        player["jump_until"] = game["tick"] + R.JUMP_TICKS
        return {"ok": True, "message": "ok"}

    def _plan(self, client: PartyClient, payload: dict) -> dict:
        """What a defender is about to build: shown to the others, kept nowhere."""
        tool = payload.get("tool")
        if tool not in ("", "upgrade", "sell") and tool not in tuple(R.STRUCTURES):
            raise ValueError("party_action_invalid")
        cell = list(self._cell(payload)) if tool else [0, 0]
        with self._lock:
            game, player = self._member_locked(client, payload)
            data = {"round": game["id"], "slot": player["slot"], "tool": tool, "x": cell[0], "y": cell[1]}
        self._service.game_bus.publish("bulwark.plan", data)
        return {"ok": True, "message": "ok"}

    # -- building -------------------------------------------------------------
    def _blocked_locked(self, game: dict) -> set:
        return set(game["structures"]) | set(R.CORE_CELLS) | R.terrain_cells(game["map"])

    def _solid_locked(self, game: dict) -> set:
        """What the attackers walk around: buildings, lakes and rocks."""
        return set(game["structures"]) | R.terrain_cells(game["map"])

    def _flow_locked(self, game: dict) -> dict:
        if game["flow"] is None:
            game["flow"] = R.flow_field(self._solid_locked(game))
        return game["flow"]

    @staticmethod
    def _cell(payload: dict) -> tuple[int, int]:
        x, y = payload.get("x"), payload.get("y")
        if type(x) is not int or type(y) is not int or not R.inside(x, y):
            raise ValueError("party_action_invalid")
        return x, y

    def _build(self, client: PartyClient, payload: dict) -> dict:
        kind = payload.get("kind")
        if kind not in R.STRUCTURES:
            return {"ok": False, "message": "party_action_invalid"}
        cell = self._cell(payload)
        with self._lock:
            game, player = self._member_locked(client, payload, building=True)
            if not self._may_build_locked(client.client_id, kind):
                return {"ok": False, "message": "party_bulwark_locked"}
            old = game["structures"].get(cell)
            # A tower may replace a wall; the wall's price counts towards it.
            upgrade_wall = old is not None and old["kind"] == "wall" and kind != "wall"
            if cell in R.protected_cells():
                return {"ok": False, "message": "party_bulwark_protected"}
            if cell in R.terrain_cells(game["map"]):
                return {"ok": False, "message": "party_bulwark_terrain"}
            if (old is not None and not upgrade_wall) or cell in R.CORE_CELLS or cell in [gate for gate, _ in R.GATES]:
                return {"ok": False, "message": "party_bulwark_occupied"}
            price = R.STRUCTURES[kind]["cost"] - (R.STRUCTURES["wall"]["cost"] if upgrade_wall else 0)
            if player["mana"] < price:
                return {"ok": False, "message": "party_bulwark_no_mana"}
            if old is None:
                for other in game["players"].values():
                    if R.collides(other["x"], other["y"], {cell}) and not R.collides(other["x"], other["y"], ()):
                        return {"ok": False, "message": "party_bulwark_occupied"}
                flow = R.flow_field(self._solid_locked(game) | {cell})
                if any(gate not in flow for gate, _first in R.GATES):
                    return {"ok": False, "message": "party_bulwark_blocks_path"}
                game["flow"] = flow
            player["mana"] -= price
            # Building over a box picks it up, so it is not buried for good.
            for key, box in list(game["boxes"].items()):
                if (math.floor(box["x"]), math.floor(box["y"])) == cell:
                    self._take_box_locked(game, key, player, game.setdefault("effects", []))
            game["structures"][cell] = {
                "kind": kind, "level": 1, "owner": player["slot"], "spent": R.STRUCTURES[kind]["cost"],
                "wave": game["wave"], "cooldown": 0,
            }
        self._publish_board()
        return {"ok": True, "message": "ok"}

    def _upgrade(self, client: PartyClient, payload: dict) -> dict:
        cell = self._cell(payload)
        with self._lock:
            game, player = self._member_locked(client, payload)
            item = game["structures"].get(cell)
            if item is None or item["level"] >= R.MAX_STRUCTURE_LEVEL:
                return {"ok": False, "message": "party_bulwark_no_upgrade"}
            price = R.STRUCTURES[item["kind"]]["cost"] * item["level"]
            if player["mana"] < price:
                return {"ok": False, "message": "party_bulwark_no_mana"}
            player["mana"] -= price
            item["level"] += 1
            item["spent"] += price
        self._publish_board()
        return {"ok": True, "message": "ok"}

    def _sell(self, client: PartyClient, payload: dict) -> dict:
        cell = self._cell(payload)
        with self._lock:
            game, player = self._member_locked(client, payload, building=True)
            item = game["structures"].get(cell)
            if item is None:
                return {"ok": False, "message": "party_action_invalid"}
            owners = {other["slot"] for other in game["players"].values()}
            if item["owner"] != player["slot"] and item["owner"] in owners and not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_bulwark_not_yours"}
            # Taken back in the same build phase: a slip of the mouse costs nothing.
            share = 1.0 if item["wave"] == game["wave"] else R.SELL_SHARE
            refund = int(item["spent"] * share)
            owner = next((other for other in game["players"].values() if other["slot"] == item["owner"]), player)
            owner["mana"] += refund
            del game["structures"][cell]
            game["flow"] = None
        self._publish_board()
        return {"ok": True, "message": "ok"}

    def _arm(self, client: PartyClient, payload: dict) -> dict:
        """Buy a weapon, or switch to one bought before."""
        weapon = payload.get("weapon")
        if weapon not in R.WEAPONS:
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            _game, player = self._member_locked(client, payload)
            if not self._may_arm_locked(client.client_id, weapon):
                return {"ok": False, "message": "party_bulwark_locked"}
            if weapon not in player["owned"]:
                price = R.WEAPONS[weapon]["price"]
                if player["mana"] < price:
                    return {"ok": False, "message": "party_bulwark_no_mana"}
                player["mana"] -= price
                player["owned"].add(weapon)
            player["weapon"] = weapon
        self._publish_board()
        return {"ok": True, "message": "ok"}

    def _power(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            _game, player = self._member_locked(client, payload)
            if player["power"] >= R.MAX_POWER:
                return {"ok": False, "message": "party_bulwark_no_upgrade"}
            price = 80 * player["power"]
            if player["mana"] < price:
                return {"ok": False, "message": "party_bulwark_no_mana"}
            player["mana"] -= price
            player["power"] += 1
        self._publish_board()
        return {"ok": True, "message": "ok"}

    def _gift(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game, player = self._member_locked(client, payload)
            other = next((item for item in game["players"].values()
                          if item is not player and item["slot"] == payload.get("slot")), None)
            amount = min(50, player["mana"])
            if other is None:
                return {"ok": False, "message": "party_action_invalid"}
            if amount <= 0:
                return {"ok": False, "message": "party_bulwark_no_mana"}
            player["mana"] -= amount
            other["mana"] += amount
        self._publish_board()
        return {"ok": True, "message": "ok"}

    def _upgrade_shield(self, client: PartyClient, payload: dict) -> dict:
        """Any defender may pay the next shield level for the team."""
        with self._lock:
            game, player = self._member_locked(client, payload)
            if game["shield_level"] >= len(R.SHIELD_LEVELS):
                return {"ok": False, "message": "party_bulwark_no_upgrade"}
            old, new = R.SHIELD_LEVELS[game["shield_level"] - 1], R.SHIELD_LEVELS[game["shield_level"]]
            if player["mana"] < new["price"]:
                return {"ok": False, "message": "party_bulwark_no_mana"}
            player["mana"] -= new["price"]
            game["shield_level"] += 1
            game["shield"] = min(float(new["points"]), game["shield"] + new["points"] - old["points"])
        self._publish_board()
        return {"ok": True, "message": "ok"}

    def _configure(self, client: PartyClient, payload: dict) -> dict:
        """The host sets how much mana the team gets; it counts from the next payout."""
        income, map_key = payload.get("income"), payload.get("map")
        if income is not None and (type(income) is not int or income not in R.INCOME_CHOICES):
            return {"ok": False, "message": "party_action_invalid"}
        if map_key is not None and map_key not in R.MAP_KEYS:
            return {"ok": False, "message": "party_action_invalid"}
        if income is None and map_key is None:
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game = self._current_locked(payload, "lobby", "running", "finished")
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            if map_key is not None:
                # The map is chosen before the game starts (or for the next game); a running game keeps its own.
                if game["status"] == "running":
                    return {"ok": False, "message": "party_bulwark_map_locked"}
                game["map"] = map_key
                game["flow"] = None
            if income is not None:
                game["income"] = income
        self._changed()
        return {"ok": True, "message": "ok"}

    def _team_locked(self, game: dict) -> int:
        """The team size mana is paid for: of the running wave, else who is here now."""
        if game["phase"] == "wave":
            return game["team"]
        return max(1, sum(1 for key in game["players"] if key not in self._offline_ids))

    def _ready(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game, player = self._member_locked(client, payload, building=True)
            player["ready"] = True
            started = self._all_ready_locked(game)
            if started:
                self._start_wave_locked(game)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _all_ready_locked(self, game: dict) -> bool:
        present = [player for key, player in game["players"].items() if key not in self._offline_ids]
        return bool(present) and all(player["ready"] for player in present)

    # -- pause and stop (LLNG-387) ---------------------------------------------
    def _pause(self, client: PartyClient, payload: dict) -> dict:
        pause = payload.get("paused")
        if not isinstance(pause, bool):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game = self._current_locked(payload, "running")
            if client.client_id not in game["players"] and not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_bulwark_not_playing"}
            changed = gameflow.set_paused(game, pause, self._clock(), client.nickname, shift=("phase_until",))
        if changed:
            self._changed()
        return {"ok": True, "message": "ok"}

    def _stop(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "running")
            if not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_manager_required"}
            gameflow.clear(game, stopped=True)
            self._finish_locked(game, "")
        self._changed()
        return {"ok": True, "message": "ok"}

    def _finish_locked(self, game: dict, result: str) -> None:
        game.update(status="finished", result=result)
        if result == "won" and not game.get("tech_paid"):
            # A tree point for everybody who stood to the end.
            game["tech_paid"] = True
            self._tech.award("bulwark", game["players"])
        for client_id in game["players"]:
            self._playing(client_id, "")

    # -- simulation -------------------------------------------------------------
    def _run(self, round_id: str, generation: int) -> None:
        next_at = self._clock()
        while not self._service.game_bus.closed:
            next_at += TICK_SECONDS
            now = self._clock()
            if next_at < now - 1.0:
                next_at = now  # after a stall, do not race through the missed ticks
            time.sleep(max(0.0, next_at - now))
            try:
                if not self.step(round_id, generation):
                    return
            except RuntimeError:  # the bus closed while the launcher shuts down
                return

    def step(self, round_id: str, generation: int) -> bool:
        """Advance one tick; False once this game is over (ends the loop)."""
        with self._lock:
            game = self._round
            if game is None or game["id"] != round_id or game["generation"] != generation:
                return False
            if game["status"] != "running":
                return False
            if gameflow.frozen(game, self._clock()):
                return True
            game["tick"] += 1
            effects = game.setdefault("effects", [])
            self._recharge_shield_locked(game)
            self._move_avatars_locked(game)
            self._fire_avatars_locked(game, effects)
            collected = self._collect_boxes_locked(game, effects)
            changed = False
            if game["phase"] == "build":
                if self._clock() >= game["phase_until"]:
                    self._start_wave_locked(game)
                    changed = True
            else:
                self._spawn_locked(game)
                self._move_enemies_locked(game, effects)
                self._fire_towers_locked(game, effects)
                changed = self._end_wave_locked(game)
            data = None
            if changed or game["tick"] % SNAPSHOT_EVERY == 0:
                data = self._snapshot_locked(game, effects)
                game["effects"] = []
            running = game["status"] == "running"
        if data is not None:
            self._service.game_bus.publish("bulwark.tick", data)
        if changed:
            self._changed()
        if changed or collected:
            self._publish_board()
        return running

    def _snapshot_locked(self, game: dict, effects: list) -> dict:
        # Positions in twentieths of a cell and short lists keep the traffic low.
        return {
            "round": game["id"], "tick": game["tick"], "phase": game["phase"], "wave": game["wave"],
            "core": game["core"], "shield": math.ceil(game["shield"]), "left": len(game["queue"]) + len(game["enemies"]),
            "e": [
                [key, R.ENEMY_KINDS.index(enemy["kind"]), round(enemy["x"] * 20), round(enemy["y"] * 20),
                 max(1, round(100 * enemy["hp"] / enemy["max_hp"])), int(enemy["slow"] > 0)]
                for key, enemy in game["enemies"].items()
            ],
            "p": [
                [player["slot"], round(player["x"] * 100), round(player["y"] * 100), round(player["aim"] * 100),
                 player["input_seq"], max(0, player["jump_until"] - game["tick"])]
                for player in game["players"].values()
            ],
            # Where a box lies, where it came from and how long ago (for the flight).
            "m": [
                [key, round(box["x"] * 20), round(box["y"] * 20), round(box["from"][0] * 20), round(box["from"][1] * 20),
                 min(R.BOX_FLIGHT_TICKS, game["tick"] - box["born"])]
                for key, box in game["boxes"].items()
            ],
            "fx": list(effects),
        }

    def _move_avatars_locked(self, game: dict) -> None:
        blocked = self._blocked_locked(game)
        for player in game["players"].values():
            if game["tick"] - player["input_tick"] > INPUT_TIMEOUT_TICKS:
                player.update(mx=0.0, my=0.0, fire=False)
            if player["mx"] or player["my"]:
                # In the air only the core is in the way.
                walls = (set(R.CORE_CELLS) | R.terrain_cells(game["map"])) if game["tick"] < player["jump_until"] else blocked
                player["x"], player["y"] = R.step_avatar(
                    player["x"], player["y"], player["mx"], player["my"], TICK_SECONDS, walls)

    def _hit_locked(self, game: dict, key: int, damage: float, effects: list, shooter: dict | None = None) -> None:
        enemy = game["enemies"].get(key)
        if enemy is None:
            return
        enemy["hp"] -= max(1.0, damage - enemy["armour"])
        if enemy["hp"] <= 0:
            del game["enemies"][key]
            effects.append(["d", round(enemy["x"] * 10), round(enemy["y"] * 10), R.ENEMY_KINDS.index(enemy["kind"])])
            if shooter is not None:
                shooter["kills"] += 1
            self._drop_boxes_locked(game, enemy)

    def _drop_boxes_locked(self, game: dict, enemy: dict) -> None:
        count, value = R.BOX_DROPS.get(enemy["kind"], (0, 0))
        flow = self._flow_locked(game) if count else {}
        for _ in range(count):
            if len(game["boxes"]) >= R.MAX_BOXES:
                return
            # A spot an avatar can reach; failing that, where the attacker fell.
            spot = (enemy["x"], enemy["y"])
            for _attempt in range(12):
                angle, distance = self._rng.uniform(0, math.tau), self._rng.uniform(1.0, 3.0)
                x, y = enemy["x"] + distance * math.cos(angle), enemy["y"] + distance * math.sin(angle)
                cell = (math.floor(x), math.floor(y))
                if cell in flow and cell not in R.CORE_CELLS and not R.collides(x, y, ()):
                    spot = (x, y)
                    break
            game["boxes"][game["next_box"]] = {
                "x": spot[0], "y": spot[1], "from": (enemy["x"], enemy["y"]), "born": game["tick"],
                "value": round(value * game["income"] / 100),
            }
            game["next_box"] += 1

    def _collect_boxes_locked(self, game: dict, effects: list) -> bool:
        collected = False
        for key, box in list(game["boxes"].items()):
            if game["tick"] - box["born"] < R.BOX_FLIGHT_TICKS:
                continue
            for client_id, player in game["players"].items():
                if client_id in self._offline_ids or math.hypot(player["x"] - box["x"], player["y"] - box["y"]) > R.BOX_REACH:
                    continue
                self._take_box_locked(game, key, player, effects)
                collected = True
                break
        return collected

    def _take_box_locked(self, game: dict, key: int, player: dict, effects: list) -> None:
        box = game["boxes"].pop(key)
        player["mana"] += box["value"]
        effects.append(["c", round(box["x"] * 10), round(box["y"] * 10), box["value"], player["slot"]])

    def _blast_locked(self, game: dict, x: float, y: float, radius: float, damage: float, effects: list,
                      *, air: bool, shooter: dict | None = None) -> None:
        effects.append(["b", round(x * 10), round(y * 10), round(radius * 10)])
        for key, enemy in list(game["enemies"].items()):
            if (air or not R.ENEMIES[enemy["kind"]]["flies"]) and math.hypot(enemy["x"] - x, enemy["y"] - y) <= radius:
                self._hit_locked(game, key, damage, effects, shooter)

    def _fire_avatars_locked(self, game: dict, effects: list) -> None:
        for player in game["players"].values():
            if player["cooldown"]:
                player["cooldown"] -= 1
                continue
            if not player["fire"]:
                continue
            weapon = R.WEAPONS[player["weapon"]]
            player["cooldown"] = weapon["cooldown"] - 1
            damage = weapon["damage"] * (1 + R.POWER_STEP * (player["power"] - 1))
            for offset in weapon["spread"]:
                dx, dy = math.cos(player["aim"] + offset), math.sin(player["aim"] + offset)
                target, reach = None, weapon["range"]
                # Shots fly over walls: the first attacker close enough to the line is hit.
                for key, enemy in game["enemies"].items():
                    ex, ey = enemy["x"] - player["x"], enemy["y"] - player["y"]
                    along = ex * dx + ey * dy
                    if 0 <= along < reach and abs(ex * dy - ey * dx) <= R.ENEMIES[enemy["kind"]]["radius"] + 0.15:
                        target, reach = key, along
                if weapon["splash"] and target is None:
                    reach = min(reach, player["dist"])
                end_x, end_y = player["x"] + dx * reach, player["y"] + dy * reach
                effects.append(["s", player["slot"], round(end_x * 10), round(end_y * 10),
                                list(R.WEAPONS).index(player["weapon"])])
                if weapon["splash"]:
                    self._blast_locked(game, end_x, end_y, weapon["splash"], damage, effects, air=True, shooter=player)
                elif target is not None:
                    self._hit_locked(game, target, damage, effects, player)

    def _start_wave_locked(self, game: dict) -> None:
        game["team"] = self._team_locked(game)
        game["wave"] += 1
        game["phase"] = "wave"
        game["queue"] = R.wave_queue(game["wave"], len(game["players"]), self._rng)
        game["gates"] = R.open_gates(game["wave"])
        game["spawn_wait"] = 0
        for player in game["players"].values():
            player["ready"] = False

    def _spawn_locked(self, game: dict) -> None:
        if game["spawn_wait"]:
            game["spawn_wait"] -= 1
            return
        if not game["queue"] or len(game["enemies"]) >= R.MAX_ALIVE:
            return
        kind = game["queue"].pop(0)
        number = game["next_enemy"]
        game["next_enemy"] += 1
        gate = game["gates"][number % len(game["gates"])]
        stats = R.ENEMIES[kind]
        hp = stats["hp"] * R.hp_scale(game["wave"]) * (R.boss_scale(game["team"]) if kind == "boss" else 1)
        game["enemies"][number] = {
            "kind": kind, "x": gate[0] + 0.5, "y": gate[1] + 0.5, "cell": gate, "hp": hp, "max_hp": hp,
            "armour": stats["armour"] + (game["wave"] // 6 if stats["armour"] else 0),
            "speed": stats["speed"] * self._rng.uniform(0.9, 1.1), "slow": 0, "strike": 0, "spot": None,
        }
        game["spawn_wait"] = R.spawn_gap(game["wave"])

    def _recharge_shield_locked(self, game: dict) -> None:
        level = R.SHIELD_LEVELS[game["shield_level"] - 1]
        # Counted in ticks, so a pause stops the recharge and the quiet time alike.
        if game["shield"] < level["points"] and game["tick"] - game["shield_hit"] > level["delay"] / TICK_SECONDS:
            game["shield"] = min(float(level["points"]), game["shield"] + level["regen"] * TICK_SECONDS)

    def _strike_shield_locked(self, game: dict, number: int, enemy: dict, step: float, flow: dict,
                              effects: list) -> bool:
        """True while the attacker stands at the shield and strikes it."""
        cx, cy = R.CORE_CENTRE
        distance = math.hypot(enemy["x"] - cx, enemy["y"] - cy)
        if game["shield"] <= 0 or not R.SHIELD_RADIUS - R.SHIELD_SHELL <= distance <= R.SHIELD_RADIUS:
            return False
        angle = math.atan2(enemy["y"] - cy, enemy["x"] - cx)
        if enemy["spot"] is None:
            # Spread along the surface, so a group does not stand in one spot.
            enemy["spot"] = angle + ((number % 7) - 3) * 0.16
        turn = max(-step / distance, min(step / distance, enemy["spot"] - angle))
        x, y = cx + distance * math.cos(angle + turn), cy + distance * math.sin(angle + turn)
        cell = (math.floor(x), math.floor(y))
        if R.ENEMIES[enemy["kind"]]["flies"] or (cell in flow and cell not in game["structures"]):
            enemy.update(x=x, y=y, cell=cell)
        if enemy["strike"]:
            enemy["strike"] -= 1
            return True
        enemy["strike"] = R.SHIELD_STRIKE_TICKS - 1
        game["shield"] = max(0.0, game["shield"] - R.STRIKES[enemy["kind"]])
        game["shield_hit"] = game["tick"]
        effects.append(["h", round((cx + R.SHIELD_RADIUS * math.cos(angle)) * 10),
                        round((cy + R.SHIELD_RADIUS * math.sin(angle)) * 10), int(game["shield"] <= 0)])
        return True

    def _move_enemies_locked(self, game: dict, effects: list) -> None:
        flow = self._flow_locked(game)
        for key, enemy in list(game["enemies"].items()):
            stats = R.ENEMIES[enemy["kind"]]
            step = enemy["speed"] * TICK_SECONDS * (0.5 if enemy["slow"] else 1.0)
            if enemy["slow"]:
                enemy["slow"] -= 1
            if self._strike_shield_locked(game, key, enemy, step, flow, effects):
                continue
            if stats["flies"]:
                tx, ty = R.CORE_CENTRE
                arrived = math.hypot(tx - enemy["x"], ty - enemy["y"]) <= 1.0
            else:
                ahead = flow.get(enemy["cell"], enemy["cell"])
                tx, ty = ahead[0] + 0.5, ahead[1] + 0.5
                arrived = enemy["cell"] in R.CORE_CELLS
            if arrived:
                del game["enemies"][key]
                game["core"] = max(0, game["core"] - stats["leak"])
                effects.append(["l", round(enemy["x"] * 10), round(enemy["y"] * 10)])
                continue
            distance = math.hypot(tx - enemy["x"], ty - enemy["y"])
            if distance <= step:
                enemy["x"], enemy["y"] = tx, ty
                if not stats["flies"]:
                    enemy["cell"] = ahead
            else:
                enemy["x"] += (tx - enemy["x"]) / distance * step
                enemy["y"] += (ty - enemy["y"]) / distance * step

    def _thorns_locked(self, game: dict, x: int, y: int, item: dict, effects: list) -> None:
        """Walls of level 2 and 3 hurt the ground attackers that pass them."""
        damage = R.WALL_THORNS[item["level"] - 1]
        if not damage:
            return
        if item["cooldown"]:
            item["cooldown"] -= 1
            return
        victims = [key for key, enemy in game["enemies"].items()
                   if not R.ENEMIES[enemy["kind"]]["flies"] and math.hypot(enemy["x"] - x - 0.5, enemy["y"] - y - 0.5) <= R.THORN_REACH]
        if victims:
            item["cooldown"] = R.THORN_TICKS - 1
            for key in victims:
                self._hit_locked(game, key, damage, effects)

    def _fire_towers_locked(self, game: dict, effects: list) -> None:
        for (x, y), item in game["structures"].items():
            if item["kind"] == "wall":
                self._thorns_locked(game, x, y, item, effects)
                continue
            if item["cooldown"]:
                item["cooldown"] -= 1
                continue
            stats = R.STRUCTURES[item["kind"]]
            cx, cy = x + 0.5, y + 0.5
            reach = stats["range"] + 0.5 * (item["level"] - 1)
            damage = stats["damage"] * 1.6 ** (item["level"] - 1)
            targets = [
                (math.hypot(enemy["x"] - R.CORE_CENTRE[0], enemy["y"] - R.CORE_CENTRE[1]), key, enemy)
                for key, enemy in game["enemies"].items()
                if (stats["air"] or not R.ENEMIES[enemy["kind"]]["flies"])
                and math.hypot(enemy["x"] - cx, enemy["y"] - cy) <= reach
            ]
            if not targets:
                continue
            item["cooldown"] = stats["cooldown"] - 1
            _distance, key, enemy = min(targets)  # whoever is closest to the core
            kind = list(R.STRUCTURES).index(item["kind"])
            if item["kind"] == "frost":
                effects.append(["f", x, y, round(reach * 10)])
                for _d, other, body in targets:
                    body["slow"] = R.FROST_SLOW_TICKS
                    self._hit_locked(game, other, damage, effects)
                continue
            effects.append(["t", x, y, round(enemy["x"] * 10), round(enemy["y"] * 10), kind])
            if stats["splash"]:
                self._blast_locked(game, enemy["x"], enemy["y"], stats["splash"], damage, effects, air=stats["air"])
            else:
                self._hit_locked(game, key, damage, effects)

    def _end_wave_locked(self, game: dict) -> bool:
        if game["core"] <= 0:
            self._finish_locked(game, "lost")
            return True
        if game["queue"] or game["enemies"]:
            return False
        if game["wave"] >= R.MAX_WAVE:
            self._finish_locked(game, "won")
            return True
        reward = R.wave_reward(game["wave"], game["team"], game["income"])
        game["paid"].append(reward)
        game["core"] = min(R.CORE_HP, game["core"] + R.CORE_REPAIR)
        for player in game["players"].values():
            player["mana"] += reward
        game["phase"] = "build"
        game["phase_until"] = self._clock() + BUILD_SECONDS
        return True

    # -- leaving --------------------------------------------------------------
    def _drop_locked(self, client_id: str) -> None:
        game = self._round
        if game is None or client_id not in game["players"]:
            return
        del game["players"][client_id]
        self._playing(client_id, "")
        if not game["players"]:
            self._round = None
            return
        if game["creator_id"] == client_id:
            game["creator_id"] = next(iter(game["players"]))
        if game["status"] == "running" and game["phase"] == "build" and self._all_ready_locked(game):
            self._start_wave_locked(game)

    def _offline(self, client_id: str) -> None:
        with self._lock:
            game = self._round
            if game is None or client_id not in game["players"]:
                return
            if game["status"] == "running":
                # The place stays: the player may come back with their mana and weapons.
                self._offline_ids.add(client_id)
                game["players"][client_id].update(mx=0.0, my=0.0, fire=False)
                return
            self._drop_locked(client_id)
        self._changed()
