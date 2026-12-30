"""Minigames run by the player who opens them (ADR-0005, LLNG-394), over real HTTP on loopback."""

from __future__ import annotations

import http.client
import json
import re
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from src.core.party import hosting as H
from src.core.party.arcfall import PartyArcfall
from src.core.party.events import PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.rooms import PartyGameRooms
from src.core.party.server import API_PREFIX, GAME_EVENTS_PATH, PartyLanServer
from src.core.party.service import PartyService

SERVER_ID = "-".join(["AAAAAAA"] * 8)
HOST_ID, PLAYER_ID, OTHER_ID = ("-".join([letter * 7] * 8) for letter in "BCD")
KEY = bytes(range(32))


def _no_timer(_delay, _callback) -> None:
    return None


SPECS = (H.GameSpec("arcfall", lambda view, record, playing: PartyArcfall(view, record_win=record, playing=playing,
                                                                          later=_no_timer), {"max_players": 6}),)


def _unreachable(reachable=lambda: False):
    """A relay factory whose connections to the host fail while ``reachable()`` is false.

    Since LLNG-415 a player's actions also travel on the direct stream's game socket,
    so a player cut off from the host needs its stream cut off as well, not only its requests.
    """

    def connect(address, port, timeout=None):
        if not reachable():
            raise ConnectionRefusedError("host unreachable (test)")
        return H.MaskedHTTPConnection(address, port, timeout=timeout)

    return lambda bus, renew: H._TicketRelay(bus, renew, connection_factory=connect)


