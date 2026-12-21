"""HUD interface shell (LLNG-380): navigation, settings categories and effect wiring."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from src.core.service.settings_store import UI_PREFERENCE_CHOICES, default_ui_preferences

HTML = Path("src/frontend/app/index.html")
APP_JS = Path("src/frontend/app/app.js")
FX_CORE = Path("src/frontend/app/fx/fx-core.js")


class HudShellStaticTests(unittest.TestCase):
    def setUp(self) -> None:
        self.html = HTML.read_text(encoding="utf-8")
        self.app_js = APP_JS.read_text(encoding="utf-8")

    def test_sidebar_groups_hold_every_tab_with_icon_and_label(self) -> None:
        sidebar = self.html.split('<aside class="hud-sidebar"', 1)[1].split("</aside>", 1)[0]
        groups = dict(re.findall(r'data-nav-group="([a-z]+)"(.*?)</div>\n', sidebar, re.S))
        tabs = {name: re.findall(r'data-tab="([a-z]+)"', body) for name, body in groups.items()}
        self.assertEqual(tabs["play"], ["home", "schedule", "downloads", "tournament", "minigames"])
        self.assertEqual(tabs["party"], ["food", "jukebox", "seats", "files", "info"])
        self.assertEqual(tabs["system"], ["providers", "diag", "tools", "settings", "logs"])
        for button in re.findall(r"<button\s+id=\"tab-[a-z]+-btn\".*?</button>", sidebar, re.S):
            with self.subTest(button=button[:40]):
                self.assertIn('class="app-tab-icon"', button)
                self.assertIn('class="app-tab-label"', button)

    def test_collapsed_menu_shows_schedule_badge_as_dot(self) -> None:
        css = Path("src/frontend/styles/hud.css").read_text(encoding="utf-8")
        rule = css.split("body.hud-sidebar-collapsed .hud-sidebar #tab-schedule-badge {", 1)[1].split("}", 1)[0]
        self.assertIn("width: 8px;", rule)
        self.assertIn("font-size: 0;", rule)
        self.assertIn("schedule-dot", rule)
        js = APP_JS.read_text(encoding="utf-8")
        self.assertIn("badge.title = running", js)

    def test_top_bar_line_sweeps_back_and_forth_without_jumping(self) -> None:
        # LLNG-432: it used to restart at the left edge on every round.
        css = Path("src/frontend/styles/hud.css").read_text(encoding="utf-8")
        self.assertIn("animation: hud-line-run 6s ease-in-out infinite alternate;", css)
        self.assertRegex(css, r"@keyframes hud-line-run \{\s*0% \{ background-position: 0% 0; \}\s*100% \{ background-position: 100% 0; \}")

    def test_tab_labels_are_set_without_removing_icons(self) -> None:
        self.assertNotRegex(self.app_js, r"el\.tab[A-Za-z]+Btn\.textContent\s*=")
        self.assertIn('["tab-food-label", "ui.food_tab"', self.app_js)
        self.assertIn('["tab-files-label", "ui.files_tab"', self.app_js)

    def test_effect_scripts_and_styles_load_in_order(self) -> None:
        order = [self.html.index(f'src="/app/fx/{name}.js"') for name in ("fx-core", "fx-engine", "fx-ui")]
        self.assertEqual(order, sorted(order))
        self.assertLess(order[-1], self.html.index('src="/app/app.js"'))
        self.assertLess(self.html.index('href="/styles/main.css"'), self.html.index('href="/styles/hud.css"'))
        for layer in ("fx-bg", "fx-overlay", "fx-spectrum", "hud-toasts"):
            self.assertIn(f'id="{layer}"', self.html)

    def test_context_menu_is_outside_the_glass_panels(self) -> None:
        # backdrop-filter on a panel would make a fixed menu inside it position
        # relative to the panel instead of the window.
        home = self.html.split('id="home-panel"', 1)[1].split("</main>", 1)[0]
        self.assertNotIn('id="catalog-context-menu"', home)
        self.assertIn('id="catalog-context-menu"', self.html)

    def test_appearance_controls_match_backend_choices(self) -> None:
        toggles = set(re.findall(r'data-ui-pref="([a-z_]+)"', self.html))
        boolean_keys = {key for key, choices in UI_PREFERENCE_CHOICES.items() if isinstance(choices[0], bool)}
        self.assertEqual(toggles, boolean_keys)
        accents = re.findall(r'data-accent="([a-z]+)"', self.html.split('id="ui-accent-picker"', 1)[1].split("</div>", 1)[0])
        self.assertEqual(tuple(accents), UI_PREFERENCE_CHOICES["accent"])
        effects = re.findall(r'<option value="([a-z]+)"', self.html.split('id="ui-effects-select"', 1)[1].split("</select>", 1)[0])
        self.assertEqual(tuple(effects), UI_PREFERENCE_CHOICES["effects"])
        self.assertIn('apiPost("/settings/ui", { ui_preferences: changes })', self.app_js)

    def test_every_new_text_exists_in_both_languages(self) -> None:
        keys = set(re.findall(r'"((?:settings\.(?:category|ui|search|section)|ui\.(?:hud|nav))_?[a-z0-9_.]*)"', self.app_js))
        keys |= set(re.findall(r'"(ui\.hud_[a-z_]+)"', Path("src/frontend/app/fx/fx-ui.js").read_text(encoding="utf-8")))
        keys = {key for key in keys if not key.endswith("_")}
        self.assertGreater(len(keys), 30)
        for language in ("en", "de"):
            texts = json.loads(Path(f"src/frontend/app/locales/{language}/ui.json").read_text(encoding="utf-8"))
            missing = sorted(key for key in keys if key not in texts)
            self.assertEqual(missing, [], language)
        for message in ("invalid_ui_preference", "settings_unavailable", "settings_save_failed"):
            for language in ("en", "de"):
                texts = json.loads(Path(f"src/frontend/app/locales/{language}/ui.json").read_text(encoding="utf-8"))
                self.assertIn(f"settings.ui_error_{message}", texts)

    def _category(self, name: str) -> str:
        start = self.html.index(f'data-settings-category="{name}"')
        end = self.html.find('class="settings-category"', start)
        return self.html[start : end if end != -1 else self.html.index('class="settings-footer"', start)]

    def test_approval_code_lives_in_network(self) -> None:
        # Server: show/renew next to the LAN mode; client: typed next to the server list.
        network = self._category("network")
        self.assertIn('id="lan-pair-server-section" class="settings-group"', network)
        self.assertNotIn('id="lan-pair-begin"', self._category("advanced"))
        self.assertIn('id="lan-pair-code"', network)

    def test_top_bar_has_no_language_label(self) -> None:
        self.assertNotIn('id="label-language"', self.html)
        self.assertIn('el.localeSelect.setAttribute("aria-label", t("ui.language", "Language"))', self.app_js)

    def test_no_pill_shaped_controls_remain(self) -> None:
        css = Path("src/frontend/styles/hud.css").read_text(encoding="utf-8")
        angular = css.split("angular HUD controls", 1)[1]
        for selector in (".top-help-docs", ".provider-tab", ".party-toolbar .app-tab", ".meta-badge", ".party-badge"):
            self.assertIn(selector, angular.split("{", 1)[0])
        self.assertIn(".provider-badge::before", angular)
        self.assertIn(".topbar select {", angular)

    def test_rarely_used_fields_fold_under_more(self) -> None:
        blocks = dict(re.findall(r'data-settings-more="([a-z]+)">(.*?)</details>', self.html, re.S))
        # The library and network settings are always visible (LLNG-539).
        self.assertEqual(set(blocks), {"storage"})
        self.assertIn('id="linux-proton-ge-path-input"', blocks["storage"])
        self.assertNotIn('id="linux-runtime-select"', blocks["storage"])
        # Start/stop/status details live under Sync & Provider; the network section has the mode buttons.
        self.assertNotIn('id="service-sync-start"', self.html)
        for element in ("share-mode-lan-btn", "share-mode-internet-btn", "sync-mode-lan-btn", "install-prereq-btn"):
            self.assertIn(f'id="{element}"', self.html)
            self.assertNotIn(f'id="{element}"', blocks["storage"])
        self.assertIn('t("settings.more", "More")', self.app_js)
        self.assertIn('item.tagName === "DETAILS") item.open = true', self.app_js)
        for language, text in (("en", "More"), ("de", "Mehr")):
            texts = json.loads(Path(f"src/frontend/app/locales/{language}/ui.json").read_text(encoding="utf-8"))
            self.assertEqual(texts["settings.more"], text)
            self.assertIn("settings.lan_pair_server_title", texts)

    def test_stats_widget_shows_shared_size(self) -> None:
        self.assertIn('id="hud-stat-shared"', self.html)
        self.assertIn('fxEmit("shared", { gb: Number(state.downloads.shared_gb) || 0 })', self.app_js)
        fx_ui = Path("src/frontend/app/fx/fx-ui.js").read_text(encoding="utf-8")
        self.assertIn('case "shared":', fx_ui)

    def test_analyser_attaches_after_late_audio_unlock(self) -> None:
        fx_ui = Path("src/frontend/app/fx/fx-ui.js").read_text(encoding="utf-8")
        unlock = fx_ui.split("function unlockAudio()", 1)[1].split("\n  }\n", 1)[0]
        self.assertIn("ctx.resume().then(", unlock)
        self.assertIn("attachAnalyser(audioElement)", unlock)

    def test_traffic_chart_fills_the_top_bar(self) -> None:
        measure = self.app_js.split("function measureTopTrafficChart()", 1)[1].split("\n  }\n", 1)[0]
        self.assertIn("el.topTrafficChart?.parentElement", measure)
        draw = self.app_js.split("function drawTopTrafficChart(mode)", 1)[1].split("\n  }\n", 1)[0]
        # A short history is stretched over the full width (traffic-motion.js, LLNG-404).
        self.assertIn("window.LLNGTrafficMotion.layout(visibleHistory.length, lag, width, TOP_TRAFFIC_SAMPLE_PX)", draw)
        css = Path("src/frontend/styles/hud.css").read_text(encoding="utf-8")
        backdrop = css.split(".top-traffic-backdrop {", 1)[1].split("}", 1)[0]
        for rule in ("position: absolute;", "inset: 0;", "pointer-events: none;", "opacity: 0.5;"):
            self.assertIn(rule, backdrop)

    def test_traffic_chart_is_a_canvas_that_does_not_measure_or_rebuild_per_sample(self) -> None:
        # As an SVG the chart was rebuilt node by node for every sample and stalled the UI.
        self.assertIn('<canvas\n                id="top-traffic-chart"', self.html)
        draw = self.app_js.split("function drawTopTrafficChart(mode)", 1)[1].split("\n  }\n", 1)[0]
        self.assertNotIn("innerHTML", draw)
        self.assertNotIn("getBoundingClientRect", draw)
        self.assertIn("document.hidden", draw)
        render = self.app_js.split("function renderTopTrafficChart()", 1)[1].split("\n  }\n", 1)[0]
        self.assertNotIn("innerHTML", render)
        update = self.app_js.split("function updateTopTrafficSample(sample)", 1)[1].split("\n  }\n", 1)[0]
        self.assertIn("state.topTrafficHistory.push(state.topTrafficSample);", update)
        self.assertNotIn("...state.topTrafficHistory", update)
        # The size is taken when the bar resizes.
        self.assertEqual(self.app_js.count("        measureTopTrafficChart();\n        renderTopTrafficChart();"), 2)

    def test_paused_effects_keep_a_still_image(self) -> None:
        # Resizing clears the canvases, so pausing must not resize: the last frame stays.
        engine = Path("src/frontend/app/fx/fx-engine.js").read_text(encoding="utf-8")
        self.assertIn('const involvesPause = plan.mode === "paused" || this.plan.mode === "paused";', engine)
        self.assertIn("(plan.mode !== this.plan.mode && !involvesPause)", engine)

    def test_snow_piles_keep_growing_and_stay_off_the_top_bar(self) -> None:
        engine = Path("src/frontend/app/fx/fx-engine.js").read_text(encoding="utf-8")
        self.assertIn("Math.abs(known.rect.left - rect.left) < 2", engine)
        self.assertIn("ctx.rect(this.snowLeft || 0, this.snowTop || 0, w, h);", engine)
        self.assertIn("C.depositSnow(surface.heights, column", engine)

    def test_snow_restarts_when_the_top_bar_changes_its_height(self) -> None:
        # On small screens the update hint makes the top bar taller; old flakes and piles
        # would cut through it, so a moved snow area clears and rebuilds the snow.
        engine = Path("src/frontend/app/fx/fx-engine.js").read_text(encoding="utf-8")
        self.assertIn("if (moved) this.restartSnow();", engine)
        self.assertIn("restartSnow() {\n      this.surfaces.clear();", engine)
        self.assertIn("new ResizeObserver(() => { this.surfaceCheck = 0; }).observe(topbar);", engine)

    def test_settings_save_tracking_covers_moved_fields(self) -> None:
        # Fields moved out of the old General section must still mark Save as needed.
        self.assertIn("el.settingsBody?.addEventListener(\n      \"input\",\n      markGeneralSettingsDirty", self.app_js)
        self.assertIn("#settings-section-appearance", self.app_js.split("const markGeneralSettingsDirty", 1)[1][:900])


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class HudPreferenceConsistencyTests(unittest.TestCase):
    def test_frontend_and_backend_defaults_agree(self) -> None:
        script = "const F = require(process.argv[process.argv.length - 1]); console.log(JSON.stringify({d: F.DEFAULT_PREFERENCES, a: Object.keys(F.ACCENTS)}));"
        result = subprocess.run(
            ["node", "-e", script, str(FX_CORE.resolve())], capture_output=True, text=True, timeout=30, check=False
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["d"], default_ui_preferences())
        self.assertEqual(tuple(payload["a"]), UI_PREFERENCE_CHOICES["accent"])

    def test_background_polls_pause_while_hidden_and_renders_skip_unchanged(self) -> None:
        # UI performance: a hidden window asks nothing; unchanged data redraws nothing.
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        poll = source[source.index("function pollOnce(name, run) {"):]
        poll = poll[:poll.index("\n  }\n")]
        self.assertIn("document.hidden", poll)
        self.assertIn('document.addEventListener("visibilitychange"', source)
        for key in ("top-provider-badges", "status-panel", "game-list"):
            self.assertIn(f'"{key}"', source)
        self.assertIn("function gameListSignature(items)", source)
        self.assertIn("el.statusOverview.offsetParent === null", source)


if __name__ == "__main__":
    unittest.main()


class MinigameFullscreenTests(unittest.TestCase):
    def test_the_list_of_open_games_stays_visible_in_the_fullscreen(self) -> None:
        css = (Path(__file__).resolve().parents[2] / "src/frontend/styles/main.css").read_text(encoding="utf-8")
        for block in re.findall(r"body\.minigame-fullscreen[^{]*\{[^}]*\}", css):
            if ".minigame-rooms" in block.split("{", 1)[0] and "display: none" in block:
                self.fail(f"the fullscreen hides the list of open games: {block}")
