# Ein Spiel für LLNG Share (iroh) paketieren

Diese Anleitung richtet sich an alle, die ein Spiel so paketieren wollen, dass LLNG es über LLNG Share (iroh) verteilt und jeder Rechner einer LAN-Party es vom Server oder von anderen Teilnehmern holen kann. Sie behandelt Ordneraufbau, Metadaten, Startskripte, Veröffentlichen und Testen. Es kommen keine Geheimnisse vor; nötig sind nur die zwei Schlüssel, die LLNG Share selbst anlegt (siehe [Schlüssel](#schlussel)).

Alle Metadatenfelder stehen in [Spiele-Metadaten](game-metadata.md), die Funktionsweise der Kanäle in [Sync-Provider](sync-provider.md).

## Weg wählen

| Weg | Für | Voraussetzung |
| --- | --- | --- |
| **LAN-Server-Freigabe** | Spiele für die eigene Veranstaltung | Laufendes LLNG im Servermodus. Keine Schlüssel, keine Signatur. |
| **Eigener Kanal** | Spiele für andere LLNG-Server oder Freunde | `llng-share publish`, ein Token zum Weitergeben. |
| **Öffentlicher Katalog** | Spiele, die jede LLNG-Installation listen soll | Die Maintainer signieren den Eintrag in den Spieleindex. Du schickst Metadaten und ein Nur-Lese-Token. |

Beginne mit dem ersten Weg. Die anderen setzen auf demselben Ordner nur Token und Signatur auf.

## 1. Spiel prüfen

- Das Spiel muss weitergegeben werden dürfen (Open Source oder ausdrückliche Erlaubnis). Keine kommerziellen Spiele paketieren, die du nicht kopieren darfst.
- Es muss im LAN ohne Internet laufen: keine Kontoanmeldung, keine Online-Aktivierung, keine Pflicht zur Update-Prüfung. Notiere, wie es andere Spieler findet (Broadcast, Serveradresse oder Lobby).
- Plattformen festlegen. Ein Spiel kann `linux/` und `win/` nebeneinander mitbringen.

## 2. Ordneraufbau

Nimm eine stabile, kleingeschriebene `game_id`; sie ist Ordnername und Sync-Schlüssel und darf sich später nicht ändern.

```text
<game_id>/
  <game_id>.tar.gz     Archiv mit linux/, win/ und version.ini  (wird beim Spieler installiert)
  game_start.sh        Linux-Start
  game_start.cmd       Windows-Start (Zeilenenden CRLF)
  metadata.json        Titel, Beschreibung, Version, Archiv, Starthinweise
  version.ini          Version, identisch mit der im Archiv
  cover.jpg            optionale Medien, Pfade relativ zu metadata.json
```

- Das Archiv heißt genau `<game_id>.tar.gz` (oder `.rar`), ohne Version im Namen. Es muss die in den Metadaten genannte `version.ini` enthalten. LLNG vergleicht sie mit der Version im Index, bevor etwas entpackt wird.
- Beim Entpacken werden absolute Pfade, `..`, symbolische Links und Sonderdateien abgelehnt. Das Archiv also nur mit normalen Dateien erzeugen (`tar czf`) und keine Installer mitliefern: Installer selbst entpacken (zum Beispiel `7z x` bei NSIS oder Inno Setup) und nie ausführen.
- Installer-Reste wie `Uninstall.exe` entfernen.
- Alles, was das Spiel schreibt (Einstellungen, Profile), gehört in Dateien, die unter `editable_files` stehen. LLNG kopiert sie neben das installierte Spiel und überschreibt sie bei Updates nicht.

### version.ini

```ini
[version]
version=20261221
```

Die Version bei jeder Änderung erhöhen; Clients nehmen nur höhere Versionen.

### Startskripte

Die Namen sind fest: `game_start.sh` und `game_start.cmd`. LLNG startet `.sh` über `sh`, ein Ausführungsrecht ist nicht nötig. Beide Skripte wechseln in das entpackte Spiel (`local/<Plattform>/`) und starten es; weitere Argumente werden durchgereicht.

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

Für Spiele, die sich mit einem Host verbinden, trägt man `game_start.join_args` in die Metadaten ein: `"join_args": ["+connect", "${SERVER_ADDRESS}:8303"]`. **Mitspielen** in der Party-Lobby startet das Spiel dann mit der Adresse des Spielers, dem man beitritt.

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
      "sha256": "<64 Hex-Zeichen, Prüfsumme des Archivs>",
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

Für ein funktionierendes Paket genügen `game_id`, `title`, `version`, `distribution` und `llng`; alles andere ist optional und erscheint in der Bibliothek oder im Katalog. Das Beispiel nennt jedes Feld, damit man auswählen kann:

- `title`, `description`, `genre`, Link-`label`: ein einfacher Text oder eine Sprachtabelle (`en`, `de`, `fr`); `description` fällt auf Englisch zurück.
- `kind`: `game` (Vorgabe) oder `tool` (zum Beispiel ein Netzwerk-Boot-Image; Tools brauchen kein Archiv).
- `runner`: `native`, `wine`, `proton`, `proton-ge`, `auto`, `windows` oder leer; `runtime_support` nennt die vom Paket abgedeckten Plattformen. `size_gb` ist die entpackte Größe.
- `media.*` sind externe Quell-URLs für den Katalog; `image` und `video` sind lokale Dateien neben `metadata.json`.
- `game_start.file`/`args` überschreiben die Standardsuche nach `game_start.sh`/`.cmd`; `join_args` nutzt **Mitspielen** (`${SERVER_ADDRESS}` wird ersetzt).
- `installer_tasks`: Windows-Abhängigkeiten, die beim ersten Start installiert werden (nur Wine/Proton).
- `llng.distribution.token` ist das Nur-Lese-Token `llng1:`, das `llng-share publish` ausgibt. Man trägt es nach dem Veröffentlichen ein und lässt es in einem reinen LAN-Ordner weg. `editable_files` sind Dateien, die Spieler ändern dürfen, ohne dass ein Update sie überschreibt. Nie ein Owner-Token oder einen Schlüssel eintragen.

Die Prüfsumme liefert `sha256sum example-game.tar.gz`. `runner` ist ein Hinweis für Linux: `native`, `wine`, `proton`, `proton-ge`; reine Windows-Spiele setzen `proton`. Den Ordner prüft man mit `python tools/scripts/lint_game_metadata.py <Ordner mit den Spieleordnern>` im LLNG-Quellbaum.

## 3. Zuerst lokal testen

1. Den Ordner als `<Bibliothek>/<game_id>/` in eine LLNG-Bibliothek kopieren und das Archiv selbst nach `local/` entpacken oder die Installation im Launcher starten.
2. Das Spiel unter Linux und Windows aus dem Launcher starten. Startet es nicht, hilft das Launcher-Log.
3. Bei Mehrspielerspielen mit einem zweiten Rechner in einem abgeschotteten Netz spielen.

## 4. Weg A: Über den LAN-Server freigeben

1. In LLNG (Servermodus) **Einstellungen → LAN-Server** öffnen. Ordner von Spielen, die LLNG noch nicht kennt, stehen unter **Verfügbare Spiele**; den Ordner ankreuzen.
2. Der Server veröffentlicht den Ordner als Kanal und führt ihn im LAN-Katalog. Mit dem Server gekoppelte Clients sehen das Spiel in der Bibliothek und laden es bei Bedarf. Vollständige Clients versorgen andere mit, der Server ist also kein Flaschenhals.

Nichts verlässt dein Netz, und es sind keine Schlüssel im Spiel.

## 5. Weg B: Einen Kanal selbst veröffentlichen

`llng-share` ist das gebündelte Programm (`vendor/bin/<Plattform>/llng-share`). Es braucht einen Statusordner, in dem es Schlüssel und Kanaldaten hält:

```bash
llng-share publish ./share-state example-game=./example-game
```

Es gibt eine Zeile `TICKET llng1:<128 Hex> example-game` aus und bietet den Ordner weiter an; es muss laufen bleiben (oder man nutzt den LLNG-Server, der dasselbe übernimmt). Jeder mit dem Token kann den Kanal lesen, also gibt man ihn wie den Inhalt der Veranstaltung weiter. Auf einem anderen Rechner holt man ihn so:

```bash
llng-share get ./other-state llng1:<Token> ./Zielordner
```

Finden sich die Rechner nicht von selbst, hängt man `@<IP>:4433` an das Token. In einem LAN ohne Internet werden Teilnehmer über Multicast-DNS gefunden.

Wer den Ordner ändert und erneut veröffentlicht, erhöht die Revision des Kanals; Clients laden nur die geänderten 4-MiB-Stücke.

### Schlüssel

Der Statusordner enthält zwei Arten von Geheimnissen: `node.key` (Identität des Publishers) und `keys/<Name>.key` (Signaturschlüssel eines Kanals). **Beide sichern und nie in einen Spieleordner, ein Archiv, ein Repository oder einen Chat kopieren.** Geht einer verloren, ändert sich das Token des Kanals; wird einer weitergegeben, kann jemand in deinem Namen veröffentlichen. Das Token selbst ist nur lesend und darf weitergegeben werden.

## 6. Weg C: Öffentlicher Katalog

Für den gemeinsamen Katalog schickst du den Maintainern deine `metadata.json`, das Nur-Lese-Token und die Quelle des Spiels. Ein Maintainer nimmt den Eintrag in den Spieleindex auf, signiert ihn mit dem Publisher-Schlüssel und veröffentlicht den Index. Diesen Schlüssel hat sonst niemand; frage nicht danach und lege ihn nirgends ab. Clients akzeptieren nur Einträge eines registrierten Publishers, ein unsignierter Eintrag wird ignoriert.

## Ein Spiel aktualisieren

1. `version` in `metadata.json` und in `version.ini` (im Archiv und daneben) erhöhen.
2. Archiv und Prüfsumme neu erzeugen, erneut veröffentlichen.
3. Clients sehen die höhere Version und aktualisieren; Dateien unter `editable_files` behalten die Änderungen des Spielers.

## Fehlersuche

- **Das Spiel wird nicht angeboten:** ID prüfen, ob die `version.ini` im Archiv liegt und der angegebenen Version entspricht, und ob der Ordner versteckt ist.
- **Installation scheitert mit Archivmeldung:** Das Archiv enthält Links, absolute Pfade oder Sonderdateien.
- **Download wartet auf eine Quelle:** Publisher oder ein anderer vollständiger Teilnehmer ist nicht erreichbar; Firewall (UDP 4433) und `data/logs/llng-share.log` prüfen.
