# Frontend-Referenz

Diese Seite dokumentiert die Browseroberfläche für Mitwirkende. Die Anleitung für Spieler steht unter [LANLauncherNG benutzen](lanlauncher-nutzen.md).

## Aufbau und Laufzeit

Die Oberfläche ist eine schlanke statische Anwendung:

- `src/frontend/app/index.html` enthält App-Rahmen und Dialog-Markup.
- `src/frontend/app/app.js` steuert Navigation, API-Aufrufe, Katalogzustand und Darstellung.
- `src/frontend/styles/main.css` enthält Komponenten-Layout und Themes; `src/frontend/styles/hud.css` wird danach geladen und sorgt für die HUD-Optik (Seitennavigation, Glas-Panels, Effektebenen).
- `src/frontend/app/fx/` enthält die HUD-Effekte: `fx-core.js` (reine Hilfsfunktionen, mit Node getestet), `fx-engine.js` (eine Canvas2D-Renderschleife) und `fx-ui.js` (die Fassade `window.LLNGFx`: Sounds, Meldungen, Gamepad, Boot-Sequenz, Cover-Neigung).
- `src/frontend/app/locales/{en,de}/ui.json` enthält übersetzte Texte.

Es ist kein Frontend-Buildschritt erforderlich. Das Backend liefert die Dateien und stellt die lokale API bereit. Eine Seitennavigation gruppiert die Ansichten in **Spielen** (Start, Wer hat was, Turniere, Minispiele), **Party** (Essen & Getränke, Jukebox, Sitzplan, Dateien, Infos) und **System** (Sync & Provider, Netzwerk, Einstellungen, Logs); Party-Ansichten erscheinen nur bei aktiver LAN-Party. **Sync & Provider** vereint den früheren Status-Tab mit den Provider-Konsolen: oben Gesamtstatus und Verkehr, darunter eine Karte je Provider und die Konsole des ausgewählten Providers. Alte Verweise auf den Status-Tab öffnen diese Ansicht. Provider-Weboberflächen werden nach Möglichkeit eingebettet und können extern geöffnet werden. Statusdaten werden per Polling aktualisiert, ohne eine geöffnete Provideransicht neu zu laden. Jede Wiederholungsanfrage setzt aus, solange ihre letzte noch unbeantwortet ist, und die häufigen geben nach sechs Sekunden auf: Ein Browser öffnet höchstens sechs Verbindungen zum Launcher, zwei davon halten die Ereignis-Streams, und aufgestaute Statusanfragen ließen Party-Aktionen (Tastenmeldungen eines Spiels, eine Chatnachricht) im Browser warten.

Die Einstellungen sind in Kategorien aufgeteilt (Profil & Aussehen, Bibliothek, Netzwerk & LAN, Sync-Provider, LAN-Server, Erweitert); ein Suchfeld filtert über alle Kategorien und klappt passende **Mehr**-Bereiche auf. Nur die selten genutzten Speicher- und Laufzeitfelder liegen unter **Mehr** (`details.settings-more`); die Bereiche Bibliothek und Netzwerk & LAN sind immer vollständig sichtbar. Die Kategorie **LAN-Server** enthält außerdem den LAN-Party-Admin (Anmeldung, Geräte, Dateigrenzen) und nebeneinander die Liste **Verfügbare Spiele** und die **Kinderliste**, jeweils mit Suchfeld. Im Servermodus ist der Freigabecode für neue Geräte eine eigene Gruppe unter Netzwerk & LAN. **Einstellungen speichern** sitzt in einer festen Leiste unten; Bereiche wie Kopplung, Provider oder LAN-Server speichern wie bisher selbst.

### HUD-Effekte

Die Effekte nutzen nur Canvas2D, CSS und WebAudio; es wird keine Grafikbibliothek mitgeliefert. `app.js` meldet lediglich Ereignisse über `LLNGFx.emit(typ, details)` (Tabwechsel, Verkehr, Lobby, Jukebox-Zustand, fertige Installationen, Chat, Durchsagen); ohne die Effektskripte funktioniert der Launcher unverändert.

