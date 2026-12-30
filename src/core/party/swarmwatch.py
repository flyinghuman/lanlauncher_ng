"""Server side of the minigame Swarm Watch (LLNG-498).

Cooperative arena: the players hold out against waves of creatures, help each
other up when one falls, and after every wave each picks one of three
upgrades. The server simulates everything at 20 Hz and sends a snapshot every
second tick; windows only draw it (and predict their own figure's movement).

Who joins a running game while a wave is on watches and steps in with the next
pick, with as many upgrades as the others have.
"""

from __future__ import annotations

import math
import random
import secrets
import threading
import time
from typing import Callable

from src.core.party import gameflow
from src.core.party import techtree
from src.core.party import swarmwatch_rules as R
from src.core.party.identity import PartyClient
from src.core.party.service import PartyService

TITLE = "Swarm Watch"
MAX_PLAYERS = 8
TICK_SECONDS = 1 / 20
SNAPSHOT_EVERY = 2
PREPARE_SECONDS = 4.0
PICK_SECONDS = 25.0
# A window that stops reporting (closed, frozen) must not keep walking and firing.
INPUT_TIMEOUT_TICKS = 30


def _start_thread(target: Callable[[], None]) -> None:
    threading.Thread(target=target, daemon=True, name="party-swarmwatch").start()


def _number(value, low: float, high: float) -> float:
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("party_action_invalid")
    return max(low, min(high, float(value)))


