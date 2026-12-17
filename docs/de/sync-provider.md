# Referenz zu Sync-Providern

Diese Referenz richtet sich an Administratoren und Entwickler. Eine Anleitung für Spieler steht unter [LANLauncherNG benutzen](lanlauncher-nutzen.md).

## Provider-Modell

![Ansicht Sync & Provider](../assets/screenshots/de/providers.webp)

In der Ouisync-Konsole stehen der Spieleindex und die Repository-Liste nebeneinander (ein Drittel und zwei Drittel der Breite), darunter Peers und Repository-Inhalt mit dem Kopierziel. Die selten benötigten Repository-Einstellungen (DHT, Peer Exchange, Cache-Server, Sync anstoßen, Mount) liegen ganz unten unter **Mehr**.

![Ouisync-Konsole mit Repository-Liste](../assets/screenshots/de/providers-repositories.webp)

Unter Einstellungen → Provider lässt sich ein Provider manuell hinzufügen oder aus einer `bootstrap.json` importieren. Der Import liest das oberste `items`-Array, übernimmt nur Einträge mit `is_game_provider: true`, prüft Pflichtfelder und lehnt doppelte IDs ab, ohne bestehende Provider zu ersetzen. IDs, die nur aus Punkten bestehen (`.`, `..`), werden abgelehnt, da sie auf das Bibliotheksverzeichnis oder dessen übergeordneten Ordner zeigen würden. Der Import ist atomar: Schlägt das Anwenden eines importierten Providers auf die Sync-Engine fehl, trennt LLNG alle Einträge dieses Imports und entfernt sie wieder, sodass dieselbe Datei nach Behebung der Ursache erneut importiert werden kann.

Die Statusübersicht zeigt unter „Gesamter Sync-Dienst“ die Prozess-IDs von Resilio und Ouisync getrennt an.

Resilio ist optional; seine Binärdatei wird nicht mit LLNG ausgeliefert. Fehlt die konfigurierte Datei, meldet Resilio den Zustand „blockiert/nicht verfügbar“ und der automatische Watchdog unternimmt keine weiteren Startversuche. Wird die Binärdatei später bereitgestellt, kann Resilio über die Provider-Steuerung oder beim nächsten Launcher-Start gestartet werden. Solange kein eigener Resilio-Prozess von LLNG läuft, sieht LLNG höchstens alle zehn Sekunden nach dem lokalen Resilio-API-Port und sendet dazwischen keine API-Anfrage: Windows lässt jeden Versuch an einem geschlossenen lokalen Port in den Timeout laufen; dadurch waren die Status-, Geschwindigkeits- und Log-Abfragen des Fensters langsam und verzögerten alles andere, was das Fenster sendet, etwa die Tastenmeldungen eines Minispiels. Eine außerhalb von LLNG gestartete Instanz wird deshalb erst nach bis zu zehn Sekunden bemerkt.

Das Ouisync-Panel zeigt auch die Einstellungen des ausgewählten Repositories: DHT, Peer Exchange und Cache-Server verwenden. DHT und Peer Exchange lassen sich ändern, solange die Repository-Synchronisierung aktiv ist. Die Cache-Server-Spiegelung verwendet den Produktionsserver von Ouisync und kann nur geändert werden, wenn das lokale Repository Schreibzugriff hat; bei schreibgeschützten Repositories ist die Einstellung gesperrt. Der Spiegelstatus wird nur für Repositories mit Schreibzugriff mit kurzem Timeout beim Cache-Server abgefragt und einige Minuten zwischengespeichert. Offline, etwa auf einer LAN-Party ohne Internetzugang, bleibt die Repository-Übersicht verfügbar und die Einstellung wird stattdessen als nicht verfügbar angezeigt. Änderungen werden direkt in Ouisync übernommen und anschließend erneut aus dem tatsächlichen Zustand gelesen.

Ein Tooltip an der Repository-Zeile zeigt den lokalen Ouisync-Datenbankpfad. Repository-Inhalte lassen sich in einen relativen Zielordner im zugeordneten Spieleordner kopieren. Schreibgeschützte Repositories können unter `<library>/<spiel_id>/ouisyncmount/<repository-name>` gemountet werden; der Betriebssystem-Mount bleibt schreibgeschützt, da LLNG dies nur für Repositories mit Lesezugriff zulässt. Kann ein normales Aushängen offene Dateizugriffe nicht freigeben, startet **Erzwungen aushängen** den Ouisync-Prozess neu. Dadurch wird die Synchronisierung aller Repositories kurz unterbrochen. Während eines laufenden Spiel-Downloads wird dies abgelehnt, damit Installationen nicht stillschweigend abgebrochen werden; nach dem Neustart wird das vorherige Mount-Stammverzeichnis wiederhergestellt. Ouisyncs Fortschrittswert zählt lokal vorhandene Blöcke im Verhältnis zu den eindeutigen Block-IDs, auf die Repository-Snapshots verweisen, und nicht zu Dateien. Ein Wert wie 98 % bedeutet daher, dass einige indizierte Blöcke lokal fehlen; er zeigt nicht, ob diese noch übertragen werden oder durch ältere Snapshot-Referenzen mitgezählt werden. Ouisync 0.10.x hat nach Änderungen an einem bestehenden Repository einen bekannten Zählfehler: Unveränderte Blöcke, die der neue Snapshot weiterverwendet, können als fehlend markiert bleiben, obwohl sie lokal gespeichert sind. Der Zähler bleibt dann stehen (zum Beispiel bei 98 %), und ältere Snapshots werden als Fallback behalten. Steht der Zähler 60 Sekunden still, liest LLNG daher alle Dateien des aktuellen Snapshots. Gelingen alle Lesevorgänge, gilt die Synchronisierung als abgeschlossen, das Update wird übernommen und Sync & Provider zeigt **Inhalt vollständig (geprüft)**. Fehlen tatsächlich Daten, wartet LLNG weiter und prüft in wachsenden Abständen (bis 15 Minuten) erneut. Ein neues Replikat meldet 0/0 Blöcke, bis der erste Snapshot-Index eintrifft; LLNG zeigt das als 0 % an, nicht als abgeschlossen. Ein Spiel wird erst installiert, wenn sein Download-Auftrag den vollständigen Snapshot empfangen hat, nicht schon, wenn der Blockzähler allein fertig aussieht. Ein Repository kann nach einem Neustart pausiert zurückkommen, etwa wenn Ouisync es nach einem Austausch seiner Speicherordner neu geöffnet hat. Wird ein Spiel-Download oder eine Installation durch Beenden von LLNG unterbrochen, bleibt der Download-Status deshalb erhalten, und der Download wird nach dem nächsten Start automatisch fortgesetzt. Fehlgeschlagene Fortsetzungsversuche wiederholt LLNG in wachsenden Abständen (bis 15 Minuten). Pausieren Sie den Download selbst oder deinstallieren Sie das Spiel, endet das. Eine Pause wird zuerst vorgemerkt: Ist das Repository beschäftigt, wird sie im Hintergrund abgeschlossen, und der Download startet nicht erneut.

Hat ein Repository 60 Sekunden nach Beginn des Downloads noch keinen lokalen Block, stößt LLNG es automatisch an: Es trägt die bekannten Peers (LAN-Server, gekoppelte Peers, manuell hinzugefügte Peers) erneut ein und startet bei Repositories mit DHT die DHT-Suche neu. Ab dem zweiten Versuch verbindet LLNG das Repository zusätzlich neu (Sync aus und wieder an), wodurch seine Peer-Verbindungen und offenen Anfragen neu aufgebaut werden. Die Versuche wiederholen sich mit sich verdoppelndem Abstand bis höchstens 15 Minuten, bis Blöcke ankommen, und werden als `ouisync_repository_nudged` protokolliert. Ouisync bietet keinen Befehl, fehlende Daten erneut anzufordern; diese Schritte beheben daher nicht jeden Stillstand. Als letztes Mittel bleibt ein Neustart von Ouisync. **Sync anstoßen** in den Repository-Einstellungen führt alle Schritte sofort für das ausgewählte Repository aus und unterbricht nur dieses kurz. Repositories mit ausgeschaltetem Sync (pausierte Downloads, nicht mehr freigegebene LAN-Spiele, abweichender Info-Hash) werden nie angestoßen; die Schaltfläche meldet dann, dass Sync deaktiviert ist. Wird ein Anstoß unterbrochen, schaltet LLNG DHT und Sync wieder ein, außer wenn gerade pausiert, deinstalliert oder gestoppt wird. Einen Hänger lösen diese Schritte nicht: Kommt ein Teil des Dateiverzeichnisses nie an, fordert Ouisync gar keinen Block an. Hat ein Download keinen Block und ist sein Verzeichnis 10 Minuten lang nicht gewachsen, löscht LLNG deshalb diese Nur-Lese-Kopie und legt sie neu an, höchstens zweimal je Download-Lauf (beim zweiten Mal nach 20 Minuten; ein neu gestarteter Download zählt neu), im Log als `ouisync_repository_recreated`. Verloren geht dabei nichts, weil die Kopie keine Daten enthielt.

Nach Auswahl eines Repositories erscheint außerdem die Karte **Peers**. Sie zeigt jeden Ouisync bekannten Peer mit Adresse und Transport (QUIC oder TCP), seiner Herkunft (manuell hinzugefügt, hat sich mit diesem Gerät verbunden, lokale Suche, DHT oder Peer Exchange), dem Verbindungszustand, der aktuellen Download- und Upload-Geschwindigkeit sowie empfangenen und gesendeten Bytes. Ouisync 0.10.x meldet Peers für die gesamte Sitzung, nicht pro Repository; die Liste ist daher für jedes Repository gleich. Werden Peers nicht automatisch gefunden, etwa in einem abgeschotteten Netz, können Sie einen Peer manuell als `IP:Port` (QUIC wird angenommen) oder als `quic/IP:Port` bzw. `tcp/IP:Port` hinzufügen. Erlaubt sind nur IPv4-Adressen oder IPv6-Adressen in eckigen Klammern, keine Hostnamen. Ouisync behält manuell hinzugefügte Peers über Neustarts hinweg; in der Liste lassen sie sich wieder entfernen. Die Karte zeigt auch die Listener-Adressen dieses Geräts; auf einem anderen Gerät tragen Sie die LAN-IP-Adresse dieses Geräts mit diesem Port ein. Das LAN-Pairing fügt seine eigenen Peers automatisch hinzu und ergänzt sie nach dem Entfernen erneut.

Wenn die automatische Synchronisierung aktiviert ist, startet LLNG den Ouisync-Prozess bereits während der Ersteinrichtung, auch bevor der Bibliothekspfad gespeichert wurde. Repositories werden erst eingebunden/materialisiert und Spieleaktionen erst ausgeführt, sobald der Bibliothekspfad bereit ist. Resilio wartet weiterhin auf einen eingerichteten Bibliothekspfad.

Einträge aus dem lokal geprüften Index, die Ouisync zugeordnet sind, werden in den Hauptkatalog übernommen. Installierbare Spiele wie 0 A.D. erscheinen dadurch in der Startübersicht mit ihrem Status „nicht installiert/heruntergeladen“, auch wenn die alte `game.db` deaktiviert ist.

LLNG verwendet die mitgelieferte Ouisync-CLI als Standardprovider für den globalen OpenSourceGameIndex-Katalog. LLNG überwacht sie als separaten Prozess und steuert sie über den asynchronen Python-Session-Client von Ouisync und dessen authentifizierten lokalen Socket. Providerstatus und Datenverkehr werden in der Kopfzeile und im Statusbereich angezeigt. LLNG prüft Signaturen von Indexen der Version 2 anhand eines root-signierten `trusted-publishers.json`, speichert Registry-Sequenz und Hash lokal, weist Rollbacks zurück und gibt Ouisync-Lesetoken nicht in normalen Katalogantworten aus. Builds ohne eingebetteten Catalog-Root-Key lehnen Version-2-Kataloge ab. Jedes Spiel erhält ein eigenes Ouisync-Repository, dessen Besitzer es auf einem anderen Rechner als das zentrale `ng_provider`-Repository betreiben kann. Der signierte Index enthält nur den Read-only-Zugang und den erwarteten Repository-Hash des Spiels. Das zentrale Provider-Repository verteilt den signierten Index, das Vertrauensregister, Aktualisierungsdateien und Katalogmedien; es benötigt weder gespiegelte Spiele-Repositories noch eine `game.db` für Entfernungen. LLNG materialisiert ausgewählte Spiele-Repositories standardmäßig unter `<library>/<spiel_id>/.ouisync/<spiel_id>`; ein optionaler Repository-Speicherpfad kann die Daten auf eine andere Disk legen. Eine Änderung des Speicherpfads gilt für neue Repositorys; vorhandene Repositorys werden an ihrem bisherigen Ort weiterverwendet und nicht automatisch verschoben. LLNG mountet ein gewähltes Repository nur während Installation oder Aktualisierung, entpackt das Archiv direkt daraus nach `local/`, kopiert danach benötigte Metadaten, Medien und Startdateien und hebt den Mount auf. Repository-Daten können später entfernt werden, während das entpackte Spiel erhalten bleibt. Private LAN-Freigaben erhalten pro ausgewähltem Spieleordner ein eigenes Repository, auch wenn dieser nicht in der globalen Datenbank steht. LLNG kopiert teilbare Dateien aus dem Spieleordner über einen temporären beschreibbaren Mount, lässt `local/` aus und legt Dateien aus `.ouisync` im Repository-Root ab; bei gleichen relativen Pfaden hat `.ouisync` Vorrang. Anschließend erstellt LLNG einen Read-only-Key und veröffentlicht ihn mit dem Spieleintrag im lokalen LAN-Katalog. Linux verwendet FUSE. Unter Windows sind die VFS-fähige CLI und Dokan-Laufzeit enthalten; das Setup bietet den signierten Dokan-Kerneltreiber standardmäßig ausgewählt an. Dafür sind Administratorrechte erforderlich, und der Treiber bleibt nach temporären Mounts installiert. Siehe [ADR-0003](../shared/adr/ADR-0003.md); die praktische Prüfung von Mount und Installation unter Windows ist noch offen.

