# Packaging a Game for LLNG Share (iroh)

This guide is for anyone who wants to turn a game into a package that LLNG distributes over LLNG Share (iroh), so that every computer at a LAN party can fetch it from the server or from each other. It covers the folder layout, the metadata, the launch scripts, publishing and testing. It contains no secrets and needs none from you except the two keys LLNG Share creates for you (see [Keys](#keys)).

Read [Game Metadata](game-metadata.md) for every metadata field and [Sync Provider](sync-provider.md) for how channels work.

## Choose a route

| Route | For | Needs |
| --- | --- | --- |
| **LAN server share** | Games for your own event | A running LLNG in server mode. No keys, no signing. |
| **Own channel** | Games you want to hand to other LLNG servers or friends | `llng-share publish`, a token you pass on. |
| **Public catalog** | Games every LLNG installation should list | The maintainers sign your entry into the game index. You send them the metadata and a read-only token. |

Start with the first route. The others only add a token and a signature on top of the same folder.

## 1. Check the game

- The game must be allowed to be redistributed (open source or explicit permission). Do not package commercial games you may not copy.
- It must work in a LAN without internet: no account login, no online activation, no mandatory update check. Note what it needs to find other players (a broadcast, a server address or a lobby).
- Decide the platforms. A game can ship `linux/` and `win/` side by side.

## 2. Folder layout

Use a stable, lowercase `game_id`; it is the folder name and the sync key and must not change later.

```text
<game_id>/
  <game_id>.tar.gz     archive with linux/, win/ and version.ini  (what players install)
  game_start.sh        Linux start script
  game_start.cmd       Windows start script (CRLF line endings)
  metadata.json        title, description, version, archive, launch notes
  version.ini          the version, identical to the one inside the archive
  cover.jpg            optional media, paths relative to metadata.json
```

- The archive is named exactly `<game_id>.tar.gz` (or `.rar`), without a version in the file name. It must contain the `version.ini` declared in the metadata. LLNG compares it with the version in the index before it unpacks anything.
- Extraction refuses absolute paths, `..`, symbolic links and special files. Create the archive from the game folder with plain files only (`tar czf`), and do not ship installers: unpack them yourself (for example `7z x` for NSIS or Inno Setup installers) and never run them.
- Remove installer leftovers such as `Uninstall.exe`.
- Put everything the game writes (settings, profiles) into files named in `editable_files`, so that LLNG copies them next to the installed game instead of overwriting them on updates.

### version.ini

```ini
[version]
version=20261221
```

Raise the version for every change; clients only take higher versions.

### Start scripts

The names are fixed: `game_start.sh` and `game_start.cmd`. LLNG starts `.sh` through `sh`, so no execute bit is needed. Both scripts change to the unpacked game (`local/<platform>/`) and start it; extra arguments are passed through.

```sh
#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$ROOT/local/linux"
exec ./run_game.sh "$@"
```

```bat
@echo off
setlocal
cd /d "%~dp0local\win"
start "" game.exe %*
```

For games that connect to a host, add `game_start.join_args` to the metadata: `"join_args": ["+connect", "${SERVER_ADDRESS}:8303"]`. **Play too** in the party lobby then starts the game with the address of the player being joined.

### metadata.json

```json
{
  "game_id": "example-game",
  "title": { "en": "Example Game", "de": "Beispielspiel" },
  "description": { "en": "Short description.", "de": "Kurze Beschreibung.", "fr": "Courte description." },
  "publisher": "Example Studio",
  "release_year": 2024,
  "genre": { "en": "Racing", "de": "Rennspiel" },
  "genre_id": 4,
  "category": "Racing",
  "kind": "game",
  "version": "20261221",
  "lan_supported": true,
  "max_players": "8",
  "master_required": false,
  "size_gb": 1.8,
  "runner": "native",
  "runtime_support": ["native", "windows"],
  "game_provider_type": "iroh",
  "website_url": "https://example.org/",
  "community_url": "https://example.org/forum",
  "discord_url": "https://example.org/discord",
  "download_url": "https://example.org/download",
  "page_url": "https://example.org/game",
  "media": {
    "image_url": "https://example.org/cover.jpg",
    "image_source_url": "https://example.org/",
    "video_url": "https://www.youtube.com/watch?v=example",
    "video_title": "Example Game trailer"
  },
  "image": "cover.jpg",
  "video": "trailer.mp4",
  "links": [
    { "label": { "en": "Website", "de": "Webseite" }, "url": "https://example.org/" }
  ],
  "game_start": {
    "file": "",
    "args": [],
    "join_args": ["--server", "${SERVER_ADDRESS}"]
  },
  "installer_tasks": [
    { "name": "protontricks", "args": "vcrun2019" }
  ],
  "distribution": {
    "schema_version": 1,
    "archive": {
      "file": "example-game.tar.gz",
      "format": "tar.gz",
      "sha256": "<64-hex checksum of the archive>",
      "version_file": "version.ini"
    }
  },
  "llng": {
    "schema_version": 1,
    "distribution": {
      "provider": "iroh",
      "token": "llng1:<128 hex>",
      "editable_files": ["game_start.sh", "game_start.cmd", "settings.ini"]
    }
  }
}
```

Only `game_id`, `title`, `version`, `distribution` and `llng` are needed for a working package; everything else is optional and shown in the library or the catalog. The example lists every field so you can pick what applies:

- `title`, `description`, `genre`, link `label`: a plain string or a locale map (`en`, `de`, `fr`); `description` falls back to English.
- `kind`: `game` (default) or `tool` (for example a network boot image; tools need no archive).
- `runner`: `native`, `wine`, `proton`, `proton-ge`, `auto`, `windows` or empty; `runtime_support` lists the platforms the package covers. `size_gb` is the unpacked size.
- `media.*` are external source URLs for the catalog; `image` and `video` are local files next to `metadata.json`.
- `game_start.file`/`args` override the default `game_start.sh`/`.cmd` discovery; `join_args` is used by **Play too** (`${SERVER_ADDRESS}` is replaced).
- `installer_tasks`: Windows dependencies installed on first start (Wine/Proton only).
- `llng.distribution.token` is the read-only `llng1:` token that `llng-share publish` prints. Add it after publishing; leave it out in a LAN-only folder. `editable_files` are files players may change without losing them on an update. Never put an owner token or key here.

Compute the checksum with `sha256sum example-game.tar.gz`. `runner` is a hint for Linux: `native`, `wine`, `proton`, `proton-ge`. Windows-only games set `proton`. Check the folder with `python tools/scripts/lint_game_metadata.py <folder-containing-the-game-folders>` from the LLNG source tree.

## 3. Test locally first

1. Copy the folder to a LLNG library as `<library>/<game_id>/` and unpack the archive into `local/` yourself or start an install from the launcher.
2. Start the game from the launcher on Linux and Windows. Check the launcher log if it does not start.
3. Play with a second computer on an isolated network if the game is multiplayer.

## 4. Route A: share it from your LAN server

1. In LLNG (server mode) open **Settings → LAN server**. Folders of games LLNG does not know yet are listed under **Available games**; tick the folder to share it.
2. The server publishes the folder as a channel and lists it in the LAN catalog. Clients that are paired with the server see it in the library and download it on demand. Complete clients serve others too, so the server is not the bottleneck.

Nothing leaves your network and no keys are involved.

## 5. Route B: publish a channel yourself

`llng-share` is the bundled program (`vendor/bin/<platform>/llng-share`). It needs a state folder in which it keeps its keys and channel data:

```bash
llng-share publish ./share-state example-game=./example-game
```

It prints a line `TICKET llng1:<128 hex> example-game` and keeps serving the folder; leave it running (or run the LLNG server, which does the same for you). Everyone who has the token can read the channel, so hand it out like the event's content. To fetch it on another machine:

```bash
llng-share get ./other-state llng1:<token> ./target-folder
```

Add `@<ip>:4433` to the token if the machines cannot find each other by themselves. On a LAN without internet, peers are found through multicast DNS.

Changing the folder and publishing again raises the channel revision; clients download only the changed 4 MiB pieces.

### Keys

The state folder holds two kinds of secrets: `node.key` (the identity of the publisher) and `keys/<name>.key` (the signing key of one channel). **Back both up and never copy them into a game folder, an archive, a repository or a chat.** Losing either changes the token of the channel; leaking either lets someone else publish in your name. The token itself is read-only and may be passed on.

## 6. Route C: public catalog

For the shared catalog, send the maintainers your `metadata.json`, the read-only token and the source of the game. A maintainer adds the entry to the game index, signs it with the publisher key, and publishes the index. Nobody else holds that key; do not ask for it and do not put it anywhere. Clients accept only entries signed by a registered publisher, so an unsigned entry is ignored.

## Updating a game

1. Raise `version` in `metadata.json` and in `version.ini` (inside the archive and next to it).
2. Rebuild the archive and the checksum, publish again.
3. Clients see the higher version and update; the files named in `editable_files` keep the player's changes.

## Troubleshooting

- **The game is not offered:** check the id, that the `version.ini` is inside the archive and equals the declared version, and that the folder is not hidden.
- **Install fails with a message about the archive:** the archive contains links, absolute paths or special files.
- **Download waits for a source:** the publisher or another complete peer is not reachable; check the firewall (UDP 4433) and `data/logs/llng-share.log`.