def _wait(condition, seconds: float = 5.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return False


class TicketTests(unittest.TestCase):
    def test_tickets_name_the_player_and_fail_when_changed_expired_or_foreign(self) -> None:
        client = PartyClient(client_id=PLAYER_ID, nickname="Cleo")
        ticket = H.make_ticket(KEY, host=HOST_ID, client=client, manager=True, expires=1000)
        read = H.read_ticket(KEY, ticket, host=HOST_ID, now=999)
        self.assertEqual((read.client_id, read.nickname, read.admin), (PLAYER_ID, "Cleo", True))
        self.assertIsNone(H.read_ticket(KEY, ticket, host=HOST_ID, now=1000))  # expired
        self.assertIsNone(H.read_ticket(bytes(32), ticket, host=HOST_ID, now=1))  # other key
        self.assertIsNone(H.read_ticket(KEY, ticket, host=OTHER_ID, now=1))  # ticket for another host
        self.assertIsNone(H.read_ticket(None, ticket, host=HOST_ID, now=1))  # not hosting
        body, _, mac = ticket.partition(".")
        forged = H._b64(json.dumps({"h": HOST_ID, "c": OTHER_ID, "n": "x", "m": True, "x": 5000}).encode())
        self.assertIsNone(H.read_ticket(KEY, f"{forged}.{mac}", host=HOST_ID, now=1))
        self.assertIsNone(H.read_ticket(KEY, "nonsense", host=HOST_ID, now=1))
        self.assertNotEqual(H.hello_proof(KEY, "a" * 16), H.hello_proof(bytes(32), "a" * 16))


class HostingTests(unittest.TestCase):
    """A party server, one player's machine that hosts, two players."""

    def setUp(self) -> None:
        self.registry = PartyClientRegistry(None, admin_identity=self._server_identity)
        self.tokens = {client_id: self.registry.issue(client_id) for client_id in (HOST_ID, PLAYER_ID, OTHER_ID)}
        for client_id, name in ((HOST_ID, "Bea"), (PLAYER_ID, "Cleo"), (OTHER_ID, "Dan")):
            self.registry.set_nickname(client_id, name)
        self.service = PartyService(self.registry, PartyEventBus(), admin_identity=self._server_identity)
        self.records: list[tuple[str, str, str]] = []
        self.hosts = H.PartyGameHosts(self.service, record_win=lambda win, lose, game: self.records.append((win, lose, game)) or "t1")
        self.server_rooms = PartyGameRooms(
            self.service, "arcfall", lambda view: PartyArcfall(view, later=_no_timer), max_players=6, hosts=self.hosts)
        self.server = PartyLanServer(self.service, host="127.0.0.1", port=0)
        self.server.start()
        self.machines: list[H.GameHosting] = []
        self.host = self._machine(HOST_ID, "Bea")
        self.player = self._machine(PLAYER_ID, "Cleo")

    def tearDown(self) -> None:
        for machine in self.machines:
            machine.close()
        self.hosts.close()
        self.server.close()
        self.service.bus.close()
        self.service.game_bus.close()

    def _server_identity(self) -> PartyClient:
        return PartyClient(client_id=SERVER_ID, nickname="Server", admin=True)

    def _server_call(self, client_id: str):
        def call(name: str, payload: dict) -> dict:
            connection = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=5)
            try:
                connection.request("POST", f"{API_PREFIX}/actions", body=json.dumps({"type": name, "payload": payload}),
                                   headers={"Authorization": f"Bearer {self.tokens[client_id]}"})
                return json.loads(connection.getresponse().read())
            finally:
                connection.close()

        return call

    def _machine(self, client_id: str, name: str, **options) -> H.GameHosting:
        bus = PartyEventBus()
        machine = H.GameHosting(identity=lambda: PartyClient(client_id=client_id, nickname=name), specs=SPECS,
                                server_action=self._server_call(client_id), local_bus=bus, host="127.0.0.1", port=0,
                                **options)
        machine.bus = bus
        machine.set_active(True)
        self.machines.append(machine)
        return machine

    def act(self, machine: H.GameHosting, name: str, **payload) -> dict:
        """What the hub does with a window's action on a client."""
        handled = machine.handle(name, payload)
        if handled is not None:
            return handled
        result = machine._server_action(name, payload)
        machine.learn(name, payload, result)
        return result

    def listing(self, client_id: str) -> list[dict]:
        return self._server_call(client_id)("arcfall.rooms", {})["rooms"]

    def _events(self, bus: PartyEventBus, event_type: str) -> list:
        return [event for event in bus.wait(0, 0) if event.type == event_type]

    def test_a_failed_new_registration_is_tried_again_on_the_same_listener(self) -> None:
        self.act(self.host, "arcfall.create")
        listener = self.host.listener()
        working, self.host._server_action = self.host._server_action, lambda _name, _payload: {"ok": False}  # noqa: SLF001
        self.host._reregister()  # noqa: SLF001
        self.assertEqual(self.host.status()["state"], "unreachable")
        self.host._server_action = working  # noqa: SLF001
        self.host._retry_at = 0.0  # noqa: SLF001
        self.assertTrue(self.host._ensure_hosting())  # noqa: SLF001
        self.assertIs(self.host.listener(), listener)

    def test_a_room_that_is_still_being_set_up_survives_another_create(self) -> None:
        room = self.server_rooms._new_engine("half-made")  # noqa: SLF001
        room.update(variant="", host="Dan", creating=True)
        self.server_rooms._rooms["half-made"] = room  # noqa: SLF001
        self.assertTrue(self._server_call(PLAYER_ID)("arcfall.create", {})["ok"])
        self.assertIn("half-made", self.server_rooms.room_ids())

    def test_a_renamed_player_joins_with_the_new_name(self) -> None:
        room = self.act(self.host, "arcfall.create")["room"]
        self.assertTrue(_wait(lambda: any(item["room"] == room for item in self.listing(PLAYER_ID))))
        self.player.learn("arcfall.rooms", {}, {"rooms": self.listing(PLAYER_ID)})
        state = self.act(self.player, "arcfall.state", room=room)  # the player holds a ticket now
        self.registry.set_nickname(PLAYER_ID, "Neo")
        self.player._identity = lambda: PartyClient(client_id=PLAYER_ID, nickname="Neo")  # noqa: SLF001
        self.assertTrue(self.act(self.player, "arcfall.join", room=room, round=state["round"]["id"])["ok"])
        players = json.dumps(self.act(self.player, "arcfall.state", room=room)["round"]["players"])
        self.assertIn("Neo", players)
        self.assertNotIn("Cleo", players)

    def test_the_host_runs_the_game_and_players_reach_it_directly(self) -> None:
        created = self.act(self.host, "arcfall.create")
        self.assertTrue(created["ok"], created)
        room = created["room"]
        self.assertEqual(self.host.status()["state"], "hosting")
        self.assertEqual(self.server_rooms.room_ids(), [])  # nothing runs on the server
        self.assertTrue(_wait(lambda: any(item["room"] == room for item in self.listing(PLAYER_ID))))
        listed = next(item for item in self.listing(PLAYER_ID) if item["room"] == room)
        self.assertEqual((listed["runs_on"], listed["runs_on_id"], listed["remote"], listed["host"]),
                         ("Bea", HOST_ID, True, "Bea"))
        self.assertFalse(listed["mine"])
        self.assertTrue(next(item for item in self.listing(HOST_ID) if item["room"] == room)["mine"])
        # The player learns where the game runs from the list, then goes straight to the host.
        self.player.learn("arcfall.rooms", {}, {"rooms": self.listing(PLAYER_ID)})
        state = self.act(self.player, "arcfall.state", room=room)
        self.assertEqual((state["room"], state["host"]), (room, HOST_ID))
        joined = self.act(self.player, "arcfall.join", room=room, round=state["round"]["id"])
        self.assertTrue(joined["ok"], joined)
        self.assertTrue(_wait(lambda: self.player._links[HOST_ID].connected()))
        self.assertTrue(_wait(lambda: self.hosts.status()[0]["direct"] == 1))
        self.assertEqual(self.hosts.status()[0]["fallback"], 0)
        # Events come over the direct stream, tagged with room and host.
        self.act(self.host, "arcfall.add_bot", room=room, round=state["round"]["id"])
        self.assertTrue(_wait(lambda: any(len(event.data["round"]["players"]) == 3
                                          for event in self._events(self.player.bus, "arcfall.round"))))
        event = self._events(self.player.bus, "arcfall.round")[-1]
        self.assertEqual((event.data["room"], event.data["host"]), (room, HOST_ID))
        # The host's own window sees its game too, and the server's list follows.
        self.assertTrue(self._events(self.host.bus, "arcfall.round"))
        self.assertTrue(_wait(lambda: next(item for item in self.listing(OTHER_ID) if item["room"] == room)["players"] == 3))
        # Without a room the host's own state finds the game here.
        self.assertEqual(self.act(self.host, "arcfall.state")["room"], room)

    def test_a_player_who_cannot_reach_the_host_plays_through_the_server(self) -> None:
        room = self.act(self.host, "arcfall.create")["room"]
        blocked = self._machine(OTHER_ID, "Dan", post=lambda *_args: None, relay_factory=_unreachable())
        self.assertTrue(_wait(lambda: any(item["room"] == room for item in self.listing(OTHER_ID))))
        blocked.learn("arcfall.rooms", {}, {"rooms": self.listing(OTHER_ID)})
        state = self.act(blocked, "arcfall.state", room=room)
        self.assertEqual(state["room"], room)
        joined = self.act(blocked, "arcfall.join", room=room, round=state["round"]["id"])
        self.assertTrue(joined["ok"], joined)
        self.assertEqual(joined["host"], HOST_ID)
        # The server reads the host's stream and republishes it to this player only.
        self.act(self.host, "arcfall.add_bot", room=room, round=state["round"]["id"])
        self.assertTrue(_wait(lambda: any(event.type == "arcfall.round" and event.audience == frozenset({OTHER_ID})
                                          for event in self.service.game_bus.wait(0, 0))))
        self.assertEqual(self.hosts.status()[0]["fallback"], 1)
        # The stream to the host may still look open: the failed request decides, and it stays so.
        time.sleep(0.8)
        self.assertEqual((blocked.status()["direct"], blocked.status()["via_server"]), (0, 1))
        self.assertEqual(self.hosts.status()[0]["fallback"], 1)
        # A player without a direct path also gets the server's events delivered to its window.
        tap = blocked.server_tap()
        tap.publish("arcfall.round", {"room": room, "host": HOST_ID, "round": None})
        self.assertTrue(self._events(blocked.bus, "arcfall.round"))

    def test_events_for_some_players_reach_exactly_them_on_every_path(self) -> None:
        # Rowstorm sends fields and attacks to the players only (audience).
        room = self.act(self.host, "arcfall.create")["room"]
        blocked = self._machine(OTHER_ID, "Dan", post=lambda *_args: None, relay_factory=_unreachable())
        for machine, client_id in ((self.player, PLAYER_ID), (blocked, OTHER_ID)):
            self.assertTrue(_wait(lambda: any(item["room"] == room for item in self.listing(client_id))))
            machine.learn("arcfall.rooms", {}, {"rooms": self.listing(client_id)})
            state = self.act(machine, "arcfall.state", room=room)
            self.assertTrue(self.act(machine, "arcfall.join", room=room, round=state["round"]["id"])["ok"])
        self.assertTrue(_wait(lambda: self.player._links[HOST_ID].connected()))
        link = lambda: self.hosts._hosts[HOST_ID]["link"]  # noqa: E731 - the server's stream to the host
        self.assertTrue(_wait(lambda: link() is not None and link().status()["state"] == "connected"))
        channel = self.host.rooms["arcfall"]._rooms[room]["service"].game_bus
        channel.publish("arcfall.note", {"n": 1}, audience={PLAYER_ID})
        channel.publish("arcfall.note", {"n": 2}, audience={OTHER_ID, HOST_ID})
        channel.publish("arcfall.note", {"n": 3})

        def notes(bus: PartyEventBus) -> list[int]:
            return [event.data["n"] for event in self._events(bus, "arcfall.note")]

        # Direct stream: only what names the player; the host's own window likewise.
        self.assertTrue(_wait(lambda: notes(self.player.bus) == [1, 3]), notes(self.player.bus))
        self.assertEqual(notes(self.host.bus), [2, 3])
        # Through the server: republished to the fallback players the host named.
        self.assertTrue(_wait(lambda: len(self._events(self.service.game_bus, "arcfall.note")) == 2))
        republished = self._events(self.service.game_bus, "arcfall.note")
        self.assertEqual([(event.data["n"], event.audience) for event in republished],
                         [(2, frozenset({OTHER_ID})), (3, frozenset({OTHER_ID}))])
        self.assertNotIn("_to", republished[0].data)

    def test_only_the_servers_ticket_opens_a_relay_stream(self) -> None:
        client = PartyClient(client_id=PLAYER_ID, nickname="Cleo")
        registry = H.TicketRegistry(lambda: KEY, lambda: HOST_ID, clock=lambda: 10.0)
        plain = H.make_ticket(KEY, host=HOST_ID, client=client, manager=True, expires=1000)
        relay = H.make_ticket(KEY, host=HOST_ID, client=client, manager=True, expires=1000, relay=True)
        self.assertFalse(registry.is_relay_ticket(plain))
        self.assertTrue(registry.is_relay_ticket(relay))
        self.assertFalse(registry.is_relay_ticket(H.make_ticket(bytes(32), host=HOST_ID, client=client, manager=True,
                                                                expires=1000, relay=True)))
        self.assertEqual(H.read_ticket(KEY, relay, host=HOST_ID, now=10).client_id, PLAYER_ID)

    def test_the_server_falls_back_when_it_cannot_reach_the_host(self) -> None:
        # The listener answers the probe with a wrong proof: the game opens on the server.
        self.host._listen_port = 0
        original = self.host._server_factory

        def broken(service, **options):
            options["hello"] = lambda nonce: {"ok": True, "proof": "wrong"}
            return original(service, **options)

        self.host._server_factory = broken
        created = self.act(self.host, "arcfall.create")
        self.assertTrue(created["ok"], created)
        self.assertEqual(self.host.status()["state"], "unreachable")
        self.assertEqual(self.server_rooms.room_ids(), [created["room"]])
        self.assertIsNone(self.host._listener)
        self.assertFalse(self.listing(PLAYER_ID)[0].get("remote", False))

    def test_the_game_listener_serves_only_games_and_only_with_a_ticket(self) -> None:
        self.act(self.host, "arcfall.create")
        port = self.host._listener.port
        ticket = self._server_call(PLAYER_ID)("games.ticket", {"host": HOST_ID})["ticket"]

        def request(method: str, path: str, token: str = "", body: dict | None = None) -> tuple[int, dict]:
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                headers = {"Authorization": f"Bearer {token}"} if token else {}
                connection.request(method, path, body=json.dumps(body) if body else None, headers=headers)
                response = connection.getresponse()
                return response.status, json.loads(response.read() or b"{}")
            finally:
                connection.close()

        self.assertEqual(request("POST", f"{API_PREFIX}/actions", body={"type": "arcfall.state"})[0], 401)
        self.assertEqual(request("POST", f"{API_PREFIX}/actions", "x" * 40, {"type": "arcfall.state"})[0], 401)
        status, result = request("POST", f"{API_PREFIX}/actions", ticket, {"type": "arcfall.state"})
        self.assertEqual((status, result["ok"]), (200, True))
        self.assertEqual(request("POST", f"{API_PREFIX}/actions", ticket, {"type": "presence.list"})[0], 404)
        self.assertEqual(request("POST", f"{API_PREFIX}/actions", ticket, {"type": "identity.set_nickname"})[0], 404)
        self.assertEqual(request("GET", f"{API_PREFIX}/hello", ticket)[0], 404)
        self.assertEqual(request("POST", f"{API_PREFIX}/shared", ticket)[0], 404)
        status, hello = request("GET", f"{API_PREFIX}/host/hello?nonce={'n' * 16}")
        self.assertEqual(hello["proof"], H.hello_proof(self.host._key, "n" * 16))
        # A stream with a ticket opens; tickets of another host do not.
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        connection.request("GET", GAME_EVENTS_PATH, headers={"Authorization": f"Bearer {ticket}"})
        self.assertEqual(connection.getresponse().status, 200)
        connection.close()
        foreign = H.make_ticket(bytes(32), host=HOST_ID, client=PartyClient(PLAYER_ID, "Cleo"), manager=False,
                                expires=time.time() + 60)
        self.assertEqual(request("POST", f"{API_PREFIX}/actions", foreign, {"type": "arcfall.state"})[0], 401)

    def test_host_leaves_rooms_vanish_and_left_players_are_reported(self) -> None:
        room = self.act(self.host, "arcfall.create")["room"]
        self.player.learn("arcfall.rooms", {}, {"rooms": self.listing(PLAYER_ID)})
        self.assertTrue(_wait(lambda: len(self.listing(PLAYER_ID)) == 1))
        state = self.act(self.player, "arcfall.state", room=room)
        self.act(self.player, "arcfall.join", room=room, round=state["round"]["id"])
        self.assertTrue(_wait(lambda: PLAYER_ID in self.hosts._members_locked(HOST_ID)))
        # The player goes offline: the host hears it from the server.
        self.hosts._offline(PLAYER_ID)
        left = [event for event in self.service.game_bus.wait(0, 0) if event.type == H.PLAYER_LEFT_EVENT]
        self.assertEqual((left[-1].data, left[-1].audience), ({"client_id": PLAYER_ID}, frozenset({HOST_ID})))
        self.host.server_tap().publish(H.PLAYER_LEFT_EVENT, {"client_id": PLAYER_ID})
        self.assertFalse(self.host.service.is_online(PLAYER_ID))
        self.assertFalse(self._events(self.host.bus, H.PLAYER_LEFT_EVENT))  # not for the window
        # The host goes offline: its games leave the list.
        self.hosts._offline(HOST_ID)
        self.assertEqual(self.listing(PLAYER_ID), [])
        self.assertEqual(self._server_call(PLAYER_ID)("games.ticket", {"host": HOST_ID})["message"],
                         "party_game_host_gone")

    def test_a_manager_ends_a_game_whose_host_no_longer_answers(self) -> None:
        room = self.act(self.host, "arcfall.create")["room"]
        self.assertTrue(_wait(lambda: len(self.listing(PLAYER_ID)) == 1))
        summary = dict(self.listing(PLAYER_ID)[0])
        self.hosts.forward = lambda *_args: {"ok": False, "message": "party_game_host_gone"}
        self.assertTrue(self.server_rooms._end(self._server_identity(), {"room": room})["ok"])
        self.assertEqual(self.listing(PLAYER_ID), [])
        # The host reports its games again: the ended one stays away.
        again = self._server_call(HOST_ID)("games.host_rooms", {"game": "arcfall", "rooms": [summary]})
        self.assertTrue(again["ok"])
        self.assertEqual(self.listing(PLAYER_ID), [])

    def test_what_a_host_may_ask_of_the_server(self) -> None:
        host_call = self._server_call(HOST_ID)
        # Not registered: no rooms.
        self.assertEqual(host_call("games.host_rooms", {"game": "arcfall", "rooms": []})["message"], "party_game_host_gone")
        room = self.act(self.host, "arcfall.create")["room"]
        self.player.learn("arcfall.rooms", {}, {"rooms": self.listing(PLAYER_ID)})
        self.assertTrue(_wait(lambda: len(self.listing(PLAYER_ID)) == 1))
        state = self.act(self.player, "arcfall.state", room=room)
        self.act(self.player, "arcfall.join", room=room, round=state["round"]["id"])
        self.assertTrue(_wait(lambda: PLAYER_ID in self.hosts._members_locked(HOST_ID)))
        # Duels only between players of its games.
        self.assertEqual(host_call("games.host_record", {"winner": PLAYER_ID, "loser": OTHER_ID, "game": "Arcfall"})["message"],
                         "party_manager_required")
        self.assertEqual(host_call("games.host_record", {"winner": PLAYER_ID, "loser": HOST_ID, "game": "Arcfall"})["tournament"],
                         "t1")
        self.assertEqual(self.records, [(PLAYER_ID, HOST_ID, "Arcfall")])
        # Room ids of other hosts or bad lists are refused.
        other = self._server_call(OTHER_ID)
        self.assertEqual(other("games.host", {"key": "0" * 64, "port": 1, "time": time.time()})["message"],
                         "party_game_host_unreachable")
        self.assertEqual(host_call("games.host_rooms", {"game": "arcfall", "rooms": [{"room": "zz"}]})["message"],
                         "party_action_invalid")
        self.assertEqual(host_call("games.host_rooms", {"game": "nope", "rooms": []})["message"], "party_action_invalid")
        self.hosts._hosts[OTHER_ID] = {**self.hosts._hosts[HOST_ID], "id": OTHER_ID, "rooms": {}, "link": None}
        self.assertEqual(other("games.host_rooms", {"game": "arcfall", "rooms": [{"room": room}]})["message"],
                         "party_action_invalid")
        # The server itself never registers as a host.
        self.assertEqual(self.service.perform(self._server_identity(), "games.host",
                                              {"key": "0" * 64, "port": 1, "time": 1.0})["message"], "party_action_invalid")

    def test_the_direct_path_comes_back_through_a_probe_not_through_a_players_action(self) -> None:
        room = self.act(self.host, "arcfall.create")["room"]
        clock, reachable, direct_posts = [100.0], [False], []

        def post(address, port, token, name, payload, timeout):
            direct_posts.append(name)
            return H._post(address, port, token, name, payload, timeout) if reachable[0] else None

        machine = self._machine(OTHER_ID, "Dan", clock=lambda: clock[0], post=post,
                                relay_factory=_unreachable(lambda: reachable[0]),
                                probe=lambda *_args: {"ok": True} if reachable[0] else None)
        self.assertTrue(_wait(lambda: any(item["room"] == room for item in self.listing(OTHER_ID))))
        machine.learn("arcfall.rooms", {}, {"rooms": self.listing(OTHER_ID)})
        self.assertEqual(self.act(machine, "arcfall.state", room=room)["room"], room)  # direct fails, the server answers
        self.assertEqual(len(direct_posts), 1)
        link = machine._links[HOST_ID]
        # The retry is due, the host still unreachable: the probe fails, no action waits for a timeout.
        clock[0] += H.DIRECT_RETRY_SECONDS + 1
        self.act(machine, "arcfall.state", room=room)
        self.assertTrue(_wait(lambda: not link.probing and link.failed_until > clock[0]))
        self.assertEqual(len(direct_posts), 1)
        # Reachable again: the probe finds out, the next action goes direct.
        reachable[0] = True
        clock[0] += H.DIRECT_RETRY_SECONDS + 1
        self.assertTrue(_wait(lambda: link.use_direct()))
        self.assertEqual(self.act(machine, "arcfall.state", room=room)["host"], HOST_ID)
        # Over the direct stream's game socket when it is open (LLNG-415), else as a request.
        self.assertEqual(len(direct_posts), 1 if link.relay.socket_open() else 2)

    def test_a_host_without_games_closes_its_listener(self) -> None:
        clock = [100.0]
        machine = self._machine(OTHER_ID, "Dan", clock=lambda: clock[0])
        room = self.act(machine, "arcfall.create")["room"]
        state = self.act(machine, "arcfall.state", room=room)
        self.act(machine, "arcfall.leave", room=room, round=state["round"]["id"])
        self.assertTrue(_wait(lambda: machine._empty_since is not None))
        clock[0] += H.UNHOST_AFTER_SECONDS + 1
        machine._wake.set()
        self.assertTrue(_wait(lambda: machine._wake.set() or machine._listener is None))
        self.assertTrue(_wait(lambda: OTHER_ID not in {host["id"] for host in self.hosts.status()}))
        # Switching hosting off opens the next game on the server.
        machine.set_active(False)
        created = self.act(machine, "arcfall.create")
        self.assertEqual(self.server_rooms.room_ids(), [created["room"]])


