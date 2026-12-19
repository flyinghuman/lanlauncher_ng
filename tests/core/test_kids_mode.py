import json
import tempfile
import unittest
from pathlib import Path

from src.core.party.admin import PartyAdmin
from src.core.party.events import PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.kids import PartyKids
from src.core.party.kids_mode import FILE_NAME, KidsMode, clean_game_ids
from src.core.party.service import PartyService


def _device(letter: str) -> str:
    return "-".join([letter * 7] * 8)


SERVER = _device("S")
ADULT = _device("A")
CHILD = _device("C")


class KidsModeFileTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.mode = KidsMode(self.folder)

    def test_off_without_file_and_on_from_the_server(self) -> None:
        self.assertIsNone(self.mode.allowed())
        self.assertTrue(self.mode.apply(SERVER, True, ["0ad", "Teeworlds"]))
        self.assertFalse(self.mode.apply(SERVER, True, ["teeworlds", "0AD"]))
        self.assertTrue(self.mode.allows("0AD"))
        self.assertFalse(self.mode.allows("quake"))
        saved = json.loads((self.folder / FILE_NAME).read_text(encoding="utf-8"))
        self.assertEqual(saved["allowed_games"], ["0ad", "teeworlds"])
        # A restart without any server keeps it.
        self.assertEqual(KidsMode(self.folder).status(), {"active": True, "games": ["0ad", "teeworlds"]})

    def test_only_the_same_server_changes_or_ends_it(self) -> None:
        self.mode.apply(SERVER, True, ["0ad"])
        self.assertFalse(self.mode.apply(ADULT, False, []))
        self.assertFalse(self.mode.apply(ADULT, True, ["quake"]))
        self.assertFalse(self.mode.allows("quake"))
        self.assertTrue(self.mode.apply(SERVER, False, None))
        self.assertIsNone(self.mode.allowed())

    def test_deleting_the_file_ends_it(self) -> None:
        self.mode.apply(SERVER, True, [])
        self.assertFalse(self.mode.allows("0ad"))
        (self.folder / FILE_NAME).unlink()
        self.assertTrue(self.mode.allows("0ad"))

    def test_damaged_file_restricts_everything(self) -> None:
        (self.folder / FILE_NAME).write_text("{broken", encoding="utf-8")
        self.assertEqual(self.mode.status(), {"active": True, "games": []})
        self.assertFalse(self.mode.apply(SERVER, False, None))

    def test_game_id_lists_are_validated(self) -> None:
        self.assertIsNone(clean_game_ids("0ad"))
        self.assertIsNone(clean_game_ids([1]))
        self.assertIsNone(clean_game_ids([""]))


class PartyKidsTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.server = PartyClient(SERVER, "Server", admin=True)
        self.registry = PartyClientRegistry(None, admin_identity=lambda: self.server)
        for client_id in (ADULT, CHILD):
            self.registry.issue(client_id)
        self.service = PartyService(self.registry, PartyEventBus(), admin_identity=lambda: self.server)
        self.rights = PartyAdmin(self.service, self.folder)
        self.kids = self._kids()
        self.adult = self.registry.get(ADULT)
        self.child = self.registry.get(CHILD)

    def _kids(self) -> PartyKids:
        kids = PartyKids(self.service, self.folder)
        self.rights.is_child = kids.is_child
        kids.add_child_listener(self.rights.forget)
        return kids

    def _do(self, client, name, payload=None) -> dict:
        return self.service.perform(client, name, payload or {})

    def _login(self, client) -> dict:
        return self._do(client, "admin.login", {"password": "secret-pw"})

    def test_admin_login_may_set_children_and_games(self) -> None:
        self.assertEqual(self._do(self.adult, "kids.set_games", {"games": []})["message"], "party_manager_required")
        self._do(self.server, "admin.set_password", {"password": "secret-pw"})
        self._login(self.adult)
        self.assertTrue(self._do(self.adult, "kids.set_games", {"games": ["0AD"]})["ok"])
        self.assertTrue(self._do(self.adult, "kids.set_child", {"client_id": CHILD, "child": True})["ok"])
        self.assertEqual(
            self._do(self.child, "kids.state"), {"ok": True, "message": "ok", "is_child": True, "games": ["0ad"]}
        )
        # Stored on the server.
        saved = json.loads((self.folder / "party-kids.json").read_text(encoding="utf-8"))
        self.assertEqual(saved, {"children": [CHILD], "games": ["0ad"]})

    def test_a_child_has_and_gets_no_admin_rights(self) -> None:
        self._do(self.server, "admin.set_password", {"password": "secret-pw"})
        self._login(self.child)
        self._do(self.server, "kids.set_child", {"client_id": CHILD, "child": True})
        self.assertFalse(self.service.is_manager(self.child))
        self.assertEqual(self._login(self.child)["message"], "party_admin_child")
        self.assertEqual(self._do(self.child, "kids.set_child", {"client_id": CHILD, "child": False})["message"],
                         "party_manager_required")

    def test_server_and_own_device_cannot_be_children(self) -> None:
        self._do(self.server, "admin.set_password", {"password": "secret-pw"})
        self._login(self.adult)
        for actor, target in ((self.adult, SERVER), (self.adult, ADULT), (self.server, SERVER)):
            result = self._do(actor, "kids.set_child", {"client_id": target, "child": True})
            self.assertEqual(result["message"], "party_kids_self")

    def test_adults_learn_nothing_about_others(self) -> None:
        self._do(self.server, "kids.set_child", {"client_id": CHILD, "child": True})
        self.assertEqual(self._do(self.adult, "kids.state"), {"ok": True, "message": "ok", "is_child": False})


if __name__ == "__main__":
    unittest.main()