- Hintergrund: Hex-Raster mit Parallaxe, Datenströme, die bei Verkehr schneller werden, Lichtpartikel und ein Live-Netzwerkgraph der LAN-Party-Lobby.
- Überlagerung: Mausschweif, Partikelexplosion bei fertiger Installation, Schnee im Dezember, der nur im Inhaltsbereich fällt und sich auf den Panels anhäuft (jede Flocke, die ein Panel erreicht, bleibt liegen; Verwehungen rutschen zu runden Haufen ab), Silvester-Countdown am 31. Dezember mit Feuerwerk um Mitternacht, Fledermäuse Ende Oktober, Eier rund um Ostern.
- Jukebox-Spektrometer am unteren Rand: echte Analysedaten, wenn dieses Gerät die Musik abspielt, sonst eine ruhige Ersatzanimation; der Hintergrund pulsiert mit dem Bass.
- Bedienelemente im HUD-Stil: kantige Buttons, Status-Chips mit leuchtender Zustandskante, quadratische Hilfe-Taste, Dropdowns mit Akzent-Pfeil; das Sprach-Dropdown kommt ohne eigene Beschriftung aus.
- Obere Leiste: Der Verkehrsverlauf (Download, Upload, Lesen und Schreiben auf der Platte) läuft halbtransparent über die ganze Leiste hinter den Bedienelementen, die neuesten Werte rechts; die Anzeige zeigt aktuellen Download, Upload und die Plattenaktivität, wechselt per Klick zwischen Linien und Balken und listet beim Überfahren alle vier Werte. Der Verlauf wird auf ein Canvas gezeichnet: Ein neuer Messwert kostet ein Neuzeichnen statt eines neu aufgebauten SVG samt Layout. Zwischen zwei Messwerten (etwa alle 1,5 Sekunden) läuft der Verlauf gleichmäßig weiter und die Skala gleitet auf eine neue Spitze, sodass das Diagramm live wirkt statt zu rucken (`traffic-motion.js`, höchstens 30 Bilder pro Sekunde). Ohne Datenverkehr, in einem verdeckten Fenster und mit **Weniger Bewegung** steht es still.
- HUD-Widget in der Seitenleiste: Spieler online und im Spiel, in der Party geteilte Gigabyte (`shared_gb` der Party-Aktion `downloads.state`: Katalog-Größe jedes Spiels mal Anzahl vollständiger Kopien) und Datenverkehr.
- Boot-Sequenz beim Start, Meldungen als „eingehende Übertragung“, 3D-Neigung und Leuchtrand in Coverfarbe bei Spielecovern, Energiebalken für Downloads, synthetisch erzeugte Oberflächen-Sounds.
- Gamepad (Standardbelegung): Stick oder Steuerkreuz bewegt den Fokus, A löst aus, B geht zurück, LB/RB wechseln den Tab, Start öffnet das Party-Dock. Alt+Pfeil hoch/runter wechselt den Tab per Tastatur.

Die Renderschleife zeichnet mit 60 fps (30 bei **Niedrig**), geht ohne Fensterfokus auf 12 fps und stoppt nach vier Sekunden ohne Fokus oder bei verdecktem Fenster, damit ein laufendes Spiel nicht mit dem Launcher um die GPU konkurriert. **Weniger Bewegung** oder die Systemeinstellung `prefers-reduced-motion` zeigt ein Standbild. Die Optik wird je Gerät in `ui_preferences` der Benutzereinstellungen gespeichert und über `POST /settings/ui` geändert (siehe unten); ungültige Werte liefern `invalid_ui_preference`.

Der normale Desktopstart öffnet ein eigenes Chromium-, Edge- oder Brave-Fenster im App-Modus. Das Abfangen von F11 und gängigen Tastenkombinationen für Entwicklertools ist best-effort, weil der Browser reservierte Tastenkombinationen vor der Webseite behandeln kann. Beim Schließen des Fensters wird das Beenden des Backends angefordert.

