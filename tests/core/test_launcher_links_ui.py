"""The LAN links menu in the header only shows when there is a link to choose."""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class LauncherLinksTests(unittest.TestCase):
    def test_the_menu_is_hidden_without_a_usable_link(self) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  function renderLauncherLinksDropdown")
        end = source.index("  async function apiGet", start)
        script = r'''
const assert = require("assert");
const state = {};
const t = (key) => key;
const document = {createElement: () => ({})};
const el = {topLinksSelect: {children: [], set innerHTML(_) {this.children = [];}, append(item) {this.children.push(item);}}};
''' + source[start:end] + r'''
for (const [site, hidden] of [[null, true], [{links: []}, true], [{links: [{label: "Empty", url: " "}]}, true],
    [{links: [{label: "Wiki", url: "http://wiki.lan"}]}, false]]) {
  state.launcherSite = site;
  renderLauncherLinksDropdown();
  assert.equal(el.topLinksSelect.hidden, hidden, JSON.stringify(site));
}
'''
        subprocess.run(["node", "-"], input=script, check=True, text=True, capture_output=True)
        page = Path("src/frontend/app/index.html").read_text(encoding="utf-8")
        self.assertIn('id="top-links-select" aria-label="LAN links" hidden', page)