Der Tab **Ouisync** unter Sync & Provider zeigt den Laufzeitstatus und die eingebundenen Repositories. Die Tabelle zeigt lokal vorhandene und insgesamt referenzierte Blöcke laut Ouisync sowie Übertragungsraten. Die Blockanzahl ist keine Byte-Größe. Die Peer-Spalte zeigt aktive/bekannte Peers der gesamten Ouisync-Sitzung und gilt daher für alle Zeilen; die aktuelle Session-API liefert keine separate Remote-Größe pro Repository. Generische Ouisync-Namen werden anhand vertrauenswürdiger Extra-Sync-Tokens zugeordnet, damit eingebaute Repositories ihre Game-ID anzeigen, zum Beispiel `ng_provider`. **Verfügbar** bedeutet bei Ouisync, dass die Session läuft. Ouisync hat keine Weboberfläche; eine Web-URL eignet sich daher nicht als Verfügbarkeitsprüfung. LLNG registriert den Ordner jedes Repositories vor dem Öffnen oder Erstellen als Ouisync-Speicherordner. So kann der Dienst Repositories in Spiele- und Bibliotheksordnern nach einem Neustart wiederfinden. Das gilt auch für LAN-Seeds und den LAN-Katalog. Beim Start übernimmt LLNG die bereits gespeicherten Speicherordner und ergänzt nur seinen eigenen; Ouisync würde Repositories in entfernten Ordnern sonst sofort schließen, sodass etwa LAN-Seeds oder installierte Spiele nach einem Neustart nicht mehr geteilt würden. Beim Start und in Watchdog-Prüfungen kontrolliert LLNG anhand des Repository-Hashes, ob das vertrauenswürdige `ng_provider`-Repository eingebunden ist. Fehlt es, versucht LLNG die Einbindung mit begrenztem Abstand erneut. Diagnoseaktionen prüfen Providerstart, den vertrauenswürdigen `ng_provider`-Bootstrap-Zugang und ob dessen Repository-Hash eingebunden ist. **ng_provider zurücksetzen und neu verbinden** schließt das Repository, löscht den lokalen Cache unter `<library>/ng_provider` und bindet es mit dem integrierten vertrauenswürdigen Bootstrap-Token erneut ein. Das Remote-Repository wird nicht verändert. Ouisync-Aktionen fallen nie auf Resilio zurück: Ohne laufenden Ouisync-Provider melden sie `sync_provider_unavailable`. Jede Aktion öffnet ein Live-Protokollfenster. Fehler beim automatischen Einbinden erscheinen ebenfalls im Anwendungsprotokoll. Das Panel liest den lokalen Index und die Ouisync-Sitzung, lädt keine Katalogdaten aus dem Internet und gibt keine Repository-Tokens aus. Resilio bleibt als optionaler Kompatibilitätsprovider verfügbar.

Nachdem das `ng_provider`-Repository eingebunden wurde, wartet der Watchdog auf den vollständigen Ouisync-Snapshot und kopiert Repository-Dateien – einschließlich Updatepaketen, Bildern und Videos – nach `<library>/ng_provider`. Die Ouisync-Datenbank bleibt unter `.ouisync`. LLNG vergleicht jede Minute `update/index.json`, `update/update-manifest.json` und `update/trusted-publishers.json` aus Ouisync mit den lokalen Kopien. Geänderte Marker lösen eine gestaffelte Aktualisierung aus; veraltete, zuvor von LLNG kopierte Dateien werden entfernt. Bild- und Videoversionen müssen mit einer neuen signierten Indexrevision veröffentlicht werden. Unveränderte Dateibäume werden nicht erneut kopiert.

Resilio bleibt für bestehende Katalogeinträge verfügbar, die es ausdrücklich auswählen. Ouisync ist der Standard für den öffentlichen OpenSourceGameIndex und den privaten LAN-Ablauf. LLNG verwaltet LAN-Suche, Kopplung und Freigaben selbst und benötigt keine Internetverbindung.

Der **Launcher-Modus** steuert den privaten LAN-Ablauf:

- **Client** empfängt den geteilten LAN-Katalog und lädt Spieleordner erst auf Anfrage.
- **Server** bietet die Client-Funktionen und kann zusätzlich ausgewählte Bibliotheksordner und Servereinstellungen veröffentlichen.

Die Ouisync-CLI und das Python-Paket `ouisync.session` werden mit LLNG ausgeliefert. Resilio-Binärdateien und Lizenzdateien müssen lokal bereitgestellt werden und sind nicht im Quellcode enthalten.

Die installierte Datei `config/bootstrap.json` trägt den integrierten Eintrag `ng_provider` ein. Installer können zusätzlich eine optionale Installer-Datei `bootstrap.json` enthalten, die separat als `config/optional-bootstrap.json` gespeichert wird; LLNG liest Einträge aus beiden Dateien. Die lokale Publisher-Datei `ng_provider/bootstrap.json` ist von der Versionsverwaltung ausgeschlossen und wird nur dann neben den Installer kopiert, wenn sie vorhanden ist. So lassen sich Legacy-Einträge wie `eti_launcher` für eine bestimmte Distribution bereitstellen, ohne sie standardmäßig auszuliefern. Ein zuvor optional eingetragener Seed, der in keiner Bootstrap-Datei mehr vorkommt, wird beim Start entfernt; manuell hinzugefügte Einträge bleiben erhalten.

## LAN-Server einrichten

Server und Clients benötigen eine eigene LLNG-Installation, ein erreichbares gemeinsames Netzwerk und eine konfigurierte Bibliothek. Die angebotenen Spieldateien sollten auf dem Server vorhanden sein. Vor dem Einrichten von Freigaben **Server** als Modus speichern.

In den Einstellungen nur die Spieleordner teilen, die für die Veranstaltung vorgesehen sind. Ordner, die bereits einem Verteilungs-Provider gehören, werden herausgefiltert, darunter OpenSourceGameIndex, Resilio, Ouisync und andere nicht-lokale Provider. Ein lokaler Katalogeintrag kann geteilt werden, wenn der Ordner `<library>/<spiel_id>` vorhanden ist. Aus dem OpenSourceGameIndex entfernte Spiele bleiben ausgeschlossen, solange ihre Installation noch vorhanden ist. Jeder teilbare Ordner benötigt in `metadata.json` eine eindeutige Spiel-ID und einen Titel. Der Server-Editor kann diese Datei anlegen und bearbeiten. Titelbilder müssen auf lokale Dateien innerhalb des Katalogs verweisen. LLNG prüft IDs gegen die lokale Datenbank, den LAN-Index und verfügbare offizielle Provider-Datenbanken.

LLNG schreibt den Katalog im Format des Open Source Game Index nach `<library>/locallansync/.ouisync/index.json`. Ouisync stellt diesen Katalog laufend bereit. Teilbare Dateien aus jedem freigegebenen Spieleordner werden über einen kurzzeitigen, beschreibbaren Mount in ein separates Repository pro Spiel kopiert. Dateien aus `.ouisync` liegen danach im Repository-Root. Das Repository liegt unter `<repository_root>/<spiel_id>/.ouisync/lan-repository` oder – ohne separaten Pfad – unter dem Bibliothekspfad. Das schreibgeschützte Repository bleibt auf dem Server als Seed geöffnet. `local/`, die Repository-Datenbank und LLNG-Staging-Dateien werden ausgeschlossen. Ein Client lädt den Katalog beim Pairing und synchronisiert Spiele-Repositories erst bei Bedarf. Zur Installation mountet LLNG das Repository vorübergehend, entpackt das Archiv in `local/`, kopiert benötigte Dateien in den Spieleordner und hebt den Mount wieder auf. Wird ein Spiel nicht mehr geteilt, verschwindet es aus dem Katalog und der Server pausiert seinen Ouisync-Seed.

Spielverfügbarkeit und Event-Links liegen in `<library>/locallansync/settings.json`. Die Datei wird atomar geschrieben, damit keine teilweise geschriebene JSON-Datei veröffentlicht wird. Bei ungültigen oder unvollständigen Updates behalten Clients den letzten gültigen Stand. Bis ein gültiger LLNG-Serverstand eintrifft, bleibt `launcher.ini` der Fallback. Deaktivierte Spiele werden auf Clients ausgeblendet, sofern sie dort nicht bereits installiert sind.

## Clients koppeln

Der Server macht sich im lokalen IPv4-Netz über UDP-Port `28384` auffindbar. Die Suche kann per Broadcast oder an eine bekannte IPv4-Adresse erfolgen. Die Suche zeigt nur Server an und meldet keine Geräte an. Für die Kopplung wird ein vierstelliger Code geprüft. Die authentifizierte Antwort enthält ein schreibgeschütztes Ouisync-Katalogtoken, den Repository-Hash und die Peer-Listener-Adressen. Der Client speichert diese Berechtigung lokal und lädt damit `locallansync`.

Dieser Kopplungsablauf ist ausschließlich für private LAN-Server-Sitzungen mit benutzerdefinierten/Event-Spielen vorgesehen. Er wird nicht für die globale OpenSourceGameIndex-Verteilung verwendet: Clients erhalten schreibgeschützte Repository-Tokens aus dem signierten Index und benötigen weder einen erreichbaren Owner noch dessen Gerätefreigabe. Private LAN-Spiele-Repositories verwenden keine globale DHT-Suche, sondern lokale Suche, Peer Exchange und die beim Pairing übermittelten Peer-Adressen.

Der HMAC der Pairing-Antwort umfasst den kanonischen Berechtigungsdatensatz, beide Geräte-IDs und die Anfrage-Nonce. Der Client übermittelt außerdem seine Ouisync-Listenerports in der authentifizierten Anfrage. Der Server bindet diese Ports an die beobachtete Client-IPv4-Adresse, speichert die Liste gekoppelter Peers und gibt bekannte Peer-Adressen an später gekoppelte Clients weiter. Jeder Client fügt die Endpunkte des Owners und der gekoppelten Peers zu Ouisync hinzu. Bereits gekoppelte Clients können so weiter voneinander laden, wenn der Owner offline ist. Die Liste liegt im Pairing-Zustand und überlebt Neustarts des Owners. Der optionale Integrationstest mit drei Instanzen prüft Pairing, Transfer vom Owner zu einem Client und nach dem Abschalten des Owners den Transfer zwischen Clients. Er wurde über die LAN-IPv4-Adresse des Testrechners ausgeführt; getrennte physische Rechner sollten vor der Veröffentlichung noch geprüft werden.

Die Kopplung selbst ist ein einzelner UDP-Austausch des Codes. LLNG übergibt dabei zusätzlich den LAN-Katalog, der in Ouisync liegt: Der Client schickt seine Ouisync-Adressen mit (optional; die Kopplung klappt auch ohne), der Server veröffentlicht seinen Katalog und sendet den Leseschlüssel zurück, danach trägt der Client den Server als Ouisync-Peer ein und startet den Katalog-Sync. Dieser letzte Schritt läuft im Hintergrund, die Einstellungsseite meldet das Ergebnis also sofort; nach 30 Sekunden gibt sie auf, statt endlos zu warten. Der Client protokolliert `lan_pair_start`, `lan_pair_ok` bzw. `lan_pair_no_reply` und `lan_pair_catalog_sync_started`; der Server protokolliert `lan_pair_request` mit der Dauer der Ouisync-Veröffentlichung (der Client wartet höchstens fünf Sekunden auf die Antwort).

Der Code kann für mehrere Clients verwendet werden, bleibt über Launcher-Neustarts hinweg erhalten und läuft nach drei Tagen ab. Erneuern macht den bisherigen Code sofort ungültig. Fünf unterschiedliche falsche Nachweise sperren die Kopplung vorübergehend für eine Minute. Ein kurzer Zahlencode eignet sich für eine vertrauenswürdige LAN-Veranstaltung, schützt aber nicht vor Mitschneiden und Ausprobieren des Codes im LAN. Die LLNG-Steuerungs-API bleibt auf Loopback beschränkt und wird nicht für Serversuche oder Fernverwaltung geöffnet.



## LAN-Party-Verbindung

![LAN-Party-Leiste mit Lobby, Spielabstimmung und Chat](../assets/screenshots/de/party-dock.webp)

Die LAN-Party-Verbindung ist die Grundlage für die geplanten Party-Funktionen, etwa Chat, Essensbestellung und die gemeinsame Dateiablage (siehe [ADR-0004](../shared/adr/ADR-0004.md)). Sie ist standardmäßig ausgeschaltet. Zum Einschalten `"lan_party": true` in `config/feature-flags.json` eintragen oder die Umgebungsvariable `LLNG_FF_LAN_PARTY=1` setzen. Das gilt für den Server und für jeden Client.

