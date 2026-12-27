"""Big screen view (LLNG-597): what it gives away, who may play the music, and that it is off by default."""

import io
import json
import socket
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from src.core.party.beamer import DISPLAY_TIMEOUT_SECONDS, MAX_DISPLAYS, BeamerDisplays, BeamerServer
from src.core.config.loader import AppConfig
from src.core.party.hub import PartyHub
from src.core.party.identity import PartyClient
from src.core.service.app import Application
from src.core.service.settings_store import SettingsStore
from tests.core import test_application_sync_config as sync_config
from tests.core.test_headless import _defaults

FRONTEND = Path(__file__).resolve().parents[2] / "src" / "frontend"
_Adapter = sync_config.ApplicationSyncConfigTests._PlatformAdapter
SCREEN, OTHER = "a" * 32, "b" * 32
CLIENT = "-".join(["NOVAAAA"] * 8)


def _hub(root: Path, **options) -> PartyHub:
    return PartyHub(
        root, device_id=lambda: "server-device", nickname=lambda: "Orbit",
        host="127.0.0.1", port=0, probe_port=0, **options,
    )


class BeamerServerTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.hub = _hub(Path(temp.name))
        self.addCleanup(self.hub.close)
        self.service = self.hub.service
        self.admin = self.hub.admin_identity()
        self.hub.registry.issue(CLIENT)
        self.hub.registry.set_nickname(CLIENT, "Nova")
        self.player = self.hub.registry.get(CLIENT)
        self.service.stream_opened(self.player)
        self.service.note_address(CLIENT, "192.0.2.55")
        self.server = BeamerServer(
            self.service, displays=self.hub.displays, frontend_dir=FRONTEND,
            player=lambda: self.hub.jukebox.player, ended=self.hub.jukebox.display_ended, host="127.0.0.1", port=0,
        )
        self.server.start()
        self.addCleanup(self.server.close)

    def act(self, client, name, payload=None) -> dict:
        result = self.service.perform(client, name, payload or {})
        self.assertTrue(result.get("ok"), (name, result))
        return result

    def get(self, path: str, headers: dict | None = None):
        request = urllib.request.Request(f"http://127.0.0.1:{self.server.port}{path}", headers=headers or {})
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, dict(response.headers), response.read()

    def ended(self, secret: str, after: str) -> dict:
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.server.port}/ended", method="POST",
            data=json.dumps({"display": secret, "after": after}).encode(),
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            return json.loads(response.read())

    def data(self, secret: str) -> dict:
        self.server._cache = None
        return json.loads(self.get(f"/data?d={secret}")[2])

    def test_data_names_people_but_no_ids_addresses_orders_or_secrets(self) -> None:
        self.act(self.player, "chat.send", {"text": "Hallo"})
        self.act(self.player, "activity.set", {"game_id": "xonotic", "title": "Xonotic"})
        self.act(self.admin, "food.open")
        self.act(self.player, "food.order_add", {"name": "Salami", "number": "42", "size": "", "wishes": "", "price_cents": 950, "quantity": 1})
        self.act(self.admin, "vote.start", {"options": [
            {"game_id": "xonotic", "title": "Xonotic"}, {"game_id": "0ad", "title": "0 A.D."}]})
        song = self.service.shared_files.receive(self.admin, "Neon Highway.mp3", 3, io.BytesIO(b"abc"), "")
        self.assertTrue(song["ok"], song)
        files = self.act(self.admin, "files.state")["files"]["files"]
        self.act(self.player, "jukebox.add", {"file_id": files[0]["id"]})
        self.data(SCREEN)
        body = self.get(f"/data?d={SCREEN}")[2].decode()
        data = json.loads(body)
        self.assertEqual([["Nova"]], [game["players"] for game in data["playing"]])
        self.assertEqual("open", data["food"])
        self.assertEqual("Hallo", data["chat"][0]["text"])
        self.assertEqual(2, len(data["poll"]["options"]))
        # The end of the poll is a clock value whose digits may contain the price.
        body = body.replace(str(data["poll"]["closes_at"]), "")
        for hidden in (CLIENT, "NOVAAAA", "server-device", "192.0.2.55", "Salami", "950", "client_id", SCREEN,
                       "creator_id", BeamerDisplays.handle(SCREEN)):
            self.assertNotIn(hidden, body)

    def test_unchanged_data_is_answered_with_304_and_the_page_is_served(self) -> None:
        self.data(SCREEN)
        etag = self.get(f"/data?d={SCREEN}")[1]["ETag"]
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.get(f"/data?d={SCREEN}", {"If-None-Match": etag})
        self.assertEqual(304, caught.exception.code)
        caught.exception.close()
        self.assertIn(b"/beamer.js", self.get("/")[2])
        strings = json.loads(self.get("/strings?lang=de")[2])
        self.assertTrue(strings and all(key.startswith("beamer.") for key in strings))
        for path in ("/../app/app.js", "/app.js", "/party/v1/hello"):
            with self.assertRaises(urllib.error.HTTPError) as caught:
                self.get(path)
            caught.exception.close()

    def test_only_the_chosen_screen_plays_the_current_song(self) -> None:
        files = self.service.shared_files
        songs = []
        for name in ("one.mp3", "two.mp3"):
            result = files.receive(self.admin, name, 10, io.BytesIO(b"0123456789"), "")
            self.assertTrue(result["ok"], result)
            songs.append(next(f["id"] for f in self.act(self.admin, "files.state")["files"]["files"] if f["name"] == name))
            self.act(self.player, "jukebox.add", {"file_id": songs[-1]})
        self.data(SCREEN)
        self.data(OTHER)
        handle = BeamerDisplays.handle(SCREEN)
        state = self.act(self.admin, "jukebox.state")
        self.assertIn(handle, [screen["client_id"] for screen in state["displays"]])
        self.assertEqual([], self.act(self.player, "jukebox.state")["displays"])
        self.assertFalse(self.service.perform(self.player, "jukebox.set_player", {"client_id": handle})["ok"])
        self.act(self.admin, "jukebox.set_player", {"client_id": handle})
        self.assertTrue(self.data(SCREEN)["display"]["is_player"])
        self.assertFalse(self.data(OTHER)["display"]["is_player"])

        self.assertFalse(self.ended(OTHER, "")["ok"])
        self.assertTrue(self.ended(SCREEN, "")["ok"])
        first = self.data(SCREEN)["jukebox"]["current"]
        self.assertEqual(songs[0], first["file_id"])

        status, headers, body = self.get(f"/audio/{songs[0]}?d={SCREEN}", {"Range": "bytes=2-5"})
        self.assertEqual((206, b"2345", "bytes 2-5/10"), (status, body, headers["Content-Range"]))
        for path in (f"/audio/{songs[0]}?d={OTHER}", f"/audio/{songs[1]}?d={SCREEN}", f"/audio/{songs[0]}"):
            with self.assertRaises(urllib.error.HTTPError) as caught:
                self.get(path)
            self.assertEqual(404, caught.exception.code)
            caught.exception.close()

        self.ended(SCREEN, first["id"])
        self.ended(SCREEN, first["id"])  # a repeated report does not skip the next one
        self.assertEqual(songs[1], self.data(SCREEN)["jukebox"]["current"]["file_id"])

    def test_made_up_ids_fill_the_list_without_pushing_screens_out(self) -> None:
        displays = BeamerDisplays()
        changes: list[str] = []
        displays.on_change = changes.append
        first = displays.seen(SCREEN)
        chosen = BeamerDisplays.handle(OTHER)
        displays.keep = lambda: chosen
        for number in range(40):
            displays.seen(f"{number:032x}")
        self.assertEqual(MAX_DISPLAYS, len(changes))
        self.assertTrue(displays.is_online(first))
        displays.seen(OTHER)
        self.assertTrue(displays.is_online(chosen))

    def test_a_screen_that_stops_asking_goes_offline(self) -> None:
        now = [100.0]
        changes: list[str] = []
        displays = BeamerDisplays(clock=lambda: now[0])
        displays.on_change = changes.append
        handle = displays.seen(SCREEN)
        displays.seen(SCREEN)
        self.assertEqual([handle], changes)
        now[0] += DISPLAY_TIMEOUT_SECONDS + 1
        self.assertFalse(displays.is_online(handle))
        displays.sweep()
        self.assertEqual([handle, handle], changes)
        self.assertEqual([], displays.listing())


