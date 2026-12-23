"""The list of available games follows the server's catalog (LLNG-590)."""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace

from src.core.config.loader import AppConfig
from src.core.service.app import Application


class ServerCatalogPushTests(unittest.TestCase):
    def test_a_change_of_the_games_is_announced_once(self) -> None:
        app = Application(AppConfig(bind_port=0))
        events: list[str] = []
        games = [{"game_id": "a", "title_en": "A", "title_de": "A"}]
        try:
            party = SimpleNamespace(role="server", service=SimpleNamespace(
                bus=SimpleNamespace(publish=lambda name, _data: events.append(name))))
            real, app._party = app._party, party  # noqa: SLF001
            app._lan_server_assets_read = lambda: list(games)  # noqa: SLF001

            def tick() -> None:
                app._server_catalog_next = 0.0  # noqa: SLF001
                app._server_catalog_tick()  # noqa: SLF001

            tick()
            tick()
            self.assertEqual(events, ["server.catalog_changed"])
            games.append({"game_id": "b", "title_en": "B", "title_de": "B"})
            tick()
            self.assertEqual(len(events), 2)
            party.role = "client"
            games.pop()
            tick()
            self.assertEqual(len(events), 2)
            app._party = real  # noqa: SLF001
        finally:
            # The server was never started, so it is only closed: stop() would wait for its loop.
            app._server.server_close()  # noqa: SLF001

    def test_the_page_loads_the_list_again(self) -> None:
        page = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        self.assertIn('for (const type of ["server.catalog_changed", "party.resync"])', page)
        self.assertIn("async function refreshLanServerAssets()", page)


    @unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
    def test_unsaved_ticks_survive_the_new_list(self) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  async function refreshLanServerAssets")
        end = source.index("  // The search only hides rows", start)
        script = r'''
const assert = require("assert");
let dirty = false, shown = null;
const state = {lanServerSettings: {settings: {disable_games: ["b"]}, assets: []}};
const currentLanMode = () => "client", netbootRemote = () => true, serverKey = () => "remote:x";
const serverApi = async () => ({result: {ok: true, assets: [{game_id: "a"}, {game_id: "b"}, {game_id: "c"}]}});
const apiGet = () => null;
const boxes = [{dataset: {gameId: "a"}, checked: false}, {dataset: {gameId: "b"}, checked: false}];
const el = {lanServerAssetsList: {querySelectorAll: () => boxes}};
const document = {getElementById: () => ({classList: {contains: () => dirty}})};
const renderLanServerAssets = (disabled) => { shown = [...disabled].sort(); };
''' + source[start:end] + r'''
(async () => {
  await refreshLanServerAssets();
  assert.deepEqual(shown, ["b"]);
  dirty = true;
  await refreshLanServerAssets();
  assert.deepEqual(shown, ["a", "b"]);
  assert.equal(state.lanServerSettings.assets.length, 3);
})().catch((error) => { console.error(error); process.exit(1); });
'''
        subprocess.run(["node", "-"], input=script, check=True, text=True, capture_output=True)


    @unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
    def test_the_mode_hint_follows_pairing_without_a_code(self) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  function renderLanModeHint")
        end = source.index("  // Exactly one server answered", start)
        script = r'''
const assert = require("assert");
const el = {lanModeHint: {}, lanPairOpen: {checked: false}, lanPairServerSection: {hidden: false}};
const t = (key) => key;
''' + source[start:end] + r'''
for (const [checked, hidden, key] of [[false, false, "settings.lan_mode_hint"], [true, false, "settings.lan_mode_hint_open"],
    [true, true, "settings.lan_mode_hint"]]) {
  el.lanPairOpen.checked = checked;
  el.lanPairServerSection.hidden = hidden;
  renderLanModeHint();
  assert.equal(el.lanModeHint.textContent, key);
}
'''
        subprocess.run(["node", "-"], input=script, check=True, text=True, capture_output=True)


if __name__ == "__main__":
    unittest.main()
