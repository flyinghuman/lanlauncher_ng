# Referenz zu Sync-Providern

Diese Referenz richtet sich an Administratoren und Entwickler. Eine Anleitung für Spieler steht unter [LANLauncherNG benutzen](lanlauncher-nutzen.md).

## Provider-Modell

![Ansicht Sync & Provider](../assets/screenshots/de/providers.webp)

Der Reiter **LLNG Share** listet jeden Kanal, den das mitgelieferte Programm lädt oder anbietet: Zustand, Fortschritt, Größe, Gegenstellen sowie empfangene und gesendete Datenmenge. Resilio behält im zweiten Reiter seine eigene Weboberfläche. Ein Klick auf eine Zeile zeigt die Gegenstellen dieses Kanals: Rolle (Herausgeber, lokales Netz), Verbindung (direkt oder über Relay), Adresse, Latenz sowie die seit dem Start von LLNG Share von jeder empfangene und an sie gesendete Datenmenge.

![Kanäle von LLNG Share](../assets/screenshots/de/providers-repositories.webp)

Unter Einstellungen → Provider lässt sich ein Provider manuell hinzufügen oder aus einer `bootstrap.json` importieren. Der Import liest das oberste `items`-Array, übernimmt nur Einträge mit `is_game_provider: true`, prüft Pflichtfelder und lehnt doppelte IDs ab, ohne bestehende Provider zu ersetzen. IDs, die nur aus Punkten bestehen (`.`, `..`), werden abgelehnt, da sie auf das Bibliotheksverzeichnis oder dessen übergeordneten Ordner zeigen würden. Der Import ist atomar: Schlägt das Anwenden eines importierten Providers auf die Sync-Engine fehl, trennt LLNG alle Einträge dieses Imports und entfernt sie wieder, sodass dieselbe Datei nach Behebung der Ursache erneut importiert werden kann.

Die Statusübersicht listet die Prozess-IDs von Resilio und LLNG Share getrennt unter der Karte des gesamten Sync-Dienstes.

Resilio ist optional; seine Binärdatei wird nicht mit LLNG ausgeliefert. Fehlt die konfigurierte Datei, meldet Resilio den Zustand „blockiert/nicht verfügbar“ und der automatische Watchdog unternimmt keine weiteren Startversuche. Wird die Binärdatei später bereitgestellt, kann Resilio über die Provider-Steuerung oder beim nächsten Launcher-Start gestartet werden. Solange kein eigener Resilio-Prozess von LLNG läuft, sieht LLNG höchstens alle zehn Sekunden nach dem lokalen Resilio-API-Port und sendet dazwischen keine API-Anfrage: Windows lässt jeden Versuch an einem geschlossenen lokalen Port in den Timeout laufen; dadurch waren die Status-, Geschwindigkeits- und Log-Abfragen des Fensters langsam und verzögerten alles andere, was das Fenster sendet, etwa die Tastenmeldungen eines Minispiels. Eine außerhalb von LLNG gestartete Instanz wird deshalb erst nach bis zu zehn Sekunden bemerkt. Ohne die Programmdatei zeigt die Kopfzeile auch kein Resilio-Widget.

## Stoppen

Ein gestoppter Provider bleibt gestoppt, auch nach einem Neustart von LLNG, bis du ihn wieder startest. Weder der Watchdog noch ein Download startet ihn von selbst.

**Einstellungen → Bibliothek → Alle Spiele vom Sync entfernen** beendet das Laden und Anbieten aller Spiele. Heruntergeladene und installierte Dateien bleiben erhalten. **Spiele erneut zu Sync hinzufügen** holt die Spiele mit lokalen Daten zurück. Damit seine Spiele entfernt werden, muss Resilio laufen.

## LLNG Share

LLNG Share (`llng-share`, für Windows und Linux mitgeliefert, siehe [ADR-0007](../shared/adr/ADR-0007.md)) ist der Standard-Provider. Er hat Ouisync ersetzt.

- **Token.** Ein Kanal wird durch `llng1:` und 128 Hex-Zeichen benannt: öffentlicher Schlüssel des Kanals und Knoten-ID des Herausgebers. Der Token erlaubt nur das Lesen.
- **Kanal.** Ein veröffentlichter Ordner. Der Herausgeber signiert einen Kopf mit Revisionsnummer und Prüfsumme der Dateiliste. Dateien sind in Stücke zu 4 MiB geteilt, jedes wird gegen seine Prüfsumme geprüft. Ein Client nimmt nur höhere Revisionen und lädt nur geänderte Stücke.
- **Ablage.** Die Dateien liegen nur einmal auf der Platte, in `<library>/<spiel_id>/.iroh`. Die Installation entpackt von dort das Archiv nach `local/` und kopiert Metadaten, Medien, Startdateien und die signierten `editable_files` daneben. Es braucht weder Mount noch Treiber. **Heruntergeladene Daten entfernen** löscht die Kanaldateien und behält das installierte Spiel.
- **Quellen.** Clients fragen den Herausgeber, Rechner im lokalen Netz (Multicast-DNS) und früher bekannte Rechner und laden von mehreren gleichzeitig. Jeder vollständige Client versorgt die anderen. Versteckte Dateien werden nie veröffentlicht.
- **Sich finden.** Das lokale Netz wird über jede verbundene Netzwerkkarte durchsucht, nicht nur über die der Standardroute. Ein mit einem LAN-Server gekoppelter Client erfährt außerdem aus dessen Katalog, wo die Herausgeber der Kanäle des Servers erreichbar sind. So startet ein Download auch dort, wo der Client den Herausgeber selbst nicht findet.
- **Netzwerk.** Standardmäßig nutzt LLNG Share die öffentlichen Such- und Relay-Server von iroh, um den Herausgeber ohne Portfreigabe zu erreichen. Es lauscht auf UDP `4433` (`share_listen_port`); ist der Port belegt, nimmt es einen freien. **LLNG Share nur LAN** beschränkt es auf das lokale Netz.
- **Prozess.** LLNG startet es als Kindprozess und spricht mit ihm über Standardein- und -ausgabe; es gibt keine Weboberfläche und keinen API-Port. Es endet zusammen mit LLNG. Schlüssel und Abonnements liegen in `data/share`, das Protokoll in `data/logs/llng-share.log`.
- **Pause.** Die Verteilung lässt sich je Spiel und auf Wunsch während eines laufenden Spiels anhalten.

Der eingebaute Eintrag `ng_provider` ist ein Kanal unter `<library>/ng_provider`. Er liefert den signierten Spieleindex, Bilder, Videos und LLNG-Updates. Ein Spiel aus dem Index wird mit dem Token geladen, den der signierte Index dafür nennt; Kopplung oder Freigabe sind nicht nötig.

### Umstieg von Ouisync

Die erste Version mit LLNG Share kommt noch über Ouisync. Sobald LLNG Share `ng_provider` vollständig geliefert hat, löscht LLNG die alten Daten (Ordner `.ouisync` und `ouisyncmount`, `data/ouisync`, Ouisync-Protokolle); installierte Spiele bleiben. Unter Windows fragt der erste Start der neuen Version einmal nach Administratorrechten, noch bevor LLNG Share startet: Dabei werden die Firewall-Regeln für Programm und Ports angelegt und der von LLNG installierte Treiber Dokany 2.3.0 deinstalliert. Andere Programme, die diesen Treiber nutzen, verlieren ihn ebenfalls. Eine abgelehnte Rückfrage wird bei den nächsten zwei Starts wiederholt. Ein Rechner, auf dem Ouisync im LAN-Modus lief, startet LLNG Share im LAN-Modus (nur Windows; unter Linux den Knopf erneut drücken). Mit einem LAN-Server gekoppelte Clients müssen erneut koppeln. Eingetragene Ouisync-Speicherpfade dienen nur noch dem Aufräumen, eigene Provider vom Typ Ouisync werden als nicht mehr unterstützt gemeldet.

Resilio bleibt für vorhandene Katalogeinträge verfügbar, die es ausdrücklich wählen. LLNG Share ist der Standard für den öffentlichen OpenSourceGameIndex und den privaten LAN-Ablauf. LLNG übernimmt LAN-Suche, Kopplung und Auswahl der Freigaben; der LAN-Ablauf braucht keine Internetverbindung.

Der **Launcher-Modus** steuert den privaten LAN-Ablauf:

- **Client** empfängt den geteilten LAN-Katalog und lädt Spieleordner erst auf Anfrage.
- **Server** bietet die Client-Funktionen und kann zusätzlich ausgewählte Bibliotheksordner und Servereinstellungen veröffentlichen.

LLNG Share wird mit LLNG ausgeliefert. Resilio-Binärdateien und Lizenzmaterial stellt man lokal bereit; sie sind nicht im Quell-Repository enthalten.

Die installierte Datei `config/bootstrap.json` trägt den integrierten Eintrag `ng_provider` ein. Installer können zusätzlich eine optionale Installer-Datei `bootstrap.json` enthalten, die separat als `config/optional-bootstrap.json` gespeichert wird; LLNG liest Einträge aus beiden Dateien. Die Build-Skripte kopieren nichts aus dem lokalen Ordner `ng_provider/`. Für Legacy-Einträge in einer bestimmten Distribution legst du selbst eine `bootstrap.json` neben das Setup (oder neben `install.sh`). Ein zuvor optional eingetragener Seed, der in keiner Bootstrap-Datei mehr vorkommt, wird beim Start entfernt; manuell hinzugefügte Einträge bleiben erhalten.

## LAN-Server einrichten

Server und Clients benötigen eine eigene LLNG-Installation, ein erreichbares gemeinsames Netzwerk und eine konfigurierte Bibliothek. Die angebotenen Spieldateien sollten auf dem Server vorhanden sein. Vor dem Einrichten von Freigaben **Server** als Modus speichern.

In den Einstellungen nur die Spieleordner teilen, die für die Veranstaltung vorgesehen sind. Ordner, die bereits einem Verteilungs-Provider gehören, werden herausgefiltert, darunter OpenSourceGameIndex, Resilio, LLNG Share und andere nicht-lokale Provider. Ein lokaler Katalogeintrag kann geteilt werden, wenn der Ordner `<library>/<spiel_id>` vorhanden ist. Aus dem OpenSourceGameIndex entfernte Spiele bleiben ausgeschlossen, solange ihre Installation noch vorhanden ist. Jeder teilbare Ordner benötigt in `metadata.json` eine eindeutige Spiel-ID und einen Titel. Der Server-Editor kann diese Datei anlegen und bearbeiten. Titelbilder müssen auf lokale Dateien innerhalb des Katalogs verweisen. LLNG prüft IDs gegen die lokale Datenbank, den LAN-Index und verfügbare offizielle Provider-Datenbanken.

LLNG schreibt den Katalog in der Struktur des Open Source Game Index nach `<library>/locallansync/.iroh/index.json` und veröffentlicht diesen Ordner als Kanal. Jedes geteilte Spiel wird als eigener Kanal veröffentlicht: die heruntergeladenen Originale in `<spiel_id>/.iroh`, falls vorhanden, sonst der Spieleordner ohne `local/` und versteckte Dateien. Ein Client lädt den Katalog nach der Kopplung und jedes Spiel erst auf Anforderung. Eine entfernte Freigabe verschwindet aus dem Katalog und wird nicht mehr angeboten.

Spielverfügbarkeit und Event-Links liegen in `<library>/locallansync/settings.json`. Die Datei wird atomar geschrieben, damit keine teilweise geschriebene JSON-Datei veröffentlicht wird. Bei ungültigen oder unvollständigen Updates behalten Clients den letzten gültigen Stand. Bis ein gültiger LLNG-Serverstand eintrifft, bleibt `launcher.ini` der Fallback. Deaktivierte Spiele werden auf Clients ausgeblendet, sofern sie dort nicht bereits installiert sind.

## Clients koppeln

