// Rowstorm (LLNG-379): the window part of the minigame. Rules are in rowstorm.js,
// the round lives on the party server; ctx hands in the launcher's helpers.
(() => {
  const NODE = typeof module !== "undefined" && module.exports;
  const Controls = NODE ? require("./controls.js") : window.MinigameControls;
  const playSound = (name) => { if (!NODE) window.MinigameSound?.play(name); };
  const CELL = 16;
  const MINI = 8;
  const COLOURS = { 1: "#2f8f9d", 2: "#c9762b", 3: "#8a5fbf", 4: "#5a9e4b", 5: "#c04f5c" };
  const ICONS = { a: "▲", b: "✕", c: "▼", g: "⇊", l: "⇇", n: "☢", o: "✹", p: "↻", q: "≋", r: "∴", s: "⇆", z: "▥" };
  const NAMES = {
    a: ["Add Line", "A garbage row is added at the bottom."],
    b: ["Clear Specials", "All special blocks become ordinary blocks."],
    c: ["Clear Line", "The bottom row disappears."],
    g: ["Gravity", "All blocks fall down; full rows disappear."],
    l: ["Left Gravity", "All blocks slide to the left."],
    n: ["Nuke", "The whole field is emptied."],
    o: ["Block Bomb", "Bomb blocks blow up their surroundings and scatter them."],
    p: ["Piece Change", "The falling piece turns into another one."],
    q: ["Quake", "Rows shift sideways."],
    r: ["Random Clear", "Ten random blocks disappear."],
    s: ["Switch Fields", "The two players exchange their fields."],
    z: ["Zebra", "Every second column disappears."],
  };
  const KEYS = { arrowleft: "left", arrowright: "right", arrowup: "cw", x: "cw", z: "ccw", y: "ccw", arrowdown: "down", " ": "drop", c: "hold", shift: "hold", d: "discard" };
  const STATIC_TEXT = [
    ["rowstorm-ranking-title", "ui.rowstorm_ranking", "Ranking"],
    ["rowstorm-rules", "ui.rowstorm_rules", "Complete rows disappear. Special blocks in a cleared row go into your inventory; use them on yourself or on others."],
    ["rowstorm-create", "ui.rowstorm_create", "Open a round"], ["rowstorm-join", "ui.rowstorm_join", "Join"],
    ["rowstorm-leave", "ui.rowstorm_leave", "Leave"], ["rowstorm-start", "ui.rowstorm_start", "Start"],
    ["rowstorm-add-bot", "ui.rowstorm_add_bot", "Add bot"],
    ["rowstorm-record", "ui.rowstorm_record", "Enter into tournament"], ["rowstorm-rematch", "ui.rowstorm_rematch", "Rematch"], ["rowstorm-scale-label", "ui.rowstorm_scale", "Size"],
    ["rowstorm-ghost-label", "ui.rowstorm_ghost", "Show landing place"], ["rowstorm-hold-label", "ui.rowstorm_hold", "Hold"],
    ["rowstorm-next-label", "ui.rowstorm_next", "Next two pieces"], ["rowstorm-log-label", "ui.rowstorm_log", "Attacks and defences"],
    ["rowstorm-discard", "ui.rowstorm_discard", "Discard"], ["rowstorm-chat-send", "ui.rowstorm_chat_send", "Send"],
    ["rowstorm-legend-label", "ui.rowstorm_legend", "Special blocks"],
    ["rowstorm-keys", "ui.rowstorm_keys", "Arrows move, up/X and Z/Y turn, space drops, C holds, 1–6 use the special on that player, D discards it."],
  ];
  const SWITCH_TIMEOUT_MS = 5000;

  // Numbered log line for an attack or special; kept free of the DOM for tests.
  function logEntry(type, data) {
    if (type === "lines") return { key: "ui.rowstorm_log_lines", params: { n: data.count, from: data.from } };
    return { key: "ui.rowstorm_log_special", params: { special: data.kind, to: data.to, from: data.from } };
  }

  // Which place gets which player; the own one is shown large. All ten places are
  // always there (LLNG-403), so the nine other fields keep their spot whoever joins.
  const MAX_PLAYERS = 10;
  function opponentSlots(players, selfId) {
    const mine = players.find((player) => player.client_id === selfId);
    const slots = Array.from({ length: MAX_PLAYERS }, (_unused, index) => index + 1).filter((slot) => !mine || slot !== mine.slot);
    return slots.map((slot) => ({ slot, player: players.find((player) => player.slot === slot) || null }));
  }

  // The key of a place: 1 to 9, and 0 for the tenth.
  const slotKey = (slot) => (slot === 10 ? "0" : String(slot));
  const slotOfKey = (key) => (/^[0-9]$/.test(key) ? (key === "0" ? 10 : Number(key)) : 0);

  // The players of a finished round, best first; a stopped round has no places.
  function ranking(round) {
    if (round?.status !== "finished" || round.stopped) return [];
    return [...round.players].sort((a, b) => a.place - b.place);
  }

  function create(ctx) {
    // Sounds only for the game in view.
    const sound = (name) => { if (ctx.isActive()) playSound(name); };
    const R = window.Rowstorm;
    const node = (id) => document.getElementById(id);
    let shared = { round: null, me: null, clientId: "", canManage: false };
    const run = {
      game: null, roundId: "", timer: 0, last: 0, sentAt: 0, sent: "", rtt: null, reported: false, startedAt: 0,
      queue: [], switchTimer: 0, seen: new Set(), others: {}, log: [], logCount: 0, message: "",
      localPaused: false, resumeEnd: 0, soundDrawn: 0, soundLines: 0,
    };
    let controls = null;
    const stored = (key, fallback) => {
      try { return window.localStorage.getItem(`llng.rowstorm.${key}`) || fallback; } catch (_err) { return fallback; }
    };
    const store = (key, value) => {
      try { window.localStorage.setItem(`llng.rowstorm.${key}`, value); } catch (_err) { /* private window */ }
    };

    const fill = (key, fallback, params) => Object.entries(params).reduce(
      (text, [name, value]) => text.replace(`{${name}}`, String(value)), ctx.t(key, fallback));
    const specialName = (code) => ctx.t(`ui.rowstorm_special_${code}`, NAMES[code][0]);
    const specialInfo = (code) => ctx.t(`ui.rowstorm_info_${code}`, NAMES[code][1]);
    const element = (tag, text, className) => {
      const result = document.createElement(tag);
      if (text !== undefined) result.textContent = text;
      if (className) result.className = className;
      return result;
    };
    const me = () => shared.round?.players.find((player) => player.client_id === shared.clientId) || null;
    const online = () => run.roundId !== "" && run.roundId !== "practice";
    const playing = () => Boolean(run.game && run.timer && !run.game.over);
    // Practising pauses only this window; a round pauses for everyone (LLNG-387).
    const frozen = () => (online() ? Boolean(shared.round?.paused) || Date.now() < run.resumeEnd : run.localPaused);
    const nonce = () => [...window.crypto.getRandomValues(new Uint8Array(6))].map((b) => b.toString(16).padStart(2, "0")).join("");

    // ---- drawing ----
    function block(context, x, y, size, cell) {
      const special = Object.hasOwn(R.SPECIALS, cell);
      context.fillStyle = special ? "#e4e6ef" : COLOURS[cell];
      context.fillRect(x * size, y * size, size, size);
      context.fillStyle = "rgba(255,255,255,0.35)";
      context.fillRect(x * size, y * size, size, 1);
      context.fillRect(x * size, y * size, 1, size);
      context.fillStyle = "rgba(0,0,0,0.4)";
      context.fillRect(x * size, y * size + size - 1, size, 1);
      context.fillRect(x * size + size - 1, y * size, 1, size);
      if (!special) return;
      context.fillStyle = "#1b1d27";
      if (size < CELL) {
        context.fillRect(x * size + 3, y * size + 3, size - 6, size - 6);
        return;
      }
      context.textAlign = "center";
      context.textBaseline = "middle";
      context.font = `bold ${size - 4}px sans-serif`;
      context.fillText(ICONS[cell], x * size + size / 2, y * size + size / 2 + 1);
    }

    function drawField(canvas, grid, piece, ghost) {
      const context = canvas.getContext("2d");
      const size = canvas.width / R.WIDTH;
      const shade = context.createLinearGradient(0, 0, 0, canvas.height);
      shade.addColorStop(0, "#141726");
      shade.addColorStop(1, "#262b45");
      context.fillStyle = shade;
      context.fillRect(0, 0, canvas.width, canvas.height);
      grid.forEach((cell, i) => { if (cell !== R.EMPTY) block(context, i % R.WIDTH, Math.floor(i / R.WIDTH), size, cell); });
      if (!piece) return;
      if (ghost !== undefined) {
        context.strokeStyle = "rgba(255,255,255,0.35)";
        for (const [x, y] of R.pieceCells({ ...piece, y: ghost })) context.strokeRect(x * size + 1.5, y * size + 1.5, size - 3, size - 3);
      }
      for (const [x, y] of R.pieceCells(piece)) if (y >= 0) block(context, x, y, size, R.PIECES[piece.type].colour);
    }

    function drawPreview(canvas, type) {
      const context = canvas.getContext("2d");
      context.clearRect(0, 0, canvas.width, canvas.height);
      if (!type) return;
      const cells = R.pieceCells({ type, r: 0, x: 0, y: 0 });
      const minY = Math.min(...cells.map(([, y]) => y));
      for (const [x, y] of cells) block(context, x, y - minY, CELL, R.PIECES[type].colour);
    }

    function drawVeil(canvas, text) {
      const context = canvas.getContext("2d");
      context.fillStyle = "rgba(8,10,18,0.68)";
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.fillStyle = "#e9fbff";
      context.textAlign = "center";
      context.textBaseline = "middle";
      context.font = "bold 22px sans-serif";
      context.fillText(text, canvas.width / 2, canvas.height / 2);
    }

    function renderOwn() {
      const game = run.game;
      drawField(node("rowstorm-field"), game ? game.grid : R.decode(""), game?.piece,
        game?.piece && node("rowstorm-ghost").checked ? R.ghostY(game) : undefined);
      if (playing() && frozen()) {
        const veil = online() ? Controls.overlayText(ctx.t, shared.round, Math.max(0, run.resumeEnd - Date.now()))
          : ctx.t(...Controls.TEXT.pausedShort);
        if (veil) drawVeil(node("rowstorm-field"), veil);
      }
      drawPreview(node("rowstorm-hold"), game?.hold);
      drawPreview(node("rowstorm-next-1"), game?.next[0]);
      drawPreview(node("rowstorm-next-2"), game?.next[1]);
    }

    function renderStats() {
      const game = run.game;
      const levels = (shared.round?.status === "running" && online() ? shared.round.players : [])
        .filter((player) => player.alive)
        .map((player) => (player.client_id === shared.clientId && game ? R.level(game) : run.others[player.client_id]?.level || 1));
      const pieces = game ? Math.max(0, game.drawn - 3) : 0;
      const rows = [
        [ctx.t("ui.rowstorm_score", "Score"), game?.score ?? 0],
        [ctx.t("ui.rowstorm_lines", "Lines"), game?.lines ?? 0],
        [ctx.t("ui.rowstorm_level", "Level"), game ? R.level(game) : 1],
        [ctx.t("ui.rowstorm_level_average", "Average level"), R.averageLevel(levels) || "–"],
        [ctx.t("ui.rowstorm_speed", "Speed (pieces/min)"), game && playing() ? R.piecesPerMinute(pieces, Date.now() - run.startedAt) : "–"],
      ];
      node("rowstorm-stats").replaceChildren(...rows.flatMap(([label, value]) => [element("dt", label), element("dd", String(value))]));
    }

    function renderInventory() {
      const inventory = run.game?.inv || [];
      const head = inventory[0];
      node("rowstorm-current").textContent = head
        ? `${specialName(head)}:` : ctx.t("ui.rowstorm_none", "No special block");
      node("rowstorm-current").title = head ? specialInfo(head) : "";
      node("rowstorm-inventory").replaceChildren(...Array.from({ length: R.INVENTORY_MAX }, (_, i) => {
        const code = inventory[i];
        const item = element("li", code ? ICONS[code] : "", i === 0 && code ? "is-head" : "");
        if (code) {
          item.append(element("small", code));
          item.title = specialName(code);
          item.setAttribute("aria-label", specialName(code));
        }
        return item;
      }));
      node("rowstorm-discard").disabled = !playing() || !head;
    }

    function renderOpponents() {
      const players = shared.round?.players || [];
      const list = node("rowstorm-opponents");
      const places = opponentSlots(players, shared.clientId);
      const lobby = shared.round?.status === "lobby";
      const steering = lobby && (shared.canManage || shared.round.creator_id === shared.clientId);
      run.fieldCanvases = {};
      list.replaceChildren(...places.map(({ slot, player }) => {
        const item = document.createElement("li");
        const button = document.createElement("button");
        button.type = "button";
        button.className = "rowstorm-opponent";
        button.dataset.slot = String(slot);
        const place = player?.place ? ` · ${fill("ui.rowstorm_place", "place {place}", { place: player.place })}` : "";
        const label = player ? `${slotKey(slot)} ${player.name}${place}` : `${slotKey(slot)} ${ctx.t("ui.rowstorm_empty_slot", "Not playing")}`;
        const canvas = document.createElement("canvas");
        canvas.width = R.WIDTH * MINI;
        canvas.height = R.HEIGHT * MINI;
        const seen = player ? run.others[player.client_id] : null;
        drawField(canvas, R.decode(seen?.field || player?.field || ""), R.decodePiece(seen?.piece || player?.piece));
        if (player) run.fieldCanvases[player.client_id] = canvas;
        button.disabled = !player || !player.alive || !online() || !playing();
        button.setAttribute("aria-label", label);
        button.append(element("span", label), canvas);
        button.addEventListener("click", () => { fire(slot); focusField(); });
        item.append(button);
        if (player?.bot && steering) {
          const remove = element("button", "✕", "rowstorm-remove-bot");
          remove.type = "button";
          remove.title = ctx.t("ui.rowstorm_remove_bot", "Remove bot");
          remove.setAttribute("aria-label", `${remove.title}: ${player.name}`);
          remove.addEventListener("click", () => action("remove_bot", { slot }));
          item.append(remove);
        }
        return item;
      }));
      const mine = me();
      node("rowstorm-own-name").textContent = mine ? `${slotKey(mine.slot)} ${mine.name}` : `1 ${ctx.t("ui.rowstorm_you", "You")}`;
    }

    // A field update repaints that one small field; the list itself stays (with ten
    // players some fifty updates a second arrive, each used to rebuild every field).
    function drawOpponent(clientId) {
      const canvas = run.fieldCanvases?.[clientId];
      const seen = run.others[clientId];
      if (!canvas || !seen) return false;
      drawField(canvas, R.decode(seen.field || ""), R.decodePiece(seen.piece));
      return true;
    }

    function renderLog() {
      node("rowstorm-log").replaceChildren(...run.log.map((entry) => {
        const params = entry.params.special ? { ...entry.params, special: specialName(entry.params.special) } : entry.params;
        const fallback = entry.params.special ? "{special} on {to} from {from}" : "{n} row(s) added to all from {from}";
        const item = element("li", fill(entry.key, fallback, params));
        item.value = entry.number;
        return item;
      }));
      node("rowstorm-log").scrollTop = node("rowstorm-log").scrollHeight;
    }

    function addLog(type, data) {
      run.logCount += 1;
      run.log = [...run.log.slice(-11), { ...logEntry(type, data), number: run.logCount }];
      renderLog();
    }

    function renderChat() {
      const list = node("rowstorm-chat-list");
      list.replaceChildren(...ctx.chatMessages().slice(-8).map((message) => element("li", `${message.nickname}: ${message.text}`)));
      list.scrollTop = list.scrollHeight;
    }

    // LLNG-480: the ranking appears when a round ends; practising puts it away.
    function renderRanking() {
      const order = run.roundId === "practice" ? [] : ranking(shared.round);
      node("rowstorm-ranking").hidden = !order.length;
      const head = element("tr");
      head.append(...[
        ["ui.rowstorm_rank_place", "Place"], ["ui.rowstorm_rank_player", "Player"],
        ["ui.rowstorm_score", "Score"], ["ui.rowstorm_lines", "Lines"],
      ].map(([key, fallback]) => element("th", ctx.t(key, fallback))));
      node("rowstorm-ranking-table").replaceChildren(head, ...order.map((player) => {
        const row = element("tr", undefined, player.client_id === shared.clientId ? "is-self" : "");
        row.append(...[`${player.place}.`, player.name, player.score, player.lines].map((value) => element("td", String(value))));
        return row;
      }));
    }

    function renderStatus() {
      const { round, canManage, clientId } = shared;
      const mine = me();
      const lobby = round?.status === "lobby";
      const practising = run.roundId === "practice";
      const waiting = round?.waiting || [];
      const queued = waiting.some((entry) => entry.client_id === clientId);
      const taking = Boolean(mine) && !mine.left;
      node("rowstorm-create").hidden = Boolean(round && (round.status !== "finished" || taking || queued));
      node("rowstorm-join").hidden = !round || taking || queued;
      node("rowstorm-leave").hidden = !(taking || queued) || (taking && round?.status === "running"); // then: give up
      node("rowstorm-rematch").hidden = !(round?.status === "finished" && (canManage || round.creator_id === clientId));
      node("rowstorm-start").hidden = !lobby || !(canManage || round.creator_id === clientId);
      node("rowstorm-add-bot").hidden = !lobby || !(canManage || round.creator_id === clientId) || round.players.length >= MAX_PLAYERS;
      node("rowstorm-practice").hidden = round?.status === "running" && Boolean(mine?.alive);
      node("rowstorm-practice").textContent = practising
        ? ctx.t("ui.rowstorm_practice_stop", "Stop practising") : ctx.t("ui.rowstorm_practice", "Practise alone");
      node("rowstorm-record").hidden = !(canManage && round?.status === "finished" && round.duel && !round.recorded);
      let status = ctx.t("ui.rowstorm_no_round", "No round is open.");
      if (lobby) status = fill("ui.rowstorm_waiting", "Waiting for players: {names}", { names: round.players.map((p) => p.name).join(", ") });
      if (round?.status === "running") status = ctx.t("ui.rowstorm_running", "Round running.");
      const flow = Controls.flowText(ctx.t, round, 0);
      if (round?.status === "running" && flow) status += ` · ${flow}`;
      if (round?.status === "finished" && round.stopped) status = flow;
      else if (round?.status === "finished") status = ctx.t("ui.rowstorm_finished", "Round over.");
      if (waiting.length) {
        status += ` · ${fill("ui.rowstorm_next_round", "Playing from the next round: {names}", { names: waiting.map((p) => p.name).join(", ") })}`;
      }
      if (queued) status += ` · ${ctx.t("ui.rowstorm_watching", "You are watching until then.")}`;
      if (typeof round?.latency_ms === "number") {
        status += ` · ${fill("ui.rowstorm_latency", "delay to opponents about {ms} ms", { ms: round.latency_ms })}`;
      }
      node("rowstorm-status").textContent = run.message ? `${status} · ${run.message}` : status;
      const running = round?.status === "running";
      const steering = Boolean(round) && (canManage || round.creator_id === clientId);
      controls?.update(practising
        ? { pause: true, paused: run.localPaused, stop: true, reset: true, giveUp: false }
        : {
          pause: running && (Boolean(mine) || steering), paused: Boolean(round?.paused),
          stop: running && steering, reset: running && steering,
          next: round?.status === "finished",
          giveUp: running && Boolean(mine) && !mine.left,
        });
    }

    function render() {
      if (!node("rowstorm-field")) return;
      renderStatus();
      renderRanking();
      renderOwn();
      renderStats();
      renderInventory();
      renderOpponents();
    }

    function focusField() {
      node("rowstorm-field").focus({ preventScroll: true });
    }

    // ---- the running game ----
    function start(game, roundId) {
      window.clearInterval(run.timer);
      window.clearTimeout(run.switchTimer);
      Object.assign(run, {
        game, roundId, last: Date.now(), sentAt: 0, sent: "", rtt: null, reported: false, startedAt: Date.now(),
        queue: [], message: "", localPaused: false, soundDrawn: game.drawn, soundLines: game.lines,
      });
      run.timer = window.setInterval(loop, 30);
      render();
      focusField();
    }

    function stop() {
      const practised = run.roundId === "practice";
      window.clearInterval(run.timer);
      window.clearTimeout(run.switchTimer);
      run.timer = 0;
      run.roundId = "";
      run.localPaused = false;
      if (practised) ctx.partyAction("rowstorm.practice", { active: false }).catch(() => {});
      render();
    }

    function sendUpdate(now) {
      const game = run.game;
      run.sentAt = now;
      run.sent = signature();
      ctx.partyAction("rowstorm.update", {
        round: run.roundId, field: R.encode(game), piece: R.encodePiece(game), inv: game.inv.join(""), hold: game.hold,
        score: game.score, lines: game.lines, level: R.level(game), pieces: game.drawn,
        sent: now, ...(run.rtt === null ? {} : { rtt: run.rtt }),
      }).catch(() => {});
    }

    const signature = () => `${R.encode(run.game)}|${R.encodePiece(run.game)}|${run.game.inv.join("")}|${run.game.hold}`;

    // Row attacks the last lock produced; a lost request is repeated with the same nonce.
    function flushAttacks() {
      for (const attack of run.game.outbox.splice(0)) {
        if (!online()) continue;
        const payload = { round: run.roundId, count: attack.count, nonce: nonce() };
        ctx.partyAction("rowstorm.lines", payload).catch(() => ctx.partyAction("rowstorm.lines", payload).catch(() => {}));
      }
    }

    function after() {
      flushAttacks();
      const game = run.game;
      const now = Date.now();
      if (game.lines !== run.soundLines) sound("line");
      else if (game.drawn !== run.soundDrawn) sound("drop");
      run.soundLines = game.lines;
      run.soundDrawn = game.drawn;
      // At most five snapshots a second; one every two seconds keeps the latency measured.
      if (online() && !run.reported && ((signature() !== run.sent && now - run.sentAt >= 200) || now - run.sentAt >= 2000)) {
        sendUpdate(now);
      }
      if (game.over && !run.reported) {
        run.reported = true;
        sound("lose");
        run.message = fill("ui.rowstorm_over", "Your field is full. Score: {score}", { score: game.score });
        if (online()) {
          sendUpdate(now);
          ctx.partyAction("rowstorm.topout", { round: run.roundId, score: game.score }).catch(() => {});
          renderStatus();
        } else stop();
      }
      renderOwn();
    }

    function loop() {
      const now = Date.now();
      if (frozen()) {
        // The clock stands still too, so gravity does not catch up after the pause.
        run.last = now;
        // Still report every two seconds (LLNG-405): where the round runs, this is
        // the sign that the player is there; without it a pause could drop them.
        if (online() && !run.reported && now - run.sentAt >= 2000) sendUpdate(now);
        renderOwn();
        return;
      }
      const pieces = run.game.drawn;
      const lines = run.game.lines;
      R.tick(run.game, Math.min(1000, now - run.last));
      run.last = now;
      after();
      if (run.game.drawn !== pieces || run.game.lines !== lines) renderInventory();
      if (run.game.drawn !== pieces || now % 1000 < 30) renderStats();
    }

    function input(command) {
      if (!playing() || frozen()) return;
      const game = run.game;
      if (command === "left" || command === "right") sound("move");
      if (command === "cw" || command === "ccw") sound("rotate");
      if (command === "left") R.move(game, -1);
      if (command === "right") R.move(game, 1);
      if (command === "cw") R.rotate(game, 1);
      if (command === "ccw") R.rotate(game, -1);
      if (command === "down") R.softDrop(game);
      if (command === "drop") R.hardDrop(game);
      if (command === "hold") R.hold(game);
      if (command === "discard") R.useSpecial(game);
      after();
      if (["drop", "hold", "discard"].includes(command)) {
        renderInventory();
        renderStats();
      }
    }

    // ---- special blocks ----
    function applyWhenFree(change) {
      if (run.game.frozen) run.queue.push(change);
      else {
        change();
        after();
        renderInventory();
      }
    }

    function unfreeze() {
      window.clearTimeout(run.switchTimer);
      run.game.frozen = false;
      for (const change of run.queue.splice(0)) change();
      after();
      renderInventory();
    }

    async function fire(slot) {
      if (!playing() || frozen() || run.game.frozen || !run.game.inv.length) return;
      const game = run.game;
      if (!online()) {
        // Practising: the only target is oneself.
        if (slot !== 1) return;
        const code = R.useSpecial(game);
        R.applySpecial(game, code);
        addLog("special", { kind: code, to: ctx.t("ui.rowstorm_you", "You"), from: ctx.t("ui.rowstorm_you", "You") });
        after();
        renderInventory();
        return;
      }
      const target = shared.round.players.find((player) => player.slot === slot && player.alive);
      if (!target) return;
      const code = R.useSpecial(game);
      const exchange = code === "s" && target.client_id !== shared.clientId;
      if (exchange) {
        game.frozen = true;
        run.switchTimer = window.setTimeout(unfreeze, SWITCH_TIMEOUT_MS);
      }
      renderInventory();
      try {
        await ctx.partyAction("rowstorm.special", {
          round: run.roundId, kind: code, target: slot, nonce: nonce(), ...(code === "s" ? { field: R.encode(game) } : {}),
        });
      } catch (error) {
        if (run.game !== game) return;
        R.refundSpecial(game, code);
        if (exchange) unfreeze();
        run.message = ctx.partyErrorText(error);
        renderStatus();
        renderInventory();
      }
    }

    // ---- events (delivery is at least once) ----
    function fresh(type, data) {
      if (data.round !== shared.round?.id) return false;
      const key = `${type}:${data.id}`;
      if (run.seen.has(key)) return false;
      run.seen.add(key);
      return true;
    }

    const targetsMe = (data) => data.round === run.roundId && playing();

    function bindEvents() {
      ctx.onPartyEvent("rowstorm.round", () => load().catch(() => {}));
      for (const type of ["party.resync", "games.resync"]) ctx.onPartyEvent(type, () => load().catch(() => {}));
      ctx.onPartyEvent("rowstorm.field", (data) => {
        if (data.round !== shared.round?.id) return;
        if (data.client_id === shared.clientId) {
          // Own snapshot back from the server: that is what an opponent waits too.
          if (Number.isInteger(data.sent)) run.rtt = Math.max(0, Date.now() - data.sent);
          return;
        }
        run.others[data.client_id] = data;
        const player = shared.round.players.find((item) => item.client_id === data.client_id);
        if (player) player.score = data.score;
        if (ctx.isActive() && !drawOpponent(data.client_id)) renderOpponents();
      });
      ctx.onPartyEvent("rowstorm.lines", (data) => {
        if (!fresh("lines", data)) return;
        addLog("lines", data);
        if (data.from_id !== shared.clientId && targetsMe(data)) {
          sound("attack");
          applyWhenFree(() => R.addGarbage(run.game, data.count));
        }
      });
      ctx.onPartyEvent("rowstorm.special", (data) => {
        if (!fresh("special", data)) return;
        addLog("special", data);
        if (data.to_id === shared.clientId && data.kind !== "s" && targetsMe(data)) {
          sound("special");
          applyWhenFree(() => R.applySpecial(run.game, data.kind));
        }
      });
      ctx.onPartyEvent("rowstorm.switch", (data) => {
        if (!fresh("switch", data) || !targetsMe(data)) return;
        const old = R.switchGrid(run.game, data.field);
        ctx.partyAction("rowstorm.switch_back", { round: data.round, id: data.id, field: old }).catch(() => {});
        after();
      });
      ctx.onPartyEvent("rowstorm.switch_back", (data) => {
        if (!fresh("switch_back", data) || !targetsMe(data) || !run.game.frozen) return;
        R.switchGrid(run.game, data.field);
        unfreeze();
      });
      ctx.onPartyEvent("rowstorm.switch_cancel", (data) => {
        if (fresh("switch_cancel", data) && targetsMe(data) && run.game.frozen) unfreeze();
      });
      ctx.onPartyEvent("chat.message", renderChat);
      ctx.onPartyEvent("chat.deleted", renderChat);
    }

    // ---- lobby ----
    async function load() {
      try {
        const result = await ctx.partyAction("rowstorm.state");
        roundSounds(shared.round, result.round, result.client_id);
        run.resumeEnd = Date.now() + (result.round?.resume_ms || 0);
        if (shared.round?.id !== result.round?.id) {
          run.others = {};
          run.log = [];
          run.logCount = 0;
          renderLog();
        }
        shared = { round: result.round, me: result.me, clientId: result.client_id, canManage: Boolean(result.can_manage) };
      } catch (error) {
        node("rowstorm-status").textContent = ctx.partyErrorText(error);
        return;
      }
      follow();
      renderChat();
    }

    function roundSounds(previous, round, clientId) {
      const cue = Controls.flowCue(previous, round);
      if (cue) sound(cue);
      else if (previous?.id === round?.id && previous?.status === "running" && round?.status === "finished") {
        const mine = round.players.find((player) => player.client_id === clientId);
        if (mine?.place === 1) sound("win");
      }
    }

    // Start or end the local game according to the shared round.
    function follow() {
      const round = shared.round;
      const mine = me();
      if (round?.status === "running" && mine?.alive && run.roundId !== round.id) {
        const game = mine.field
          ? R.restore(round.seed, { ...mine, inv: shared.me?.inv, hold: shared.me?.hold })
          : R.createGame(round.seed);
        start(game, round.id);
      } else if (online() && (!round || round.id !== run.roundId || round.status !== "running" || !mine?.alive)) {
        stop();
      }
      ctx.setBadge(round?.status === "lobby" && !mine ? String(round.players.length) : "");
      render();
    }

    async function action(name, extra = {}) {
      try {
        await ctx.partyAction(`rowstorm.${name}`, { ...(shared.round ? { round: shared.round.id } : {}), ...extra });
        run.message = "";
      } catch (error) {
        run.message = ctx.partyErrorText(error);
      }
      await load();
    }

    function applyScale() {
      const chosen = node("rowstorm-scale").value;
      let scale = Number(chosen);
      if (!scale) scale = window.innerWidth < 1000 ? 1 : window.innerHeight >= 1100 ? 2 : window.innerHeight >= 880 ? 1.5 : 1;
      node("minigame-rowstorm").style.setProperty("--rs-scale", String(scale));
    }

    function applyText() {
      for (const [id, key, fallback] of STATIC_TEXT) if (node(id)) node(id).textContent = ctx.t(key, fallback);
      controls?.applyText();
      node("rowstorm-field").setAttribute("aria-label", ctx.t("ui.rowstorm_field", "Your field"));
      node("rowstorm-chat-input").setAttribute("aria-label", ctx.t("ui.rowstorm_chat", "Chat"));
      node("rowstorm-chat-input").placeholder = ctx.t("ui.rowstorm_chat", "Chat");
      node("rowstorm-scale").options[0].textContent = ctx.t("ui.rowstorm_scale_auto", "Automatic");
      node("rowstorm-legend").replaceChildren(...Object.keys(NAMES).map((code) => element(
        "li", `${ICONS[code]} ${specialName(code)} – ${specialInfo(code)}`)));
      for (const button of document.querySelectorAll("[data-rs-move]")) {
        const [key, fallback] = {
          left: ["ui.rowstorm_move_left", "Left"], right: ["ui.rowstorm_move_right", "Right"],
          cw: ["ui.rowstorm_turn_right", "Turn clockwise"], ccw: ["ui.rowstorm_turn_left", "Turn counter-clockwise"],
          down: ["ui.rowstorm_down", "Down"], drop: ["ui.rowstorm_drop", "Drop"], hold: ["ui.rowstorm_hold", "Hold"],
        }[button.dataset.rsMove];
        button.title = ctx.t(key, fallback);
        button.setAttribute("aria-label", button.title);
      }
      render();
      renderLog();
    }

    function startPractice() {
      run.log = [];
      run.logCount = 0;
      renderLog();
      start(R.createGame(Date.now() % 2147483647), "practice");
      ctx.partyAction("rowstorm.practice", { active: true }).catch(() => {});
    }

    function bind() {
      ctx.registerPlaying?.(playing); // the controller drives the game only while a round runs (LLNG-522)
      controls = Controls.create({
        prefix: "rowstorm", onGiveUp: () => action("leave"), t: ctx.t, isActive: ctx.isActive,
        confirm: () => run.roundId !== "practice",
        onPause: (paused) => {
          if (run.roundId !== "practice") {
            action("pause", { paused });
            return;
          }
          run.localPaused = paused;
          sound(paused ? "pause" : "resume");
          renderStatus();
          renderOwn();
          if (!paused) focusField();
        },
        onStop: () => {
          if (run.roundId === "practice") stop();
          else action("stop");
        },
        onReset: () => {
          if (run.roundId === "practice") startPractice();
          else action("reset");
        },
      });
      bindEvents();
      node("rowstorm-rematch").addEventListener("click", () => action("reset"));
      for (const name of ["create", "join", "leave", "start", "record"]) {
        node(`rowstorm-${name}`).addEventListener("click", () => action(name));
      }
      node("rowstorm-add-bot").addEventListener("click", () => action("add_bot"));
      node("rowstorm-practice").addEventListener("click", () => {
        if (run.roundId === "practice") {
          stop();
          return;
        }
        startPractice();
      });
      for (const button of document.querySelectorAll("[data-rs-move]")) {
        button.addEventListener("click", () => { input(button.dataset.rsMove); focusField(); });
      }
      node("rowstorm-discard").addEventListener("click", () => { input("discard"); focusField(); });
      node("rowstorm-own").addEventListener("click", () => { fire(me()?.slot || 1); focusField(); });
      node("rowstorm-ghost").checked = stored("ghost", "0") === "1";
      node("rowstorm-ghost").addEventListener("change", (event) => {
        store("ghost", event.target.checked ? "1" : "0");
        renderOwn();
        focusField();
      });
      node("rowstorm-scale").value = stored("scale", "auto");
      node("rowstorm-scale").addEventListener("change", (event) => { store("scale", event.target.value); applyScale(); });
      window.addEventListener("resize", applyScale);
      applyScale();
      node("rowstorm-chat").addEventListener("submit", async (event) => {
        event.preventDefault();
        const field = node("rowstorm-chat-input");
        const text = field.value.trim();
        if (!text) return;
        try {
          ctx.chatPosted((await ctx.partyAction("chat.send", { text })).chat_message);
          field.value = "";
          renderChat();
        } catch (error) {
          run.message = ctx.partyErrorText(error);
          renderStatus();
        }
      });
      node("rowstorm-chat-input").addEventListener("keydown", (event) => { if (event.key === "Escape") focusField(); });
      document.addEventListener("keydown", (event) => {
        // Only while the game is visible, and never while someone types in a field.
        if (!ctx.isActive() || !playing() || event.ctrlKey || event.altKey || event.metaKey) return;
        if (event.target.closest?.("input, textarea, select")) return;
        const slot = slotOfKey(event.key);
        const command = KEYS[event.key.toLowerCase()];
        if (slot) fire(slot);
        else if (command) input(command);
        else return;
        event.preventDefault();
      });
    }

    return { applyText, load, bind };
  }

  const api = { create, logEntry, opponentSlots, ranking, slotKey, slotOfKey };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.RowstormUI = api;
})();
