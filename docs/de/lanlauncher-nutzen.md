# LANLauncherNG benutzen

Diese Anleitung erklärt den normalen Ablauf für Spieler und die schnelle Einrichtung einer geteilten Spielebibliothek für eine LAN-Party. Die Sprache lässt sich oben in der Anwendung zwischen Deutsch und Englisch umstellen.

## Ersteinrichtung

1. Beim ersten Start den Willkommensassistenten abschließen. Anschließend unter **Einstellungen** die Einrichtung prüfen.
2. Spielernamen und Speicherort der Bibliothek festlegen. Unter Windows wird ein Laufwerksbuchstabe gewählt, unter Linux ein Pfad mit ausreichend freiem Speicherplatz.
3. **Launcher-Modus** auf **Client** lassen, außer dieser Rechner soll den LAN-Katalog bereitstellen.
4. Einstellungen speichern. Wenn ein Sync-Provider verwendet wird, das Statussymbol oben prüfen. Bei gestopptem Provider können keine Spieldateien heruntergeladen werden.

Die Bibliothek enthält synchronisierte Spieldaten. Wenn der Bibliothekspfad später geändert wird, verschiebt LANLauncherNG vorhandene Dateien nicht automatisch.

Der Erststart-Assistent fasst die Verteilungswege zusammen. Spiele aus dem OpenSourceGameIndex nutzen den mitgelieferten Ouisync-Provider und benötigen keine Kopplung mit einem Owner. Resilio/ETI bleibt ein optionaler Legacy-Provider, wenn die Veranstaltungsleitung ihn bereitstellt und konfiguriert. Benutzerdefinierte Spiele eines LLNG-Rechners werden über den separaten privaten LAN-Servermodus und dessen Freigabecode geteilt.

## Spiele finden und starten

![Spielebibliothek mit den Details des ausgewählten Spiels](../assets/screenshots/de/library.webp)

1. Über Suche, Kategorie und Statusfilter oberhalb der Liste die Spiele eingrenzen. Ein Spiel auswählen, um Beschreibung, Version, Links und aktuellen Status zu sehen.
2. Für ein noch nicht vorhandenes Spiel **Sync starten** wählen. LAN-Spiele werden auf Anfrage heruntergeladen und nach Abschluss der Synchronisierung automatisch installiert. Bei aktivierter Option **Nur Archive synchronisieren** nach dem Download **Trotzdem installieren** wählen. Ist ein Spiel vollständig geladen, aber nicht installiert (zum Beispiel nach einer fehlgeschlagenen Installation), installiert **Jetzt installieren** es erneut.
3. Nach der Installation **Spiel starten** wählen. **Server starten** verwenden, wenn das Spiel eine eigene Server-Startaktion anbietet.
4. Bei einem verfügbaren Update zuerst synchronisieren und dann die aktualisierte Version starten.

Im Detailbereich lassen sich die Bibliothek und der Ordner des ausgewählten Spiels öffnen. Die Statusanzeige unterscheidet unter anderem Download, Installation, installiert und verfügbares Update.

Während eines Downloads wird die Spielkachel von links nach rechts farbig, entsprechend dem Fortschritt. Während der Installation läuft eine Animation über die Kachel. Ein Fortschrittsbalken auf der Spielseite und in der Liste zeigt, wie weit das Archiv entpackt ist; die Kachel zeigt die Prozentzahl. Davor und danach (Archiv prüfen, Spiel einrichten) bewegt sich der Balken ohne Zahl.

![Spielseite während der Installation](../assets/screenshots/de/library-installing.webp)

## Verteilung und Sync pausieren