Der Server meldet sich im lokalen IPv4-Netz über UDP-Port `28384`. Die Suche kann als Broadcast oder an eine bekannte IPv4-Adresse gehen. Die Suche erkennt nur einen Server; sie meldet kein Gerät an. Die Kopplung prüft einen vierstelligen Code und liefert den Token des LAN-Katalogs sowie Knoten-ID und Port von LLNG Share des Servers, abgesichert durch einen HMAC über die Antwort, beide Geräteidentitäten und die Anfrage-Nonce. Der Client speichert dies lokal und lädt damit `locallansync`.

Diese Kopplung gilt ausschließlich für private LAN-Server-Sitzungen mit eigenen Spielen. Sie wird nicht für die weltweite Verteilung über den OpenSourceGameIndex verwendet. Wer einen Kanal-Token kennt, kann den Kanal lesen; LAN-Tokens daher wie die Inhalte der Veranstaltung behandeln.

Die Kopplung selbst ist ein einzelner UDP-Austausch des Codes. Danach synchronisiert der Katalog im Hintergrund. Der Client protokolliert `lan_pair_start`, `lan_pair_ok` oder `lan_pair_no_reply`, der Server `lan_pair_request`.

Der Code kann für mehrere Clients verwendet werden, bleibt über Launcher-Neustarts hinweg erhalten und läuft nach drei Tagen ab. Erneuern macht den bisherigen Code sofort ungültig. Fünf unterschiedliche falsche Nachweise sperren die Kopplung vorübergehend für eine Minute. Ein kurzer Zahlencode eignet sich für eine vertrauenswürdige LAN-Veranstaltung, schützt aber nicht vor Mitschneiden und Ausprobieren des Codes im LAN. Die LLNG-Steuerungs-API bleibt auf Loopback beschränkt und wird nicht für Serversuche oder Fernverwaltung geöffnet.

## LAN-Party-Verbindung

![LAN-Party-Leiste mit Lobby, Spielabstimmung und Chat](../assets/screenshots/de/party-dock.webp)

Die LAN-Party-Verbindung ist die Grundlage für die geplanten Party-Funktionen, etwa Chat, Essensbestellung und die gemeinsame Dateiablage (siehe [ADR-0004](../shared/adr/ADR-0004.md)). Sie ist standardmäßig ausgeschaltet. Zum Einschalten `"lan_party": true` in `config/feature-flags.json` eintragen oder die Umgebungsvariable `LLNG_FF_LAN_PARTY=1` setzen. Das gilt für den Server und für jeden Client.

