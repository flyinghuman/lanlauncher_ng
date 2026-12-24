"""The network boot section of the Tools tab, run under Node (ADR-0008)."""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from src.core.service.app import Application
from src.core.config.loader import AppConfig

REPO_ROOT = Path(__file__).resolve().parents[2]
NETBOOT_JS = REPO_ROOT / "src" / "frontend" / "app" / "netboot-ui.js"


def _node(script: str):
    result = subprocess.run(["node", "-"], input=script, check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class NetbootUiTests(unittest.TestCase):
    def test_the_form_sends_only_the_fields_of_its_dhcp_mode(self) -> None:
        out = _node(
            f"""
const ui = require({json.dumps(str(NETBOOT_JS))});
const base = {{ image_id: "img", interface: "eth0", dhcp_range_start: " 10.0.0.2 ", dhcp_range_end: "10.0.0.9", dhcp_gateway: "10.0.0.1", dns_enabled: true }};
console.log(JSON.stringify([ui.payloadFromForm({{ ...base, dhcp_mode: "proxy", dns_records: [{{ name: " nas ", address: "10.0.0.2" }}, {{ name: "", address: "" }}] }}), ui.payloadFromForm({{ ...base, dhcp_mode: "full" }})]));
"""
        )
        proxy, full = out
        self.assertNotIn("dhcp_range_start", proxy)
        self.assertEqual(proxy["dhcp_mode"], "proxy")
        self.assertEqual(full["dhcp_range_start"], "10.0.0.2")
        self.assertEqual(full["dhcp_lease"], "12h")
        self.assertEqual(proxy["dns_records"], [{"name": "nas", "address": "10.0.0.2"}])
        self.assertEqual(full["dns_records"], [])

    def test_status_text_and_progress(self) -> None:
        out = _node(
            f"""
const ui = require({json.dumps(str(NETBOOT_JS))});
console.log(JSON.stringify([
  ui.statusKey({{ supported: false }}),
  ui.statusKey({{ supported: true, running: true }}),
  ui.statusKey({{ supported: true, running: true, boot: false }}),
  ui.statusKey({{ supported: true, running: true, boot: false, dhcp_blocked: true }}),
  ui.statusKey({{ supported: true, running: false, error: "netboot_privileges_missing" }}),
  ui.statusKey({{ supported: true, enabled: true }}),
  ui.statusKey({{ supported: true }}),
  ui.clientProgress({{ files: {{ a: {{ sent: 25, total: 100 }}, script: {{ sent: 1, total: 1 }} }} }}),
  ui.clientProgress({{}}),
]));
"""
        )
        self.assertEqual(
            out,
            [
                "netboot.status_unsupported",
                "netboot.status_running",
                "netboot.status_services",
                "netboot.status_dhcp_blocked",
                "netboot.error.privileges_missing",
                "netboot.status_starting",
                "netboot.status_stopped",
                25,
                0,
            ],
        )

    def test_console_lines_are_merged_by_sequence_and_system_lines_are_translated(self) -> None:
        out = _node(
            f"""
const ui = require({json.dumps(str(NETBOOT_JS))});
const t = (key, fallback) => (key === "netboot.error.privileges_missing" ? "NO RIGHTS" : fallback);
const lines = ui.mergeEvents([{{ seq: 1 }}, {{ seq: 2 }}], [{{ seq: 2 }}, {{ seq: 3 }}]);
const many = ui.mergeEvents([], Array.from({{ length: 500 }}, (_, i) => ({{ seq: i + 1 }})));
console.log(JSON.stringify([
  lines.map((l) => l.seq), many.length, many[0].seq,
  ui.consoleText({{ kind: "dns", text: "A games.lan", client: "10.0.0.7" }}, t),
  ui.consoleText({{ kind: "system", text: "sys_started", client: "10.0.0.1" }}, t),
  ui.consoleText({{ kind: "system", text: "sys_start_failed:netboot_privileges_missing" }}, t),
]));
"""
        )
        self.assertEqual(out[0], [1, 2, 3])
        self.assertEqual((out[1], out[2]), (400, 101))
        self.assertEqual(out[3], "10.0.0.7  A games.lan")
        self.assertEqual(out[4], "Network boot started on 10.0.0.1")
        self.assertEqual(out[5], "Start failed: NO RIGHTS")

    def test_typed_settings_are_saved_before_an_action_reloads_the_form(self) -> None:
        source = Path("src/frontend/app/netboot-ui.js").read_text(encoding="utf-8")
        self.assertIn('if (action === "start-with-form" || (ui.dirty && (action === "download" || action === "delete-lease")))', source)

    def test_console_and_remote_texts_exist_in_both_languages(self) -> None:
        for lang in ("en", "de"):
            text = (REPO_ROOT / "src/frontend/app/locales" / lang / "ui.json").read_text(encoding="utf-8-sig")
            for key in ("netboot.console.title", "netboot.console.sys_started", "netboot.console.empty", "status.error_party_netboot_call_unknown"):
                self.assertIn(f'"{key}"', text, (lang, key))

    def test_every_error_the_backend_names_has_a_text(self) -> None:
        keys = {
            line.split('"')[1]
            for line in (REPO_ROOT / "src/frontend/app/locales/en/ui.json").read_text(encoding="utf-8-sig").splitlines()
            if line.strip().startswith('"netboot.error.')
        }
        source = "".join(
            (REPO_ROOT / "src/core/netboot" / name).read_text(encoding="utf-8")
            for name in ("config.py", "service.py", "image.py")
        )
        import re

        named = set(re.findall(r'"netboot_([a-z_]+)"', source)) | {"unsupported", "lan_server_mode_required", "not_found"}
        # invalid_* keys are built from the setting name in config.py
        named |= {f"invalid_{name}" for name in ("interface", "dhcp_mode", "dhcp_lease", "dns_name", "dns_upstream", "http_port", "image", "dhcp_range", "dhcp_gateway", "dns_record")}
        missing = {name for name in named if f"netboot.error.{name}" not in keys}
        self.assertFalse(missing, missing)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class NetbootServiceChipTests(unittest.TestCase):
    def test_each_service_says_whether_it_runs(self) -> None:
        out = _node(
            f"""
const ui = require({json.dumps(str(NETBOOT_JS))});
const full = {{ dns_enabled: true, dhcp_mode: "full" }};
console.log(JSON.stringify([
  ui.serviceStates({{ running: true, boot: true, settings: full }}),
  ui.serviceStates({{ running: true, boot: false, dhcp_blocked: true, settings: full }}),
  ui.serviceStates({{ running: true, boot: true, settings: {{ dns_enabled: false, dhcp_mode: "proxy" }} }}),
  ui.serviceStates({{ running: false, error: "netboot_dhcp_conflict", settings: full }}),
  ui.consoleText({{ kind: "system", text: "sys_dhcp_other", client: "10.0.0.9" }}, (_key, fallback) => fallback),
]));
"""
        )
        running, blocked, proxy, stopped, line = out
        self.assertEqual(running, {"dns": "active", "dhcp": "active", "boot": "active"})
        self.assertEqual(blocked, {"dns": "active", "dhcp": "blocked", "boot": "blocked"})
        self.assertEqual(proxy, {"dns": "off", "dhcp": "router", "boot": "active"})
        self.assertEqual(stopped, {"dns": "off", "dhcp": "blocked", "boot": "blocked"})
        self.assertIn("10.0.0.9", line)


class NetbootApiTests(unittest.TestCase):
    def test_netboot_is_only_for_the_server_mode(self) -> None:
        app = Application(AppConfig(bind_port=0))
        try:
            with patch.object(app, "_lan_mode", return_value="client"):
                self.assertEqual(app._netboot_call("GET", "state", {})["message"], "lan_server_mode_required")  # noqa: SLF001
            with patch.object(app, "_lan_mode", return_value="server"):
                state = app._netboot_call("GET", "state", {})  # noqa: SLF001
                self.assertTrue(state["ok"])
                self.assertIn("privileges", state["state"])
                self.assertEqual(app._netboot_call("POST", "bogus", {})["message"], "not_found")  # noqa: SLF001
        finally:
            app._server.server_close()  # noqa: SLF001


if __name__ == "__main__":
    unittest.main()
