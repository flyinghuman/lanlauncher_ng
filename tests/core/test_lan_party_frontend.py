"""Exercise the LAN party status text without a browser dependency (LLNG-338)."""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path


class LanPartyFrontendStaticTests(unittest.TestCase):
    def test_status_element_and_event_subscription_are_wired(self) -> None:
        html = Path("src/frontend/app/index.html").read_text(encoding="utf-8")
        app_js = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        self.assertIn('id="lan-party-status"', html)
        self.assertIn('new EventSource("/party/events")', app_js)
        self.assertIn('apiGet("/party/status")', app_js)
        self.assertIn("function onPartyEvent(type, handler)", app_js)


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class LanPartyFrontendTests(unittest.TestCase):
    def test_status_text_for_each_role_and_state(self) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  function lanPartyStatusText(party)")
        end = source.index("  function renderLanPartyStatus()", start)
        script = r'''
const assert = require("assert");
const t = (_key, fallback) => fallback;
const providerErrorLabel = (key) => `label:${key}`;
''' + source[start:end] + r'''
assert.equal(lanPartyStatusText({role: "off"}), "");
assert.equal(
  lanPartyStatusText({role: "server", state: "serving", port: 28385, clients: [{online: true}, {online: false}, {online: true}]}),
  "LAN party: hosting on port 28385, 2 online.",
);
assert.equal(
  lanPartyStatusText({role: "server", state: "failed", last_error: "party_listener_unavailable"}),
  "LAN party: the listener could not start. (label:party_listener_unavailable)",
);
assert.equal(
  lanPartyStatusText({role: "client", state: "connected", server: "10.0.0.2", client: {nickname: "Neo"}}),
  "LAN party: connected to 10.0.0.2 as Neo.",
);
assert.equal(
  lanPartyStatusText({role: "client", state: "connected", server: "10.0.0.2", client: {nickname: "Neo"}, last_error: "party_nickname_taken"}),
  "LAN party: connected to 10.0.0.2 as Neo. (label:party_nickname_taken)",
);
assert.match(lanPartyStatusText({role: "client", state: "unauthorized"}), /Pair with the server again/);
assert.match(lanPartyStatusText({role: "client", state: "connecting", server: "10.0.0.2"}), /connecting to 10\.0\.0\.2/);
assert.match(lanPartyStatusText({role: "client", state: "disabled"}), /not paired yet/);
'''
        result = subprocess.run(
            ["node", "-e", script], capture_output=True, text=True, timeout=30, check=False
        )
        self.assertEqual(result.returncode, 0, result.stderr)
