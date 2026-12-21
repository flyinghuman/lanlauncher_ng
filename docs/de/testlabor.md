# Lokales Testlabor

Das Testlabor startet mehrere LLNG-Instanzen auf einem Entwicklungsrechner, damit der saubere Smoke-Test und LAN-Debugging ohne echte Hardware funktionieren. Es liegt in `tools/lab/` und legt nur Ressourcen mit dem Namen `llng-lab` an (Compose-Projekt, Docker-Netz, Images `llng-lab-linux:*`). Andere Compose-Projekte oder virtuelle Maschinen fasst es nie an, insbesondere keine produktive WinBoat-Instanz.

## Aufbau

| Instanz | Adresse im Labornetz | Oberfläche auf dem Host |
| --- | --- | --- |
| `server` (Debian 13, LAN-Server) | 10.77.0.10 | http://127.0.0.1:18081 |
| `client-debian` (Debian 13) | 10.77.0.11 | http://127.0.0.1:18082 |
| `client-ubuntu` (Ubuntu 24.04) | 10.77.0.12 | http://127.0.0.1:18083 |
| `client-windows` (Windows 11 Enterprise Evaluation, Deutsch, libvirt-VM) | 10.77.0.50 (DHCP) | http://127.0.0.1:18084 über `windows/vm.sh tunnel` |
| `client-windows10` (Windows 10 22H2, Deutsch, libvirt-VM, optional) | 10.77.0.51 (DHCP) | http://127.0.0.1:18085 über `LLNG_LAB_WINDOWS=win10 windows/vm.sh tunnel` |

Alle Instanzen hängen an der Docker-Bridge `llnglab0` (10.77.0.0/24). LAN-Suche per Broadcast, Kopplung, Party-Kanal und LLNG Share funktionieren dadurch wie in einem echten LAN. Das gebündelte LLNG Share braucht glibc 2.36 oder neuer; beide Images erfüllen das. Die Launcher-API antwortet nur Loopback-Clients; in jedem Container leitet `socat` den veröffentlichten Port auf `127.0.0.1:18080` weiter, und der Host veröffentlicht ihn nur auf `127.0.0.1`.

Der Host hängt selbst an der Bridge (10.77.0.1). Ein auf dem Host laufender LAN-Server erscheint deshalb in der Serversuche des Labors; der Smoke-Test verwendet nur den Laborserver. Um den Host ganz auszublenden, in der Host-Firewall die LLNG-Ports auf `llnglab0` sperren.

Der Arbeitsspeicher ist begrenzt, damit das Labor den Host nicht auslastet: jeder Container bekommt höchstens 2 GiB einschließlich Swap (`LLNG_LAB_MEM_LIMIT`, zum Beispiel `LLNG_LAB_MEM_LIMIT=4g tools/lab/lab.sh up`), die Windows-VM 4 GiB (`LLNG_LAB_WIN_RAM_GIB`). Überschreitet ein Container seine Grenze, wird der Prozess beendet, statt den Host in den Swap zu drängen; `tools/lab/lab.sh status` und `docker stats` zeigen den Verbrauch.

## Modi

- `install` (Standard): Jeder Container installiert `dist/linux/installer/lanlauncherng-installer.tar.gz` mit `install.sh` wie ein frischer Rechner und startet den Launcher als unprivilegierter Nutzer `player`. Für den sauberen Smoke-Test.
- `dev`: Jeder Container startet die Quellen des Repositorys (schreibgeschützt unter `/src` eingebunden) mit containerlokalen Daten. Für Codeänderungen den Container neu starten.

## Befehle