if __name__ == "__main__":
    unittest.main()


class HubHostingTests(unittest.TestCase):
    """Three hubs as in a real party: the server and two clients, one of them hosts."""

    def setUp(self) -> None:
        import tempfile
        from pathlib import Path

        from src.core.party.hub import PartyHub

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)

        def hub(name: str, device: str, nickname: str):
            made = PartyHub(root / name, device_id=lambda: device, nickname=lambda: nickname, host="127.0.0.1", port=0)
            self.addCleanup(made.close)
            return made

        self.server = hub("server", SERVER_ID, "Server")
        self.server.refresh("server")
        self.host = hub("host", HOST_ID, "Bea")
        self.player = hub("player", PLAYER_ID, "Cleo")
        for client, device in ((self.host, HOST_ID), (self.player, PLAYER_ID)):
            client.refresh("client")
            self.assertTrue(client.save_access(SERVER_ID, "127.0.0.1", self.server.issue_capability(device)))
            client.refresh("client")
            self.assertTrue(_wait(lambda client=client: client.status().get("state") == "connected"))

    def act(self, hub, name: str, **payload) -> dict:
        return hub.action({"type": name, "payload": payload})

    def test_a_game_opened_on_a_client_runs_there_and_everyone_can_play(self) -> None:
        created = self.act(self.host, "arcfall.create")
        self.assertTrue(created["ok"], created)
        room = created["room"]
        self.assertEqual(self.server.arcfall.room_ids(), [])
        self.assertEqual(self.host.status()["hosting"]["state"], "hosting")
        self.assertTrue(_wait(lambda: [item["room"] for item in self.act(self.player, "arcfall.rooms")["rooms"]] == [room]))
        listed = self.act(self.player, "arcfall.rooms")["rooms"][0]
        self.assertEqual((listed["runs_on"], listed["mine"]), ("Bea", False))
        # The player joins over the direct path and sees the host's events.
        state = self.act(self.player, "arcfall.state", room=room)
        self.assertEqual(state["host"], HOST_ID)
        self.assertTrue(self.act(self.player, "arcfall.join", room=room, round=state["round"]["id"])["ok"])
        self.assertTrue(_wait(lambda: self.player.status()["hosting"]["direct"] == 1))
        self.act(self.host, "arcfall.add_bot", room=room, round=state["round"]["id"])
        bus, _client = self.player.game_stream_source()
        self.assertTrue(_wait(lambda: any(event.type == "arcfall.round" and len(event.data["round"]["players"]) == 3
                                          for event in bus.wait(0, 0))))
        # The server's own window plays through the server, which passes it on.
        admin_state = self.act(self.server, "arcfall.state", room=room)
        self.assertEqual((admin_state["room"], admin_state["host"]), (room, HOST_ID))
        self.assertEqual(len(admin_state["round"]["players"]), 3)
        # Turning hosting off ends the hosted games for the list; the next game opens on the server.
        self.act(self.host, "local.host_games", enabled=False)
        self.assertTrue(_wait(lambda: self.act(self.player, "arcfall.rooms")["rooms"] == []))
        again = self.act(self.host, "arcfall.create")
        self.assertEqual(self.server.arcfall.room_ids(), [again["room"]])
        self.assertFalse(self.host.status()["host_games"])


    def test_the_server_switches_client_debugging_on_and_gets_the_clients_lines(self) -> None:
        # LLNG-409, through real connections: switch, event, probe both ways, report, file.
        from src.core.party import trace

        self.assertTrue(self.act(self.server, "debug.set", enabled=True)["ok"])
        self.assertTrue(_wait(lambda: self.host.tracer.enabled and self.player.tracer.enabled))
        self.assertFalse(self.server.tracer.enabled, "the server itself is not a client")
        self.act(self.host, "chat.history")
        with patch.object(trace, "PROBE_SECONDS", 0.0):
            self.host.tracer._wake.set()  # noqa: SLF001 - do not wait for the next turn
            folder = Path(self.temp.name) / "server" / "party-debug"
            text = lambda: "".join(path.read_text(encoding="utf-8") for path in folder.glob("BBBBBBBB-*.log"))  # noqa: E731
            self.assertTrue(_wait(lambda: " probe_event " in text() and " probe_answer " in text(), 10), text())
            # Lines collected after a report go with the next one.
            self.host.tracer._wake.set()  # noqa: SLF001
            self.assertTrue(_wait(lambda: " action name=chat.history " in text(), 10), text())
        report = text()
        for part in (" start version=", " action name=chat.history route=server ms=", " state stream=connected ",
                     "plain_http=False"):
            self.assertIn(part, report)
        # A client that connects while it is on starts at once; switching off stops everyone.
        self.act(self.server, "debug.set", enabled=False)
        self.assertTrue(_wait(lambda: not self.host.tracer.enabled and not self.player.tracer.enabled))
        self.act(self.server, "debug.set", enabled=True)
        self.player.tracer.set_enabled(False)
        self.player._server_connected()  # noqa: SLF001 - what the relay calls after a (re)connect
        self.assertTrue(self.player.tracer.enabled)


