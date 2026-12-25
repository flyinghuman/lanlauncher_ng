# Beamer-Ansicht

Die Beamer-Ansicht ist eine Webseite, die der LLNG-Server ausliefert: für Beamer, Fernseher oder einen Bildschirm am Eingang. Am Anzeigegerät braucht es nur einen Browser (Laptop, Raspberry Pi, Android-TV-Stick), kein LLNG und keine Kopplung.

![Beamer-Ansicht mit Abstimmung, Chat und Jukebox](../assets/screenshots/de/beamer.webp)

## Einschalten

1. Auf dem Server unter **Einstellungen → LAN-Server** im Abschnitt LAN-Party **Beamer-Ansicht (Beamer, Fernseher)** anhaken; das gilt sofort. Bei einem Headless-Server geht das am Admin-Client bei den Server-Einstellungen.
2. Die angezeigte Adresse (`http://<Server>:28387/`) im Browser des Anzeigegeräts öffnen und auf Vollbild schalten.

Die Sprache folgt dem Browser; die Einstellung **Sprache der Beamer-Ansicht** oder `?lang=de` an der Adresse legen sie fest.

!!! warning "Offen im LAN"
    Die Seite hat keine Anmeldung. Jeder im LAN kann dort den Chat, die Spielernamen, den Spielplan und das laufende Lied sehen. Sie ist deshalb ausgeschaltet, bis du sie einschaltest. Kennungen und Adressen der Geräte sowie Essensbestellungen werden nicht ausgeliefert.

## Was angezeigt wird

- Oben der Name des Servers, ob die Essensbestellung offen ist, und die Uhrzeit des Servers.
- In der Mitte im Wechsel (etwa alle 15 Sekunden): Spielplan, gerade gespielte Spiele, Turniere, Abstimmung und Bereit-Check. Leere Seiten fallen weg; eine neue Abstimmung erscheint sofort und bleibt länger stehen. Ein Balken auf der Linie über der Fußzeile zeigt, wann die nächste Seite kommt; gibt es nur eine Seite, fehlt er.
- Rechts der Chat, unten das laufende Lied und die nächsten Wünsche.
- Neue Ankündigungen erscheinen für 15 Sekunden bildschirmfüllend.

## Musik über den Beamer

Unten rechts steht der Name des Geräts, zum Beispiel **Beamer 3fa2**. Wähle ihn als Admin im Tab **Jukebox** bei **Abspielen auf**. Nur dieses Gerät erhält den Ton.

Browser spielen Ton meist erst nach einer Berührung ab. Dann erscheint **Ton einschalten**: einmal antippen oder die OK-Taste der Fernbedienung drücken. Lautstärke und Pause steuerst du wie gewohnt in der Jukebox. Welche Formate laufen, hängt vom Browser ab.

## Fehlersuche

- **Seite nicht erreichbar:** Die Firewall des Servers muss eingehendes TCP `28387` zulassen (die Installer richten das ein).
- **„Port 28387 ist belegt“:** Ein anderes Programm auf dem Server nutzt den Port.
- **Name fehlt in der Jukebox:** Die Seite muss geöffnet und sichtbar sein; Geräte verschwinden etwa 10 Sekunden nach dem Schließen.