- **Server:** Im Server-Modus lauscht LLNG auf TCP-Port `28385` auf allen IPv4-Schnittstellen. Erlaube eingehendes TCP `28385` in der Firewall des Server-Rechners; siehe [Firewall-Ports](#firewall-ports). Clients brauchen für die Party-Verbindung keine eingehende Regel; nur ein Client, der Minispiele hostet, lauscht auf diesem Port (siehe [Spiele auf den Rechnern der Spieler](#spiele-auf-den-rechnern-der-spieler)).
- **Koppeln:** Solange der Listener läuft, enthält jede Kopplungsantwort zusätzlich einen Zugangstoken für diesen Client. Clients, die vor dem Einschalten gekoppelt wurden, müssen sich einmal neu koppeln. Der Server speichert nur SHA-256-Hashes der Tokens in `lan/party-clients.json`. Die drei neuesten Tokens eines Clients bleiben gültig, weil eine UDP-Wiederholung eine ältere Antwort zustellen kann. Der Client speichert seinen Token in `lan/party-access.json`.
- **Nickname:** Der Party-Nickname eines Clients ist sein Launcher-Nickname. Nicknames haben 1 bis 32 sichtbare Zeichen und sind ohne Beachtung der Groß- und Kleinschreibung eindeutig. Der Nickname des Servers ist reserviert. Ist ein Nickname vergeben, zeigt die Statuszeile das an, und der Client bleibt unter einem Standardnamen wie `Player-ABCD` verbunden.
- **Status:** **Einstellungen → LAN-Modus** zeigt den Verbindungszustand: Server läuft mit Anzahl der Teilnehmer online, verbunden als Nickname, Verbindung wird aufgebaut, nicht gekoppelt oder Zugang entzogen.
- **Neu verbinden:** Clients verbinden sich selbst neu, zuerst nach 1 s, dann mit sich verdoppelnder Wartezeit bis 30 s. Verpasste Ereignisse aus den letzten 1.000 bekommen sie nachgeliefert. Nach einem Server-Neustart oder einem längeren Ausfall erhalten sie stattdessen ein `party.resync`-Ereignis und laden den aktuellen Stand neu.
- **Grenzen:** Anfragen dürfen höchstens 16 KiB groß sein, mit etwa 20 Aktionen pro Sekunde und Client (kurzzeitig bis 40). Der Server erlaubt bis zu 128 offene Ereignis-Streams und sendet alle 15 s ein Lebenszeichen.

### LAN-Party-Admin

Mit einem globalen Admin-Passwort kann ein Client beim Betreiben der LAN-Party helfen. Es gibt kein Standardpasswort: Solange der Server unter **Einstellungen → LAN-Modus → LAN-Party** keines setzt (6 bis 64 Zeichen), hat nur der Server-Rechner diese Rechte.

Ein Client gibt das Passwort unter **Einstellungen → LAN-Modus → Mehr → LAN-Party-Admin** ein. Das Gerät behält die Rechte, auch über Neustarts hinweg, bis man sich dort abmeldet, der Server das Passwort ändert oder entfernt oder der Server das Gerät sperrt. In der Lobby sind diese Teilnehmer mit **Admin** markiert.

Das Admin-Kennwort ist vom Food-Admin-Passwort (Standard `lanfood`, Eingabe unter **Food-Admin** im Tab Essen & Getränke) getrennt; beide werden einzeln festgelegt und eingegeben. Ein Gerät, das sich als Admin angemeldet hat, kann zusätzlich Essensbestellung und Getränkekasse verwalten, wie unten aufgeführt.

Zu den Admin-Rechten gehören:

- Chat-Nachrichten löschen, Teilnehmer stummschalten und freigeben, Durchsagen senden;
- jede Spielabstimmung und Bereitschaftsabfrage beenden oder abbrechen;
- die gesamte Verwaltung von Essensbestellung und Getränkekasse;
- [Info-Seiten](#info-seiten) anlegen, bearbeiten, umsortieren und löschen;
- [Turniere](#turniere) anlegen, durchführen, Gäste anmelden und Ergebnisse eintragen;
- den [Spielplan](#spielplan) aufbauen und bearbeiten, auch Verzug eintragen;
- jede geteilte Datei löschen sowie Gesamtspeicherplatz und größte Dateigröße der [Dateiablage](#dateiablage) ändern;
- Geräte sperren und entsperren.

Admins finden die Grenzen der Dateiablage und die Geräteliste unter **Einstellungen → LAN-Modus → Mehr → LAN-Party-Admin**; der Server-Rechner hat die Geräteliste an derselben Stelle. Ein gesperrtes Gerät wird sofort von der gesamten LAN-Party getrennt und verliert seine Admin-Rechte. Erneutes Koppeln hebt die Sperre nicht auf; **Entsperren** stellt den Zugang innerhalb einer Minute ohne Koppeln wieder her. Die Sperre betrifft nur die LAN-Party, nicht die Spielsynchronisation, auf die das Gerät bereits Zugriff hat.

Nur der Server-Rechner kann die Passwörter ändern und den Ordner der Dateiablage festlegen. Admins können weder den Server noch sich gegenseitig stummschalten oder sperren. Nach 5 Fehlversuchen ist ein Gerät 5 Minuten gesperrt. Der Server speichert nur einen gesalzenen Hash, das Passwort geht aber wie die übrige Party-Verbindung unverschlüsselt über das LAN; verwende daher kein wichtiges Passwort.


Solange die Party-Verbindung aktiv ist, erscheint unten rechts auf jedem Tab das Panel **LAN-Party**. Ein Klick auf die Titelleiste klappt es auf oder zu; LLNG merkt sich die Wahl. Eingeklappt zeigt die Leiste, wie viele Teilnehmer online sind und wie viele Chat-Nachrichten ungelesen sind.

- **Lobby:** zeigt alle, die gerade online sind. Der Server ist mit **Server** markiert, dein eigener Eintrag ist umrandet.
- **Chat:** Enter sendet, Umschalt+Enter beginnt eine neue Zeile. Nachrichten haben bis zu 500 Zeichen und 10 Zeilen. Jeder Teilnehmer kann etwa eine Nachricht pro Sekunde senden, kurzzeitig bis zu fünf. Der Server behält die letzten 200 Nachrichten in `lan/party-chat.json`; sie überstehen einen Neustart und erscheinen auch bei später Hinzugekommenen.
- **Durchsagen:** Auf dem Server hat das Panel ein zusätzliches Formular. Eine Durchsage (bis 300 Zeichen, **Info** oder **Wichtig**) erscheint als Popup in jedem verbundenen Launcher, egal welcher Tab offen ist. Die letzten 20 Durchsagen bleiben gespeichert.
- **Moderation (nur Server):** **×** neben einer Nachricht löscht sie für alle. **Stumm** in der Lobby hindert einen Teilnehmer am Schreiben, bis **Stumm aufheben** geklickt wird; das übersteht auch einen Server-Neustart.

### Wer spielt was

Alle fünf Sekunden prüft LLNG, ob ein Prozess aus einem Spieleordner der Bibliothek läuft: unter Linux anhand der Programmdatei, des Arbeitsverzeichnisses und von Wine-Pfaden (`Z:\...`), unter Windows anhand der Programmdatei. Sync-Daten in `.ouisync` und `ouisyncmount` zählen nicht. Laufen mehrere Spiele, gewinnt das zuletzt von LLNG gestartete. Die Lobby zeigt dann neben dem Teilnehmer „spielt OpenTTD seit 20:31“; der Eintrag verschwindet, wenn das Spiel endet oder der Teilnehmer offline geht.

- **Abschalten:** **Zeigen, was ich spiele** unter der Lobby abwählen. Die Einstellung gilt pro Gerät und liegt in `lan/party-prefs.json`.
- **Mitspielen:** startet dasselbe Spiel aus der eigenen Bibliothek. Definieren die Metadaten `game_start.join_args`, übergibt LLNG die Adresse des anderen Spielers, wie der Server sie sieht; für den Server selbst nutzen Clients die gekoppelte Serveradresse. Sonst startet nur das Spiel, und du trittst über dessen eigenes Menü bei. Das Spiel muss auf deinem Gerät installiert sein.
- Auch außerhalb von LLNG gestartete Spiele werden erkannt, wenn sie aus dem Bibliotheksordner laufen.

### Spielabstimmung und Bereitschaftsabfrage

Im Abschnitt **Nächstes Spiel** des Panels wird entschieden, was als Nächstes gespielt wird.

- **Abstimmung:** Jeder kann eine starten. **Abstimmung starten** klicken, 2 bis 8 Spiele aus dem Katalog hinzufügen, eine Dauer von 1, 2 oder 5 Minuten wählen und **Abstimmung starten** klicken. Das Panel öffnet sich bei allen. Jeder Teilnehmer hat eine Stimme und kann sie bis zum Ende ändern; alle sehen die Zahlen und wer wofür gestimmt hat. Die Abstimmung endet nach Ablauf der Zeit oder wenn ihr Ersteller oder der Server **Abstimmung beenden** klickt. Bei Gleichstand gewinnt das zuerst hinzugefügte Spiel. Es läuft immer nur eine Abstimmung.
- **Bereitschaftsabfrage:** Nach einer Abstimmung kann jeder **Bereitschaft abfragen** für das Gewinnerspiel klicken. Alle, die in diesem Moment online sind, nehmen teil, und das Panel öffnet sich bei ihnen. Jeder Launcher meldet sofort, ob das Spiel installiert ist, ein Update braucht oder fehlt, und jeder Teilnehmer klickt **Ich bin bereit** oder **Nicht bereit**. Die Abfrage ist abgeschlossen, wenn alle, die noch online sind, bereit sind, und läuft nach drei Minuten ab. Ihr Ersteller oder der Server kann sie abbrechen.
- Abstimmungen und Bereitschaftsabfragen liegen im Speicher des Servers und enden mit einem Server-Neustart.

### Essensbestellung

![Essensbestellung mit eigener Bestellung und Getränkeliste](../assets/screenshots/de/party-food.webp)

Solange die Party-Verbindung aktiv ist, zeigen die Launcher einen Tab **Essen & Getränke**.

- **Bestellen:** Solange die Bestellannahme offen ist, trägt jeder Positionen ein: Name (mit dem Launcher-Nicknamen vorausgefüllt und änderbar, damit man auch für den Nachbarn ohne funktionierenden Rechner bestellen kann), Nummer auf dem Flyer, Anzahl (1–20), Größe, Wünsche wie „Knobi, keine Ananas“ und den Preis pro Stück (zum Beispiel `8,50`). Man kann mehrere Einträge anlegen und eigene Einträge bearbeiten oder löschen, bis die Bestellannahme schließt. Die Liste unter dem Formular zeigt die eigenen Einträge und die eigene Summe inklusive Gebühren. Spieler sehen nur ihre eigenen Einträge.
- **Food-Admin:** Jeder Launcher, auch ein Client, kann sich unter **Food-Admin** mit dem Food-Admin-Passwort anmelden. Standard ist `lanfood`; ändern lässt es sich auf dem Server unter **Einstellungen → LAN-Server-Einstellungen → LAN-Party**, was zugleich alle Food-Admins abmeldet. Nach fünf falschen Passwörtern muss ein Gerät fünf Minuten warten. Der Server-Rechner ist immer Food-Admin.
- **Food-Admins können:**
  - Flyer-Bilder hochladen (PNG, JPEG oder WebP, bis 8 MB, höchstens 20), ihre Reihenfolge ändern, sie drehen, durch Ziehen eines Rechtecks zuschneiden und löschen;
  - die Bestellannahme öffnen und schließen (alle bekommen ein Popup);
  - allen einen Hinweis anzeigen, optional mit einer Gebühr pro Eintrag, zum Beispiel „2 € Liefergebühr pro Eintrag“; er erscheint als Popup und bleibt oben im Tab Essen stehen, und alle Summen enthalten die Gebühr;
  - alle Bestellungen sehen, Einträge oder eine ganze Person als bezahlt markieren, jeden Eintrag bearbeiten oder löschen (auch nach Schließen der Bestellannahme), eine zusammengefasste Liste für den Anruf lesen sowie Gesamtsumme und bereits bezahlten Betrag sehen;
  - alles zurücksetzen (Bestellungen, Hinweis, Gebühr, Status), optional samt Flyern.
- Bestellungen, Flyer und der Passwort-Hash liegen auf dem Server in `lan/party-food.json` und `lan/party-food-flyers/`. Preise werden in Euro angezeigt.

### Getränke und Kasse

Der Abschnitt **Getränke & Kasse** im selben Tab funktioniert wie eine Strichliste an der Theke. Food-Admins verwalten ihn ebenfalls.

- **Striche machen:** Namen eingeben (mit dem Launcher-Nicknamen vorausgefüllt, änderbar, um für jemand anderen einzutragen) und einen Artikel anklicken; das bucht ein Stück zum aktuellen Preis. Eigene Striche lassen sich 10 Minuten lang zurücknehmen. Darunter stehen die eigenen Konten mit verbraucht, bezahlt und offen sowie die letzten eigenen Striche. Spieler sehen nur ihre eigenen Striche und die Zahlungen zu diesen Namen.
- **Food-Admins können:** Artikel mit Preis anlegen, umbenennen, Preise ändern (bereits gebuchte Striche behalten ihren Preis), Artikel deaktivieren oder löschen; alle Konten sehen; Zahlungen pro Name buchen (negative Beträge erfassen Erstattungen oder Korrekturen) und löschen; jeden Strich löschen; alles als CSV exportieren; die Kasse zurücksetzen, optional samt Artikeln.
- **CSV-Export:** eine Zeile pro Strich und pro Zahlung, danach der Saldo pro Name. Deutsche Launcher schreiben `;` als Trennzeichen und Dezimalkommas, damit Tabellenprogramme die Datei direkt öffnen. Zellen, die eine Tabellenformel beginnen würden, bekommen ein vorangestelltes `'`.
- Die Daten liegen auf dem Server in `lan/party-tally.json`.

**Sicherheit:** Das Food-Admin-Passwort läuft wie der gesamte Party-Verkehr als einfaches HTTP durchs LAN. Ändere das Standardpasswort vor der Veranstaltung, wenn Teilnehmer nicht Food-Admin werden sollen.

**Sicherheit:** Die Kopplungsantwort läuft wie der Ouisync-Katalogschlüssel unverschlüsselt über UDP. Der Party-Verkehr ist einfaches HTTP ohne Verschlüsselung. Zwischen Launchern wird er maskiert, damit Virenscanner und Proxys, die HTTP untersuchen, ihn nicht erkennen und in Ruhe lassen (sie halten sonst gern Ereignisströme zurück oder antworten aus einem Cache); die Maskierung ist keine Verschlüsselung und verbirgt nichts vor jemandem, der gezielt mitliest. Wer den LAN-Verkehr mitlesen kann oder den Kopplungscode kennt, kann teilnehmen. Nutze das nur in einem vertrauenswürdigen Veranstaltungsnetz. Der Server kann einem Client mit der Aktion `identity.revoke` den Zugang entziehen; dessen offener Stream endet beim nächsten Ereignis oder Lebenszeichen.

### Dateiablage

![Dateiablage mit einem Ordner und einer hochgeladenen Datei](../assets/screenshots/de/party-files.webp)

Solange die LAN-Party-Verbindung aktiv ist, zeigt der Tab **Dateien** eine Dateiablage, die auf dem Server liegt. Alle Teilnehmer sehen alle Uploads zusammen mit dem Namen der Person, die sie hochgeladen hat.

- Zum Hochladen Dateien auf die Ablagefläche ziehen oder darauf klicken. Die Dateien werden nacheinander mit Fortschrittsbalken übertragen und lassen sich abbrechen. Ordner werden nicht unterstützt; packe sie in ein Archiv.
- **Ordner:** Alle dürfen Ordner anlegen (höchstens 200, fünf Ebenen tief). Uploads landen im gerade geöffneten Ordner. Ausgewählte Dateien verschiebst du mit **Verschieben nach**; Teilnehmer verschieben eigene Dateien, Admins alle. Umbenennen und löschen darf einen Ordner, wer ihn angelegt hat, oder ein Admin, und nur leere Ordner lassen sich löschen. Ordner gibt es nur in der Liste; die Dateien auf der Festplatte des Servers werden nicht verschoben.
- **Suche** filtert beim Tippen über alle Ordner; jedes Wort muss im Namen vorkommen. Jeder Treffer zeigt seinen Ordner. Auch der Filter nach Uploader (mit Anzahl und Größe je Person) gilt für alle Ordner. **Alle auswählen** wählt nur die angezeigten Dateien, so lassen sich alle Dateien einer Person in einem Schritt löschen.
- **Vorschau:** Ein Klick auf eine `.txt`-, `.nfo`-, `.info`- oder `.csv`-Datei oder ein Bild (PNG, JPEG, GIF, WebP, BMP) zeigt es rechts an. Text ist auf die ersten 256 KB begrenzt, Tabellen auf 200 Zeilen und 30 Spalten, Bilder auf 25 MB. `.nfo`- und `.info`-Dateien, die kein UTF-8 sind, werden mit der DOS-Codepage 437 gelesen.
- **Herunterladen** speichert die Datei im Download-Ordner des Browsers. Programme und Skripte sind markiert und erfordern vorher eine Bestätigung. LLNG prüft Dateien nicht auf Schadsoftware.
- Teilnehmer löschen ihre eigenen Dateien. Der Server-Rechner löscht jede Datei. Mehrere Dateien oder **Alle auswählen** markieren und **Auswahl löschen** verwenden. Clients mit dem [LAN-Party-Admin-Passwort](#lan-party-admin) können ebenfalls jede Datei löschen; das Food-Admin-Passwort gibt hier keine Rechte.
- Unter **Einstellungen → LAN-Modus → LAN-Party** legt der Server den Speicherordner (vollständiger Pfad), den gesamten Speicherplatz (Standard 20 GB) und die größte einzelne Datei (Standard 4 GB) fest. Standardordner ist `lan/party-files` neben der Datenbank. Nach einem Ordnerwechsel bleiben ältere Dateien im bisherigen Ordner und weiter verfügbar.
- Der Server hält 512 MB des Laufwerks frei und nimmt höchstens 1.000 Dateien und 16 gleichzeitige Übertragungen an. Die Dateien liegen unter zufälligen Namen mit der Endung `.bin`; die ursprünglichen Namen stehen in `lan/party-files.json`.

Die Übertragung nutzt den LAN-Party-Port (TCP 28385), eine weitere Firewall-Regel ist nicht nötig. Wie die übrige Party-Verbindung ist sie authentifiziert, aber nicht verschlüsselt.

### Info-Seiten

![Von einem Admin bearbeitete Info-Seite](../assets/screenshots/de/party-info.webp)

Der Tab **Infos** zeigt Seiten für alle auf der Party, zum Beispiel WLAN-Zugang, Regeln, Zeitplan, Kontakte und Serveradressen. Der Server-Rechner und [Admins](#lan-party-admin) bearbeiten sie, alle anderen lesen. Änderungen erscheinen sofort, und am Tab steht ein Punkt, bis du sie angesehen hast.

Die Seiten nutzen eine kleine Markdown-Teilmenge: Überschriften (`#` bis `####`), `**fett**`, `*kursiv*`, `` `Code` `` und Codeblöcke, Aufzählungen und nummerierte Listen (eine Ebene), Tabellen, Zitate (`>`), eine Trennlinie (`---`) und Links (`[Text](https://…)` oder eine nackte `http`-/`https`-Adresse). Zeilenumbrüche bleiben erhalten. HTML wird als Text angezeigt, andere Linkarten bleiben reiner Text, Bilder werden nicht dargestellt. Links öffnen in einem neuen Fenster.

Es gibt höchstens 30 Seiten mit je 20.000 Zeichen. Bearbeiten zwei Admins dieselbe Seite, wird das zweite Speichern abgelehnt, damit nichts unbemerkt überschrieben wird. Der Server speichert die Seiten in `lan/party-pages.json`.

### Turniere

![Laufendes K.-o.-Turnier mit Tabelle](../assets/screenshots/de/party-tournament.webp)

Im Tab **Turniere** laufen Wettbewerbe. Der Server-Rechner und [Admins](#lan-party-admin) legen ein Turnier an: Name, optional ein Spiel, Spieler je Team und einer von drei Modi: K.-o.-System, Doppel-K.-o. (mit zweitem Finale, falls der Spieler aus der Verliererrunde das erste gewinnt) oder Jeder gegen jeden (3 Punkte je Sieg, 1 je Unentschieden, danach die Punktedifferenz).

1. **Anmeldung:** Alle machen mit einem Klick mit, bei Teams durch Eintippen eines neuen oder vorhandenen Teamnamens. Admins tragen außerdem Gäste ohne Launcher ein, allein oder in ein Team, und entfernen Teilnehmer.
2. **Auslosen und starten:** Die Reihenfolge wird zufällig gelost, Freilose werden automatisch vergeben. Nötig sind mindestens 2 Teilnehmer (Doppel-K.-o.: 3), möglich höchstens 32 (Jeder gegen jeden: 16).
3. **Ergebnisse:** Nur Admins tragen sie ein. Am Tab sehen Teilnehmer, wie viele ihrer Spiele anstehen.
4. **Korrekturen:** Admins bearbeiten oder löschen ein Ergebnis jederzeit, auch nach Turnierende. Kommt dadurch jemand anderes weiter und bauen spätere Ergebnisse auf der Begegnung auf, werden diese nach einer Rückfrage gelöscht.

Turnierbaum und Rangliste aktualisieren sich bei allen sofort. Beendete Turniere bleiben als Verlauf erhalten; der Server speichert bis zu 30 Turniere in `lan/party-tournaments.json` und entfernt für ein neues das älteste beendete.

### Netzwerkdiagnose

![Netzwerk-Tab mit Geräten und Verbindungstest](../assets/screenshots/de/party-diagnostics.webp)

Der Tab **Netzwerk** hilft, Verbindungsprobleme zu finden.

- **Dieses Gerät prüfen** misst die Latenz zum Server und liest lokale Adresse und Paketgröße (MTU). Admins können **Alle Geräte prüfen** und sehen die Werte aller, mit Hinweisen auf Geräte, die dieselbe Adresse oder eine verringerte MTU verwenden.
- **Verbindungstest:** misst Latenz und Durchsatz zwischen zwei Geräten, die online sind (etwa 2 Sekunden je Richtung, ein Test zur Zeit). Jeder kann vom eigenen Gerät aus testen; Admins wählen beide Enden. Ergebnisse bleiben bis zum Neustart des Servers erhalten, höchstens 50; Spieler sehen nur Tests, an denen sie beteiligt sind.

Für einen Test lauscht der empfangende Client einige Sekunden auf TCP `28385` und nimmt nur die angekündigte Gegenstelle mit einem Einmalcode an. Die Installer geben diesen Port bereits frei; der Server-Rechner braucht das nie, weil er immer selbst die Verbindung aufbaut. Ein Client, der in dem Moment ein Minispiel hostet, lauscht bereits selbst auf diesem Port; dann beantwortet sein Spiele-Listener den Test (vorher endete der Test mit „Das andere Gerät konnte den Testport nicht öffnen“). Dafür brauchen beide Geräte diese Launcher-Version.

#### Client-Diagnose

![Netzwerk-Tab am Server mit eingeschalteter Client-Diagnose](../assets/screenshots/de/party-client-debugging.webp)

Ein Problem, das nur auf einem Rechner auftritt, etwa späte Chatnachrichten oder ein ruckelndes Minispiel, steht nicht im Log des Servers. Der Server und LAN-Admins können im Netzwerk-Tab die **Client-Diagnose** einschalten. Jeder verbundene Launcher sammelt dann erweiterte Logzeilen zu seiner Party-Verbindung und sendet sie alle paar Sekunden an den Server:

- `action`: jede Aktion des Fensters, wohin sie ging (`server` oder `game_host`) und wie lange der Launcher gewartet hat; häufige Spielmeldungen nur, wenn sie länger als 100 ms brauchten.
- `probe_answer` und `probe_event`: Alle fünf Sekunden fragt der Launcher den Server und misst die Antwort sowie dieselbe Frage, die als Ereignis über seinen Stream zurückkommt. Ein spätes oder fehlendes `probe_event` bei schnellem `probe_answer` deutet auf den Ereignis-Stream, beides langsam auf das Netzwerk.
- `state`: Zustand der Streams, ob statt der maskierten Verbindung einfaches HTTP benutzt wird, Hosting-Zustand, offene Fenster.
- `log`: die eigenen Party-Logzeilen des Launchers (Stream beendet, Aktion nicht gesendet).
- `window`: Messwerte des Launcher-Fensters: wie lange seine Anfragen samt Wartezeit im Browser brauchten, wie verspätet seine Timer liefen, ausgelassene Wiederholungsanfragen und seine eigene Zeitmessung zum Launcher.

Der Server schreibt eine Datei pro Gerät nach `lan/party-debug/` in seinem Datenordner (`<Gerät>-<Name>.log`, je höchstens 8 MB); der Netzwerk-Tab am Server zeigt Ordner und Dateien. Die Zeilen nennen Aktionen, nie deren Inhalt: kein Chattext, keine Passwörter. Jeder Client zeigt in seinem Netzwerk-Tab einen Hinweis, solange die Diagnose läuft. Nach einem Neustart des Servers ist der Schalter aus; nach dem Test wieder ausschalten.

### Wer hat was

![Übersicht Wer hat was](../assets/screenshots/de/party-downloads.webp)

Der Tab **Wer hat was** zeigt zu jedem Spiel, welche Geräte, die online sind, es installiert haben, ein Update brauchen oder noch herunterladen (mit Fortschritt). Die Geräte melden das etwa alle 15 Sekunden; **Nur Spiele, die alle haben** hilft bei der Auswahl des nächsten Spiels. Der Schalter, der das laufende Spiel in der Lobby verbirgt, verbirgt auch die eigene Bibliothek: Das Gerät erscheint dann ohne Angaben. Aus denselben Meldungen entsteht die Angabe **in der Party geteilt** im Widget der Seitenleiste: Katalog-Größe jedes Spiels mal Anzahl der Geräte mit vollständiger Kopie (installiert oder mit ausstehendem Update); Geräte mit verborgener Bibliothek zählen nicht.

### Jukebox

![Jukebox mit aktuellem Lied und abgestimmter Warteschlange](../assets/screenshots/de/party-jukebox.webp)

Im Tab **Jukebox** wünschen sich alle Lieder, entweder eine Audiodatei aus der Dateiablage (`mp3`, `ogg`, `opus`, `m4a`, `aac`, `flac`, `wav`) oder nur einen Titel, und stimmen ab. Das Lied mit den meisten Stimmen kommt als Nächstes; ein zweiter Klick nimmt die Stimme zurück. Jeder kann 5 offene Wünsche haben.

Die Musik kommt aus dem Server-Rechner: Dort **Hier abspielen** drücken. Das Launcher-Fenster des Servers spielt die Dateien ab und muss offen bleiben. Admins (auch vom eigenen Rechner aus) überspringen, pausieren und regeln die Lautstärke. Ein Wunsch ohne Datei wird nur angezeigt; ihn selbst abspielen und **Nächstes Lied** drücken. Die Warteschlange wird beim Neustart des Servers geleert.

### Minispiele

![Minispiel Rowstorm vor einer Runde](../assets/screenshots/de/party-minigames.webp)

Im Tab **Minispiele** liegen die eingebauten Mehrspielerspiele. Solange jemand spielt, zeigt die Teilnehmerliste das an („spielt Rowstorm seit …“), außer der Spieler hat das Teilen seiner Spiele abgeschaltet. Jedes Spiel zeigt seine Spielfläche, sobald du es öffnest: vor einer Runde die leere Arena, das Feld oder den Gebirgskamm, in der Lobby das, was der Host eingestellt hat.

![Glowtrail ohne Runde geöffnet: die leere Arena](../assets/screenshots/de/party-glowtrail-idle.webp)

#### Spielelisten

![Spieleliste von Skidfire mit dem eigenen Rennen und dem eines anderen Spielers](../assets/screenshots/de/party-minigame-rooms.webp)

Jedes Minispiel kann mehrere Spiele gleichzeitig laufen lassen. Der Reiter jedes Minispiels zeigt eine kleine Zahl, solange davon Spiele offen sind oder laufen (beendete zählen nicht), und der Eintrag **Minispiele** in der Navigation zeigt deren Summe; so sieht man, wo gerade etwas los ist, ohne jedes Spiel zu öffnen. Über jedem Spiel listet **Offene Spiele** sie auf, etwa „Spiel von Pixelfox · wartet auf Mitspieler · 3/8 Spieler“; die eigenen Spiele stehen oben, danach die, die noch Mitspieler suchen. **Anzeigen** holt ein Spiel in den Bereich darunter; dort trittst du mit dem Knopf des Spiels bei (Mitfahren, Hinsetzen) oder schaust einfach zu. Wer ein Spiel eröffnet, ist sein Host: er stellt es ein und startet es, wie bisher. Jeder Spieler hostet pro Minispiel (pro Kartenspiel) höchstens ein offenes Spiel; erneutes Eröffnen zeigt dieses Spiel an. Ein Spiel verschwindet aus der Liste, wenn der letzte Spieler gegangen ist, oder 15 Minuten nach seinem Ende. Höchstens 16 Spiele eines Minispiels können gleichzeitig offen sein. Zeigt dein Fenster gerade kein Spiel, während eines deiner eigenen offen ist (etwa nach einem Neuladen), zeigt es dieses.

#### Spiele auf den Rechnern der Spieler

Ein Client führt die Spiele, die er eröffnet, selbst aus, und die anderen Spieler verbinden sich direkt mit diesem Rechner; der Party-Server listet das Spiel nur, vergibt den Zugang und bleibt die Ausweichroute ([ADR-0005](../shared/adr/ADR-0005.md)). So verteilt sich die Last vieler gleichzeitiger Echtzeitspiele auf die Rechner der Hosts, und die Spieler sparen einen Umweg. Die Liste zeigt, wo ein Spiel läuft („läuft bei Pixelfox“); gespielt wird in beiden Fällen gleich.

- **Einstellung:** **Meine Minispiele auf diesem Rechner hosten** in der Lobby (standardmäßig an, nur auf Clients). Aus: deine Spiele laufen wie bisher auf dem Server. Ausschalten beendet die Spiele, die gerade auf deinem Rechner laufen. Die Zeile unter dem Schalter zeigt, ob deine Spiele auf deinem Rechner laufen und wie viele Hosts du direkt oder über den Server erreichst.
- **Port:** Solange du ein Spiel hostest, lauscht LLNG auf TCP `28385`, nur für Spielaktionen und den Spiel-Stream. Die Installer geben diesen Port bereits frei; portable oder selbst gebaute Installationen brauchen die Regel aus [Firewall-Ports](#firewall-ports). Eine Minute nach dem Ende deines letzten Spiels schließt LLNG den Port wieder. Solange er offen ist, kann ein Netzwerktest diesen Rechner nicht als Empfänger nutzen.
- **Prüfung:** Bevor ein Spiel auf deinem Rechner startet, verbindet sich der Server mit ihm und prüft, dass dort wirklich dein LLNG antwortet. Klappt das nicht (gesperrter Port, anderes Subnetz), startet das Spiel auf dem Server, und die Zeile unter dem Schalter sagt es.
- **Zugang:** Jeder Spieler bekommt vom Server ein Ticket, zehn Minuten gültig und im Hintergrund erneuert; dein Rechner nimmt nur diese Tickets an. Eine Kopplung mit den anderen Spielern ist nicht nötig.
- **Ausweichroute:** Erreicht ein Spieler deinen Rechner nicht direkt, laufen seine Aktionen und die Updates deines Spiels über den Server. Niemand muss etwas tun; der Spieler hat nur einen Umweg mehr.
- **Gehen:** Schließt du LLNG oder gehst offline, enden deine Spiele wie ein Spiel, das alle verlassen haben. Spieler, die offline gehen, meldet der Server deinem Rechner; die Spiele geben ihre Plätze wie gewohnt an Bots. Turniereinträge und der Hinweis „spielt gerade“ in der Lobby laufen wie bisher über den Server.

#### Pause, Stopp, Zurücksetzen und Ton

![Pausierter Glowtrail-Lauf mit der Steuerleiste für Pause, Stopp, Zurücksetzen und Ton](../assets/screenshots/de/party-minigame-paused.webp)

Jedes Spiel hat über dem Spielfeld dieselbe Steuerleiste:

- **Pause** / **Weiter** (Taste **P**) hält das Spiel für alle an. Jeder Mitspieler der Runde darf pausieren; die Statuszeile zeigt, wer es war. Nach dem Fortsetzen wartet das Spiel noch 1,5 Sekunden, damit niemand überrascht wird. Countdowns und die Aufschlagzeit laufen dort weiter, wo sie standen. Aus einer pausierten Rowstorm-Runde fällt niemand heraus: Wessen Verbindung in der Pause abreißt, bekommt die üblichen zehn Sekunden erst, wenn die Runde wieder läuft.
- **Stopp** beendet das laufende Spiel für alle. Ein gestopptes Spiel hat keinen Sieger, zählt keinen Sieg und kann nicht ins Turnier eingetragen werden; an den Kartentischen wird das Spiel nicht gewertet, das nächste kann direkt folgen.
- **Zurücksetzen** beginnt das Spiel mit denselben Spielern von vorn: neuer Durchgang oder neues Match, leere Felder oder ein neues erstes Spiel, und Siegzähler oder Punkteliste beginnen bei null.
- **Ton an** / **Ton aus** (Taste **M**) schaltet die Spielgeräusche aller Minispiele in diesem Fenster. Die Einstellung bleibt gespeichert. Die Geräusche sind kurze erzeugte Töne und erklingen nur für das Spiel, das gerade zu sehen ist.

Stopp und Zurücksetzen fragen vorher nach. Stoppen und zurücksetzen darf nur, wer die Runde eröffnet hat, ein Party-Manager oder der Server. Beim Üben in Rowstorm wirken Pause, Stopp und Zurücksetzen nur im eigenen Fenster und fragen nicht nach.

#### Rowstorm

Steine aus vier Blöcken fallen in ein Feld von 12 × 22; volle Reihen verschwinden. **Allein üben** braucht keine Gegner. Eine Runde hat 2 bis 10 Spieler: Einer eröffnet sie, andere steigen ein, der Eröffner oder ein Admin startet. Alle bekommen dieselben Steine, und wer als Letzter übrig ist, gewinnt.

![Rowstorm-Runde gegen vier Bots, mit den neun anderen Feldern und den Zahlen an den Reitern](../assets/screenshots/de/party-rowstorm-bots.webp)

Die neun anderen Felder stehen immer neben dem eigenen, fünf pro Reihe, jedes mit der Taste seines Platzes. In der Lobby füllt der Eröffner oder ein Admin freie Plätze mit **Bot hinzufügen** (das ✕ am Feld eines Bots entfernt ihn wieder); so kann auch eine Person allein eine Runde spielen. Bots setzen ihre Steine selbst, werden mit jedem Level schneller, schicken und bekommen Reihen und setzen Sondersteine ein; sie machen ab und zu einen Fehler und sind damit schlagbar. Ist kein Mensch mehr in der Runde, endet sie sofort, und die übrigen Bots werden nach Punkten platziert. Eine Runde mit Bot lässt sich nicht in ein Turnier eintragen.

| Taste | Wirkung |
|---|---|
| ← → | bewegen |
| ↑ oder X / Z oder Y | rechts / links drehen |
| ↓ / Leertaste | eine Reihe tiefer / fallen lassen |
| C oder Umschalt | Stein halten |
| 1 – 9, 0 | aktuellen Sonderstein beim Spieler mit dieser Nummer einsetzen (auch bei dir); 0 ist der zehnte Platz |
| D | aktuellen Sonderstein verwerfen |

Ein Klick auf ein Feld setzt den Sonderstein bei diesem Spieler ein. **Größe** skaliert das Bild, **Landeplatz anzeigen** umrandet, wo der Stein landet. Unten liegt der Party-Chat (Enter sendet, Escape führt zurück ins Spiel).

Wer 2, 3 oder 4 Reihen auf einmal abräumt, schickt jedem Gegner 1, 2 oder 4 Störreihen. Je abgeräumter Reihe wird ein Block deines Feldes zum Sonderstein; räumst du seine Reihe ab, kommt er in deinen Vorrat (höchstens 18, der Reihe nach).

| Sonderstein | Wirkung beim Ziel |
|---|---|
| Extrareihe | eine Störreihe unten |
| Sondersteine löschen | Sondersteine werden normale Blöcke |
| Reihe weg | die unterste Reihe verschwindet |
| Schwerkraft | alle Blöcke fallen; volle Reihen verschwinden |
| Linksdrall | alle Blöcke rutschen nach links |
| Kahlschlag | das Feld wird geleert |
| Blockbombe | Bombensteine sprengen ihre Umgebung und verstreuen sie weiter oben |
| Steintausch | der fallende Stein wird ein anderer |
| Beben | Reihen verschieben sich zur Seite |
| Zufallslöcher | zehn zufällige Blöcke verschwinden |
| Feldtausch | die beiden Spieler tauschen ihre Felder; die oberen sechs Reihen werden geräumt |
| Zebra | jede zweite Spalte verschwindet |

Ein kurzer Verbindungsabbruch wird verziehen; nach 10 Sekunden ist der Spieler raus. Bei einem Duell kann ein Admin **Ins Turnier übernehmen** drücken: Das Ergebnis geht in die wartende Begegnung der beiden in einem Einzel-[Turnier](#turniere), dessen Spiel `Rowstorm` heißt. Die Statuszeile zeigt, mit welcher Verzögerung die Gegner deine Züge sehen.

#### Glowtrail

![Glowtrail-Lauf mit Bots in der Verfolgerkamera](../assets/screenshots/de/party-glowtrail.webp)

![Glowtrail-Lauf in der Draufsicht](../assets/screenshots/de/party-glowtrail-top.webp)

Lichtrenner in 3D für 2 bis 8 Fahrer. Jedes Bike zieht eine Lichtwand hinter sich her; wer in die Arenawand, in eine Spur oder frontal in ein anderes Bike fährt, scheidet aus, und wer zuletzt noch fährt, gewinnt den Lauf. Bikes, die im selben Takt crashen, teilen sich den Platz. Die Wand ist 120 Felder lang (etwa zehn Sekunden Fahrt): ihr altes Ende löst sich hinter dem Bike auf und ist kein Hindernis mehr, und die Wand eines gecrashten Bikes zerfällt schnell. Die Verfolgerkamera schwenkt nach einer Kurve weich mit, statt sofort umzuspringen.

Einer eröffnet eine Runde, andere machen mit, und wer eröffnet hat (oder ein Admin), kann freie Plätze mit **Bots** auffüllen und starten. Nach drei Sekunden Countdown bewegt der Server jedes Bike pro Takt (12 pro Sekunde) um ein Feld und schickt die Bewegungen an alle; der Launcher zeichnet sie nur, sodass niemand mit gefälschten Positionen schummeln kann. Die Arena wächst mit der Zahl der Fahrer. **Revanche** startet den nächsten Lauf mit denselben Fahrern und behält die Siege. Wer die Runde eröffnet hat, kann sie verlassen und den Bots zuschauen.

| Taste | Wirkung |
|---|---|
| ← → oder A / D | links / rechts abbiegen (aus Sicht des Bikes) |
| Leertaste, ↑ oder W | Turbo: 1,5 Sekunden lang zwei Felder pro Takt, danach 6 Sekunden Aufladen |
| V | Kamera: Verfolger, Übersicht oder Draufsicht (senkrecht von oben auf die ganze Arena, Norden oben) |
| F | beim Zuschauen dem nächsten Fahrer folgen |

Die Arena nimmt die Höhe, die das Fenster darunter noch hat; ein großes Fenster zeigt also eine große Arena statt eines flachen Streifens. Auf Touchscreens erscheinen unter der Arena Tasten für links, Turbo und rechts. Die Ansicht nutzt WebGL; ohne WebGL zeigt der Launcher eine flache Draufsicht. Für ein Duell zweier Personen kann ein Admin wie bei Rowstorm **Ins Turnier eintragen** drücken, für ein Turnier mit dem Spielnamen `Glowtrail`.

#### Pulseball

![Pulseball, zwei gegen zwei, beim Aufschlag](../assets/screenshots/de/party-pulseball.webp)

Volleyball mit leuchtenden Kuppeln für zwei Teams mit je einem oder zwei Spielern. Halte den Ball auf deiner Seite vom Boden fern und spiel ihn über das Netz; ein Team darf ihn höchstens dreimal hintereinander berühren. Jeder Ballwechsel zählt einen Punkt. Das erste Team mit 11 Punkten und zwei Punkten Vorsprung gewinnt, spätestens bei 15 Punkten. Das Team, das gepunktet hat, schlägt als Nächstes auf, im Team reihum; der Ball schwebt über dem Aufschläger, bis ihn jemand berührt, und fällt nach zwei Sekunden von selbst. Die Kuppeln sind aus Wackelpudding: Sie strecken sich beim Steigen, werden beim Landen platt gedrückt und neigen sich in ihre Bewegung.

Einer eröffnet ein Match, die anderen spielen mit (der Launcher füllt das kleinere Team auf), und **Team wechseln** bringt dich auf die andere Seite, solange dort Platz ist. Wer eröffnet hat (oder ein Admin), kann **Bots** hinzufügen und starten. Wer mitten im Match geht oder offline ist, wird bis zum Ende von einem Bot vertreten. **Revanche** behält die Teams und zählt die Siege.

| Taste | Wirkung |
|---|---|
| ← → oder A / D | nach links / rechts |
| ↑, W oder Leertaste | springen |

Auf Touchscreens erscheinen unter dem Spielfeld Tasten für links, springen und rechts. Der Server rechnet das Match mit 60 Schritten pro Sekunde und sendet 30-mal pro Sekunde einen Zwischenstand über den Spiele-Kanal; der Launcher sendet nur, welche Tasten gedrückt sind, jede Meldung mit einer laufenden Nummer, damit eine unterwegs überholte Meldung keine neuere rückgängig macht. Deine eigene Kuppel bewegt sich auf deinem Bildschirm sofort (der Launcher sagt sie mit derselben Physik wie der Server voraus und korrigiert sanft), und Ball und andere Kuppeln werden zwischen den Zwischenständen bis zur Gegenwart weitergerechnet. Bei einem Duell zweier Personen kann ein Admin **Ins Turnier eintragen** drücken, für ein Turnier mit dem Spiel `Pulseball`.

#### Skidfire

![Skidfire-Rennen mit Bots, Kamera auf dem Führenden](../assets/screenshots/de/party-skidfire.webp)

Rennspiel mit Waffen in der Draufsicht für zwei bis acht Autos; freie Plätze füllen Bots. Wer das Rennen eröffnet, wählt eine von 23 Strecken und die Rundenzahl: schnelle wie Speedway Oval oder Orbit Ring, kurvige wie Serpent Pass oder Wave Coast und enge voller Spitzkehren wie Canyon Switchback, Hairpin Heights oder Fortress Walls. Nach drei Sekunden Countdown starten alle aus der Startaufstellung; wer zuerst alle Runden schafft, gewinnt. Neben dem Asphalt wird das Auto stark gebremst, und eine Runde zählt nur, wenn das Auto auch die hintere Hälfte der Strecke gefahren ist.

![Skidfire-Lobby mit der gewählten Strecke](../assets/screenshots/de/party-skidfire-lobby.webp)

Vor dem Start sehen alle, die das Rennen anzeigen, die gewählte Strecke mit ihren Item-Boxen; sie wechselt bei allen, sobald der Host eine andere auswählt.

An drei Stellen liegen Item-Boxen auf der Strecke. Wer durchfährt und kein Item hat, bekommt eins; die Box ist nach ein paar Sekunden wieder da. Das Item feuerst du **nach vorn** oder **nach hinten**:

| Item | Nach vorn | Nach hinten |
| --- | --- | --- |
| Ölfleck | hinter dem Auto abgelegt; wer durchfährt, dreht sich | ebenso |
| Mine | hinter dem Auto abgelegt; sie ist nach einer halben Sekunde scharf und stoppt das Auto, das sie trifft | ebenso |
| Laser | gerader Strahl nach vorn, trifft das erste Auto in der Linie | dasselbe nach hinten |
| Lenkrakete | steuert auf das nächste Auto vor dir im Rennen zu | auf das nächste hinter dir |
| Turbo | kurzer Geschwindigkeitsschub | ebenso |
| Schild | fängt den nächsten Treffer ab | ebenso |

Öl und Minen landen immer hinter dem Auto, egal mit welcher Taste, damit niemand in die eigenen fährt; hinten ist dort, wo das Auto herkommt, auch beim Rückwärtsfahren. Autos, die sich berühren, drängen einander weg wie zwei gleich schwere Körper: Das von hinten getroffene Auto wird schneller und das hintere langsamer, ein Stoß in die Seite lässt das andere Auto seitlich rutschen, und Tür an Tür verliert niemand Tempo.

Je weiter hinten ein Auto liegt, desto stärker die Items (Raketen und Turbo statt Öl und Minen). Bots fahren die Strecke auf ihrer eigenen Spur, setzen zurück, wenn sie feststecken, und setzen Items ein, wenn ein Ziel in Reichweite ist. Verlässt jemand das laufende Rennen, übernimmt ein Bot das Auto. Das Rennen endet, wenn alle menschlichen Fahrer im Ziel sind, spätestens 25 Sekunden nach dem Sieger. Jedes Rennen zählt einen Sieg für den Gewinner; Revanchen behalten den Zähler. Ein Duell zweier Spieler ohne Bots kann in ein wartendes Turnierspiel eingetragen werden.

| Taste | Aktion |
| --- | --- |
| Hoch / W | Gas geben |
| Runter / S | bremsen, dann rückwärts |
| Links/rechts oder A/D | lenken |
| Leertaste oder E | Item nach vorn feuern |
| Umschalt oder Q | Item nach hinten feuern |
| V | Kamera: eigenes Auto oder ganze Strecke |

![Skidfire auf Canyon Switchback, ganze Strecke](../assets/screenshots/de/party-skidfire-track.webp)

Auf Touchscreens erscheinen auf der Strecke Knöpfe für Lenkung, Gas, Bremse und beide Item-Richtungen. Der Server berechnet das Rennen; dein eigenes Auto reagiert sofort auf deine Tasten und wird sanft korrigiert, wenn der Server etwas anderes gesehen hat.

#### Arcfall

![Arcfall-Duell mit Bots, ein Geschoss im Flug](../assets/screenshots/de/party-arcfall.webp)

Rundenbasierte Artillerie für zwei bis sechs Geschütze; freie Plätze füllen Bots. Jede Runde hat einen neuen, zufällig erzeugten Gebirgskamm, auf dem die Geschütze verteilt stehen, in zufälliger Reihenfolge. Wer dran ist, stellt **Winkel** (0° rechts, 90° senkrecht, 180° links) und **Kraft** ein und feuert. Das Geschoss fliegt eine echte Wurfparabel: Die Schwerkraft zieht es nach unten, und der **Wind** dieses Zuges drückt es zur Seite (oben mit Stärke und Pfeil angezeigt; er wechselt jeden Zug). Boden und Geschütze halten es auf.

Die Explosion reißt einen runden Krater in den Kamm und beschädigt jedes Geschütz in ihrem Radius, je näher, desto mehr; ein Volltreffer gibt Zusatzschaden. Ein Geschütz, dem der Boden weggesprengt wird, fällt, und ein tiefer Sturz schadet ebenfalls. Bei 0 HP ist ein Geschütz draußen. Wer am Ende noch steht, gewinnt die Runde; fallen die letzten beiden durch denselben Schuss, gewinnt niemand. Jeder Zug dauert höchstens 30 Sekunden, sonst verfällt er. Die gepunktete Linie zeigt deinen letzten eigenen Schuss, damit du nachkorrigieren kannst. Dezente Schlieren am Himmel ziehen mit dem Wind: Je stärker er weht, desto mehr und desto schneller.

Über dem Kamm erscheinen ab und zu **Bonus-Kisten**, höchstens drei gleichzeitig; das Zeichen auf der Kiste zeigt den Inhalt. Ein Geschoss, das durch eine Kiste fliegt, sammelt sie für den Schützen ein und fliegt weiter: Ein guter Schuss nimmt die Kiste mit und trifft trotzdem.

| Kiste | Wirkung |
|---|---|
| Nova | eine Ladung mit breiter, schwerer Explosion |
| Splitter | eine Ladung, die sich am höchsten Punkt der Flugbahn in drei kleine teilt |
| Bohrer | zwei Ladungen mit wenig Schaden, aber tiefem Loch: Geschütze stürzen hinein |
| Schild | 45 Schildpunkte (höchstens 90); der Schild fängt Schaden ab, bevor das Geschütz ihn nimmt |
| Reparatur | 35 HP zurück, bis 100 |

Unter dem Spielfeld listet **Ladung** auf, was du hast; wähle per Klick oder mit den Tasten **1** bis **4**, auch während andere zielen. Plasma ist die Standardladung und geht nie aus. Ist eine Sonderladung verbraucht, wechselt das Geschütz zurück auf Plasma. Bots verschießen die Sonderladungen, die sie einsammeln. Eine neue Runde beginnt ohne Kisten, Sonderladungen und Schilde.

![Arcfall-Winkelmesser am eigenen Geschütz](../assets/screenshots/de/party-arcfall-aim.webp)

Bist du dran, öffnet sich um dein Geschütz ein **Winkelmesser**: Gradmarken alle 15°, Ringe für die Kraft und ein Knopf am Ende der Ziellinie. Zieh den Knopf mit der Maus oder dem Finger: Seine Richtung ist der Winkel, sein Abstand zum Rohr die Kraft. Das Mausrad ändert die Kraft; ein Doppelklick auf den Winkelmesser feuert.

Bots berechnen einen Schuss aufs Ziel und zielen mit einer kleinen Ungenauigkeit, sie treffen also oft, aber nicht immer. Verlässt jemand die laufende Runde, zielt ein Bot für ihn. Jede Runde zählt einen Sieg für den Gewinner; Revanchen behalten den Zähler. Ein Duell zweier Spieler ohne Bots kann in ein wartendes Turnierspiel eingetragen werden.

| Taste | Aktion |
| --- | --- |
| Knopf des Winkelmessers ziehen | Winkel und Kraft einstellen |
| Links/rechts oder A/D | Rohr um 1° drehen (mit Umschalt 5°) |
| Hoch/runter oder W/S | Kraft um 1 ändern (mit Umschalt 5) |
| Leertaste oder Enter | feuern |

Unter dem Schlachtfeld erledigen Schieberegler und Knöpfe für Winkel, Kraft und Feuer dasselbe auf Touchscreens. Der Server berechnet jeden Flug, alle sehen also denselben Schuss.

#### Bollwerk

![Bollwerk in der ersten Welle: eine Mauer, Türme und Angreifer unterwegs](../assets/screenshots/de/party-bulwark.webp)

Kooperative Turmverteidigung für ein bis acht Spieler in 3D. Alle verteidigen gemeinsam einen **Kern** (20 Punkte) gegen Wellen von Angreifern, die durch die Tore kommen; jeder läuft als eigene Figur herum und schießt. Das Team gewinnt nach 20 Wellen und verliert, wenn der Kern weg ist. Nach jeder überstandenen Welle repariert sich der Kern um 3 Punkte, höchstens bis 20.

Zwischen zwei Wellen liegt die **Bauphase** (75 Sekunden vor der ersten Welle, danach 45). Jeder gibt sein eigenes **Mana** für Mauern und Türme aus, und die nächste Welle beginnt, wenn alle **bereit** sind oder die Zeit um ist. Jede überstandene Welle bringt allen neues Mana. Kleine Teams bekommen mehr pro Kopf: ein einzelner Verteidiger das 1,8-Fache der Grundmenge, zwei das 1,6-Fache, drei 1,4, vier 1,2, ab fünf die Grundmenge (80 nach der ersten Welle, mit jeder Welle 10 mehr; 200 zum Start). Der Spielleiter kann die Menge mit **Mana pro Welle** von −50 % bis +200 % ändern, in der Lobby und auch im laufenden Spiel; das gilt ab der nächsten Auszahlung, in der Lobby auch für das Startmana. Ein Boss hat gegen kleine Teams weniger Lebenspunkte.

Große Angreifer zerplatzen in leuchtende **Mana-Boxen**, die wegfliegen und dort liegen bleiben, wo sie landen: Ein Brocken lässt eine fallen (30 Mana), ein Boss sechs (je 40), beides angepasst an die Einstellung des Spielleiters. Lauf über eine Box, um sie einzusammeln; das Mana gehört dir, zusätzlich zur Wellenbelohnung. Boxen bleiben liegen, bis jemand sie nimmt. **+50** neben einem Namen gibt Mana an Mitspieler weiter. Man kann in ein laufendes Spiel einsteigen und erhält das Mana der bereits gespielten Wellen.

![Bollwerk-Lobby mit der Mana-Einstellung des Spielleiters](../assets/screenshots/de/party-bulwark-lobby.webp)

Ein **Schutzschild** umgibt den Kern. Die Angreifer bleiben an seiner Oberfläche stehen und schlagen darauf ein, bis sie vernichtet sind oder der Schild zusammenbricht; erst dann kommen sie an den Kern. Wurde der Schild eine Weile nicht getroffen, lädt er wieder auf, auch zwischen den Wellen. Jeder Spieler kann jederzeit die nächste **Schildstufe** für das ganze Team aus seinem eigenen Mana bezahlen:

| Schildstufe | Preis | Punkte | Lädt nach | Punkte pro Sekunde |
|---|---|---|---|---|
| 1 | – | 80 | 8 s | 6 |
| 2 | 100 | 160 | 7 s | 10 |
| 3 | 200 | 280 | 6 s | 16 |
| 4 | 320 | 440 | 5 s | 25 |
| 5 | 480 | 640 | 4 s | 38 |

**Mauern lenken die Angreifer um:** Sie nehmen immer den kürzesten offenen Weg, der auf dem Boden zu sehen ist. Der Weg von einem Tor zum Kern lässt sich nie ganz versperren; eine solche Mauer wird abgelehnt. Bauen und Verkaufen geht nur zwischen den Wellen. Wer in derselben Bauphase verkauft, bekommt den vollen Preis zurück, später 70 %. Verkaufen darf nur, wer gebaut hat, oder der Spielleiter.

| Bauwerk | Mana | Wirkung |
|---|---|---|
| Mauer | 10 | versperrt den Weg; ein Turm kann darauf gesetzt werden |
| Geschützturm | 60 | schnelle Einzelschüsse, auch auf Flieger |
| Kanone | 110 | langsame Granaten mit Explosion, nur am Boden |
| Frostturm | 90 | verlangsamt alle in der Nähe, auch Flieger |

Türme lassen sich zweimal ausbauen, auch während einer Welle.

| Waffe | Mana | Wirkung |
|---|---|---|
| Karabiner | – | gleichmäßige Einzelschüsse |
| Streuflinte | 150 | fünf Kugeln auf kurze Entfernung |
| Werfer | 300 | Explosion auf große Entfernung, trifft auch Flieger |

Die **Schadensstufe** (bis 5) stärkt alle eigenen Waffen. Schüsse fliegen über Mauern.

Angreifer: Fußvolk, schnelle **Läufer** (ab Welle 2), gepanzerte **Brocken** (3), **Flieger**, die Mauern ignorieren (4), und alle fünf Wellen ein **Boss**. Sie werden jede Welle zäher, in den Wellen 3, 6 und 9 öffnen sich weitere Tore, und größere Teams bekommen mehr Gegner.

![Bollwerk mit der Verfolgerkamera](../assets/screenshots/de/party-bulwark-follow.webp)

| Taste | Aktion |
| --- | --- |
| WASD oder Pfeile | laufen |
| Maus, Taste oder Leertaste halten | zielen und feuern |
| 1–4, dann klicken | Mauer oder Turm bauen |
| 5 / 6, dann klicken | ausbauen / verkaufen |
| 7 | nächste Schildstufe |
| Esc oder Rechtsklick | zurück zur Waffe |
| Q | nächste eigene Waffe |
| R | bereit |
| V | Verfolgerkamera oder ganze Karte |

Die 3D-Ansicht braucht WebGL 2; ohne zeichnet der Launcher eine flache Karte von oben. Bollwerk wird mit Tastatur und Maus gespielt.

#### Kartenspiele

Im Tab **Kartenspiele** gibt es je Spiel einen Tisch. Einer eröffnet ihn, andere setzen sich dazu, und wer eröffnet hat (oder ein Admin), kann freie Plätze mit **Bots** auffüllen und geben. Der Server mischt, prüft jeden Zug und hält jede Hand geheim; nach dem Spiel werden alle Hände aufgedeckt. Die **Spielliste** zählt alle Spiele zusammen. Steht jemand während eines Spiels auf oder ist 30 Sekunden offline, übernimmt ein Bot den Platz, damit die anderen weiterspielen können. Der Geber wechselt mit jedem Spiel.

##### Mau-Mau

![Mau-Mau-Tisch mit zwei Bots](../assets/screenshots/de/party-maumau.webp)

2 bis 5 Spieler, 32 Karten, je 5 auf die Hand. Eine Karte gleicher Farbe oder gleichen Werts wie die oberste Karte legen oder auf den Stapel klicken, um zu ziehen.

| Karte | Wirkung |
|---|---|
| 7 | der Nächste zieht zwei Karten, außer er legt selbst eine 7; 7er addieren sich |
| 8 | der Nächste setzt aus |
| Bube | geht auf alles außer einen Buben; du wünschst die Farbe, die folgen muss |

Wer nicht legen kann oder will, zieht eine Karte und darf nur diese legen oder behalten (**Behalten und weiter**). Vor der vorletzten Karte **Mau!** drücken, sonst gibt es zwei Strafkarten. Wer die letzte Karte legt, gewinnt das Spiel; alle anderen schreiben ihre restlichen Karten als Strafpunkte auf (7–9 Augenwert, 10 = 10, Bube = 20, Dame = 3, König = 4, Ass = 11). Weniger Punkte sind besser.

##### Skat

![Skat-Tisch während eines Stichs](../assets/screenshots/de/party-skat.webp)

Genau drei Plätze (mit Bots auffüllbar), Internationale Skatordnung, Turnierbild mit vier Farben (Kreuz schwarz, Pik grün, Herz rot, Karo orange).

1. **Reizen:** Mittelhand sagt Vorhand (Wert wählen und **Reizen** oder **Passe**; wer hört, sagt **Ja** oder passt), danach sagt Hinterhand dem Gewinner. Reizt niemand, darf Vorhand **für 18 spielen**, sonst wird eingepasst.
2. **Skat:** Der Alleinspieler nimmt den Skat auf und drückt zwei Karten (zwei Karten anklicken, **Drücken**) oder spielt **Hand**.
3. **Spiel:** Kreuz (12), Pik (11), Herz (10), Karo (9), Grand (24) oder Null (23, Hand 35, ouvert 46, ouvert Hand 59). Schneider und Schwarz lassen sich nur beim Handspiel ansagen; ein offenes Farb- oder Grandspiel gilt als Schwarz angesagt.
4. **Stiche:** Vorhand spielt aus; es muss bedient werden (bei Farbspielen und Grand gehören die Buben zu den Trümpfen). Der Alleinspieler braucht 61 von 120 Augen, der Skat zählt für ihn; beim Null darf er keinen einzigen Stich machen.

Der Spielwert ist Grundwert × (Spitzen mit/ohne + 1 Spiel + Hand + Schneider + Schneider angesagt + Schwarz + Schwarz angesagt + ouvert). Bleibt er unter dem Reizwert, ist das Spiel überreizt und verloren, und zwar mit dem kleinsten Vielfachen des Grundwerts, das den Reizwert erreicht. Die Spielliste zählt ein gewonnenes Spiel mit seinem Wert und ein verlorenes mit dem doppelten Wert negativ. Beim Zeigen auf eine Zeile steht dort, was gespielt wurde.

### Sitzplan

![Sitzplan mit zwei Tischen](../assets/screenshots/de/party-seats.webp)

Der Tab **Sitzplan** zeigt, wer wo sitzt. Ein Admin setzt den Haken **Plan zeichnen**, stellt Spalten und Reihen ein (höchstens 20 × 20) und klickt Felder an, um Plätze anzulegen oder zu entfernen. Jeder klickt auf einen freien Platz, um sich dort einzutragen; ein anderer Platz bedeutet Umzug. Belegte Plätze zeigen Spitzname, IP-Adresse und ob das Gerät online ist. Ein Klick auf einen belegten Platz bietet **Verbindung testen** an und startet einen Test der [Netzwerkdiagnose](#netzwerkdiagnose) dorthin. Admins können jeden Platz freigeben. Der Plan bleibt beim Neustart des Servers erhalten.

### Spielplan

![Spielplan mit laufendem Spiel und zwei Tagen](../assets/screenshots/de/party-schedule.webp)

Der Tab **Spielplan** ist der Fahrplan der Party: ein Kalender mit einer Spalte je Tag, einer Linie je Rasterschritt und einer Linie für die aktuelle Uhrzeit. Jeder sieht ihn. Unter der Werkzeugleiste zeigen Karten, was **Jetzt** läuft und was **Als Nächstes** kommt, samt den Knöpfen zum Mitmachen:

- **Spiel starten** startet das geplante Spiel auf diesem Gerät. Spielt es in der Lobby schon jemand, heißt der Knopf **Mitspielen (Name)** und tritt diesem Spiel bei, wie das **Mitspielen** der Lobby.
- Fehlt das Spiel hier oder gibt es ein Update, führt der Knopf zur Spielseite, um es zuerst zu installieren. Die Karte sagt, welcher Fall vorliegt. Admins sehen außerdem, wie viele der meldenden Geräte bereit sind (zum Beispiel **3/8 bereit**).
- **Turnier öffnen** erscheint, wenn der Eintrag mit einem [Turnier](#turniere) verknüpft ist.

In der Spieleliste hat ein Spiel, das gerade im Plan steht, einen leuchtenden Rahmen und das Zeichen **Jetzt im Plan**; ein Spiel, das innerhalb von 30 Minuten beginnt, trägt **Gleich im Plan**. Der Tab zeigt **läuft**, solange ein Eintrag läuft.

![Eintrag bearbeiten](../assets/screenshots/de/party-schedule-edit.webp)

Den Plan bauen der Server-Rechner und Admins:

- **Beginn, Ende und Raster** legen die Länge des Plans fest (bis zu 7 Tage, er darf also über Mitternacht gehen) und das Raster: 2 Stunden, 1 Stunde, 30 oder 15 Minuten. Einträge rasten im Raster ein. Ein anderes Raster verschiebt nichts Bestehendes.
- Einen Eintrag **ziehen** verschiebt ihn, auch auf einen anderen Tag; am **unteren Rand ziehen** ändert die Länge; ein Klick auf einen **leeren Platz** oder **Neuer Eintrag** legt einen an. Die Pfeiltasten verschieben einen gewählten Eintrag um einen Rasterschritt, Umschalt und Pfeiltasten ändern die Länge. Ein Eintrag, der genau um Mitternacht endet, lässt sich nicht mit dem Zeiger verlängern, weil der Zeiger seinen Tag verlässt; nutze Umschalt und Pfeiltasten oder den Editor. Einträge dürfen sich überschneiden und stehen dann nebeneinander.
- Ein Klick auf einen Eintrag öffnet den Editor: Art (Spiel, Pause, Essen, Siegerehrung, Sonstiges), Spiel aus der Bibliothek (optional: ohne Spiel ist der Eintrag ein freier Platz, und Starten, Mitspielen, Installationscheck, Bereit-Check und die Hervorhebung in der Spieleliste entfallen), Titel (leer: Name des Spiels; ohne Spiel nötig), Beginn und Ende, Notiz, Farbe und ein verknüpftes Turnier.
- **Um 15 / 30 Min. später** und **Um 15 Min. früher** verschieben alles, was noch nicht begonnen hat, wenn die Party hinterherhängt. Einträge, die schon begonnen haben, behalten ihre Zeit.
- Die **Erinnerung** schickt allen die gewählten Minuten vor dem Beginn eines Eintrags eine Meldung und eine weitere zum Beginn. Mit **Bereit-Check zu Spielbeginn** öffnet der Server zum Beginn eines Spieleintrags zusätzlich eine [Bereitschaftsabfrage](#spielabstimmung-und-bereitschaftsabfrage), sofern nicht schon eine läuft. Jeder Eintrag wird nur einmal angekündigt, auch über Server-Neustarts hinweg; ein Beginn, der verpasst wurde, während der Server aus war, wird nachträglich nicht mehr gemeldet.

Für den Server-Rechner und Admins lädt **Exportieren (.ics)** den Plan als iCalendar-Datei (UTC-Zeiten) für jede Kalender-App herunter; **Drucken** druckt eine Liste nach Tagen. Der Plan liegt in `lan/party-schedule.json` auf dem Server und übersteht Neustarts.

## Firewall-Ports

| Port | Protokoll | Nötig auf | Zweck |
| --- | --- | --- | --- |
| `28384` | UDP | Server | Suche nach LAN-Servern und Kopplung |
| `28385` | TCP | Server und Clients, nur mit `lan_party` (Clients: gehostete Minispiele und der Verbindungstest) | LAN-Party (Lobby, Chat, Abstimmungen, Essen & Getränke, Flyer); Minispiele auf dem Rechner eines Spielers |
| `20209` | UDP | Server und Clients | Ouisync-Datenübertragung (Katalog, Spiele, Weitergabe zwischen Clients) |
| `28386` | UDP | Clients | Antworten auf die Broadcast-Suche nach Servern |

Der Server antwortet genau von der Adresse, die der Client angefragt hat, auch wenn er mehrere Netzwerke hat (Docker-Bridges, VPN, Hyper-V); sonst würde eine Firewall auf dem Client die Antwort verwerfen. Auf Windows-Servern kommt die Antwort von der Adresse, die Windows wählt; dort auf den Clients daher `28386/udp` freigeben. Clients senden ihre Suchanfrage innerhalb einer Sekunde dreimal und protokollieren jede Suche als `lan_discovery_search` (Ziel, Antwortport, gefundene Server); der Server protokolliert `lan_discovery_answered`.

Clients senden die Broadcast-Suche von UDP-Port `28386`. Firewalls werten die Antwort des Servers nicht als Antwort auf einen Broadcast; ein Client mit „deny incoming“ braucht daher diese Regel. Die Suche nach einer bekannten IPv4-Adresse und das Koppeln funktionieren auch ohne sie. Während einer Suche beendet **Suche abbrechen** das Warten, damit du sofort die IPv4-Adresse des Servers eingeben kannst. Ist `28386` belegt, sucht LLNG von einem zufälligen Port, und nur die Suche per IP ist zuverlässig.

Ouisync nutzt `ouisync_listen_port` aus `config/core.json` (oder `LLNG_OUISYNC_LISTEN_PORT`), Standard `20209`. Ist der Port belegt, weicht LLNG auf einen zufälligen Port aus und protokolliert `ouisync_listen_port_unavailable`; der aktive Port steht unter **Sync & Provider → Ouisync** bei den Listener-Adressen dieses Geräts. Mit `0` wählt Ouisync selbst einen Port und behält ihn über Neustarts.

**Automatische Einrichtung:** Das Windows-Setup und das Linux-`install.sh` (bei aktiver ufw oder firewalld) öffnen alle vier Ports. Das Windows-Setup erlaubt außerdem eingehende Verbindungen zur mitgelieferten `ouisync.exe` (Regel `LANLauncherNG Ouisync`), damit Windows beim ersten Start nicht nachfragt. Vorher entfernt es andere eingehende Regeln für diese Datei, auch eine Sperrregel, die nach dem Abbrechen dieser Nachfrage zurückbleibt; die Deinstallation entfernt die Regel. Updates aus der App führen das Setup nicht aus: Bei einer vorhandenen Installation muss das Setup einmal ausgeführt werden, damit die Regel angelegt wird. Zusätzlich prüft LLNG bei jedem Start und unter **Einstellungen → LAN-Modus** die Regeln, die dieses Gerät für seine aktuelle Rolle braucht:

- Fehlen Regeln nachweislich (Windows oder firewalld), erscheint oben ein Hinweis: **Firewall-Regeln einrichten** trägt sie nach einer Bestätigung durch einen Administrator ein (UAC unter Windows, Passwortabfrage per pkexec unter Linux); **Später** blendet den Hinweis aus, bis sich die fehlenden Ports ändern.
- Bei ufw lassen sich die Regeln ohne root nicht auslesen. LLNG zeigt dann, welche Ports es braucht, und bietet denselben Button an, aber keinen Hinweis oben. Eine bereits vorhandene Regel erneut einzutragen schadet nicht.
- Unter Windows liest LLNG die Regeln aus den Registry-Daten der Firewall (ersatzweise per `netsh … show rule`) und legt sie nach der UAC-Abfrage mit einem kleinen LLNG-Helfer an, der `netsh` aufruft, mit denselben Befehlen wie der Installer. PowerShell wird nicht verwendet, weil Virenscanner wie Avast das als verdächtig blockieren können.
- Ist die Firewall ausgeschaltet, zeigt LLNG keinen Hinweis.
- Ohne `pkexec` (zum Beispiel auf einem Server ohne Desktop) die Regeln wie unten von Hand eintragen.

Linux mit ufw:

```bash
# Server
sudo ufw allow 28384/udp
sudo ufw allow 28385/tcp
sudo ufw allow 20209/udp
# Clients
sudo ufw allow 20209/udp
sudo ufw allow 28386/udp
```

Linux mit firewalld: auf dem Server `sudo firewall-cmd --permanent --add-port=28384/udp --add-port=28385/tcp --add-port=20209/udp`, auf Clients `sudo firewall-cmd --permanent --add-port=20209/udp --add-port=28386/udp`, danach jeweils `sudo firewall-cmd --reload`.

Windows (Eingabeaufforderung als Administrator), eine Regel pro Port, zum Beispiel:

```powershell
netsh advfirewall firewall add rule name="LLNG Ouisync" dir=in action=allow protocol=UDP localport=20209
```

Auf dem Server zusätzlich `protocol=UDP localport=28384` und `protocol=TCP localport=28385`, auf Clients `protocol=UDP localport=28386`.

## Schreibrichtung und Peer-Verteilung

Der Server ist die maßgebliche Quelle für geteilte Spielquellen und verteilt Aktualisierungen. Client-Bearbeitungen und -Löschungen werden nicht zurückgesendet. Ein Client mit vollständigem Repository kann es an einen weiteren Client weitergeben, wenn Ouisync diesen Peer erreicht. Das Pairing verteilt die Peer-Adressen automatisch; Ouisyncs Multicast-Erkennung ist eine zusätzliche Möglichkeit und wurde zwischen getrennten physischen LAN-Geräten noch nicht überprüft.

Der Launcher erstellt oder aktiviert ein Ouisync-Spiele-Repository erst, wenn ein Spieler das Spiel anfordert. LLNG wartet auf den Repository-Snapshot, mountet ihn für die Installation und hebt den Mount danach auf. **Heruntergeladene Daten entfernen** löscht das Repository dieses Clients und lässt das installierte Spiel bestehen.

## Netzwerkeinstellungen für Resilio und Ouisync

Unter **Einstellungen → Netzwerk und Dienst → Mehr** gibt es dieselben zwei Aktionen für beide Anbieter; Starten und Stoppen der Dienste sowie die Statusdetails stehen unter **Sync & Provider**.

Die Aktionen **Resilio LAN-Modus** und **Resilio Internet-Modus** wenden Firewall-Regeln für den Resilio-Datenverkehr an oder entfernen sie. Unter Linux kann die Firewallaktion eine Administratorauthentifizierung erfordern. Unter Windows werden Administratorrechte benötigt, um ein öffentliches Netzwerkprofil auf privat umzustellen.

Die Aktionen **Ouisync LAN-Modus** und **Ouisync Internet-Modus** funktionieren genauso für das mitgelieferte Ouisync-Programm (eigener Firewall-Regelsatz, unter Windows `LANLauncherNG Ouisync LAN ...`, unter Linux die Kette `LLNG_OUISYNC_LAN`). Der LAN-Modus schaltet zusätzlich die Peer-Suche im Internet (DHT und Peer-Austausch) für jedes synchronisierte Repository ab, sodass nur das lokale Netz genutzt wird; der Internet-Modus schaltet sie wieder ein und entfernt die Regeln. Später hinzugefügte Repositories starten mit eingeschalteter Suche.

## Fehlerbehebung

- **Provider läuft nicht:** Statussymbol und Statusbereich prüfen. Vor dem Start muss ein Bibliothekspfad gespeichert sein.
- **Resilio ist nicht installiert:** LLNG markiert den optionalen Provider als blockiert und fragt seine Durchsatzmetriken nicht ab. Dadurch erzeugt das fehlende Resilio keine wiederholten Metrikfehler im Log.
- **Resilio meldet einen API-Fehler, obwohl sein Prozess läuft:** LLNG prüft die lokale API mehrmals. Bleibt sie unerreichbar, beendet und startet LLNG den festhängenden Resilio-Prozess neu. Der Hintergrund-Watchdog versucht die Wiederherstellung erneut, frühestens nach 20 Sekunden und solange die Synchronisierung aktiv sein soll. Eine erreichbare API verhindert den Neustart.
- **Server wird nicht gefunden:** Erreichbarkeit der Geräte über IPv4 und den Server-Modus prüfen. Alternativ die IPv4-Adresse des Servers manuell eingeben.
- **Kopplung schlägt fehl:** Prüfen, ob der Code gültig und nicht erneuert wurde und Ouisync auf beiden Geräten läuft.
- **Warum wurde ein Provider (neu) gestartet?** Der Watchdog startet einen Provider nur, wenn sein Prozess beendet ist oder keine Session besteht; langsame oder stockende Downloads lösen nie einen Neustart aus. Der erste Start erscheint als `sync_watchdog_provider_start provider=…` (INFO). Ein späterer Neustart ist eine WARNING `sync_watchdog_provider_restart_triggered provider=… state=… reason=…`; `reason=ouisync_process_exited:-9` bedeutet, dass der Prozess beendet wurde, meist vom Out-of-Memory-Killer.
- **Beenden dauert lange:** Jeder Schritt beim Beenden wird als `app_shutdown_phase phase=… elapsed_ms=… total_ms=…` protokolliert, jeder Provider als `sync_provider_stopped provider=… elapsed_ms=…` und die Ouisync-Schritte als `ouisync_stop_phase phase=lock|session|process elapsed_ms=…`. Die Hintergrund-Watchdogs brechen ihre Wartezeit ab, sobald das Beenden beginnt, und beim Stoppen von Resilio wird eine Resilio-API ohne bekannten Prozess nur einmal angefragt, weil eine abgelehnte localhost-Verbindung unter Windows etwa 2 s dauert.
- **Ouisync läuft, zeigt aber keine Repositories:** Unter Sync & Provider → Ouisync **Ouisync prüfen** und **ng_provider prüfen** ausführen. Prüfen, ob der vertrauenswürdige Bootstrap-Eintrag aktiv und das Repository eingebunden ist. LLNG prüft und repariert die Einbindung des integrierten `ng_provider` jetzt beim Start und während der Watchdog-Läufe. Im Ouisync-Startprotokoll kann zunächst der Standardordner des Benutzers erscheinen, bevor LLNG seinen Repository-Speicher konfiguriert. Das Live-Protokoll und LLNG-Einträge `ng_provider_repository_reconcile_result` / `extra_sync_apply_failed` zeigen, ob der Seed-Token akzeptiert oder das Öffnen abgebrochen wurde. Den lokalen Cache nur zurücksetzen, wenn der angezeigte Pfad stimmt.
- **Katalog aktualisiert sich nicht:** Prüfen, ob der Server `locallansync` teilt und der Client die erste Synchronisierung abgeschlossen hat. Bei ungültigem oder unvollständigem JSON bleibt der vorherige Katalog aktiv.
- **Ein Spiel fehlt:** Prüfen, ob der Ordner geteilt ist, gültige Metadaten enthält und keine doppelte Spiel-ID in einem Katalog verwendet.
- **Ein Spiel bleibt nicht verfügbar:** Auf dem Server prüfen, ob die Freigabe noch besteht. Installierte Kopien bleiben erhalten, nicht verfügbare Ordner werden pausiert.

## Entwicklerschnittstelle

Die Provider-Abstraktion liegt unter `src/core/sync`. LAN-Suche und Kopplung sind in `src/core/sync/lan_discovery.py` implementiert; Veröffentlichung und Import des LAN-Index liegen unter `src/core/catalog`.

Relevante Routen:

- `GET /sync/status`, `GET /sync/speed`, `GET /sync/providers`
- `GET /sync/providers/ouisync/repositories`
- `GET` und `POST /lan/games` für Inventar, Freigaben und Kopplung
- `GET /party/status`, `GET /party/events` (Server-Sent Events) und `POST /party/action` mit `{ "type": "<bereich>.<aktion>", "payload": {} }` für die LAN-Party-Verbindung. Der Code liegt unter `src/core/party`. Auf dem Server handeln diese Routen als Admin-Client; auf einem Client laufen sie über das Relay zu `/party/v1/events` und `/party/v1/actions` des Servers. Eingebaute Aktionen sind `party.ping`, `presence.list`, `identity.set_nickname` und `identity.revoke` (nur Server), dazu `chat.send`, `chat.history`, `chat.delete`, `chat.mute` und `announcement.send` (die letzten drei nur Server), die `chat.message`, `chat.deleted`, `chat.muted` und `announcement.posted` veröffentlichen, sowie `activity.set` (veröffentlicht `activity.updated`; `presence.list` enthält die `activity` jedes Teilnehmers). Abstimmungen nutzen `vote.start|cast|close|cancel|state` und `ready.start|respond|cancel` (Ereignisse `vote.started|updated|closed|cancelled`, `ready.started|updated|finished`). Die Kasse nutzt `tally.*`-Aktionen (Ereignis `tally.changed`). Der Spielplan nutzt `schedule.state|settings|add|update|remove|shift|install_report` (Ereignisse `schedule.changed|reminder|started|install`; außer `state` und `install_report` brauchen alle Admin-Rechte), die lokale Aktion `local.schedule_install` (meldet den Installationsstand dieses Geräts für die geplanten Spiele) und `GET /party/schedule.ics`. Die Essensbestellung nutzt `food.*`-Aktionen (Ereignisse `food.changed`, `food.status`, `food.notice`) sowie binäre Routen: lokal `POST /party/upload/flyers[?replace=<id>]`, am LAN-Listener `/party/v1/upload/flyers` (8 MB, Typprüfung anhand der Dateisignatur) und `GET /party/files/flyers/<id>` (LAN: `/party/v1/files/flyers/<id>`). Die rein lokalen Aktionen `local.share_activity`, `local.join` und `local.ready_respond` (ergänzt den Installationsstatus dieses Geräts) erreichen den Server nie in dieser Form. Funktionen registrieren eigene Aktionen mit `PartyService.register_action`; das Frontend abonniert Ereignisse mit `onPartyEvent(type, handler)`. Minispiele nutzen einen eigenen Kanal, damit ihre häufigen Updates Chat und Bestellungen nie aufhalten: Sie registrieren sich mit `PartyService.register_game_action` (eigenes Anfragelimit, 40 statt 20 pro Sekunde und Gerät), veröffentlichen auf `PartyService.game_bus` (256 Ereignisse), und Clients empfangen sie über `/party/v1/games` und lokal `GET /party/game-events`; nach einer Lücke sendet der Spiele-Stream `games.resync` statt `party.resync`. Seit LLNG-415 laufen die Minispiele auf jeder Strecke über WebSockets, belegen also keine der sechs Verbindungen des Browsers zum Launcher, und alle Aktionen und Ereignisse teilen sich eine Verbindung: Das Fenster spricht mit seinem Launcher über `GET /party/ws` (Anfragen `{id, type, payload}`, Antworten `{reply, result}`, Ereignisse `{event, id, data}`, Fortsetzen mit `?last=<Ereignis-ID>`; darüber laufen auch die übrigen Party-Aktionen des Fensters), und Launcher sprechen mit dem Server oder einem Gerät, das ein Spiel hostet, über `GET /party/v1/games/ws` innerhalb der maskierten LAN-Verbindung (eine für einen anderen Spieler weitergeleitete Aktion trägt dessen Ticket als `token`). Ein Fenster, dessen Socket dreimal hintereinander scheitert, bezieht Spielereignisse wieder über `GET /party/game-events` und sendet Aktionen mit `POST /party/action`; ein Launcher, dessen Gegenstelle den Socket-Pfad nicht kennt (ältere Version), nutzt fünf Minuten lang den Stream und HTTP-Aktionen.
- `POST /platform/resilio-network-mode` mit `{ "mode": "lan" | "internet" }`
- `POST /platform/ouisync-network-mode` mit `{ "mode": "lan" | "internet" }`

Provider-Pfade und Verbindungsdaten lassen sich in `config/core.json` überschreiben. Ein Binary-Pfad, der in den mitgelieferten Ordner der anderen Plattform zeigt (`vendor/bin/linux-x64/` unter Windows, `vendor/bin/windows-amd64/` unter Linux), wird ignoriert und das eigene mitgelieferte Binary der Plattform verwendet; Update-Pakete bedienen beide Plattformen und nennen deshalb keine Binary-Pfade. Ouisync verwendet `ouisync_binary_path`, `ouisync_config_dir`, `ouisync_log_path` und `ouisync_listen_port` (QUIC-Port, Standard `20209`, `0` = zufällig); `lan_mode` wählt den Client- oder Serverbetrieb. Zu Resilio gehören `sync_binary_path`, `sync_config_path`, `sync_api_url`, `sync_api_key` und `sync_license_key_path`. Umgebungsvariablen sind in der Beispielkonfiguration und der Release-Dokumentation aufgeführt.

Unter Windows übergibt LLNG Resilio den absoluten `sync_config_path`. Die Paketkonfiguration liegt unter `config/resilio/config.json`, während Resilio mit dem Installationsordner als Arbeitsverzeichnis startet. Nur `config.json` zu übergeben ließe Resilio daher im falschen Ordner suchen.

Vor dem Resilio-Start löst LLNG `storage_path` und `pid_file` zum Installationsordner auf, legt ihre Elternordner an und schreibt beide absoluten Pfade in die Laufzeitkonfiguration. Damit funktionieren auch Windows-Installationen, bei denen der Installer leere `data/sync`-Ordner nicht übernimmt.

Unter Linux übertragen Installer und erhöhter Verzeichniswechsel-Updater `config/resilio/` samt Inhalt an das LLNG-Benutzerkonto und geben diesem Schreibrechte. Resilio speichert `config.json`, indem es eine temporäre Datei daneben anlegt und das Original atomar ersetzt. Dafür braucht es zusätzlich zum Schreibrecht auf der JSON-Datei auch Schreibrechte auf dem Ordner.

Beim Beenden bricht Ouisync laufende Materialisierungsjobs ab und wartet höchstens zwei Sekunden auf einen aktiven Repository-Mount. Hält ein Mount den Lock weiterhin, überspringt LLNG das geordnete Schließen der Session und beendet die überwachte CLI, damit das Schließen der App unter Windows nicht unbegrenzt auf den Vorgang wartet.
