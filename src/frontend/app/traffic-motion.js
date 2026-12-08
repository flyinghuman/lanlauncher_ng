// Motion of the traffic history in the top bar (LLNG-404). A sample arrives
// about every 1.5 seconds; drawn only then, the chart moved in jerks and made
// the launcher look slow. Here the history scrolls at an even pace instead:
// "lag" is how many samples the picture is still behind (a new sample waits
// just outside the right edge and slides in), and the vertical scale eases to
// a new peak instead of jumping.
(() => {
  const DEFAULT_INTERVAL_MS = 1500;
  const MAX_LAG = 3;
  const SCALE_EASE_MS = 350;

  function create() {
    return { lag: 0, interval: DEFAULT_INTERVAL_MS, lastAt: 0, max: 0 };
  }

  // A sample arrived. The pace follows the measured distance between samples,
  // so a slow answer does not leave the picture standing still at the end.
  function sample(motion, nowMs) {
    const gap = motion.lastAt ? nowMs - motion.lastAt : 0;
    if (gap >= 250 && gap <= 10000) motion.interval += (gap - motion.interval) * 0.3;
    motion.lastAt = nowMs;
    // After a pause (hidden window) the picture does not replay what it missed.
    motion.lag = Math.min(MAX_LAG, motion.lag + 1);
    return motion.lag;
  }

  // Time passed: one sample per interval, faster when more than one is waiting.
  function advance(motion, elapsedMs) {
    const pace = Math.max(1, motion.lag);
    motion.lag = Math.max(0, motion.lag - (Math.max(0, elapsedMs) / motion.interval) * pace);
    return motion.lag;
  }

  function easeMax(motion, target, elapsedMs) {
    if (!(motion.max > 0) || !(target > 0)) motion.max = target;
    else {
      motion.max += (target - motion.max) * (1 - Math.exp(-Math.max(0, elapsedMs) / SCALE_EASE_MS));
      if (Math.abs(target - motion.max) <= target * 0.005) motion.max = target;
    }
    return motion.max;
  }

  function settle(motion, target) {
    motion.lag = 0;
    motion.max = target;
  }

  // Where the samples sit: the newest at the right edge once it has slid in.
  // A short history is stretched over the full width, a long one scrolls.
  function layout(count, lag, width, samplePx) {
    const spans = Math.max(1, count - 1 - lag);
    const step = count > 1 ? Math.max(samplePx, width / spans) : samplePx;
    return { step, x: (index) => width - (count - 1 - index - lag) * step };
  }

  const api = { create, sample, advance, easeMax, settle, layout, DEFAULT_INTERVAL_MS, MAX_LAG };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.LLNGTrafficMotion = api;
})();
