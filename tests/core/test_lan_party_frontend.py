"""Exercise the LAN party status text without a browser dependency (LLNG-338)."""

from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path


class LanPartyFrontendStaticTests(unittest.TestCase):
    def test_status_element_and_event_subscription_are_wired(self) -> None:
        html = Path("src/frontend/app/index.html").read_text(encoding="utf-8")
        app_js = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        self.assertIn('id="lan-party-status"', html)
        self.assertIn('const PARTY_STREAM = "/party/events";', app_js)
        self.assertIn('const PARTY_GAME_STREAM = "/party/game-events";', app_js)
        self.assertIn("new EventSource(PARTY_STREAM)", app_js)
        # LLNG-415: minigame events and party actions use the window's WebSocket.
        self.assertIn('<script src="/app/party-socket.js"></script>', html)
        self.assertLess(html.index("party-socket.js"), html.index("/app/app.js"))
        self.assertIn("/party/ws`", app_js)
        self.assertIn("const response = await partyPost(type, payload);", app_js)
        self.assertIn('apiGet("/party/status")', app_js)
        self.assertIn("function onPartyEvent(type, handler)", app_js)

    def test_every_tab_button_is_wired_to_set_active_tab(self) -> None:
        # Regression: the Food tab button existed but had no click handler (LLNG-340).
        html = Path("src/frontend/app/index.html").read_text(encoding="utf-8")
        app_js = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        tabs = re.findall(r'id="tab-([a-z]+)-btn"', html)
        self.assertIn("food", tabs)
        for tab in tabs:
            with self.subTest(tab=tab):
                self.assertRegex(
                    app_js,
                    rf'el\.tab{tab.capitalize()}Btn\.addEventListener\("click", \(\) =>\s*setActiveTab\("{tab}"\)',
                )


class PartyAdminFrontendStaticTests(unittest.TestCase):
    def test_login_and_server_password_controls_are_wired(self) -> None:
        html = Path("src/frontend/app/index.html").read_text(encoding="utf-8")
        app_js = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        for element in ("party-admin-box", "party-admin-password", "party-admin-logout",
                        "lan-party-admin-password", "lan-party-admin-save", "lan-party-admin-remove"):
            self.assertIn(f'id="{element}"', html)
            self.assertIn(f'"{element}"', app_js)
        # LLNG-539: the admin part is a section of the LAN server settings, always visible, apart from the food password.
        box = html.split('id="party-admin-box"', 1)[1].split('id="party-manage"', 1)[0]
        self.assertNotIn("<details", box)
        server = html.split('data-settings-category="server"', 1)[1].split('data-settings-category="advanced"', 1)[0]
        self.assertIn('id="party-admin-box"', server)
        # The available games and the kids list sit side by side, each with a search field.
        lists = server.split('id="game-lists-section"', 1)[1]
        for element in ("lan-server-assets-block", "lan-server-assets-search", "kids-games", "kids-games-search"):
            self.assertIn(f'id="{element}"', lists)
        self.assertIn('id="party-admin-password"', box)
        self.assertNotIn("food-login-password", box)
        self.assertIn('box.hidden = role !== "client" && role !== "server";', app_js)
        self.assertIn("bindPartyAdminEvents();", app_js)
        self.assertIn('partyAction("admin.login"', app_js)
        for element in ("party-manage", "party-limits-quota", "party-limits-save", "party-devices",
                        "files-filter-uploader", "files-filter-name"):
            self.assertIn(f'id="{element}"', html)
        self.assertIn('partyAction("identity.block"', app_js)
        # A hidden, filtered-out file must never be part of "select all".
        self.assertIn("visibleFiles().filter((file) => file.can_delete).map", app_js)


