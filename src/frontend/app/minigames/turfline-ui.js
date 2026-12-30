// Turfline (LLNG-649): the window part. The server runs the simulation and sends
// the heads and the cells that changed hands; this file keeps a copy of the
// ground, draws it from above with raised edges, follows the own head and sends
// the wanted heading. ctx hands in the launcher's helpers.
(() => {
  const NODE = typeof module !== "undefined" && module.exports;
  const Controls = NODE ? require("./controls.js") : window.MinigameControls;
  const playSound = (name) => { if (!NODE) window.MinigameSound?.play(name); };
  const COLOURS = ["#22d3ee", "#f472b6", "#a3e635", "#fbbf24", "#a78bfa", "#fb7185", "#34d399", "#60a5fa", "#f97316", "#e879f9", "#facc15", "#94a3b8"];
  const slotColour = (slot) => COLOURS[(slot - 1) % COLOURS.length];
  const STATIC_TEXT = [
    ["turfline-rules", "ui.turfline_rules", "Leave your ground, draw a loop and come home: everything inside is yours. Cut a rival's line before they are back. Your own line and the wall are deadly."],
    ["turfline-create", "ui.turfline_create", "Open a round"], ["turfline-join", "ui.turfline_join", "Join"],
    ["turfline-leave", "ui.turfline_leave", "Leave"], ["turfline-add-bot", "ui.turfline_add_bot", "Add bot"],
    ["turfline-start", "ui.turfline_start", "Start"], ["turfline-rematch", "ui.turfline_rematch", "Play again"],
    ["turfline-record", "ui.turfline_record", "Enter into tournament"],
    ["turfline-coop-label", "ui.turfline_coop", "Together against the bots"],
    ["turfline-respawn-label", "ui.turfline_respawn", "Come back after being cut"],
    ["turfline-minutes-label", "ui.turfline_minutes", "Minutes"],
    ["turfline-players-label", "ui.turfline_players", "Players"],
    ["turfline-keys", "ui.turfline_keys", "Steer with the mouse, with WASD or the arrows, or drag on the field. You always drive; you only choose where to."],
  ];
  const KEY_HEADINGS = { arrowup: [0, -1], w: [0, -1], arrowdown: [0, 1], s: [0, 1], arrowleft: [-1, 0], a: [-1, 0], arrowright: [1, 0], d: [1, 0] };
  const SEND_EVERY_MS = 66;
  const FEED_MS = 5000;
  const LIFT = 0.7; // cells: how far the ground stands above the floor

  // ---- pure helpers (tested in Node) ----
  function headingFor(keys) {
    let x = 0, y = 0;
    for (const key of keys) {
      const step = KEY_HEADINGS[key];
      if (step) { x += step[0]; y += step[1]; }
    }
    return x || y ? Math.atan2(y, x) : null;
  }

  function fillRuns(ground, owner, pairs) {
    for (let index = 0; index + 1 < pairs.length; index += 2) ground.fill(owner, pairs[index], pairs[index] + pairs[index + 1]);
  }

  // The whole grid from [owner, length, ...] pairs.
  function decodeGround(pairs, size) {
    const ground = new Uint8Array(size * size);
    let at = 0;
    for (let index = 0; index + 1 < pairs.length; index += 2) {
      ground.fill(pairs[index], at, at + pairs[index + 1]);
      at += pairs[index + 1];
    }
    return ground;
  }

  function viewFrom(round) {
    const players = new Map();
    for (const player of round.players) {
      players.set(player.slot, {
        ...player, line: (player.line || []).map((point) => [...point]), px: player.x, py: player.y, pa: player.angle,
      });
    }
    return {
      size: round.grid, radius: round.radius, arena: round.arena, tick: round.tick, heat: round.heat, leftMs: round.left_ms,
      players, ground: decodeGround(round.ground || [], round.grid), changed: true,
    };
  }

  // One tick from the server; returns false when ticks are missing and the state must be read again.
  function applyTick(view, data) {
    if (data.at !== undefined && data.at < view.tick) return true; // the state is newer than this part
    if (data.tick !== undefined && data.tick <= view.tick) return true; // already in the state
    if (data.tick !== undefined && data.tick > view.tick + 1) return false;
    for (const [owner, pairs] of data.ground || []) {
      fillRuns(view.ground, owner, pairs);
      view.changed = true;
    }
    if (data.heads) {
      view.tick = data.tick;
      view.leftMs = data.left_ms;
      for (const [slot, x, y, angle, alive, outside, cells] of data.heads) {
        const player = view.players.get(slot);
        if (!player) continue;
        const jumped = !player.alive; // just came back: no sliding across the arena
        Object.assign(player, { px: jumped ? x : player.x, py: jumped ? y : player.y, pa: jumped ? angle : player.angle, x, y, angle, alive: Boolean(alive), cells });
        if (alive && outside) player.line.push([x, y]);
        else player.line = [];
      }
    }
    return true;
  }

  const percent = (cells, arena) => (arena ? (100 * cells) / arena : 0);
  const ranking = (players) => [...players].sort((a, b) => b.cells - a.cells || b.kills - a.kills || a.slot - b.slot);

  function statusLine(t, round, clientId) {
    if (!round) return t("ui.turfline_idle", "No round yet. Open one, add bots or wait for friends.");
    const flow = Controls.flowText(t, round);
    if (flow && !(round.status === "finished" && round.stopped)) return flow;
    if (round.status === "lobby") {
      return t("ui.turfline_lobby", "Waiting: {n} players. The host starts.").replace("{n}", String(round.players.length));
    }
    if (round.status === "finished") {
      if (round.stopped) return t("ui.minigame_stopped", "The game was stopped.");
      if (round.coop) {
        return round.winner_team === "players" ? t("ui.turfline_coop_won", "Your team holds more ground than the bots.") : t("ui.turfline_coop_lost", "The bots hold more ground.");
      }
      return t("ui.turfline_winner", "{name} wins.").replace("{name}", round.winner);
    }
    const mine = round.players.find((player) => player.client_id === clientId);
    return mine ? t("ui.turfline_running", "Win as much ground as you can.") : t("ui.turfline_watching", "You are watching.");
  }

  function stageHeight(top, viewport, reserve) {
    return Math.max(320, Math.round(viewport - top - reserve));
  }

  function create(ctx) {
    const sound = (name) => { if (ctx.isActive()) playSound(name); };
    const node = (id) => document.getElementById(id);
    const t = (key, fallback) => ctx.t(key, fallback);
    let shared = { round: null, clientId: "", canManage: false };
    let view = null;
    let controls = null;
    let loading = false;
    let queued = [];
    const scene = {
      frame: 0, tickAt: 0, tickMs: 67, camera: null, lastFrame: 0, top: null, side: null, feed: [], particles: [],
      message: "", resumeEnd: 0, countdownEnd: 0, shownCount: "",
    };
    const input = { held: new Set(), drag: null, angle: null, sent: null, sentAt: 0 };
    const me = () => shared.round?.players.find((player) => player.client_id === shared.clientId) || null;
    const myHead = () => (view && me() ? view.players.get(me().slot) : null);
    const canSteer = () => Boolean(shared.round) && (shared.round.creator_id === shared.clientId || shared.canManage);
    const playing = () => ["countdown", "running"].includes(shared.round?.status) && Boolean(me());

    // ---- ground pictures ----
    // Each cell is drawn with cut corners, so borders run smoothly instead of as stairs.
    function paintGround(canvas, shade) {
      const size = view.size, cell = canvas.width / size, cut = cell / 2;
      const g = canvas.getContext("2d");
      g.clearRect(0, 0, canvas.width, canvas.height);
      const owner = (x, y) => (x < 0 || y < 0 || x >= size || y >= size ? 0 : view.ground[y * size + x]);
      const paths = new Map();
      const pathOf = (slot) => {
        let path = paths.get(slot);
        if (!path) paths.set(slot, (path = new Path2D()));
        return path;
      };
      for (let y = 0; y < size; y += 1) {
        for (let x = 0; x < size; x += 1) {
          const slot = owner(x, y);
          if (!slot) continue;
          const path = pathOf(slot), l = x * cell, top = y * cell, r = l + cell, bottom = top + cell;
          const up = owner(x, y - 1) === slot, down = owner(x, y + 1) === slot, left = owner(x - 1, y) === slot, right = owner(x + 1, y) === slot;
          path.moveTo(l + (!up && !left ? cut : 0), top);
          path.lineTo(r - (!up && !right ? cut : 0), top);
          path.lineTo(r, top + (!up && !right ? cut : 0));
          path.lineTo(r, bottom - (!down && !right ? cut : 0));
          path.lineTo(r - (!down && !right ? cut : 0), bottom);
          path.lineTo(l + (!down && !left ? cut : 0), bottom);
          path.lineTo(l, bottom - (!down && !left ? cut : 0));
          path.lineTo(l, top + (!up && !left ? cut : 0));
          path.closePath();
        }
      }
      for (const [slot, path] of paths) {
        g.fillStyle = shade(slotColour(slot));
        g.fill(path);
        g.strokeStyle = g.fillStyle; // closes the hairlines between neighbouring cells
        g.lineWidth = 0.6;
        g.stroke(path);
      }
    }

    function darken(colour) {
      const value = Number.parseInt(colour.slice(1), 16);
      return `rgb(${(value >> 16) * 0.45}, ${((value >> 8) & 255) * 0.45}, ${(value & 255) * 0.45})`;
    }

    function groundPictures() {
      if (!scene.top) {
        scene.top = document.createElement("canvas");
        scene.side = document.createElement("canvas");
      }
      const pixels = view.size * 6;
      if (scene.top.width !== pixels) for (const canvas of [scene.top, scene.side]) canvas.width = canvas.height = pixels;
      paintGround(scene.top, (colour) => colour);
      paintGround(scene.side, darken);
      view.changed = false;
    }

    // ---- drawing ----
    function fitStage() {
      if (document.body.classList.contains("minigame-fullscreen")) return; // fullscreen.js sizes it
      const stage = node("turfline-stage");
      const top = stage.getBoundingClientRect().top + window.scrollY;
      const spectrum = document.body.classList.contains("fx-spectrum-on") ? 44 : 0;
      const height = `${stageHeight(top, window.innerHeight, 44 + spectrum)}px`;
      if (stage.style.height !== height) stage.style.height = height;
    }

    function resize() {
      const canvas = node("turfline-canvas");
      fitStage();
      const box = canvas.parentElement.getBoundingClientRect();
      const [width, height] = Controls.renderSize(box.width, box.height, window.devicePixelRatio);
      if (canvas.width !== width || canvas.height !== height) Object.assign(canvas, { width, height });
    }

    // The own head in the middle, a little further out the more ground one holds; without one the whole arena.
    function cameraTarget(progress) {
      const head = myHead();
      const canvas = node("turfline-canvas");
      const short = Math.min(canvas.width, canvas.height);
      if (!view || !head || !head.alive) {
        const span = (view ? view.radius : 73) * 2 + 6;
        const middle = (view ? view.size : 150) / 2;
        return { x: middle, y: middle, zoom: short / span };
      }
      const span = 36 + 60 * Math.sqrt(head.cells / view.arena);
      return { x: head.px + (head.x - head.px) * progress, y: head.py + (head.y - head.py) * progress, zoom: short / span };
    }

    function headAt(player, progress) {
      const turn = ((player.angle - player.pa + 3 * Math.PI) % (2 * Math.PI)) - Math.PI;
      return [player.px + (player.x - player.px) * progress, player.py + (player.y - player.py) * progress, player.pa + turn * progress];
    }

    function drawCrown(g, x, y, size) {
      g.fillStyle = "#ffd54a";
      g.beginPath();
      g.moveTo(x - size, y);
      g.lineTo(x - size, y - size);
      g.lineTo(x - size / 2, y - size / 2);
      g.lineTo(x, y - size * 1.3);
      g.lineTo(x + size / 2, y - size / 2);
      g.lineTo(x + size, y - size);
      g.lineTo(x + size, y);
      g.closePath();
      g.fill();
    }

    function draw(now) {
      const canvas = node("turfline-canvas");
      const g = canvas.getContext("2d");
      const progress = Math.max(0, Math.min(1, (now - scene.tickAt) / scene.tickMs));
      const seconds = Math.min(0.1, Math.max(0, (now - scene.lastFrame) / 1000));
      scene.lastFrame = now;
      const target = cameraTarget(progress);
      if (!scene.camera) scene.camera = { ...target };
      const ease = 1 - Math.exp(-seconds / 0.12), slow = 1 - Math.exp(-seconds / 0.45);
      scene.camera.x += (target.x - scene.camera.x) * ease;
      scene.camera.y += (target.y - scene.camera.y) * ease;
      scene.camera.zoom += (target.zoom - scene.camera.zoom) * slow;
      const { x, y, zoom } = scene.camera;
      g.setTransform(1, 0, 0, 1, 0, 0);
      g.fillStyle = "#03060d";
      g.fillRect(0, 0, canvas.width, canvas.height);
      const size = view ? view.size : 150, radius = view ? view.radius : 73, middle = size / 2;
      g.setTransform(zoom, 0, 0, zoom, canvas.width / 2 - x * zoom, canvas.height / 2 - y * zoom);
      g.fillStyle = "#0b1424";
      g.beginPath();
      g.arc(middle, middle, radius, 0, Math.PI * 2);
      g.fill();
      g.save();
      g.clip();
      g.strokeStyle = "rgba(34, 229, 255, 0.07)";
      g.lineWidth = 1 / zoom;
      g.beginPath();
      for (let line = 0; line <= size; line += 5) {
        g.moveTo(line, 0); g.lineTo(line, size);
        g.moveTo(0, line); g.lineTo(size, line);
      }
      g.stroke();
      if (view) {
        if (view.changed) groundPictures();
        g.drawImage(scene.side, 0, LIFT, size, size);
        g.drawImage(scene.top, 0, 0, size, size);
      }
      g.restore();
      g.strokeStyle = "#ff5c7a";
      g.lineWidth = 0.8;
      g.beginPath();
      g.arc(middle, middle, radius + 0.4, 0, Math.PI * 2);
      g.stroke();
      if (!view) return;
      const leader = ranking(view.players.values())[0];
      for (const player of view.players.values()) {
        if (!player.alive) continue;
        const colour = slotColour(player.slot);
        const [hx, hy, angle] = headAt(player, progress);
        if (player.line.length) {
          g.strokeStyle = colour;
          g.globalAlpha = 0.55;
          g.lineWidth = 1;
          g.lineCap = "round";
          g.lineJoin = "round";
          g.beginPath();
          player.line.slice(0, -1).forEach(([lx, ly], index) => (index ? g.lineTo(lx, ly) : g.moveTo(lx, ly)));
          g.lineTo(hx, hy);
          g.stroke();
          g.globalAlpha = 1;
        }
        for (const [lift, fill] of [[LIFT, darken(colour)], [0, colour]]) {
          g.save();
          g.translate(hx, hy + lift - 0.4);
          g.rotate(angle);
          g.fillStyle = fill;
          g.beginPath();
          g.roundRect(-0.9, -0.9, 1.8, 1.8, 0.45);
          g.fill();
          if (!lift) {
            g.strokeStyle = player.client_id === shared.clientId ? "#ffffff" : "rgba(255,255,255,0.35)";
            g.lineWidth = 0.18;
            g.stroke();
          }
          g.restore();
        }
        if (player === leader) drawCrown(g, hx, hy - 1.7, 0.85);
        g.font = "1.5px system-ui, sans-serif";
        g.textAlign = "center";
        g.fillStyle = "#e9fbff";
        g.fillText(player.name, hx, hy - (player === leader ? 3.3 : 2));
      }
      scene.particles = scene.particles.filter((particle) => now - particle.born < 900);
      for (const particle of scene.particles) {
        const age = (now - particle.born) / 1000;
        g.globalAlpha = Math.max(0, 1 - age / 0.9);
        g.fillStyle = particle.colour;
        g.fillRect(particle.x + particle.vx * age - 0.3, particle.y + particle.vy * age - 0.3, 0.6, 0.6);
      }
      g.globalAlpha = 1;
      drawHud(g, canvas, now, leader);
    }

    function panel(g, x, y, width, height) {
      g.fillStyle = "rgba(3, 6, 13, 0.72)";
      g.fillRect(x, y, width, height);
      g.strokeStyle = "rgba(34, 229, 255, 0.35)";
      g.lineWidth = 1;
      g.strokeRect(x + 0.5, y + 0.5, width - 1, height - 1);
    }

    // Leaders top right, minimap bottom left, takedowns top left, the own figures at the top.
    function drawHud(g, canvas, now, leader) {
      g.setTransform(1, 0, 0, 1, 0, 0);
      const unit = Math.max(11, Math.min(18, canvas.height / 40));
      g.font = `600 ${unit}px system-ui, sans-serif`;
      g.textBaseline = "middle";
      const top = ranking(view.players.values()).slice(0, 5);
      const width = unit * 13, left = canvas.width - width - unit * 0.6;
      panel(g, left, unit * 0.6, width, unit * (top.length * 1.45 + 0.7));
      top.forEach((player, index) => {
        const y = unit * (1.65 + index * 1.45);
        g.fillStyle = slotColour(player.slot);
        g.fillRect(left + unit * 0.6, y - unit * 0.4, unit * 0.8, unit * 0.8);
        g.textAlign = "left";
        g.fillStyle = player.client_id === shared.clientId ? "#ffffff" : "#b9d8e4";
        g.fillText(`${index + 1}. ${player.name}`, left + unit * 1.9, y, width - unit * 6);
        g.textAlign = "right";
        g.fillText(`${percent(player.cells, view.arena).toFixed(1)} %`, left + width - unit * 0.6, y);
      });
      const mine = myHead();
      const left_s = Math.max(0, Math.ceil(view.leftMs / 1000));
      const clock = `${Math.floor(left_s / 60)}:${String(left_s % 60).padStart(2, "0")}`;
      let figures = clock;
      if (mine) figures += `   ·   ${percent(mine.cells, view.arena).toFixed(1)} %   ·   ${t("ui.turfline_kills", "{n} cut").replace("{n}", String(mine.kills))}`;
      if (shared.round?.coop) {
        const team = (bot) => percent([...view.players.values()].filter((player) => player.bot === bot).reduce((sum, player) => sum + player.cells, 0), view.arena).toFixed(1);
        figures += `   ·   ${t("ui.turfline_team", "Team {a} % : {b} % Bots").replace("{a}", team(false)).replace("{b}", team(true))}`;
      }
      g.textAlign = "center";
      const span = g.measureText(figures).width + unit * 1.4;
      panel(g, (canvas.width - span) / 2, canvas.height - unit * 2.4, span, unit * 1.8);
      g.fillStyle = "#e9fbff";
      g.fillText(figures, canvas.width / 2, canvas.height - unit * 1.5);
      scene.feed = scene.feed.filter((entry) => now - entry.at < FEED_MS);
      g.textAlign = "left";
      scene.feed.slice(-5).forEach((entry, index) => {
        g.globalAlpha = Math.min(1, (FEED_MS - (now - entry.at)) / 800);
        g.fillStyle = entry.colour;
        g.fillText(entry.text, unit * 0.8, unit * (1.3 + index * 1.4));
      });
      g.globalAlpha = 1;
      // Minimap: the arena, the own ground, the own head and the leader.
      const map = Math.max(90, Math.min(200, canvas.height * 0.22));
      const mx = unit * 0.6, my = canvas.height - map - unit * 0.6, scale = map / view.size;
      g.fillStyle = "rgba(3, 6, 13, 0.75)";
      g.beginPath();
      g.arc(mx + map / 2, my + map / 2, map / 2, 0, Math.PI * 2);
      g.fill();
      g.strokeStyle = "rgba(34, 229, 255, 0.5)";
      g.stroke();
      if (mine) {
        g.fillStyle = slotColour(mine.slot);
        for (let cy = 0; cy < view.size; cy += 2) {
          for (let cx = 0; cx < view.size; cx += 2) {
            if (view.ground[cy * view.size + cx] === mine.slot) g.fillRect(mx + cx * scale, my + cy * scale, scale * 2 + 0.3, scale * 2 + 0.3);
          }
        }
        if (mine.alive) {
          g.fillStyle = "#ffffff";
          g.beginPath();
          g.arc(mx + mine.x * scale, my + mine.y * scale, 3.5, 0, Math.PI * 2);
          g.fill();
        }
      }
      if (leader?.alive && leader !== mine) drawCrown(g, mx + leader.x * scale, my + leader.y * scale, 5);
    }

    // ---- input ----
    function steer(now) {
      if (!playing() || input.angle === null || shared.round.paused) return;
      if (now - input.sentAt < SEND_EVERY_MS) return;
      if (input.sent !== null && Math.abs(Math.atan2(Math.sin(input.angle - input.sent), Math.cos(input.angle - input.sent))) < 0.03) return;
      input.sent = input.angle;
      input.sentAt = now;
      ctx.partyAction("turfline.steer", { round: shared.round.id, angle: input.angle, seq: Date.now() }).catch(() => {});
    }

    function pointer(event) {
      if (!playing()) return;
      const canvas = node("turfline-canvas");
      const box = canvas.getBoundingClientRect();
      const x = event.clientX - box.left, y = event.clientY - box.top;
      if (event.pointerType === "touch") {
        // A joystick where the finger came down.
        if (event.type === "pointerdown") input.drag = [x, y];
        else if (input.drag && Math.hypot(x - input.drag[0], y - input.drag[1]) > 12) input.angle = Math.atan2(y - input.drag[1], x - input.drag[0]);
        event.preventDefault();
        return;
      }
      const head = myHead();
      if (!head || !scene.camera) return;
      const scale = canvas.width / box.width;
      const dx = x * scale - (canvas.width / 2 + (head.x - scene.camera.x) * scene.camera.zoom);
      const dy = y * scale - (canvas.height / 2 + (head.y - scene.camera.y) * scene.camera.zoom);
      if (Math.hypot(dx, dy) > 8) input.angle = Math.atan2(dy, dx);
    }

    // ---- the frame loop ----
    function frame(now) {
      scene.frame = 0;
      if (!ctx.isActive() || !shared.round || shared.round.status === "lobby") {
        window.LLNGFx?.setBusy(false);
        if (ctx.isActive()) ensureLoop(); // gone or a lobby again: one still picture, without overlay
        return;
      }
      const finished = shared.round.status === "finished";
      window.LLNGFx?.setBusy(!finished);
      // Asked for first: an error while drawing must not freeze the picture for good.
      scene.frame = window.requestAnimationFrame(frame);
      resize();
      steer(now);
      draw(now);
      renderOverlay();
    }

    function ensureLoop() {
      if (scene.frame || !ctx.isActive()) return;
      if (shared.round && shared.round.status !== "lobby") {
        scene.frame = window.requestAnimationFrame(frame);
        return;
      }
      resize();
      scene.camera = null;
      draw(performance.now());
      node("turfline-overlay").hidden = true;
      node("turfline-end").hidden = true;
    }

    // ---- panel ----
    function renderOverlay() {
      const round = shared.round;
      const overlay = node("turfline-overlay");
      let text = Controls.overlayText(t, round, Math.max(0, scene.resumeEnd - performance.now()));
      const head = myHead();
      if (!text && round?.status === "countdown") {
        const left = Math.ceil(Math.max(0, scene.countdownEnd - performance.now()) / 1000);
        text = left > 0 ? String(left) : t("ui.turfline_go", "Go!");
        if (text !== scene.shownCount) sound(left > 0 ? "tick" : "go");
      } else if (!text && round?.status === "running" && head && !head.alive && round.respawn) {
        text = t("ui.turfline_returning", "Cut! Back in a moment.");
      }
      scene.shownCount = round?.status === "countdown" ? text : "";
      if (overlay.textContent !== text) overlay.textContent = text;
      overlay.hidden = !text;
      renderEnd(head);
    }

    // The end screen: after the round, or once one is out for good.
    function renderEnd(head) {
      const round = shared.round;
      const mine = me();
      const out = round?.status === "running" && !round.respawn && head && !head.alive;
      const done = round?.status === "finished" && !round.stopped;
      const box = node("turfline-end");
      box.hidden = !(out || done);
      if (box.hidden) return;
      node("turfline-end-title").textContent = out ? t("ui.turfline_out", "You are out") : statusLine(t, round, shared.clientId);
      const lines = [];
      if (mine) {
        lines.push(t("ui.turfline_end_share", "Ground: {n} %").replace("{n}", percent(mine.alive ? mine.cells : mine.final, round.arena).toFixed(1)));
        lines.push(t("ui.turfline_end_kills", "Rivals cut: {n}").replace("{n}", String(mine.kills)));
        lines.push(t("ui.turfline_end_lived", "Time on the field: {n} s").replace("{n}", String(mine.lived)));
      }
      const text = lines.join("\n");
      if (node("turfline-end-stats").textContent !== text) node("turfline-end-stats").textContent = text;
      node("turfline-end-again").hidden = !(done && canSteer());
      node("turfline-end-again").textContent = t("ui.turfline_rematch", "Play again");
    }

    function renderPlayers() {
      const list = node("turfline-players");
      const round = shared.round;
      list.replaceChildren();
      for (const player of round?.players || []) {
        const item = document.createElement("li");
        item.className = "glowtrail-rider";
        item.style.setProperty("--rider", slotColour(player.slot));
        const name = document.createElement("span");
        name.className = "glowtrail-rider-name";
        name.textContent = player.name + (player.bot ? ` · ${t("ui.turfline_bot", "bot")}` : "");
        const wins = document.createElement("span");
        wins.className = "glowtrail-rider-wins";
        wins.textContent = t("ui.turfline_wins", "{n} wins").replace("{n}", String(player.wins));
        item.append(name, wins);
        if (player.place && round.status === "finished") {
          const place = document.createElement("span");
          place.className = "glowtrail-rider-place";
          place.textContent = `#${player.place}`;
          item.append(place);
        }
        if (player.bot && canSteer() && ["lobby", "finished"].includes(round.status)) {
          const remove = document.createElement("button");
          remove.type = "button";
          remove.textContent = "✕";
          remove.title = t("ui.turfline_remove_bot", "Remove bot");
          remove.setAttribute("aria-label", remove.title);
          remove.addEventListener("click", () => action("remove_bot", { slot: player.slot }));
          item.append(remove);
        }
        list.append(item);
      }
    }

    function render() {
      const round = shared.round;
      const mine = me();
      const status = round?.status || "";
      const show = (id, visible) => { node(id).hidden = !visible; };
      const open = ["lobby", "finished"].includes(status);
      const active = ["countdown", "running"].includes(status);
      show("turfline-create", !round || status === "finished" && !mine);
      show("turfline-join", open && !mine && round.players.length < round.max_players);
      show("turfline-leave", Boolean(mine) && open);
      show("turfline-add-bot", open && canSteer() && round.players.length < round.max_players);
      show("turfline-start", status === "lobby" && canSteer());
      show("turfline-rematch", status === "finished" && canSteer());
      show("turfline-options", open && Boolean(round));
      for (const key of ["coop", "respawn"]) {
        node(`turfline-${key}`).checked = Boolean(round?.[key]);
        node(`turfline-${key}`).disabled = !canSteer();
      }
      node("turfline-minutes").value = String(round?.minutes || 5);
      node("turfline-minutes").disabled = !canSteer();
      show("turfline-record", status === "finished" && shared.canManage && !round.recorded && !round.stopped && !round.coop && round.duel);
      node("turfline-status").textContent = scene.message || statusLine(t, round, shared.clientId);
      controls?.update({
        pause: active && (Boolean(mine) || canSteer()), paused: Boolean(round?.paused),
        stop: active && canSteer(), reset: (active || status === "finished") && canSteer(),
        next: status === "finished",
        giveUp: active && Boolean(mine),
      });
      renderPlayers();
      ctx.setBadge(status === "lobby" && !mine ? String(round.players.length) : "");
    }

    // ---- server ----
    async function load() {
      loading = true;
      queued = [];
      try {
        const result = await ctx.partyAction("turfline.state");
        const previous = shared.round;
        shared = { round: result.round, clientId: result.client_id, canManage: Boolean(result.can_manage) };
        roundSounds(previous, shared.round);
        if (previous?.id !== shared.round?.id || previous?.heat !== shared.round?.heat) {
          scene.feed = [];
          Object.assign(input, { angle: null, sent: null });
          input.held.clear();
          scene.camera = null;
        }
      } catch (error) {
        scene.message = ctx.partyErrorText(error);
        render();
        return;
      } finally {
        loading = false;
      }
      const round = shared.round;
      view = round && round.status !== "lobby" ? viewFrom(round) : null;
      scene.tickMs = round?.tick_ms || scene.tickMs;
      scene.tickAt = performance.now();
      if (round?.status === "countdown") scene.countdownEnd = performance.now() + (round.countdown_ms || 0);
      scene.resumeEnd = performance.now() + (round?.resume_ms || 0);
      for (const data of queued.splice(0)) if (view && data.round === round.id && data.heat === view.heat) applyTick(view, data);
      render();
      ensureLoop();
    }

    function roundSounds(previous, round) {
      const cue = Controls.flowCue(previous, round);
      if (cue) sound(cue);
      else if (previous?.id === round?.id && previous?.status !== "finished" && round?.status === "finished") {
        const mine = round.players.find((player) => player.client_id === shared.clientId);
        if (mine) sound(mine.place === 1 ? "win" : "lose");
      }
    }

    // While a heat runs, the list of players changes often: take it over without reading the ground again.
    function onRound(data) {
      const next = data?.round;
      const current = shared.round;
      if (!next || !current || !view || next.id !== current.id || next.heat !== current.heat || next.status !== current.status
          || next.paused !== current.paused || next.players.length !== current.players.length) {
        load().catch(() => {});
        return;
      }
      shared.round = next;
      for (const player of next.players) {
        const known = view.players.get(player.slot);
        if (known) Object.assign(known, { name: player.name, kills: player.kills, client_id: player.client_id });
      }
      render();
    }

    async function action(name, extra = {}) {
      try {
        await ctx.partyAction(`turfline.${name}`, { ...(shared.round ? { round: shared.round.id } : {}), ...extra });
        scene.message = "";
      } catch (error) {
        scene.message = ctx.partyErrorText(error);
      }
      await load();
    }

    function takedown([slot, by]) {
      const victim = view.players.get(slot);
      if (!victim) return;
      const colour = slotColour(slot);
      for (let index = 0; index < 40; index += 1) {
        const angle = Math.random() * Math.PI * 2, speed = 3 + Math.random() * 12;
        scene.particles.push({ x: victim.x, y: victim.y, vx: Math.cos(angle) * speed, vy: Math.sin(angle) * speed, born: performance.now(), colour });
      }
      const killer = view.players.get(by);
      const text = killer && by !== slot
        ? t("ui.turfline_feed_cut", "{by} cut {name}").replace("{by}", killer.name).replace("{name}", victim.name)
        : by === slot
          ? t("ui.turfline_feed_self", "{name} ran into their own line").replace("{name}", victim.name)
          : t("ui.turfline_feed_out", "{name} is out").replace("{name}", victim.name);
      scene.feed.push({ text, colour: killer ? slotColour(by) : colour, at: performance.now() });
      if (me()?.slot === slot) sound("crash");
      else if (me()?.slot === by) sound("pickup");
    }

    function onTick(data) {
      if (loading) {
        queued.push(data);
        return;
      }
      if (!shared.round || !view || data.round !== shared.round.id) return;
      for (const kill of data.kills || []) takedown(kill);
      if (data.heat !== view.heat || !applyTick(view, data)) {
        load().catch(() => {});
        return;
      }
      const head = myHead();
      if (head && !head.alive) input.sent = null; // send the heading again once back
      if (data.heads) {
        scene.tickAt = performance.now();
        if (shared.round.status === "countdown") {
          shared.round.status = "running";
          render();
        }
      }
      ensureLoop();
    }

    function applyText() {
      for (const [id, key, fallback] of STATIC_TEXT) if (node(id)) node(id).textContent = t(key, fallback);
      controls?.applyText();
      node("turfline-canvas").setAttribute("aria-label", t("ui.turfline_canvas", "Arena"));
      render();
    }

    function bind() {
      ctx.registerPlaying?.(() => shared.round?.status === "running" && Boolean(me()));
      controls = Controls.create({
        prefix: "turfline", t, isActive: ctx.isActive,
        onPause: (paused) => action("pause", { paused }), onStop: () => action("stop"), onReset: () => action("reset"),
        onGiveUp: () => action("leave"),
      });
      ctx.onPartyEvent("turfline.round", onRound);
      ctx.onPartyEvent("turfline.tick", onTick);
      for (const type of ["party.resync", "games.resync"]) ctx.onPartyEvent(type, () => load().catch(() => {}));
      for (const name of ["create", "join", "leave", "start", "rematch", "record"]) {
        node(`turfline-${name}`).addEventListener("click", () => action(name));
      }
      node("turfline-add-bot").addEventListener("click", () => action("add_bot"));
      node("turfline-end-again").addEventListener("click", () => action("rematch"));
      for (const key of ["coop", "respawn"]) {
        node(`turfline-${key}`).addEventListener("change", (event) => action("configure", { [key]: event.target.checked }));
      }
      node("turfline-minutes").addEventListener("change", (event) => action("configure", { minutes: Number(event.target.value) }));
      const canvas = node("turfline-canvas");
      for (const type of ["pointerdown", "pointermove"]) canvas.addEventListener(type, pointer);
      for (const type of ["pointerup", "pointercancel"]) canvas.addEventListener(type, () => { input.drag = null; });
      const keys = (event) => {
        const key = event.key.toLowerCase();
        if (!KEY_HEADINGS[key]) return;
        if (event.type === "keyup") {
          input.held.delete(key);
        } else {
          if (!ctx.isActive() || !playing() || event.ctrlKey || event.altKey || event.metaKey) return;
          if (event.target.closest?.("input, textarea, select")) return;
          input.held.add(key);
          event.preventDefault();
        }
        const heading = headingFor(input.held);
        if (heading !== null) input.angle = heading;
      };
      document.addEventListener("keydown", keys);
      document.addEventListener("keyup", keys);
      window.addEventListener("blur", () => input.held.clear());
      window.addEventListener("resize", () => ensureLoop());
    }

    return { applyText, load: () => load(), bind };
  }

  const api = { create, headingFor, decodeGround, viewFrom, applyTick, ranking, percent, statusLine, stageHeight, slotColour };
  if (NODE) module.exports = api;
  else window.TurflineUI = api;
})();
