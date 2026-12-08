// Client debugging switched on from the server (LLNG-409): what the window
// measures while it is on. The launcher behind the window times its own part
// (party/trace.py); only the window knows how long a request waited in the
// browser, whether its timers run late (a busy or throttled page) and how
// long an event takes to arrive on its stream. Every few seconds the numbers
// go to the launcher as text lines, which sends them on to the server.
(() => {
  const REPORT_MS = 5000;
  const TIMER_MS = 250;
  const SLOW_ACTION_MS = 150;
  const MAX_SLOW = 8;
  const MAX_NOTES = 40;

  function create({ send, ping, now, about }) {
    const state = { enabled: false, actions: [], slow: [], notes: [], probes: new Map(), lag: 0, lastTick: 0, skipped: 0 };

    function setEnabled(enabled) {
      enabled = Boolean(enabled);
      if (enabled === state.enabled) return;
      Object.assign(state, { enabled, actions: [], slow: [], notes: [], lag: 0, lastTick: 0, skipped: 0 });
      state.probes.clear();
      if (enabled) note(`start ${about ? about() : ""}`.trim());
    }

    function note(text) {
      if (state.enabled && state.notes.length < MAX_NOTES) state.notes.push(String(text).slice(0, 300));
    }

    // One request of the window to its launcher: the whole time the page waited for it.
    function action(name, ms, ok) {
      if (!state.enabled) return;
      state.actions.push(ms);
      if ((ms >= SLOW_ACTION_MS || !ok) && state.slow.length < MAX_SLOW) {
        state.slow.push(`${name}:${Math.round(ms)}${ok ? "" : ":failed"}`);
      }
    }

    function skippedPoll() {
      if (state.enabled) state.skipped += 1;
    }

    // Called by a short timer: how much later than planned it ran.
    function timerTick() {
      const time = now();
      if (state.enabled && state.lastTick) state.lag = Math.max(state.lag, time - state.lastTick - TIMER_MS);
      state.lastTick = time;
    }

    function echoed(nonce) {
      const started = state.probes.get(nonce);
      if (started === undefined) return;
      state.probes.delete(nonce);
      note(`probe_event ms=${Math.round(now() - started)}`);
    }

    function summary() {
      const lines = state.notes.splice(0);
      const times = state.actions.splice(0);
      if (times.length) {
        const total = times.reduce((sum, ms) => sum + ms, 0);
        lines.push(`actions n=${times.length} avg_ms=${Math.round(total / times.length)} max_ms=${Math.round(Math.max(...times))}`
          + (state.slow.length ? ` slow=${state.slow.splice(0).join(",")}` : ""));
      }
      lines.push(`page timer_late_ms=${Math.round(state.lag)} polls_skipped=${state.skipped}`);
      state.lag = 0;
      state.skipped = 0;
      for (const [nonce, started] of state.probes) {
        if (now() - started > 10000) {
          state.probes.delete(nonce);
          lines.push("probe_event_lost");
        }
      }
      return lines;
    }

    // Every few seconds: time an answer and the event that follows it, then report.
    async function report(nonce) {
      if (!state.enabled) return;
      const started = now();
      state.probes.set(nonce, started);
      try {
        const result = await ping(nonce);
        note(`probe_answer ms=${Math.round(now() - started)}`);
        if (result && result.enabled === false) return setEnabled(false);
      } catch (error) {
        note(`probe_answer failed=${error?.message || error}`);
      }
      const lines = summary();
      if (lines.length) await Promise.resolve(send(lines)).catch(() => {});
    }

    return { setEnabled, note, action, skippedPoll, timerTick, echoed, summary, report, isEnabled: () => state.enabled };
  }

  const api = { create, REPORT_MS, TIMER_MS };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.LLNGPartyDebug = api;
})();
