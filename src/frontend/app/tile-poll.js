// Which game tile to ask about next (LLNG-471). The whole catalog is only asked every
// few seconds, so tiles with a running operation lagged behind. They are asked one at
// a time in between: the one waiting longest first, never all at once.
(() => {
  const TICK_MS = 500;
  const MIN_AGE_MS = 2000;

  // Downloading or installing: the tile shows a percentage that moves.
  function isBusy(status) {
    if (!status) return false;
    const state = `${status.install_state || ""} ${status.sync_state || ""}`;
    // A place in the installation queue moves too.
    if (/\b(installing|downloading)\b/.test(state) || status.install_queue_position) return true;
    const progress = Number(status.progress_percent || 0);
    return Boolean(status.active) && progress > 0 && progress < 100;
  }

  // ids: the tiles on screen; statuses: id -> status; askedAt: id -> time of the last request.
  function next(ids, statuses, askedAt, nowMs) {
    let pick = null;
    let oldest = Infinity;
    for (const id of ids) {
      if (!isBusy(statuses[id])) continue;
      const at = askedAt.has(id) ? askedAt.get(id) : -Infinity;
      if (nowMs - at >= MIN_AGE_MS && (pick === null || at < oldest)) {
        pick = id;
        oldest = at;
      }
    }
    return pick;
  }

  // An answer asked for before the game's data was removed still describes the old data.
  const outdated = (forgottenAt, id, askedAt) => forgottenAt.has(id) && askedAt <= forgottenAt.get(id);

  const api = { TICK_MS, MIN_AGE_MS, isBusy, next, outdated };
  if (typeof module === "object" && module.exports) module.exports = api;
  else window.LLNGTilePoll = api;
})();