```bash
tools/lab/lab.sh build          # Linux-Installer + Labor-Images
tools/lab/lab.sh up [--dev]     # starten
tools/lab/lab.sh reset [--dev]  # Zustand aller Instanzen verwerfen und sauber starten
tools/lab/lab.sh smoke [--windows]  # Reset (install-Modus) und sauberer Smoke-Test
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

## Windows-Client

Voraussetzungen auf dem Host: `qemu-desktop`, `edk2-ovmf`, ein laufender `libvirtd` und Mitgliedschaft in der Gruppe `libvirt`.

1. `tools/lab/windows/build-base.sh` erzeugt einmalig das Basisimage. Ein eigener Container `llng-lab-win-install` (dockur/windows, eigener Speicher unter `~/llng-lab/windows/install`) lädt Windows 11 Enterprise Evaluation und installiert es unbeaufsichtigt. Das OEM-Skript `windows/oem/setup-lab.ps1` aktiviert OpenSSH mit dem Schlüssel `~/.ssh/llng_lab_ed25519`, dauerhafte automatische Anmeldung von `player` (Passwort `llng-lab`), schaltet BitLocker, Standby und erzwungene Update-Neustarts ab, stuft Netzwerke als privat ein und fährt herunter. Die Platte wird zu `~/llng-lab/windows/base.qcow2` (schreibgeschützt). Die Evaluation läuft nach 90 Tagen ab; dann das Basisimage löschen und das Skript erneut ausführen.
2. `tools/lab/windows/vm.sh reset` startet die libvirt-Domain `llng-lab-win` aus einer frischen Wegwerf-Kopie `run.qcow2` an der Bridge `llnglab0`; der DHCP-Dienst des Labors (`dhcp`, 10.77.0.2) vergibt 10.77.0.50. Beim nächsten `reset` sind alle Änderungen verworfen. `vm.sh` gibt dem QEMU-Nutzer per ACL nur das Durchqueren der Ordner bis zu den Images frei.
3. `tools/lab/windows/deploy.sh [setup.exe]` kopiert das Windows-Setup (Standard `dist/windows/installer/lanlauncherng-setup-<VERSION>.exe`) in die VM, installiert es still mit Desktop-Symbol, legt `C:\LAN` an und startet LLNG über eine Anmeldeaufgabe in der interaktiven Sitzung.
4. `tools/lab/windows/vm.sh tunnel` leitet die nur lokal erreichbare Launcher-API der VM auf `127.0.0.1:18084` weiter.

`tools/lab/lab.sh smoke --windows` führt alle vier Schritte aus und bezieht den Windows-Client in jede Chat-Prüfung ein. Nach Codeänderungen das Windows-Setup mit `pwsh tools/scripts/build-installer-windows.ps1 -PackageRoot dist/windows/lanlauncherng` neu bauen.

Mit der VM arbeiten: virt-manager (`vm.sh console`), RDP (`xfreerdp3 /v:10.77.0.50 /u:player`) oder SSH (`vm.sh ssh`). Im Basis-Image ist die Benutzerkontensteuerung abgeschaltet, alles läuft mit Administratorrechten; für Tests, die von Rechten abhängen (Selbst-Update unter `Programme`, Firewall-Einrichtung), `EnableLUA` unter `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System` auf 1 setzen und neu starten (`ConsentPromptBehaviorAdmin` 0 bestätigt Abfragen ohne Klick). Das Labor startet, stoppt oder verändert den WinBoat-Container und seinen Speicher nie.

### Windows-10-Variante

Mit `LLNG_LAB_WINDOWS=win10` arbeiten `windows/vm.sh`, `windows/build-base.sh` und `windows/deploy.sh` an einer zweiten VM (libvirt-Domain `llng-lab-win10`, MAC ...:51, Adresse 10.77.0.51, Dateien unter `~/llng-lab/windows/win10`). Ohne die Variable gilt wie bisher alles der Windows-11-VM. Beide VMs teilen sich Bridge und DHCP-Dienst des Labors; nur die gerade getestete starten (`lab.sh up` startet `dhcp` mit dem zweiten Adresseintrag neu).

1. `LLNG_LAB_WINDOWS=win10 LLNG_LAB_WIN10_ISO=<Pfad zur deutschen Windows-10-22H2-x64-ISO> tools/lab/windows/build-base.sh` installiert sie unbeaufsichtigt nach demselben dockur/windows-Verfahren (`llng-lab-win10-install`, Ansicht unter `http://127.0.0.1:18007`) und mit demselben OEM-Skript (Benutzer `player`, Passwort `llng-lab`, automatische Anmeldung, OpenSSH, kein BitLocker, private Netzwerke). Windows 10 braucht weder TPM noch Secure Boot. Ergebnis ist `base.qcow2` im Ordner win10; anders als die Windows-11-Evaluation läuft die Installation nicht von selbst ab, ist aber nicht lizenziert.
2. `LLNG_LAB_WINDOWS=win10 tools/lab/windows/vm.sh reset|start|stop|status|wait|ssh|tunnel|destroy` und `LLNG_LAB_WINDOWS=win10 tools/lab/windows/deploy.sh [setup.exe]` verhalten sich wie bei Windows 11 (Tunnel auf Port 18085).
3. WebView2: Das native Launcher-Fenster `llng-window.exe` braucht die Evergreen-WebView2-Runtime; ohne sie weicht der Launcher auf ein Browser-App-Fenster aus. Das schlichte Basisimage bleibt unverändert, damit beide Fälle testbar sind. `LLNG_LAB_WINDOWS=win10 tools/lab/windows/vm.sh webview2` zeigt, ob die Runtime in der laufenden VM vorhanden ist. `... vm.sh webview2-image` (braucht Internet in der VM) setzt die VM zurück, installiert die Runtime still und legt `base-webview2.qcow2` an; `LLNG_LAB_BASE=webview2 ... vm.sh reset` startet dann daraus. Die Variable funktioniert auch für Windows 11.

