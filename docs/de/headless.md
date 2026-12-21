# LLNG Headless

LLNG Headless führt die Serverdienste einer LAN-Party (LAN-Party-Server, Katalog und Spiele-Sync, geteilte Dateien, Turniere, Spielplan) auf einem Rechner **ohne Bildschirm** aus: einem kleinen Server, einer virtuellen Maschine, einem Rechner im Schrank. Er hat kein Fenster und keinen Spieler und erscheint deshalb nicht in der Spielerliste, im Sitzplan, in Turnieren oder anderen Party-Funktionen. Konfiguriert wird er mit dem Admin-Kennwort von einem normalen LLNG-Client.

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

Das Skript legt einen Dienstbenutzer (`llng`) an, schreibt `/etc/systemd/system/llng-headless.service` (Neustart bei Fehlern, Start nach dem Netzwerk), aktiviert und startet ihn. `--print-unit` zeigt die Unit, ohne etwas zu installieren, `--uninstall` entfernt den Dienst (Daten und Benutzer bleiben). Die Ports der LAN-Party (`28384/udp`, `28385/tcp`, `4433/udp`, `28386/udp`) müssen in der Firewall offen sein.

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

Netzwerk-Boot läuft auf einem Headless-Server wie auf jedem Linux-Server. Die systemd-Unit gibt dem Dienst die drei Netzwerkrechte, die `dnsmasq` braucht (Ambient Capabilities), sodass kein Passwortdialog nötig ist. Ein als Admin angemeldeter Client sieht **Tools → Netzwerk-Boot** mit denselben Einstellungen, Start/Stopp, Vergaben, DNS-Einträgen und der Konsole wie der Server selbst. Nur diese Anfragen werden weitergereicht; Netzwerkdienste erlauben (`pkexec`) bleibt eine lokale Aktion.

## Vom Client aus konfigurieren

Ein Client, der als Admin an einem Headless-Server angemeldet ist, zeigt im Bereich LAN-Party-Admin die **Servereinstellungen**: Name des Servers, Bibliotheksordner, automatischer Sync und LAN-Statistik. Nur diese Einstellungen lassen sich aus der Ferne ändern; die lokale API des Servers wird nie ins LAN geöffnet.

![Servereinstellungen eines Headless-Servers](../assets/screenshots/de/settings-headless.webp)