class PartySwarmwatch:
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
        self._tech_store = tech
        # record_win: every minigame gets it; a cooperative game has no loser to enter.
        self._service = service
        self._playing = playing
        self._clock = clock
        self._start_loop = start_loop
        self._rng = rng or random.Random()
        self._lock = threading.RLock()
        self._round: dict | None = None
        self._offline_ids: set[str] = set()
        for name, handler in (
            ("swarmwatch.state", self._state),
            ("swarmwatch.create", self._create),
            ("swarmwatch.join", self._join),
            ("swarmwatch.leave", self._leave),
            ("swarmwatch.start", self._start),
            ("swarmwatch.rematch", self._rematch),
            ("swarmwatch.input", self._input),
            ("swarmwatch.pick", self._pick),
            ("swarmwatch.arm", self._arm),
            ("swarmwatch.unlock", self._unlock),
            ("swarmwatch.pause", self._pause),
            ("swarmwatch.stop", self._stop),
            ("swarmwatch.reset", self._reset),
        ):
            service.register_game_action(name, handler)
        service.add_offline_listener(self._offline)

    # -- views ----------------------------------------------------------------
    def _players_locked(self, game: dict) -> list[dict]:
        entries = []
        for client_id, player in sorted(game["players"].items(), key=lambda item: item[1]["slot"]):
            entry = {key: player[key] for key in ("name", "slot", "kills", "revives", "waiting", "choices", "picked", "weapon")}
            entry.update(client_id=client_id, upgrades=dict(player["upgrades"]), hp=math.ceil(player["hp"]),
                         points=self._tech.points("swarmwatch", client_id), unlocked=self._tech.unlocked("swarmwatch", client_id),
                         max_hp=R.max_hp(player["upgrades"]), down=player["down"], x=player["x"], y=player["y"],
                         away=client_id in self._offline_ids, bot=False)
            entries.append(entry)
        return entries

    def _view_locked(self) -> dict | None:
        game = self._round
        if game is None:
            return None
        now = self._clock()
        held = game["paused_at"] if gameflow.paused(game) else now
        timed = game["status"] == "running" and game["phase"] != "wave"
        return {
            **gameflow.view(game, now),
            "id": game["id"], "status": game["status"], "creator_id": game["creator_id"], "phase": game["phase"],
            "wave": game["wave"], "max_wave": R.MAX_WAVE, "result": game["result"],
            "phase_ms": round(max(0.0, game["phase_until"] - held) * 1000) if timed else 0,
            "tick": game["tick"], "max_players": MAX_PLAYERS, "players": self._players_locked(game),
        }

    def _changed(self) -> None:
        with self._lock:
            view = self._view_locked()
        self._service.game_bus.publish("swarmwatch.round", {"round": view})

    def _state(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            self._offline_ids.discard(client.client_id)
            game = self._round
            result = {
                "ok": True, "message": "ok", "round": self._view_locked(),
                "client_id": client.client_id, "can_manage": self._service.is_manager(client),
                "rules": {
                    "tree": [{**node, "unlocks": list(node["unlocks"])} for node in R.TREE],
                    "weapons": list(R.WEAPONS), "base_weapons": list(R.BASE_WEAPONS), "turrets": list(R.TURRETS),
                },
            }
            if game is not None:
                result["snapshot"] = self._snapshot_locked(game, [])
            return result

    # -- lobby ----------------------------------------------------------------
    def _current_locked(self, payload: dict, *statuses: str) -> dict:
        game = self._round
        if game is None or game["id"] != payload.get("round") or game["status"] not in statuses:
            raise ValueError("party_swarmwatch_round_gone")
        return game

    def _may_steer_locked(self, client: PartyClient, game: dict) -> bool:
        return client.client_id == game["creator_id"] or self._service.is_manager(client)

    @staticmethod
    def _player(name: str, slot: int) -> dict:
        return {
            "name": name, "slot": slot, "weapon": "blaster", "upgrades": {}, "hp": float(R.PLAYER_HP), "down": False, "waiting": False,
            "choices": [], "picked": False, "kills": 0, "revives": 0, "revive": 0,
            "x": R.WIDTH / 2, "y": R.HEIGHT / 2, "aim": 0.0, "mx": 0.0, "my": 0.0, "fire": False,
            "cooldown": 0, "hurt_until": 0, "dash_id": 0, "dash_until": 0, "dash_ready": 0,
            "input_tick": 0, "input_seq": 0,
        }

    def _free_slot_locked(self, game: dict) -> int:
        taken = {player["slot"] for player in game["players"].values()}
        free = [slot for slot in range(1, MAX_PLAYERS + 1) if slot not in taken]
        if not free:
            raise ValueError("party_swarmwatch_full")
        return free[0]

    def _active_locked(self, game: dict) -> list[tuple[str, dict]]:
        """Who plays right now: not waiting for the next pick and not offline."""
        return [(key, player) for key, player in game["players"].items()
                if not player["waiting"] and key not in self._offline_ids]

    def _place_locked(self, player: dict) -> None:
        angle = math.tau * (player["slot"] - 1) / MAX_PLAYERS
        player.update(x=R.WIDTH / 2 + 70 * math.cos(angle), y=R.HEIGHT / 2 + 70 * math.sin(angle),
                      mx=0.0, my=0.0, fire=False)

    def _new_round(self, creator: str, players: dict) -> dict:
        return {
            "id": secrets.token_hex(8), "status": "lobby", "creator_id": creator, "players": players,
            "phase": "prepare", "phase_until": 0.0, "wave": 0, "result": "", "tick": 0,
            "enemies": {}, "shots": {}, "orbs": {}, "turrets": {}, "queue": [], "spawn_wait": 0, "next_id": 1, "team": 1,
            "generation": 0, **gameflow.fresh(),
        }

    def _create(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            if self._round is not None and self._round["status"] != "finished":
                return {"ok": False, "message": "party_swarmwatch_busy"}
            previous = self._round
            self._round = self._new_round(client.client_id, {client.client_id: self._player(client.nickname, 1)})
            if previous is not None:
                self._round["generation"] = previous["generation"]
        self._changed()
        return {"ok": True, "message": "ok"}

    def _join(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "lobby", "running", "finished")
            if client.client_id not in game["players"]:
                player = self._player(client.nickname, self._free_slot_locked(game))
                game["players"][client.client_id] = player
                if game["status"] == "running":
                    player["waiting"] = True
                    self._playing(client.client_id, TITLE)
                    if game["phase"] != "wave":
                        self._step_in_locked(game, player)
        self._changed()
        return {"ok": True, "message": "ok"}

    def _step_in_locked(self, game: dict, player: dict) -> None:
        """A latecomer gets the upgrades the others had a chance to pick."""
        for _ in range(max(0, game["wave"] - (1 if game["phase"] == "pick" else 0))):
            # Only the plain upgrades: a turret would have to stand somewhere.
            names = R.offer(player["upgrades"], self._rng)
            player["upgrades"][names[0]] = player["upgrades"].get(names[0], 0) + 1
        player.update(waiting=False, down=False, hp=float(R.max_hp(player["upgrades"])), revive=0)
        self._place_locked(player)
        if game["phase"] == "pick":
            player.update(choices=self._offer_locked(game, player), picked=False)

    def _leave(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            if self._round is None or self._round["id"] != payload.get("round"):
                return {"ok": False, "message": "party_swarmwatch_round_gone"}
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
        self._start_loop(lambda: self._run(game["id"], generation))
        return {"ok": True, "message": "ok"}

    def _rematch(self, client: PartyClient, payload: dict) -> dict:
        return self._restart(client, payload, ("finished",))

    def _reset(self, client: PartyClient, payload: dict) -> dict:
        """Start again from wave one with the same team."""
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
            game["generation"] = old["generation"]
            self._round = game
            generation = self._begin_locked(game)
        self._changed()
        self._start_loop(lambda: self._run(game["id"], generation))
        return {"ok": True, "message": "ok"}

    def _begin_locked(self, game: dict) -> int:
        gameflow.clear(game)
        game.update(status="running", phase="prepare", phase_until=self._clock() + PREPARE_SECONDS,
                    generation=game["generation"] + 1)
        for client_id, player in game["players"].items():
            self._place_locked(player)
            self._playing(client_id, TITLE)
        return game["generation"]

    # -- input and picks -------------------------------------------------------
    def _input(self, client: PartyClient, payload: dict) -> dict:
        mx, my = _number(payload.get("x"), -1, 1), _number(payload.get("y"), -1, 1)
        aim = _number(payload.get("aim"), -math.tau, math.tau)
        fire = payload.get("fire")
        # The window numbers its dashes; a new number starts one.
        dash = payload.get("dash", 0)
        if not isinstance(fire, bool) or type(dash) is not int:
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game = self._current_locked(payload, "running")
            player = game["players"].get(client.client_id)
            if player is None:
                return {"ok": False, "message": "party_swarmwatch_not_playing"}
            self._offline_ids.discard(client.client_id)
            if gameflow.newer_input(player, payload):
                player.update(mx=mx, my=my, aim=aim, fire=fire, input_tick=game["tick"])
                if dash > player["dash_id"]:
                    player["dash_id"] = dash
                    if game["tick"] >= player["dash_ready"] and not player["down"]:
                        player["dash_until"] = game["tick"] + R.DASH_TICKS
                        player["dash_ready"] = game["tick"] + R.dash_cooldown(player["upgrades"])
        return {"ok": True, "message": "ok"}

    def _pick(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            game = self._current_locked(payload, "running")
            player = game["players"].get(client.client_id)
            if player is None:
                return {"ok": False, "message": "party_swarmwatch_not_playing"}
            if gameflow.paused(game):
                return {"ok": False, "message": "party_swarmwatch_paused"}
            choice = payload.get("upgrade")
            # The wave number guards against a click on the choices of an earlier wave.
            if (game["phase"] != "pick" or player["picked"] or choice not in player["choices"]
                    or payload.get("wave") != game["wave"]):
                return {"ok": False, "message": "party_swarmwatch_no_pick"}
            self._take_locked(player, choice)
            if self._all_picked_locked(game):
                self._start_wave_locked(game)
        self._changed()
        return {"ok": True, "message": "ok"}

    # -- upgrade tree (LLNG-532) ------------------------------------------------
    @property
    def _tech(self) -> techtree.TechStore:
        return self._tech_store or techtree.shared()

    def _turret_kinds_locked(self, game: dict, player: dict) -> set[str]:
        client_id = next((key for key, other in game["players"].items() if other is player), "")
        return techtree.unlocked_names(R.TREE, self._tech.unlocked("swarmwatch", client_id), "turret")

    def _offer_locked(self, game: dict, player: dict) -> list[str]:
        return R.offer(player["upgrades"], self._rng, sorted(self._turret_kinds_locked(game, player)))

    def _arm(self, client: PartyClient, payload: dict) -> dict:
        """Switch to a weapon the tree unlocked (or back to the blaster)."""
        weapon = payload.get("weapon")
        if weapon not in R.WEAPONS:
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game = self._current_locked(payload, "lobby", "running", "finished")
            player = game["players"].get(client.client_id)
            if player is None:
                return {"ok": False, "message": "party_swarmwatch_not_playing"}
            allowed = set(R.BASE_WEAPONS) | techtree.unlocked_names(R.TREE, self._tech.unlocked("swarmwatch", client.client_id), "weapon")
            if weapon not in allowed:
                return {"ok": False, "message": "party_swarmwatch_locked"}
            player["weapon"] = weapon
        self._changed()
        return {"ok": True, "message": "ok"}

    def _unlock(self, client: PartyClient, payload: dict) -> dict:
        """Spend a tree point; possible before and after a game, never while it runs."""
        with self._lock:
            game = self._current_locked(payload, "lobby", "finished")
            if client.client_id not in game["players"]:
                return {"ok": False, "message": "party_swarmwatch_not_playing"}
            try:
                self._tech.unlock("swarmwatch", client.client_id, R.TREE, payload.get("node"))
            except techtree.TechTreeError as error:
                return {"ok": False, "message": str(error)}
        self._changed()
        return {"ok": True, "message": "ok"}

    def _take_locked(self, player: dict, name: str) -> None:
        player["upgrades"][name] = player["upgrades"].get(name, 0) + 1
        if name.startswith(R.TURRET_PREFIX):
            self._place_turret_locked(self._round, player, name[len(R.TURRET_PREFIX):])
        if name == "vigor":
            player["hp"] = min(R.max_hp(player["upgrades"]), player["hp"] + 25)
        player["picked"] = True

    def _place_turret_locked(self, game: dict, player: dict, kind: str) -> None:
        """A turret stands where its owner stood; a second one of a kind is set beside the first."""
        if kind not in R.TURRETS or game is None:
            return
        number = player["upgrades"].get(R.TURRET_PREFIX + kind, 1)
        x = R.clamp(player["x"] + 26 * (number - 1), 20, R.WIDTH - 20)
        game["turrets"][self._next_id(game)] = {
            "kind": kind, "slot": player["slot"], "x": float(x), "y": float(R.clamp(player["y"], 20, R.HEIGHT - 20)),
            "cooldown": 0,
        }

    def _all_picked_locked(self, game: dict) -> bool:
        active = self._active_locked(game)
        return bool(active) and all(player["picked"] for _key, player in active)

    # -- pause and stop --------------------------------------------------------
    def _pause(self, client: PartyClient, payload: dict) -> dict:
        pause = payload.get("paused")
        if not isinstance(pause, bool):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            game = self._current_locked(payload, "running")
            if client.client_id not in game["players"] and not self._may_steer_locked(client, game):
                return {"ok": False, "message": "party_swarmwatch_not_playing"}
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
            self._tech.award("swarmwatch", [key for key, player in game["players"].items() if not player["waiting"]])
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
            # With nobody left to play the creatures wait, too.
            if gameflow.frozen(game, self._clock()) or not self._active_locked(game):
                return True
            game["tick"] += 1
            effects = game.setdefault("effects", [])
            changed = False
            self._move_players_locked(game)
            if game["phase"] == "wave":
                self._fire_locked(game, effects)
                self._spawn_locked(game)
                self._move_shots_locked(game, effects)
                self._turrets_locked(game, effects)
                self._orbit_locked(game, effects)
                self._move_enemies_locked(game, effects)
                self._move_orbs_locked(game, effects)
                changed = self._care_locked(game, effects)
                changed = self._end_wave_locked(game, effects) or changed
            elif self._clock() >= game["phase_until"]:
                if game["phase"] == "pick":
                    for _key, player in self._active_locked(game):
                        if not player["picked"]:
                            self._take_locked(player, self._rng.choice(player["choices"]))
                self._start_wave_locked(game)
                changed = True
            data = None
            if changed or game["tick"] % SNAPSHOT_EVERY == 0:
                data = self._snapshot_locked(game, effects)
                game["effects"] = []
            running = game["status"] == "running"
        if data is not None:
            self._service.game_bus.publish("swarmwatch.tick", data)
        if changed:
            self._changed()
        return running

    def _snapshot_locked(self, game: dict, effects: list) -> dict:
        # Whole numbers in short lists keep the traffic low.
        return {
            "round": game["id"], "tick": game["tick"], "phase": game["phase"], "wave": game["wave"],
            "left": len(game["queue"]) + len(game["enemies"]),
            "e": [[key, R.ENEMY_KINDS.index(enemy["kind"]), round(enemy["x"]), round(enemy["y"]),
                   max(1, round(100 * enemy["hp"] / enemy["max_hp"]))]
                  for key, enemy in game["enemies"].items()],
            # slot, position, aim, last input, health, down, revive progress, dash ticks, ticks until the next dash,
            # kills, players helped up
            "p": [[player["slot"], round(player["x"] * 10), round(player["y"] * 10), round(player["aim"] * 100),
                   player["input_seq"], math.ceil(player["hp"]), int(player["down"]),
                   round(100 * player["revive"] / R.REVIVE_TICKS), max(0, player["dash_until"] - game["tick"]),
                   max(0, player["dash_ready"] - game["tick"]), player["kills"], player["revives"]]
                  for player in game["players"].values() if not player["waiting"]],
            "s": [[key, round(shot["x"]), round(shot["y"]), round(shot["vx"]), round(shot["vy"]), shot["slot"]]
                  for key, shot in game["shots"].items()],
            "o": [[key, round(orb["x"]), round(orb["y"]), round(orb["vx"]), round(orb["vy"])]
                  for key, orb in game["orbs"].items()],
            # id, kind (index in the rules), position, owner's slot
            "t": [[key, list(R.TURRETS).index(turret["kind"]), round(turret["x"]), round(turret["y"]), turret["slot"]]
                  for key, turret in game["turrets"].items()],
            "fx": list(effects),
        }

    def _move_players_locked(self, game: dict) -> None:
        for _key, player in game["players"].items():
            if game["tick"] - player["input_tick"] > INPUT_TIMEOUT_TICKS:
                player.update(mx=0.0, my=0.0, fire=False)
            if player["down"] or player["waiting"] or not (player["mx"] or player["my"]):
                continue
            speed = R.speed_of(player["upgrades"]) * (R.DASH_FACTOR if game["tick"] < player["dash_until"] else 1.0)
            player["x"], player["y"] = R.step_player(
                player["x"], player["y"], player["mx"], player["my"], speed, TICK_SECONDS)

    def _next_id(self, game: dict) -> int:
        number = game["next_id"]
        game["next_id"] += 1
        return number

    def _fire_locked(self, game: dict, effects: list) -> None:
        for _key, player in self._active_locked(game):
            if player["cooldown"]:
                player["cooldown"] -= 1
                continue
            if player["down"] or not player["fire"]:
                continue
            upgrades = player["upgrades"]
            weapon = R.WEAPONS.get(player["weapon"], R.WEAPONS["blaster"])
            player["cooldown"] = max(2, round(R.fire_ticks(upgrades) * weapon["rate"])) - 1
            count = weapon["count"] + upgrades.get("multi", 0)
            step = max(weapon["spread"], R.SPREAD)
            speed = R.SHOT_SPEED * weapon["speed"]
            for index in range(count):
                if len(game["shots"]) >= R.MAX_SHOTS:
                    break
                angle = player["aim"] + step * (index - (count - 1) / 2)
                game["shots"][self._next_id(game)] = {
                    "x": player["x"], "y": player["y"], "vx": speed * math.cos(angle),
                    "vy": speed * math.sin(angle), "slot": player["slot"],
                    "ttl": max(2, round(R.SHOT_TICKS * weapon["reach"])),
                    "damage": R.shot_damage(upgrades) * weapon["damage"],
                    "pierce": upgrades.get("pierce", 0) + weapon["pierce"],
                    "blast": upgrades.get("blast", 0) + weapon["blast"], "hit": set(),
                }
            effects.append(["s", player["slot"]])

    def _spawn_locked(self, game: dict) -> None:
        if game["spawn_wait"]:
            game["spawn_wait"] -= 1
            return
        if not game["queue"] or len(game["enemies"]) >= R.MAX_ALIVE:
            return
        kind = game["queue"].pop(0)
        x, y = R.spawn_point(self._rng)
        self._add_enemy_locked(game, kind, x, y)
        game["spawn_wait"] = R.spawn_gap(game["wave"], game["team"])

    def _add_enemy_locked(self, game: dict, kind: str, x: float, y: float) -> None:
        stats = R.ENEMIES[kind]
        hp = stats["hp"] * R.hp_scale(game["wave"]) * (R.boss_scale(game["team"]) if kind == "queen" else 1)
        game["enemies"][self._next_id(game)] = {
            "kind": kind, "x": float(x), "y": float(y), "hp": hp, "max_hp": hp,
            "speed": stats["speed"] * self._rng.uniform(0.9, 1.1), "wait": R.SPIT_EVERY, "orbit_until": 0,
        }

    def _hit_locked(self, game: dict, key: int, damage: float, slot: int, effects: list) -> None:
        enemy = game["enemies"].get(key)
        if enemy is None:
            return
        enemy["hp"] -= damage
        if enemy["hp"] > 0:
            return
        del game["enemies"][key]
        effects.append(["d", round(enemy["x"]), round(enemy["y"]), R.ENEMY_KINDS.index(enemy["kind"])])
        for player in game["players"].values():
            if player["slot"] == slot:
                player["kills"] += 1
        if enemy["kind"] == "splitter":
            for side in (-1, 1):
                self._add_enemy_locked(game, "mini", R.clamp(enemy["x"] + 14 * side, 0, R.WIDTH), enemy["y"])

    def _move_shots_locked(self, game: dict, effects: list) -> None:
        for key, shot in list(game["shots"].items()):
            start_x, start_y = shot["x"], shot["y"]
            step_x, step_y = shot["vx"] * TICK_SECONDS, shot["vy"] * TICK_SECONDS
            shot["x"] += step_x
            shot["y"] += step_y
            shot["ttl"] -= 1
            length = step_x * step_x + step_y * step_y
            # Everything along the way of this tick, nearest first: a fast shot skips nothing.
            found = []
            for number, enemy in game["enemies"].items():
                if number in shot["hit"]:
                    continue
                along = R.clamp(((enemy["x"] - start_x) * step_x + (enemy["y"] - start_y) * step_y) / length, 0, 1)
                reach = R.ENEMIES[enemy["kind"]]["radius"] + R.SHOT_RADIUS
                if math.hypot(start_x + step_x * along - enemy["x"], start_y + step_y * along - enemy["y"]) <= reach:
                    found.append((along, number))
            spent = False
            for _along, number in sorted(found):
                enemy = game["enemies"].get(number)
                if enemy is None:
                    continue
                shot["hit"].add(number)
                x, y = enemy["x"], enemy["y"]
                self._hit_locked(game, number, shot["damage"], shot["slot"], effects)
                if shot["blast"]:
                    radius = R.BLAST_RADIUS + 12 * (shot["blast"] - 1)
                    effects.append(["b", round(x), round(y), radius])
                    for other, body in list(game["enemies"].items()):
                        if other != number and math.hypot(body["x"] - x, body["y"] - y) <= radius:
                            self._hit_locked(game, other, shot["damage"] * 0.5, shot["slot"], effects)
                if not shot["pierce"]:
                    spent = True
                    break
                shot["pierce"] -= 1
            if spent or shot["ttl"] <= 0 or not (-20 <= shot["x"] <= R.WIDTH + 20 and -20 <= shot["y"] <= R.HEIGHT + 20):
                del game["shots"][key]

    def _turrets_locked(self, game: dict, effects: list) -> None:
        """Turrets shoot, pulse or heal on their own; the creatures ignore them."""
        for key, turret in game["turrets"].items():
            if turret["cooldown"]:
                turret["cooldown"] -= 1
                continue
            stats = R.TURRETS[turret["kind"]]
            near = [(math.hypot(enemy["x"] - turret["x"], enemy["y"] - turret["y"]), number)
                    for number, enemy in game["enemies"].items()
                    if math.hypot(enemy["x"] - turret["x"], enemy["y"] - turret["y"]) <= stats["range"]]
            if stats["mode"] == "heal":
                hurt = [player for _k, player in self._active_locked(game) if not player["down"]
                        and player["hp"] < R.max_hp(player["upgrades"])
                        and math.hypot(player["x"] - turret["x"], player["y"] - turret["y"]) <= stats["range"]]
                if not hurt:
                    continue
                turret["cooldown"] = stats["every"] - 1
                for player in hurt:
                    player["hp"] = min(float(R.max_hp(player["upgrades"])), player["hp"] + stats["damage"])
                effects.append(["u", key, 0, 0])
                continue
            if not near:
                continue
            turret["cooldown"] = stats["every"] - 1
            if stats["mode"] == "pulse":
                effects.append(["u", key, 0, 0])
                for _distance, number in near:
                    self._hit_locked(game, number, stats["damage"], turret["slot"], effects)
                continue
            _distance, number = min(near)
            enemy = game["enemies"][number]
            effects.append(["u", key, round(enemy["x"]), round(enemy["y"])])
            self._hit_locked(game, number, stats["damage"], turret["slot"], effects)

    def _orbit_locked(self, game: dict, effects: list) -> None:
        for _key, player in self._active_locked(game):
            blades = player["upgrades"].get("orbit", 0)
            if not blades or player["down"]:
                continue
            turn = game["tick"] * TICK_SECONDS * R.ORBIT_SPEED
            for index in range(blades):
                angle = turn + math.tau * index / blades
                x, y = player["x"] + R.ORBIT_RADIUS * math.cos(angle), player["y"] + R.ORBIT_RADIUS * math.sin(angle)
                for number, enemy in list(game["enemies"].items()):
                    reach = R.ENEMIES[enemy["kind"]]["radius"] + R.ORBIT_REACH
                    if game["tick"] >= enemy["orbit_until"] and math.hypot(enemy["x"] - x, enemy["y"] - y) <= reach:
                        enemy["orbit_until"] = game["tick"] + R.ORBIT_HIT_TICKS
                        damage = R.ORBIT_DAMAGE * (1 + 0.25 * player["upgrades"].get("damage", 0))
                        self._hit_locked(game, number, damage, player["slot"], effects)

    def _hurt_locked(self, game: dict, player: dict, damage: int, effects: list) -> None:
        if player["down"] or game["tick"] < player["hurt_until"] or game["tick"] < player["dash_until"]:
            return
        player["hurt_until"] = game["tick"] + R.HURT_TICKS
        player["hp"] = max(0.0, player["hp"] - damage)
        effects.append(["h", player["slot"]])
        if player["hp"] <= 0:
            player.update(down=True, revive=0, fire=False, mx=0.0, my=0.0)
            effects.append(["x", round(player["x"]), round(player["y"]), player["slot"]])

    def _move_enemies_locked(self, game: dict, effects: list) -> None:
        standing = [player for _key, player in self._active_locked(game) if not player["down"]]
        if not standing:
            return
        for enemy in list(game["enemies"].values()):
            stats = R.ENEMIES[enemy["kind"]]
            target = min(standing, key=lambda p: (p["x"] - enemy["x"]) ** 2 + (p["y"] - enemy["y"]) ** 2)
            dx, dy = target["x"] - enemy["x"], target["y"] - enemy["y"]
            distance = math.hypot(dx, dy) or 1.0
            step = enemy["speed"] * TICK_SECONDS
            keeps = enemy["kind"] == "spitter" and distance < R.SPIT_RANGE * 0.8 and 0 < enemy["x"] < R.WIDTH and 0 < enemy["y"] < R.HEIGHT
            if not keeps:
                step = min(step, distance)
                enemy["x"] += dx / distance * step
                enemy["y"] += dy / distance * step
            if distance <= stats["radius"] + R.PLAYER_RADIUS:
                self._hurt_locked(game, target, stats["damage"], effects)
            if enemy["kind"] in ("spitter", "queen"):
                if enemy["wait"]:
                    enemy["wait"] -= 1
                    continue
                self._special_locked(game, enemy, target, distance, effects)

    def _special_locked(self, game: dict, enemy: dict, target: dict, distance: float, effects: list) -> None:
        if enemy["kind"] == "spitter":
            if distance > R.SPIT_RANGE:
                return
            enemy["wait"] = R.SPIT_EVERY
            self._orb_locked(game, enemy, math.atan2(target["y"] - enemy["y"], target["x"] - enemy["x"]))
            return
        # The queen: a ring of orbs and a few drones.
        enemy["wait"] = R.QUEEN_EVERY
        turn = self._rng.uniform(0, math.tau)
        for index in range(R.QUEEN_RING):
            self._orb_locked(game, enemy, turn + math.tau * index / R.QUEEN_RING)
        for index in range(R.QUEEN_BROOD):
            if len(game["enemies"]) < R.MAX_ALIVE:
                angle = turn + math.tau * index / R.QUEEN_BROOD
                self._add_enemy_locked(game, "drone", enemy["x"] + 50 * math.cos(angle), enemy["y"] + 50 * math.sin(angle))
        effects.append(["q", round(enemy["x"]), round(enemy["y"])])

    def _orb_locked(self, game: dict, enemy: dict, angle: float) -> None:
        game["orbs"][self._next_id(game)] = {
            "x": enemy["x"], "y": enemy["y"], "vx": R.SPIT_SPEED * math.cos(angle),
            "vy": R.SPIT_SPEED * math.sin(angle),
        }

    def _move_orbs_locked(self, game: dict, effects: list) -> None:
        for key, orb in list(game["orbs"].items()):
            orb["x"] += orb["vx"] * TICK_SECONDS
            orb["y"] += orb["vy"] * TICK_SECONDS
            if not (-20 <= orb["x"] <= R.WIDTH + 20 and -20 <= orb["y"] <= R.HEIGHT + 20):
                del game["orbs"][key]
                continue
            for _client, player in self._active_locked(game):
                if not player["down"] and math.hypot(player["x"] - orb["x"], player["y"] - orb["y"]) <= R.PLAYER_RADIUS + 5:
                    del game["orbs"][key]
                    self._hurt_locked(game, player, R.SPIT_DAMAGE, effects)
                    break

    def _care_locked(self, game: dict, effects: list) -> bool:
        """Healing and helping up; True when somebody stood up."""
        risen = False
        active = self._active_locked(game)
        for _key, player in active:
            if not player["down"]:
                regen = player["upgrades"].get("regen", 0)
                player["hp"] = min(float(R.max_hp(player["upgrades"])), player["hp"] + regen * TICK_SECONDS)
                continue
            helpers = [other for _k, other in active if not other["down"]
                       and math.hypot(other["x"] - player["x"], other["y"] - player["y"]) <= R.REVIVE_REACH]
            if not helpers:
                player["revive"] = max(0, player["revive"] - 1)
                continue
            helper = max(helpers, key=lambda other: other["upgrades"].get("medic", 0))
            medic = helper["upgrades"].get("medic", 0)
            player["revive"] += 1 + medic
            if player["revive"] >= R.REVIVE_TICKS:
                player.update(down=False, revive=0, hurt_until=game["tick"] + 2 * R.HURT_TICKS,
                              hp=R.max_hp(player["upgrades"]) * min(1.0, R.REVIVE_HP + 0.2 * medic))
                helper["revives"] += 1
                effects.append(["r", round(player["x"]), round(player["y"]), player["slot"]])
                risen = True
        return risen

    def _start_wave_locked(self, game: dict) -> None:
        # The team size of this wave; latecomers of this very moment are already in.
        game["team"] = max(1, len(self._active_locked(game)))
        game["wave"] += 1
        game["phase"] = "wave"
        game["queue"] = R.wave_queue(game["wave"], game["team"], self._rng)
        game["spawn_wait"] = 0
        for player in game["players"].values():
            player.update(choices=[], picked=False, cooldown=0)

    def _end_wave_locked(self, game: dict, effects: list) -> bool:
        if all(player["down"] for _key, player in self._active_locked(game)):
            self._finish_locked(game, "lost")
            return True
        if game["queue"] or game["enemies"]:
            return False
        game["shots"].clear()
        game["orbs"].clear()
        if game["wave"] >= R.MAX_WAVE:
            self._finish_locked(game, "won")
            return True
        game["phase"] = "pick"
        game["phase_until"] = self._clock() + PICK_SECONDS
        for player in game["players"].values():
            if player["waiting"]:
                self._step_in_locked(game, player)
                continue
            top = R.max_hp(player["upgrades"])
            # Whoever lies down gets up with half; the others heal a quarter.
            player["hp"] = top * 0.5 if player["down"] else min(float(top), player["hp"] + top * 0.25)
            player.update(down=False, revive=0, picked=False, choices=self._offer_locked(game, player))
        effects.append(["w", game["wave"]])
        return True

    # -- leaving --------------------------------------------------------------
    def _drop_locked(self, client_id: str) -> None:
        game = self._round
        if game is None or client_id not in game["players"]:
            return
        del game["players"][client_id]
        self._offline_ids.discard(client_id)
        self._playing(client_id, "")
        if not game["players"]:
            self._round = None
            return
        if game["creator_id"] == client_id:
            game["creator_id"] = next(iter(game["players"]))
        self._settle_locked(game)

    def _settle_locked(self, game: dict) -> None:
        """Somebody is gone: the others may have been waiting for them alone."""
        if game["status"] == "running" and game["phase"] == "pick" and self._all_picked_locked(game):
            self._start_wave_locked(game)

    def _offline(self, client_id: str) -> None:
        with self._lock:
            game = self._round
            if game is None or client_id not in game["players"]:
                return
            if game["status"] == "running":
                # The place stays: the player may come back with their upgrades.
                self._offline_ids.add(client_id)
                game["players"][client_id].update(mx=0.0, my=0.0, fire=False)
                self._settle_locked(game)
            else:
                self._drop_locked(client_id)
        self._changed()
