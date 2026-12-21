"""The jukebox plays on a chosen device (streaming mode, LLNG-520)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.core.party.hub import PartyHub


def _cid(letter: str) -> str:
    return "-".join([letter * 7] * 8)


class JukeboxPlayerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.hub = PartyHub(
            Path(self._tmp.name), device_id=lambda: _cid("A"), nickname=lambda: "Box",
            join_game=lambda *_: None, game_install_state=lambda *_: {}, route_info=lambda *_: {},
            game_title=lambda game_id: game_id, game_size=lambda _game_id: 0.0, headless=True,
        )
        self.addCleanup(self.hub.close)
        self.service = self.hub.service
        self.me = self._client("B")
        self.other = self._client("C")
        self.hub.admin_rights.bootstrap_password("secret-pass")
        self.manager = self._client("D")
        self.assertTrue(self.service.perform(self.manager, "admin.login", {"password": "secret-pass"})["ok"])

    def _client(self, letter: str):
        self.hub.registry.issue(_cid(letter))
        client = self.hub.registry.get(_cid(letter))
        self.service.stream_opened(client)
        return client

    def _state(self, client) -> dict:
        return self.service.perform(client, "jukebox.state", {})

    def test_nobody_plays_until_a_device_takes_the_job(self) -> None:
        state = self._state(self.me)
        self.assertEqual((state["player_id"], state["player_is_me"]), ("", False))
        self.assertTrue(self.service.perform(self.me, "jukebox.set_player", {"client_id": self.me.client_id})["ok"])
        state = self._state(self.me)
        self.assertTrue(state["player_is_me"])
        self.assertEqual(state["player_name"], self.me.nickname)
        self.assertFalse(self._state(self.other)["player_is_me"])

    def test_a_player_cannot_take_the_job_from_an_online_player_but_a_manager_can(self) -> None:
        self.service.perform(self.me, "jukebox.set_player", {"client_id": self.me.client_id})
        denied = self.service.perform(self.other, "jukebox.set_player", {"client_id": self.other.client_id})
        self.assertEqual(denied["message"], "party_manager_required")
        also_denied = self.service.perform(self.other, "jukebox.set_player", {"client_id": self.me.client_id})
        self.assertEqual(also_denied["message"], "party_manager_required")
        self.assertTrue(self.service.perform(self.manager, "jukebox.set_player", {"client_id": self.other.client_id})["ok"])
        self.assertTrue(self._state(self.other)["player_is_me"])

    def test_the_job_is_free_again_when_the_player_leaves(self) -> None:
        self.service.perform(self.me, "jukebox.set_player", {"client_id": self.me.client_id})
        self.service.stream_closed(self.me)
        self.assertFalse(self._state(self.other)["player_online"])
        self.assertTrue(self.service.perform(self.other, "jukebox.set_player", {"client_id": self.other.client_id})["ok"])

    def test_giving_up_and_invalid_targets(self) -> None:
        self.service.perform(self.me, "jukebox.set_player", {"client_id": self.me.client_id})
        self.assertEqual(self.service.perform(self.other, "jukebox.set_player", {"client_id": ""})["message"], "party_manager_required")
        self.assertTrue(self.service.perform(self.me, "jukebox.set_player", {"client_id": ""})["ok"])
        self.assertEqual(self._state(self.me)["player_id"], "")
        # A headless server has no speakers; an unknown or offline device cannot be chosen.
        admin_id = self.hub.admin_identity().client_id
        self.assertEqual(self.service.perform(self.manager, "jukebox.set_player", {"client_id": admin_id})["message"], "party_jukebox_player_invalid")
        self.assertEqual(self.service.perform(self.manager, "jukebox.set_player", {"client_id": _cid("Z")})["message"], "party_jukebox_player_invalid")
        self.service.stream_closed(self.other)
        self.assertEqual(self.service.perform(self.manager, "jukebox.set_player", {"client_id": self.other.client_id})["message"], "party_jukebox_player_offline")
        self.assertEqual(self.service.perform(self.me, "jukebox.set_player", {"client_id": 5})["message"], "party_action_invalid")

    def test_a_removed_device_stops_being_the_player(self) -> None:
        self.service.perform(self.me, "jukebox.set_player", {"client_id": self.me.client_id})
        self.assertTrue(self.service.perform(self.hub.admin_identity(), "identity.revoke", {"client_id": self.me.client_id})["ok"])
        self.assertEqual(self._state(self.other)["player_id"], "")


if __name__ == "__main__":
    unittest.main()


class JukeboxPlayerFrontendTests(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[2] / "src" / "frontend" / "app"

    def test_every_device_can_become_the_player(self) -> None:
        html = (self.ROOT / "index.html").read_text(encoding="utf-8")
        js = (self.ROOT / "app.js").read_text(encoding="utf-8")
        for element in ("jukebox-play-here", "jukebox-player-now", "jukebox-player-select"):
            self.assertIn(f'id="{element}"', html)
        # The device that plays follows the server's choice, not "being the server machine".
        self.assertIn("Boolean(data?.player_is_me) && !state.jukeboxLocalOff", js)
        self.assertNotIn("state.jukeboxPlayHere", js)
        self.assertIn('"jukebox.set_player"', js)
