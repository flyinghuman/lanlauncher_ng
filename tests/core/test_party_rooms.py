"""Game lists: many games of one kind at once (LLNG-392)."""

from __future__ import annotations

import random
import unittest

from src.core.party import rooms as R
from src.core.party.arcfall import PartyArcfall
from src.core.party.cards import PartyCards
from src.core.party.events import PartyEventBus
from src.core.party.glowtrail import PartyGlowtrail
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.pulseball import PartyPulseball
from src.core.party.rowstorm import PartyRowstorm
from src.core.party.service import PartyService
from src.core.party.skidfire import PartySkidfire

ADMIN_ID = "-".join(["AAAAAAA"] * 8)
CLIENTS = ["-".join([letter * 7] * 8) for letter in "BCDE"]


def _server() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


def _no_timer(_delay, _callback) -> None:
    return None


FACTORIES = {
    "rowstorm": (lambda view: PartyRowstorm(view, later=_no_timer), {}),
    "glowtrail": (lambda view: PartyGlowtrail(view, start_loop=lambda _f: None), {}),
    "pulseball": (lambda view: PartyPulseball(view, start_loop=lambda _f: None), {}),
    "skidfire": (lambda view: PartySkidfire(view, start_loop=lambda _f: None), {}),
    "arcfall": (lambda view: PartyArcfall(view, later=_no_timer, rng=random.Random(1)), {}),
    "cards": (lambda view: PartyCards(view, later=_no_timer), {"view_key": "table", "variant_key": "game",
                                                               "change_types": ("cards.changed",)}),
}


class GameRoomTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = 10.0
        registry = PartyClientRegistry(None, admin_identity=_server)
        for client_id in CLIENTS:
            registry.issue(client_id)
        self.bus = PartyEventBus()
        self.service = PartyService(registry, PartyEventBus(), admin_identity=_server, game_bus=self.bus)
        self.b, self.c, self.d, self.e = (registry.get(client_id) for client_id in CLIENTS)
        self.rooms = {
            game: R.PartyGameRooms(self.service, game, factory, max_players=8, clock=lambda: self.now, **options)
            for game, (factory, options) in FACTORIES.items()
        }

    def act(self, client, action, /, **payload) -> dict:
        return self.service.perform(client, action, payload)

    def listing(self, game: str, client=None) -> list[dict]:
        return self.act(client or self.e, f"{game}.rooms")["rooms"]

    def test_two_hosts_two_games_each_with_its_own_lobby(self) -> None:
        first = self.act(self.b, "skidfire.create")
        second = self.act(self.c, "skidfire.create")
        self.assertTrue(first["ok"] and second["ok"])
        self.assertNotEqual(first["room"], second["room"])
        rooms = {room["room"]: room for room in self.listing("skidfire")}
        self.assertEqual({room["host"] for room in rooms.values()}, {self.b.nickname, self.c.nickname})
        self.assertEqual({room["status"] for room in rooms.values()}, {"lobby"})
        # d looks at b's game and joins it.
        view = self.act(self.d, "skidfire.state", room=first["room"])
        self.assertEqual((view["room"], view["round"]["creator_id"]), (first["room"], self.b.client_id))
        self.assertTrue(self.act(self.d, "skidfire.join", room=first["room"], round=view["round"]["id"])["ok"])
        self.assertEqual(rooms[first["room"]]["players"] + 1, {r["room"]: r for r in self.listing("skidfire")}[first["room"]]["players"])
        mine = {room["room"]: room["mine"] for room in self.listing("skidfire", self.d)}
        self.assertEqual(mine, {first["room"]: True, second["room"]: False})
        # Without a room the state shows the game one plays in, else nothing.
        self.assertEqual(self.act(self.d, "skidfire.state")["room"], first["room"])
        self.assertEqual(self.act(self.e, "skidfire.state")["round"], None)
        self.assertEqual(self.act(self.e, "skidfire.start", room="nope", round="x")["message"], "party_game_room_gone")
        # Events carry their room.
        events = [event for event in self.bus.wait(0, 0) if event.type == "skidfire.round"]
        self.assertEqual({event.data["room"] for event in events}, {first["room"], second["room"]})
        self.assertTrue(any(event.type == "games.rooms" and event.data == {"game": "skidfire"} for event in self.bus.wait(0, 0)))

    def test_one_open_game_per_host_and_finished_games_are_reused(self) -> None:
        first = self.act(self.b, "arcfall.create")["room"]
        self.assertEqual(self.act(self.b, "arcfall.create")["room"], first)
        self.assertEqual(len(self.listing("arcfall")), 1)
        round_id = self.act(self.b, "arcfall.state", room=first)["round"]["id"]
        self.act(self.c, "arcfall.join", room=first, round=round_id)
        self.act(self.b, "arcfall.start", room=first, round=round_id)
        self.act(self.b, "arcfall.stop", room=first, round=round_id)
        self.assertEqual(self.listing("arcfall")[0]["status"], "finished")
        again = self.act(self.b, "arcfall.create")
        self.assertEqual((again["ok"], again["room"]), (True, first))
        self.assertEqual(self.listing("arcfall")[0]["status"], "lobby")

    def test_a_new_game_ends_the_creators_running_one(self) -> None:
        first = self.act(self.b, "arcfall.create")["room"]
        round_id = self.act(self.b, "arcfall.state", room=first)["round"]["id"]
        self.act(self.c, "arcfall.join", room=first, round=round_id)
        self.act(self.b, "arcfall.start", room=first, round=round_id)
        other = self.act(self.c, "skidfire.create")["room"]
        again = self.act(self.b, "arcfall.create")
        self.assertTrue(again["ok"])
        self.assertNotEqual(again["room"], first)
        self.assertEqual([(r["room"], r["status"]) for r in self.listing("arcfall")], [(again["room"], "lobby")])
        # Games of other players are left alone.
        self.assertEqual([r["room"] for r in self.listing("skidfire")], [other])

    def test_empty_and_long_finished_rooms_disappear(self) -> None:
        room = self.act(self.b, "pulseball.create")["room"]
        match = self.act(self.b, "pulseball.state", room=room)["round"]
        self.act(self.b, "pulseball.leave", room=room, round=match["id"])
        self.assertEqual(self.listing("pulseball"), [])
        room = self.act(self.b, "skidfire.create")["room"]
        race = self.act(self.b, "skidfire.state", room=room)["round"]["id"]
        self.act(self.b, "skidfire.add_bot", room=room, round=race)
        self.act(self.b, "skidfire.start", room=room, round=race)
        self.act(self.b, "skidfire.stop", room=room, round=race)
        self.now += R.IDLE_FINISHED_SECONDS - 1
        self.assertEqual(len(self.listing("skidfire")), 1)
        self.now += 2
        self.assertEqual(self.listing("skidfire"), [])

    def test_a_manager_ends_a_game_that_hangs(self) -> None:
        room = self.act(self.b, "arcfall.create")["room"]
        round_id = self.act(self.b, "arcfall.state", room=room)["round"]["id"]
        self.act(self.c, "arcfall.join", room=room, round=round_id)
        self.act(self.b, "arcfall.start", room=room, round=round_id)
        self.assertEqual(self.act(self.c, "arcfall.end", room=room)["message"], "party_manager_required")
        self.assertFalse(self.act(self.c, "arcfall.rooms")["can_manage"])
        self.assertTrue(self.act(_server(), "arcfall.rooms")["can_manage"])
        self.assertTrue(self.act(_server(), "arcfall.end", room=room)["ok"])
        self.assertEqual(self.listing("arcfall"), [])
        self.assertEqual(self.act(self.b, "arcfall.state")["round"], None)
        self.assertEqual(self.act(_server(), "arcfall.end", room=room)["message"], "party_game_room_gone")

    def test_giving_up_a_running_game_leaves_the_others_playing(self) -> None:
        for game in ("glowtrail", "pulseball", "skidfire", "arcfall"):
            with self.subTest(game):
                room = self.act(self.b, f"{game}.create")["room"]
                round_id = self.act(self.b, f"{game}.state", room=room)["round"]["id"]
                self.act(self.c, f"{game}.join", room=room, round=round_id)
                if game != "pulseball":  # a volleyball court has two halves only
                    self.act(self.d, f"{game}.join", room=room, round=round_id)
                self.assertTrue(self.act(self.b, f"{game}.start", room=room, round=round_id)["ok"])
                self.assertTrue(self.act(self.c, f"{game}.giveup", room=room, round=round_id)["ok"])
                view = self.act(self.b, f"{game}.state", room=room)["round"]
                self.assertNotIn(self.c.client_id, [player.get("client_id") for player in view["players"]])
                self.assertNotEqual(view["status"], "lobby")
                self.assertFalse({r["room"]: r["mine"] for r in self.listing(game, self.c)}.get(room, False))

    def test_the_number_of_rooms_is_limited(self) -> None:
        registry = self.service.registry
        hosts = ["-".join([chr(ord("F") + index) * 7] * 8) for index in range(R.MAX_ROOMS + 1)]
        for host in hosts:
            registry.issue(host)
        results = [self.act(registry.get(host), "glowtrail.create") for host in hosts]
        self.assertTrue(all(result["ok"] for result in results[:R.MAX_ROOMS]))
        self.assertEqual(results[-1]["message"], "party_game_rooms_full")

    def test_card_tables_keep_their_game(self) -> None:
        skat = self.act(self.b, "cards.create", game="skat")["room"]
        maumau = self.act(self.c, "cards.create", game="maumau")["room"]
        listing = {room["room"]: room for room in self.listing("cards")}
        self.assertEqual((listing[skat]["variant"], listing[maumau]["variant"]), ("skat", "maumau"))
        self.assertEqual(listing[skat]["title"], "Skat")
        # A room of the other game is not used for this one.
        self.assertIsNone(self.act(self.b, "cards.state", game="maumau", room=skat)["table"])
        self.assertEqual(self.act(self.b, "cards.state", game="skat")["room"], skat)

    def test_every_game_opens_a_room_with_its_host(self) -> None:
        for game in FACTORIES:
            with self.subTest(game=game):
                extra = {"game": "maumau"} if game == "cards" else {}
                result = self.act(self.b, f"{game}.create", **extra)
                self.assertTrue(result["ok"], result)
                listing = self.listing(game)
                self.assertEqual(len(listing), 1)
                self.assertEqual((listing[0]["host"], listing[0]["status"], listing[0]["players"]), (self.b.nickname, "lobby", 1))
                self.assertTrue(self.listing(game, self.b)[0]["mine"])

    def test_rowstorm_fields_and_attacks_reach_the_players_of_a_room(self) -> None:
        # Rowstorm addresses its events to the players only; the room channel passes that on.
        room = self.act(self.b, "rowstorm.create")["room"]
        game = self.act(self.b, "rowstorm.state", room=room)["round"]["id"]
        self.assertTrue(self.act(self.c, "rowstorm.join", room=room, round=game)["ok"])
        self.assertTrue(self.act(self.b, "rowstorm.start", room=room, round=game)["ok"])
        update = self.act(self.b, "rowstorm.update", room=room, round=game, field="0" * 260 + "5anz", piece="T,1,4,2",
                          inv="an", hold="I", score=5, lines=1, level=1, pieces=3)
        self.assertTrue(update["ok"], update)
        attack = self.act(self.b, "rowstorm.lines", room=room, round=game, count=2, nonce="abcdef123456")
        self.assertTrue(attack["ok"], attack)
        players = frozenset({self.b.client_id, self.c.client_id})
        for name in ("rowstorm.field", "rowstorm.lines"):
            event = next(event for event in self.bus.wait(0, 0) if event.type == name)
            self.assertEqual((event.data["room"], event.audience), (room, players))

    def test_offline_players_reach_every_room(self) -> None:
        first = self.act(self.b, "skidfire.create")["room"]
        second = self.act(self.c, "skidfire.create")["room"]
        seen = []
        for room_id in (first, second):
            engine = self.rooms["skidfire"].engine(room_id)
            original = engine._offline
            self.rooms["skidfire"]._rooms[room_id]["service"].offline[:] = [
                lambda client_id, original=original, room_id=room_id: (seen.append(room_id), original(client_id))]
        self.rooms["skidfire"]._offline(self.b.client_id)
        self.assertEqual(sorted(seen), sorted([first, second]))


class RoomCloseTests(GameRoomTests):
    def test_closing_all_rooms_ends_their_engines(self) -> None:
        room = self.act(self.b, "skidfire.create")["room"]
        engine = self.rooms["skidfire"].engine(room)
        self.assertFalse(engine._service.game_bus.closed)
        self.rooms["skidfire"].close_all()
        self.assertTrue(engine._service.game_bus.closed)  # loops and timers stop at this check
        self.assertEqual(self.listing("skidfire"), [])
        with self.assertRaises(RuntimeError):
            engine._service.game_bus.publish("skidfire.round", {})


class RoomRowClickTests(unittest.TestCase):
    def test_the_whole_row_of_an_open_game_opens_it(self) -> None:
        from pathlib import Path

        app = Path(__file__).resolve().parents[2] / "src" / "frontend"
        source = (app / "app" / "minigames" / "rooms.js").read_text(encoding="utf-8")
        # One handler on the row; the button has none of its own, otherwise a click would open the game twice.
        self.assertIn('item.addEventListener("click"', source)
        self.assertNotIn('show.addEventListener("click"', source)
        self.assertIn(".minigame-room.is-clickable", (app / "styles" / "main.css").read_text(encoding="utf-8"))
