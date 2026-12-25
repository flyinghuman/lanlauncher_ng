"""Tests for the LAN party jukebox (LLNG-351)."""

from __future__ import annotations

import unittest

from src.core.party.events import PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.jukebox import MAX_PER_CLIENT, PartyJukebox
from src.core.party.service import PartyService

ADMIN_ID = "-".join(["AAAAAAA"] * 8)
CLIENTS = ["-".join([letter * 7] * 8) for letter in "BC"]
FILES = {"f1": "Intro Theme.MP3", "f2": "notes.txt", "bad": "\u200b.mp3"}
FILES.update({name: f"{name}.mp3" for name in ("First song", "one", "two", "mine", "more", "s0", "s1", "s2", "s3", "s4")})
FILES["again"] = "S0.ogg"


def _server() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class JukeboxTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = 0.0
        registry = PartyClientRegistry(None, admin_identity=_server)
        for client_id in CLIENTS:
            registry.issue(client_id)
        self.service = PartyService(registry, PartyEventBus(), admin_identity=_server)
        PartyJukebox(self.service, shared_name=FILES.get, clock=self.tick)
        self.b, self.c = (registry.get(client_id) for client_id in CLIENTS)

    def tick(self) -> float:
        self.now += 1
        return self.now

    def act(self, client, action, /, **payload) -> dict:
        return self.service.perform(client, action, payload)

    def state(self, client=None) -> dict:
        return self.act(client or _server(), "jukebox.state")

    def test_votes_decide_the_order(self) -> None:
        self.assertTrue(self.act(self.b, "jukebox.add", file_id="First song")["ok"])
        self.assertTrue(self.act(self.c, "jukebox.add", file_id="f1")["ok"])
        self.assertEqual([s["title"] for s in self.state()["queue"]], ["First song", "Intro Theme"])
        second = self.state()["queue"][1]["id"]
        self.act(self.b, "jukebox.vote", id=second)
        self.assertEqual(self.state(self.b)["queue"][0], {
            "id": second, "title": "Intro Theme", "file_id": "f1", "requester": self.c.nickname, "random": False,
            "votes": 2, "voted": True, "mine": False,
        })
        self.act(self.b, "jukebox.vote", id=second)  # a second click takes the vote back
        self.assertEqual(self.state()["queue"][0]["title"], "First song")

    def test_requests_are_checked(self) -> None:
        for payload, message in (
            ({"file_id": "missing"}, "party_jukebox_file_unknown"),
            ({"file_id": "f2"}, "party_jukebox_not_audio"),
            ({"title": "Only a name"}, "party_jukebox_file_required"),
            ({}, "party_jukebox_file_required"),
        ):
            self.assertEqual(self.act(self.b, "jukebox.add", **payload)["message"], message)
        for number in range(MAX_PER_CLIENT):
            self.assertTrue(self.act(self.b, "jukebox.add", file_id=f"s{number}")["ok"])
        self.assertEqual(self.act(self.b, "jukebox.add", file_id="more")["message"], "party_jukebox_limit_reached")
        self.assertEqual(self.act(self.c, "jukebox.add", file_id="again")["message"], "party_jukebox_duplicate")

    def test_only_managers_control_playback_and_a_repeated_end_does_not_skip(self) -> None:
        self.act(self.b, "jukebox.add", file_id="one")
        self.act(self.b, "jukebox.add", file_id="two")
        for action, payload in (("next", {}), ("pause", {"paused": True}), ("volume", {"volume": 5})):
            self.assertEqual(self.act(self.b, f"jukebox.{action}", **payload)["message"], "party_manager_required")
        self.act(_server(), "jukebox.next", after="")
        playing = self.state()["current"]
        self.assertEqual(playing["title"], "one")
        self.act(_server(), "jukebox.next", after=playing["id"])
        self.act(_server(), "jukebox.next", after=playing["id"])
        self.assertEqual((self.state()["current"]["title"], self.state()["history"]), ("two", ["one"]))
        self.act(_server(), "jukebox.next")
        self.assertIsNone(self.state()["current"])

    def test_own_requests_can_be_withdrawn(self) -> None:
        self.act(self.b, "jukebox.add", file_id="mine")
        song = self.state()["queue"][0]["id"]
        self.assertEqual(self.act(self.c, "jukebox.remove", id=song)["message"], "party_manager_required")
        self.assertTrue(self.act(self.b, "jukebox.remove", id=song)["ok"])
        self.assertEqual(self.state()["queue"], [])


if __name__ == "__main__":
    unittest.main()


class RandomModeTests(unittest.TestCase):
    """Endless random playback while nothing is requested (LLNG-614)."""

    def setUp(self) -> None:
        self.files = [("a", "One.mp3"), ("b", "Two.ogg"), ("n", "notes.txt")]
        self.service = PartyService(PartyClientRegistry(None, admin_identity=_server), PartyEventBus(), admin_identity=_server)

        def names():
            return list(self.files)

        self.jukebox = PartyJukebox(self.service, shared_name=lambda key: dict(self.files).get(key), shared_files=names)

    def act(self, action, **payload) -> dict:
        return self.service.perform(_server(), action, payload)

    def state(self) -> dict:
        return self.act("jukebox.state")

    def test_random_songs_follow_each_other_and_requests_go_first(self) -> None:
        self.act("jukebox.next", after="")
        self.assertIsNone(self.state()["current"])
        self.act("jukebox.random", enabled=True)
        self.assertTrue(self.state()["random_ready"])
        played = []
        for _ in range(4):
            current = self.state()["current"]
            self.act("jukebox.next", after=current["id"] if current else "")
            played.append(self.state()["current"]["file_id"])
        self.assertEqual({"a", "b"}, set(played))
        self.assertTrue(all(one != two for one, two in zip(played, played[1:])), played)
        current = self.state()["current"]
        self.assertTrue(current["random"])
        self.assertTrue(self.act("jukebox.add", file_id=current["file_id"])["ok"])
        self.act("jukebox.next", after=current["id"])
        self.assertFalse(self.state()["current"]["random"])

    def test_nothing_to_play_is_not_ready(self) -> None:
        self.files = [("n", "notes.txt")]
        self.act("jukebox.random", enabled=True)
        self.act("jukebox.next", after="")
        self.assertEqual((None, False), (self.state()["current"], self.state()["random_ready"]))


class PlayingDeviceTests(unittest.TestCase):
    """The chosen device need not be a manager (LLNG-614)."""

    setUp, tick, act, state = JukeboxTests.setUp, JukeboxTests.tick, JukeboxTests.act, JukeboxTests.state

    def test_the_playing_device_moves_on_but_cannot_skip(self) -> None:
        self.assertTrue(self.act(self.b, "jukebox.add", file_id="one")["ok"])
        self.assertTrue(self.act(self.b, "jukebox.add", file_id="two")["ok"])
        self.service.is_online = lambda _client_id: True
        self.assertTrue(self.act(self.b, "jukebox.set_player", client_id=self.b.client_id)["ok"])
        self.assertTrue(self.act(self.b, "jukebox.next", after="")["ok"])
        first = self.state()["current"]
        self.assertFalse(self.act(self.b, "jukebox.next")["ok"])
        self.assertFalse(self.act(self.c, "jukebox.next", after=first["id"])["ok"])
        self.assertTrue(self.act(self.b, "jukebox.next", after=first["id"])["ok"])
        self.assertEqual("two", self.state()["current"]["title"])
