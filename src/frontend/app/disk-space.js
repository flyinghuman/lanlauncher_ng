// How full the drive of the game folder is, and whether a game still fits (LLNG-495/496).
(() => {
  const GIB = 1024 ** 3;

  // The drive as {total, free, percent}, or null when the launcher could not read it.
  function fill(speed) {
    const total = Number(speed?.library_total_bytes || 0);
    const free = Math.max(0, Number(speed?.library_free_bytes || 0));
    if (!(total > 0)) return null;
    return { total, free, percent: Math.max(0, Math.min(100, Math.round((100 * (total - free)) / total))) };
  }

  // Bytes still needed. download: the part not yet here; extract: the installed game.
  // Both are estimated with the size entry of the game.
  function needed(sizeGb, progressPercent, { download, extract }) {
    const size = Math.max(0, Number(sizeGb) || 0) * GIB;
    const missing = 1 - Math.max(0, Math.min(100, Number(progressPercent) || 0)) / 100;
    return (download ? size * missing : 0) + (extract ? size : 0);
  }

  // Only warns about what is known: no drive figures or no size means no warning.
  function shortfall(drive, neededBytes) {
    return Boolean(drive) && neededBytes > 0 && neededBytes > drive.free;
  }

  const api = { GIB, fill, needed, shortfall };
  if (typeof module === "object" && module.exports) module.exports = api;
  else window.LLNGDiskSpace = api;
})();
