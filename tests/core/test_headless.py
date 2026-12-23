"""LLNG Headless (LLNG-510, LLNG-511, LLNG-512)."""

from __future__ import annotations

import json
import shutil
import subprocess
import stat
import tempfile
import unittest
from unittest import mock
from pathlib import Path
from types import SimpleNamespace

from src.core.main import build_parser
from src.core.party.hub import PartyHub
from src.core.party.identity import PartyClient
from src.core.service import headless
from src.core.service.settings_store import SettingsStore, UserSettings


def _cid(letter: str) -> str:
    return "-".join([letter * 7] * 8)


def _defaults() -> UserSettings:
    return UserSettings(
        nickname="", theme="dark", log_level="WARNING", auto_start_sync=True, library_path_initialized=False,
        windows_game_drive_letter="D", linux_install_path="/media/library",
    )


class StartOptionTests(unittest.TestCase):
    def test_the_options_and_the_environment_switch_it_on(self) -> None:
        args = build_parser().parse_args(["--headless", "--library", "/srv/lan", "--nickname", "Box"])
        self.assertTrue(args.headless)
        self.assertEqual((args.library, args.nickname), ("/srv/lan", "Box"))
        self.assertFalse(headless.wanted(False, {}))
        self.assertTrue(headless.wanted(True, {}))
        self.assertTrue(headless.wanted(False, {"LLNG_HEADLESS": "1"}))
        self.assertFalse(headless.wanted(False, {"LLNG_HEADLESS": "0"}))


