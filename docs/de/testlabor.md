# Lokales Testlabor

Das Testlabor startet mehrere LLNG-Instanzen auf einem Entwicklungsrechner, damit der saubere Smoke-Test und LAN-Debugging ohne echte Hardware funktionieren. Es liegt in `tools/lab/` und legt nur Ressourcen mit dem Namen `llng-lab` an (Compose-Projekt, Docker-Netz, Images `llng-lab-linux:*`). Andere Compose-Projekte oder virtuelle Maschinen fasst es nie an, insbesondere keine produktive WinBoat-Instanz.

## Aufbau

| Instanz | Adresse im Labornetz | Oberfläche auf dem Host |
| --- | --- | --- |
| `server` (Debian 13, LAN-Server) | 10.77.0.10 | http://127.0.0.1:18081 |
| `client-debian` (Debian 13) | 10.77.0.11 | http://127.0.0.1:18082 |
| `client-ubuntu` (Ubuntu 24.04) | 10.77.0.12 | http://127.0.0.1:18083 |
| Windows-VM (geplant, libvirt) | 10.77.0.50 | RDP / virt-manager |

Alle Instanzen hängen an der Docker-Bridge `llnglab0` (10.77.0.0/24). LAN-Suche per Broadcast, Kopplung, Party-Kanal und Ouisync funktionieren dadurch wie in einem echten LAN. Das gebündelte Ouisync braucht glibc 2.39 oder neuer; beide Images erfüllen das. Die Launcher-API antwortet nur Loopback-Clients; in jedem Container leitet `socat` den veröffentlichten Port auf `127.0.0.1:18080` weiter, und der Host veröffentlicht ihn nur auf `127.0.0.1`.

Der Host hängt selbst an der Bridge (10.77.0.1). Ein auf dem Host laufender LAN-Server erscheint deshalb in der Serversuche des Labors; der Smoke-Test verwendet nur den Laborserver. Um den Host ganz auszublenden, in der Host-Firewall die LLNG-Ports auf `llnglab0` sperren.

## Modi

- `install` (Standard): Jeder Container installiert `dist/linux/installer/lanlauncherng-installer.tar.gz` mit `install.sh` wie ein frischer Rechner und startet den Launcher als unprivilegierter Nutzer `player`. Für den sauberen Smoke-Test.
- `dev`: Jeder Container startet die Quellen des Repositorys (schreibgeschützt unter `/src` eingebunden) mit containerlokalen Daten. Für Codeänderungen den Container neu starten.

## Befehle

```bash
tools/lab/lab.sh build          # Linux-Installer + Labor-Images
tools/lab/lab.sh up [--dev]     # starten
tools/lab/lab.sh reset [--dev]  # Zustand aller Instanzen verwerfen und sauber starten
tools/lab/lab.sh smoke          # Reset (install-Modus) und sauberer Smoke-Test
tools/lab/lab.sh status         # Versionen und Oberflächen-Adressen
tools/lab/lab.sh logs client-ubuntu
tools/lab/lab.sh shell server   # Root-Shell (strace, ss, ip sind installiert)
tools/lab/lab.sh down
```

Nach Codeänderungen vor einem Test im `install`-Modus erneut `build` ausführen.

## Sauberer Smoke-Test

`tools/lab/smoke.py` nutzt nur die Standardbibliothek und die lokale Launcher-API. Er prüft:

1. Health und Version aller Instanzen,
2. LAN-Server-Rolle und Nicknames,
3. Serversuche und Kopplung mit einem frischen Kopplungscode,
4. die Party-Verbindung beider Clients,
5. Chat-Zustellung in jede Richtung (mit Laufzeit pro Richtung),
6. Wiederverbindung und Zustellung nach einem Server-Neustart,
7. Zustellung einer Nachricht, die gesendet wurde, während das Netz eines Clients getrennt war (`--outage-seconds`, Standard 20).

Ein fehlschlagender Schritt nennt den Grund und endet mit Status 1. Verbindungswechsel der Party werden auf INFO-Ebene protokolliert (`party_relay_state` auf Clients, `party_stream_opened`/`party_stream_closed` auf dem Server); der Smoke-Test schaltet INFO ein.
