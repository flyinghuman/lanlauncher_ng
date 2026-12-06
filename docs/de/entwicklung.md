# Entwicklungsablauf (Deutsch)

## Feature-Checkliste
1. Verhalten implementieren.
2. DE + EN Übersetzungen ergänzen.
3. Inline-Kommentare für komplexe Logik hinzufügen.
4. DE + EN Dokumentation aktualisieren.
5. TODO-Tickets aktualisieren.
6. Abhängigkeitsauswirkung prüfen.

## Qualitätsregeln für Branches
- Keine UI-Texte ohne Übersetzungsschlüssel.
- Keine Konfigurationsänderung ohne Doku-Update.
- Keine Änderung an gebündelten Tools ohne Nachverfolgbarkeit.

## Git-Hooks
Den Entwicklungs-Linter installieren und die Repository-Hooks einmal pro Klon aktivieren:

```bash
./.venv/bin/python -m pip install -r requirements-dev.txt
git config core.hooksPath .githooks
```

`pre-commit` und `pre-push` führen Ruff sowie die vollständige Unittest-Suite über die Projekt-Python-Umgebung `.venv` (Linux) oder `.venv-dev-win` (Windows) aus. Unter Windows Ruff mit `\.venv-dev-win\Scripts\python.exe -m pip install -r requirements-dev.txt` installieren. Bei fehlgeschlagenen Prüfungen wird der Commit oder Push abgebrochen.

## Tests ausführen
Tests immer im Projekt-Root (`LANLauncherNG`) mit der lokalen virtuellen Umgebung ausführen.

### Windows
```powershell
.\.venv-dev-win\Scripts\python.exe -m unittest discover -s tests
```

### Linux
```bash
./.venv/bin/python -m unittest discover -s tests
```

### Optional: einzelnes Testmodul ausführen
```powershell
.\.venv-dev-win\Scripts\python.exe -m unittest tests.core.test_api
```

### Erfolgskriterien
- Kommando endet mit Exit-Code `0`
- Zusammenfassung endet mit `OK`

## Screenshots der Dokumentation

Die Screenshots in den Seiten für Anwender und zur LAN-Party (`docs/assets/screenshots/{en,de}/`) stammen aus dem echten Frontend:

- `tools/docs/demo_backend.py` startet die echte lokale API mit einem Katalog aus Open-Source-Spielen (0 A.D., SuperTuxKart, Xonotic, …) mit erzeugten Covern und einem LAN-Party-Server mit Demo-Spielern, Chat, Turnieren, Essensbestellung, Jukebox, Sitzplan, Dateien und Info-Seiten. Alle Demo-Einträge laufen über die normalen Party-Aktionen.
- `tools/docs/screenshots.py` öffnet die Seite in einem Headless-Chrome, -Chromium, -Edge oder -Brave, schaltet durch die Tabs und speichert WebP-Bilder auf Englisch und Deutsch. Es spricht über das DevTools-Protokoll mit einem kleinen Client aus der Standardbibliothek und braucht daher kein zusätzliches Paket.
- `sources.sha256` enthält einen Hash über Frontend, Party-Backend, API-Server, Katalog-Repository und die Werkzeuge. `tests/core/test_docs_screenshots.py` rendert alle Bilder im normalen Testlauf neu, sobald der Hash nicht mehr passt. So aktualisieren Code-Änderungen die Doku. Die erneuerten Bilder mit der Änderung committen.

Manuell:

```bash
./.venv/bin/python tools/docs/screenshots.py            # nur wenn veraltet
./.venv/bin/python tools/docs/screenshots.py --force    # immer
./.venv/bin/python tools/docs/demo_backend.py --locale de   # Demo ansehen unter http://127.0.0.1:18990/
```

Ohne unterstützten Browser wird der Aktualitätstest mit Hinweis übersprungen; `LLNG_DOCS_BROWSER` wählt einen Browser, `LLNG_SKIP_DOCS_SCREENSHOTS=1` überspringt die Erneuerung. Ein neuer Screenshot braucht einen Eintrag in `SHOTS` und einen Verweis in der englischen und der deutschen Doku; der Test prüft beides.