- **Ein Spiel:** **Verteilung pausieren** im Detailbereich nimmt das Spiel dauerhaft aus der Synchronisierung, auch nach einem Neustart. Es wird dann weder geladen (auch keine Updates) noch an andere verteilt. **Verteilung fortsetzen** oder **Sync starten** hebt die Pause auf. Die Installation eines bereits vollständig geladenen Spiels bleibt möglich.
- **Beim Spielen:** Die Option **Sync beim Spielen pausieren** (Einstellungen → Bibliothek) stoppt die Sync-Dienste, solange ein Spiel aus der Bibliothek läuft, und gibt so auch deren Arbeitsspeicher frei. Etwa 30 Sekunden nach Spielende startet sie sie wieder. Installationen sind auch während der Pause möglich. Läuft eine Ouisync-Installation oder ist ein Repository eingebunden, bleibt nur der Ouisync-Prozess ohne Datenaustausch aktiv, weil er die eingebundenen Dateien selbst bereitstellt, und wird danach beendet. Resilio-Inhalte liegen bereits als Dateien vor. Ein manuell gestoppter Sync bleibt gestoppt; ein manueller Start während des Spiels bleibt bestehen. Auf einem LAN-Server erhalten andere Rechner in dieser Zeit nichts von ihm.

![Einstellung zum Pausieren des Sync beim Spielen](../assets/screenshots/de/settings-library.webp)

## Statistik für die LAN-Seite

Der Launcher meldet Rechnername, Netzwerkadresse (MAC), Spielername, Systemdaten und das laufende Spiel an die LAN-Seite (`stats_url`, standardmäßig `http://launcher.lan/stats.php`). Die Übertragung ist unverschlüsselt. Abschalten lässt sie sich unter **Einstellungen → Bibliothek → Statistik an die LAN-Seite senden**.

## Einer LAN-Spielebibliothek beitreten

Der LAN-Server muss LANLauncherNG mit verfügbarem Ouisync ausführen, die Spieldateien bereitstellen und aus dem Netzwerk der Clients erreichbar sein. LLNG übernimmt Suche und Kopplung selbst; Ouisync überträgt den Katalog und ausgewählte Spiele-Repositories.

1. Auf dem Client **Einstellungen → Netzwerk & LAN** öffnen, bei **Launcher-Modus** **Client** wählen und speichern.
2. **LAN-Server suchen** wählen. Wird der Server nicht automatisch gefunden, seine IPv4-Adresse eingeben und erneut suchen.
3. Den gewünschten Server auswählen, den vierstelligen Freigabecode aus dessen Einstellungen eingeben und **Mit Server verbinden** wählen.
4. Warten, bis Ouisync den privaten Katalog geladen hat. Die Spiele erscheinen danach in der Liste. Ein Spiel auswählen und **Sync starten** wählen, um die Dateien aus dem jeweiligen Ouisync-Spiele-Repository zu laden.

Den Code über einen vertrauenswürdigen Weg vom Serverbetreiber erhalten. Er ist drei Tage gültig und kann für mehrere Clients verwendet werden. Im Serverbereich der Einstellungen kann er erneuert werden; dabei wird der vorherige Code sofort ungültig. Für die Anmeldung muss der Server online sein. Der synchronisierte Katalog bleibt anschließend auf dem Client verfügbar, auch wenn der Server offline ist.

Ouisync-Spiele-Repositories sind auf Clients schreibgeschützt. Metadaten, Medien und das Originalarchiv verbleiben in `.ouisync`; LLNG entpackt das Archiv nach `local/`. Lokale Einstellungen und entpackte Dateien werden nicht an den Server zurückgesendet. Ein Client mit vollständigem Repository kann ein Spiel auch nach dem Abschalten des Servers weitergeben, sofern Ouisync den anderen Peer erreicht.

## Eine LAN-Spielebibliothek bereitstellen

![Einstellungen Netzwerk & LAN auf dem Server mit Geräten und Freigabecode](../assets/screenshots/de/settings-network.webp)

Als Server eignet sich ein Rechner, auf dem die angebotenen Spieldateien bereits vorhanden sind und der genügend Speicherplatz hat. Der Server kann Spiele genauso wie ein Client synchronisieren und starten.