Rückfragen und Hinweise (zum Beispiel vor dem Löschen) erscheinen in einem eigenen Dialog der Oberfläche statt in den Boxen des Browsers (`src/frontend/app/dialog.js`). **Esc** bricht ab; bei Löschfragen ist **Abbrechen** vorausgewählt.

![Rückfrage vor dem Löschen eines Turniers](../assets/screenshots/de/dialog-confirm.webp)

## Daten- und Zuständigkeitsgrenzen

Der Katalog wird über die lokale Katalog-API des Backends geladen. Katalog, Installationsstatus, Providerstatus und Anzeigeeinstellungen sind getrennt: Ein fehlgeschlagener Statusabruf soll einen bereits angezeigten Katalog nicht verwerfen oder den letzten Fortschrittswert zurücksetzen. Während der Start wiederholt wird, bleibt die Katalog-Ladeanzeige sichtbar.

Das Frontend bearbeitet SQLite- oder LAN-Indexdateien nicht direkt. Es sendet Aktionen an das Backend, das Änderungen prüft und stabile Meldungsschlüssel zurückgibt. Der Metadateneditor für Serverordner verwendet die LAN-Spiele-API; Veröffentlichung von LAN-Index und Einstellungen bleiben Aufgabe des Backends.

## Von der Oberfläche verwendete API-Bereiche

- `/settings` lädt und speichert Launcher-Einstellungen einschließlich Launcher-Modus und Plattform-Laufzeiten.
- `/settings/ui` speichert die HUD-Optik (`ui_preferences`: Effektqualität, Akzentfarbe, saisonale Effekte, Sounds, Spektrometer, Netzwerkgraph, Mausschweif, Gamepad, Boot-Sequenz, weniger Bewegung) ohne die Nebenwirkungen eines vollständigen Speicherns.
- `/catalog/games` lädt Katalogeinträge und verarbeitet Suche, Sprache, Filter und Sortierung.
- `/catalog/games/{game_id}/sync-status` und Spielaktionen liefern Synchronisierungs-, Installations- und Startstatus. `GET /catalog/games/sync-status?ids=a,b,c` antwortet für mehrere Spiele auf einmal (`results` nach ID); der Fortschritts-Poll der Liste nutzt es.
- Performance: Hintergrund-Abfragen pausieren, solange die Seite versteckt ist (Tray, minimiert), und laufen beim erneuten Anzeigen einmal sofort; Spieleliste, Provider-Badges und Statusbereich werden nur neu gezeichnet, wenn sich ihre Daten geändert haben.
- `/sync/providers` und `/sync/status` liefern Verfügbarkeit, Status und Datenverkehr der Provider.
- `/lan/games` verwaltet Serverordner, Freigaben, Suche, Kopplung sowie Metadaten- und Servereinstellungen.
- `/logs` liefert die zusammengeführte In-App-Logansicht.

Der Server bleibt auf Loopback beschränkt. LAN-Suche und Kopplung verwenden den eigenen Provider-Ablauf und öffnen die lokale Steuerungs-API nicht im Netzwerk.

## Übersetzungen und Änderungen

Sichtbare UI-Texte gehören in beide Locale-Dateien. Englische und deutsche Schlüssel müssen übereinstimmen; Komponenten verwenden die Übersetzungsfunktion statt hartcodierter Texte. Backendfehler werden über stabile Meldungsschlüssel mit übersetztem Fallback angezeigt.

Bei einer Änderung an einer UI-Aktion auch Backend-Vertragstests und die passende deutsch- und englischsprachige Anwender- oder Providerdokumentation aktualisieren. Nützliche Prüfungen:

```bash
./.venv/bin/python -m unittest tests.core.test_frontend_defaults
./.venv/bin/python -m unittest tests.core.test_lan_discovery_frontend
./.venv/bin/python -m unittest tests.core.test_fx_core tests.core.test_hud_shell tests.core.test_ui_preferences
pwsh -File tools/scripts/verify-i18n.ps1
```
