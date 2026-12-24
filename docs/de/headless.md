# LLNG Headless

LLNG Headless führt die Serverdienste einer LAN-Party (LAN-Party-Server, Katalog und Spiele-Sync, geteilte Dateien, Turniere, Spielplan) auf einem Rechner **ohne Bildschirm** aus: einem kleinen Server, einer virtuellen Maschine, einem Rechner im Schrank. Er hat kein Fenster und keinen Spieler und erscheint deshalb nicht in der Spielerliste, im Sitzplan, in Turnieren oder anderen Party-Funktionen. Konfiguriert wird er mit dem Admin-Kennwort von einem normalen LLNG-Client.

## Benötigte Pakete (Linux)

| Paket | Wofür |
| --- | --- |
| `python3` (mit `venv`-Modul, getestet mit 3.13) | Pflicht: LLNG läuft in einer eigenen Umgebung `.venv-runtime-lin`; weitere Python-Pakete sind nicht nötig. |
| `tar`, `systemd`, `sudo` (oder eine root-Anmeldung) | Pflicht: Auspacken, Dienst, Einrichtung. |
| `unrar` | Nur für `.rar`-Archive älterer Spielepakete. Unter Debian liegt es in `non-free` (`unrar-free` ersetzt es nicht). |
| `unzip` | Empfohlen für Updates; ohne `unzip` entpackt der Headless-Updater mit Python. |
| `python3-venv`, `python3-pip` | Nicht nötig. |

Ein Terminal-Emulator, Wine und Proton werden nur gebraucht, um auf einem Rechner mit Oberfläche Spiele zu starten, nicht für den Server. Der Hinweis `runtime_dependency_hint` im Journal ist ein fester Text und kein Fehler. Die Programme für LLNG Share und Netzwerk-Boot sind im Paket enthalten.

## Installation Schritt für Schritt (Debian 13, x86-64)

1. **Pakete installieren.**

   ```bash
   sudo apt-get update
   sudo apt-get install python3 unzip
   ```

2. **Optional `unrar` installieren.** Dafür die Paketquelle `non-free` ergänzen, als neue Datei `/etc/apt/sources.list.d/debian-nonfree.sources`:

   ```text
   Types: deb
   URIs: http://deb.debian.org/debian
   Suites: trixie trixie-updates
   Components: non-free
   Signed-By: /usr/share/keyrings/debian-archive-keyring.pgp

   Types: deb
   URIs: http://security.debian.org/debian-security
   Suites: trixie-security
   Components: non-free
   Signed-By: /usr/share/keyrings/debian-archive-keyring.pgp
   ```

   ```bash
   sudo apt-get update
   sudo apt-get install unrar
   ```

