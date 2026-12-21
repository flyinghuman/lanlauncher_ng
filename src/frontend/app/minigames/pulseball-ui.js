// Pulseball (LLNG-386): the window part. The server runs the match and sends
// snapshots 30 times a second on the game channel. This file sends only the
// held keys, predicts the own dome right away (so steering feels direct) and
// extrapolates ball and other domes to the present with the shared physics.
(() => {
  const NODE = typeof module !== "undefined" && module.exports;
  const P = NODE ? require("./pulseball-physics.js") : window.PulseballPhysics;
  const Controls = NODE ? require("./controls.js") : window.MinigameControls;
  const playSound = (name) => { if (!NODE) window.MinigameSound?.play(name); };
  const { C } = P;
  const VIEW_HEIGHT = 480;
  const FLOOR = 440; // canvas y of the floor in arena units
  const TEAM_COLOURS = ["#22e5ff", "#ff3df2"];
  const OWN_RIM = "#ffe14a";
  const STATIC_TEXT = [
    ["pulseball-rules", "ui.pulseball_rules", "Keep the ball off the floor on your side and bounce it over the net. At most three touches per team; every rally scores. The first team to reach the chosen number of points with a lead of two wins."],
    ["pulseball-create", "ui.pulseball_create", "Open a match"], ["pulseball-join", "ui.pulseball_join", "Join"],
    ["pulseball-leave", "ui.pulseball_leave", "Leave"], ["pulseball-switch", "ui.pulseball_switch", "Switch team"],
    ["pulseball-add-bot", "ui.pulseball_add_bot", "Add bot"], ["pulseball-start", "ui.pulseball_start", "Start"],
    ["pulseball-rematch", "ui.pulseball_rematch", "Rematch"], ["pulseball-record", "ui.pulseball_record", "Enter into tournament"],
    ["pulseball-points-label", "ui.pulseball_points_label", "Points to win"],
    ["pulseball-keys", "ui.pulseball_keys", "Left/right or A/D move, up, W or space jumps."],
  ];
  const TEAM_TEXT = [["ui.pulseball_team_left", "Left"], ["ui.pulseball_team_right", "Right"]];

  function fill(text, params) {
    return Object.entries(params).reduce((out, [key, value]) => out.split(`{${key}}`).join(String(value)), text);
  }

  // Held keys → the input the server gets.
  function inputFrom(held) {
    const left = held.has("arrowleft") || held.has("a") || held.has("pad-left");
    const right = held.has("arrowright") || held.has("d") || held.has("pad-right");
    const jump = held.has("arrowup") || held.has("w") || held.has(" ") || held.has("pad-jump");
    return { left, right, jump };
  }

  function sameInput(a, b) {
    return Boolean(a && b) && a.left === b.left && a.right === b.right && a.jump === b.jump;
  }

  function teams(round) {
    const result = [[], []];
    for (const player of round?.players || []) result[player.team].push(player);
    return result;
  }

  function teamName(t, team) {
    return t(...TEAM_TEXT[team]);
  }

  function statusLine(t, round, clientId) {
    if (!round) return t("ui.pulseball_none", "No match open. Open one and invite the others.");
    const mine = round.players.find((player) => player.client_id === clientId);
    const [left, right] = teams(round);
    if (round.status === "lobby") {
      const base = fill(t("ui.pulseball_lobby", "Lobby: {left} vs {right}."), { left: left.length, right: right.length });
      return left.length && right.length ? base : `${base} ${t("ui.pulseball_needs_both", "Each team needs at least one player.")}`;
    }
    const score = round.snapshot?.score || [0, 0];
    if (round.status === "finished") {
      if (round.winner_team < 0) return t(...Controls.TEXT.stopped);
      return fill(t("ui.pulseball_won", "{team} wins {score}."), { team: teamName(t, round.winner_team), score: `${score[0]}:${score[1]}` });
    }
    const serve = fill(t("ui.pulseball_serve", "Serve: {team}"), { team: teamName(t, round.snapshot?.serve ?? 0) });
    const flow = Controls.flowText(t, round, 0);
    const line = `${score[0]}:${score[1]} – ${serve}${flow ? ` · ${flow}` : ""}`;
    return mine ? line : `${t("ui.pulseball_watching", "You are watching.")} ${line}`;
  }

  // Pull the own predicted dome towards where the server had it when the
  // snapshot was made; a big gap (a reset, a lost input) snaps.
  function reconcile(predicted, server, past) {
    const ex = server.x - past.x, ey = server.y - past.y;
    if (Math.abs(ex) > 90 || Math.abs(ey) > 90) {
      Object.assign(predicted, { x: server.x, y: server.y, vx: server.vx, vy: server.vy });
      return true;
    }
    predicted.x += ex * 0.35;
    predicted.y += ey * 0.35;
    if (predicted.y < C.BLOB_R) predicted.y = C.BLOB_R;
    return false;
  }

  function snapshotState(snapshot) {
    const [x, y, vx, vy, frozen] = snapshot.ball;
    const blobs = {};
    for (const [slot, [bx, by, bvx, bvy]] of Object.entries(snapshot.blobs || {})) blobs[slot] = { x: bx, y: by, vx: bvx, vy: bvy };
    return { ball: { x, y, vx, vy, frozen: Boolean(frozen) }, blobs };
  }

  // Jelly domes: a damped spring pulls the stretch towards what the motion asks for
  // (tall while rising, flat while falling), a landing kicks it flat, and the dome
  // leans against its sideways speed. Only for looks; the physics stays a circle.
  const WOBBLE = { stiffness: 260, damping: 11, landKick: 5.5, maxStretch: 0.28, lean: 0.00032 };
  function wobbleStep(states, key, blob, now) {
    let state = states.get(key);
    if (!state) {
      state = { stretch: 0, speed: 0, y: blob.y, at: now };
      states.set(key, state);
    }
    const dt = Math.min(0.05, Math.max(0, (now - state.at) / 1000));
    const vy = blob.vy || 0, vx = blob.vx || 0;
    const grounded = blob.y <= C.BLOB_R + 0.5;
    if (grounded && state.y > C.BLOB_R + 2) state.speed -= WOBBLE.landKick * Math.min(1, (state.y - C.BLOB_R) / 60 + 0.4);
    let target = grounded ? 0 : Math.max(-WOBBLE.maxStretch, Math.min(WOBBLE.maxStretch, vy / 2600));
    if (grounded && Math.abs(vx) > 10) target += 0.035 * Math.sin(now / 70); // trotting jiggle
    target += 0.012 * Math.sin(now / 420 + key); // breathing
    state.speed += (-WOBBLE.stiffness * (state.stretch - target) - WOBBLE.damping * state.speed) * dt;
    state.stretch = Math.max(-0.4, Math.min(0.4, state.stretch + state.speed * dt));
    state.y = blob.y;
    state.at = now;
    return { stretch: state.stretch, lean: vx * WOBBLE.lean };
  }

  function create(ctx) {
    // Sounds only for the game in view.
    const sound = (name) => { if (ctx.isActive()) playSound(name); };
    const t = ctx.t;
    const node = (id) => document.getElementById(id);
    let shared = { round: null, clientId: "", canManage: false };
    const held = new Set();
    const live = {
      base: null, baseAt: 0, phase: "", score: [0, 0], touches: [-1, 0], serve: 0,
      own: null, ownAt: 0, history: [], sent: null, rtt: 30, trail: [], flash: 0, flashTeam: 0,
      ballOffset: { x: 0, y: 0 }, shown: null, blobs: new Map(), lastToucher: -1,
    };
    const scene = { wobble: new Map(), ctx2d: null, frame: 0, message: "", countdownEnd: 0, resumeEnd: 0, shownCount: "" };
    let controls = null;

    const me = () => shared.round?.players.find((player) => player.client_id === shared.clientId) || null;
    const canSteer = () => Boolean(shared.round) && (shared.round.creator_id === shared.clientId || shared.canManage);
    const playing = () => Boolean(me()) && ["countdown", "running"].includes(shared.round?.status);
    // Paused, or the short wait after a resume: nothing moves on the server either.
    const frozen = () => Boolean(shared.round?.paused) || performance.now() < scene.resumeEnd;

    // ---- input ----
    // Every report gets a growing number: two requests can overtake each other on
    // the way, and the game then keeps the newer one (a time-based start survives a reload).
    let inputSeq = 0;
    const nextSeq = () => { inputSeq = Math.max(inputSeq + 1, Date.now()); return inputSeq; };

    function sendInput(force = false) {
      if (!playing()) return;
      const input = inputFrom(held);
      if (!force && sameInput(input, live.sent)) return;
      live.sent = input;
      const started = performance.now();
      ctx.partyAction("pulseball.input", { round: shared.round.id, ...input, seq: nextSeq() }).then(() => {
        live.rtt = live.rtt * 0.8 + Math.min(200, performance.now() - started) * 0.2;
      }).catch(() => {
        live.sent = null; // send again with the next change or frame
      });
    }

    function releaseAll() {
      if (!held.size) return;
      held.clear();
      sendInput();
    }

    // ---- snapshots ----
    function applySnapshot(data, { reset = false } = {}) {
      const state = snapshotState(data);
      const now = performance.now();
      const previous = live.shown;
      const newRally = reset || data.phase !== live.phase && data.phase === "serve";
      live.base = state;
      live.baseAt = now;
      if (data.point !== undefined && data.score) {
        live.flash = now;
        live.flashTeam = data.point;
        sound("point");
      } else if (!reset && data.touches && data.touches[0] >= 0
        && (data.touches[0] !== live.touches[0] || data.touches[1] !== live.touches[1])) {
        sound("hit");
      } else if (!reset && live.base && Math.sign(state.ball.vx) !== Math.sign(live.base.ball.vx) && Math.abs(state.ball.vx) > 30) {
        sound("bounce");
      }
      live.phase = data.phase;
      live.score = data.score || live.score;
      if (data.touches && data.touches[0] !== live.touches[0] && data.touches[0] >= 0) live.lastToucher = data.touches[0];
      live.touches = data.touches || live.touches;
      live.serve = data.serve ?? live.serve;
      // Keep the shown ball continuous: the gap to the new prediction fades out.
      const predicted = P.extrapolateBall(state.ball, lead());
      if (previous && !newRally && !state.ball.frozen && Math.hypot(previous.x - predicted.x, previous.y - predicted.y) < 120) {
        live.ballOffset = { x: previous.x - predicted.x, y: previous.y - predicted.y };
      } else {
        live.ballOffset = { x: 0, y: 0 };
        live.trail = [];
      }
      const mine = me();
      const server = mine && state.blobs[String(mine.slot)];
      if (server) {
        if (!live.own || newRally) {
          live.own = { ...server };
          live.history = [];
        } else {
          const past = pastOwn(now - live.rtt) || live.own;
          reconcile(live.own, server, past);
        }
      }
    }

    function lead() {
      return Math.min(0.08, live.rtt / 2000 + 0.016);
    }

    function pastOwn(at) {
      let best = null;
      for (const entry of live.history) if (entry.at <= at) best = entry;
      return best;
    }

    function stepOwn(now) {
      const mine = me();
      if (!live.own || !mine || shared.round?.status !== "running" || live.phase === "point" || frozen()) {
        live.ownAt = now;
        return;
      }
      const input = inputFrom(held);
      let elapsed = Math.min(0.1, (now - (live.ownAt || now)) / 1000);
      live.ownAt = now;
      while (elapsed >= C.SUBSTEP) {
        P.stepBlob(live.own, input.left, input.right, input.jump, mine.team, C.SUBSTEP);
        elapsed -= C.SUBSTEP;
      }
      live.ownAt -= elapsed * 1000; // carry the remainder to the next frame
      live.history.push({ at: now, x: live.own.x, y: live.own.y });
      while (live.history.length && live.history[0].at < now - 500) live.history.shift();
    }

    // ---- drawing ----
    function setupCanvas() {
      if (scene.ctx2d) return;
      scene.ctx2d = node("pulseball-canvas").getContext("2d", { alpha: false });
    }

    function resize() {
      const canvas = node("pulseball-canvas");
      const box = canvas.parentElement.getBoundingClientRect();
      const [width] = Controls.renderSize(box.width, box.width * VIEW_HEIGHT / C.WIDTH, window.devicePixelRatio);
      const height = Math.round(width * VIEW_HEIGHT / C.WIDTH);
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width;
        canvas.height = height;
      }
    }

    const pixels = () => scene.ctx2d.canvas.width / C.WIDTH;

    function paintDome(g, colour, glow, own) {
      const r = C.BLOB_R;
      g.shadowColor = colour;
      g.shadowBlur = glow;
      const gradient = g.createLinearGradient(0, -r, 0, r);
      gradient.addColorStop(0, colour);
      gradient.addColorStop(1, "rgba(5,10,20,0.9)");
      g.fillStyle = gradient;
      g.beginPath();
      g.moveTo(-r, r);
      g.lineTo(-r, 0);
      g.arc(0, 0, r, Math.PI, 0);
      g.lineTo(r, r);
      g.closePath();
      g.fill();
      g.shadowBlur = 0;
      // The own dome gets a golden rim so it stands out from the team mate in the same colour.
      g.strokeStyle = own ? OWN_RIM : colour;
      g.lineWidth = own ? 3 : 1.5;
      g.stroke();
      // A glowing visor band gives the dome a front.
      g.fillStyle = "rgba(233,251,255,0.85)";
      g.fillRect(-r * 0.62, -r * 0.32, r * 1.24, r * 0.16);
    }

    function drawDome(g, x, y, colour, glow, own, shape = { stretch: 0, lean: 0 }) {
      const r = C.BLOB_R;
      const bottom = FLOOR - (y - r);
      const centre = FLOOR - y;
      g.save();
      // Wobble: squash/stretch and lean around the middle of the dome's base.
      g.translate(x, bottom);
      g.transform(1 - shape.stretch * 0.7, 0, shape.lean, 1 + shape.stretch, 0, 0);
      g.translate(-x, -bottom);
      const size = (C.BLOB_R * 2 + 80);
      const image = Controls.sprite(`dome:${colour}:${glow}:${own}`, size, size, pixels(), (c) => paintDome(c, colour, glow, own));
      g.drawImage(image, x - size / 2, centre - size / 2, size, size);
      g.restore();
    }

    function paintCourt(g) {
      const sky = g.createLinearGradient(0, 0, 0, VIEW_HEIGHT);
      sky.addColorStop(0, "#02040a");
      sky.addColorStop(1, "#071425");
      g.fillStyle = sky;
      g.fillRect(0, 0, C.WIDTH, VIEW_HEIGHT);
      g.strokeStyle = "rgba(34,229,255,0.07)";
      g.lineWidth = 1;
      for (let x = 0; x <= C.WIDTH; x += 40) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, FLOOR); g.stroke(); }
      for (let y = FLOOR; y >= 0; y -= 40) { g.beginPath(); g.moveTo(0, y); g.lineTo(C.WIDTH, y); g.stroke(); }
      for (const team of [0, 1]) {
        g.fillStyle = team ? "rgba(255,61,242,0.12)" : "rgba(34,229,255,0.12)";
        g.fillRect(team ? C.NET_X : 0, FLOOR, C.NET_X, VIEW_HEIGHT - FLOOR);
      }
      g.save();
      g.shadowColor = "#9fefff";
      g.shadowBlur = 14;
      g.strokeStyle = "#9fefff";
      g.lineWidth = 2;
      g.beginPath(); g.moveTo(0, FLOOR); g.lineTo(C.WIDTH, FLOOR); g.stroke();
      g.fillStyle = "#e9fbff";
      g.beginPath();
      g.moveTo(C.NET_X - C.NET_HALF, FLOOR);
      g.lineTo(C.NET_X - C.NET_HALF, FLOOR - C.NET_HEIGHT);
      g.arc(C.NET_X, FLOOR - C.NET_HEIGHT, C.NET_HALF, Math.PI, 0);
      g.lineTo(C.NET_X + C.NET_HALF, FLOOR);
      g.fill();
      g.restore();
    }

    function draw(now) {
      const g = scene.ctx2d;
      const canvas = g.canvas;
      const scale = canvas.width / C.WIDTH;
      g.setTransform(scale, 0, 0, scale, 0, 0);
      const court = Controls.sprite("court", C.WIDTH, VIEW_HEIGHT, scale, (c) => {
        c.translate(-C.WIDTH / 2, -VIEW_HEIGHT / 2);
        paintCourt(c);
      });
      // Copied pixel for pixel: stretching the whole picture every frame costs time.
      g.setTransform(1, 0, 0, 1, 0, 0);
      g.drawImage(court, 0, 0);
      g.setTransform(scale, 0, 0, scale, 0, 0);

      const round = shared.round;
      if (!live.base || !round) return;
      const elapsed = frozen() ? 0 : (now - live.baseAt) / 1000 + lead();
      // Ball: extrapolated, with the fading correction.
      const ball = P.extrapolateBall(live.base.ball, live.base.ball.frozen || live.phase === "point" ? 0 : elapsed);
      const fade = Math.exp(-(now - live.baseAt) / 90);
      ball.x += live.ballOffset.x * fade;
      ball.y += live.ballOffset.y * fade;
      live.shown = { x: ball.x, y: ball.y };
      live.trail.push({ x: ball.x, y: ball.y });
      if (live.trail.length > 10) live.trail.shift();

      const mine = me();
      for (const player of round.players) {
        const server = live.base.blobs[String(player.slot)];
        if (!server) continue;
        const own = mine && player.slot === mine.slot && live.own;
        const still = frozen() || live.phase === "point" || round.status !== "running";
        const rest = still ? 0 : Math.min(C.SUBSTEP, Math.max(0, (now - live.ownAt) / 1000));
        const blob = own ? { ...live.own, x: live.own.x + live.own.vx * rest, y: live.own.y + live.own.vy * rest }
          : P.extrapolateBlob(server, player.team, live.phase === "point" ? 0 : elapsed);
        [blob.x, blob.y] = Controls.follow(live.blobs, player.slot, blob.x, blob.y, still ? 0 : blob.vx, still ? 0 : blob.vy, now);
        g.fillStyle = "rgba(0,0,0,0.45)";
        g.beginPath();
        g.ellipse(blob.x, FLOOR + 4, C.BLOB_R * Math.max(0.4, 1 - (blob.y - C.BLOB_R) / 400), 5, 0, 0, Math.PI * 2);
        g.fill();
        drawDome(g, blob.x, blob.y, TEAM_COLOURS[player.team], own ? 26 : 16, Boolean(own),
          wobbleStep(scene.wobble, player.slot, blob, now));
        g.fillStyle = own ? OWN_RIM : "rgba(233,251,255,0.8)";
        g.font = "600 13px system-ui, sans-serif";
        g.textAlign = "center";
        g.fillText(player.name, blob.x, FLOOR - blob.y - C.BLOB_R - 8);
      }

      // Ball shadow, trail, ball, marker when above the view.
      const height = Math.max(0, ball.y - C.BALL_R);
      g.fillStyle = `rgba(233,251,255,${Math.max(0.06, 0.3 - height / 1600)})`;
      g.beginPath();
      g.ellipse(ball.x, FLOOR + 3, C.BALL_R * Math.max(0.3, 1 - height / 600), 4, 0, 0, Math.PI * 2);
      g.fill();
      const tint = live.lastToucher >= 0 ? TEAM_COLOURS[live.lastToucher] : "#ffffff";
      live.trail.forEach((point, index) => {
        g.fillStyle = tint;
        g.globalAlpha = (index / live.trail.length) * 0.35;
        g.beginPath();
        g.arc(point.x, FLOOR - point.y, C.BALL_R * (0.4 + 0.6 * index / live.trail.length), 0, Math.PI * 2);
        g.fill();
      });
      g.globalAlpha = 1;
      const size = C.BALL_R * 2 + 60;
      const orbImage = Controls.sprite(`ball:${tint}`, size, size, scale, (c) => {
        c.shadowColor = tint;
        c.shadowBlur = 22;
        const orb = c.createRadialGradient(-5, -5, 2, 0, 0, C.BALL_R);
        orb.addColorStop(0, "#ffffff");
        orb.addColorStop(1, tint);
        c.fillStyle = orb;
        c.beginPath();
        c.arc(0, 0, C.BALL_R, 0, Math.PI * 2);
        c.fill();
      });
      g.drawImage(orbImage, ball.x - size / 2, FLOOR - ball.y - size / 2, size, size);
      if (FLOOR - ball.y < -C.BALL_R) {
        g.fillStyle = tint;
        g.beginPath();
        g.moveTo(ball.x, 4); g.lineTo(ball.x - 9, 18); g.lineTo(ball.x + 9, 18);
        g.fill();
      }

      // Score and touches.
      g.textAlign = "center";
      g.font = "800 46px system-ui, sans-serif";
      for (const team of [0, 1]) {
        const flashing = now - live.flash < 700 && live.flashTeam === team;
        const points = String(live.score[team]).padStart(2, "0");
        const digits = Controls.sprite(`score:${team}:${points}:${flashing}`, 140, 100, scale, (c) => {
          c.textAlign = "center";
          c.font = "800 46px system-ui, sans-serif";
          c.shadowColor = TEAM_COLOURS[team];
          c.shadowBlur = flashing ? 30 : 12;
          c.fillStyle = flashing ? "#ffffff" : TEAM_COLOURS[team];
          c.fillText(points, 0, 15);
        });
        g.drawImage(digits, C.NET_X + (team ? 70 : -70) - 70, 41 - 50, 140, 100);
        const used = live.touches[0] === team ? live.touches[1] : 0;
        for (let pip = 0; pip < C.MAX_TOUCHES; pip += 1) {
          g.fillStyle = pip < used ? TEAM_COLOURS[team] : "rgba(233,251,255,0.18)";
          g.beginPath();
          g.arc(C.NET_X + (team ? 70 : -70) + (pip - 1) * 14, 72, 4, 0, Math.PI * 2);
          g.fill();
        }
        if (live.serve === team && live.phase === "serve") {
          g.fillStyle = TEAM_COLOURS[team];
          g.font = "600 12px system-ui, sans-serif";
          g.fillText(t("ui.pulseball_serve_short", "serve"), C.NET_X + (team ? 70 : -70), 90);
          g.font = "800 46px system-ui, sans-serif";
        }
      }
    }

    function renderOverlay() {
      const overlay = node("pulseball-overlay");
      const round = shared.round;
      let text = Controls.overlayText(t, round, Math.max(0, scene.resumeEnd - performance.now()));
      if (text) {
        // pause and resume count take precedence
      } else if (round?.status === "countdown") {
        const left = Math.ceil(Math.max(0, scene.countdownEnd - performance.now()) / 1000);
        text = left > 0 ? String(left) : t("ui.pulseball_go", "Go!");
        if (text !== scene.shownCount) sound(left > 0 ? "tick" : "go");
      } else if (round?.status === "finished") {
        text = round.winner_team < 0 ? t(...Controls.TEXT.stoppedShort)
          : fill(t("ui.pulseball_winner", "{team} wins"), { team: teamName(t, round.winner_team) });
      }
      scene.shownCount = round?.status === "countdown" ? text : "";
      if (overlay.textContent !== text) overlay.textContent = text;
      overlay.hidden = !text;
    }

    function frame(now) {
      scene.frame = 0;
      if (!ctx.isActive() || !shared.round || shared.round.status === "lobby") {
        window.LLNGFx?.setBusy(false);
        return;
      }
      // The animated background rests while a round is drawn (LLNG-482).
      window.LLNGFx?.setBusy(shared.round.status !== "finished");
      // Asked for first: an error while drawing must not freeze the picture for good.
      scene.frame = window.requestAnimationFrame(frame);
      resize();
      stepOwn(now);
      draw(now);
      renderOverlay();
      if (live.sent === null && playing()) sendInput(true);
    }

    function ensureLoop() {
      if (scene.frame || !ctx.isActive()) return;
      if (shared.round && shared.round.status !== "lobby") scene.frame = window.requestAnimationFrame(frame);
      else idleFrame();
    }

    // Without a match, and in the lobby, the court is there as a still image
    // (drawn once per change, not in a loop).
    function idleFrame() {
      setupCanvas();
      resize();
      draw(performance.now());
      node("pulseball-overlay").hidden = true;
    }

    // ---- panel ----
    function renderTeams() {
      const round = shared.round;
      const box = node("pulseball-teams");
      box.replaceChildren();
      teams(round).forEach((members, team) => {
        const column = document.createElement("div");
        column.className = "pulseball-team";
        column.style.setProperty("--team", TEAM_COLOURS[team]);
        const head = document.createElement("h4");
        const wins = round ? round.wins[team] : 0;
        head.textContent = `${teamName(t, team)} · ${fill(t("ui.pulseball_wins", "{n} wins"), { n: wins })}`;
        const list = document.createElement("ul");
        for (const player of members) {
          const item = document.createElement("li");
          const tags = [];
          if (player.bot) tags.push(t("ui.pulseball_bot", "bot"));
          if (player.auto) tags.push(t("ui.pulseball_auto", "bot plays"));
          if (player.client_id === shared.clientId) tags.push(t("ui.pulseball_you", "you"));
          item.textContent = player.name + (tags.length ? ` · ${tags.join(" · ")}` : "");
          if (player.bot && canSteer() && ["lobby", "finished"].includes(round.status)) {
            const remove = document.createElement("button");
            remove.type = "button";
            remove.textContent = "✕";
            remove.title = t("ui.pulseball_remove_bot", "Remove bot");
            remove.setAttribute("aria-label", remove.title);
            remove.addEventListener("click", () => action("remove_bot", { slot: player.slot }));
            item.append(" ", remove);
          }
          list.append(item);
        }
        column.append(head, list);
        box.append(column);
      });
    }

    function render() {
      const round = shared.round;
      const mine = me();
      const status = round?.status || "";
      const [left, right] = teams(round);
      const show = (id, visible) => { node(id).hidden = !visible; };
      const open = ["lobby", "finished"].includes(status);
      show("pulseball-create", !round || status === "finished");
      show("pulseball-join", status === "lobby" && !mine && (left.length < 2 || right.length < 2));
      show("pulseball-leave", Boolean(mine) && open);
      show("pulseball-switch", Boolean(mine) && open && teams(round)[1 - mine.team].length < 2);
      show("pulseball-add-bot", open && canSteer() && (left.length < 2 || right.length < 2));
      show("pulseball-start", status === "lobby" && canSteer());
      // The match length is set before the game (or before a rematch); everybody sees it, the host can change it.
      const points = node("pulseball-points");
      const choices = round?.point_choices || [];
      show("pulseball-points-box", open && status !== "" && choices.length > 0);
      if (points.options.length !== choices.length) {
        points.replaceChildren(...choices.map((value) => Object.assign(document.createElement("option"), { value: String(value), textContent: String(value) })));
      }
      points.value = String(round?.points || 11);
      points.disabled = !canSteer();
      show("pulseball-rematch", status === "finished" && canSteer());
      const humans = (round?.players || []).filter((player) => !player.bot);
      show("pulseball-record", status === "finished" && shared.canManage && !round.recorded && round.players.length === 2 && humans.length === 2);
      node("pulseball-pad").hidden = !playing();
      node("pulseball-status").textContent = scene.message || statusLine(t, round, shared.clientId);
      node("pulseball-stage").hidden = false; // the court shows as soon as the game is opened
      const active = ["countdown", "running"].includes(status);
      controls?.update({
        pause: active && (Boolean(mine) || canSteer()), paused: Boolean(round?.paused),
        stop: active && canSteer(), reset: (active || status === "finished") && canSteer(),
      });
      renderTeams();
      ctx.setBadge(status === "lobby" && !mine ? String(round.players.length) : "");
    }

    async function load() {
      let result;
      try {
        result = await ctx.partyAction("pulseball.state");
      } catch (error) {
        scene.message = ctx.partyErrorText(error);
        render();
        return;
      }
      apply(result);
    }

    // A state answer or a round event (which carries the same view for everyone).
    function apply(result) {
      const previous = shared.round;
      shared = { round: result.round, clientId: result.client_id, canManage: Boolean(result.can_manage) };
      roundSounds(previous, shared.round);
      const round = shared.round;
      if (round?.status === "countdown") scene.countdownEnd = performance.now() + (round.countdown_ms || 0);
      scene.resumeEnd = performance.now() + (round?.resume_ms || 0);
      if (round?.snapshot) {
        setupCanvas();
        applySnapshot(round.snapshot, { reset: true });
      } else {
        live.base = null;
        live.own = null;
      }
      if (!playing()) live.sent = null;
      render();
      ensureLoop();
    }

    function roundSounds(previous, round) {
      const cue = Controls.flowCue(previous, round);
      if (cue) sound(cue);
      else if (previous?.id === round?.id && previous?.status !== "finished" && round?.status === "finished" && round.winner_team >= 0) {
        const mine = round.players.find((player) => player.client_id === shared.clientId);
        if (mine) sound(mine.team === round.winner_team ? "win" : "lose");
      }
    }

    async function action(name, extra = {}) {
      try {
        await ctx.partyAction(`pulseball.${name}`, { ...(shared.round ? { round: shared.round.id } : {}), ...extra });
        scene.message = "";
      } catch (error) {
        scene.message = ctx.partyErrorText(error);
      }
      await load();
    }

    function onTick(data) {
      const round = shared.round;
      if (!round || data.round !== round.id || data.heat !== round.heat) {
        if (round && data.round === round.id) load().catch(() => {});
        return;
      }
      if (round.status === "countdown") {
        round.status = "running";
        render();
      }
      const before = live.score.join(":");
      setupCanvas();
      applySnapshot(data);
      round.snapshot = data;
      if (live.score.join(":") !== before) render();
      ensureLoop();
    }

    function applyText() {
      for (const [id, key, fallback] of STATIC_TEXT) if (node(id)) node(id).textContent = t(key, fallback);
      controls?.applyText();
      node("pulseball-canvas").setAttribute("aria-label", t("ui.pulseball_canvas", "Court"));
      for (const button of document.querySelectorAll("[data-pb-key]")) {
        const [key, fallback] = {
          "pad-left": ["ui.pulseball_left", "Move left"], "pad-jump": ["ui.pulseball_jump", "Jump"], "pad-right": ["ui.pulseball_right", "Move right"],
        }[button.dataset.pbKey];
        button.title = t(key, fallback);
        button.setAttribute("aria-label", button.title);
      }
      render();
    }

    const GAME_KEYS = new Set(["arrowleft", "arrowright", "arrowup", "a", "d", "w", " "]);

    function bind() {
      ctx.registerPlaying?.(playing); // the controller drives the game only while a round runs (LLNG-522)
      controls = Controls.create({
        prefix: "pulseball", t, isActive: ctx.isActive,
        onPause: (paused) => action("pause", { paused }), onStop: () => action("stop"), onReset: () => action("reset"),
      });
      ctx.onPartyEvent("pulseball.round", (data) => {
        // The event has the whole match: no extra request per change and window (LLNG-400).
        if (data && "round" in data && shared.clientId) apply({ round: data.round, client_id: shared.clientId, can_manage: shared.canManage });
        else load().catch(() => {});
      });
      ctx.onPartyEvent("pulseball.tick", onTick);
      for (const type of ["party.resync", "games.resync"]) ctx.onPartyEvent(type, () => load().catch(() => {}));
      for (const name of ["create", "join", "leave", "switch", "start", "rematch", "record"]) {
        node(`pulseball-${name}`).addEventListener("click", () => action(name));
      }
      node("pulseball-add-bot").addEventListener("click", () => action("add_bot"));
      node("pulseball-points").addEventListener("change", (event) => action("configure", { points: Number(event.target.value) }));
      for (const button of document.querySelectorAll("[data-pb-key]")) {
        const key = button.dataset.pbKey;
        const press = (event) => { event.preventDefault(); held.add(key); sendInput(); };
        const lift = () => { if (held.delete(key)) sendInput(); };
        button.addEventListener("pointerdown", press);
        for (const type of ["pointerup", "pointerleave", "pointercancel"]) button.addEventListener(type, lift);
      }
      document.addEventListener("keydown", (event) => {
        if (!ctx.isActive() || !playing() || event.ctrlKey || event.altKey || event.metaKey) return;
        if (event.target.closest?.("input, textarea, select")) return;
        const key = event.key.toLowerCase();
        if (!GAME_KEYS.has(key)) return;
        event.preventDefault();
        if (event.repeat) return;
        held.add(key);
        sendInput();
      });
      document.addEventListener("keyup", (event) => {
        const key = event.key.toLowerCase();
        if (held.delete(key)) sendInput();
      });
      window.addEventListener("blur", releaseAll);
      document.addEventListener("visibilitychange", () => { if (document.hidden) releaseAll(); });
      window.addEventListener("resize", () => ensureLoop());
    }

    return { applyText, load, bind };
  }

  const api = { create, inputFrom, sameInput, teams, statusLine, reconcile, snapshotState, fill, wobbleStep, WOBBLE };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.PulseballUI = api;
})();
