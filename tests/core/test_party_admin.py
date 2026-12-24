"""Tests for the global LAN party admin password (LLNG-368)."""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path

from src.core.party.admin import LOGIN_LOCKOUT_SECONDS, PartyAdmin
from src.core.party.chat import PartyChat
from src.core.party.events import PartyEventBus
from src.core.party.files import PartyFiles
from src.core.party.food import PartyFood
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.service import PartyService
from src.core.party.tally import PartyTally
from src.core.party.vote import PartyVote

ADMIN_ID = "AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA"
CLIENT_A = "BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB"
CLIENT_B = "CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC"
PASSWORD = "geheim123"


def _server() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class PartyAdminTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state_dir = Path(temp.name)
        self.registry = PartyClientRegistry(None, admin_identity=_server)
        for client_id in (CLIENT_A, CLIENT_B):
            self.registry.issue(client_id)
        self.bus = PartyEventBus()
        self.service = PartyService(self.registry, self.bus, admin_identity=_server)
        self.now = [1000.0]
        self.admin = PartyAdmin(self.service, self.state_dir, clock=lambda: self.now[0])
        self.chat = PartyChat(self.service, None)
        self.vote = PartyVote(self.service)
        self.addCleanup(self.vote.close)
        self.food = PartyFood(self.service, self.state_dir)
        self.tally = PartyTally(self.service, self.food, self.state_dir)
        self.files = PartyFiles(self.service, self.state_dir)
        self.a = self.registry.get(CLIENT_A)
        self.b = self.registry.get(CLIENT_B)

    def act(self, client, name, payload=None) -> dict:
        return self.service.perform(client, name, payload or {})

    def set_password(self, password: str = PASSWORD) -> dict:
        return self.act(_server(), "admin.set_password", {"password": password})

    def login(self, client, password: str = PASSWORD) -> dict:
        return self.act(client, "admin.login", {"password": password})

    def test_there_is_no_default_password(self) -> None:
        self.assertEqual(self.act(self.a, "admin.state")["password_set"], False)
        for guess in ("", "lanfood", "admin"):
            self.assertEqual(self.login(self.a, guess)["message"], "party_admin_password_unset")
        self.assertFalse(self.service.is_manager(self.a))

    def test_new_client_ids_do_not_give_new_password_guesses_forever(self) -> None:
        self.set_password()
        messages = []
        for number in range(40):
            client = PartyClient(client_id=f"guesser-{number}", nickname=f"g{number}")
            messages.append(self.login(client, "wrong-guess")["message"])
        self.assertEqual(messages[-1], "party_admin_login_locked")
        self.assertEqual(self.login(self.a)["message"], "party_admin_login_locked")
        self.now[0] += LOGIN_LOCKOUT_SECONDS
        self.assertTrue(self.login(self.a)["ok"])

    def test_only_the_server_sets_the_password_and_it_is_stored_hashed(self) -> None:
        self.set_password()
        self.assertEqual(
            self.act(self.a, "admin.set_password", {"password": "other123"})["message"], "party_admin_required"
        )
        self.login(self.a)
        # Admin rights do not include changing the password either.
        self.assertEqual(
            self.act(self.a, "admin.set_password", {"password": "other123"})["message"], "party_admin_required"
        )
        for bad in ("short", " padded123 ", "x" * 65, 123456):
            self.assertEqual(self.set_password(bad)["message"], "party_admin_password_invalid")
        self.assertNotIn(PASSWORD, (self.state_dir / "party-admin.json").read_text(encoding="utf-8"))

    def test_wrong_passwords_lock_one_client_for_a_while(self) -> None:
        self.set_password()
        for _ in range(5):
            self.assertEqual(self.login(self.a, "nope")["message"], "party_admin_password_wrong")
        self.assertEqual(self.login(self.a)["message"], "party_admin_login_locked")
        self.assertTrue(self.login(self.b)["is_manager"])
        self.now[0] += LOGIN_LOCKOUT_SECONDS
        self.assertTrue(self.login(self.a)["is_manager"])

    def test_login_grants_chat_vote_food_tally_and_file_management(self) -> None:
        self.set_password()
        message = self.act(self.b, "chat.send", {"text": "spam"})["chat_message"]
        file_id = self.files.receive(self.b, "b.txt", 1, io.BytesIO(b"b"))["id"]
        options = [{"game_id": "a", "title": "A"}, {"game_id": "b", "title": "B"}]
        self.assertTrue(self.act(self.b, "vote.start", {"options": options, "duration_seconds": 60})["ok"])
        self.assertEqual(self.act(self.a, "chat.delete", {"message_id": message["id"]})["message"], "party_manager_required")
        self.assertEqual(self.act(self.a, "files.delete", {"ids": [file_id]})["message"], "party_files_delete_forbidden")

        self.assertTrue(self.login(self.a)["is_manager"])

        self.assertTrue(self.act(self.a, "chat.delete", {"message_id": message["id"]})["ok"])
        self.assertTrue(self.act(self.a, "chat.mute", {"client_id": CLIENT_B, "muted": True})["ok"])
        self.assertTrue(self.act(self.a, "announcement.send", {"text": "Pizza"})["ok"])
        poll_id = self.act(self.a, "vote.state")["poll"]["id"]
        self.assertTrue(self.act(self.a, "vote.cancel", {"poll_id": poll_id})["ok"])
        self.assertTrue(self.act(self.a, "food.state")["food"]["is_food_admin"])
        self.assertTrue(self.act(self.a, "food.open")["ok"])
        self.assertTrue(self.act(self.a, "tally.state")["tally"]["is_admin"])
        self.assertEqual(self.act(self.a, "files.delete", {"ids": [file_id]})["deleted"], 1)
        [lobby] = [item for item in self.service.online_clients() if item["client_id"] == CLIENT_A]
        self.assertTrue(lobby["manager"])

    def test_server_only_functions_stay_closed_to_admin_logins(self) -> None:
        self.set_password()
        self.login(self.a)
        for name in ("food.set_password", "identity.revoke", "admin.set_password"):
            self.assertEqual(self.act(self.a, name, {})["message"], "party_admin_required", name)
        self.assertNotIn("storage_dir", self.act(self.a, "files.state")["files"])

    def test_admin_logins_change_limits_but_not_the_storage_folder(self) -> None:
        limits = {"quota_bytes": 5 * 1024**3, "max_file_bytes": 1024**3}
        self.assertEqual(self.act(self.a, "files.set_settings", limits)["message"], "party_manager_required")
        folder = str(self.state_dir / "elsewhere")
        self.act(_server(), "files.set_settings", {**limits, "storage_dir": folder})
        self.set_password()
        self.login(self.a)
        changed = {"quota_bytes": 7 * 1024**3, "max_file_bytes": 2 * 1024**3}
        result = self.act(self.a, "files.set_settings", changed)["files"]
        self.assertEqual((result["quota_bytes"], result["max_file_bytes"]), (7 * 1024**3, 2 * 1024**3))
        self.assertEqual(self.act(_server(), "files.state")["files"]["storage_dir"], folder)
        for storage_dir in ("", str(self.state_dir / "mine")):
            refused = self.act(self.a, "files.set_settings", {**changed, "storage_dir": storage_dir})
            self.assertEqual(refused["message"], "party_admin_required")

    def test_blocked_devices_lose_access_until_unblocked(self) -> None:
        token = self.registry.issue(CLIENT_B)
        block = {"client_id": CLIENT_B, "blocked": True}
        self.assertEqual(self.act(self.a, "identity.block", block)["message"], "party_manager_required")
        self.assertEqual(self.act(self.a, "identity.devices")["message"], "party_manager_required")
        self.set_password()
        self.login(self.a)
        self.assertTrue(self.act(self.a, "identity.block", block)["ok"])
        self.assertIsNone(self.registry.authenticate(token))
        self.assertIsNone(self.registry.get(CLIENT_B))
        # Pairing again must not lift the block.
        self.assertIsNone(self.registry.authenticate(self.registry.issue(CLIENT_B)))
        self.assertNotIn(CLIENT_B, [item["client_id"] for item in self.service.online_clients()])
        devices = {item["client_id"]: item["blocked"] for item in self.act(self.a, "identity.devices")["devices"]}
        self.assertEqual(devices, {CLIENT_A: False, CLIENT_B: True})
        self.assertTrue(self.act(self.a, "identity.block", {**block, "blocked": False})["ok"])
        self.assertEqual(self.registry.authenticate(token).client_id, CLIENT_B)

    def test_blocking_persists_and_ends_admin_rights(self) -> None:
        registry = PartyClientRegistry(self.state_dir / "clients.json", admin_identity=_server)
        token = registry.issue(CLIENT_A)
        registry.set_blocked(CLIENT_A, True)
        self.assertIsNone(
            PartyClientRegistry(self.state_dir / "clients.json", admin_identity=_server).authenticate(token)
        )
        self.set_password()
        self.login(self.b)
        self.act(_server(), "identity.block", {"client_id": CLIENT_B, "blocked": True})
        self.assertFalse(self.admin.has_rights(CLIENT_B))

    def test_admin_logins_cannot_block_the_server_themselves_or_each_other(self) -> None:
        self.set_password()
        self.login(self.a)
        self.login(self.b)
        for client_id, key in (
            (CLIENT_A, "party_block_self"),
            (ADMIN_ID, "party_client_invalid"),
            (CLIENT_B, "party_admin_required"),
        ):
            result = self.act(self.a, "identity.block", {"client_id": client_id, "blocked": True})
            self.assertEqual(result["message"], key, client_id[:7])
        self.assertTrue(self.act(_server(), "identity.block", {"client_id": CLIENT_B, "blocked": True})["ok"])

    def test_admin_logins_cannot_mute_each_other(self) -> None:
        self.set_password()
        self.login(self.a)
        self.login(self.b)
        mute = {"client_id": CLIENT_B, "muted": True}
        self.assertEqual(self.act(self.a, "chat.mute", mute)["message"], "party_admin_required")
        self.assertTrue(self.act(_server(), "chat.mute", mute)["ok"])

    def test_rights_persist_until_logout_password_change_or_revocation(self) -> None:
        self.set_password()
        self.login(self.a)
        reloaded = PartyAdmin(PartyService(self.registry, PartyEventBus(), admin_identity=_server), self.state_dir)
        self.assertTrue(reloaded.has_rights(CLIENT_A))
        self.assertFalse(self.act(self.a, "admin.logout")["is_manager"])
        self.login(self.a)
        self.set_password("neues-passwort")
        self.assertFalse(self.service.is_manager(self.a))
        self.login(self.a, "neues-passwort")
        self.act(_server(), "identity.revoke", {"client_id": CLIENT_A})
        self.assertFalse(self.admin.has_rights(CLIENT_A))
        self.set_password("")
        self.assertEqual(self.login(self.b)["message"], "party_admin_password_unset")
        self.assertIn("admin.changed", [event.type for event in self.bus.wait(0, 0)])


if __name__ == "__main__":
    unittest.main()
