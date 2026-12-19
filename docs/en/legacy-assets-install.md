# Legacy Assets and Install Logic

This page applies to the legacy Resilio flow only. LLNG Share uses the bundled binary and `share_*` config keys instead.

## Integrated legacy payloads
- Legacy game artwork copied to `src/frontend/assets/games` and included in packages.
- Legacy game catalog DB copied to `data/legacy/game.db` in packaged builds.
- Resilio Sync is not bundled. Provide your own local installation and point the launcher at it.
- LLNG Share is bundled with LANLauncherNG and does not need a separate local install.
- Default local drop-in paths are gitignored on purpose:
  - `vendor/bin/windows-amd64/btsync.exe`
  - `vendor/bin/linux-x64/rslsync`
  - `vendor/licenses/resilio/llng.btskey`
- Installers look for these filenames next to the setup package or install script and copy them into the correct locations automatically:
  - `btsync.exe` on Windows
  - `rslsync` on Linux
  - `llng.btskey` on both platforms
  - `bootstrap.json` for custom provider presets
    - seed entries may declare `game_provider_type: resilio|iroh`
- Games of the legacy provider catalog carry no `game_provider_type`, only a Resilio secret as key; LLNG treats such entries as Resilio games. Entries without a type and without a Resilio secret keep the LLNG Share default.
- The result of "Install Game" appears in the console of the game page, with the reason on failure; the log records every start as `game_sync_start game_id=… provider=… ok=… message=…`.
- Windows note: if Resilio provides a setup executable, rename the downloaded file to `btsync.exe` before placing it next to the LANLauncherNG installer.
- If you prefer a different location, set `sync_binary_path` and `sync_license_key_path` in `config/core.json` or via `LLNG_SYNC_BINARY_PATH` and `LLNG_SYNC_LICENSE_KEY_PATH`.
- Resilio config remains local-only:
  - `config/resilio/config.json`
  - `config/resilio/config.yml`

## Install/start scripts
- Installation is handled by launcher logic:
  - retain the archive format of legacy Resilio content; new game packages may use `.rar` or `.tar.gz` and declare the archive in the game's `metadata.json`.
  - `.rar` and legacy archives are extracted with UnRAR. Windows uses the bundled `unrar.exe`; Linux currently expects `unrar` on `PATH`. `.tar.gz` uses the Python standard library.
- Start scripts remain game-local legacy scripts:
  - `<library>/<game_id>/game_start.cmd`
  - `<library>/<game_id>/server_start.cmd`
- Linux compatibility wrapper:
  - `scripts/wrappers/linux/run-cmd-wrapper.sh`
  - used only when no `game_start.sh`/`server_start.sh` exists.

## Installed-game detection
- Downloaded games require a `local/` directory and a launch file in the game folder (or the launch file declared in `metadata.json`).
- Local-only games require their launch file. The launcher scans these files directly.

## API support
- Install script lookup endpoint:
  - `GET /catalog/games/{id}/install-script`