class SharedFilesFrontendStaticTests(unittest.TestCase):
    def test_tab_drop_zone_and_batch_controls_are_wired(self) -> None:
        html = Path("src/frontend/app/index.html").read_text(encoding="utf-8")
        app_js = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        for element in ("files-drop-zone", "files-input", "files-select-all", "files-delete-selected"):
            self.assertIn(f'id="{element}"', html)
        self.assertIn('addEventListener("drop", onFilesDropped)', app_js)
        self.assertIn('setRequestHeader("X-LLNG-Upload", "1")', app_js)
        self.assertIn("bindFilesEvents();", app_js)


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class InfoPageMarkdownTests(unittest.TestCase):
    def test_markdown_builds_elements_and_never_parses_html(self) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  const MARKDOWN_INLINE")
        end = source.index("  const PAGES_STATIC_TEXT", start)
        self.assertNotIn("innerHTML", source[start:end])
        script = r'''
const assert = require("assert");
class Node {
  constructor(tag, text) { this.tag = tag; this.children = []; this.text = text; }
  append(...items) { this.children.push(...items); }
  replaceChildren() { this.children = []; }
  set textContent(value) { this.children = [new Node("#text", String(value))]; }
}
const document = { createElement: (tag) => new Node(tag), createTextNode: (text) => new Node("#text", text) };
''' + source[start:end] + r'''
const dump = (node) => node.tag === "#text" ? node.text
  : `<${node.tag}${node.href ? ` href=${node.href} target=${node.target}` : ""}>${node.children.map(dump).join("")}</${node.tag}>`;
const render = (text) => { const root = new Node("div"); renderMarkdown(root, text); return root.children.map(dump).join(""); };
assert.equal(render("# Netz\n## IPs"), "<h3>Netz</h3><h4>IPs</h4>");
assert.equal(render("SSID: **LAN**\nKey: `a*b*c`"), "<p>SSID: <strong>LAN</strong><br></br>Key: <code>a*b*c</code></p>");
assert.equal(render("- a\n- *b*\n1. c"), "<ul><li>a</li><li><em>b</em></li></ul><ol><li>c</li></ol>");
assert.equal(render("| Host | IP |\n|---|---|\n| ts | 10.0.0.2 |"),
  "<table><tr><th>Host</th><th>IP</th></tr><tr><td>ts</td><td>10.0.0.2</td></tr></table>");
assert.equal(render("```\n<b>x</b>\n```"), "<pre><b>x</b></pre>");
assert.equal(render("> Ruhe\n> ab 3\n---"), "<blockquote>Ruhe<br></br>ab 3</blockquote><hr></hr>");
assert.equal(render("Siehe http://10.0.0.2:8080/x."), "<p>Siehe <a href=http://10.0.0.2:8080/x target=_blank>http://10.0.0.2:8080/x</a>.</p>");
assert.equal(render("[Plan](https://example.org/p)"), "<p><a href=https://example.org/p target=_blank>Plan</a></p>");
// HTML stays literal text and dangerous schemes never become links.
const html = new Node("div");
renderMarkdown(html, "<img src=x onerror=alert(1)>");
assert.deepEqual(html.children.map((c) => c.tag), ["p"]);
assert.deepEqual(html.children[0].children.map((c) => c.tag), ["#text"]);
for (const url of ["javascript:alert(1)", "data:text/html,x", "file:///etc/passwd", "//evil.example"]) {
  assert.ok(!render(`[x](${url})`).includes("<a "), url);
}
// Odd input terminates.
for (const odd of ["|", "|\n|", "**", "[](", "# ", "-", "> "]) render(odd);
'''
        result = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class DetailServerButtonFrontendTests(unittest.TestCase):
    """LLNG-544: the server button appears when the install finishes, without reselecting."""

    def test_server_start_is_read_again_when_the_install_state_changes(self) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  async function refreshSelectedGameServerStart(gameId) {")
        end = source.index("  async function loadSelectedGameSyncStatus() {", start)
        script = r'''
const assert = require("assert");
const state = { selectedGameId: "bar", selectedGameStatus: { server_start_exists: false } };
let answer = { result: { details: { server_start_exists: true } } };
let fail = false;
const apiGet = async (path) => { if (fail) throw new Error("x"); apiGet.last = path; return answer; };
''' + source[start:end] + r'''
(async () => {
  await refreshSelectedGameServerStart("bar");
  assert.equal(state.selectedGameStatus.server_start_exists, true);
  assert.equal(apiGet.last, "/catalog/games/bar/status-local");
  // Another game was selected while the request ran: its state stays untouched.
  state.selectedGameId = "other"; state.selectedGameStatus.server_start_exists = false;
  await refreshSelectedGameServerStart("bar");
  assert.equal(state.selectedGameStatus.server_start_exists, false);
  // A failed request hides the button instead of keeping a stale one.
  state.selectedGameId = "bar"; state.selectedGameStatus.server_start_exists = true; fail = true;
  await refreshSelectedGameServerStart("bar");
  assert.equal(state.selectedGameStatus.server_start_exists, false);
})().catch((e) => { console.error(e); process.exit(1); });
'''
        result = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_install_state_change_refreshes_the_server_button(self) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  async function loadSelectedGameSyncStatus() {")
        body = source[start:source.index("\n  }\n", start)]
        changed = body.index("previousInstallState !== state.selectedGame.install_state")
        self.assertIn("await refreshSelectedGameServerStart(state.selectedGameId);", body[changed:])
        self.assertLess(changed, body.index("await refreshSelectedGameServerStart("))
        # The detail view reads it through the same helper.
        self.assertIn("await refreshSelectedGameServerStart(gameId);", source)


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class SharedFilesFrontendTests(unittest.TestCase):
    def test_rate_limited_upload_check_is_retried_but_other_errors_are_not(self) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  async function checkSharedUpload(entry)")
        end = source.index("  async function runSharedUploads()", start)
        script = r'''
const assert = require("assert");
const window = { setTimeout: (resolve) => resolve() };
let calls = 0;
let failures = [];
const partyAction = async () => { calls += 1; const key = failures.shift(); if (key) throw new Error(key); };
''' + source[start:end] + r'''
(async () => {
  const entry = { name: "a", file: { size: 1 } };
  failures = ["party_rate_limited", "party_rate_limited"];
  await checkSharedUpload(entry);
  assert.equal(calls, 3);
  calls = 0; failures = ["party_files_quota_exceeded"];
  await assert.rejects(checkSharedUpload(entry), /quota/);
  assert.equal(calls, 1);
  calls = 0; failures = Array(20).fill("party_rate_limited");
  await assert.rejects(checkSharedUpload(entry), /rate_limited/);
  assert.equal(calls, 10);
})().catch((error) => { console.error(error); process.exit(1); });
'''
        result = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class SharedFileFolderFrontendTests(unittest.TestCase):
    def test_search_covers_all_folders_and_previews_decode_text_and_csv(self) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  function sharedFolders()")
        end = source.index("  function openFilesFolder(id)", start)
        preview_start = source.index("  const PREVIEW_IMAGE_TYPES")
        preview_end = source.index("  async function readPreviewBytes", preview_start)
        script = r'''
const assert = require("assert");
const t = (_key, fallback) => fallback;
const state = { locale: "de", filesFolder: "", filesFilter: { uploader: "", name: "" }, files: {
  folders: [{ id: "m", name: "Maps", parent: "" }, { id: "c", name: "CS Maps", parent: "m" }, { id: "l", name: "loop", parent: "l" }] } };
const files = [{ name: "readme.txt", folder: "", uploader_id: "a" }, { name: "de dust.bsp", folder: "c", uploader_id: "b" }];
const sharedFiles = () => files;
''' + source[start:end] + source[preview_start:preview_end] + r'''
const names = () => visibleFiles().map((file) => file.name);
assert.deepEqual(names(), ["readme.txt"]);
assert.deepEqual(visibleFolders().map((f) => f.name), ["Maps"]);
state.filesFolder = "c";
assert.deepEqual(names(), ["de dust.bsp"]);
assert.equal(folderLabel("c"), "Maps / CS Maps");
assert.ok(folderPath("l").length <= 10);
state.filesFilter.name = "dust DE";
assert.deepEqual(names(), ["de dust.bsp"]);
state.filesFilter.name = "maps";
assert.deepEqual(visibleFolders().map((f) => f.name), ["CS Maps", "Maps"]);
state.filesFilter = { uploader: "a", name: "" };
assert.deepEqual(names(), ["readme.txt"]);

assert.equal(CP437_HIGH.length, 128);
for (const [name, kind] of [["a.TXT", "text"], ["x.nfo", "text"], ["file_id.info", "text"], ["l.csv", "csv"], ["p.JPG", "image"]]) {
  assert.equal(previewKind(name).kind, kind, name);
}
// SVG and HTML can carry scripts and get no preview.
for (const name of ["a.svg", "a.html", "txt", "a.zip", "constructor.constructor"]) assert.equal(previewKind(name), null, name);
const bytes = (...values) => new Uint8Array(values);
assert.equal(decodePreviewText(bytes(0xc3, 0xa4), "txt", false), "ä");
assert.equal(decodePreviewText(bytes(0xe4), "txt", false), "ä");
assert.equal(decodePreviewText(bytes(0xdb, 0xc4, 0x84), "nfo", false), "█─ä");
assert.equal(decodePreviewText(bytes(0x61, 0xc3), "txt", true), "a");
assert.equal(decodePreviewText(bytes(0xff, 0xfe, 0x61, 0x00), "txt", false), "a");
assert.deepEqual(parseCsv("a;b\r\n\"x;1\";\"say \"\"hi\"\"\"\n"), [["a", "b"], ["x;1", 'say "hi"']]);
assert.deepEqual(parseCsv("a,b\n1,\"two\nlines\""), [["a", "b"], ["1", "two\nlines"]]);
assert.equal(parseCsv("x\n".repeat(500)).length, 200);
'''
        result = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class SeatPlanFrontendTests(unittest.TestCase):
    def test_drawing_toggles_one_seat_and_drops_those_outside(self) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  function seatLayout(")
        end = source.index("  function seatsEditing()", start)
        script = r'''
const assert = require("assert");
''' + source[start:end] + r'''
const data = { seats: [{ x: 0, y: 0 }, { x: 3, y: 1 }] };
assert.deepEqual(seatLayout(data, 4, 2, [1, 0]).seats, [[0, 0], [3, 1], [1, 0]]);
assert.deepEqual(seatLayout(data, 4, 2, [0, 0]).seats, [[3, 1]]);
assert.deepEqual(seatLayout(data, 2, 2).seats, [[0, 0]]);
'''
        result = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class JukeboxFrontendTests(unittest.TestCase):
    def test_the_player_follows_the_server_state(self) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  function jukeboxPlayerStep(")
        end = source.index("  function syncJukeboxPlayer()", start)
        script = r'''
const assert = require("assert");
''' + source[start:end] + r'''
const song = { id: "a", file_id: "f" };
const data = (current, queue = []) => ({ current, queue, paused: false });
assert.equal(jukeboxPlayerStep(data(song), false, "").type, "stop");
assert.equal(jukeboxPlayerStep(data(song), true, "").type, "load");
assert.equal(jukeboxPlayerStep(data(song), true, "a").type, "keep");
assert.deepEqual(jukeboxPlayerStep(data(null, [song]), true, ""), { type: "next", after: "" });
assert.equal(jukeboxPlayerStep(data(null), true, "a").type, "stop");
assert.equal(jukeboxPlayerStep({ ...data(null), random_ready: true }, true, "").type, "next");
assert.equal(jukeboxPlayerStep({ ...data(null), random_ready: true, paused: true }, true, "").type, "stop");
'''
        result = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class DownloadOverviewFrontendTests(unittest.TestCase):
    def test_search_and_everyone_filter(self) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  function filterDownloadGames(")
        end = source.index("  function renderDownloads()", start)
        script = r'''
const assert = require("assert");
''' + source[start:end] + r'''
const games = [{ title: "Counter-Strike", installed: ["a", "b"] }, { title: "Unreal Tournament", installed: ["a"] }];
assert.equal(filterDownloadGames(games, ["a", "b"], "", false).length, 2);
assert.deepEqual(filterDownloadGames(games, ["a", "b"], "", true).map((g) => g.title), ["Counter-Strike"]);
assert.deepEqual(filterDownloadGames(games, ["a", "b"], "tourn un", false).map((g) => g.title), ["Unreal Tournament"]);
'''
        result = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class StartupScreenFrontendTests(unittest.TestCase):
    def test_the_startup_screen_does_not_wait_for_slow_lists(self) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  async function loadSettings()")
        end = source.index("  async function loadLauncherSite()", start)
        script = r'''
const assert = require("assert");
let state, log;
const apiGet = async () => ({ settings: { platform: "windows", library_path_initialized: state.initialized } });
const hang = new Promise(() => {});
let drives;
const loadStorageLocations = () => { log.push("drives"); return drives; };
const loadExtraSyncItems = () => { log.push("extra"); return hang; };
const applyStaticText = () => log.push("shown");
const noop = () => {};
const applyTheme = noop, applySettingsToForm = noop, setActiveTab = noop, setActiveStatusProvider = noop,
  setActiveProviderTab = noop, renderTopProviderBadges = noop, renderStatusPanel = noop, refreshProviderPanel = noop,
  updateSettingsStorageControl = noop, updateWizardStorageControl = noop, waitForBackendReady = noop,
  fxEmit = noop, providerStateLabel = noop;
const t = (key, fallback) => fallback;
''' + source[start:end] + r'''
(async () => {
  state = { initialized: true, settings: {} }; log = []; drives = hang;
  await loadSettings();
  assert.deepEqual(log, ["shown", "drives", "extra"]);
  // The first-run wizard needs the drive letters before it appears.
  state = { initialized: false, settings: {} }; log = []; drives = Promise.resolve();
  await loadSettings();
  assert.deepEqual(log, ["drives", "shown", "extra"]);
})().catch((error) => { console.error(error); process.exit(1); });
'''
        result = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class TournamentFrontendTests(unittest.TestCase):
    def test_matches_are_grouped_into_bracket_columns_without_byes(self) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  function bracketSections(matches)")
        end = source.index("  function tournamentSectionTitle", start)
        script = r'''
const assert = require("assert");
''' + source[start:end] + r'''
const m = (id, bracket, round, status = "ready") => ({ id, bracket, round, status });
const sections = bracketSections([m("a", "w", 1, "bye"), m("b", "w", 1), m("c", "l", 1), m("d", "w", 2, "waiting"),
  m("e", "f", 1), m("f", "f", 2, "skipped")]);
assert.deepEqual(sections.map((s) => [s.bracket, s.rounds.map((r) => r.matches.map((x) => x.id))]),
  [["w", [["b"], ["d"]]], ["l", [["c"]]], ["f", [["e"]]]]);
'''
        result = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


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
assert.match(lanPartyStatusText({role: "client", state: "unauthorized"}), /pair with it again/);
assert.match(lanPartyStatusText({role: "client", state: "connecting", server: "10.0.0.2"}), /connecting to 10\.0\.0\.2/);
assert.match(lanPartyStatusText({role: "client", state: "disabled"}), /not paired yet/);
'''
        result = subprocess.run(
            ["node", "-"], input=script, capture_output=True, text=True, timeout=30, check=False
        )
        self.assertEqual(result.returncode, 0, result.stderr)


DOM_STUB = r'''
const partyDebug = {action() {}, setEnabled() {}, isEnabled: () => false, echoed() {}, skippedPoll() {}};
const assert = require("assert");
// HUD effects are not part of these tests (LLNG-380).
function fxEmit() {}
class Node {
  constructor(tag = "div") { this.tag = tag; this.children = []; this.textContent = ""; this.hidden = false; this.attrs = {}; this.listeners = {}; this.className = ""; this.disabled = false; this.value = ""; this.scrollTop = 0; this.scrollHeight = 100; this.clientHeight = 50; this.focused = false; this.style = {}; this.dataset = {};
    const self = this;
    this.classList = { set: new Set(), add(c) { this.set.add(c); }, toggle(c, on) { on ? this.set.add(c) : this.set.delete(c); }, contains(c) { return this.set.has(c); } };
  }
  append(...items) { for (const item of items) this.children.push(item); }
  replaceChildren() { this.children = []; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k]; }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  focus() { this.focused = true; }
  get text() { return [this.textContent, ...this.children.map((c) => (typeof c === "string" ? c : c.text))].join(" "); }
}
const document = { createElement: (tag) => new Node(tag), getElementById: () => null };
const store = {};
const localStorage = { setItem: (k, v) => { store[k] = v; }, getItem: (k) => store[k] ?? null };
const window = { setTimeout: (fn) => { fn(); return 1; } };
function clearTimeout() {}
const t = (_key, fallback) => fallback;
const providerErrorLabel = (key) => `label:${key}`;
const calls = [];
let actionResult = {ok: true};
async function apiPost(path, payload) { calls.push(payload); return {result: actionResult}; }
const partyPost = (type, payload) => apiPost("/party/action", { type, payload });
const listeners = {};
function onPartyEvent(type, fn) { (listeners[type] ||= []).push(fn); }
const el = {};
for (const key of ["partyDock","partyDockToggle","partyDockTitle","partyDockOnline","partyDockUnread","partyDockBody","partyLobbyTitle","partyLobbyList","partyChatTitle","partyChatList","partyChatForm","partyChatInput","partyChatSend","partyChatStatus","partyAnnounceSection","partyAnnounceTitle","partyAnnounceForm","partyAnnounceInput","partyAnnounceLevel","partyAnnounceSend","partyAnnounceStatus","partyAnnouncementPopup","partyAnnouncementTitle","partyAnnouncementMeta","partyAnnouncementText","partyAnnouncementClose","partyShareActivity","partyShareActivityLabel","partyLobbyStatus","partyVoteTitle","partyVoteBody","partyVoteForm","partyVoteGame","partyVoteAdd","partyVoteOptions","partyVoteDuration","partyVoteDurationLabel","partyVoteSubmit","partyVoteFormCancel","partyVoteNew","partyVoteStatus"]) el[key] = new Node();
window.setInterval = () => 7; window.clearInterval = () => {};
el.partyAnnouncementPopup.hidden = true;
const state = { locale: "en", party: {role: "client", state: "connected", client: {client_id: "ME"}}, partyChat: { messages: [], announcements: [], muted: [], selfMuted: false, lobby: [], unread: 0, loaded: false }, partyVote: { poll: null, ready: null, games: [], formOptions: [], formOpen: false }, partyDockOpen: false, playing: new Map() };
async function apiGet() { return {items: [{id: "openttd", title: "OpenTTD"}, {id: "ut", title: "UT"}, {id: "tw", title: "Teeworlds"}]}; }
'''


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class LanPartyDockTests(unittest.TestCase):
    def _run(self, body: str) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  // ---- LAN party dock: lobby, chat and announcements (LLNG-339) ----")
        end = source.index("  function renderLanServerSettingsVisibility()", start)
        script = DOM_STUB + source[start:end] + "\n(async () => {\n" + body + "\n})().catch((e) => { console.error(e); process.exit(1); });"
        result = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_dock_visibility_unread_dedupe_and_plain_text(self) -> None:
        self._run(r'''
renderPartyDock();
assert.equal(el.partyDock.hidden, false);
assert.equal(el.partyDockBody.hidden, true);
assert.equal(el.partyAnnounceSection.hidden, true);
const message = {id: "m1", client_id: "OTHER", nickname: "Neo", text: "<img src=x onerror=alert(1)>", ts: 0};
onPartyChatMessage(message);
onPartyChatMessage(message);
assert.equal(state.partyChat.messages.length, 1);
assert.equal(state.partyChat.unread, 1);
assert.equal(el.partyDockUnread.hidden, false);
const rendered = el.partyChatList.children[0];
assert.equal(rendered.children[2].textContent, "<img src=x onerror=alert(1)>");
onPartyChatMessage({id: "m2", client_id: "ME", nickname: "Me", text: "mine", ts: 0});
assert.equal(state.partyChat.unread, 1);
setPartyDockOpen(true);
assert.equal(state.partyChat.unread, 0);
assert.equal(el.partyDockBody.hidden, false);
assert.equal(el.partyDockToggle.getAttribute("aria-expanded"), "true");
assert.equal(store["llng.party_dock_open"], "1");
onPartyChatDeleted({id: "m1"});
assert.deepEqual(state.partyChat.messages.map((m) => m.id), ["m2"]);
// Clients get no delete buttons.
assert.equal(el.partyChatList.children[0].children.length, 3);
state.party = {role: "client", state: "connecting"};
renderPartyDock();
assert.equal(el.partyDock.hidden, true);
''')

    def test_lobby_mute_and_admin_controls(self) -> None:
        self._run(r'''
state.party = {role: "server", state: "serving", client: {client_id: "ADMIN"}};
state.partyChat.lobby = [
  {client_id: "B", nickname: "Zed", online: true, admin: false},
  {client_id: "ADMIN", nickname: "Host", online: true, admin: true},
  {client_id: "C", nickname: "Away", online: false, admin: false},
];
renderPartyLobby();
renderPartyDock();
assert.equal(el.partyDockOnline.textContent, "2 online");
assert.equal(el.partyAnnounceSection.hidden, false);
const items = el.partyLobbyList.children;
assert.equal(items.length, 2);
assert.equal(items[0].children[0].textContent, "Host");
assert.equal(items[0].classList.contains("is-self"), true);
const muteButton = items[1].children.find((c) => c.tag === "button");
muteButton.listeners.click[0]();
await new Promise((r) => setImmediate(r));
assert.deepEqual(calls.at(-1), {type: "chat.mute", payload: {client_id: "B", muted: true}});
onPartyChatMuted({client_id: "B", muted: true});
assert.match(el.partyLobbyList.children[1].text, /muted/);
onPartyChatMessage({id: "m1", client_id: "B", nickname: "Zed", text: "hi", ts: 0});
assert.equal(el.partyChatList.children[0].children.filter((c) => c.tag === "button").length, 1);

state.party = {role: "client", state: "connected", client: {client_id: "B"}};
onPartyChatMuted({client_id: "B", muted: true});
renderPartyDock();
assert.equal(el.partyChatInput.disabled, true);
assert.match(el.partyChatStatus.textContent, /muted/);
''')

    def test_announcements_queue_and_errors_show_localized_keys(self) -> None:
        self._run(r'''
onPartyAnnouncement({id: "a1", nickname: "Host", text: "Pizza", level: "important", ts: 0});
onPartyAnnouncement({id: "a2", nickname: "Host", text: "Finals", level: "info", ts: 0});
onPartyAnnouncement({id: "a1", nickname: "Host", text: "Pizza", level: "important", ts: 0});
assert.equal(el.partyAnnouncementPopup.hidden, false);
assert.equal(el.partyAnnouncementText.textContent, "Pizza");
assert.equal(el.partyAnnouncementTitle.textContent, "Important announcement");
assert.equal(el.partyAnnouncementClose.focused, true);
closePartyAnnouncement();
assert.equal(el.partyAnnouncementText.textContent, "Finals");
closePartyAnnouncement();
assert.equal(el.partyAnnouncementPopup.hidden, true);

el.partyChatInput.value = "  hello ";
actionResult = {ok: false, message: "party_chat_rate_limited"};
await submitPartyChat({preventDefault() {}});
assert.deepEqual(calls.at(-1), {type: "chat.send", payload: {text: "hello"}});
assert.equal(el.partyChatStatus.textContent, "label:party_chat_rate_limited");
assert.equal(el.partyChatInput.value, "  hello ");
actionResult = {ok: true, chat_message: {id: "x", client_id: "ME", nickname: "Me", text: "hello", ts: 0}};
await submitPartyChat({preventDefault() {}});
assert.equal(el.partyChatInput.value, "");
assert.equal(state.partyChat.messages.length, 1);
''')

    def test_lobby_shows_activity_and_join_for_others_only(self) -> None:
        self._run(r'''
state.partyChat.lobby = [
  {client_id: "ME", nickname: "Me", online: true, admin: false, activity: {game_id: "ut", title: "UT", since: 0}},
  {client_id: "B", nickname: "Zed", online: true, admin: false, activity: {}},
];
renderPartyLobby();
const mine = el.partyLobbyList.children.find((item) => item.children[0].textContent === "Me");
assert.match(mine.text, /plays UT since/);
assert.equal(mine.children.filter((c) => c.tag === "button").length, 0);
onPartyActivityUpdated({client_id: "B", activity: {game_id: "openttd", title: "OpenTTD", since: 0}});
const zed = el.partyLobbyList.children.find((item) => item.children[0].textContent === "Zed");
assert.match(zed.text, /plays OpenTTD/);
const join = zed.children.find((c) => c.tag === "button");
assert.equal(join.textContent, "Play too");
actionResult = {ok: true, join_mode: "connect", address: "10.0.0.7"};
join.listeners.click[0]();
await new Promise((r) => setImmediate(r));
assert.deepEqual(calls.at(-1), {type: "local.join", payload: {client_id: "B"}});
assert.equal(el.partyLobbyStatus.textContent, "OpenTTD started and connects to 10.0.0.7.");
actionResult = {ok: false, message: "party_join_game_unknown"};
join.listeners.click[0]();
await new Promise((r) => setImmediate(r));
assert.equal(el.partyLobbyStatus.textContent, "label:party_join_game_unknown");
onPartyActivityUpdated({client_id: "B", activity: {}});
assert.doesNotMatch(el.partyLobbyList.children.find((item) => item.children[0].textContent === "Zed").text, /plays/);

state.party.share_activity = false;
renderPartyDock();
assert.equal(el.partyShareActivity.checked, false);
actionResult = {ok: true};
await setPartyShareActivity(true);
assert.deepEqual(calls.at(-1), {type: "local.share_activity", payload: {enabled: true}});
assert.equal(state.party.share_activity, true);
''')

    def test_vote_and_ready_check_flow(self) -> None:
        self._run(r'''
const buttons = (node) => node.children.flatMap((c) => (typeof c === "string" ? [] : [...(c.tag === "button" ? [c] : []), ...buttons(c)]));
const byText = (node, text) => buttons(node).find((b) => b.textContent === text);

await openPartyVoteForm();
assert.equal(el.partyVoteForm.hidden, false);
assert.equal(el.partyVoteSubmit.disabled, true);
el.partyVoteGame.value = "openttd"; addPartyVoteOption(); addPartyVoteOption();
el.partyVoteGame.value = "tw"; addPartyVoteOption();
assert.equal(state.partyVote.formOptions.length, 2);
assert.equal(el.partyVoteSubmit.disabled, false);
el.partyVoteDuration.value = "60";
await submitPartyVote({preventDefault() {}});
assert.deepEqual(calls.at(-1), {type: "vote.start", payload: {options: [{game_id: "openttd", title: "OpenTTD"}, {game_id: "tw", title: "Teeworlds"}], duration_seconds: 60}});
assert.equal(state.partyVote.formOpen, false);

const poll = {id: "p1", creator_id: "ME", creator: "Me", status: "open", closes_at: Date.now() + 30000,
  options: [{game_id: "openttd", title: "OpenTTD", votes: 2}, {game_id: "tw", title: "Teeworlds", votes: 0}], votes: {ME: "openttd"}};
onPartyVoteEvent({poll}, "vote.updated");
assert.equal(el.partyVoteNew.hidden, true);
assert.match(el.partyVoteBody.text, /Vote by Me/);
const results = el.partyVoteBody.children[1];
assert.equal(results.children[0].children[1].style.width, "100%");
assert.ok(results.children[0].classList.contains("is-mine"));
byText(el.partyVoteBody, "Vote").listeners.click[0]();
await new Promise((r) => setImmediate(r));
assert.deepEqual(calls.at(-1), {type: "vote.cast", payload: {poll_id: "p1", game_id: "tw"}});
assert.ok(byText(el.partyVoteBody, "End vote"));

onPartyVoteEvent({poll: {...poll, creator_id: "OTHER", status: "open"}}, "vote.started");
assert.equal(state.partyDockOpen, true);
assert.equal(byText(el.partyVoteBody, "End vote"), undefined);

onPartyVoteEvent({poll: {...poll, status: "closed", winner: {game_id: "openttd", title: "OpenTTD"}}}, "vote.closed");
assert.match(el.partyVoteBody.text, /Winner: OpenTTD/);
byText(el.partyVoteBody, "Start ready check").listeners.click[0]();
await new Promise((r) => setImmediate(r));
assert.deepEqual(calls.at(-1), {type: "ready.start", payload: {game_id: "openttd", title: "OpenTTD"}});

state.partyDockOpen = false;
const ready = {id: "r1", creator_id: "OTHER", game_id: "openttd", title: "OpenTTD", status: "open", expires_at: Date.now() + 60000,
  participants: [{client_id: "ME", nickname: "Me", ready: null, install: "unknown", online: true},
                 {client_id: "B", nickname: "Zed", ready: true, install: "update", online: true}]};
onPartyReadyEvent({ready}, "ready.started");
assert.equal(state.partyDockOpen, true);
assert.deepEqual(calls.at(-1), {type: "local.ready_respond", payload: {check_id: "r1", game_id: "openttd", ready: null}});
assert.match(el.partyVoteBody.text, /Zed: ready, update needed/);
assert.match(el.partyVoteBody.text, /Me: waiting, install state unknown/);
assert.equal(byText(el.partyVoteBody, "Start ready check"), undefined);
byText(el.partyVoteBody, "I'm ready").listeners.click[0]();
await new Promise((r) => setImmediate(r));
assert.deepEqual(calls.at(-1), {type: "local.ready_respond", payload: {check_id: "r1", game_id: "openttd", ready: true}});
onPartyReadyEvent({ready: {...ready, status: "complete"}}, "ready.finished");
assert.match(el.partyVoteBody.text, /Everyone is ready for OpenTTD/);
assert.equal(byText(el.partyVoteBody, "I'm ready"), undefined);
''')

    def test_food_prices_totals_overview_and_editing(self) -> None:
        self._run(r'''
for (const key of Object.keys(FOOD_ELEMENT_IDS)) el[key] = new Node();
el.foodPanel = new Node(); el.tabFoodBtn = new Node();
let switchedTo = "";
globalThis.setActiveTab = (tab) => { switchedTo = tab; state.activeTab = tab; };
state.settings = {nickname: "Neo"};

for (const [raw, cents] of [["8,50", 850], ["8.5", 850], ["12", 1200], [" 9,90 € ", 990], ["0", 0]]) assert.equal(parseCents(raw), cents, raw);
for (const raw of ["", "abc", "8,505", "-1", "1e3", "1234567"]) assert.equal(parseCents(raw), null, raw);
assert.equal(formatCents(850), "€8.50");

state.food = {status: "open", notice: "Bis 20:45 bestellen", fee_cents: 200, is_food_admin: true, flyers: [], orders: [
  {id: "1", client_id: "ME", name: "Neo", number: "23a", quantity: 2, size: "32", wishes: "Knobi", price_cents: 850, paid: true},
  {id: "2", client_id: "ME", name: "Trinity", number: "23a", quantity: 1, size: "32", wishes: "knobi", price_cents: 850, paid: false},
  {id: "3", client_id: "B", name: "neo", number: "5", quantity: 1, size: "", wishes: "", price_cents: 600, paid: false},
]};
renderFood();
assert.equal(el.foodNotice.textContent, "Bis 20:45 bestellen Plus €2.00 delivery fee per entry.");
assert.equal(el.foodNotice.hidden, false);
assert.equal(el.foodFieldName.value, "Neo");
// An admin also sees what was entered for the own name on another device.
assert.equal(el.foodMyOrdersBody.children.length, 3);
assert.equal(el.foodMyTotal.textContent, "Your total: €37.50 (incl. €6.00 fees)");
assert.equal(el.foodLoginForm.hidden, true);
assert.equal(el.foodAdminTools.hidden, false);
assert.equal(el.foodToggleOpen.textContent, "Close ordering");
// Neo and neo are one person; same number/size/wishes merge for the phone call.
const people = el.foodPeopleList.children.map((c) => c.textContent.toLowerCase());
assert.deepEqual(people.sort(), ["neo: 2 entries, €27.00 incl. fees", "trinity: 1 entries, €10.50 incl. fees"]);
assert.deepEqual(el.foodPhoneList.children.map((c) => c.textContent), ["1× No. 5", "3× No. 23a (32) – Knobi"]);
assert.equal(el.foodGrandTotal.textContent, "3 entries · food €31.50 · fees €6.00 · total €37.50 · paid €19.00");

editFoodOrder(state.food.orders[1]);
assert.equal(el.foodFieldName.value, "Trinity");
assert.equal(el.foodFieldPrice.value, "8.50");
assert.equal(el.foodOrderSubmit.textContent, "Save changes");
el.foodFieldQuantity.value = "3";
actionResult = {ok: true};
await submitFoodOrder({preventDefault() {}});
assert.deepEqual(calls.find((c) => c.type === "food.order_update"), {type: "food.order_update", payload: {name: "Trinity", number: "23a", quantity: 3, size: "32", wishes: "knobi", price_cents: 850, id: "2"}});
assert.equal(state.foodEditId, "");
assert.equal(el.foodFieldName.value, "Neo");

el.foodFieldNumber.value = "7"; el.foodFieldPrice.value = "acht";
await submitFoodOrder({preventDefault() {}});
assert.equal(el.foodOrderStatus.textContent, "Enter the price like 8.50.");

// The stubbed reload after saving returned no state; set the closed state explicitly.
state.food = {status: "closed", notice: "", fee_cents: 0, is_food_admin: false, flyers: [], orders: [
  {id: "1", client_id: "ME", name: "Neo", number: "23a", quantity: 2, size: "32", wishes: "Knobi", price_cents: 850, paid: true},
]};
renderFood();
assert.equal(el.foodOrderSubmit.disabled, true);
assert.equal(el.foodMyOrdersBody.children[0].children.at(-1).children.length, 0);
assert.equal(el.foodLoginForm.hidden, false);

state.activeTab = "food";
state.party = {role: "client", state: "connecting"};
renderPartyDock();
assert.equal(el.tabFoodBtn.hidden, true);
assert.equal(switchedTo, "home");
''')

    def test_tally_balances_undo_admin_payments_and_csv(self) -> None:
        self._run(r'''
for (const key of Object.keys(FOOD_ELEMENT_IDS)) el[key] = new Node();
state.settings = {nickname: "Neo"};
const now = Date.now();
state.tallyClockOffset = 0;
state.tally = {is_admin: false, undo_seconds: 600, items: [
  {id: "c", name: "Cola", price_cents: 150, active: true}, {id: "b", name: "Bier", price_cents: 250, active: false}],
  entries: [
    {id: "e1", client_id: "ME", name: "Neo", item_id: "c", item_name: "Cola", price_cents: 150, quantity: 2, ts: now - 700000},
    {id: "e2", client_id: "ME", name: "Trinity", item_id: "c", item_name: "Cola", price_cents: 150, quantity: 1, ts: now - 1000},
  ],
  payments: [{id: "p1", name: "neo", amount_cents: 200, note: "", by: "Host", ts: now}]};
renderTally();
assert.equal(el.tallyName.value, "Neo");
assert.deepEqual(el.tallyItems.children.map((b) => b.textContent), ["Cola · €1.50"]);
assert.equal(el.tallyEmpty.hidden, true);
assert.deepEqual(el.tallyMyAccounts.children.map((c) => c.textContent).sort(),
  ["Neo: consumed €3.00, paid €2.00, open €1.00", "Trinity: consumed €1.50, paid €0.00, open €1.50"]);
// Only the recent entry can still be undone by a player.
const undoable = el.tallyMyEntries.children.map((c) => c.children.filter((x) => x.tag === "button").length);
assert.deepEqual(undoable, [1, 0]);
assert.equal(el.tallyAdmin.hidden, true);

actionResult = {ok: true, entry: {name: "Neo", quantity: 1}};
el.tallyItems.children[0].listeners.click[0]();
await new Promise((r) => setImmediate(r));
assert.deepEqual(calls.find((c) => c.type === "tally.add"), {type: "tally.add", payload: {name: "Neo", item_id: "c", quantity: 1}});
assert.equal(el.tallyStatus.textContent, "1× Cola for Neo added.");

state.tally.is_admin = true;
state.tally.entries.push({id: "e3", client_id: "B", name: "=HYPERLINK(\"x\")", item_id: "c", item_name: "Cola", price_cents: 150, quantity: 1, ts: now});
renderTally();
assert.equal(el.tallyAdmin.hidden, false);
assert.equal(el.tallyItemsBody.children.length, 2);
assert.match(el.tallyGrandTotal.textContent, /Consumed €6.00 · paid €2.00 · open €4.00/);
const neoRow = el.tallyAccountsBody.children.find((row) => row.children[0].textContent === "neo" || row.children[0].textContent === "Neo");
const payCell = neoRow.children[4];
assert.equal(payCell.children[0].value, "1.00");
payCell.children[0].value = "-0,50";
payCell.children.find((c) => c.tag === "button").listeners.click[0]();
await new Promise((r) => setImmediate(r));
assert.deepEqual(calls.find((c) => c.type === "tally.payment_add").payload.amount_cents, -50);
assert.equal(parseSignedCents("abc"), null);

const csv = buildTallyCsv(state.tally);
assert.ok(csv.startsWith("\ufeffType,Name,Item"));
assert.ok(csv.includes("consumption,Neo,Cola,2,1.50,3.00,"));
assert.ok(csv.includes("payment,neo,,,,-2.00,"));
assert.ok(csv.includes(`"'=HYPERLINK(""x"")"`), csv);
assert.ok(csv.includes("Name,Consumed,Paid,Open"));
state.locale = "de";
// German spreadsheets expect ";" and decimal commas.
assert.ok(buildTallyCsv(state.tally).includes("consumption;Neo;Cola;2;1,50;3,00;"));
''')

    def test_lan_fee_article_share_and_booking_for_others(self) -> None:
        self._run(r'''
for (const key of Object.keys(FOOD_ELEMENT_IDS)) el[key] = new Node();
state.settings = {nickname: "Neo"};
state.tally = {is_admin: false, undo_seconds: 600, items: [], entries: [], payments: [], fee: {price_cents: 0, participants: 0}};
renderTally();
assert.equal(el.tallyItems.children.length, 0);
state.tally.fee = {price_cents: 2500, participants: 3};
renderTally();
assert.deepEqual(el.tallyItems.children.map((b) => b.textContent), ["LAN room rent & co · €25.00"]);
assert.deepEqual(partyPersonId("Trinity"), {});
state.tally.is_admin = true;
state.tally.persons = [{client_id: "B", name: "Trinity"}, {client_id: "", name: "Oma"}];
assert.deepEqual(partyPersonId("trinity"), {client_id: "B"});
assert.deepEqual(partyPersonId("Oma"), {client_id: ""});
assert.deepEqual(partyPersonId("Tank"), {client_id: ""});
// The share is rounded up, so the costs are covered.
state.tally.expenses = [{amount_cents: 10000}];
el.feeParticipants.value = "3";
assert.equal(feeShareCents(), 3334);
el.feeParticipants.value = "0";
assert.equal(feeShareCents(), 0);
''')

    def test_firewall_status_text_banner_and_repair(self) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  // ---- Firewall rules (LLNG-355) ----")
        end = source.index("  // ---- LAN party dock: lobby, chat and announcements (LLNG-339) ----", start)
        script = DOM_STUB + source[start:end] + r'''
for (const key of ["firewallStatusRow", "firewallStatus", "firewallRepair", "firewallBanner", "firewallBannerText", "firewallBannerRepair", "firewallBannerDismiss"]) el[key] = new Node();
el.firewallBanner.hidden = true;
let response = {};
globalThis.apiGet = async () => ({supported: true, active: true, verifiable: true, required: ["28384/udp", "20209/udp"], missing: []});
apiPost = async (path, payload) => { calls.push({path, payload}); return {result: response}; };
(async () => {
  renderFirewall({supported: false});
  assert.equal(el.firewallStatusRow.hidden, true);
  renderFirewall({supported: true, active: false, required: ["28384/udp"], missing: []});
  assert.equal(el.firewallStatus.textContent, "Firewall: not active, no rules needed.");
  assert.equal(el.firewallRepair.hidden, true);
  renderFirewall({supported: true, active: true, verifiable: false, backend: "ufw", required: ["20209/udp", "28386/udp"], missing: []});
  assert.match(el.firewallStatus.textContent, /ufw.*20209\/udp, 28386\/udp/);
  assert.equal(el.firewallRepair.hidden, false);
  assert.equal(el.firewallBanner.hidden, true);
  const missing = {supported: true, active: true, verifiable: true, required: ["28384/udp", "20209/udp"], missing: ["20209/udp"]};
  renderFirewall(missing);
  assert.equal(el.firewallBanner.hidden, false);
  assert.match(el.firewallBannerText.textContent, /blocks 20209\/udp/);
  // "Later" remembers the port set; the banner stays away for it.
  bindFirewallEvents();
  el.firewallBannerDismiss.listeners.click[0]();
  assert.equal(store["llng.firewall_banner_dismissed"], "20209/udp");
  firewallBannerShown = false;
  renderFirewall(missing);
  assert.equal(el.firewallBanner.hidden, true);
  response = {ok: true, message: "firewall_rules_added", status: {...missing, missing: []}};
  await repairFirewall();
  assert.deepEqual(calls.at(-1), {path: "/platform/firewall", payload: {action: "repair"}});
  assert.match(el.firewallStatus.textContent, /all ports LLNG needs are open/);
})().catch((e) => { console.error(e); process.exit(1); });
'''
        result = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_api_post_times_out_instead_of_hanging(self) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  async function apiPost(path, payload, { timeoutMs = 0 } = {}) {")
        end = source.index("\n  }\n", start) + 4
        script = r'''
const assert = require("assert");
globalThis.fetch = (_path, options) => new Promise((_resolve, reject) => {
  options.signal?.addEventListener("abort", () => { const e = new Error("aborted"); e.name = "AbortError"; reject(e); });
});
''' + source[start:end] + r'''
(async () => {
  await assert.rejects(apiPost("/lan/games", {}, { timeoutMs: 50 }), /request_timeout/);
})().catch((e) => { console.error(e); process.exit(1); });
'''
        result = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_sync_buttons_follow_only_the_status_answer(self) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  async function refreshSyncWidgets() {")
        end = source.index("\n  }\n", source.index("  function applySyncStatusPayload(statusPayload) {")) + 4
        script = r'''
const assert = require("assert");
const t = (_key, fallback) => fallback;
const state = {settings: {}, activeTab: "settings", selectedGameId: "", viewMode: "grid"};
const el = {syncState: {}, syncSpeed: {}};
const rendered = [];
let statusRunning = true;
async function apiGet(path) {
  if (path === "/sync/status") return {sync: {running: statusRunning, state: statusRunning ? "running" : "stopped", provider: "dual", pid: 4}};
  if (path === "/sync/providers") return {providers: [{provider_type: "ouisync", running: true}, {provider_type: "resilio", running: false}]};
  return {speed: {}};
}
const POLL_TIMEOUT_MS = 0;
const normalizeTrafficSample = (v) => v; const updateTopTrafficSample = () => {}; const trafficSummaryText = () => "";
// Rendering the provider cards fails, as it can without Resilio.
const renderTopProviderBadges = () => { throw new Error("no resilio card"); };
const renderStatusPanel = () => {};
const refreshProviderPanel = () => {}; const loadLanGameInventory = async () => {};
const loadSelectedGameSyncStatus = async () => {}; const refreshCatalogSyncProgress = async () => {};
const sortBySyncProgressEnabled = () => false;
const updateDetailActionStates = () => rendered.push(state.syncRunning);
const updateWelcomeWizardState = () => {};
const console = {error() {}};
''' + source[start:end] + r'''
(async () => {
  for (let i = 0; i < 3; i += 1) await refreshSyncWidgets();
  assert.deepEqual(rendered, [true, true, true]);
  assert.equal(state.syncStatus.pid, 4);
  statusRunning = false;
  await refreshSyncWidgets();
  assert.equal(rendered.at(-1), false);
})().catch((e) => { process.stderr.write(String(e.stack || e)); process.exit(1); });
'''
        result = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_log_is_asked_only_while_the_log_view_is_shown(self) -> None:
        # LLNG-415: the log takes 0.5 s with Resilio running and held a browser connection.
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        self.assertIn('return state.activeTab === "logs" && !document.hidden;', source)
        self.assertIn('if (logsViewVisible()) pollOnce("logs", loadLogs);', source)
        self.assertIn('if (normalized === "logs") pollOnce("logs", loadLogs);', source)
        self.assertNotIn('window.setInterval(() => pollOnce("logs", loadLogs), 3000);', source)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_party_socket_requests_events_and_reconnects(self) -> None:
        script = r"""
const assert = require("assert");
const api = require("./src/frontend/app/party-socket.js");
const sockets = [];
class FakeSocket {
  constructor(url) { this.url = url; this.sent = []; sockets.push(this); }
  send(text) { this.sent.push(JSON.parse(text)); }
  close() { this.onclose && this.onclose(); }
}
const timers = [];
const setTimer = (fn, ms) => { timers.push({ fn, ms }); return timers.length; };
const clearTimer = () => {};
const events = []; const states = [];
const retry = () => { const index = timers.findIndex((timer) => timer.ms < api.REQUEST_TIMEOUT_MS); timers.splice(index, 1)[0].fn(); };
const channel = api.create({ url: "ws://h/party/ws", WebSocketImpl: FakeSocket, setTimer, clearTimer,
  onEvent: (type, data, id) => events.push([type, data, id]), onState: (open, failures) => states.push([open, failures]) });
(async () => {
  await assert.rejects(channel.request("chat.send", {}), /party_socket_closed/);
  channel.start();
  const first = sockets[0];
  first.onopen();
  assert.equal(channel.isOpen(), true);
  const answer = channel.request("pulseball.input", { k: 1 });
  assert.deepEqual(first.sent[0], { id: 1, type: "pulseball.input", payload: { k: 1 } });
  first.onmessage({ data: JSON.stringify({ reply: 1, result: { ok: true, n: 5 } }) });
  assert.deepEqual(await answer, { ok: true, n: 5 });
  first.onmessage({ data: JSON.stringify({ event: "pulseball.tick", id: "e1:7", data: { t: 1 } }) });
  assert.deepEqual(events, [["pulseball.tick", { t: 1 }, "e1:7"]]);
  // A dropped connection fails what is open and reconnects with the last event id.
  const pending = channel.request("chat.send", {});
  first.onclose();
  await assert.rejects(pending, /party_socket_closed/);
  assert.equal(channel.isOpen(), false);
  retry();
  assert.equal(sockets[1].url, "ws://h/party/ws?last=e1%3A7");
  // Attempts that never open count as failures, so the window can fall back to the stream.
  sockets[1].onclose(); retry(); sockets[2].onclose();
  assert.deepEqual(states.slice(-2), [[false, 1], [false, 2]]);
  channel.stop();
  assert.equal(channel.isOpen(), false);
  assert.equal(api.isNewer("e1:8", "e1:7"), true);
  assert.equal(api.isNewer("e1:7", "e1:7"), false);
  assert.equal(api.isNewer("e2:1", "e1:7"), true);
})().catch((e) => { process.stderr.write(String(e.stack || e)); process.exit(1); });
"""
        result = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_game_status_poll_leaves_connections_for_party_actions(self) -> None:
        # LLNG-414: eight status requests at once took every browser connection the
        # event streams left, so key reports and chat waited for tens of seconds.
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("async function refreshCatalogSyncProgress()")
        body = source[start:source.index("\n  }\n", start)]
        # One request per chunk of games instead of one per game.
        self.assertIn("const chunkSize = 40;", body)
        self.assertIn("/catalog/games/sync-status?ids=", body)
        self.assertNotIn("/sync-status`, { timeoutMs: POLL_TIMEOUT_MS }", body)

    def test_tiles_reload_a_cover_that_appears_later(self) -> None:
        # LLNG-543: the status poll carries the picture's version; the tile swaps its image.
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        self.assertIn("image_version: Number(result.image_version || 0)", source)
        start = source.index("  function applyTileImage(li, item) {")
        body = source[start:source.index("\n  }\n", start)]
        self.assertIn('image.dataset.fallbackApplied = "0";', body)
        self.assertIn("gameImageUrl(item.id, version)", body)
        self.assertIn("applyTileImage(card, item);", source)

    def test_server_search_can_be_cancelled_for_a_manual_address(self) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  async function scanLanServers() {")
        end = source.index("\n  }\n", source.index("  function cancelLanServerScan() {")) + 4
        script = r'''
const assert = require("assert");
const t = (_key, fallback) => fallback;
const state = {settings: {lan_mode: "client"}};
let lanDiscoveryGeneration = 0; let lanServers = [];
const currentLanMode = () => "client";
const node = () => ({hidden: false, disabled: false, textContent: "", value: "", replaceChildren() {}, append() {}, focus() { this.focused = true; }});
const el = {lanDiscoverySection: node(), lanServerSelect: node(), lanPairConnect: node(), lanDiscoveryScan: node(),
  lanDiscoveryCancel: node(), lanDiscoveryStatus: node(), lanDiscoveryAddress: node()};
el.lanDiscoveryCancel.hidden = true;
let resolveSearch;
const apiPost = () => new Promise((resolve) => { resolveSearch = resolve; });
const document = {createElement: () => ({})};
''' + source[start:end] + r'''
(async () => {
  const pending = scanLanServers();
  assert.equal(el.lanDiscoveryScan.disabled, true);
  assert.equal(el.lanDiscoveryCancel.hidden, false);
  cancelLanServerScan();
  assert.equal(el.lanDiscoveryScan.disabled, false);
  assert.equal(el.lanDiscoveryCancel.hidden, true);
  assert.match(el.lanDiscoveryStatus.textContent, /Search cancelled/);
  assert.equal(el.lanDiscoveryAddress.focused, true);
  // A late answer of the cancelled search is ignored.
  resolveSearch({result: {servers: [{name: "Late", address: "10.0.0.9", device_id: "X"}]}});
  await pending;
  assert.deepEqual(lanServers, []);
  assert.match(el.lanDiscoveryStatus.textContent, /Search cancelled/);
})().catch((e) => { process.stderr.write(String(e.stack || e)); process.exit(1); });
'''
        result = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


class LanServerLayoutTests(unittest.TestCase):
    def test_server_sections_take_the_whole_width(self) -> None:
        """The free-flow reset of the categories must not leave them in one narrow column (LLNG-612)."""
        css = Path("src/frontend/styles/hud.css").read_text(encoding="utf-8")
        rule = css[css.index("#settings-body .settings-category > #game-lists-section,"):]
        rule = rule[: rule.index("}")]
        for section in ("status-lan-games-section", "lan-server-settings-section", "party-admin-box"):
            self.assertIn(f"#settings-body .settings-category > #{section}", rule)
        self.assertIn("grid-column: 1 / -1;", rule)

