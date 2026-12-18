"""Client debugging switched on from the server (LLNG-409)."""

from __future__ import annotations

import logging
import shutil
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from src.core.party import trace as T
from src.core.party.events import PartyEventBus
from src.core.party.hub import PartyHub
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.service import PartyService

ADMIN_ID = "-".join(["AAAAAAA"] * 8)
CLIENT_ID = "-".join(["BBBBBBB"] * 8)
APP = Path("src/frontend/app")


def _server() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class ServerSideTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        registry = PartyClientRegistry(None, admin_identity=_server)
        registry.issue(CLIENT_ID)
        registry.set_nickname(CLIENT_ID, "Bea / Win 11")
        self.client = registry.get(CLIENT_ID)
        self.service = PartyService(registry, PartyEventBus(), admin_identity=_server)
        self.addCleanup(self.service.bus.close)
        self.trace = T.PartyTrace(self.service, self.tmp, wall=lambda: 0.0)

    def act(self, client, name, **payload) -> dict:
        return self.service.perform(client, name, payload)

    def test_only_the_server_side_switches_and_everyone_hears_it(self) -> None:
        self.assertEqual(self.act(self.client, "debug.set", enabled=True)["message"], "party_manager_required")
        self.assertEqual(self.act(_server(), "debug.set", enabled="yes")["message"], "party_action_invalid")
        seq = self.service.bus.head
        self.assertTrue(self.act(_server(), "debug.set", enabled=True)["ok"])
        self.act(_server(), "debug.set", enabled=True)
        events = [event for event in self.service.bus.wait(seq, 0) if event.type == "debug.state"]
        self.assertEqual([event.data for event in events], [{"enabled": True}], "told once")
        state = self.act(self.client, "debug.state")
        self.assertEqual((state["enabled"], state["can_manage"], "folder" in state), (True, False, False))
        self.assertIn("party-debug", self.act(_server(), "debug.state")["folder"])

    def test_lines_go_to_one_file_per_device_only_while_switched_on(self) -> None:
        self.assertEqual(self.act(self.client, "debug.report", lines=["early"])["enabled"], False)
        self.assertEqual(self.trace.files(), [])
        self.act(_server(), "debug.set", enabled=True)
        self.assertTrue(self.act(self.client, "debug.report", lines=["one", "two\nforged line", "x" * 1000])["ok"])
        files = self.trace.files()
        self.assertEqual([item["name"] for item in files], ["BBBBBBBB-Bea_Win_11.log"])
        lines = (self.tmp / "party-debug" / files[0]["name"]).read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 3, "a line break inside a line does not start a new one")
        self.assertTrue(lines[0].endswith(" one") and lines[1].endswith("two forged line"))
        self.assertLessEqual(len(lines[2]), T.MAX_LINE_CHARS + 20)
        for bad in ("text", [1], ["a"] * (T.MAX_REPORT_LINES + 1)):
            self.assertEqual(self.act(self.client, "debug.report", lines=bad)["message"], "party_action_invalid")
        self.assertEqual(self.act(_server(), "debug.state")["files"], files)

    def test_a_file_stops_growing_at_its_limit(self) -> None:
        self.act(_server(), "debug.set", enabled=True)
        with unittest.mock.patch.object(T, "MAX_FILE_BYTES", 200):
            for _ in range(6):
                self.assertTrue(self.act(self.client, "debug.report", lines=["y" * 60])["ok"])
        text = (self.tmp / "party-debug" / "BBBBBBBB-Bea_Win_11.log").read_text(encoding="utf-8")
        self.assertEqual(text.count("file_full"), 1)
        self.assertLess(len(text), 400)

    def test_the_probe_comes_back_as_an_event_for_that_device_only(self) -> None:
        self.assertEqual(self.act(self.client, "debug.echo", nonce="zz")["message"], "party_action_invalid")
        seq = self.service.bus.head
        self.assertEqual(self.act(self.client, "debug.echo", nonce="ab" * 8)["enabled"], False)
        self.assertEqual(self.service.bus.wait(seq, 0), [])
        self.act(_server(), "debug.set", enabled=True)
        self.act(self.client, "debug.echo", nonce="ab" * 8)
        event = [item for item in self.service.bus.wait(seq, 0) if item.type == "debug.echo"][0]
        self.assertEqual(event.data, {"nonce": "ab" * 8})
        self.assertTrue(event.visible_to(CLIENT_ID))
        self.assertFalse(event.visible_to(ADMIN_ID))


class CollectorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = 100.0
        self.sent: list[tuple[str, dict]] = []
        self.answer = {"ok": True, "message": "ok", "enabled": True}
        self.collector = T.TraceCollector(
            lambda name, payload: self.sent.append((name, payload)) or dict(self.answer),
            about=lambda: {"version": "1.2.3", "system": "Test OS 11"}, state=lambda: {"stream": "connected"},
            clock=lambda: self.now, wall=lambda: 3661.5, start_thread=False)
        self.addCleanup(self.collector.close)

    def lines(self) -> list[str]:
        self.sent.clear()
        self.collector.flush()
        return [line for _name, payload in self.sent for line in payload["lines"]]

    def test_nothing_is_collected_until_the_server_asks(self) -> None:
        self.collector.add("note", text="early")
        self.collector.action("chat.send", "server", 0.5, {"ok": True})
        self.assertEqual(self.lines(), [])
        self.collector.set_enabled(True)
        self.assertEqual(self.lines(), ["03661.500 start version=1.2.3 system=Test_OS_11"])

    def test_actions_log_lines_and_the_probe(self) -> None:
        self.collector.set_enabled(True)
        self.lines()
        self.collector.action("chat.send", "server", 0.0123, {"ok": True})
        self.collector.action("pulseball.input", "game_host", 0.004, {"ok": True})  # frequent and fast: left out
        self.collector.action("pulseball.input", "server", 0.25, {"ok": False, "message": "party_server_unreachable"})
        logging.getLogger("src.core.party.relay").warning("party_relay_stream_ended error=%s", "TimeoutError")
        self.collector.probe()
        self.now += 0.04
        self.collector.echoed(self.sent[-1][1]["nonce"])
        lines = self.lines()
        self.assertEqual(lines[0], "03661.500 action name=chat.send route=server ms=12.3 result=ok")
        self.assertEqual(lines[1], "03661.500 action name=pulseball.input route=server ms=250.0 result=party_server_unreachable")
        self.assertIn("log level=WARNING text=party_relay_stream_ended error=TimeoutError", lines[2])
        self.assertEqual(lines[3], "03661.500 state stream=connected")
        self.assertTrue(lines[4].startswith("03661.500 probe_answer nonce=") and lines[4].endswith("ms=0.0 result=ok"))
        self.assertTrue(lines[5].endswith("ms=40.0"), lines[5])
        # An echo that never arrives is reported with the next probe.
        self.collector.probe()
        self.now += T.PROBE_LOST_SECONDS + 1
        self.collector.probe()
        self.assertEqual(sum("probe_event_lost" in line for line in self.lines()), 1)

    def test_lines_are_kept_when_the_server_does_not_take_them_and_dropped_when_it_switched_off(self) -> None:
        self.collector.set_enabled(True)
        self.answer = {"ok": False, "message": "party_server_unreachable"}
        self.assertFalse(self.collector.flush())
        self.answer = {"ok": True, "message": "ok", "enabled": True}
        self.assertEqual(len(self.lines()), 1, "sent with the next try")
        self.collector.add("note", text="later")
        self.answer = {"ok": True, "message": "ok", "enabled": False}
        self.collector.flush()
        self.assertFalse(self.collector.enabled)
        self.assertNotIn(self.collector._tap, logging.getLogger("src.core.party").handlers)  # noqa: SLF001


