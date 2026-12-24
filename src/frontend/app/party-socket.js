// The window's minigame channel to its launcher (LLNG-415): one WebSocket for party
// actions and minigame events. A browser opens at most six HTTP connections to the
// launcher, shared with status polls, sync requests and the chat stream; a WebSocket
// does not count against them, so key reports no longer wait behind slow answers.
// Messages: {id, type, payload} -> {reply: id, result}; pushed {event, id, data}.
(() => {
  const RETRY_MS = [300, 1000, 2000, 5000];
  const REQUEST_TIMEOUT_MS = 15000;

  function create({ url, WebSocketImpl, onEvent, onState = () => {}, setTimer = setTimeout, clearTimer = clearTimeout }) {
    const state = { socket: null, open: false, wanted: false, nextId: 0, pending: new Map(), lastEventId: "", failures: 0, retry: 0 };

    function failPending(message) {
      for (const [, request] of state.pending) {
        clearTimer(request.timer);
        request.reject(new Error(message));
      }
      state.pending.clear();
    }

    function connect() {
      if (!state.wanted || state.socket) return;
      const target = state.lastEventId ? `${url}?last=${encodeURIComponent(state.lastEventId)}` : url;
      let socket;
      try {
        socket = new WebSocketImpl(target);
      } catch (_error) {
        state.failures += 1;
        scheduleRetry();
        return;
      }
      state.socket = socket;
      socket.onopen = () => {
        if (state.socket !== socket) return;
        state.open = true;
        state.failures = 0;
        onState(true, 0);
      };
      socket.onmessage = (message) => {
        let data;
        try {
          data = JSON.parse(message.data);
        } catch (_error) {
          return;
        }
        if (data && data.reply !== undefined) {
          const request = state.pending.get(data.reply);
          if (!request) return;
          state.pending.delete(data.reply);
          clearTimer(request.timer);
          request.resolve(data.result || {});
        } else if (data && typeof data.event === "string") {
          if (data.id) state.lastEventId = String(data.id);
          onEvent(data.event, data.data || {}, String(data.id || ""));
        }
      };
      socket.onclose = () => {
        if (state.socket !== socket) return;
        state.socket = null;
        const wasOpen = state.open;
        state.open = false;
        failPending("party_socket_closed");
        if (!wasOpen) state.failures += 1;
        onState(false, state.failures);
        scheduleRetry();
      };
      socket.onerror = () => {};
    }

    function scheduleRetry() {
      if (!state.wanted || state.retry) return;
      const delay = RETRY_MS[Math.min(state.failures, RETRY_MS.length - 1)];
      state.retry = setTimer(() => {
        state.retry = 0;
        connect();
      }, delay);
    }

    function start() {
      state.wanted = true;
      connect();
    }

    function stop() {
      state.wanted = false;
      if (state.retry) clearTimer(state.retry);
      state.retry = 0;
      const socket = state.socket;
      state.socket = null;
      state.open = false;
      failPending("party_socket_closed");
      if (socket) socket.close();
    }

    function request(type, payload = {}) {
      if (!state.open || !state.socket) return Promise.reject(new Error("party_socket_closed"));
      state.nextId += 1;
      const id = state.nextId;
      return new Promise((resolve, reject) => {
        const timer = setTimer(() => {
          state.pending.delete(id);
          reject(new Error("request_timeout"));
        }, REQUEST_TIMEOUT_MS);
        state.pending.set(id, { resolve, reject, timer });
        try {
          state.socket.send(JSON.stringify({ id, type, payload }));
        } catch (_error) {
          state.pending.delete(id);
          clearTimer(timer);
          reject(new Error("party_socket_closed"));
        }
      });
    }

    // Events that also arrive on the fallback stream: only newer ones count.
    function seen(id) {
      if (id) state.lastEventId = id;
    }

    return {
      start, stop, request, seen,
      isOpen: () => state.open,
      failures: () => state.failures,
      lastEventId: () => state.lastEventId,
    };
  }

  // "<epoch>:<seq>": true when ``id`` comes after ``last`` (or starts a new epoch).
  function isNewer(id, last) {
    if (!id || !last) return true;
    const [epoch, seq] = String(id).split(":");
    const [lastEpoch, lastSeq] = String(last).split(":");
    return epoch !== lastEpoch || Number(seq) > Number(lastSeq);
  }

  const api = { create, isNewer, RETRY_MS, REQUEST_TIMEOUT_MS };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.LLNGPartySocket = api;
})();
