"""Tests for the LAN party shared file storage (LLNG-342)."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from src.core.party.events import PartyEventBus
from src.core.party.files import (
    GIB,
    MIB,
    PartyFiles,
    clean_file_name,
    is_executable_name,
)
from src.core.party.hub import PartyHub
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.relay import PartyAccess, PartyRelay
from src.core.party.server import PartyLanServer
from src.core.party.service import PartyService

ADMIN_ID = "AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA"
CLIENT_A = "BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB"
CLIENT_B = "CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC"


def _admin() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class NameTests(unittest.TestCase):
    def test_names_are_reduced_to_a_safe_file_name(self) -> None:
        self.assertEqual(clean_file_name("../../etc/passwd"), "passwd")
        self.assertEqual(clean_file_name("C:\\Temp\\map.zip"), "map.zip")
        self.assertEqual(clean_file_name(' a<b>:"c|?*.txt. '), "a_b___c___.txt")
        for bad in ("", "..", "dir/", "a\r\nb", "gpj\u202e.exe", "x" * 201, None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                clean_file_name(bad)

    def test_executables_are_recognised_by_suffix(self) -> None:
        for name in ("setup.EXE", "run.sh", "Game.AppImage", "x.bat"):
            self.assertTrue(is_executable_name(name), name)
        self.assertFalse(is_executable_name("map.zip"))


class _FilesCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.state_dir = Path(self.temp.name) / "lan"
        self.registry = PartyClientRegistry(None, admin_identity=_admin)
        self.tokens = {client_id: self.registry.issue(client_id) for client_id in (CLIENT_A, CLIENT_B)}
        self.bus = PartyEventBus()
        self.service = PartyService(self.registry, self.bus, admin_identity=_admin)
        self.free = [100 * GIB]
        self.files = self._open()
        self.a = self.registry.get(CLIENT_A)
        self.b = self.registry.get(CLIENT_B)

    def _open(self) -> PartyFiles:
        return PartyFiles(self.service, self.state_dir, disk_usage=lambda _path: SimpleNamespace(free=self.free[0]))

    def put(self, client, name: str, data: bytes) -> dict:
        return self.files.receive(client, name, len(data), io.BytesIO(data))

    def act(self, client, name, payload=None) -> dict:
        return self.service.perform(client, name, payload or {})

    def listing(self, client) -> list[dict]:
        return self.act(client, "files.state")["files"]["files"]

    def blobs(self) -> list[Path]:
        return sorted((self.state_dir / "party-files").glob("*"))


class PartyFilesTests(_FilesCase):
    def test_uploader_is_stored_listed_and_persisted(self) -> None:
        file_id = self.put(self.a, "map.zip", b"data")["id"]
        [entry] = self.listing(self.b)
        self.assertEqual((entry["name"], entry["size"], entry["uploader"]), ("map.zip", 4, self.a.nickname))
        self.assertEqual((entry["mine"], entry["can_delete"]), (False, False))
        self.assertTrue(self.listing(self.a)[0]["mine"])
        self.assertEqual([path.name for path in self.blobs()], [f"{file_id}.bin"])
        self.assertIn("files.changed", [event.type for event in self.bus.wait(0, 0)])
        self.files = self._open()
        self.assertEqual(self.listing(self.a)[0]["id"], file_id)
        handle, size, name = self.files.open_file(file_id)
        with handle:
            self.assertEqual((handle.read(), size, name), (b"data", 4, "map.zip"))

    def test_only_the_server_admin_sees_the_storage_folder(self) -> None:
        self.assertNotIn("storage_dir", self.act(self.a, "files.state")["files"])
        self.assertIn("storage_dir", self.act(_admin(), "files.state")["files"])

    def test_players_delete_only_their_own_files(self) -> None:
        mine = self.put(self.a, "a.txt", b"a")["id"]
        other = self.put(self.b, "b.txt", b"b")["id"]
        self.assertEqual(self.act(self.a, "files.delete", {"ids": [other]})["message"], "party_files_delete_forbidden")
        result = self.act(self.a, "files.delete", {"ids": [mine, other]})
        self.assertEqual((result["deleted"], result["denied"]), (1, 1))
        self.assertEqual([entry["id"] for entry in self.listing(self.a)], [other])
        self.assertEqual(len(self.blobs()), 1)

    def test_server_admin_deletes_everything_in_one_batch(self) -> None:
        ids = [self.put(client, "x.txt", b"x")["id"] for client in (self.a, self.b, _admin())]
        self.assertTrue(all(entry["can_delete"] for entry in self.listing(_admin())))
        self.assertEqual(self.act(_admin(), "files.delete", {"ids": ids})["deleted"], 3)
        self.assertEqual((self.listing(_admin()), self.blobs()), ([], []))

    def test_invalid_delete_requests_are_refused(self) -> None:
        for ids in (None, [], ["../x"], [1], ["a" * 16] * 501):
            with self.subTest(ids=ids and ids[:1]):
                self.assertEqual(self.act(self.a, "files.delete", {"ids": ids})["message"], "party_action_invalid")

    def test_limits_are_enforced_before_and_during_upload(self) -> None:
        self.assertEqual(
            self.act(self.a, "files.set_settings", {})["message"], "party_manager_required"
        )
        settings = {"storage_dir": "", "quota_bytes": 3 * MIB, "max_file_bytes": 2 * MIB}
        self.assertTrue(self.act(_admin(), "files.set_settings", settings)["ok"])
        check = lambda size: self.act(self.a, "files.check", {"name": "a.bin", "size": size})["message"]  # noqa: E731
        self.assertEqual(check(2 * MIB + 1), "party_files_too_large")
        self.assertEqual(check(2 * MIB), "ok")
        self.assertTrue(self.put(self.a, "a.bin", bytes(2 * MIB))["ok"])
        self.assertEqual(check(MIB + 1), "party_files_quota_exceeded")
        self.assertEqual(self.put(self.a, "b.bin", bytes(MIB + 1))["message"], "party_files_quota_exceeded")
        self.free[0] = MIB
        self.assertEqual(check(1), "party_files_disk_full")

    def test_running_uploads_reserve_quota(self) -> None:
        self.act(_admin(), "files.set_settings", {"storage_dir": "", "quota_bytes": MIB, "max_file_bytes": MIB})
        outer = self

        class Slow(io.BytesIO):
            def read(self, size=-1):
                outer.assertEqual(
                    outer.put(outer.b, "second.bin", bytes(10))["message"], "party_files_quota_exceeded"
                )
                return super().read(size)

        self.assertTrue(self.files.receive(self.a, "first.bin", MIB, Slow(bytes(MIB)))["ok"])

    def test_interrupted_uploads_leave_nothing_behind(self) -> None:
        result = self.files.receive(self.a, "cut.bin", 10, io.BytesIO(b"123"))
        self.assertEqual(result["message"], "party_files_upload_incomplete")
        self.assertEqual((self.listing(self.a), self.blobs()), ([], []))
        stale = self.state_dir / "party-files" / ".upload-crashed.part"
        stale.write_bytes(b"x")
        self._open()
        self.assertFalse(stale.exists())

    def test_changed_storage_folder_keeps_older_files_readable(self) -> None:
        old = self.put(self.a, "old.txt", b"old")["id"]
        target = Path(self.temp.name) / "shared"
        settings = {"storage_dir": str(target), "quota_bytes": GIB, "max_file_bytes": MIB}
        self.assertTrue(self.act(_admin(), "files.set_settings", settings)["ok"])
        new = self.put(self.a, "new.txt", b"new")["id"]
        self.assertTrue((target / f"{new}.bin").is_file())
        handle, _size, _name = self.files.open_file(old)
        handle.close()
        for storage_dir in ("relative/path", str(self.state_dir / "party-files.json")):
            bad = {**settings, "storage_dir": storage_dir}
            self.assertEqual(
                self.act(_admin(), "files.set_settings", bad)["message"], "party_files_storage_unavailable"
            )


class PartyFileFolderTests(_FilesCase):
    def folder(self, client, name: str, parent: str = "") -> dict:
        return self.act(client, "files.folder_create", {"name": name, "parent": parent})

    def test_uploads_and_moves_use_folders(self) -> None:
        maps = self.folder(self.a, "Maps")["id"]
        self.assertTrue(self.files.receive(self.a, "a.txt", 1, io.BytesIO(b"x"), maps)["ok"])
        # A folder deleted during the upload must not hide the file.
        self.assertTrue(self.files.receive(self.a, "b.txt", 1, io.BytesIO(b"y"), "0" * 16)["ok"])
        folders = {item["name"]: item["folder"] for item in self.listing(self.b)}
        self.assertEqual(folders, {"a.txt": maps, "b.txt": ""})
        check = self.act(self.a, "files.check", {"name": "c", "size": 1, "folder": "0" * 16})
        self.assertEqual(check["message"], "party_files_folder_unknown")
        ids = [item["id"] for item in self.listing(self.a)]
        self.assertEqual(self.act(self.b, "files.move", {"ids": ids, "folder": maps})["message"],
                         "party_files_move_forbidden")
        self.assertEqual(self.act(self.a, "files.move", {"ids": ids, "folder": ""})["moved"], 2)
        self.assertEqual(self.act(_admin(), "files.move", {"ids": ids, "folder": maps})["moved"], 2)
        reopened = self._open()
        self.assertEqual({item["folder"] for item in reopened._state["files"]}, {maps})  # noqa: SLF001
        self.assertEqual(reopened._state["folders"][0]["name"], "Maps")  # noqa: SLF001

    def test_folder_names_depth_and_uniqueness(self) -> None:
        top = self.folder(self.a, "Maps")["id"]
        self.assertEqual(self.folder(self.b, "maps")["message"], "party_files_folder_exists")
        for bad in ("", "..", "a/b", "a\\b", "x" * 61, "gpj\u202e", None):
            self.assertEqual(self.folder(self.a, bad)["message"], "party_files_folder_name_invalid", repr(bad))
        parent = top
        for level in range(2, 6):
            parent = self.folder(self.a, f"level{level}", parent)["id"]
        self.assertEqual(self.folder(self.a, "level6", parent)["message"], "party_files_folder_too_deep")
        self.assertTrue(self.folder(self.a, "Maps", top)["ok"])

    def test_only_creator_or_admin_changes_folders_and_only_empty_ones_go(self) -> None:
        top = self.folder(self.a, "Maps")["id"]
        sub = self.folder(self.b, "Sub", top)["id"]
        for action, payload in (("files.folder_rename", {"id": top, "name": "x"}), ("files.folder_delete", {"id": top})):
            self.assertEqual(self.act(self.b, action, payload)["message"], "party_files_folder_forbidden")
        self.assertEqual(self.act(self.a, "files.folder_delete", {"id": top})["message"], "party_files_folder_not_empty")
        self.assertTrue(self.act(_admin(), "files.folder_delete", {"id": sub})["ok"])
        self.files.receive(self.b, "a", 1, io.BytesIO(b"x"), top)
        self.assertEqual(self.act(self.a, "files.folder_delete", {"id": top})["message"], "party_files_folder_not_empty")
        self.assertTrue(self.act(self.a, "files.folder_rename", {"id": top, "name": "Karten"})["ok"])
        state = self.act(self.b, "files.state")["files"]
        self.assertEqual((state["folders"][0]["name"], state["folders"][0]["can_edit"]), ("Karten", False))


class PartyFilesNetworkTests(_FilesCase):
    def test_a_client_uploads_into_a_folder(self) -> None:
        folder = self.act(self.a, "files.folder_create", {"name": "Maps"})["id"]
        server = PartyLanServer(self.service, host="127.0.0.1", port=0, heartbeat_seconds=0.2)
        server.start()
        self.addCleanup(server.close)
        relay = PartyRelay(PartyEventBus(), heartbeat_seconds=0.2)
        self.addCleanup(relay.close)
        relay.configure(PartyAccess("srv", "127.0.0.1", server.port, self.tokens[CLIENT_A]))
        self.assertTrue(relay.upload_shared("m.zip", 1, io.BytesIO(b"x"), folder)["ok"])
        self.assertEqual(self.listing(self.a)[0]["folder"], folder)

    def test_client_uploads_lists_downloads_and_deletes_over_the_lan_listener(self) -> None:
        server = PartyLanServer(self.service, host="127.0.0.1", port=0, heartbeat_seconds=0.2)
        server.start()
        self.addCleanup(server.close)
        relay = PartyRelay(PartyEventBus(), heartbeat_seconds=0.2)
        self.addCleanup(relay.close)
        relay.configure(PartyAccess("srv", "127.0.0.1", server.port, self.tokens[CLIENT_A]))
        data = bytes(range(256)) * 4096

        result = relay.upload_shared("Karte ü.zip", len(data), io.BytesIO(data))
        self.assertTrue(result["ok"], result)
        reader, size, name = relay.open_shared(result["id"])
        received = bytearray()
        while chunk := reader.read(65536):
            received += chunk
        reader.close()
        self.assertEqual((bytes(received), size, name), (data, len(data), "Karte ü.zip"))
        self.assertIsNone(relay.open_shared("0" * 16))

        short = relay.upload_shared("cut.bin", 100, io.BytesIO(b"abc"))
        self.assertEqual(short["message"], "party_files_upload_incomplete")
        self.assertEqual(relay.post_action("files.delete", {"ids": [result["id"]]})["deleted"], 1)

    def test_long_file_lists_reach_the_client_completely(self) -> None:
        for index in range(400):
            self.assertTrue(self.put(self.b, f"{index:03}-" + "n" * 150, b"")["ok"])
        server = PartyLanServer(self.service, host="127.0.0.1", port=0, heartbeat_seconds=0.2)
        server.start()
        self.addCleanup(server.close)
        relay = PartyRelay(PartyEventBus(), heartbeat_seconds=0.2)
        self.addCleanup(relay.close)
        relay.configure(PartyAccess("srv", "127.0.0.1", server.port, self.tokens[CLIENT_A]))
        result = relay.post_action("files.state")
        self.assertGreater(len(json.dumps(result)), 64 * 1024)
        self.assertEqual(len(result["files"]["files"]), 400)

    def test_client_hub_streams_through_the_server_and_sanitizes_its_file_name(self) -> None:
        server = PartyLanServer(self.service, host="127.0.0.1", port=0, heartbeat_seconds=0.2)
        server.start()
        self.addCleanup(server.close)
        hub = PartyHub(Path(self.temp.name) / "client", device_id=lambda: CLIENT_A, nickname=lambda: "Neo")
        self.addCleanup(hub.close)
        self.assertTrue(
            hub.save_access("srv", "127.0.0.1", {"port": server.port, "token": self.tokens[CLIENT_A]})
        )
        hub.refresh("client")
        file_id = hub.upload_shared("map.zip", 4, io.BytesIO(b"data"))["id"]
        # A hostile or broken server must not control the download header.
        self.files._state["files"][0]["name"] = "..\r\nSet-Cookie: x"  # noqa: SLF001
        reader, size, name = hub.open_shared(file_id)
        self.addCleanup(reader.close)
        self.assertEqual((reader.read(10), size, name), (b"data", 4, file_id))
        self.assertIsNone(hub.open_shared("../etc"))


if __name__ == "__main__":
    unittest.main()