3. **LLNG herunterladen** und als normaler Benutzer auspacken (nicht mit `sudo`, sonst übernimmt das Archiv seine weit offenen Dateirechte). Von der [Release-Seite](https://github.com/flyinghuman/lanlauncher_ng/releases) die Datei `lanlauncherng-installer-<Version>-linux-x64.tar.gz` und `SHA256SUMS.txt` laden.

   ```bash
   sha256sum -c SHA256SUMS.txt --ignore-missing
   tar -xzf lanlauncherng-installer-<Version>-linux-x64.tar.gz
   ```

4. **Programm installieren** (nach `/opt/lanlauncherng`; die Warnung zu `rslsync` betrifft nur den Resilio-Modus):

   ```bash
   sudo ./lanlauncherng-installer/install.sh
   ```

5. **Dienst einrichten.** `/srv/lan` ist der Bibliotheksordner und braucht Platz für die Spiele:

   ```bash
   sudo /opt/lanlauncherng/app/tools/scripts/install-headless.sh --library /srv/lan --nickname "LAN-Box"
   ```

6. **Firewall öffnen**, falls eine aktiv ist, zum Beispiel mit `ufw`:

   ```bash
   sudo ufw allow 28384/udp
   sudo ufw allow 28385/tcp
   sudo ufw allow 4433/udp
   sudo ufw allow 28386/udp
   sudo ufw allow 28387/tcp
   # Für den Netzwerk-Boot zusätzlich:
   sudo ufw allow 67/udp
   sudo ufw allow 69/udp
   sudo ufw allow 4011/udp
   sudo ufw allow 53
   sudo ufw allow 28390/tcp
   ```

7. **Prüfen.** Der Dienst muss `active` und `enabled` sein, die lokale Seite antwortet mit `200`:

   ```bash
   systemctl is-active llng-headless
   systemctl is-enabled llng-headless
   python3 -c "import urllib.request as u; print(u.urlopen('http://127.0.0.1:18080/').status)"
   sudo journalctl -u llng-headless -n 50
   ```

8. **Freigabecode und Admin-Kennwort lesen:**

   ```bash
   sudo cat /opt/lanlauncherng/data/lan/headless/server-code.txt
   sudo cat /opt/lanlauncherng/data/lan/headless/admin-password.txt
   ```

9. **Client koppeln.** Am Client unter **Einstellungen → Netzwerk & LAN** den Launcher-Modus **Client** speichern, **LAN-Server suchen** wählen, den Server auswählen, den Freigabecode eingeben und **Mit Server verbinden** wählen. Ein Headless-Server verlangt den Code, auch wenn er der einzige im Netz ist. Soll das entfallen, installiere den Dienst mit `install-headless.sh --open-pairing` oder schalte es später als angemeldeter Admin am Client ein (**Einstellungen → Netzwerk & LAN**). Dann kann jedes Gerät im Netz ohne Code koppeln.

10. **Admin-Kennwort ändern.** Am gekoppelten Client im Bereich **LAN-Party-Admin** mit dem Start-Kennwort anmelden und ein eigenes setzen.

## Aktualisieren (Linux, ab Version 0.8.054)

Ein Headless-Server hat keinen Knopf **App stoppen**; `systemctl stop` und `restart` spielen deshalb kein Update ein. Dafür gibt es diesen Befehl:

```bash
sudo /opt/lanlauncherng/app/tools/scripts/update-headless.sh --check   # nur prüfen
sudo /opt/lanlauncherng/app/tools/scripts/update-headless.sh           # einspielen
```

- **Quelle:** das signierte Paket im Update-Kanal der Bibliothek (`<Bibliothek>/ng_provider/update/`). Mit `--manifest <Pfad>/update-manifest.json` lässt sich ein anderes angeben; das Paket muss daneben liegen.
- **Prüfung:** Signatur, Prüfsumme und eine höhere Version, bevor der Dienst gestoppt wird. Ist nichts Neues oder das Paket noch nicht vollständig da, läuft der Server weiter.
- **Rückfall:** Läuft und antwortet die neue Version nicht, kommt die vorige samt ihrer Daten zurück.
- **Ablage:** Arbeitsdaten und die letzte Sicherung liegen in `/opt/.llng-headless-update` (nur root).

Der Befehl läuft nur, wenn du ihn aufrufst; ein Zeitplan wird nicht angelegt.

### Aktualisieren aus einem Admin-Client

Ein Client mit Admin-Anmeldung zeigt unter **Einstellungen → LAN-Server** die Version des Servers. Liegt im Update-Kanal eine neuere, erscheint dort **Jetzt Update auf Server installieren**, und ein Info-Zeichen markiert den Reiter **Einstellungen** und die Kategorie **LAN-Server**. Der Server startet dabei neu; schlägt das Update fehl, behält er seine Version.

Der Dienst selbst hat dafür keine Rechte: Er legt nur eine Anforderungsdatei ab, worauf systemd (`llng-headless-update.path`) den Befehl von oben als root startet. Version und Paket kommen ausschließlich aus dem signierten Manifest. Neue Installationen richten das mit `install-headless.sh` ein. Bei vorhandenen Servern ist nach dem Update auf diese Version einmal nötig:

```bash
sudo /opt/lanlauncherng/app/tools/scripts/install-headless.sh --update-button
```

## Start

```bash
run.sh --headless --library /srv/lan --nickname "LAN-Box"
```

| Option | Bedeutung |
| --- | --- |
| `--headless` | Kein Fenster und kein Browser; der Server-Modus wird automatisch gesetzt (auch `LLNG_HEADLESS=1`). |
| `--library <Ordner>` | Der Bibliotheksordner (der LAN-Ordner). Er steht danach in den Einstellungen; spätere Starts behalten ihn (auch `LLNG_HEADLESS_LIBRARY`). |
| `--nickname <Name>` | Der Name des Servers in der LAN-Party; Vorgabe `LLNG <Rechnername>` (auch `LLNG_HEADLESS_NICKNAME`). |

Es gibt keinen Willkommens-Assistenten: Bibliothek, Name und Server-Modus kommen aus den Optionen.

## Start beim Booten (Linux, systemd)

```bash
sudo /opt/lanlauncherng/app/tools/scripts/install-headless.sh --library /srv/lan --nickname "LAN-Box"
```

Das Skript legt einen Dienstbenutzer (`llng`) an, schreibt `/etc/systemd/system/llng-headless.service` (Neustart bei Fehlern, Start nach dem Netzwerk), aktiviert und startet ihn. `--print-unit` zeigt die Unit, ohne etwas zu installieren, `--uninstall` entfernt den Dienst (Daten und Benutzer bleiben). Die Ports der LAN-Party (`28384/udp`, `28385/tcp`, `4433/udp`, `28386/udp`, `28387/tcp`) müssen in der Firewall offen sein.

Unter Windows funktioniert `--headless` ohne Dienst; ein Start beim Booten gibt es dort noch nicht.

## Servercode und Admin-Kennwort

Ein Client koppelt sich mit dem **Freigabecode** (vier Ziffern, drei Tage gültig, wird automatisch erneuert). Am Headless-Server sitzt niemand, deshalb schreibt er beide Werte dorthin, wo ein Administrator sie findet:

| Was | Wo |
| --- | --- |
| Freigabecode | Das Journal (`journalctl -u llng-headless \| grep headless_server_code`) und `data/lan/headless/server-code.txt` |
| Start-Kennwort des Admins | `data/lan/headless/admin-password.txt` (einmal angelegt, nur für den Dienstbenutzer lesbar); das Journal nennt nur die Datei |

Auf einem Client mit dem Start-Kennwort anmelden (Einstellungen, Netzwerk & LAN, LAN-Party-Admin) und dort ein eigenes Kennwort setzen. Ein vorhandenes Admin-Kennwort wird nie ersetzt.

## Musik (Jukebox)

Ein Headless-Server hat keine Lautsprecher. Im Tab **Jukebox** drückt ein Client **Hier abspielen** (oder ein Admin wählt unter **Abspielen auf** ein Gerät); dieses Gerät holt die Lieder vom Server und spielt sie ab, solange sein Launcher-Fenster offen ist. Ohne gewähltes Gerät spielt nichts, und der Tab sagt das.

## Netzwerk-Boot

Netzwerk-Boot läuft auf einem Headless-Server wie auf jedem Linux-Server. Die systemd-Unit gibt dem Dienst die drei Netzwerkrechte, die `dnsmasq` braucht (Ambient Capabilities), sodass kein Passwortdialog nötig ist. Ein als Admin angemeldeter Client sieht **Tools → Netzwerk-Boot** mit denselben Einstellungen, Start/Stopp, Vergaben, DNS-Einträgen und der Konsole wie der Server selbst. Das Abbild lädt der Server selbst: **Auf den Server herunterladen**. Netzwerkdienste erlauben (`pkexec`) bleibt eine lokale Aktion. DNS, der eigene DHCP-Server und ein gewähltes Abbild starten standardmäßig mit dem Dienst (**Automatisch mit dem Server starten**), DNS und DHCP auch ohne Abbild.

## Vom Client aus konfigurieren

Ein Client, der als Admin an einem Headless-Server angemeldet ist, bedient diesen Server (ab Version 0.8.054 auf Server und Client):

| Ort am Client | Was du am Server änderst |
| --- | --- |
| **Einstellungen → LAN-Server** | LAN-Titel und Links, eigene Spiele freigeben und beschreiben, ausgeblendete Spiele, Kinderliste, Admin- und Food-Admin-Kennwort, Dateiablage (Ordner und Grenzen), Name, Bibliotheksordner und Sync-Optionen |
| **Einstellungen → LAN-Server → Spiele auf dem Server** | Spiele auf den Server herunterladen oder den Download stoppen |
| **Einstellungen → Netzwerk & LAN** | Freigabecode anzeigen oder erneuern, Koppeln ohne Code |
| **Tools → Netzwerk-Boot** | Abbild auf den Server herunterladen, DHCP (auch als eigener DHCP-Server) und DNS mit eigenen Einträgen einrichten, starten, vergebene Adressen sehen, DHCP-, DNS- und TFTP-Meldungen in der Konsole mitlesen. Der Server braucht dafür Zugriff auf den Katalog, sonst gibt es kein Abbild zur Auswahl. |

Die Liste der verfügbaren Spiele folgt dem Katalog des Servers: ändert er sich, erscheint die neue Liste am Client nach wenigen Sekunden, noch nicht gespeicherte Haken bleiben.

Ein neues Admin-Kennwort beendet alle anderen Anmeldungen; wer es ändert, bleibt angemeldet. Aus der Ferne lässt es sich nicht entfernen. `admin-password.txt` enthält nur das Startkennwort und gilt nach einer Änderung nicht mehr. Die Fernsteuerung gibt es nur bei Headless-Servern; ein Server mit Fenster wird an seinem eigenen Bildschirm bedient. Die lokale API des Servers wird nie ins LAN geöffnet, weitergereicht werden nur die genannten Funktionen.

Name und Bibliotheksordner aus der systemd-Unit gelten beim ersten Start und wenn du sie in der Unit änderst. Änderungen vom Client bleiben sonst über Neustarts erhalten.

![Servereinstellungen eines Headless-Servers](../assets/screenshots/de/settings-headless.webp)
