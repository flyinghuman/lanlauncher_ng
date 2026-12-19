# Referenz zum Spieleablauf

Diese Seite beschreibt die Ordner- und Startkonventionen für Mitwirkende und Personen, die Spieleinträge vorbereiten. Die Anleitung für Spieler steht unter [LANLauncherNG benutzen](lanlauncher-nutzen.md).

## Bibliotheksstruktur

Spieleordner liegen unter dem gewählten Bibliothekspfad, normalerweise als `<library>/<game_id>`. Die Ordner-ID ist der Schlüssel des Katalogs und Providers und sollte stabil bleiben. Einen synchronisierten Ordner nicht umbenennen, ohne auch Katalogeintrag und Providerkonfiguration anzupassen.

Jedes verteilte Spiel kann `<library>/<spiel_id>/metadata.json` oder `<library>/<spiel_id>/.iroh/metadata.json` enthalten. Den Feld- und Pfadvertrag beschreiben [`game-metadata.md`](game-metadata.md#json-format) und das Schema `schemas/game-metadata-v1.schema.json`. `distribution.archive` kann ein `.rar`-, `.tar.gz`- oder Legacy-Archiv samt SHA-256 nennen. Medien- und Archivpfade gelten relativ zur Metadatendatei. Ein verteiltes Spiel wird nach `<library>/<spiel_id>/.iroh` geladen: Von dort wird das Archiv nach `local/` entpackt, Metadaten, weitere benötigte Dateien und Startdateien werden in den Spieleordner kopiert. Das Entfernen der heruntergeladenen Daten lässt das entpackte Spiel installiert. Ein LAN-Server veröffentlicht je ausgewähltem Spieleordner einen Kanal, auch für rein lokale Ordner, die nicht in der globalen LLNG-Datenbank stehen: die heruntergeladenen Originale, falls vorhanden, sonst den Spieleordner ohne `local/` und versteckte Dateien. Der private Katalog liegt in `<library>/locallansync/.iroh/index.json`. Rein lokale Katalogeinträge sind davon getrennt: Ihr Eintrag liegt in der LLNG-Datenbank, ihre bearbeitbaren Metadaten unter `metadata/` in der Bibliothek. Sie werden nicht automatisch im LAN geteilt; ein Ordner kann aber ausdrücklich dafür ausgewählt werden.

## Installation und Aktualisierung

LLNG wartet auf den Abschluss der Synchronisierung und die Verfügbarkeit des konfigurierten Archivs. Danach wird es nach `local/` entpackt. Ohne expliziten Archivpfad sucht LLNG der Reihe nach nach dem Legacy-Archiv des Spiels, `<spiel_id>.rar` und `<spiel_id>.tar.gz`. Die konfigurierte SHA-256-Prüfsumme wird bei der Installation nicht geprüft (der Sync-Provider prüft jeden übertragenen Block). Verteilungs-Metadaten können zusätzlich den Pfad zur `version.ini` im Archiv festlegen; LLNG vergleicht diese Version mit dem signierten Indexziel, bevor eine Datei an ihren Platz kommt. Ein `.tar.gz` wird nur einmal von vorne nach hinten gelesen. Ändert sich die Indexversion, markiert LLNG ein installiertes Spiel als aktualisierbar und startet das automatische Update erst wenn der Download vollständig ist. Bei `.tar.gz` werden Pfadwechsel, Links und spezielle Dateitypen zurückgewiesen. Falls vorhanden, werden danach `game_setup.cmd` oder `game_setup.sh` ausgeführt. Eine abgeschlossene Installation enthält üblicherweise einen Ordner `local/`; `version.ini` liefert, sofern vorhanden, die installierte Version.

LAN-Spieleordner werden bei Bedarf synchronisiert. LLNG wartet auf den Repository-Snapshot, mountet ihn nur während Installation oder Aktualisierung und hebt den Mount danach auf. Bei aktivierter Option **Nur Archive synchronisieren** startet das Entpacken erst nach der Aktion **Trotzdem installieren**.

Eine Deinstallation entfernt den installierten Ordner `local/` und Launcher-Hilfsskripte. Synchronisiertes Paket und Archiv bleiben standardmäßig erhalten. Das Aufheben einer LAN-Freigabe oder das Entfernen eines Katalogeintrags löscht keine Clientdateien. Unvollständige Downloads werden aus dem sichtbaren Katalogstatus entfernt. Installierte Kopien bleiben erhalten, können aber erst nach Rückkehr der Freigabe wieder synchronisieren.

„Spiel löschen“ entfernt den ganzen Spielordner samt heruntergeladener Synchronisationsdaten und einem teilweise installierten Spiel. Zuerst wird das Kanäle von LLNG Share des Spiels geschlossen und gelöscht; gelingt das nicht, wird nichts gelöscht und der Grund auf der Spielseite angezeigt. Ein laufender Download wird beendet. Während der Installation ist das Löschen gesperrt.

## Startkonvention

Standardmäßig startet der Client `game_start.cmd` unter Windows beziehungsweise `game_start.sh` unter Linux. Für die Aktion **Server starten** kann `server_start.cmd` oder `server_start.sh` vorhanden sein. `game_start.file` in den Metadaten ersetzt den Client-Startpfad; `game_start.args` werden an die bisherigen Argumente angehängt:

1. Pfad des Spieleordners
2. Spiel-ID
3. ausgewählte Sprache
4. Spielername

Argumente können die Platzhalter `$GAMEDIR`, `${GAMEDIR}`, `%GAMEDIR%`, `GAME_DIR` oder `GAME_PATH` verwenden. Als Startdatei sind nur sichere relative Pfade innerhalb des Spieleordners zulässig.

Unter Linux führt LLNG native `.sh`-Startdateien über `sh` aus. Dadurch benötigen synchronisierte, schreibgeschützte Dateien keine Ausführungsrechte. Der Installationsscan wertet ein Spiel als installiert, wenn sein Ordner `local/` und eine Startdatei vorhanden sind (rein lokale Spiele benötigen nur eine Startdatei). Windows-`.cmd`-Startdateien verwenden bei entsprechender Konfiguration die Kompatibilitätslaufzeit `wine`, `proton` oder `proton-ge`; eine pro Spiel gesetzte Laufzeit kann die globale Einstellung überschreiben. Proton-Präfixe werden getrennt unter `<library>/<game_id>/.compatdata/` angelegt.

Metadatenfelder und Installationsaufgaben beschreibt [Spiele-Metadaten](game-metadata.md). Die lokale HTTP-API ist unter [Kernservice](kernservice.md) dokumentiert.
