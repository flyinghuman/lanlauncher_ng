# Netzwerk-Boot (PXE / iPXE)

LLNG kann ein fertiges Linux-Spielsystem über das Netzwerk booten, damit alle Spieler die gleichen Voraussetzungen haben: Alle Treiber (Netzwerk, Sound, Nvidia-, AMD- und Intel-Grafik), Wine, Proton und LANLauncherNG sind schon im Abbild enthalten. Die Entscheidung steht in [ADR-0008](../shared/adr/ADR-0008.md).

| Teil | Aufgabe |
| --- | --- |
| **Abbild** (ein Tool im Katalog) | Mit Docker gebaut (`tools/netboot/build.sh`), Basis CachyOS (Rückfall Arch Linux). Wird wie ein Spiel über LLNG Share verteilt, aber nur heruntergeladen, nie installiert. |
| **Boot-Dienst** (LLNG-Server) | Ein Linux-Server im Server-Modus liefert den Boot-Lader (proxyDHCP oder eigenes DHCP), TFTP, das Bootmenü und die Abbilddateien über HTTP und kann DNS beantworten. |
| **Spieler-Rechner** | Startet vom Netzwerk (PXE, BIOS oder UEFI), hält Abbild und eigene Einstellungen auf einer lokalen Platte, bindet die lokalen Platten ein und findet den LAN-Ordner. |

![Bereich Tools mit den Netzwerk-Boot-Einstellungen](../assets/screenshots/de/tools-netboot.webp)

## Voraussetzungen

- Der Server ist ein **Linux-Rechner im Server-Modus**. Unter Windows wird der Bereich nicht angeboten.
- Spieler-Rechner: Netzwerk-Boot in der Firmware aktiviert (BIOS oder UEFI), **Secure Boot aus** (der Boot-Lader iPXE ist nicht signiert), 8 GB RAM oder mehr, eine lokale Platte mit mindestens 20 GB frei (NTFS, ext4, btrfs, xfs, exFAT).
- Das Abbild ist groß (etwa 3 bis 5 GB). Jeder Spieler-Rechner lädt es einmal je Version und behält es auf seiner Platte.

## Abbild bauen

Auf dem Server (nur Docker nötig):

```bash
tools/netboot/build.sh --version 2026.12.22            # CachyOS
tools/netboot/build.sh --version 2026.12.22 --base arch # Arch Linux
```

Das Ergebnis ist der Ordner `dist/netboot/<Version>` mit `vmlinuz`, `initramfs.img`, `rootfs.sfs` (squashfs, zstd) und `netboot.json` (Version, Größen, SHA-256). Der Bau nutzt nur die generischen x86-64-Repositorys, damit auch ältere Rechner booten. Enthalten sind der Kernel `linux-cachyos` mit vorgebauten Nvidia-Modulen (Turing und neuer; ältere Karten laufen mit nouveau/NVK), Mesa mit Vulkan (AMD, Intel), 32-Bit-Bibliotheken, Wine (staging), Proton mit `umu-launcher`, PipeWire, NetworkManager und KDE Plasma mit automatischer Anmeldung (dunkles Design, bei jeder Anmeldung ein zufälliger Hintergrund, keine KDE-Brieftasche; winetricks und protontricks sind installiert). LLNG wird aus dem normalen Linux-Paket installiert.

Veröffentliche den Ordner wie ein Spiel: in die Spielebibliothek unter einer eigenen ID legen und im signierten Katalogindex einen Eintrag mit `"kind": "tool"` und `"tool_type": "netboot-image"` anlegen. Clients, die den Kanal synchronisieren, sehen ihn dann unter **Tools**.

## Server einrichten