- **Server:** Im Server-Modus lauscht LLNG auf TCP-Port `28385` auf allen IPv4-Schnittstellen. Erlaube eingehendes TCP `28385` in der Firewall des Server-Rechners; siehe [Firewall-Ports](#firewall-ports). Clients brauchen für die Party-Verbindung keine eingehende Regel; nur ein Client, der Minispiele hostet, lauscht auf diesem Port (siehe [Spiele auf den Rechnern der Spieler](#spiele-auf-den-rechnern-der-spieler)).
- **Koppeln:** Solange der Listener läuft, enthält jede Kopplungsantwort zusätzlich einen Zugangstoken für diesen Client. Clients, die vor dem Einschalten gekoppelt wurden, müssen sich einmal neu koppeln. Der Server speichert nur SHA-256-Hashes der Tokens in `lan/party-clients.json`. Die drei neuesten Tokens eines Clients bleiben gültig, weil eine UDP-Wiederholung eine ältere Antwort zustellen kann. Der Client speichert seinen Token in `lan/party-access.json`.
- **Nickname:** Der Party-Nickname eines Clients ist sein Launcher-Nickname. Nicknames haben 1 bis 32 sichtbare Zeichen und sind ohne Beachtung der Groß- und Kleinschreibung eindeutig. Der Nickname des Servers ist reserviert. Ist ein Nickname vergeben, zeigt die Statuszeile das an, und der Client bleibt unter einem Standardnamen wie `Player-ABCD` verbunden. Eine Änderung gilt sofort beim Server und für neue Spiele; lehnt der Server den Namen ab, erscheint eine Meldung.
- **Status:** **Einstellungen → LAN-Modus** zeigt den Verbindungszustand: Server läuft mit Anzahl der Teilnehmer online, verbunden als Nickname, Verbindung wird aufgebaut, nicht gekoppelt oder Zugang entzogen.
- **Neu verbinden:** Clients verbinden sich selbst neu, zuerst nach 1 s, dann mit sich verdoppelnder Wartezeit bis 30 s. Verpasste Ereignisse aus den letzten 1.000 bekommen sie nachgeliefert. Nach einem Server-Neustart oder einem längeren Ausfall erhalten sie stattdessen ein `party.resync`-Ereignis und laden den aktuellen Stand neu.
- **Grenzen:** Anfragen dürfen höchstens 16 KiB groß sein, mit etwa 20 Aktionen pro Sekunde und Client (kurzzeitig bis 40). Der Server erlaubt bis zu 128 offene Ereignis-Streams und sendet alle 15 s ein Lebenszeichen.

### LAN-Party-Admin

Mit einem globalen Admin-Passwort kann ein Client beim Betreiben der LAN-Party helfen. Es gibt kein Standardpasswort: Solange der Server unter **Einstellungen → LAN-Modus → LAN-Party** keines setzt (6 bis 64 Zeichen), hat nur der Server-Rechner diese Rechte.

Ein Client gibt das Passwort unter **Einstellungen → LAN-Server → LAN-Party-Admin** ein. Das Gerät behält die Rechte, auch über Neustarts hinweg, bis man sich dort abmeldet, der Server das Passwort ändert oder entfernt oder der Server das Gerät sperrt. In der Lobby sind diese Teilnehmer mit **Admin** markiert.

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

Admins finden die Grenzen der Dateiablage und die Geräteliste unter **Einstellungen → LAN-Server → LAN-Party-Admin**; der Server-Rechner hat die Geräteliste an derselben Stelle. Ein gesperrtes Gerät wird sofort von der gesamten LAN-Party getrennt und verliert seine Admin-Rechte. Erneutes Koppeln hebt die Sperre nicht auf; **Entsperren** stellt den Zugang innerhalb einer Minute ohne Koppeln wieder her. Die Sperre betrifft nur die LAN-Party, nicht die Spielsynchronisation, auf die das Gerät bereits Zugriff hat.

Nur der Server-Rechner kann die Passwörter ändern und den Ordner der Dateiablage festlegen. Admins können weder den Server noch sich gegenseitig stummschalten oder sperren. Nach 5 Fehlversuchen ist ein Gerät 5 Minuten gesperrt; nach 30 Fehlversuchen aller Geräte zusammen ist die Admin-Anmeldung für alle 5 Minuten gesperrt. Der Server speichert nur einen gesalzenen Hash, das Passwort geht aber wie die übrige Party-Verbindung unverschlüsselt über das LAN; verwende daher kein wichtiges Passwort.

Solange die Party-Verbindung aktiv ist, erscheint unten rechts auf jedem Tab das Panel **LAN-Party**. Ein Klick auf die Titelleiste klappt es auf oder zu; LLNG merkt sich die Wahl. Eingeklappt zeigt die Leiste, wie viele Teilnehmer online sind und wie viele Chat-Nachrichten ungelesen sind.

- **Lobby:** zeigt alle, die gerade online sind. Der Server ist mit **Server** markiert, dein eigener Eintrag ist umrandet.
- **Chat:** Enter sendet, Umschalt+Enter beginnt eine neue Zeile. Nachrichten haben bis zu 500 Zeichen und 10 Zeilen. Jeder Teilnehmer kann etwa eine Nachricht pro Sekunde senden, kurzzeitig bis zu fünf. Der Server behält die letzten 200 Nachrichten in `lan/party-chat.json`; sie überstehen einen Neustart und erscheinen auch bei später Hinzugekommenen.
- **Durchsagen:** Auf dem Server hat das Panel ein zusätzliches Formular. Eine Durchsage (bis 300 Zeichen, **Info** oder **Wichtig**) erscheint als Popup in jedem verbundenen Launcher, egal welcher Tab offen ist. Die letzten 20 Durchsagen bleiben gespeichert.
- **Moderation (nur Server):** **×** neben einer Nachricht löscht sie für alle. **Stumm** in der Lobby hindert einen Teilnehmer am Schreiben, bis **Stumm aufheben** geklickt wird; das übersteht auch einen Server-Neustart.

### Wer spielt was

Alle fünf Sekunden prüft LLNG, ob ein Prozess aus einem Spieleordner der Bibliothek läuft: unter Linux anhand der Programmdatei, des Arbeitsverzeichnisses und von Wine-Pfaden (`Z:\...`), unter Windows anhand der Programmdatei. Sync-Daten in `.iroh` zählen nicht. Laufen mehrere Spiele, gewinnt das zuletzt von LLNG gestartete. Die Lobby zeigt dann neben dem Teilnehmer „spielt OpenTTD seit 20:31“; der Eintrag verschwindet, wenn das Spiel endet oder der Teilnehmer offline geht.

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
  - die Essensbestellung zurücksetzen (Bestellungen, Hinweis, Gebühr, Status), optional samt Flyern; die Strichliste bleibt unberührt;
  - auch bei geschlossener Bestellannahme Einträge nachtragen, für jede Person: Im Feld **Name** einen Launcher-Benutzer oder eine von Hand angelegte Person wählen oder einen neuen Namen eintippen. Der Eintrag erscheint bei dieser Person.
- Bestellungen, Flyer und der Passwort-Hash liegen auf dem Server in `lan/party-food.json` und `lan/party-food-flyers/`. Preise werden in Euro angezeigt.

### Getränke und Kasse

Der Abschnitt **Getränke & Kasse** im selben Tab funktioniert wie eine Strichliste an der Theke. Food-Admins verwalten ihn ebenfalls.

- **Striche machen:** Namen eingeben (mit dem Launcher-Nicknamen vorausgefüllt, änderbar, um für jemand anderen einzutragen) und einen Artikel anklicken; das bucht ein Stück zum aktuellen Preis. Eigene Striche lassen sich 10 Minuten lang zurücknehmen. Darunter stehen die eigenen Konten mit verbraucht, bezahlt und offen sowie die letzten eigenen Striche. Spieler sehen nur ihre eigenen Striche und die Zahlungen zu diesen Namen.
- **Food-Admins können:** Artikel mit Preis anlegen, umbenennen, Preise ändern (bereits gebuchte Striche behalten ihren Preis), Artikel deaktivieren oder löschen; alle Konten sehen; für jede Person mehrere Stück eines Artikels auf einmal buchen (**Anzahl**, bis 100); Zahlungen pro Name buchen (negative Beträge erfassen Erstattungen oder Korrekturen) und löschen; jeden Strich löschen; alles als CSV exportieren; die Kasse zurücksetzen: **Striche** und **Zahlungen** gemeinsam oder jeweils für sich, optional samt Artikeln.
- **CSV-Export:** eine Zeile pro Strich und pro Zahlung, danach der Saldo pro Name. Deutsche Launcher schreiben `;` als Trennzeichen und Dezimalkommas, damit Tabellenprogramme die Datei direkt öffnen. Zellen, die eine Tabellenformel beginnen würden, bekommen ein vorangestelltes `'`.
- **Kasse für andere:** Food-Admins wählen im Feld **Strich für** einen Launcher-Benutzer oder eine von Hand angelegte Person (oder tippen einen neuen Namen) und klicken den Artikel an; der Strich erscheint bei dieser Person. Personen ohne Launcher lassen sich anlegen, umbenennen (ihre Striche und Zahlungen wandern mit) und löschen (Gebuchtes bleibt).
- **Korrigieren:** Food-Admins bearbeiten Striche (Name, Artikel, Anzahl, Einzelpreis) und Zahlungen (Name, Betrag, Notiz) oder löschen sie. **Alle anzeigen** oder die Namenssuche zeigt auch ältere Striche.
- Die Daten liegen auf dem Server in `lan/party-tally.json`.

### LAN Ausgaben und LAN-Gebühr

![Liste der LAN Ausgaben mit der Gebühr pro Person](../assets/screenshots/de/party-expenses.webp)

Unter der Kasse steht, was die LAN kostet. Alle sehen Ausgaben und Summen; nur Food-Admins ändern sie.

- **Ausgaben:** Bezeichnung, Betrag (negativ für Gutschriften) und Notiz, zum Beispiel Raummiete oder Strom; anlegen, bearbeiten, löschen. Die Summenzeile zeigt die Gesamtkosten, die bereits auf die Strichliste gesetzten LAN-Gebühren und die Differenz.
- **Gebühr pro Person:** Teilnehmerzahl (geplant oder anwesend) eintragen; LLNG teilt die Gesamtkosten dadurch und rundet auf den nächsten Cent auf. **Anteil übernehmen** setzt den Wert ins Preisfeld, wo er sich noch ändern lässt; **Gebühr speichern** übernimmt ihn.
- Sobald eine Gebühr gespeichert ist, steht **LAN Raummiete & Co** als erster Artikel auf der Strichliste. Er lässt sich mehrfach pro Person buchen, etwa wenn jemand für andere mitbezahlt. Eine spätere Preisänderung lässt vorhandene Striche unverändert.
- **Kasse zurücksetzen** behält Ausgaben, Personen und Gebühr, außer das zugehörige Häkchen ist gesetzt. Der CSV-Export enthält die Ausgaben.

**Sicherheit:** Das Food-Admin-Passwort läuft wie der gesamte Party-Verkehr als einfaches HTTP durchs LAN. Ändere das Standardpasswort vor der Veranstaltung, wenn Teilnehmer nicht Food-Admin werden sollen.

**Sicherheit:** Die Kopplungsantwort läuft wie der Token des LAN-Katalogs unverschlüsselt über UDP. Der Party-Verkehr ist einfaches HTTP ohne Verschlüsselung. Zwischen Launchern wird er maskiert, damit Virenscanner und Proxys, die HTTP untersuchen, ihn nicht erkennen und in Ruhe lassen (sie halten sonst gern Ereignisströme zurück oder antworten aus einem Cache); die Maskierung ist keine Verschlüsselung und verbirgt nichts vor jemandem, der gezielt mitliest. Wer den LAN-Verkehr mitlesen kann oder den Kopplungscode kennt, kann teilnehmen. Nutze das nur in einem vertrauenswürdigen Veranstaltungsnetz. Der Server kann einem Client mit der Aktion `identity.revoke` den Zugang entziehen; dessen offener Stream endet beim nächsten Ereignis oder Lebenszeichen.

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

Im Tab **Turniere** laufen Wettbewerbe. Der Server-Rechner und [Admins](#lan-party-admin) legen ein Turnier an: Name, optional ein Spiel (ein [Minispiel](#minispiele) aus der Liste oder **Freitext**), Spieler je Team und einer von drei Modi: K.-o.-System, Doppel-K.-o. (mit zweitem Finale, falls der Spieler aus der Verliererrunde das erste gewinnt) oder Jeder gegen jeden (3 Punkte je Sieg, 1 je Unentschieden, danach die Punktedifferenz).

1. **Anmeldung:** Alle machen mit einem Klick mit, bei Teams durch Eintippen eines neuen oder vorhandenen Teamnamens. Admins tragen außerdem Gäste ohne Launcher ein, allein oder in ein Team, und entfernen Teilnehmer.
2. **Auslosen und starten:** Die Reihenfolge wird zufällig gelost, Freilose werden automatisch vergeben. Nötig sind mindestens 2 Teilnehmer (Doppel-K.-o.: 3), möglich höchstens 32 (Jeder gegen jeden: 16).
3. **Ergebnisse:** Nur Admins tragen sie ein. Am Tab sehen Teilnehmer, wie viele ihrer Spiele anstehen.
4. **Korrekturen:** Admins bearbeiten oder löschen ein Ergebnis jederzeit, auch nach Turnierende. Kommt dadurch jemand anderes weiter und bauen spätere Ergebnisse auf der Begegnung auf, werden diese nach einer Rückfrage gelöscht.
5. **Turnier ändern:** **Turnier bearbeiten** ändert Name und Spiel jederzeit, Modus und Teamgröße nur während der Anmeldung. **Anmeldung wieder öffnen** führt dorthin zurück und löscht Auslosung und alle Ergebnisse.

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

Im Tab **Jukebox** wünschen sich alle Lieder (**Lieder suchen** findet Audiodateien nach Name, ohne Rücksicht auf Groß-/Kleinschreibung und Akzente, jedes Wort muss passen; pro Treffer gibt es einen Knopf zum Wünschen, Enter wünscht den besten Treffer), und stimmen ab. Gewünscht werden können nur Lieder, die als Audiodatei in der Dateiablage liegen (`mp3`, `ogg`, `opus`, `m4a`, `aac`, `flac`, `wav`). Das Lied mit den meisten Stimmen kommt als Nächstes; ein zweiter Klick nimmt die Stimme zurück. Jeder kann 5 offene Wünsche haben.

Die Musik kommt aus einem gewählten Gerät: Am Rechner mit den Lautsprechern, dem Server-Rechner oder irgendeinem Client, **Hier abspielen** drücken. Dessen Launcher-Fenster holt die Dateien vom Server und spielt sie ab (Streaming-Modus) und muss offen bleiben. Ein Admin kann die Musik mit **Abspielen auf** an jedes Online-Gerät schicken; verlässt das spielende Gerät die Party, kann jedes andere übernehmen. Ein Headless-Server (siehe [LLNG Headless](headless.md)) hat keine Lautsprecher, dort spielt ein Client. Admins (auch vom eigenen Rechner aus) überspringen, pausieren und regeln die Lautstärke. Ein Wunsch ohne Datei wird nur angezeigt; ihn selbst abspielen und **Nächstes Lied** drücken. Die Warteschlange wird beim Neustart des Servers geleert.

**Endlos-Zufallsmodus:** Admins und der Server-Rechner können ihn in der Jukebox einschalten. Ist kein Lied gewünscht und spielt ein Gerät, kommen zufällige Audiodateien aus der Dateiablage, ohne sich bald zu wiederholen. Ein gewünschtes Lied folgt nach dem laufenden. Nach einem Neustart des Servers ist der Modus wieder aus.

### Minispiele

![Minispiel Rowstorm vor einer Runde](../assets/screenshots/de/party-minigames.webp)

Im Tab **Minispiele** liegen die eingebauten Mehrspielerspiele. Solange jemand spielt, zeigt die Teilnehmerliste das an („spielt Rowstorm seit …“), außer der Spieler hat das Teilen seiner Spiele abgeschaltet. Jedes Spiel zeigt seine Spielfläche, sobald du es öffnest: vor einer Runde die leere Arena, das Feld oder den Gebirgskamm, in der Lobby das, was der Host eingestellt hat. Auf großen Bildschirmen zeichnen die Spiele höchstens etwa in 1080p und skalieren das Bild hoch; während einer Runde ruht der animierte Hintergrund.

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
- **Gehen:** Schließt du LLNG oder gehst offline, enden deine Spiele wie ein Spiel, das alle verlassen haben. Spieler, die offline gehen, meldet der Server deinem Rechner; die Spiele geben ihre Plätze wie gewohnt an Bots. Turniereinträge und der Hinweis „spielt gerade“ in der Lobby laufen wie bisher über den Server. Eröffnest du ein neues Spiel, endet auch ein noch laufendes eigenes.

#### Pause, Stopp, Zurücksetzen und Ton

![Pausierter Glowtrail-Lauf mit der Steuerleiste für Pause, Stopp, Zurücksetzen und Ton](../assets/screenshots/de/party-minigame-paused.webp)

Jedes Spiel hat über dem Spielfeld dieselbe Steuerleiste:

- **Pause** / **Weiter** (Taste **P**) hält das Spiel für alle an. Jeder Mitspieler der Runde darf pausieren; die Statuszeile zeigt, wer es war. Nach dem Fortsetzen wartet das Spiel noch 1,5 Sekunden, damit niemand überrascht wird. Countdowns und die Aufschlagzeit laufen dort weiter, wo sie standen. Aus einer pausierten Rowstorm-Runde fällt niemand heraus: Wessen Verbindung in der Pause abreißt, bekommt die üblichen zehn Sekunden erst, wenn die Runde wieder läuft.
- **Stopp** beendet das laufende Spiel für alle. Ein gestopptes Spiel hat keinen Sieger, zählt keinen Sieg und kann nicht ins Turnier eingetragen werden; an den Kartentischen wird das Spiel nicht gewertet, das nächste kann direkt folgen.
- **Zurücksetzen** beginnt das Spiel mit denselben Spielern von vorn: neuer Durchgang oder neues Match, leere Felder oder ein neues erstes Spiel, und Siegzähler oder Punkteliste beginnen bei null.
- **Vollbild** (neben den Reitern) lässt das Minispiel mit allen Bedienelementen das Fenster füllen; **Vollbild verlassen** oder **Esc** bringt den Launcher zurück.
- Im Kindermodus klingen die Geräusche sanfter.
- **Ton an** / **Ton aus** (Taste **M**) schaltet die Spielgeräusche aller Minispiele in diesem Fenster. Die Einstellung bleibt gespeichert. Die Geräusche sind kurze erzeugte Töne und erklingen nur für das Spiel, das gerade zu sehen ist.

![Bollwerk im Vollbild](../assets/screenshots/de/party-minigame-fullscreen.webp)

Stopp und Zurücksetzen fragen vorher nach. Stoppen und zurücksetzen darf nur, wer die Runde eröffnet hat, ein Party-Manager oder der Server. Beim Üben in Rowstorm wirken Pause, Stopp und Zurücksetzen nur im eigenen Fenster und fragen nicht nach.

**Aufgeben.** Während ein Spiel läuft, nimmt dich **Aufgeben** (nach einer Rückfrage) heraus; das Spiel geht ohne dich weiter. Wo dein Platz wichtig ist, übernimmt ihn ein Bot.

**Die nächste Runde.** Nach einer Runde bleibt das Ergebnis stehen und das Spiel ist eine offene Lobby: Spieler können gehen, neue können dazukommen, und der Gastgeber startet die nächste Runde mit **Nochmal spielen**, **Revanche** oder **Starten**. Wer die Verbindung verloren hat und nicht zurück ist, gibt dann seinen Platz ab. Geht der Gastgeber, übernimmt ein anderer Spieler. Ein Duell lässt sich auch nach Änderungen in der Lobby noch ins Turnier eintragen. Ändern sich am Kartentisch nach einem Spiel die Plätze, kehrt der Tisch in seine Lobby zurück; die Punkte bleiben.

**Hängende Spiele beenden.** Party-Manager sehen in der Spieleliste neben jedem Spiel **Beenden**. Damit verschwindet das Spiel für alle, auch wenn seine Spieler nicht mehr da sind; nichts davon zählt.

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

Wer während einer Runde dazukommt und **Mitspielen** wählt, sieht zu und ist ab der nächsten Runde dabei. Nach dem Ende startet **Revanche** (Eröffner, Party-Manager oder Server) sofort eine neue Runde mit den bisherigen und den wartenden Spielern; wer ausgestiegen ist, bleibt draußen.

Ein kurzer Verbindungsabbruch wird verziehen; nach 10 Sekunden ist der Spieler raus. Bei einem Duell kann ein Admin **Ins Turnier übernehmen** drücken: Das Ergebnis geht in die wartende Begegnung der beiden in einem Einzel-[Turnier](#turniere), dessen Spiel `Rowstorm` heißt. Endet eine Runde, erscheint über den Feldern die **Rangliste** mit Platz, Spieler, Punkten und Reihen. Die Statuszeile zeigt, mit welcher Verzögerung die Gegner deine Züge sehen.

#### Glowtrail

![Glowtrail-Lauf mit Bots in der Verfolgerkamera](../assets/screenshots/de/party-glowtrail.webp)

![Glowtrail-Lauf in der Draufsicht](../assets/screenshots/de/party-glowtrail-top.webp)

Lichtrenner in 3D für 2 bis 8 Fahrer. Jedes Bike zieht eine Lichtwand hinter sich her; wer in die Arenawand, in eine Spur oder frontal in ein anderes Bike fährt, scheidet aus, und wer zuletzt noch fährt, gewinnt den Lauf. Bikes, die im selben Takt crashen, teilen sich den Platz. Die Wand ist 120 Felder lang (etwa zehn Sekunden Fahrt): ihr altes Ende löst sich hinter dem Bike auf und ist kein Hindernis mehr, und die Wand eines gecrashten Bikes zerfällt schnell. Die Verfolgerkamera schwenkt nach einer Kurve weich mit, statt sofort umzuspringen.

Einer eröffnet eine Runde, andere machen mit, und wer eröffnet hat (oder ein Admin), kann freie Plätze mit **Bots** auffüllen und starten. Nach drei Sekunden Countdown bewegt der Server jedes Bike pro Takt (12 pro Sekunde) um ein Feld und schickt die Bewegungen an alle; der Launcher zeichnet sie nur, sodass niemand mit gefälschten Positionen schummeln kann. Die Arena wächst mit der Zahl der Fahrer. **Revanche** startet den nächsten Lauf mit denselben Fahrern und behält die Siege. Wer die Runde eröffnet hat, kann sie verlassen und den Bots zuschauen.

Goldene **Futterboxen** liegen in der Arena herum. Wer mit seinem Bike darüberfährt, behält die eigene Lichtwand bis zum Ende der Runde 24 Felder länger (höchstens das Dreifache der normalen Länge). Gefressene Boxen werden nach einigen Sekunden ersetzt, es liegen also immer welche herum; Bots steuern sie an.

| Taste | Wirkung |
|---|---|
| ← → oder A / D | links / rechts abbiegen (aus Sicht des Bikes) |
| Leertaste, ↑ oder W | Turbo: 1,5 Sekunden lang zwei Felder pro Takt, danach 6 Sekunden Aufladen |
| V | Kamera: Verfolger, Übersicht oder Draufsicht (senkrecht von oben auf die ganze Arena, Norden oben) |
| F | beim Zuschauen dem nächsten Fahrer folgen |

**Steuerung in Übersicht und Draufsicht:** Der Knopf **Steuerung** wechselt zwischen links/rechts aus Fahrersicht und den Richtungen auf der Karte. Mit Kartenrichtungen fährt Pfeil oder W nach oben, A nach links, S nach unten, D nach rechts; die Gegenrichtung wird ignoriert, den Turbo zündet die Leertaste. Die Wahl bleibt auf diesem Rechner gespeichert.

Die Arena nimmt die Höhe, die das Fenster darunter noch hat; ein großes Fenster zeigt also eine große Arena statt eines flachen Streifens. Auf Touchscreens erscheinen unter der Arena Tasten für links, Turbo und rechts. Die Ansicht nutzt WebGL; ohne WebGL zeigt der Launcher eine flache Draufsicht. Für ein Duell zweier Personen kann ein Admin wie bei Rowstorm **Ins Turnier eintragen** drücken, für ein Turnier mit dem Spielnamen `Glowtrail`.

#### Turfline

![Turfline-Runde mit Bots, erobertem Gebiet und Rangliste](../assets/screenshots/de/party-turfline.webp)

Ein Gebietsspiel für bis zu zwölf Spieler und Bots in einer runden Arena. Jeder beginnt auf einem kleinen eigenen Fleck und fährt immer; du lenkst nur, mit der Maus, mit WASD oder den Pfeiltasten, durch Ziehen auf dem Feld oder mit dem Gamepad. Außerhalb des eigenen Gebiets ziehst du eine Linie. Zurück zu Hause gehört dir alles, was Linie und Gebiet einschließen, auch fremdes Gebiet.

Wer über die Linie eines Gegners fährt, nimmt ihn aus dem Spiel. Die eigene Linie und die Wand um die Arena sind tödlich; stoßen zwei Köpfe zusammen, überlebt, wer auf eigenem Gebiet ist. Wer ausscheidet, verliert sein ganzes Gebiet und steigt mit **Nach dem Ausscheiden wieder einsteigen** nach ein paar Sekunden neu ein; ohne die Option gewinnt, wer als Letzter übrig ist. Eine Runde dauert 3, 5 oder 10 Minuten; dann gewinnt das größte Gebiet. Mit **Gemeinsam gegen die Bots** bilden alle Menschen ein Team.

Die Ansicht folgt deinem Kopf und zoomt mit wachsendem Gebiet heraus. Die Rangliste (oben rechts) zeigt die fünf größten Anteile, der Führende trägt eine Krone; die Minikarte (unten links) zeigt dein Gebiet und den Führenden. Am Ende siehst du deinen Anteil, die erwischten Gegner und deine Zeit auf dem Feld. Ein Duell zweier Menschen lässt sich in eine wartende Turnierpartie mit dem Spiel `Turfline` eintragen.

#### Pulseball

![Pulseball, zwei gegen zwei, beim Aufschlag](../assets/screenshots/de/party-pulseball.webp)

Volleyball mit leuchtenden Kuppeln für zwei Teams mit je einem oder zwei Spielern. Halte den Ball auf deiner Seite vom Boden fern und spiel ihn über das Netz; ein Team darf ihn höchstens dreimal hintereinander berühren. Jeder Ballwechsel zählt einen Punkt. Das erste Team mit der gewählten Punktzahl und zwei Punkten Vorsprung gewinnt, spätestens vier Punkte darüber. Der Gastgeber wählt **Punkte zum Sieg** (11, 21 oder 25; Vorgabe 11) in der Lobby oder vor einer Revanche. Die eigene Kuppel hat einen goldenen Rand und einen goldenen Namen, damit man sie von der Kuppel des Mitspielers in der gleichen Farbe unterscheidet. Das Team, das gepunktet hat, schlägt als Nächstes auf, im Team reihum; der Ball schwebt über dem Aufschläger, bis ihn jemand berührt, und fällt nach zwei Sekunden von selbst. Die Kuppeln sind aus Wackelpudding: Sie strecken sich beim Steigen, werden beim Landen platt gedrückt und neigen sich in ihre Bewegung.

Einer eröffnet ein Match, die anderen spielen mit (der Launcher füllt das kleinere Team auf), und **Team wechseln** bringt dich auf die andere Seite, solange dort Platz ist. Wer eröffnet hat (oder ein Admin), kann **Bots** hinzufügen und starten. Wer mitten im Match geht oder offline ist, wird bis zum Ende von einem Bot vertreten. **Revanche** behält die Teams und zählt die Siege.

| Taste | Wirkung |
|---|---|
| ← → oder A / D | nach links / rechts |
| ↑, W oder Leertaste | springen |

Auf Touchscreens erscheinen unter dem Spielfeld Tasten für links, springen und rechts. Der Server rechnet das Match mit 60 Schritten pro Sekunde und sendet 30-mal pro Sekunde einen Zwischenstand über den Spiele-Kanal; der Launcher sendet nur, welche Tasten gedrückt sind, jede Meldung mit einer laufenden Nummer, damit eine unterwegs überholte Meldung keine neuere rückgängig macht. Deine eigene Kuppel bewegt sich auf deinem Bildschirm sofort (der Launcher sagt sie mit derselben Physik wie der Server voraus und korrigiert sanft), und Ball und andere Kuppeln werden zwischen den Zwischenständen bis zur Gegenwart weitergerechnet. Bei einem Duell zweier Personen kann ein Admin **Ins Turnier eintragen** drücken, für ein Turnier mit dem Spiel `Pulseball`.

#### Skidfire

![Skidfire-Rennen mit Bots, Kamera auf dem Führenden](../assets/screenshots/de/party-skidfire.webp)

Rennspiel mit Waffen in der Draufsicht für zwei bis acht Autos; freie Plätze füllen Bots. Wer das Rennen eröffnet, wählt eine von 23 Strecken und die Rundenzahl: schnelle wie Speedway Oval oder Orbit Ring, kurvige wie Serpent Pass oder Wave Coast und enge voller Spitzkehren wie Canyon Switchback, Hairpin Heights oder Fortress Walls. Nach drei Sekunden Countdown starten alle aus der Startaufstellung; wer zuerst alle Runden schafft, gewinnt. Neben dem Asphalt wird das Auto stark gebremst, und eine Runde zählt nur, wenn das Auto der Reihe nach durch alle sieben Checkpoints gefahren ist (Linien quer über die Strecke; der nächste leuchtet), sodass sich kein Streckenteil abkürzen lässt.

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

Rundenbasierte Artillerie für zwei bis sechs Geschütze; freie Plätze füllen Bots. Jede Runde hat einen neuen, zufällig erzeugten Gebirgskamm, auf dem die Geschütze verteilt stehen, in zufälliger Reihenfolge. Wer dran ist, stellt **Winkel** (0° rechts, 90° senkrecht, 180° links) und **Kraft** ein und feuert. Das Geschoss fliegt eine echte Wurfparabel: Die Schwerkraft zieht es nach unten, und der **Wind** dieses Zuges drückt es zur Seite (oben mit Stärke und Pfeil angezeigt; er wechselt jeden Zug). Boden und Geschütze halten es auf. Fliegt es oberhalb des Bildes, zeigt ein Pfeil am oberen Rand, wo es ist.

Die Explosion reißt einen runden Krater in den Kamm und beschädigt jedes Geschütz in ihrem Radius, je näher, desto mehr; ein Volltreffer gibt Zusatzschaden. Ein Geschütz, dem der Boden weggesprengt wird, fällt, und ein tiefer Sturz schadet ebenfalls. Bei 0 HP ist ein Geschütz draußen. Wer am Ende noch steht, gewinnt die Runde; fallen die letzten beiden durch denselben Schuss, gewinnt niemand. Jeder Zug dauert höchstens 30 Sekunden, sonst verfällt er. Die gepunktete Linie zeigt deinen letzten eigenen Schuss, damit du nachkorrigieren kannst. Dezente Schlieren am Himmel ziehen mit dem Wind: Je stärker er weht, desto mehr und desto schneller.

Mit **Koop gegen die Bots** (vom Gastgeber vor dem Spiel gewählt, mindestens ein Mensch und ein Bot) bilden alle Menschen ein Team: Ihre Schüsse verletzen sich nicht gegenseitig, die Bots zielen nur auf Menschen, und das Team gewinnt gemeinsam, wenn der letzte Bot besiegt ist; fällt der letzte Mensch, gewinnen die Bots. Ein Koop-Spiel lässt sich nicht in ein Turnier eintragen.

Mit **Geschosse kommen auf der anderen Seite wieder herein** (der Gastgeber wählt das vor dem Duell) taucht ein Geschoss, das das Feld links oder rechts verlässt, auf der anderen Seite wieder auf. Die Bots rechnen damit.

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

Der Gastgeber wählt in der Lobby die **Karte** (die Wahl bleibt für das nächste Spiel): die offene Wiese oder eine von zehn Karten mit Seen und Felsen (Seeufer, Zwillingsseen, Flussübergang, Felsenfeld, Wegkreuz, Inselburg, Schlucht, Inselgruppe, Sumpf, Ruinen). Auf Wasser und Fels kann man weder bauen noch laufen, auch nicht springend; Angreifer laufen darum herum, Flieger überqueren sie, Schüsse fliegen darüber. Um den Kern und an den Portalen ist immer Platz, und jedes Portal bleibt mit dem Kern verbunden.

![Bollwerk auf der Karte Inselgruppe](../assets/screenshots/de/party-bulwark-map.webp)

Zwischen zwei Wellen liegt die **Bauphase** (75 Sekunden vor der ersten Welle, danach 45). Jeder gibt sein eigenes **Mana** für Mauern und Türme aus, und die nächste Welle beginnt, wenn alle **bereit** sind oder die Zeit um ist. Jede überstandene Welle bringt allen neues Mana. Kleine Teams bekommen mehr pro Kopf: ein einzelner Verteidiger das 1,8-Fache der Grundmenge, zwei das 1,6-Fache, drei 1,4, vier 1,2, ab fünf die Grundmenge (80 nach der ersten Welle, mit jeder Welle 10 mehr; 200 zum Start). Der Spielleiter kann die Menge mit **Mana pro Welle** von −50 % bis +200 % ändern, in der Lobby und auch im laufenden Spiel; das gilt ab der nächsten Auszahlung, in der Lobby auch für das Startmana. Ein Boss hat gegen kleine Teams weniger Lebenspunkte.

Große Angreifer zerplatzen in leuchtende **Mana-Boxen**, die wegfliegen und dort liegen bleiben, wo sie landen: Ein Brocken lässt eine fallen (30 Mana), ein Boss sechs (je 40), beides angepasst an die Einstellung des Spielleiters. Lauf über eine Box, um sie einzusammeln; das Mana gehört dir, zusätzlich zur Wellenbelohnung. Boxen bleiben liegen, bis jemand sie nimmt. **+50** neben einem Namen gibt Mana an Mitspieler weiter. Man kann in ein laufendes Spiel einsteigen und erhält das Mana der bereits gespielten Wellen.

![Bollwerk-Lobby mit der Mana-Einstellung des Spielleiters und dem Knopf für den Ausbaubaum](../assets/screenshots/de/party-bulwark-lobby.webp)

Der Knopf **Ausbaubaum** öffnet den Baum in einem Dialog (Schließen, Esc oder ein Klick daneben schließt ihn), damit er auf der Spielseite keinen Platz braucht; der Knopf zeigt deine Punkte und leuchtet, solange du einen ausgeben kannst.

![Der Dialog mit dem Ausbaubaum](../assets/screenshots/de/party-bulwark-tree.webp)

**Ausbaubaum (Bollwerk und Schwarmwache):** Jede gewonnene Runde (alle 20 Wellen) bringt jedem Spieler, der bis zum Ende dabei war, **einen Punkt**. Zwischen zwei Spielen, in der Lobby und nach einem Spiel, zeigt der Baum drei Wege mit je drei Schritten; ein Punkt schaltet den nächsten Schritt eines Weges frei, und jeder Schritt zeigt, was er dir bringt. Punkte und freigeschaltete Schritte gehören dem Spieler, bleiben bei Revanchen und Neustarts des Launchers erhalten (Datei `techtree.json` im Party-Ordner), und in einem laufenden Spiel lassen sie sich nicht ausgeben.

| Bollwerk-Weg | Schritt 1 | Schritt 2 | Schritt 3 |
|---|---|---|---|
| Artillerie | Mörserturm (Flächenschaden, Boden) | Schienengewehr (Waffe) | Scharfschützenturm (große Reichweite, trifft Flieger) |
| Sturm | Salvengewehr (Waffe) | Flammenturm (sehr kurze Reichweite) | Flammenwerfer (Waffe, drei Strahlen) |
| Arkan | Teslaturm (schnell, trifft Flieger) | Lichtbogenwaffe (Waffe, zwei Schüsse) | Sturmturm (Flächenschaden, trifft Flieger) |

Die neuen Türme haben eigene Knöpfe im Shop und kosten Mana wie die anderen; auch die Waffen werden mit Mana gekauft, aber nur Spieler, die sie freigeschaltet haben, können das. Neue Turm- und Waffenarten haben keine Zifferntaste; **Q** wechselt außerdem durch die Waffen, die du besitzt.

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

Jedes Gebäude hat drei Stufen: Türme lassen sich zweimal ausbauen, auch während einer Welle, und jede Stufe vervielfacht den Schaden ihrer Schüsse mit 1,6 (und vergrößert die Reichweite). Mauern werden ebenfalls je Stufe für ihren Preis ausgebaut: ab Stufe 2 tragen sie Stacheln und verletzen Bodengegner, die an ihnen entlanglaufen (6 und 16 Schaden zweimal pro Sekunde). Um jedes Portal bleibt ein Feld von 4 × 4 Zellen frei: Dort kann nichts gebaut werden (es ist auf der Karte rot getönt).

| Waffe | Mana | Wirkung |
|---|---|---|
| Karabiner | – | gleichmäßige Einzelschüsse |
| Streuflinte | 150 | fünf Kugeln auf kurze Entfernung |
| Werfer | 300 | Explosion auf große Entfernung, trifft auch Flieger |

Die **Schadensstufe** (bis 5) stärkt alle eigenen Waffen. Schüsse fliegen über Mauern.

Angreifer: Fußvolk, schnelle **Läufer** (ab Welle 2), gepanzerte **Brocken** (3), **Flieger**, die Mauern ignorieren (4), und alle fünf Wellen ein **Boss**. Sie werden jede Welle zäher, in den Wellen 3, 6 und 9 öffnen sich weitere Tore, und größere Teams bekommen mehr Gegner.

Sucht jemand den Platz für Mauer, Turm, Ausbau oder Verkauf aus, sehen die anderen dieses Feld in der Farbe des Spielers markiert.

![Bollwerk mit der Verfolgerkamera](../assets/screenshots/de/party-bulwark-follow.webp)

| Taste | Aktion |
| --- | --- |
| WASD oder Pfeile | laufen |
| Maus, Taste halten | zielen und feuern |
| Leertaste | über Mauern und Türme springen |
| Mausrad, + / − (auch als Knöpfe) | heran- und herauszoomen |
| 1–4, dann klicken | Mauer oder Turm bauen |
| 5 / 6, dann klicken | ausbauen / verkaufen |
| 7 | nächste Schildstufe |
| Esc oder Rechtsklick | zurück zur Waffe |
| Q | nächste eigene Waffe |
| R | bereit |
| V | Verfolgerkamera oder ganze Karte |

Die 3D-Ansicht braucht WebGL 2; ohne zeichnet der Launcher eine flache Karte von oben. Auf großen Bildschirmen wird höchstens mit etwa 1920×1080 Bildpunkten gezeichnet und hochskaliert, und der animierte Hintergrund des Launchers ruht während einer Runde. Bollwerk wird mit Tastatur und Maus gespielt.

#### Schwarmwache

![Schwarmwache: die erste Königin mit ihrem Gefolge, das Team verteilt in der Arena](../assets/screenshots/de/party-swarmwatch.webp)

Kooperatives Arena-Spiel für ein bis acht Spieler. Alle stehen gemeinsam in einer Arena, die ganz zu sehen ist, und halten **20 Wellen** Kreaturen stand, die vom Rand hereinkommen. In Welle 5, 10, 15 und 20 führt eine **Königin** den Schwarm an. Größere Teams bekommen mehr Gegner und eine zähere Königin.

Wer sein Leben verliert, liegt am Boden: Stellt sich jemand etwa zwei Sekunden daneben (grüner Kreis), steht er mit 40 % Leben wieder auf. Liegen alle, ist die Partie verloren. Am Ende einer Welle stehen Liegende mit halbem Leben auf, die anderen heilen ein Viertel.

![Auswahl einer Verbesserung nach einer Welle](../assets/screenshots/de/party-swarmwatch-pick.webp)

Die Schwarmwache hat denselben **Ausbaubaum** (siehe Bollwerk), mit Waffen und Geschützen. **Q** oder die Knöpfe unter der Arena wechseln die Waffe; ein **Geschütz** erscheint nach einer Welle als zusätzliche Verbesserung, sobald es freigeschaltet ist, steht dort, wo du beim Wählen standest, schießt von selbst bis zum Ende der Runde und kann nicht verletzt werden (höchstens zwei je Art und Spieler).

| Schwarmwache-Weg | Schritt 1 | Schritt 2 | Schritt 3 |
|---|---|---|---|
| Feuerkraft | Schrotflinte (fünf Kugeln, kurze Reichweite) | Wachgeschütz (schießt auf Kreaturen in der Nähe) | Railgun (langsam, schwer, durchschlägt) |
| Sprengmittel | Granatwerfer (explodiert beim Aufprall) | Pulsgeschütz (trifft alles um sich herum) | Salvengewehr (sehr schnell, schwache Schüsse) |
| Unterstützung | Lanzengeschütz (große Reichweite, schwere Schüsse) | Sanitätsgeschütz (heilt die Gruppe um sich) | Zwillingswaffe (zwei parallele Schüsse) |

Nach jeder Welle wählt jeder eine von drei **Verbesserungen**, per Klick oder mit 1 bis 3. Die nächste Welle beginnt, wenn alle gewählt haben, spätestens nach 25 Sekunden (dann wird für die Säumigen gewählt).

| Verbesserung | Wirkung | höchstens |
|---|---|---|
| Schaden | Schüsse treffen 25 % härter | – |
| Schnellfeuer | 18 % schnelleres Feuern | 5 |
| Fächer | ein Schuss mehr | 3 |
| Durchschlag | Schüsse gehen durch eine Kreatur mehr | 3 |
| Sprengkraft | Treffer platzen und treffen die Umstehenden | 3 |
| Wachkugel | eine Kugel umkreist die Figur | 3 |
| Zähigkeit | 25 Leben mehr | – |
| Heilung | langsames Heilen | 3 |
| Stiefel | 10 % schneller laufen | 4 |
| Flinker Sprint | Sprint früher bereit | 3 |
| Sanitäter | schneller und mit mehr Leben aufhelfen | 2 |

| Taste | Aktion |
| --- | --- |
| WASD oder Pfeile | laufen |
| Maus, Taste halten | zielen und feuern |
| Leertaste | Sprint (kurz unverwundbar) |
| 1–3 | Verbesserung wählen |

Wer während einer Welle dazukommt, schaut zu und steigt mit der nächsten Auswahl ein, mit so vielen Verbesserungen wie die anderen. Geht jemand offline, bleibt der Platz erhalten, und die anderen spielen weiter. Am Ende ordnet die Liste neben der Arena alle nach erledigten Kreaturen und geleisteter Hilfe. Im Kindermodus sind die Gegner freundliche Knubbel, die man mit Seifenblasen fängt. Schwarmwache wird mit Tastatur und Maus gespielt.

#### Kooperative Planspiele

Öffnet einen Raum und startet allein oder zusammen. Mitspieler können auch während der Runde beitreten. Nach einer Trennung den Raum wieder auswählen und einsteigen. Die Gruppe behält ihre Fortschritte, solange jemand im Raum bleibt. Im Kindermodus ändern sich Bilder, Texte und Töne auf dem jeweiligen Gerät. Nummern, Wege, Kosten und Ziele bleiben gleich. Ein markiertes Werkzeug gilt für den nächsten Klick auf der Karte. Bei Verbindungen nacheinander beide Enden wählen. Ein zweiter Klick auf den Ausgangspunkt bricht den Entwurf ab.

##### Metro Link

![Metro Link](../assets/screenshots/de/party-metrolink.webp)

Alle dürfen das gesamte Netz bearbeiten. Jede Verbindung kostet zwei Münzen. Eine gestrichelte Vorschau zeigt den anderen das geplante Ziel, der Startpunkt bleibt zwölf Sekunden reserviert. Markiert Engpässe mit einer Fahne. Die Zahl nach dem Stationssymbol zählt Wartende, der Pfeil zeigt das nächste Ziel. Mit der Maus über dem Halt seht ihr alle Ziele. Fehlt ein Weg, verbindet die Stationen.

- **Parallele Linien:** Verschiedene Farben dürfen dieselben zwei Halte verbinden und liegen dann nebeneinander. **Abbauen** nimmt dort zuerst die Farbe weg, mit der du zuletzt gebaut hast, sonst die neueste.
- **Karte:** Das Mausrad zoomt bis dreifach auf die Stelle unter dem Zeiger, gezogen wird die Karte verschoben.
- **Züge:** Sobald eine Farbe ihre erste Verbindung hat, fährt dort ein Zug. Er braucht vier Sekunden je Strecke, kehrt nur an Endhalten um und wählt an Abzweigen den Weg, den er am längsten nicht gefahren ist. Weitere Züge kosten fünf Münzen, höchstens drei je Farbe. Ein getrennter Abschnitt derselben Farbe braucht einen eigenen Zug: Dort steht **Kein Zug**, und der nächste gekaufte Zug dieser Farbe fährt auf ihm.
- **Mitfahren:** Fahrgäste steigen ein, wenn der nächste Halt sie ihrem Ziel näher bringt, sonst steigen sie um. Die Zahl am Zug zeigt Belegung und Plätze: Die Lok nimmt vier Personen mit, jeder Waggon sechs.
- **Waggons:** Nach jeder Spielwoche (60 Sekunden) steht ein freier Waggon bereit. Hängt ihn in der Zugliste mit **+ Waggon** an, höchstens vier je Zug.
- **Upgrades je Zug:** **Schneller** senkt die Fahrzeit auf drei Sekunden (6 Münzen), dann auf zwei (10 Münzen). **Doppelstock** (8 Münzen) verdoppelt die Plätze aller Waggons des Zuges, auch später angehängter.
- **Umbauen:** Entfernt ihr die befahrene Verbindung, kehrt der Zug mit seinen Fahrgästen zum letzten Halt zurück.

Befördert 140 Fahrgäste. Warten mindestens 18 an einem Halt, habt ihr 20 Sekunden, um alle Schlangen unter 18 zu bringen. In jeder Spielwoche gibt es eine Stoßzeit und eine Sperrung; gesperrte Halte fahren die Züge nicht an. Stimmt für zusätzliches Geld oder einen Extra-Waggon. Bei Gleichstand gibt es Geld.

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

##### Rommé

![Rommé-Tisch mit ausgelegten Meldungen](../assets/screenshots/de/party-romme.webp)

2 bis 6 Spieler, zwei Blätter mit 52 Karten und sechs Joker, je 13 auf die Hand. Ein Zug: **ziehen**, auslegen, **abwerfen**. Die Statuszeile nennt den nächsten Schritt.

- **Ziehen:** vom Stapel oder die oberste Karte der Ablage (nicht gleich wieder abwerfen).
- **Meldungen:** ein Satz aus 3–4 Karten eines Werts in verschiedenen Farben oder eine Folge aus mindestens 3 Karten einer Farbe. Das Ass zählt unten (A-2-3, 1 Auge) oder oben (D-K-A, 11 Augen). Joker füllen Lücken, aber nie mehr Joker als echte Karten in einer Meldung und in einer Folge nie zwei nebeneinander.
- **Erstmeldung:** mindestens 30 Augen **ohne Joker**, auch aus mehreren Gruppen. Karten anklicken, **Gruppe vormerken**, dann **Auslegen**; die Knöpfe zeigen die Augen.
- **Klopfen:** Wer nicht am Zug ist, kann um die offene Ablagekarte klopfen (nicht um die selbst abgeworfene). Wer dran ist, hat Vorrang: nimmt er die Karte, verfällt das Klopfen; zieht er vom Stapel, bekommt der Klopfer die Ablagekarte und **zwei Karten vom Stapel**. Klopfen mehrere, gilt nach dem Vorrang des Spielers am Zug, wer zuerst geklopft hat. Die Zugreihenfolge bleibt. Liegen nur noch zwei Karten oder weniger im Stapel, geht es nicht.
- **Danach:** Wähle eine Karte und klicke eine Meldung auf dem Tisch an, um **anzulegen** oder einen Joker gegen die Karte zu **tauschen**, die er darstellt. Aus einem Satz wird der Joker erst frei, wenn der Satz mit vier Karten voll ist.
- **Ende:** Wer alle Karten ausgelegt und angelegt hat und die **letzte abwirft**, gewinnt; einen Joker darf man nur abwerfen, wenn nichts anderes bleibt. Die anderen schreiben ihre Handkarten als Strafpunkte auf (2–10 Augenwert, Bild 10, Ass 11, Joker 20). Wer in einem Zug fertig wird, ohne vorher gemeldet zu haben (**Hand-Rommé**), verdoppelt sie. Ist der Stapel leer, wird die Ablage neu gemischt; nach dem dritten Mal wird das Spiel so gewertet.

Grundlage ist die Rommé-Ordnung des Deutschen Skatverbands; die 30 Augen ohne Joker und das Klopfen sind Hausregeln. Vereinfacht sind die Abrechnung (Strafpunkte statt Wertungspunkte, kein Super-Rommé), das Neumischen bei leerem Stapel und dass ein getauschter Joker nicht sofort wieder gelegt werden muss.

### Sitzplan

![Sitzplan mit zwei Tischen](../assets/screenshots/de/party-seats.webp)

Der Tab **Sitzplan** zeigt, wer wo sitzt. Ein Admin setzt den Haken **Plan zeichnen**, stellt Spalten und Reihen ein (höchstens 20 × 20) und klickt Felder an, um Plätze anzulegen oder zu entfernen. Jeder klickt auf einen freien Platz, um sich dort einzutragen; ein anderer Platz bedeutet Umzug. Belegte Plätze zeigen Spitzname, IP-Adresse und ob das Gerät online ist. Ein Klick auf einen belegten Platz bietet **Verbindung testen** an und startet einen Test der [Netzwerkdiagnose](#netzwerkdiagnose) dorthin. Admins können jeden Platz freigeben und mit **Spieler setzen** jemanden aus der Liste wählen und einen Platz anklicken, um die Person dorthin zu setzen; wer dort saß, tauscht den Platz mit ihr, und ein bereits sitzender Spieler zieht einfach um. Der Plan bleibt beim Neustart des Servers erhalten.

### Spielplan

![Spielplan mit laufendem Spiel und zwei Tagen](../assets/screenshots/de/party-schedule.webp)

Der Tab **Spielplan** ist der Fahrplan der Party: ein Kalender mit einer Spalte je Tag, einer Linie je Rasterschritt und einer Linie für die aktuelle Uhrzeit. Jeder sieht ihn. Unter der Werkzeugleiste zeigen Karten, was **Jetzt** läuft und was **Als Nächstes** kommt, samt den Knöpfen zum Mitmachen:

- **Spiel starten** startet das geplante Spiel auf diesem Gerät. Spielt es in der Lobby schon jemand, heißt der Knopf **Mitspielen (Name)** und tritt diesem Spiel bei, wie das **Mitspielen** der Lobby.
- Fehlt das Spiel hier oder gibt es ein Update, führt der Knopf zur Spielseite, um es zuerst zu installieren. Die Karte sagt, welcher Fall vorliegt. Admins sehen außerdem, wie viele der meldenden Geräte bereit sind (zum Beispiel **3/8 bereit**).
- Ein geplantes [Minispiel](#minispiele) hat stattdessen **Minispiel öffnen**; Installationscheck, Bereit-Check und die Hervorhebung in der Spieleliste gibt es dafür nicht.
- **Turnier öffnen** erscheint, wenn der Eintrag mit einem [Turnier](#turniere) verknüpft ist.

In der Spieleliste hat ein Spiel, das gerade im Plan steht, einen leuchtenden Rahmen und das Zeichen **Jetzt im Plan**; ein Spiel, das innerhalb von 30 Minuten beginnt, trägt **Gleich im Plan**. Der Tab zeigt **läuft**, solange ein Eintrag läuft.

![Eintrag bearbeiten](../assets/screenshots/de/party-schedule-edit.webp)

Den Plan bauen der Server-Rechner und Admins:

- **Beginn, Ende und Raster** legen die Länge des Plans fest (bis zu 7 Tage, er darf also über Mitternacht gehen) und das Raster: 2 Stunden, 1 Stunde, 30 oder 15 Minuten. Einträge rasten im Raster ein. Ein anderes Raster verschiebt nichts Bestehendes.
- Einen Eintrag **ziehen** verschiebt ihn, auch auf einen anderen Tag; am **unteren Rand ziehen** ändert die Länge; ein Klick auf einen **leeren Platz** oder **Neuer Eintrag** legt einen an. Die Pfeiltasten verschieben einen gewählten Eintrag um einen Rasterschritt, Umschalt und Pfeiltasten ändern die Länge. Ein Eintrag, der genau um Mitternacht endet, lässt sich nicht mit dem Zeiger verlängern, weil der Zeiger seinen Tag verlässt; nutze Umschalt und Pfeiltasten oder den Editor. Einträge dürfen sich überschneiden und stehen dann nebeneinander.
- Ein Klick auf einen Eintrag öffnet den Editor: Art (Spiel, Pause, Essen, Siegerehrung, Sonstiges), Spiel aus der Bibliothek oder ein Minispiel (optional: ohne Spiel ist der Eintrag ein freier Platz, und Starten, Mitspielen, Installationscheck, Bereit-Check und die Hervorhebung in der Spieleliste entfallen), Titel (leer: Name des Spiels; ohne Spiel nötig), Beginn und Ende, Notiz, Farbe und ein verknüpftes Turnier.
- **Um 15 / 30 Min. später** und **Um 15 Min. früher** verschieben alles, was noch nicht begonnen hat, wenn die Party hinterherhängt. Einträge, die schon begonnen haben, behalten ihre Zeit.
- Die **Erinnerung** schickt allen die gewählten Minuten vor dem Beginn eines Eintrags eine Meldung und eine weitere zum Beginn. Mit **Bereit-Check zu Spielbeginn** öffnet der Server zum Beginn eines Spieleintrags zusätzlich eine [Bereitschaftsabfrage](#spielabstimmung-und-bereitschaftsabfrage), sofern nicht schon eine läuft. Jeder Eintrag wird nur einmal angekündigt, auch über Server-Neustarts hinweg; ein Beginn, der verpasst wurde, während der Server aus war, wird nachträglich nicht mehr gemeldet.

Für den Server-Rechner und Admins lädt **Exportieren (.ics)** den Plan als iCalendar-Datei (UTC-Zeiten) für jede Kalender-App herunter; **Drucken** druckt eine Liste nach Tagen. Der Plan liegt in `lan/party-schedule.json` auf dem Server und übersteht Neustarts.

Läuft ein Minispiel (auch das eigene), leuchtet der Reiter des Spiels grün, und auf der Startseite steht über den Spielen ein Knopf je laufendem Minispiel, der direkt dorthin führt.

#### Space Engineer

![Space Engineer: die Mannschaft baut eine Kolonie auf einem fernen Planeten](../assets/screenshots/de/party-colony.webp)

Ein kooperatives 3D-Bau-Puzzle für bis zu sechs Spieler. In Raumanzügen und bei geringer Schwerkraft fliegt die Mannschaft über einen fremden Planeten und baut Teil für Teil eine Kolonie. Es gibt sechs Teilearten (Fundament, Gerüst, Wand, Fenster, Dach, Technik), und **jeder hat andere**, sodass ein Gebäude nur gemeinsam fertig wird. Bots füllen die Mannschaft auf drei auf und machen Platz, wenn jemand mitmacht.

Hol ein Teil am Landeplatz (Taste **1–6** oder mit der Maus, siehe unten), flieg zu seinem leuchtenden Platz, dreh es mit **R**, bis es passt, und setz es mit **E**; **X** legt es weg. Teile brauchen Halt: Ein Gerüst braucht darunter das Fundament, ein Dach braucht Gerüste oder Wände. **WASD** fliegt, die **Leertaste** steigt, **Umschalt** sinkt, und Maus oder Pfeiltasten drehen die Ansicht. Jedes Gebäude wird neu erzeugt. Mit dem Gamepad fliegt der linke Stick, A steigt, B sinkt, X setzt, Y dreht, LB/RB sehen sich um und LT/RT nehmen ein Teil.

**Orientierung:** Ein grüner Pfeil über deiner Figur zeigt, wohin es als Nächstes geht: zum Platz für das Teil in der Hand, zum Landeplatz, wenn eines deiner Teile gebraucht wird, sonst zur nächsten Baustelle. Die Karte oben links dreht sich mit der Blickrichtung und zeigt dich (weißer Keil), das Ziel (grün), Gebäude, Landeplatz (gelb), Zentrale und die anderen.

**Maus:** Ein Klick auf den Landeplatz fliegt hin und öffnet ein kleines Menü, welches Teil du nehmen willst. Mit einem Teil in der Hand fliegt ein Klick auf einen leuchtenden Platz dorthin und setzt es; die rechte Maustaste (oder **Drehen**) dreht es. Jede Flugtaste bricht den Anflug ab. **Landeplatz verlegen** (oder **L** für „hierher“) holt den Platz näher an die Baustellen; er braucht etwas Abstand zu Gebäuden und zur Zentrale.

![Space Engineer: das Menü der Werft mit den Stufen des Raumschiffs und den Bedingungen für die nächste](../assets/screenshots/de/party-colony-building.webp)

Ein Klick auf ein Gebäude zeigt, was es erzeugt, verbraucht, lagert und liefert, ob es an die Schienenröhren angeschlossen ist und alle Bedingungen der nächsten Stufe (✓/✗), mit dem Knopf, der den Ausbau beginnt. Höhere Stufen (ab 4) brauchen ein ausreichend ausgebautes Forschungslabor, und außer Kraftwerken und Stromspeichern auch genug Strom.

**Schienenröhren** verbinden jedes fertige Gebäude mit der Zentrale in der Mitte. Ein automatischer Bautrupp legt sie von selbst, eine nach der anderen, unabhängig von Spielern und Bots. Angeschlossene Werke erzeugen ein Viertel mehr, und man sieht die Waren darauf fahren.

Die Liste neben der Ansicht legt fest, was als Nächstes gebaut wird; höchstens zwei Baustellen sind gleichzeitig offen:

- **Versorgung:** Eisbrunnen (Wasser), Sauerstoffwerke, Felder, Kantinen und Wohngebäude. Die Kolonie wächst nur so weit, wie das Knappste davon reicht; die Anzeige nennt, was fehlt.
- **Material:** Erzminen, Schmelzen (Eisen aus Erz) und Baumkuppeln (Holz). Gebäude und Ausbauten kosten Eisen und Holz.
- **Strom:** Solaranlagen (stark im Sommer), Windräder (stark im Winter), Erdwärmekraftwerke (gleichmäßig), Batterien und Wasserstoffanlagen, die Sommerüberschuss für den Winter speichern.
- **Lager** schaffen mehr Platz für alle Waren.
- **Raumfahrt:** Forschungslabor (Forschung), Legierungswerk (Legierung aus Eisen und Erz), Treibstoffgewinnung (Treibstoff aus Wasser), Fabrik (Maschinen) und die Werft. Sie bauen aufeinander auf; ein Schloss in der Liste nennt, was noch fehlt. Legierungswerk, Fabrik und Treibstoffgewinnung lassen einen Vorrat an Eisen und Wasser übrig.
- **Schildgeneratoren** halten die Luft drin und Meteoriten ab. Ein Treffer ohne Schild reißt Teile aus einem Gebäude, die die Mannschaft repariert.

Sommer und Winter wechseln sich ab; im Winter braucht das Heizen zusätzlich Strom oder Holz. Fertige Gebäude lassen sich gemeinsam **ausbauen**, was Teile und Leistung hinzufügt. Es gibt zwei Ziele: **1.000.000 Einwohner** und ein **Raumschiff**. Die Werft baut es in vier Stufen (Rumpf, Tanks, Triebwerke, Cockpit), dann werden 500 Treibstoff getankt und jemand startet es. Die Kolonie läuft danach weiter. Die Runde endet, wenn der letzte Mensch sie verlässt; hat sie anderthalb Minuten lang niemand mehr offen, endet sie ebenfalls, auch mit Bots. Gespeichert wird in beiden Fällen. Die Kolonie wird für den Spieler gespeichert, der sie eröffnet hat (bei einem auf einem Spielerrechner laufenden Spiel auf diesem Rechner), und geht weiter, wenn er sie wieder öffnet. **Zurücksetzen** gibt sie auf und landet auf einem neuen Planeten.

## Firewall-Ports

| Port | Protokoll | Nötig auf | Zweck |
| --- | --- | --- | --- |
| `28384` | UDP | Server | Suche nach LAN-Servern und Kopplung |
| `28385` | TCP | Server und Clients, nur mit `lan_party` (Clients: gehostete Minispiele und der Verbindungstest) | LAN-Party (Lobby, Chat, Abstimmungen, Essen & Getränke, Flyer); Minispiele auf dem Rechner eines Spielers |
| `4433` | UDP | Server und Clients | Datenübertragung von LLNG Share zwischen den Rechnern |
| `28386` | UDP | Clients | Antworten auf die Broadcast-Suche nach Servern |
| `28387` | TCP | Server, nur mit eingeschalteter Beamer-Ansicht | Webseite für Beamer und Fernseher |
| `67`, `69`, `4011` | UDP | Server, nur mit Netzwerk-Boot | DHCP/proxyDHCP, TFTP und PXE-Bootdienst (siehe [Netzwerk-Boot](netboot.md)); dazu `53` UDP/TCP für das optionale DNS |
| `28390` | TCP | Server, nur mit Netzwerk-Boot | Bootmenü und Abbilddateien über HTTP (Port änderbar) |

Der Server antwortet genau von der Adresse, die der Client angefragt hat, auch wenn er mehrere Netzwerke hat (Docker-Bridges, VPN, Hyper-V); sonst würde eine Firewall auf dem Client die Antwort verwerfen. Auf Windows-Servern kommt die Antwort von der Adresse, die Windows wählt; dort auf den Clients daher `28386/udp` freigeben. Clients senden ihre Suchanfrage innerhalb einer Sekunde dreimal und protokollieren jede Suche als `lan_discovery_search` (Ziel, Antwortport, gefundene Server); der Server protokolliert `lan_discovery_answered`.

Clients senden die Broadcast-Suche von UDP-Port `28386`. Firewalls werten die Antwort des Servers nicht als Antwort auf einen Broadcast; ein Client mit „deny incoming“ braucht daher diese Regel. Die Suche nach einer bekannten IPv4-Adresse und das Koppeln funktionieren auch ohne sie. Während einer Suche beendet **Suche abbrechen** das Warten, damit du sofort die IPv4-Adresse des Servers eingeben kannst. Ist `28386` belegt, sucht LLNG von einem zufälligen Port, und nur die Suche per IP ist zuverlässig.

LLNG Share verwendet `share_listen_port` aus `config/core.json` (oder `LLNG_SHARE_LISTEN_PORT`), Standard `4433`. Ist der Port belegt, nimmt es einen freien. Downloads funktionieren auch ohne offenen Port; die Regel erlaubt anderen Rechnern, diesen direkt zu erreichen.

**Automatische Einrichtung:** Das Windows-Setup und `install.sh` unter Linux (bei aktivem ufw oder firewalld) öffnen alle vier Ports. Das Windows-Setup erlaubt außerdem eingehende Verbindungen zur mitgelieferten `llng-share.exe` (Regel `LANLauncherNG Share`), damit Windows beim ersten Start nicht nachfragt. Fehlt beim Start die Regel für `llng-share.exe`, etwa nach einem Update von einer Version mit Ouisync, fragt LLNG nach Administratorrechten und legt die Regeln an, bevor LLNG Share startet (einmal je Version). Der Linux-Updater öffnet `4433/udp` in einer aktiven ufw oder firewalld, wenn er mit Root-Rechten läuft. Die Deinstallation entfernt alle diese Regeln. Ausnahme: Ein Uninstaller aus einem Setup vor 0.8.014 kennt die Regeln von LLNG Share nicht und lässt `LANLauncherNG Share` und `LANLauncherNG UDP 4433` stehen; vor dem Deinstallieren einmal ein aktuelles Setup ausführen, um ihn zu ersetzen. Updates aus dem Launcher vor 0.8.018 haben den Uninstaller ganz entfernt; ein Setup-Lauf stellt ihn wieder her. LLNG prüft außerdem bei jedem Start und unter **Einstellungen → LAN-Modus** die Regeln, die dieses Gerät für seine Rolle braucht:

- Fehlen Regeln nachweislich (Windows oder firewalld), erscheint oben ein Hinweis: **Firewall-Regeln einrichten** trägt sie nach einer Bestätigung durch einen Administrator ein (UAC unter Windows, Passwortabfrage per pkexec unter Linux); **Später** blendet den Hinweis aus, bis sich die fehlenden Ports ändern.
- Bei ufw lassen sich die Regeln ohne root nicht auslesen. LLNG zeigt dann, welche Ports es braucht, und bietet denselben Button an, aber keinen Hinweis oben. Eine bereits vorhandene Regel erneut einzutragen schadet nicht.
- Unter Windows liest LLNG die Regeln aus den Registry-Daten der Firewall (ersatzweise per `netsh … show rule`) und legt sie nach der UAC-Abfrage mit einem kleinen LLNG-Helfer an, der `netsh` aufruft, mit denselben Befehlen wie der Installer. PowerShell wird nicht verwendet, weil Virenscanner wie Avast das als verdächtig blockieren können.
- Ist die Firewall ausgeschaltet, zeigt LLNG keinen Hinweis.
- Ohne `pkexec` (zum Beispiel auf einem Server ohne Desktop) die Regeln wie unten von Hand eintragen.

Linux mit ufw:

```bash
```bash
# Server
sudo ufw allow 28384/udp
sudo ufw allow 28385/tcp
sudo ufw allow 4433/udp
# Clients
sudo ufw allow 4433/udp
sudo ufw allow 28386/udp
sudo ufw allow 28387/tcp   # nur Server mit Beamer-Ansicht
```

Linux mit firewalld: auf dem Server `sudo firewall-cmd --permanent --add-port=28384/udp --add-port=28385/tcp --add-port=4433/udp --add-port=28387/tcp`, auf Clients `sudo firewall-cmd --permanent --add-port=4433/udp --add-port=28386/udp`, danach jeweils `sudo firewall-cmd --reload`.

Windows (Eingabeaufforderung als Administrator), eine Regel pro Port, zum Beispiel:

```powershell
netsh advfirewall firewall add rule name="LLNG Share" dir=in action=allow protocol=UDP localport=4433
```

Auf dem Server zusätzlich `protocol=UDP localport=28384` und `protocol=TCP localport=28385`, auf Clients `protocol=UDP localport=28386`.
Auf dem Server zusätzlich `protocol=UDP localport=28384` und `protocol=TCP localport=28385`, auf Clients `protocol=UDP localport=28386`.

## Schreibrichtung und Peer-Verteilung

Der Server ist für geteilte Spielequellen maßgeblich. Er veröffentlicht Änderungen; Änderungen und Löschungen auf Clients gehen nicht zurück. Ein Client mit vollständigem Kanal kann andere Clients versorgen, auch wenn der Server offline ist.

Ein Spiel wird erst geladen, wenn ein Spieler es anfordert, und installiert, sobald der Kanal vollständig ist. **Heruntergeladene Daten entfernen** löscht die Kanaldateien dieses Clients und lässt das installierte Spiel bestehen.

## Netzwerkeinstellungen für Resilio und LLNG Share

Unter **Einstellungen → Netzwerk & LAN → Netzwerk und Dienst** gibt es dieselben zwei Aktionen für beide Anbieter; Starten und Stoppen der Dienste sowie die Statusdetails stehen unter **Sync & Provider**.

Die Aktionen **Resilio LAN-Modus** und **Resilio Internet-Modus** wenden Firewall-Regeln für den Resilio-Datenverkehr an oder entfernen sie. Unter Linux kann die Firewallaktion eine Administratorauthentifizierung erfordern. Unter Windows werden Administratorrechte benötigt, um ein öffentliches Netzwerkprofil auf privat umzustellen.

Die Aktionen **LLNG Share nur LAN** und **LLNG Share mit Internet** in den Einstellungen wirken ebenso für das mitgelieferte Programm LLNG Share (Firewall-Regeln `LANLauncherNG Share LAN ...` unter Windows, Kette `LLNG_IROH_LAN` unter Linux; Multicast bleibt für die LAN-Suche offen). Der LAN-Modus schaltet außerdem die öffentliche Suche und die Relays ab; der Internetmodus schaltet sie wieder ein und entfernt die Regeln.

## Fehlerbehebung

- **Provider läuft nicht:** Statussymbol und Statusbereich prüfen. Vor dem Start muss ein Bibliothekspfad gespeichert sein.
- **Resilio ist nicht installiert:** LLNG markiert den optionalen Provider als blockiert und fragt seine Durchsatzmetriken nicht ab. Dadurch erzeugt das fehlende Resilio keine wiederholten Metrikfehler im Log.
- **Resilio meldet einen API-Fehler, obwohl sein Prozess läuft:** LLNG prüft die lokale API mehrmals. Bleibt sie unerreichbar, beendet und startet LLNG den festhängenden Resilio-Prozess neu. Der Hintergrund-Watchdog versucht die Wiederherstellung erneut, frühestens nach 20 Sekunden und solange die Synchronisierung aktiv sein soll. Eine erreichbare API verhindert den Neustart. Ein gerade von LLNG gestartetes Resilio gilt bis zu 60 Sekunden lang als „startet“, bis seine API antwortet, und wird in dieser Zeit nicht neu gestartet.
- **Server wird nicht gefunden:** Erreichbarkeit der Geräte über IPv4 und den Server-Modus prüfen. Alternativ die IPv4-Adresse des Servers manuell eingeben.
- **Kopplung schlägt fehl:** Prüfen, dass der aktuelle Code nicht abgelaufen oder erneuert ist und LLNG Share auf beiden Geräten läuft.
- **Warum wurde ein Provider (neu) gestartet?** Der Watchdog startet nur einen Provider, dessen Prozess fehlt; langsame oder hängende Downloads lösen nie einen Neustart aus. Der erste Start wird als `sync_watchdog_provider_start provider=…` (INFO) protokolliert, ein späterer als `sync_watchdog_provider_restart_triggered provider=… state=… reason=…` (WARNING).
- **Das Beenden dauert lange:** Jeder Schritt wird als `app_shutdown_phase phase=… elapsed_ms=… total_ms=…` protokolliert, jeder Provider als `sync_provider_stopped provider=… elapsed_ms=…`.
- **Das Fenster ist bei einem schnellen Download träge:** LLNG Share läuft mit niedrigerer CPU- und Datenträgerpriorität, und das Fenster merkt sich Kachelbilder, damit der Launcher bedienbar bleibt, solange das Bibliothekslaufwerk ausgelastet ist. Ist es weiterhin träge, die Bibliothek auf ein anderes Laufwerk als System und Katalogdaten legen oder weniger Downloads parallel laufen lassen.
- **Ein Download wartet auf eine Quelle:** Weder der Herausgeber noch ein Rechner mit den Dateien ist erreichbar. Internetverbindung prüfen (im LAN-Modus: dass ein anderer Rechner mit den Dateien läuft), außerdem Firewall und `data/logs/llng-share.log`.
- **Katalog aktualisiert sich nicht:** Prüfen, ob der Server `locallansync` teilt und der Client die erste Synchronisierung abgeschlossen hat. Bei ungültigem oder unvollständigem JSON bleibt der vorherige Katalog aktiv.
- **Ein Spiel fehlt:** Prüfen, ob der Ordner geteilt ist, gültige Metadaten enthält und keine doppelte Spiel-ID in einem Katalog verwendet.
- **Ein Spiel bleibt nicht verfügbar:** Auf dem Server prüfen, ob die Freigabe noch besteht. Installierte Kopien bleiben erhalten, nicht verfügbare Ordner werden pausiert.

## Entwicklerschnittstelle

Die Provider-Abstraktion liegt unter `src/core/sync`. LAN-Suche und Kopplung sind in `src/core/sync/lan_discovery.py` implementiert; Veröffentlichung und Import des LAN-Index liegen unter `src/core/catalog`.

Relevante Routen:

- `GET /sync/status`, `GET /sync/speed`, `GET /sync/providers`
- `GET /sync/providers/iroh/channels`
- `GET` und `POST /lan/games` für Inventar, Freigaben und Kopplung
- `GET /party/status`, `GET /party/events` (Server-Sent Events) und `POST /party/action` mit `{ "type": "<bereich>.<aktion>", "payload": {} }` für die LAN-Party-Verbindung. Der Code liegt unter `src/core/party`. Auf dem Server handeln diese Routen als Admin-Client; auf einem Client laufen sie über das Relay zu `/party/v1/events` und `/party/v1/actions` des Servers. Eingebaute Aktionen sind `party.ping`, `presence.list`, `identity.set_nickname` und `identity.revoke` (nur Server), dazu `chat.send`, `chat.history`, `chat.delete`, `chat.mute` und `announcement.send` (die letzten drei nur Server), die `chat.message`, `chat.deleted`, `chat.muted` und `announcement.posted` veröffentlichen, sowie `activity.set` (veröffentlicht `activity.updated`; `presence.list` enthält die `activity` jedes Teilnehmers). Abstimmungen nutzen `vote.start|cast|close|cancel|state` und `ready.start|respond|cancel` (Ereignisse `vote.started|updated|closed|cancelled`, `ready.started|updated|finished`). Die Kasse nutzt `tally.*`-Aktionen (Ereignis `tally.changed`). Der Spielplan nutzt `schedule.state|settings|add|update|remove|shift|install_report` (Ereignisse `schedule.changed|reminder|started|install`; außer `state` und `install_report` brauchen alle Admin-Rechte), die lokale Aktion `local.schedule_install` (meldet den Installationsstand dieses Geräts für die geplanten Spiele) und `GET /party/schedule.ics`. Die Essensbestellung nutzt `food.*`-Aktionen (Ereignisse `food.changed`, `food.status`, `food.notice`) sowie binäre Routen: lokal `POST /party/upload/flyers[?replace=<id>]`, am LAN-Listener `/party/v1/upload/flyers` (8 MB, Typprüfung anhand der Dateisignatur) und `GET /party/files/flyers/<id>` (LAN: `/party/v1/files/flyers/<id>`). Die rein lokalen Aktionen `local.share_activity`, `local.join` und `local.ready_respond` (ergänzt den Installationsstatus dieses Geräts) erreichen den Server nie in dieser Form. Funktionen registrieren eigene Aktionen mit `PartyService.register_action`; das Frontend abonniert Ereignisse mit `onPartyEvent(type, handler)`. Minispiele nutzen einen eigenen Kanal, damit ihre häufigen Updates Chat und Bestellungen nie aufhalten: Sie registrieren sich mit `PartyService.register_game_action` (eigenes Anfragelimit, 40 statt 20 pro Sekunde und Gerät), veröffentlichen auf `PartyService.game_bus` (256 Ereignisse), und Clients empfangen sie über `/party/v1/games` und lokal `GET /party/game-events`; nach einer Lücke sendet der Spiele-Stream `games.resync` statt `party.resync`. Seit LLNG-415 laufen die Minispiele auf jeder Strecke über WebSockets, belegen also keine der sechs Verbindungen des Browsers zum Launcher, und alle Aktionen und Ereignisse teilen sich eine Verbindung: Das Fenster spricht mit seinem Launcher über `GET /party/ws` (Anfragen `{id, type, payload}`, Antworten `{reply, result}`, Ereignisse `{event, id, data}`, Fortsetzen mit `?last=<Ereignis-ID>`; darüber laufen auch die übrigen Party-Aktionen des Fensters), und Launcher sprechen mit dem Server oder einem Gerät, das ein Spiel hostet, über `GET /party/v1/games/ws` innerhalb der maskierten LAN-Verbindung (eine für einen anderen Spieler weitergeleitete Aktion trägt dessen Ticket als `token`). Ein Fenster, dessen Socket dreimal hintereinander scheitert, bezieht Spielereignisse wieder über `GET /party/game-events` und sendet Aktionen mit `POST /party/action`; ein Launcher, dessen Gegenstelle den Socket-Pfad nicht kennt (ältere Version), nutzt fünf Minuten lang den Stream und HTTP-Aktionen.
- `POST /platform/resilio-network-mode` mit `{ "mode": "lan" | "internet" }`
- `POST /platform/iroh-network-mode` mit `{ "mode": "lan" | "internet" }`

Provider-Pfade und Verbindungseinstellungen lassen sich in `config/core.json` überschreiben. Ein Programmpfad, der in den mitgelieferten Ordner der anderen Plattform zeigt (`vendor/bin/linux-x64/` unter Windows, `vendor/bin/windows-amd64/` unter Linux), wird ignoriert; Updatepakete dienen beiden Plattformen und nennen daher keine Programmpfade. Die Schlüssel für LLNG Share sind `share_binary_path`, `share_state_dir`, `share_log_path`, `share_listen_port` und `share_network` (`n0` oder `mdns`); `lan_mode` wählt Client- oder Serververhalten. Zu Resilio gehören `sync_binary_path`, `sync_config_path`, `sync_api_url`, `sync_api_key` und `sync_license_key_path`. Umgebungsvariablen sind in der Beispielkonfiguration und im Release-Werkzeug dokumentiert.

Unter Windows übergibt LLNG Resilio den absoluten `sync_config_path`. Die Paketkonfiguration liegt unter `config/resilio/config.json`, während Resilio mit dem Installationsordner als Arbeitsverzeichnis startet. Nur `config.json` zu übergeben ließe Resilio daher im falschen Ordner suchen.

Vor dem Resilio-Start löst LLNG `storage_path` und `pid_file` zum Installationsordner auf, legt ihre Elternordner an und schreibt beide absoluten Pfade in die Laufzeitkonfiguration. Damit funktionieren auch Windows-Installationen, bei denen der Installer leere `data/sync`-Ordner nicht übernimmt.

Unter Linux übertragen Installer und erhöhter Verzeichniswechsel-Updater `config/resilio/` samt Inhalt an das LLNG-Benutzerkonto und geben diesem Schreibrechte. Resilio speichert `config.json`, indem es eine temporäre Datei daneben anlegt und das Original atomar ersetzt. Dafür braucht es zusätzlich zum Schreibrecht auf der JSON-Datei auch Schreibrechte auf dem Ordner.


### Bibliotheksordner ändern

Die Titel werden sofort neu eingelesen; ein Neustart ist nicht nötig. LLNG beendet die Synchronisationen des alten Ordners (in LLNG Share und Resilio) und legt die Provider-Ordner (zum Beispiel `ng_provider` und der Ordner des Legacy-Providers) im neuen Ordner an und synchronisiert sie. Alles andere wird so genutzt, wie es im neuen Ordner liegt: Auch laufende Downloads und Updates starten dort nicht von selbst. **Spiele erneut zu Sync hinzufügen** nimmt Spiele mit vorhandenem Download wieder auf. Dateien werden weder verschoben noch gelöscht; wer die Bibliothek mitnehmen will, verschiebt sie vor dem Ändern des Pfads. Ein LLNG-Share-Kanal hat immer nur einen Ordner.
