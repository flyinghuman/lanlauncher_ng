# Rollback Guide (English)

## Update rolled back because of a mount link

Up to version 0.7.998 an update can be rolled back on Windows when Ouisync has left a dead link in `data\ouisync\mounts`. Because the updater of the installed version always runs, remove the link once by hand (`rmdir data\ouisync\mounts` in the installation folder, without `/s`) and start the update before anything is mounted again. Later versions do this themselves. The cause of a rollback is in the `error` field of `data\update\last-run.json`.

## Automatic rollback when the new version does not load

After the swap the updater lets the bundled Python load the new version. If that fails, the previous version is restored and the reason is written to the `error` field of `data/update/last-run.json`. This check runs with updates started by version 0.8.002 or newer.

## When to rollback
- Critical startup failure after release
- Data migration issue causing unreadable state
- Broken sync behavior across multiple clients

## Rollback steps
1. Stop running launcher process.
2. Back up current `data/` and `config/` directories.
3. Try launcher API rollback first: `GET /app/update/rollback`.
4. If API rollback is unavailable, replace app package with last known good release.
5. Restore previous `config/`.
6. If schema downgrade is not supported, restore previous `data/` backup.
7. Start launcher and verify `/health` and `/version`.

## Interrupted update recovery
- During shutdown update, launcher writes `data/update/last-run.json` and `data/update/session-<id>.json`.
- On next shutdown attempt, interrupted `directory_swap` sessions are detected as `phase=recovery_required`.
- Use `/app/shutdown/apply?session_id=<id>&action=resume` to continue updater.
- Use `/app/shutdown/apply?session_id=<id>&action=abort` to stop recovery and restore best-effort backup.

## Verification
- Catalog list works.
- Sync status/speed endpoints respond.
- Frontend loads in EN and DE.
