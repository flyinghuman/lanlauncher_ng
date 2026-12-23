"""Shared room lifecycle for the cooperative board games."""

import copy
from functools import partial
import secrets
import threading
import time

from src.core.party import gameflow
from src.core.party.coop_routes import Metro, Trains
from src.core.party.coop_expeditions import Island, Raft, Rocket
from src.core.party.whiteout import Whiteout

GAMES = {game.key: game for game in (Metro, Trains, Raft, Island, Rocket, Whiteout)}


class CoopRoom:
    def __init__(self, service, playing, rules):
        self.service, self.playing, self.rules = service, playing, rules
        self.lock = threading.RLock()
        self.game = None
        self.members = {}
        self.seq = 0
        actions = "state create join leave start rematch pause stop reset play"
        for action in actions.split():
            service.register_game_action(
                f"{rules.key}.{action}", partial(self.handle, action)
            )
        service.add_offline_listener(self.offline)

    def fresh(self, owner):
        self.board = self.rules()
        self.board.join(self.members)
        self.game = dict(
            gameflow.fresh(),
            id=secrets.token_hex(6),
            creator_id=owner,
            status="lobby",
            max_players=self.rules.limit,
            title=self.rules.title,
        )

    def view(self):
        if not self.game:
            return None
        return (
            {
                k: self.game[k]
                for k in ("id", "creator_id", "status", "max_players", "title")
            }
            | gameflow.view(self.game, time.monotonic())
            | {
                "seq": self.seq,
                "players": list(copy.deepcopy(self.members).values()),
                "board": copy.deepcopy(self.board.data),
            }
        )

    def send(self, event="round"):
        self.seq += 1
        if not self.service.game_bus.closed:
            self.service.game_bus.publish(
                f"{self.rules.key}.{event}", {"round": self.view()}
            )

    def remove(self, uid):
        self.playing(uid, "")
        del self.members[uid]
        self.board.release(uid)
        if not self.members:
            self.game = None
        elif self.game["creator_id"] == uid:
            self.game["creator_id"] = next(iter(self.members))

    def offline(self, uid):
        with self.lock:
            if uid in self.members:
                self.remove(uid)
                self.send()

    def finish(self):
        self.game["status"] = "finished"
        for uid in self.members:
            self.playing(uid, "")

    def handle(self, action, client, payload):
        uid = client.client_id
        with self.lock:
            game = self.game
            manager = self.service.is_manager(client)
            if action == "state":
                return dict(
                    ok=True,
                    message="ok",
                    client_id=uid,
                    can_manage=manager,
                    round=self.view(),
                )
            if action == "create":
                if game and game["status"] != "finished":
                    raise ValueError("party_action_invalid")
                self.members = {}
                self.fresh(uid)
                action = "join"
            elif not game or payload.get("round") != game["id"]:
                raise ValueError("party_game_room_gone")
            game = self.game
            running = game["status"] == "running"
            owner = manager or uid == game["creator_id"]
            if action == "join" and game["status"] != "finished":
                if uid not in self.members:
                    if len(self.members) >= self.rules.limit:
                        raise ValueError("party_action_invalid")
                    self.members[uid] = dict(client_id=uid, name=client.nickname)
                    self.board.join(self.members)
                    if running:
                        self.playing(uid, self.rules.title)
            elif action == "leave" and uid in self.members:
                self.remove(uid)
            elif (
                action == "pause"
                and running
                and (owner or uid in self.members)
                and type(payload.get("paused")) is bool
            ):
                gameflow.set_paused(
                    game, payload["paused"], time.monotonic(), client.nickname
                )
            elif action == "stop" and running and owner:
                gameflow.clear(game, stopped=True)
                self.finish()
            elif action == "reset" and owner:
                self.finish()
                self.fresh(game["creator_id"])
            elif owner and (
                (action == "start" and game["status"] == "lobby")
                or (action == "rematch" and game["status"] == "finished")
            ):
                mission = payload.get("mission", self.board.data.get("mission"))
                if self.rules is Whiteout and mission not in ("winter", "expedition"):
                    raise ValueError("party_action_invalid")
                if action == "rematch":
                    self.fresh(game["creator_id"])
                if self.rules is Whiteout:
                    self.board.data["mission"] = mission
                self.game["status"] = "running"
                for member in self.members:
                    self.playing(member, self.rules.title)
                threading.Thread(
                    target=self.loop,
                    args=(self.game,),
                    daemon=True,
                    name=self.rules.key,
                ).start()
            elif (
                action == "play"
                and running
                and uid in self.members
                and not gameflow.frozen(game, time.monotonic())
            ):
                tool = payload.get("tool")
                i = payload.get("node", -1)
                if (
                    not isinstance(tool, str)
                    or type(i) is not int
                    or not -1 <= i < len(self.board.data["nodes"])
                ):
                    raise ValueError("party_action_invalid")
                self.board.play(uid, tool, i, self.members)
                self.check()
                return {"ok": True, "message": "ok"}
            else:
                raise ValueError("party_action_invalid")
            self.send()
            return {"ok": True, "message": "ok"}

    def check(self):
        if self.board.data["result"]:
            self.finish()
            self.send()
        else:
            self.send("tick")

    def loop(self, game):
        while not self.service.game_bus.closed:
            time.sleep(1)
            with self.lock:
                if (
                    self.game is not game
                    or game["status"] != "running"
                    or self.service.game_bus.closed
                ):
                    return
                if not gameflow.frozen(game, time.monotonic()):
                    self.board.data["time"] += 1
                    self.board.step()
                    self.check()
