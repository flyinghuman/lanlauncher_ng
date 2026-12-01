"""Tests for the LAN party game vote and ready check (LLNG-345)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from src.core.party.events import PartyEventBus
from src.core.party.hub import PartyHub
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.service import PartyService
from src.core.party.vote import PartyVote

ADMIN_ID = "AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA"
CLIENT_A = "BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB"
CLIENT_B = "CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC"
OPTIONS = [{"game_id": "openttd", "title": "OpenTTD"}, {"game_id": "teeworlds", "title": "Teeworlds"}]


def _admin() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class FakeTimer:
    def __init__(self, delay, callback):
        self.delay, self.callback, self.cancelled, self.started = delay, callback, False, False

    def start(self):
        self.started = True

    def cancel(self):
        self.cancelled = True

    def fire(self):
        if not self.cancelled:
            self.callback()


class PartyVoteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = PartyClientRegistry(None, admin_identity=_admin)
        for client_id in (CLIENT_A, CLIENT_B):
            self.registry.issue(client_id)
        self.bus = PartyEventBus()
        self.service = PartyService(self.registry, self.bus, admin_identity=_admin)
        self.timers: list[FakeTimer] = []

        def timer_factory(delay, callback):
            timer = FakeTimer(delay, callback)
            self.timers.append(timer)
            return timer

        self.vote = PartyVote(self.service, clock=lambda: 1000.0, timer_factory=timer_factory)
        self.a = self.registry.get(CLIENT_A)
        self.b = self.registry.get(CLIENT_B)
        for client in (self.a, self.b):
            self.service.stream_opened(client)

    def _types(self) -> list[str]:
        return [event.type for event in self.bus.wait(0, 0) if event.type.startswith(("vote.", "ready."))]

    def _start(self, client=None, **extra) -> dict:
        return self.service.perform(client or self.a, "vote.start", {"options": OPTIONS, **extra})

    def test_any_participant_starts_a_vote_and_options_are_validated(self) -> None:
        for options in ([], OPTIONS[:1], [OPTIONS[0], dict(OPTIONS[0])], [{"game_id": "../x"}] * 2, "x"):
            with self.subTest(options=options):
                result = self.service.perform(self.a, "vote.start", {"options": options})
                self.assertFalse(result["ok"])
        self.assertEqual(self._start(duration_seconds=10)["message"], "party_action_invalid")
        result = self._start(duration_seconds=60)
        self.assertTrue(result["ok"])
        self.assertEqual(result["poll"]["closes_at"], 1060000)
        self.assertEqual(self.timers[-1].delay, 60)
        self.assertEqual(self._start(self.b)["message"], "party_vote_active")

    def test_votes_can_change_and_close_picks_the_winner(self) -> None:
        poll_id = self._start()["poll"]["id"]
        def cast(client, game):
            return self.service.perform(client, "vote.cast", {"poll_id": poll_id, "game_id": game})
        self.assertTrue(cast(self.a, "openttd")["ok"])
        self.assertTrue(cast(self.b, "openttd")["ok"])
        poll = cast(self.b, "teeworlds")["poll"]
        self.assertEqual([option["votes"] for option in poll["options"]], [1, 1])
        self.assertEqual(cast(self.a, "quake")["message"], "party_action_invalid")
        self.assertEqual(
            self.service.perform(self.a, "vote.cast", {"poll_id": "nope", "game_id": "openttd"})["message"],
            "party_vote_not_open",
        )
        # Only the creator or the server may close; ties go to the first option.
        self.assertEqual(self.service.perform(self.b, "vote.close", {"poll_id": poll_id})["message"], "party_vote_not_allowed")
        closed = self.service.perform(self.a, "vote.close", {"poll_id": poll_id})["poll"]
        self.assertEqual((closed["status"], closed["winner"]["game_id"]), ("closed", "openttd"))
        self.assertTrue(self.timers[0].cancelled)
        self.assertEqual(cast(self.a, "teeworlds")["message"], "party_vote_not_open")
        self.assertEqual(self._types(), ["vote.started", "vote.updated", "vote.updated", "vote.updated", "vote.closed"])
        # A new vote may start once the previous one is closed.
        self.assertTrue(self._start(self.b)["ok"])

    def test_timer_closes_the_vote_and_admin_can_cancel(self) -> None:
        poll_id = self._start()["poll"]["id"]
        self.timers[0].fire()
        state = self.service.perform(self.b, "vote.state", {})
        self.assertEqual((state["poll"]["status"], state["poll"]["winner"]), ("closed", None))
        poll_id = self._start(self.b)["poll"]["id"]
        self.assertTrue(self.service.perform(_admin(), "vote.cancel", {"poll_id": poll_id})["ok"])
        self.assertEqual(self.service.perform(self.b, "vote.state", {})["poll"]["status"], "cancelled")
        self.assertIn("vote.cancelled", self._types())

    def test_ready_check_completes_when_everyone_online_is_ready(self) -> None:
        result = self.service.perform(self.b, "ready.start", {"game_id": "openttd", "title": "OpenTTD"})
        check = result["ready"]
        self.assertEqual({item["client_id"] for item in check["participants"]}, {ADMIN_ID, CLIENT_A, CLIENT_B})
        self.assertEqual(self.service.perform(self.a, "ready.start", OPTIONS[1])["message"], "party_ready_active")
        def respond(client, **payload):
            return self.service.perform(client, "ready.respond", {"check_id": check["id"], **payload})
        self.assertEqual(respond(self.a, ready="yes")["message"], "party_action_invalid")
        self.assertEqual(respond(self.a, install="maybe")["message"], "party_action_invalid")
        status = respond(self.a, ready=None, install="update")["ready"]
        self.assertEqual(next(p for p in status["participants"] if p["client_id"] == CLIENT_A)["install"], "update")
        respond(self.a, ready=True, install="installed")
        respond(_admin(), ready=True, install="installed")
        self.assertEqual(self.service.perform(self.b, "vote.state", {})["ready"]["status"], "open")
        # The last open participant leaving completes the check for the others.
        self.service.stream_closed(self.b)
        state = self.service.perform(self.a, "vote.state", {})["ready"]
        self.assertEqual(state["status"], "complete")
        self.assertEqual(self._types()[-1], "ready.finished")
        self.assertEqual(respond(self.a, ready=True)["message"], "party_ready_not_open")

    def test_ready_check_expires_and_unknown_clients_are_refused(self) -> None:
        check = self.service.perform(self.a, "ready.start", OPTIONS[0])["ready"]
        self.registry.issue("DDDDDDD-DDDDDDD-DDDDDDD-DDDDDDD-DDDDDDD-DDDDDDD-DDDDDDD-DDDDDDD")
        late = self.registry.get("DDDDDDD-DDDDDDD-DDDDDDD-DDDDDDD-DDDDDDD-DDDDDDD-DDDDDDD-DDDDDDD")
        self.assertEqual(
            self.service.perform(late, "ready.respond", {"check_id": check["id"], "ready": True})["message"],
            "party_ready_not_participant",
        )
        self.assertEqual(self.service.perform(self.b, "ready.cancel", {"check_id": check["id"]})["message"], "party_vote_not_allowed")
        self.timers[-1].fire()
        self.assertEqual(self.service.perform(self.a, "vote.state", {})["ready"]["status"], "expired")
        check = self.service.perform(self.a, "ready.start", OPTIONS[0])["ready"]
        self.assertTrue(self.service.perform(_admin(), "ready.cancel", {"check_id": check["id"]})["ok"])


class HubReadyRespondTests(unittest.TestCase):
    def test_local_ready_respond_adds_install_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hub = PartyHub(
                Path(tmp), device_id=lambda: ADMIN_ID, nickname=lambda: "Host", host="127.0.0.1", port=0,
                game_install_state=lambda game_id: "update" if game_id == "openttd" else "missing",
            )
            self.addCleanup(hub.close)
            hub.refresh("server")
            check = hub.action({"type": "ready.start", "payload": OPTIONS[0]})["ready"]
            result = hub.action(
                {"type": "local.ready_respond", "payload": {"check_id": check["id"], "game_id": "openttd", "ready": True}}
            )
            self.assertEqual(result["ready"]["status"], "complete")
            self.assertEqual(result["ready"]["participants"][0]["install"], "update")
            self.assertEqual(
                hub.action({"type": "local.ready_respond", "payload": {"game_id": 3}})["message"], "party_action_invalid"
            )

            hub.refresh("client")
            hub.relay.post_action = Mock(return_value={"ok": True})
            hub.action({"type": "local.ready_respond", "payload": {"check_id": "c", "game_id": "x", "ready": None}})
            hub.relay.post_action.assert_called_with("ready.respond", {"check_id": "c", "ready": None, "install": "missing"})


class AppInstallStateTests(unittest.TestCase):
    def test_install_state_mapping(self) -> None:
        from src.core.config.loader import AppConfig
        from src.core.service.app import Application

        with tempfile.TemporaryDirectory() as tmp:
            app = Application(AppConfig(bind_port=0, db_path=str(Path(tmp) / "state.db")))
            self.addCleanup(app._server.server_close)
            self.addCleanup(app._party.close)
            games = {
                "a": {"install_state": "installed", "needs_update": False},
                "b": {"install_state": "installed", "needs_update": True},
                "c": {"install_state": "missing", "needs_update": False},
            }
            app._state.repository = Mock()
            app._state.repository.get_game.side_effect = lambda game_id, locale="en": games.get(game_id)
            self.assertEqual(
                [app._party_game_install_state(game_id) for game_id in ("a", "b", "c", "zzz")],
                ["installed", "update", "missing", "missing"],
            )
            app._state.repository = None
            self.assertEqual(app._party_game_install_state("a"), "unknown")


if __name__ == "__main__":
    unittest.main()