class HostingMarkupTests(unittest.TestCase):
    def test_toggle_list_tag_and_texts(self) -> None:
        from pathlib import Path

        html = Path("src/frontend/app/index.html").read_text(encoding="utf-8")
        for element_id in ("party-host-games", "party-host-games-label", "party-host-games-row", "party-host-games-state"):
            self.assertIn(f'id="{element_id}"', html)
        app = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        self.assertIn('partyAction("local.host_games", { enabled })', app)
        rooms = Path("src/frontend/app/minigames/rooms.js").read_text(encoding="utf-8")
        self.assertIn("ui.minigame_room_remote", rooms)
        keys = set(re.findall(r'"(ui\.party_host_games[a-z_]*)"', app)) | {"ui.minigame_room_remote"}
        messages = set(re.findall(r'"(party_game_host_[a-z_]+)"', Path("src/core/party/hosting.py").read_text(encoding="utf-8")))
        self.assertEqual(messages, {"party_game_host_unreachable", "party_game_host_gone"})
        for language in ("en", "de"):
            texts = json.loads(Path(f"src/frontend/app/locales/{language}/ui.json").read_text(encoding="utf-8"))
            for key in keys:
                self.assertTrue(texts.get(key), f"{language}: {key}")
            for message in messages:
                self.assertTrue(texts.get(f"status.error_{message}"), f"{language}: {message}")