1. In **Einstellungen → Netzwerk & LAN** den **Launcher-Modus** auf **Server** setzen und speichern. Für die Anmeldung neuer Clients muss der Server laufen.
2. In der LAN-Spieleliste bei jedem gewünschten Spieleordner **Ordner teilen** wählen. Ordner, die bereits einem anderen Provider oder einem lokalen Spieleintrag gehören, werden nicht angeboten.
3. Fehlen einem Ordner Metadaten, **Metadaten erstellen** wählen. Mindestens eine eindeutige Spiel-ID und einen Titel eintragen; Beschreibung, Version, Startdatei, Links und Titelbild sind optional. Metadaten speichern und anschließend den Ordner teilen. LANLauncherNG legt `metadata.json` im Spieleordner an und veröffentlicht den Eintrag im LAN-Katalog.
4. Unter LAN-Server-Einstellungen auswählen, welche Katalogspiele Clients sehen, LAN-Links bearbeiten und speichern. Deaktivierte Spiele werden auf Clients ausgeblendet, sofern sie dort nicht bereits installiert sind.
5. Unter **Einstellungen → Netzwerk & LAN** **Freigabecode anzeigen** wählen und den angezeigten Code an die Spieler weitergeben. Mit **Freigabecode erneuern** lässt sich ein neuer Code ausstellen.

LAN-Katalog und Servereinstellungen werden mit Ouisync unter `locallansync/.ouisync` veröffentlicht. Clients erhalten daraus Spielbeschreibungen und Bilder. Spiele-Repositories werden erst auf Anfrage geladen. Für LAN-Einträge muss weder `game.db` bearbeitet noch ein Datenbankupdate verteilt werden.

Um ein Spiel nicht mehr anzubieten, beim Ordner **Lokal behalten** wählen. Der Eintrag ist dann für Clients nicht mehr verfügbar; bereits installierte Kopien und ihre Dateien bleiben erhalten. Durch erneutes Teilen wird das Spiel wieder angeboten.

## Ein bereits installiertes Spiel eintragen

Im Katalog **Lokales Spiel hinzufügen** wählen und eine eindeutige ID, einen Titel sowie bei Bedarf Startdatei und Titelbild eintragen. Ein lokaler Eintrag wird nur auf diesem Rechner gespeichert und veröffentlicht oder synchronisiert das Spiel nicht. Für die Verteilung an LAN-Clients einen vom Server geteilten Spieleordner mit Metadaten verwenden.

## Navigation und Aussehen

![Einstellungen Profil & Aussehen mit den Effekt-Optionen](../assets/screenshots/de/settings-look.webp)

Die Seitennavigation gruppiert die Ansichten in **Spielen**, **Party** (nur während einer LAN-Party) und **System**; der Pfeil unten klappt sie auf Symbole zusammen. Das kleine Feld darüber zeigt, wie viele Spieler online sind und spielen, wie viele Gigabyte an Spielen die Party-Geräte vorhalten und teilen können, und den aktuellen Datenverkehr. Sync-Status, Datenverkehr und die Provider-Konsolen stehen unter **Sync & Provider**. Der Graph hinter der oberen Leiste zeigt den jüngsten Netzwerk- und Plattenverkehr; ein Klick auf die Geschwindigkeitsanzeige wechselt zwischen Linien und Balken. Die **Einstellungen** haben links Kategorien und oben ein Suchfeld. Selten genutzte Optionen wie der Ouisync-Repository-Ordner, Proton-Pfade, Resilio-Modi und die Installer für Voraussetzungen sind unter **Mehr** eingeklappt; eine passende Suche klappt sie auf.

**Einstellungen → Profil & Aussehen → Oberfläche & Effekte** steuert die Animationen: Effektqualität (Hoch, Niedrig, Aus), Akzentfarbe, saisonale Effekte (Schnee im Dezember, Silvester-Countdown und Feuerwerk, Halloween, Ostern), Oberflächen-Sounds, das Jukebox-Spektrometer, den Netzwerkgraph, den Mausschweif, die Gamepad-Steuerung, die Boot-Sequenz und **Weniger Bewegung**. Änderungen gelten sofort und werden je Gerät gespeichert. Animationen pausieren von selbst, solange das Launcher-Fenster im Hintergrund ist, etwa während ein Spiel läuft; auf schwacher Hardware **Niedrig** oder **Aus** wählen.

Mit einem Gamepad bewegt Stick oder Steuerkreuz den Fokus zwischen Schaltflächen, A löst aus, B geht zurück, LB/RB wechseln den Tab und Start öffnet das LAN-Party-Dock.