class HubTests(unittest.TestCase):
    def test_the_window_reaches_the_collector_and_gets_its_echo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hub = PartyHub(Path(tmp), device_id=lambda: CLIENT_ID, nickname=lambda: "Bea")
            self.addCleanup(hub.close)
            hub._role = "client"  # noqa: SLF001 - no server needed
            self.assertIs(hub.status()["debug"], False)
            self.assertIs(hub.action({"type": "local.debug_ping", "payload": {"nonce": "n1"}})["enabled"], False)
            hub.tracer.set_enabled(True)
            seq = hub.local_bus.head
            self.assertIs(hub.action({"type": "local.debug_ping", "payload": {"nonce": "n1"}})["enabled"], True)
            self.assertEqual([event.data for event in hub.local_bus.wait(seq, 0) if event.type == "debug.local_echo"], [{"nonce": "n1"}])
            self.assertTrue(hub.action({"type": "local.debug_log", "payload": {"lines": ["actions n=3", "x\ny"]}})["ok"])
            self.assertEqual(hub.action({"type": "local.debug_log", "payload": {"lines": "no"}})["message"], "party_action_invalid")
            collected = list(hub.tracer._lines)  # noqa: SLF001
            self.assertTrue(any(line.endswith("window text=actions n=3") for line in collected), collected)
            self.assertIs(hub.status()["debug"], True)
            # The server's events switch it and feed the probe.
            hub.local_bus.publish("debug.state", {"enabled": False})
            for _ in range(100):
                if not hub.tracer.enabled:
                    break
                __import__("time").sleep(0.05)
            self.assertFalse(hub.tracer.enabled)


WINDOW_SCRIPT = r"""
const assert = require("assert");
const D = require(process.argv[1]);
let time = 1000;
const sent = [];
const debug = D.create({ now: () => time, about: () => "agent=Test", send: (lines) => { sent.push(lines); }, ping: async () => { time += 30; return { enabled: true }; } });
debug.action("chat.send", 500, true);
debug.timerTick();
assert.deepStrictEqual(debug.summary().length, 1, "nothing but the page line while it is off");
debug.setEnabled(true);
debug.action("chat.send", 12, true);
debug.action("pulseball.input", 480, true);
debug.action("pulseball.input", 20, false);
debug.skippedPoll();
debug.timerTick(); time += D.TIMER_MS + 900; debug.timerTick();
(async () => {
  await debug.report("n1");
  time += 45;
  debug.echoed("n1");
  debug.echoed("unknown");
  const lines = sent[0];
  assert.strictEqual(lines[0], "start agent=Test");
  assert.strictEqual(lines[1], "probe_answer ms=30");
  assert.strictEqual(lines[2], "actions n=3 avg_ms=171 max_ms=480 slow=pulseball.input:480,pulseball.input:20:failed");
  assert.strictEqual(lines[3], "page timer_late_ms=900 polls_skipped=1");
  assert.deepStrictEqual(debug.summary(), ["probe_event ms=75", "page timer_late_ms=0 polls_skipped=0"]);
  // The launcher says the server switched it off.
  const off = D.create({ now: () => time, send: () => { throw new Error("must not send"); }, ping: async () => ({ enabled: false }) });
  off.setEnabled(true);
  await off.report("n2");
  assert.strictEqual(off.isEnabled(), false);
})().catch((error) => { console.error(error); process.exit(1); });
"""


class WindowTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
    def test_what_the_window_measures(self) -> None:
        result = subprocess.run(["node", "-e", WINDOW_SCRIPT, str((APP / "party-debug.js").resolve())],
                                capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_wiring_and_timers_that_do_not_pile_up(self) -> None:
        html = (APP / "index.html").read_text(encoding="utf-8")
        app_js = (APP / "app.js").read_text(encoding="utf-8")
        self.assertLess(html.index('src="/app/party-debug.js"'), html.index('src="/app/app.js"'))
        self.assertIn('id="diag-debug-toggle"', html)
        self.assertIn('partyDebug.setEnabled(payload.role === "client" && payload.debug === true);', app_js)
        # LLNG-408: every repeated request skips its turn while the last one is still out.
        timers = app_js.split("    refreshLanPartyStatus().catch(() => {});\n\n", 1)[1].split("bootstrap().catch", 1)[0]
        for name in ("sync", "catalog", "install", "update", "site", "schedule"):
            self.assertIn(f'window.setInterval(() => pollOnce("{name}", ', timers)
        # LLNG-471: busy tiles, only while the start view is open.
        self.assertIn('if (state.activeTab === "home") pollOnce("tile", refreshBusyTile);', timers)
        # LLNG-415: the log only while its view is shown, still guarded.
        self.assertIn('if (logsViewVisible()) pollOnce("logs", loadLogs);', timers)
        self.assertEqual(timers.count("window.setInterval("), 10, "eight guarded requests and the two debugging timers")
        self.assertIn('apiGet("/sync/status", { timeoutMs: POLL_TIMEOUT_MS })', app_js)


if __name__ == "__main__":
    unittest.main()
