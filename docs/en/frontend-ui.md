# Frontend reference

This page documents the browser UI for contributors. Player instructions are in [Using LANLauncherNG](using-lanlauncher.md).

## Structure and runtime

The UI is a dependency-light static application:

- `src/frontend/app/index.html` defines the app shell and dialog markup.
- `src/frontend/app/app.js` handles navigation, API calls, catalog state, and rendering.
- `src/frontend/styles/main.css` contains component layout and themes; `src/frontend/styles/hud.css` is loaded after it and gives the HUD look (side navigation, glass panels, effect layers).
- `src/frontend/app/fx/` contains the HUD effects: `fx-core.js` (pure helpers, tested with Node), `fx-engine.js` (one Canvas2D render loop) and `fx-ui.js` (the `window.LLNGFx` facade: sounds, toasts, gamepad, boot sequence, cover tilt).
- `src/frontend/app/locales/{en,de}/ui.json` contains translated strings.

There is no frontend build step. The backend serves the files and provides the local API. A side navigation groups the views into **Play** (Home, Who has what, Tournaments, Minigames), **Party** (Food & drinks, Jukebox, Seats, Files, Info) and **System** (Sync & providers, Network, Settings, Logs); party views appear only with an active LAN party. **Sync & providers** combines the former Status tab with the provider consoles: overall status and traffic on top, one card per provider, and the selected provider's console below. Old links to the Status tab open this view. Provider web interfaces are embedded when possible and can be opened externally. Status refresh uses polling; it updates data without reloading an open provider view. Each repeated request skips its turn while its last one is still unanswered, and the frequent ones give up after six seconds: a browser opens at most six connections to the launcher, two of them are held by the event streams, and piled-up status requests would make party actions (a game's key reports, a chat message) wait in the browser.

Settings are split into categories (Profile & look, Library, Network & LAN, Sync providers, LAN server, Advanced) with a search field that filters all categories and opens matching **More** blocks. Only the rarely used storage and runtime fields fold under **More** (`details.settings-more`); the Library and Network & LAN sections are always fully visible. In server mode the **LAN server** category also holds the LAN party admin (login, devices, file limits) and, side by side, the **Available games** list and the **Kids list**, each with a search field. In server mode the approval code for new devices is its own group under Network & LAN. Fields saved by **Save Settings** sit in a sticky bar at the bottom; sections such as pairing, providers or the LAN server save themselves as before.

### HUD effects

The effects use plain Canvas2D, CSS and WebAudio; no graphics library is bundled. `app.js` only reports events through `LLNGFx.emit(type, detail)` (tab change, traffic, lobby, jukebox state, finished installs, chat, announcements); without the effect scripts the launcher works unchanged.

- Background: hex grid with parallax, data streams that speed up with traffic, light particles, and a live network graph of the LAN party lobby.
- Overlay: cursor trail, particle burst when an install finishes, snow in December that falls only in the content area and piles up on top of the panels (each flake that reaches a panel stays, drifts slide into rounded heaps), a New Year countdown on 31 December with fireworks around midnight, bats in late October, eggs around Easter.
- Jukebox spectrum at the bottom: real analyser data when this device plays the music, otherwise a calm stand-in animation; the background pulses with the bass.
- Controls follow the HUD look: angular buttons, status chips with a glowing state edge, square help key, dropdowns with an accent chevron; the language dropdown has no separate label.
- Top bar: the traffic history (download, upload, disk read and write) runs semi-transparently across the whole bar behind its controls, newest values at the right; the readout button shows current download, upload and disk activity, switches between lines and bars on click and lists all four values on hover. The history is painted on a canvas, so a new sample costs one repaint instead of a rebuilt SVG and a layout. Between two samples (about every 1.5 seconds) the history scrolls on at an even pace and the scale eases to a new peak, so the chart reads as live instead of moving in jerks (`traffic-motion.js`, at most 30 pictures per second). It stands still without traffic, in a hidden window and with **Reduce motion**.
- HUD widget in the sidebar: players online and playing, gigabytes shared in the party (`shared_gb` of the party action `downloads.state`: each game's catalog size times its complete copies), and traffic.
- Boot sequence at startup, "incoming transmission" toasts, 3D tilt and cover-coloured glow on game covers, energy bars for downloads, synthesized interface sounds.
- Gamepad (standard mapping): stick or d-pad moves the focus, A activates, B goes back, LB/RB switch tabs, Start opens the party dock. Alt+Up/Down switches tabs with the keyboard.

The render loop draws at 60 fps (30 on **Low**), drops to 12 fps when the window loses focus and stops after four seconds unfocused or when the window is hidden, so a running game does not compete with the launcher for the GPU. **Reduce motion** or the system setting `prefers-reduced-motion` shows a still image. The look is stored per device in `ui_preferences` of the user settings and changed through `POST /settings/ui` (see below); invalid values return `invalid_ui_preference`.

The standard desktop launch starts a dedicated Chromium, Edge, or Brave app-mode window. Shortcut filtering for F11 and common developer tools is best-effort because the browser may handle reserved shortcuts before the page receives them. Closing the app window requests backend shutdown.

Questions and notices (before deleting something, for example) appear in the interface's own dialog instead of the browser's boxes (`src/frontend/app/dialog.js`). **Esc** cancels; for deletions **Cancel** is preselected.

![Question before deleting a tournament](../assets/screenshots/en/dialog-confirm.webp)

## Data and behavior boundaries

The catalog is loaded from the backend's local catalog API. Catalog state, install state, provider status, and display preferences are separate: a failed status refresh should not discard an already displayed catalog or reset the last valid progress value. Initial catalog loading remains visible while startup requests retry.

The frontend does not edit SQLite or LAN index files directly. It submits user actions to the backend, which validates changes and returns stable message keys. Server metadata editing is performed through the LAN game API; LAN index and settings publication remain backend responsibilities.

## API areas used by the UI

- `/settings` loads and saves launcher settings, including Launcher mode and platform runtime options.
- `/settings/ui` saves the HUD look (`ui_preferences`: effect quality, accent colour, seasonal effects, sounds, spectrum, network graph, cursor trail, gamepad, boot sequence, reduced motion) without the side effects of a full settings save.
- `/catalog/games` loads catalog entries and accepts search, locale, filter, and sort values.
- `/catalog/games/{game_id}/sync-status` and game action routes provide synchronization, installation, and launch state. `GET /catalog/games/sync-status?ids=a,b,c` answers for several games at once (`results` by id); the list's progress poll uses it.
- Performance: background polls pause while the page is hidden (tray, minimized) and run once when it is shown again; the game list, the provider badges and the status panel redraw only when their data changed.
- `/sync/providers` and `/sync/status` provide provider availability, state, and traffic information.
- `/lan/games` handles server folder inventory, share selection, discovery, pairing, and server metadata/settings actions.
- `/logs` provides the merged in-app log view.

The server remains loopback-only. LAN discovery and pairing use their dedicated provider flow; they do not expose the local control API to the network.

## Localization and changes

Visible UI text belongs in both locale files. Keep the English and German keys in parity and use the translation helper instead of hard-coded component text. Backend failures should be rendered from stable message keys with a translated fallback.

When changing a frontend action, update its backend contract tests and the relevant bilingual player or provider documentation. Useful checks include:

```bash
./.venv/bin/python -m unittest tests.core.test_frontend_defaults
./.venv/bin/python -m unittest tests.core.test_lan_discovery_frontend
./.venv/bin/python -m unittest tests.core.test_fx_core tests.core.test_hud_shell tests.core.test_ui_preferences
pwsh -File tools/scripts/verify-i18n.ps1
```
