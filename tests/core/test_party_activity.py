"""Tests for "who plays what" (LLNG-344)."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from src.core.catalog.metadata import GameMetadata
from src.core.party.activity import PartyActivity, detect_running_game, valid_join_address
from src.core.party.events import PartyEventBus
from src.core.party.hub import PartyHub
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.relay import PartyAccess
from src.core.party.service import PartyService
from src.core.platform.linux.adapter import LinuxPlatformAdapter
from src.core.platform.windows.adapter import enumerate_process_images, process_image_path, wait_for_process_exit

ADMIN_ID = "AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA"
CLIENT_A = "BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB"


def _admin() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class DetectRunningGameTests(unittest.TestCase):
    def test_posix_paths_match_game_folders_but_not_sync_data(self) -> None:
        known = {"openttd", "teeworlds"}.__contains__
        paths = [
            "/usr/bin/bash",
            "/library",
            "/library/openttd/.ouisync/openttd",
            "/library/openttd/ouisyncmount/x",
            "/library/unknown/game",
        ]
        self.assertEqual(detect_running_game(paths, "/library", known), "")
        paths.append("/library/teeworlds/bin/teeworlds")
        paths.append("/library/openttd/local/openttd")
        self.assertEqual(detect_running_game(paths, "/library", known), "openttd")
        self.assertEqual(detect_running_game(paths, "/library", known, preferred="TeeWorlds"), "teeworlds")
        self.assertEqual(detect_running_game(paths, "/library-other", known), "")
        self.assertEqual(detect_running_game(paths, "", known), "")
        self.assertEqual(detect_running_game(paths, "relative", known), "")

    def test_windows_paths_compare_case_insensitively(self) -> None:
        paths = [r"C:\Windows\explorer.exe", r"d:\lan\OpenTTD\local\openttd.exe"]
        self.assertEqual(detect_running_game(paths, r"D:\LAN", lambda game_id: game_id == "OpenTTD"), "OpenTTD")

    def test_join_addresses_must_be_unicast_ipv4(self) -> None:
        self.assertEqual(valid_join_address(" 192.168.1.5 "), "192.168.1.5")
        for value in ("", "::1", "224.0.0.1", "0.0.0.0", "255.255.255.255", "host", "1.2.3.4; rm -rf /", None):
            with self.subTest(value=value):
                self.assertEqual(valid_join_address(value), "")


class LinuxProcessScanTests(unittest.TestCase):
    def test_reads_exe_cwd_and_wine_paths_from_proc(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            native = proc / "100"
            native.mkdir()
            os.symlink("/library/openttd/openttd", native / "exe")
            os.symlink("/library/openttd", native / "cwd")
            (native / "cmdline").write_bytes(b"openttd\0-g\0")
            wine = proc / "200"
            wine.mkdir()
            (wine / "cmdline").write_bytes(b"wine-preloader\0Z:\\library\\ut\\System\\UT.exe\0C:\\windows\\x.exe\0")
            (proc / "self").mkdir()
            (proc / str(os.getpid())).mkdir()
            os.symlink("/library/own", proc / str(os.getpid()) / "cwd")
            paths = LinuxPlatformAdapter().running_process_paths(proc_root=str(proc))
        self.assertIn("/library/openttd/openttd", paths)
        self.assertIn("/library/openttd", paths)
        self.assertIn("/library/ut/System/UT.exe", paths)
        self.assertNotIn("/library/own", paths)
        self.assertFalse(any(path.startswith("C:") for path in paths))


class WindowsProcessScanTests(unittest.TestCase):
    def test_enumerates_image_paths_and_skips_unopenable_processes(self) -> None:
        pids = [0, 4, 1234, 5678, os.getpid()]
        images = {1234: r"D:\LAN\openttd\openttd.exe", 5678: None}
        closed: list[int] = []

        def enum_processes(buffer, size, needed):
            for index, pid in enumerate(pids):
                buffer[index] = pid
            needed._obj.value = len(pids) * ctypes.sizeof(wintypes.DWORD)
            return 1

        def open_process(_access, _inherit, pid):
            return pid if pid in images else 0

        def query(handle, _flags, buffer, _size):
            if images.get(handle) is None:
                return 0
            buffer.value = images[handle]
            return 1

        def close_handle(handle):
            closed.append(handle)
            return 1

        psapi = SimpleNamespace(EnumProcesses=enum_processes)
        kernel32 = SimpleNamespace(
            OpenProcess=open_process, QueryFullProcessImageNameW=query, CloseHandle=close_handle
        )
        self.assertEqual(enumerate_process_images(psapi, kernel32), [r"D:\LAN\openttd\openttd.exe"])
        self.assertEqual(sorted(closed), [1234, 5678])


class WindowsProcessImageTests(unittest.TestCase):
    def test_waiting_for_a_process_closes_its_handle_and_skips_gone_ones(self) -> None:
        # ADR-0006: the backend waits for the window program that started it.
        calls: list[tuple] = []
        kernel32 = SimpleNamespace(
            OpenProcess=lambda access, _inherit, pid: calls.append(("open", access, pid)) or (77 if pid == 10 else 0),
            WaitForSingleObject=lambda handle, timeout: calls.append(("wait", handle, timeout)) or 0,
            CloseHandle=lambda handle: calls.append(("close", handle)) or 1,
        )
        wait_for_process_exit(10, kernel32)
        wait_for_process_exit(11, kernel32)  # gone already: returns without waiting
        wait_for_process_exit(0, kernel32)
        self.assertEqual(
            calls,
            [("open", 0x00100000, 10), ("wait", 77, 0xFFFFFFFF), ("close", 77), ("open", 0x00100000, 11)],
        )

    def test_only_running_processes_have_an_image(self) -> None:
        # LLNG-414: replaces os.kill(pid, 0), which is no liveness test on Windows.
        processes = {1234: (259, r"D:\Sync\btsync.exe"), 5678: (0, r"D:\Sync\btsync.exe")}
        closed: list[int] = []

        def open_process(_access, _inherit, pid):
            return pid if pid in processes else 0

        def exit_code(handle, code):
            code._obj.value = processes[handle][0]
            return 1

        def query(handle, _flags, buffer, _size):
            buffer.value = processes[handle][1]
            return 1

        def close_handle(handle):
            closed.append(handle)
            return 1

        kernel32 = SimpleNamespace(
            OpenProcess=open_process, GetExitCodeProcess=exit_code, QueryFullProcessImageNameW=query,
            CloseHandle=close_handle,
        )
        self.assertEqual(process_image_path(1234, kernel32), r"D:\Sync\btsync.exe")
        self.assertIsNone(process_image_path(5678, kernel32))  # exited, handle still open somewhere
        self.assertIsNone(process_image_path(9999, kernel32))  # gone or not ours to ask
        self.assertIsNone(process_image_path(0, kernel32))
        self.assertEqual(sorted(closed), [1234, 5678])


class PartyActivityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = PartyClientRegistry(None, admin_identity=_admin)
        self.registry.issue(CLIENT_A)
        self.bus = PartyEventBus()
        self.service = PartyService(self.registry, self.bus, admin_identity=_admin)
        self.now = [100.0]
        PartyActivity(self.service, clock=lambda: self.now[0])
        self.client = self.registry.get(CLIENT_A)

    def _updates(self) -> list[dict]:
        return [event.data for event in self.bus.wait(0, 0) if event.type == "activity.updated"]

    def test_activity_is_shared_kept_and_cleared_when_offline(self) -> None:
        self.service.note_address(CLIENT_A, "10.0.0.7")
        self.service.stream_opened(self.client)
        result = self.service.perform(self.client, "activity.set", {"game_id": "openttd", "title": " Open  TTD "})
        self.assertEqual(result["activity"], {"game_id": "openttd", "title": "Open TTD", "since": 100000, "address": "10.0.0.7"})
        # Re-reporting the same game keeps "since" and publishes nothing new.
        self.now[0] = 200.0
        self.service.perform(self.client, "activity.set", {"game_id": "openttd", "title": "Open TTD"})
        self.assertEqual(len(self._updates()), 1)
        member = next(item for item in self.service.online_clients() if item["client_id"] == CLIENT_A)
        self.assertEqual(member["activity"]["since"], 100000)
        admin = next(item for item in self.service.online_clients() if item["admin"])
        self.assertEqual(admin["activity"], {})

        self.service.stream_closed(self.client)
        self.assertEqual(self._updates()[-1], {"client_id": CLIENT_A, "activity": {}})
        member = next(item for item in self.service.online_clients() if item["client_id"] == CLIENT_A)
        self.assertEqual(member["activity"], {})

    def test_invalid_activity_is_rejected_and_empty_clears(self) -> None:
        for payload in ({"game_id": "../etc"}, {"game_id": "a/b"}, {"game_id": 5}, {"game_id": "x" * 129}):
            with self.subTest(payload=payload):
                self.assertEqual(self.service.perform(self.client, "activity.set", payload)["message"], "party_action_invalid")
        self.service.perform(self.client, "activity.set", {"game_id": "openttd"})
        self.service.perform(self.client, "activity.set", {"game_id": ""})
        self.assertEqual([update["activity"].get("game_id") for update in self._updates()], ["openttd", None])


class HubActivityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.joined: list[tuple[str, str]] = []
        self.hub = PartyHub(
            Path(self.temp.name),
            device_id=lambda: ADMIN_ID,
            nickname=lambda: "Host",
            host="127.0.0.1",
            port=0,
            join_game=lambda game_id, address: self.joined.append((game_id, address)) or {"ok": True, "message": "ok"},
        )

    def tearDown(self) -> None:
        self.hub.close()
        self.temp.cleanup()

    def test_server_reports_own_activity_once_and_respects_opt_out(self) -> None:
        self.hub.refresh("server")
        perform = Mock(wraps=self.hub.service.perform)
        self.hub.service.perform = perform
        self.hub.report_activity("openttd", "OpenTTD")
        self.hub.report_activity("openttd", "OpenTTD")
        self.assertEqual(perform.call_count, 1)
        admin = next(item for item in self.hub.service.online_clients() if item["admin"])
        self.assertEqual(admin["activity"]["game_id"], "openttd")

        result = self.hub.action({"type": "local.share_activity", "payload": {"enabled": False}})
        self.assertTrue(result["ok"])
        self.assertFalse(self.hub.status()["share_activity"])
        self.hub.report_activity("openttd", "OpenTTD")
        admin = next(item for item in self.hub.service.online_clients() if item["admin"])
        self.assertEqual(admin["activity"], {})
        prefs = json.loads((Path(self.temp.name) / "party-prefs.json").read_text(encoding="utf-8"))
        self.assertEqual(prefs, {"share_activity": False, "host_games": True})
        self.assertEqual(
            self.hub.action({"type": "local.share_activity", "payload": {"enabled": "no"}})["message"],
            "party_action_invalid",
        )

    def test_server_joins_a_client_at_its_observed_address(self) -> None:
        self.hub.refresh("server")
        self.hub.registry.issue(CLIENT_A)
        client = self.hub.registry.get(CLIENT_A)
        self.hub.service.note_address(CLIENT_A, "10.0.0.7")
        self.hub.service.stream_opened(client)
        self.assertEqual(
            self.hub.action({"type": "local.join", "payload": {"client_id": CLIENT_A}})["message"],
            "party_join_not_playing",
        )
        self.hub.service.perform(client, "activity.set", {"game_id": "openttd", "title": "OpenTTD"})
        self.assertTrue(self.hub.action({"type": "local.join", "payload": {"client_id": CLIENT_A}})["ok"])
        self.assertEqual(self.joined, [("openttd", "10.0.0.7")])
        self.assertEqual(
            self.hub.action({"type": "local.join", "payload": {"client_id": ADMIN_ID}})["message"],
            "party_join_self",
        )
        self.assertEqual(self.hub.action({"type": "local.unknown", "payload": {}})["message"], "party_action_unknown")

    def test_client_joining_the_server_uses_the_paired_address(self) -> None:
        self.hub.refresh("client")
        self.hub.relay.configure = Mock()
        self.hub.read_access = lambda: PartyAccess("srv", "192.168.1.2", 28385, "t" * 43)
        self.hub.relay.post_action = Mock(
            return_value={
                "ok": True,
                "clients": [
                    {"client_id": CLIENT_A, "admin": True, "activity": {"game_id": "ut", "address": ""}},
                ],
            }
        )
        self.assertTrue(self.hub.action({"type": "local.join", "payload": {"client_id": CLIENT_A}})["ok"])
        self.assertEqual(self.joined, [("ut", "192.168.1.2")])

    def test_off_role_rejects_local_actions(self) -> None:
        self.assertEqual(
            self.hub.action({"type": "local.join", "payload": {"client_id": CLIENT_A}})["message"],
            "party_disabled",
        )


class MetadataJoinArgsTests(unittest.TestCase):
    def test_join_args_round_trip_through_metadata(self) -> None:
        from src.core.catalog.metadata import MetadataStore

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "demo.json").write_text(
                json.dumps({"game_start": {"file": "start.cmd", "join_args": ["+connect", "${SERVER_ADDRESS}"]}}),
                encoding="utf-8",
            )
            metadata = MetadataStore(root).get("demo")
        self.assertEqual(metadata.game_join_args, ["+connect", "${SERVER_ADDRESS}"])
        self.assertEqual(GameMetadata(game_id="x").game_join_args, [])


class ApplicationJoinTests(unittest.TestCase):
    def test_join_connects_only_with_join_args_and_an_address(self) -> None:
        from src.core.config.loader import AppConfig
        from src.core.service.app import Application

        with tempfile.TemporaryDirectory() as tmp:
            app = Application(AppConfig(bind_port=0, db_path=str(Path(tmp) / "state.db")))
            self.addCleanup(app._server.server_close)
            self.addCleanup(app._party.close)
            app._state.repository = Mock()
            app._state.repository.get_game.side_effect = lambda game_id, locale="en": {"id": game_id} if game_id == "ut" else None
            app._state.game_manager = Mock()
            app._state.game_manager._metadata.return_value = GameMetadata(game_id="ut", game_join_args=["+connect"])
            app._game_action = Mock(return_value={"ok": True})

            result = app._party_join_game("ut", "10.0.0.7")
            self.assertEqual((result["join_mode"], result["address"]), ("connect", "10.0.0.7"))
            app._game_action.assert_called_with("ut", "start", join_address="10.0.0.7")

            app._state.game_manager._metadata.return_value = GameMetadata(game_id="ut")
            self.assertEqual(app._party_join_game("ut", "10.0.0.7")["join_mode"], "start")
            app._game_action.assert_called_with("ut", "start", join_address="")
            self.assertEqual(app._party_join_game("missing", "10.0.0.7")["message"], "party_join_game_unknown")

    def test_activity_tick_reports_the_detected_game(self) -> None:
        from src.core.config.loader import AppConfig
        from src.core.service.app import Application

        with tempfile.TemporaryDirectory() as tmp:
            app = Application(AppConfig(bind_port=0, db_path=str(Path(tmp) / "state.db")))
            self.addCleanup(app._server.server_close)
            self.addCleanup(app._party.close)
            library = Path(tmp) / "library"
            app._effective_library_path = lambda: str(library)
            app._state.repository = Mock()
            app._state.repository.get_game.side_effect = (
                lambda game_id, locale="en": {"id": game_id, "title": "OpenTTD"} if game_id == "openttd" else None
            )
            app._state.platform_adapter = Mock()
            app._state.platform_adapter.running_process_paths.return_value = [str(library / "openttd" / "openttd")]
            app._party = Mock()
            app._party.role = "client"
            app._party_activity_tick()
            app._party.report_activity.assert_called_once_with("openttd", "OpenTTD")
            # Throttled to one scan every five seconds.
            app._party_activity_tick()
            self.assertEqual(app._party.report_activity.call_count, 1)


if __name__ == "__main__":
    unittest.main()