class SeedSettingsTests(unittest.TestCase):
    def test_server_mode_library_and_nickname_without_a_wizard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "settings.json")
            lib = Path(tmp) / "lan"
            lib.mkdir()
            seeded = headless.seed_settings(path, _defaults(), library=str(lib), nickname="Box")
            stored = SettingsStore(path).load(_defaults())
            self.assertEqual((seeded.lan_mode, stored.lan_mode), ("server", "server"))
            self.assertEqual((stored.linux_install_path, stored.nickname), (str(lib), "Box"))
            self.assertTrue(json.loads(Path(path).read_text(encoding="utf-8"))["library_path_initialized"])

    def test_a_later_start_keeps_the_stored_choices(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "settings.json")
            headless.seed_settings(path, _defaults(), library=tmp, nickname="Box")
            again = headless.seed_settings(path, _defaults())
            self.assertEqual((again.nickname, again.linux_install_path), ("Box", tmp))

    def test_without_a_nickname_the_host_name_is_used(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            seeded = headless.seed_settings(str(Path(tmp) / "s.json"), _defaults())
            self.assertTrue(seeded.nickname.startswith("LLNG "))
            self.assertLessEqual(len(seeded.nickname), 32)


class StartPasswordTests(unittest.TestCase):
    def test_created_once_private_and_reused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            first, created = headless.start_password(Path(tmp))
            second, created_again = headless.start_password(Path(tmp))
            self.assertTrue(created)
            self.assertFalse(created_again)
            self.assertEqual(first, second)
            self.assertGreaterEqual(len(first), 12)
            mode = stat.S_IMODE((Path(tmp) / "headless" / headless.PASSWORD_FILE).stat().st_mode)
            self.assertEqual(mode & 0o077, 0)


class HeadlessHubTests(unittest.TestCase):
    def _hub(self, tmp: str, *, is_headless: bool) -> PartyHub:
        return PartyHub(
            Path(tmp), device_id=lambda: "a" * 32, nickname=lambda: "Box",
            join_game=lambda *_: None, game_install_state=lambda *_: {},
            route_info=lambda *_: {}, game_title=lambda game_id: game_id, game_size=lambda _game_id: 0.0,
            headless=is_headless,
        )

    def test_a_headless_server_is_no_player(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hub = self._hub(tmp, is_headless=True)
            try:
                self.assertEqual(hub.service.online_clients(), [])
                self.assertFalse(hub.service.is_online(hub.admin_identity().client_id))
                state = hub.admin_rights._get_state(PartyClient("b" * 32, "x"), {})  # noqa: SLF001
                self.assertTrue(state["headless"])
            finally:
                hub.close()

    def test_a_normal_server_is_listed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hub = self._hub(tmp, is_headless=False)
            try:
                self.assertEqual([item["nickname"] for item in hub.service.online_clients()], ["Box"])
            finally:
                hub.close()

    def test_the_start_password_is_set_once_and_never_replaces_another(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hub = self._hub(tmp, is_headless=True)
            try:
                self.assertTrue(hub.admin_rights.bootstrap_password("firstpass1"))
                self.assertFalse(hub.admin_rights.bootstrap_password("otherpass2"))
                client = PartyClient("c" * 32, "x")
                self.assertTrue(hub.admin_rights._login(client, {"password": "firstpass1"})["ok"])  # noqa: SLF001
            finally:
                hub.close()


class AnnouncerTests(unittest.TestCase):
    def test_the_code_goes_to_a_private_file_and_the_password_to_the_admin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            calls: list[str] = []
            admin = SimpleNamespace(bootstrap_password=lambda password: calls.append(password) or True)
            pairing = SimpleNamespace(begin=lambda: "4711", remaining=lambda: 3 * 24 * 3600)
            announcer = headless.HeadlessAnnouncer(Path(tmp), admin=admin, pairing=pairing)
            with self.assertLogs("src.core.service.headless", "WARNING") as logs:
                announcer.announce_once()
            self.assertEqual((Path(tmp) / "headless" / headless.CODE_FILE).read_text(encoding="utf-8").strip(), "4711")
            self.assertEqual(len(calls), 1)
            self.assertTrue(any("headless_server_code code=4711" in line for line in logs.output))
            # The journal never carries the password.
            self.assertFalse(any(calls[0] in line for line in logs.output))


if __name__ == "__main__":
    unittest.main()


class SystemdUnitTests(unittest.TestCase):
    SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "scripts" / "install-headless.sh"

    def _unit(self, *extra: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", str(self.SCRIPT), "--library", "/srv/lan", "--nickname", "LAN Box", "--print-unit", *extra],
            capture_output=True, text=True, check=False,
        )

    def test_the_unit_carries_library_name_and_a_restart_policy(self) -> None:
        result = self._unit()
        self.assertEqual(result.returncode, 0, result.stderr)
        for line in (
            'Environment="LLNG_HEADLESS_LIBRARY=/srv/lan"',
            'Environment="LLNG_HEADLESS_NICKNAME=LAN Box"',
            "ExecStart=/opt/lanlauncherng/run.sh --headless",
            "Restart=on-failure",
            "User=llng",
        ):
            self.assertIn(line, result.stdout)
        self.assertNotIn("@", result.stdout)

    def test_a_value_that_could_break_the_unit_is_refused(self) -> None:
        for bad in ('Bad"name', "a|b", "a&b", "a\\b"):
            result = subprocess.run(
                ["bash", str(self.SCRIPT), "--library", "/srv/lan", "--nickname", bad, "--print-unit"],
                capture_output=True, text=True, check=False,
            )
            self.assertNotEqual(result.returncode, 0, bad)

    def test_the_library_is_required(self) -> None:
        result = subprocess.run(["bash", str(self.SCRIPT), "--print-unit"], capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 2)

    @unittest.skipUnless(shutil.which("systemd-analyze"), "systemd-analyze is not installed")
    def test_systemd_accepts_the_unit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "run.sh"
            run.write_text("#!/bin/sh\n", encoding="utf-8")
            run.chmod(0o755)
            unit = subprocess.run(
                ["bash", str(self.SCRIPT), "--library", "/srv/lan", "--prefix", tmp, "--print-unit"],
                capture_output=True, text=True, check=True,
            ).stdout.replace("User=llng\n", "")
            path = Path(tmp) / "llng-headless.service"
            path.write_text(unit, encoding="utf-8")
            result = subprocess.run(
                ["systemd-analyze", "verify", str(path)], capture_output=True, text=True, check=False,
            )
            # Only problems of the unit itself count (the target of [Install] does not exist in a sandbox).
            problems = [line for line in result.stderr.splitlines() if "llng-headless.service" in line and "multi-user" not in line]
            self.assertEqual(problems, [], result.stderr)


class RemoteSettingsTests(unittest.TestCase):
    def _hub(self, tmp: str, *, is_headless: bool, store: dict, calls: dict | None = None) -> PartyHub:
        def apply(changes: dict) -> dict:
            store.update(changes)
            return {"ok": True, "message": "ok"}

        return PartyHub(
            Path(tmp), device_id=lambda: "a" * 32, nickname=lambda: "Box",
            join_game=lambda *_: None, game_install_state=lambda *_: {},
            route_info=lambda *_: {}, game_title=lambda game_id: game_id, game_size=lambda _game_id: 0.0,
            headless=is_headless, server_settings=lambda: dict(store, platform="linux", version="9"),
            apply_server_settings=apply, server_calls=calls,
        )

    def _login(self, hub: PartyHub) -> PartyClient:
        hub.registry.issue(_cid("D"))
        client = hub.registry.get(_cid("D"))
        hub.admin_rights.bootstrap_password("secret-pass")
        self.assertTrue(hub.service.perform(client, "admin.login", {"password": "secret-pass"})["ok"])
        return client

    def test_an_admin_login_changes_the_settings_of_a_headless_server(self) -> None:
        store = {"nickname": "Box", "linux_install_path": "/srv/lan"}
        with tempfile.TemporaryDirectory() as tmp:
            hub = self._hub(tmp, is_headless=True, store=store)
            try:
                client = self._login(hub)
                result = hub.service.perform(client, "server.settings_set", {"settings": {"linux_install_path": "/data/lan"}})
                self.assertTrue(result["ok"], result)
                self.assertEqual(store["linux_install_path"], "/data/lan")
                self.assertEqual(result["settings"]["linux_install_path"], "/data/lan")
                self.assertTrue(result["headless"])
                self.assertTrue(hub.service.perform(client, "server.settings_get", {})["ok"])
            finally:
                hub.close()

    def test_a_normal_server_only_lets_its_own_user_change_settings(self) -> None:
        store = {"nickname": "Box"}
        with tempfile.TemporaryDirectory() as tmp:
            hub = self._hub(tmp, is_headless=False, store=store)
            try:
                client = self._login(hub)
                denied = hub.service.perform(client, "server.settings_set", {"settings": {"nickname": "X"}})
                self.assertEqual(denied["message"], "party_admin_required")
                self.assertEqual(store["nickname"], "Box")
                self.assertTrue(hub.service.perform(hub.admin_identity(), "server.settings_set", {"settings": {"nickname": "Y"}})["ok"])
            finally:
                hub.close()

    def test_a_player_without_the_login_and_unknown_settings_are_refused(self) -> None:
        store = {"nickname": "Box"}
        with tempfile.TemporaryDirectory() as tmp:
            hub = self._hub(tmp, is_headless=True, store=store)
            try:
                hub.registry.issue(_cid("E"))
                player = hub.registry.get(_cid("E"))
                self.assertEqual(hub.service.perform(player, "server.settings_get", {})["message"], "party_admin_required")
                admin = self._login(hub)
                for bad in ({"lan_mode": "client"}, {"linux_proton_path": "/x"}, {"log_level": "DEBUG"}):
                    result = hub.service.perform(admin, "server.settings_set", {"settings": bad})
                    self.assertEqual(result["message"], "party_server_setting_unknown", bad)
                self.assertEqual(hub.service.perform(admin, "server.settings_set", {"settings": "x"})["message"], "party_action_invalid")
                self.assertEqual(store, {"nickname": "Box"})
            finally:
                hub.close()

    def test_a_headless_admin_runs_the_rest_of_the_server_too(self) -> None:
        """LLNG-587: passwords, file folder and the named server calls."""
        seen: list = []
        with tempfile.TemporaryDirectory() as tmp:
            hub = self._hub(tmp, is_headless=True, store={}, calls={"lan_set": lambda body: seen.append(body) or {"ok": True}})
            try:
                client = self._login(hub)

                def call(action, /, **payload):
                    return hub.service.perform(client, action, payload)

                self.assertTrue(call("server.call", call="lan_set", body={"lan_title": "Party"})["ok"])
                self.assertEqual(seen, [{"lan_title": "Party"}])
                self.assertEqual(call("server.call", call="shutdown")["message"], "party_action_unknown")
                self.assertEqual(call("admin.set_password", password="")["message"], "party_admin_password_invalid")
                self.assertTrue(call("admin.set_password", password="other-secret")["is_manager"])
                self.assertTrue(call("food.set_password", password="food-secret")["ok"])
                folder = str(Path(tmp) / "shared")
                limits = {"quota_bytes": 1 << 30, "max_file_bytes": 1 << 21}
                self.assertEqual(call("files.set_settings", storage_dir=folder, **limits)["files"]["storage_dir"], folder)
                # A change of the limits alone keeps the folder.
                self.assertEqual(call("files.set_settings", **limits)["files"]["storage_dir"], folder)
                hub.registry.issue(_cid("E"))
                player = hub.registry.get(_cid("E"))
                for action in ("server.call", "admin.set_password", "food.set_password"):
                    self.assertEqual(hub.service.perform(player, action, {"password": "x" * 8})["message"], "party_admin_required", action)
            finally:
                hub.close()

    def test_on_a_server_with_a_window_these_stay_at_its_own_screen(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hub = self._hub(tmp, is_headless=False, store={}, calls={"lan_set": lambda _body: {"ok": True}})
            try:
                client = self._login(hub)
                for action in ("server.call", "admin.set_password", "food.set_password"):
                    result = hub.service.perform(client, action, {"call": "lan_set", "password": "x" * 8})
                    self.assertEqual(result["message"], "party_admin_required", action)
            finally:
                hub.close()

    def test_unit_values_count_once_so_that_remote_changes_stay(self) -> None:
        from src.core.service import headless

        with tempfile.TemporaryDirectory() as tmp:
            settings = str(Path(tmp) / "settings.json")
            self.assertEqual(headless.first_value(settings, "library", "/srv/lan"), "/srv/lan")
            self.assertEqual(headless.first_value(settings, "library", "/srv/lan"), "")
            self.assertEqual(headless.first_value(settings, "nickname", "Box"), "Box")
            self.assertEqual(headless.first_value(settings, "library", "/mnt/new"), "/mnt/new")
            self.assertEqual(headless.first_value(settings, "library", ""), "")

    def test_the_server_calls_reach_the_real_application(self) -> None:
        from src.core.service.app import Application

        app = Application.__new__(Application)
        app._lan_mode = lambda: "server"
        app._lan_pairing = mock.Mock(open=True)
        app._state = mock.Mock(repository=None)
        calls = app._server_calls()
        self.assertTrue(calls["pairing"]({"action": "set_open_pairing", "enabled": True})["open"])
        app._lan_pairing.set_open.assert_called_once_with(True)
        self.assertEqual(calls["pairing"]({"action": "pair_server"})["message"], "party_action_invalid")
        self.assertEqual(calls["game_download"]({"id": "../etc"})["message"], "game_not_found")

    def test_a_client_names_a_folder_of_the_servers_list_and_never_a_path(self) -> None:
        from src.core.service.app import Application

        app = Application.__new__(Application)
        app._lan_server_game_inventory_read = lambda: {"folders": [{"name": "Own Game", "path": "/srv/lan/Own Game"}]}
        app._lan_game_share_update = mock.Mock(return_value={"ok": True})
        app._save_server_folder_metadata = mock.Mock(return_value={"ok": True})
        calls = app._server_calls()
        for name in ("/etc", "../Own Game", "", None):
            self.assertEqual(calls["folder_share"]({"name": name, "shared": True})["message"], "lan_game_folder_invalid")
            self.assertEqual(calls["folder_metadata"]({"name": name, "item": {}})["message"], "lan_game_folder_invalid")
        app._lan_game_share_update.assert_not_called()
        app._save_server_folder_metadata.assert_not_called()
        self.assertTrue(calls["folder_share"]({"name": "Own Game", "shared": True, "folder_path": "/etc"})["ok"])
        app._lan_game_share_update.assert_called_once_with({"folder_path": "/srv/lan/Own Game", "shared": True})

    def test_a_new_password_outlives_the_headless_start_password(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hub = self._hub(tmp, is_headless=True, store={})
            try:
                client = self._login(hub)
                self.assertTrue(hub.service.perform(client, "admin.set_password", {"password": "new-secret-1"})["ok"])
            finally:
                hub.close()
            hub = self._hub(tmp, is_headless=True, store={})
            try:
                # What the headless server does at each start.
                self.assertFalse(hub.admin_rights.bootstrap_password("secret-pass"))
                hub.registry.issue(_cid("F"))
                other = hub.registry.get(_cid("F"))
                self.assertFalse(hub.service.perform(other, "admin.login", {"password": "secret-pass"})["ok"])
                self.assertTrue(hub.service.perform(other, "admin.login", {"password": "new-secret-1"})["ok"])
            finally:
                hub.close()

    def test_a_shared_folder_stays_in_the_list_although_the_catalog_knows_it(self) -> None:
        from src.core.service.app import Application

        with tempfile.TemporaryDirectory() as tmp:
            for name in ("Own", "FromIndex"):
                (Path(tmp) / name).mkdir()
            app = Application.__new__(Application)
            app._effective_library_path = lambda: tmp
            app._lan_mode = lambda: "server"
            app._lan_shares = mock.Mock(read=lambda: ["Own"])
            # Publishing puts the shared game into the catalog with the sync provider.
            repo = mock.Mock(non_lan_share_game_ids=lambda: {"own", "fromindex"}, known_game_ids=lambda: {"own", "fromindex"})
            app._state = mock.Mock(repository=repo)
            folders = app._lan_game_inventory_read()["folders"]
            self.assertEqual([(item["name"], item["shared"]) for item in folders], [("Own", True)])


class RemoteSettingsFrontendTests(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[2] / "src" / "frontend" / "app"

    def test_the_box_and_its_actions_are_wired(self) -> None:
        html = (self.ROOT / "index.html").read_text(encoding="utf-8")
        js = (self.ROOT / "app.js").read_text(encoding="utf-8")
        for element in ("server-remote", "server-remote-nickname", "server-remote-library", "server-remote-save"):
            self.assertIn(f'id="{element}"', html)
        for call in ('"server.settings_get"', '"server.settings_set"', "headless: Boolean(rights.headless)"):
            self.assertIn(call, js)
        # The flag was once dropped when the page loaded, which hid everything remote.
        self.assertEqual(js.count("state.partyRights = {"), 1)
        # LLNG-587: the server's own forms work against the headless server too.
        for call in ('serverApi("lan_get"', 'serverApi("lan_set"', 'serverApi("pairing"', 'call: "games"', '"game_download"', 'call: "folders"', '"folder_share"', '"folder_metadata"'):
            self.assertIn(call, js)
        for element in ("server-games", "server-remote-synconly", "server-remote-pause"):
            self.assertIn(f'id="{element}"', html)
        # The box only shows for an admin login at a headless server, never on the server itself.
        self.assertIn("Boolean(state.partyRights?.headless) && Boolean(state.partyRights?.is_manager)", js)


class NetbootRightsTests(unittest.TestCase):
    def test_ambient_capabilities_of_the_service_are_enough_for_dnsmasq(self) -> None:
        from src.core.netboot import service as netboot_service

        with tempfile.TemporaryDirectory() as tmp:
            status = Path(tmp) / "status"
            status.write_text("Name:\tx\nCapAmb:\t0000000000003400\n", encoding="ascii")
            self.assertEqual(netboot_service._ambient_capabilities(str(status)), 0x3400)  # noqa: SLF001
            status.write_text("CapAmb:\t0000000000000400\n", encoding="ascii")
            self.assertNotEqual(netboot_service._ambient_capabilities(str(status)) & 0x3400, 0x3400)  # noqa: SLF001
            self.assertEqual(netboot_service._ambient_capabilities(str(Path(tmp) / "missing")), 0)  # noqa: SLF001

    def test_the_unit_hands_the_service_the_network_rights(self) -> None:
        unit = (Path(__file__).resolve().parents[2] / "tools" / "scripts" / "llng-headless.service.in").read_text(encoding="utf-8")
        self.assertIn("AmbientCapabilities=CAP_NET_BIND_SERVICE CAP_NET_RAW CAP_NET_ADMIN", unit)


class RemoteNetbootTests(unittest.TestCase):
    def test_a_remote_admin_controls_the_network_boot_of_a_headless_server(self) -> None:
        calls: list[tuple] = []

        def netboot(method: str, path: str, body: dict) -> dict:
            calls.append((method, path, body))
            return {"ok": True, "message": "ok"}

        with tempfile.TemporaryDirectory() as tmp:
            hub = PartyHub(
                Path(tmp), device_id=lambda: "a" * 32, nickname=lambda: "Box",
                join_game=lambda *_: None, game_install_state=lambda *_: {}, route_info=lambda *_: {},
                game_title=lambda game_id: game_id, game_size=lambda _game_id: 0.0, headless=True,
                server_settings=dict, apply_server_settings=lambda _c: {"ok": True}, netboot_call=netboot,
            )
            try:
                hub.registry.issue(_cid("D"))
                admin = hub.registry.get(_cid("D"))
                hub.registry.issue(_cid("E"))
                player = hub.registry.get(_cid("E"))
                hub.admin_rights.bootstrap_password("secret-pass")
                self.assertTrue(hub.service.perform(admin, "admin.login", {"password": "secret-pass"})["ok"])
                self.assertTrue(hub.service.perform(admin, "netboot.call", {"method": "POST", "path": "events", "body": {"since": 4}})["ok"])
                self.assertEqual(calls, [("POST", "events", {"since": 4})])
                self.assertTrue(hub.service.perform(admin, "netboot.call", {"method": "GET", "path": "state"})["ok"])
                # Not offered remotely, not an allowed pair, and not for players.
                for bad in ({"method": "POST", "path": "setup-privileges"}, {"method": "GET", "path": "events"}, {"method": "POST", "path": "../x"}):
                    self.assertEqual(hub.service.perform(admin, "netboot.call", bad)["message"], "party_netboot_call_unknown", bad)
                self.assertEqual(hub.service.perform(player, "netboot.call", {"method": "GET", "path": "state"})["message"], "party_admin_required")
                self.assertEqual(len(calls), 2)
            finally:
                hub.close()