## Häufige Probleme

| Anzeige oder Problem | Das lässt sich prüfen |
| --- | --- |
| Es werden keine Spiele angezeigt | Bibliothekspfad, Katalogverfügbarkeit und Providerstatus prüfen. Ein neuer LAN-Client muss zuerst gekoppelt werden und `locallansync` empfangen. |
| Der LAN-Server wird nicht gefunden | Prüfen, ob beide Rechner im selben erreichbaren LAN sind. IPv4-Adresse des Servers direkt eingeben und sicherstellen, dass Ouisync auf dem Server läuft. |
| Der Code wird abgelehnt | Den richtigen Server auswählen und den aktuellen vierstelligen Code eingeben. Nach drei Tagen kann der Server einen neuen Code ausstellen. |
| Ein geteiltes Spiel fehlt | Der Serverbetreiber soll prüfen, ob der Ordner geteilt ist und gültige Metadaten hat. Die Spiel-ID darf nicht bereits im Katalog vorkommen. |
| Die Synchronisierung startet nicht | Ouisync-Status und freien Speicherplatz prüfen. Beim Server nachfragen, ob das Spiel noch geteilt wird. |
| Ein Windows-Spiel startet unter Linux nicht | In den Einstellungen eine passende Wine- oder Proton-Laufzeit einrichten und sie bei Bedarf für das Spiel auswählen. |

Weitere Informationen zu Freigaben und Providern stehen in der [Sync-Provider-Referenz](sync-provider.md). Linux-Laufzeiten beschreibt die [Referenz zum Spieleablauf](game-workflow.md).

## Launcher-Fenster unter Windows

Unter Windows öffnet sich der Launcher in einem eigenen Fenster (Startmenü- und Desktop-Verknüpfung starten `llng-window.exe`); das Backend läuft unsichtbar ohne Konsolenfenster. Das Schließen des Fensters blendet es nur aus: Der Launcher läuft weiter und zeigt ein Tray-Symbol. Über das Tray-Menü **Öffnen** erscheint das Fenster wieder, **Beenden** (oder **App stoppen** auf der Seite) beendet den Launcher. Ein zweiter Start zeigt das vorhandene Fenster. Fehlt die Microsoft-Edge-WebView2-Runtime, öffnet sich der Launcher stattdessen in einem App-Fenster von Edge, Chrome oder Brave. Linux nutzt wie bisher das Browser-App-Fenster. `run.bat console` startet das Backend zur Fehlersuche in einer sichtbaren Konsole.

**Fehlende WebView2-Runtime.** Windows 11 bringt die Microsoft-Edge-WebView2-Runtime mit, Windows 10 nicht unbedingt. Fehlt sie, fragt der Launcher beim Start einmal, ob sie installiert werden soll (Windows verlangt dann die Administratorbestätigung), und startet danach im eigenen Fenster neu. Bei Nein wird nicht erneut gefragt (`data\webview2-install-declined` löschen, damit die Frage wiederkommt) und der Launcher nutzt ein Browser-App-Fenster. **Offline-LAN-Partys:** Die Installation lädt die Runtime von Microsoft herunter. Halten Sie deshalb das *WebView2-Offline-Installationspaket für x64* (`MicrosoftEdgeWebView2RuntimeInstallerX64.exe`, von Microsofts WebView2-Downloadseite) bereit und legen Sie es nach `vendor\installers` im Programmordner oder nach `ng_provider\tools\webview2` in der Spielebibliothek; der Launcher installiert dann von dort ohne Internetzugang.

**Updates installieren.** Ist ein Update verfügbar, erscheint oben ein oranger Hinweis. Ein Klick darauf (der Tooltip sagt es) schließt LANLauncherNG, installiert das Update und startet den Launcher neu. „App stoppen“ installiert ein bereitliegendes Update ebenfalls, startet den Launcher danach aber nicht wieder.

**Erster Start.** Solange das Repository mit der Spieleliste noch lädt, zeigt die Liste eine Platzhalter-Kachel „Repository wird geladen“ mit dem bereits geladenen Anteil in Prozent. Die Spiele erscheinen, sobald die Liste da ist.
