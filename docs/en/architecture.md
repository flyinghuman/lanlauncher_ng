# Architecture (English)

## High-level components
- `src/core`: backend core service
- `src/frontend`: modern UI
- `tools`: scripts and tool manifests
- `vendor`: bundled binaries and licenses
- `packaging`: platform packaging scripts

## Backend modules
- `catalog`: game and tool metadata APIs
- `sync`: provider abstraction + concrete adapters
- `launcher`: install/start/repair/uninstall orchestration
- `platform`: Windows/Linux OS integrations
- `api`: HTTP/WebSocket endpoints

## Dependency strategy
- Prefer stdlib and low-footprint libraries.
- New heavy dependencies require an ADR.
- Planned LAN party features (chat, orders, shared files, votes, tournaments, mini-games) share one server-to-client event channel: Server-Sent Events plus JSON POST over a separate, authenticated LAN listener in server mode, relayed by each client's local core to its frontend. Standard library only; WebSockets are deferred until measured game latency requires them. Status: accepted, see [ADR-0004](../shared/adr/ADR-0004.md). The foundation (client identity, event bus, LAN listener on TCP 28385, relay) is implemented in `src/core/party` behind the `lan_party` feature flag; no dependency was added. Minigames that a client opens run on that client, which listens on TCP 28385 only while it hosts and only for game traffic; players reach it directly with server-issued tickets, with the server as fallback ([ADR-0005](../shared/adr/ADR-0005.md), `src/core/party/hosting.py`). Both HTTP servers (local API and LAN listener) send without Nagle's algorithm (`TCP_NODELAY`), so frequent small events are not held back until the reader's delayed ACK, and queue up to 128 waiting connections. The LAN listener speaks HTTP/1.1 with keep-alive: a client sends its actions over a few kept-open connections (`src/core/party/connections.py`) instead of opening one per action; event streams and answers that leave a request body unread still close their connection. Connections between launchers are masked (`src/core/party/masking.py`): a first line that is not HTTP names a random value, the listener confirms, and all further bytes in both directions are XORed with a key made from it, so HTTP-inspecting virus scanners and proxies neither buffer, cache nor drop party traffic. This is no encryption. A listener still answers plain HTTP from older launchers, and a client falls back to plain HTTP for a listener that does not confirm. The browser hop on loopback must stay HTTP; its event streams are sent with `no-store, no-transform`, `X-Accel-Buffering: no` and a 2 KB opening comment, and JSON answers with `no-store`.
- LAN party schedule (`src/core/party/schedule.py`): the server keeps one plan (settings and entries, UTC milliseconds) in `lan/party-schedule.json`, written atomically, and one timer that wakes at least every 30 s to announce reminders and starts (`schedule.reminder`, `schedule.started`) once per entry. The timer runs only while the machine serves the party (`PartySchedule.set_active` from `PartyHub.refresh`), so a device that was a server before never announces from stale data. The optional ready check goes through the existing `ready.start` action. Calendar maths (snapping, day columns, lanes) is DOM-free code in `app.js` that the tests run under Node; drag and resize use Pointer Events. The iCalendar export is built by hand (`export_ics`). No dependency was added.
- The default provider is `llng-share` (`native/llng-share`, Rust on [iroh](https://iroh.computer)), a bundled child process that LLNG controls with JSON lines over standard input and output: no API port, no driver, no elevated rights, and it ends with LLNG. The Python standard library offers neither NAT traversal with relay fallback nor encrypted peer connections, which is why this native program exists; it adds no Python dependency and no end-user service. It shares folders as signed channels of hashed pieces, finds peers through the publisher's key, multicast DNS and known peers, and keeps files only once on disk. `src/core/sync/share_provider.py` is its adapter. License notices of its Rust dependencies ship in `vendor/licenses/llng-share`. See [ADR-0007](../shared/adr/ADR-0007.md).

## Offline helper tools
- Linux Wine helper assets can be staged in the synced provider tree under `<library>/ng_provider/tools/`.
- `winetricks` is consumed directly from `<library>/ng_provider/tools/winetricks/winetricks` when present, with shared cache data under `<library>/ng_provider/tools/winetricks/cache`.
- `protontricks` offline installers can be distributed alongside it under `<library>/ng_provider/tools/protontricks/` for air-gapped client setup.
- Launcher-managed game prefixes for `wine`, `proton`, and `proton-ge` live under `<library>/<game_id>/.compatdata/<runtime>`. Package installs and game launches use the same per-game environment.

## Native window on Windows (ADR-0006)

`native/llng-window` (Rust, `windows` and `webview2-com` crates, MIT/Apache-2.0, WebView2 loader linked statically) builds `vendor/bin/windows-amd64/llng-window.exe` with `tools/scripts/build-llng-window.sh` (cargo-xwin cross build, manifest checksum refreshed). It is the Windows start point: it starts the bundled Python backend without a console, embeds the UI in WebView2, hides to the tray on close and ends the backend on Quit (`GET /app/shutdown`). The backend follows the window process (`LLNG_WINDOW_PID`, `wait_for_process_exit`) and ends when it is gone. The tool is optional in `tools/manifest.json`; without it or the WebView2 runtime the browser app mode is used. The window program is not a new end-user service dependency and adds no Python dependency. The API and party servers bind their ports exclusively on Windows so a second launcher cannot share a port.

The Windows self-update runs in the same program: `llng-window.exe --update ... -- <updater command>` (copied out of the install folder first) shows progress in an LLNG-styled window, runs `llng-updater.ps1` hidden, restarts the launcher afterwards and the updater repoints old `run.bat` shortcuts to `llng-window.exe` (LLNG-418). The notice is a console-style log of the update steps (the updater prints `LLNG-STEP:<key>` lines, the texts come from the page's language), scrolled to the end. When the install folder needs administrator rights, the updater starts the staged copy, named `LLNG Updater.exe`, with `--elevated-run` so that the Windows approval prompt names "LLNG Updater" and not PowerShell; the elevated PowerShell runs hidden and its output reaches the log through a temporary file (LLNG-499). Without the bundled program the updater keeps its console window and elevates PowerShell itself.

The native window turns the WebView2 reputation check (Microsoft Defender SmartScreen) off (`IsReputationCheckingRequired = false`): it only shows the launcher's own local pages and hands other links to the default browser, so no lookup at Microsoft is needed. This also avoids the SmartScreen notice duty of the WebView2 license terms (section 9a). The browser fallback window is the user's own browser and keeps its settings.