class BeamerSettingPathTests(unittest.TestCase):
    """The way the switch really takes: the application's settings, locally and through the server's admin client."""

    def test_the_setting_starts_and_stops_the_page(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            app = Application(AppConfig(bind_port=0))
            hub = _hub(
                root, beamer_settings=app._beamer_settings, beamer_port=0, headless=True,
                server_settings=app._settings_payload, apply_server_settings=app._settings_update,
            )
            app._party, previous = hub, app._party
            app._party_role = lambda: "server"
            app._state.settings_store = SettingsStore(str(root / "settings.json"))
            app._state.user_settings = _defaults()
            app._state.platform_adapter = _Adapter()
            remote_admin = PartyClient(client_id=CLIENT, nickname="Admin", admin=False)
            hub.service.is_server_admin = lambda _client: True
            try:
                for switch in (
                    lambda value: app._settings_update({"beamer_view": value}),
                    lambda value: hub.service.perform(remote_admin, "server.settings_set",
                                                      {"settings": {"beamer_view": value}}),
                ):
                    self.assertTrue(switch(True)["ok"])
                    self.assertEqual("serving", hub.beamer_status()["state"])
                    port = hub._beamer.port
                    for path in ("/", "/data"):
                        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as response:
                            self.assertEqual(200, response.status)
                    self.assertTrue(switch(False)["ok"])
                    self.assertEqual("off", hub.beamer_status()["state"])
                    with self.assertRaises(OSError):
                        socket.create_connection(("127.0.0.1", port), timeout=1).close()
            finally:
                hub.close()
                previous.close()
                app._server.server_close()

    def test_an_older_server_is_not_sent_the_new_keys(self) -> None:
        script = (FRONTEND / "app" / "app.js").read_text(encoding="utf-8")
        self.assertIn("...(state.serverRemoteBeamer ? {", script)


class BeamerLifecycleTests(unittest.TestCase):
    def test_off_unless_switched_on_and_a_taken_port_leaves_the_party_running(self) -> None:
        with tempfile.TemporaryDirectory() as temp, socket.socket() as taken:
            taken.bind(("127.0.0.1", 0))
            taken.listen()
            enabled = [False]
            hub = _hub(Path(temp), beamer_settings=lambda: (enabled[0], ""), beamer_port=taken.getsockname()[1])
            try:
                hub.refresh("server")
                self.assertEqual({"state": "off", "url": ""}, hub.beamer_status())
                enabled[0] = True
                hub.refresh("server")
                self.assertEqual("failed", hub.beamer_status()["state"])
                self.assertEqual("serving", hub.status()["state"])
                enabled[0] = False
                hub.refresh("server")
                self.assertEqual("off", hub.beamer_status()["state"])
            finally:
                hub.close()

    def test_it_stops_when_the_machine_is_no_server_any_more(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            hub = _hub(Path(temp), beamer_settings=lambda: (True, ""), beamer_port=0)
            try:
                hub.refresh("server")
                self.assertEqual("serving", hub.beamer_status()["state"])
                hub.refresh("off")
                self.assertEqual("off", hub.beamer_status()["state"])
            finally:
                hub.close()

    def test_setting_defaults_off_and_takes_only_known_languages(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            store = SettingsStore(str(Path(temp) / "settings.json"))
            defaults = _defaults()
            self.assertFalse(defaults.beamer_view)
            merged = store.merge_and_validate(defaults, {"beamer_view": True, "beamer_language": "fr"})
            self.assertEqual((True, ""), (merged.beamer_view, merged.beamer_language))
            store.save(merged)
            self.assertTrue(store.load(defaults).beamer_view)

    def test_the_switch_saves_itself_in_a_section_the_save_button_ignores(self) -> None:
        script = (FRONTEND / "app" / "app.js").read_text(encoding="utf-8")
        self.assertIn('getElementById("beamer-settings")?.addEventListener("change"', script)
        self.assertIn('apiPost("/settings", {\n        beamer_view:', script)


if __name__ == "__main__":
    unittest.main()