1. **Tools → Netzwerk-Boot** (nur auf einem Linux-Server im Server-Modus sichtbar). Lade zuerst das Abbild in der Liste herunter. Im Abschnitt selbst geht das auch mit **Auf den Server herunterladen**, ebenso von einem Client aus, der als Admin an einem [Headless-Server](headless.md) angemeldet ist.
2. **Netzwerkdienste erlauben**, einmalig. Die Dienste nutzen Ports unter 1024; der Knopf fragt nach einem Administratorpasswort (`pkexec`) und gibt nur dem mitgelieferten `dnsmasq` das Recht, sie zu öffnen. LLNG selbst läuft weiter ohne Administratorrechte. Nach einem Update, das `dnsmasq` ersetzt, erscheint der Knopf erneut.
3. **Abbild** und **Netzwerkschnittstelle** wählen (automatisch nimmt die Standardroute).
4. Festlegen, wie Adressen vergeben werden:
    - **proxyDHCP (empfohlen):** Der Router vergibt weiter die Adressen; LLNG ergänzt nur die Boot-Informationen. Kein Konflikt mit einem vorhandenen DHCP-Server.
    - **Eigener DHCP-Server:** erste und letzte Adresse, Gateway und Leasedauer angeben. Schalte vorher den DHCP-Server des Routers aus. LLNG fragt vor dem Start das Netzwerk, ob ein anderer DHCP-Server antwortet, und startet dann nicht (`netboot_dhcp_conflict`). Die Frage braucht UDP-Port 68, den ein normaler Benutzer nicht öffnen darf: LLNG kann dann nicht prüfen, startet trotzdem und zeigt die Warnung `netboot_dhcp_probe_unavailable`; stelle selbst sicher, dass kein anderer DHCP-Server läuft. Server, die nur bekannte Rechner beantworten, sieht die Prüfung nicht.
5. **DNS-Anfragen beantworten** (optional) macht LLNG zum Namensserver: Es leitet an die angegebenen Server weiter (zum Beispiel `1.1.1.1`) und kennt die lokalen Namen (`llng-server.lan` und die Rechner, die von ihm eine Adresse bekommen haben). Unter **Eigene DNS-Einträge** legst du Einträge von Hand an, änderst und entfernst sie (Name und IPv4-Adresse; ein Name ohne Punkt gehört zur Domäne, `nas` wird zu `nas.lan`).
Beim eigenen DHCP-Server stellst du hier auch **erste und letzte Adresse** und die **Leasedauer** (zum Beispiel `12h`, `1d`), das **Gateway** und die **DNS-Server** ein, die an die Rechner verteilt werden (DNS leer: dieser Server, wenn sein DNS an ist, sonst die Weiterleitungsserver). Die Liste **Vergebene Adressen** zeigt jede Vergabe mit einem Knopf **Löschen**; das Löschen startet den Dienst kurz neu, und der Rechner bekommt bei der nächsten Anfrage eine neue Adresse.
6. **Netzwerk-Boot starten.** Die Liste **Rechner, die starten** zeigt jeden Rechner und wie viel vom Abbild er geladen hat.

    **Automatisch mit dem Server starten** ist eingeschaltet: DNS (wenn eingeschaltet), der eigene DHCP-Server und bei gewähltem Abbild der Netzwerk-Boot starten bei jedem Start des Servers, auch wenn du sie vorher beendet hattest. Ist das Netzwerk dann noch nicht bereit, versucht der Server es alle 30 Sekunden erneut. Schalte die Option aus und speichere, um nur von Hand zu starten.

7. **Konsole** (unter dem Status): eine Live-Liste dessen, was die Rechner anfragen. DHCP- und PXE-Anfragen, DNS-Abfragen (wenn DNS an ist), die Lader-Dateien über TFTP und die Abbild-Dateien über HTTP mit Fortschritt, jeweils mit der Adresse des Rechners. Nach Art filtern oder in **Filtern** tippen (sucht in Text und Adresse), mit **Pause** in Ruhe lesen, mit **Leeren** neu beginnen. Die letzten 400 Zeilen bleiben stehen; der Server hält die letzten 600 und kürzt seine Logdatei bei 8 MB.

**Anderer DHCP-Server im Netz:** Ist der eigene DHCP-Server eingestellt und antwortet schon ein anderer, startet bei eingeschaltetem DNS trotzdem der DNS-Dienst. Der Bereich meldet, dass DHCP nicht aktiviert werden konnte, und LLNG prüft alle 30 Sekunden erneut; ist der andere Server weg, startet DHCP (und der Netzwerk-Boot) von selbst.

**DHCP erzwingen:** Mit **DHCP auch starten, wenn ein anderer DHCP-Server antwortet** (Standard aus) hält sich der eigene Server nicht zurück. So kann niemand den DHCP abschalten, indem er einen eigenen Server startet. Den fremden Server schaltet das **nicht** ab: Die Rechner nehmen das Angebot, das zuerst ankommt. Zuverlässig sperrt ihn nur DHCP-Snooping am Netzwerk-Switch. Der Bereich nennt die Adresse des anderen Servers; im Betrieb wird alle zwei Minuten nachgesehen.

