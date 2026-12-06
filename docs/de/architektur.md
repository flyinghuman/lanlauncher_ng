# Architektur (Deutsch)

## Komponenten auf hoher Ebene
- `src/core`: Backend-Kernservice
- `src/frontend`: moderne Benutzeroberfläche
- `tools`: Skripte und Tool-Manifeste
- `vendor`: gebündelte Binärdateien und Lizenzen
- `packaging`: plattformspezifische Paketierung

## Backend-Module
- `catalog`: Metadaten für Spiele und Tools
- `sync`: Provider-Abstraktion und Adapter
- `launcher`: Installieren/Starten/Reparieren/Entfernen
- `platform`: Windows/Linux Integrationen
- `api`: HTTP/WebSocket Endpunkte

## Abhängigkeitsstrategie
- Standardbibliothek und kleine Bibliotheken bevorzugen.
- Schwere neu Abhängigkeiten nur mit ADR.
- Geplante LAN-Party-Funktionen (Chat, Bestellungen, Dateiablage, Abstimmungen, Turniere, Minispiele) nutzen einen gemeinsamen Ereigniskanal vom Server zu den Clients: Server-Sent Events plus JSON-POST über einen eigenen, authentifizierten LAN-Listener im Server-Modus; der lokale Core jedes Clients leitet die Ereignisse an sein Frontend weiter. Nur Standardbibliothek; WebSockets erst, wenn gemessene Spiel-Latenzen sie erfordern. Status: akzeptiert, siehe [ADR-0004](../shared/adr/ADR-0004.md). Das Fundament (Client-Identität, Ereignisbus, LAN-Listener auf TCP 28385, Relay) ist in `src/core/party` hinter dem Feature-Flag `lan_party` umgesetzt; es kam keine Abhängigkeit hinzu. Minispiele, die ein Client eröffnet, laufen auf diesem Client; er lauscht nur, solange er hostet, und nur für Spielverkehr auf TCP 28385. Die Spieler erreichen ihn direkt mit Tickets vom Server, der Server bleibt die Ausweichroute ([ADR-0005](../shared/adr/ADR-0005.md), `src/core/party/hosting.py`).
- Der globale Ouisync-Provider verwendet die gebündelte Ouisync-CLI als isolierten Kindprozess. LLNG steuert sie über die authentifizierte Loopback-Schnittstelle mit dem reinen Python-Session-Binding aus dem Upstream. Das Binding benötigt MessagePack, das die Python-Standardbibliothek nicht mitbringt. Das kleine Python-Fallback und das Session-Paket liegen deshalb unter `vendor/python`; Clients benötigen weder Internetzugriff noch eine Paketinstallation. Während Installation und Aktualisierung mountet LLNG das gewählte Repository kurzzeitig, prüft dessen signierte Identität, entpackt das Archiv, kopiert nach dem Unmount benötigte Dateien und hebt den Mount in jedem Fall auf. Die Linux-CLI nutzt FUSE und benötigt glibc 2.39 oder neuer sowie Zugriff auf `/dev/fuse`. Unter Windows kommen die VFS-fähige MSVC-CLI, die Dokan-User-Mode-DLL, `VCRUNTIME140.dll` und ein gepinntes originales Dokany-MSI zum Einsatz. Der Installer bietet den signierten Kernel-Treiber als standardmäßig ausgewählte Installationskomponente an; dafür sind Administratorrechte erforderlich, und der Treiber bleibt auch nach temporären Mounts installiert. Private LAN-Freigaben verwenden ein eigenes Repository pro Spieleordner und erlauben auch lokale Ordner ohne globalen Datenbankeintrag. LLNG kopiert teilbare Dateien aus dem Spieleordner über einen temporären beschreibbaren Mount, lässt `local/` aus, legt `.ouisync`-Inhalte im Repository-Root ab und veröffentlicht anschließend den Read-only-Key im lokalen Katalog. Änderungen am Speicherpfad lassen vorhandene Repositorys an ihrem bisherigen Ort und gelten für neue Repositorys. Siehe [ADR-0003](../shared/adr/ADR-0003.md). Ouisync-, Dokan-, MessagePack-, Microsoft-Runtime- und CLI-Lizenzhinweise werden unter `vendor/licenses` ausgeliefert. Die gebündelte CLI stammt aus Upstream-Master-Commit `499fafe5`; enthalten sind der Upstream-Fix für wiederverwendete Leaf-Knoten und eine einmalige Datenbank-Reparaturmigration für Read-only-Replikate. Das Sync-Protokoll bleibt auf Version 13. Das Upstream-Issue [#174](https://github.com/equalitie/ouisync/issues/174) zu langsamen LAN-Übertragungen ist weiterhin offen; der aktuelle Master-Build gilt daher nicht als bestätigte Behebung geringer Übertragungsraten.
- Das Upstream-Python-Binding `ouisync.service` wurde geprüft und wird nicht verwendet: Es benötigt Python 3.11+, bindet nativen Rust-Code per `ctypes` ein und würde die Prozessisolation bei Abstürzen aufgeben, ohne LLNG eine benötigte Funktion zu bieten. Außerdem wären plattformspezifische native Artefakte und Linux-ABI-Prüfungen nötig. Die bereits gebündelte CLI mit `ouisync.session` bleibt bestehen, solange kein konkreter Funktionsbedarf diesen Tausch rechtfertigt.

## Offline-Hilfstools
- Linux-Wine-Helfer können im synchronisierten Provider-Baum unter `<library>/ng_provider/tools/` abgelegt werden.
- `winetricks` wird direkt aus `<library>/ng_provider/tools/winetricks/winetricks` verwendet, wenn vorhanden, mit gemeinsamem Cache unter `<library>/ng_provider/tools/winetricks/cache`.
- Offline-Installer für `protontricks` können daneben unter `<library>/ng_provider/tools/protontricks/` verteilt werden, damit Clients ohne Internetzugang eingerichtet werden können.
- Launcherverwaltete Spiel-Prefixe für `wine`, `proton` und `proton-ge` liegen unter `<library>/<game_id>/.compatdata/<runtime>`. Paketinstallationen und Spielstarts verwenden dieselbe Umgebung pro Spiel.
