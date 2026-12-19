# Legacy-Assets und Installationslogik

Diese Seite gilt nur für den Legacy-Resilio-Pfad. LLNG Share verwendet das gebündelte Binärprogramm und die `share_*`-Konfigurationsschlüssel.

## Integrierte Legacy-Payloads
- Legacy-Spielgrafiken wurden nach `src/frontend/assets/games` kopiert und werden paketiert.
- Legacy-Spielkatalog-DB wird in paketierten Builds nach `data/legacy/game.db` kopiert.
- Resilio Sync wird nicht mit ausgeliefert. Verwende eine lokale Installation und verknüpfe sie mit dem Launcher.
- LLNG Share wird mit LANLauncherNG gebündelt und benötigt keine separate lokale Installation.
- Standard-Lokalpfade sind absichtlich in `.gitignore` eingetragen:
  - `vendor/bin/windows-amd64/btsync.exe`
  - `vendor/bin/linux-x64/rslsync`
  - `vendor/licenses/resilio/llng.btskey`
- Der Installer sucht automatisch nach diesen Dateien im selben Ordner wie das Setup bzw. das Installskript und kopiert sie an die richtigen Stellen:
  - `btsync.exe` unter Windows
  - `rslsync` unter Linux
  - `llng.btskey` auf beiden Plattformen
  - `bootstrap.json` für eigene Provider-Vorgaben
    - Seed-Einträge können `game_provider_type: resilio|iroh` angeben
- Spiele aus dem Katalog des Legacy-Providers haben keinen `game_provider_type`, sondern nur ein Resilio-Secret als Schlüssel; LLNG behandelt solche Einträge als Resilio-Spiele. Einträge ohne Typ und ohne Resilio-Secret behalten die LLNG Share-Vorgabe.
- Das Ergebnis von „Spiel installieren“ erscheint in der Konsole der Spieleseite, bei einem Fehlschlag mit Grund; das Log hält jeden Start als `game_sync_start game_id=… provider=… ok=… message=…` fest.
- Windows-Hinweis: Wenn Resilio ein Setup-Programm liefert, die Datei vor dem Ablegen neben dem LANLauncherNG-Installer in `btsync.exe` umbenennen.
- Wenn du andere Pfade nutzen willst, setze `sync_binary_path` und `sync_license_key_path` in `config/core.json` oder über `LLNG_SYNC_BINARY_PATH` und `LLNG_SYNC_LICENSE_KEY_PATH`.
- Die Resilio-Konfiguration bleibt lokal:
  - `config/resilio/config.json`
  - `config/resilio/config.yml`

## Installations-/Startskripte
- Installation erfolgt über Launcher-Logik:
  - das Archivformat der Legacy-Resilio-Inhalte bleibt erhalten; neue Pakete können `.rar` oder `.tar.gz` verwenden und das Archiv in der spiel-eigenen `metadata.json` angeben.
  - `.rar`- und Legacy-Archive werden mit UnRAR entpackt. Unter Windows wird `unrar.exe` mitgeliefert; unter Linux wird derzeit `unrar` im `PATH` erwartet. `.tar.gz` verwendet die Python-Standardbibliothek.
- Startskripte bleiben als spiel-lokale Legacy-Skripte:
  - `<library>/<game_id>/game_start.cmd`
  - `<library>/<game_id>/server_start.cmd`
- Linux-Kompatibilitäts-Wrapper:
  - `scripts/wrappers/linux/run-cmd-wrapper.sh`
  - wird nur verwendet, wenn kein `game_start.sh`/`server_start.sh` existiert.

## Erkennung bereits installierter Spiele
- Heruntergeladene Spiele benötigen einen Ordner `local/` und eine Startdatei im Spieleordner (oder die in `metadata.json` angegebene Startdatei).
- Rein lokale Spiele benötigen ihre Startdatei. Der Launcher erkennt diese Dateien direkt durch einen Dateiscan.

## API-Unterstützung
- Endpunkt für Installskript-Lookup:
  - `GET /catalog/games/{id}/install-script`