## Netzwerk-Boot-Test

`tools/lab/pxe/smoke.sh [--image <Ordner>] [--firmware bios|uefi|both] [--full-dhcp] [--dirty]` bootet eine VM ohne Betriebssystem vom echten Netboot-Dienst ([Netzwerk-Boot](netboot.md)), einmal mit BIOS und einmal mit UEFI (`LLNG_LAB_PXE_FIRMWARE=bios|uefi` für `tools/lab/pxe/vm.sh`). Nötig sind ein gebautes Abbild (`tools/netboot/build.sh`, standardmäßig der neueste Ordner in `dist/netboot`), Docker und libvirt wie beim Windows-Client.

- Der Compose-Dienst `netboot` (Profil `pxe`, 10.77.0.3, nur vom Test gestartet) führt `NetbootService` aus dem Repository aus (`tools/lab/pxe/serve.py`) und schreibt seinen Zustand für den Test. Das Lab-DHCP bleibt zuständig (proxyDHCP); mit `--full-dhcp` wird das Lab-DHCP gestoppt und der Netboot-Dienst vergibt Adressen und DNS. Vorher prüft der Test, dass der Dienst sein eigenes DHCP neben dem laufenden Lab-DHCP verweigert.
- `tools/lab/pxe/vm.sh` legt die libvirt-Domains `llng-lab-pxe-bios` (10.77.0.52) und `llng-lab-pxe-uefi` (10.77.0.53) an der Bridge `llnglab0` an und erzeugt die Datenplatte: NTFS, Label `LANDISK`, Ordner `LAN\ng_provider` (`--dirty` lässt das Volume schmutzig). `vm.sh exec '<Befehl>'` führt einen Befehl im Gast über den Gast-Agenten aus; `shot <Datei>` speichert einen Screenshot.
- Der Test prüft: Lader, Kernel und Abbild werden geholt; das System läuft aus dem Abbild; die Platte ist unter ihrem Label eingebunden; der LAN-Ordner ist die Bibliothek; die Einstellungsdatei liegt auf der Platte; LLNG antwortet; nach einem Neustart ist eine zuvor geschriebene Datei noch da und das Abbild kommt von der Platte (kein zweiter Download). Eine echte Grafikkarte lässt sich nur auf Hardware testen.