**Dienste:** Unter dem Status (und in den Server-Einstellungen eines Admin-Clients) steht für **DNS**, **DHCP** und **Image-Boot**, ob sie aktiv, aus oder blockiert sind.

**DNS und DHCP ohne Abbild:** Beide brauchen kein Abbild. Mit **DNS-Anfragen beantworten** oder **Eigener DHCP-Server** startet der Knopf **DNS/DHCP starten** nur diese Dienste; die Netzwerkdienste müssen dafür erlaubt sein. Ist ein gewähltes Abbild noch nicht da, laufen DNS und DHCP trotzdem, und der Netzwerk-Boot kommt dazu, sobald es heruntergeladen ist.

![Die Konsole im Bereich Netzwerk-Boot](../assets/screenshots/de/tools-netboot-console.webp)

Firewall: UDP `67`, `69`, `4011` (und `53` für DNS), TCP `28390` (HTTP, änderbar). Siehe [Firewall-Ports](sync-provider.md#firewall-ports). Im Kindermodus ist Netzwerk-Boot nicht verfügbar.

## Was der Spieler-Rechner tut

1. Die Firmware fordert Netzwerk-Boot an; der Server antwortet mit dem iPXE-Lader (`undionly.kpxe` für BIOS, `ipxe.efi` für UEFI), der Bootmenü, Kernel und Initramfs über HTTP holt.
2. Das Initramfs holt eine Adresse, sucht auf einer lokalen Platte den Speicherordner `llng-netboot` (bevorzugt die Platte mit dem LAN-Ordner, sonst die größte) und lädt `rootfs.sfs` einmal nach `llng-netboot/images/<Version>`; spätere Starts nutzen die Kopie auf der Platte nach Prüfung der SHA-256. Ältere Versionen werden gelöscht. Ohne beschreibbare Platte bleibt das Abbild im RAM und nichts wird gespeichert.
3. Das System läuft aus dem schreibgeschützten Abbild mit einer RAM-Schicht darüber und startet so jedes Mal sauber. **Die Einstellungen des Rechners** (Home-Ordner, LLNG-Daten und -Einstellungen, WLAN und Bluetooth, Sound) liegen in `llng-netboot/machines/<MAC>.ext4` auf der lokalen Platte und sind nach einem Neustart wieder da.
4. Alle lokalen Platten werden unter `/run/media/llng/<Label>` eingebunden. LLNG sucht den **LAN-Ordner** (ein Ordner mit `ng_provider` oder `locallansync`, sonst ein Ordner namens `LAN`) und setzt ihn als Spielebibliothek, wenn der Spieler keinen anderen gewählt hat.
5. NTFS-Volumes, die Windows schmutzig hinterlassen hat (Ruhezustand oder Schnellstart), werden nur lesend eingebunden und nie als Speicher genutzt. Ein Volume, das nur LLNG schmutzig hinterlassen hat (Rechner ausgeschaltet), wird übernommen.

Einträge im Bootmenü (Taste am Lader halten): Starten (Vorgabe), ohne Nvidia-Treiber, Abbild neu laden, Einstellungen dieses Rechners zurücksetzen.

## Fehlersuche

| Symptom | Ursache und Abhilfe |
| --- | --- |
| Der Rechner bekommt keinen Lader | Firewall (UDP 67/69/4011), ein anderer PXE-Server im Netzwerk oder Secure Boot ist an. |
| `netboot_privileges_missing` | Am Server einmal **Netzwerkdienste erlauben** drücken. Der systemd-Dienst von LLNG Headless hat die Rechte bereits; fehlen sie dort, `install-headless.sh` erneut ausführen. |
| `netboot_dhcp_conflict` | Ein anderer DHCP-Server antwortet; ausschalten, proxyDHCP nutzen oder DHCP erzwingen. DNS ist nicht betroffen. |
| Boot stoppt mit „no network address“ | Die Netzwerkkarte hat keinen Treiber im Initramfs; Karte melden. |
| Einstellungen nach Neustart weg | Es wurde keine beschreibbare lokale Platte gefunden (das Boot-Protokoll `/run/llng/boot.log` nennt „kept in RAM“). |

Das Protokoll der Netzwerkdienste ist `data/logs/dnsmasq.log`. Der Docker-basierte Test beider Firmwares steht im [Lokalen Testlabor](testlabor.md#netzwerk-boot-test).
