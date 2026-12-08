# Development Workflow (English)

## Feature checklist
1. Implement behavior.
2. Add EN + DE translations.
3. Add inline comments for non-obvious logic.
4. Update EN + DE docs.
5. Update TODO tickets.
6. Verify dependency impact.

## Branch quality gates
- No user-facing strings without translation keys.
- No undocumented config changes.
- No untracked bundled tool changes.

## Git hooks
Install the development linter and enable the repository hooks once per clone:

```bash
./.venv/bin/python -m pip install -r requirements-dev.txt
git config core.hooksPath .githooks
```

Both `pre-commit` and `pre-push` run Ruff and the full unittest suite through the project Python environment at `.venv` (Linux) or `.venv-dev-win` (Windows). On Windows, use `\.venv-dev-win\Scripts\python.exe -m pip install -r requirements-dev.txt` to install Ruff. A failed check stops the commit or push.

## Run tests
Always run tests from repository root (`LANLauncherNG`) using the project virtual environment.

### Windows
```powershell
.\.venv-dev-win\Scripts\python.exe -m unittest discover -s tests
```

### Linux
```bash
./.venv/bin/python -m unittest discover -s tests
```

### Optional: run one test module
```powershell
.\.venv-dev-win\Scripts\python.exe -m unittest tests.core.test_api
```

### Success criteria
- Command exits with code `0`
- Summary ends with `OK`

## Documentation screenshots

The screenshots in the player and LAN party pages (`docs/assets/screenshots/{en,de}/`) come from the real frontend:

- `tools/docs/demo_backend.py` starts the real local API with a catalog of open-source games (0 A.D., SuperTuxKart, Xonotic, …) with generated covers, and a LAN party server filled with demo players, chat, tournaments, food orders, jukebox, seat plan, files and info pages. Every demo entry goes through the normal party actions.
- `tools/docs/screenshots.py` opens the page in a headless Chrome, Chromium, Edge or Brave, switches through the tabs and saves WebP images in English and German. It talks to the browser over the DevTools protocol with a small standard-library client, so it needs no extra package.
- `sources.sha256` stores a hash of the frontend, the party backend, the API server, the catalog repository and the tools. The test suite does not render the images (that took too long for every run); `tests/core/test_docs_screenshots.py` only checks the demo content and that every screenshot is used in both languages. After a visible UI change, render the affected screenshots by hand and commit only the images that changed with the change.

Use (by hand, only after UI changes):

```bash
./.venv/bin/python tools/docs/screenshots.py            # only when stale
./.venv/bin/python tools/docs/screenshots.py --force    # always
./.venv/bin/python tools/docs/demo_backend.py --locale en   # look at the demo at http://127.0.0.1:18990/
```

`LLNG_DOCS_BROWSER` selects a browser. A new screenshot needs an entry in `SHOTS` and a reference in both the English and the German docs; the test checks both.
