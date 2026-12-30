// Swarm Watch (LLNG-498): the window part. The server simulates; this file shows
// the snapshots a moment late (so movement stays smooth), predicts the own
// figure from the held keys, sends input and offers the upgrades between two
// waves. ctx hands in the launcher's helpers.
(() => {
  const NODE = typeof module !== "undefined" && module.exports;
  const Controls = NODE ? require("./controls.js") : window.MinigameControls;
  const Core = NODE ? require("./swarmwatch-core.js") : window.SwarmwatchCore;
  const Tree = NODE ? require("./techtree.js") : window.MinigameTechTree;
  const playSound = (name) => { if (!NODE) window.MinigameSound?.play(name); };

  // Show the others this far in the past; snapshots arrive every 100 ms.
  const DELAY_MS = 120;
  const SEND_GAP_MS = 75;
  const KEEPALIVE_MS = 400;
  const STAGE_MIN_PX = 340;
  const STAGE_BOTTOM_PX = 44;

  const STATIC_TEXT = [
    ["swarmwatch-rules", "ui.swarmwatch_rules", "Hold out together against 20 waves. Shoot the creatures, help fallen teammates up by standing next to them, and pick an upgrade after every wave. Every fifth wave brings a queen."],
    ["swarmwatch-create", "ui.swarmwatch_create", "Open a game"], ["swarmwatch-join", "ui.swarmwatch_join", "Join"],
    ["swarmwatch-leave", "ui.swarmwatch_leave", "Leave"], ["swarmwatch-start", "ui.swarmwatch_start", "Start"],
    ["swarmwatch-rematch", "ui.swarmwatch_rematch", "Play again"],
    ["swarmwatch-players-label", "ui.swarmwatch_players", "The watch"],
    ["swarmwatch-keys", "ui.swarmwatch_keys", "WASD or arrows move, the mouse aims, hold its button to fire, space dashes. 1–3 pick an upgrade, Q switches the weapon."],
  ];
  const UPGRADES = {
    damage: ["Damage", "Your shots hit 25 % harder."],
    rate: ["Rapid fire", "You fire 18 % faster."],
    multi: ["Spread", "One more shot with every trigger."],
    pierce: ["Piercing", "Shots go through one more creature."],
    blast: ["Blast", "Hits burst and hurt what stands nearby."],
    orbit: ["Guard orb", "An orb circles you and hurts what it touches."],
    vigor: ["Vigour", "25 more health, healed at once."],
    regen: ["Regrowth", "You heal slowly all the time."],
    speed: ["Boots", "You move 10 % faster."],
    dash: ["Quick dash", "The dash is ready sooner."],
    medic: ["Medic", "You help others up faster and with more health."],
  };
  // Turrets of the upgrade tree (LLNG-532), in the order of the server's rules; picking one sets it down where you stand.
  const TURRETS = ["sentry", "pulse", "lancer", "medic"];
  const TURRET_COLOURS = { sentry: "#ffd24a", pulse: "#ff7a3b", lancer: "#7ad7ff", medic: "#7dff9a" };
  const KEY_AXES = { a: [-1, 0], arrowleft: [-1, 0], d: [1, 0], arrowright: [1, 0], w: [0, -1], arrowup: [0, -1], s: [0, 1], arrowdown: [0, 1] };

  // ---- pure helpers (tested in Node) ----
  function moveFrom(held) {
    let x = 0, y = 0;
    for (const key of held) {
      const axis = KEY_AXES[key];
      if (axis) { x += axis[0]; y += axis[1]; }
    }
    return [Math.sign(x), Math.sign(y)];
  }

  function upgradeText(t, name) {
    const [title, text] = UPGRADES[name] || [name, ""];
    return [t(`ui.swarmwatch_up_${name}`, title), t(`ui.swarmwatch_up_${name}_text`, text)];
  }

  function statusLine(t, round, selfId) {
    const fill = Controls.fill;
    if (!round) return t("ui.swarmwatch_no_round", "No game is open.");
    if (round.status === "lobby") {
      return fill(t("ui.swarmwatch_waiting", "Waiting for the watch: {names}"), { names: round.players.map((p) => p.name).join(", ") });
    }
    const flow = Controls.flowText(t, round, 0);
    if (round.status === "finished") {
      if (round.stopped) return flow;
      if (round.result === "won") return fill(t("ui.swarmwatch_won", "You held out! All {waves} waves survived."), { waves: round.max_wave });
      return fill(t("ui.swarmwatch_lost", "The watch was overrun in wave {wave}."), { wave: round.wave });
    }
    if (flow) return flow;
    const mine = round.players.find((player) => player.client_id === selfId);
    if (!mine) return t("ui.swarmwatch_watching", "You are watching. Join to help.");
    if (mine.waiting) return t("ui.swarmwatch_next_break", "You step in after this wave.");
    if (round.phase === "prepare") return t("ui.swarmwatch_prepare", "Get ready!");
    if (round.phase === "pick") {
      return mine.picked ? t("ui.swarmwatch_picked", "Waiting for the others to choose.")
        : t("ui.swarmwatch_choose", "Pick an upgrade.");
    }
    return fill(t("ui.swarmwatch_wave_running", "Wave {wave} is coming!"), { wave: round.wave });
  }

  // Own upgrades as one short line: "Damage ×2, Spread".
  function upgradeSummary(t, upgrades) {
    return Object.entries(upgrades || {})
      .map(([name, count]) => `${upgradeText(t, name)[0]}${count > 1 ? ` ×${count}` : ""}`).join(", ");
  }

  function create(ctx) {
    const sound = (name) => { if (ctx.isActive()) playSound(name); };
    const node = (id) => document.getElementById(id);
    const t = (key, fallback) => ctx.t(key, fallback);
    const kids = () => Boolean(ctx.kids?.());
    let shared = { round: null, clientId: "", canManage: false };
    let snapshots = [];
    const self = { x: 0, y: 0, aim: 0, history: [], lag: 100, known: false, dashUntil: 0, dashReady: 0 };
    const input = { held: new Set(), mouse: null, firing: false, dash: 0, seq: 0, sent: "", sentAt: 0, sentTimes: new Map() };
    const scene = {
      ctx2d: null, frame: 0, last: 0, sparks: [], rings: [], beams: [], angles: new Map(), message: "",
      phaseEnd: 0, resumeEnd: 0, hurtUntil: 0, offered: "",
    };
    let controls = null;

    const me = () => shared.round?.players.find((player) => player.client_id === shared.clientId) || null;
    const canSteer = () => Boolean(shared.round) && (shared.round.creator_id === shared.clientId || shared.canManage);
    const playing = () => shared.round?.status === "running" && Boolean(me()) && !me().waiting;
    const frozen = () => Boolean(shared.round?.paused) || performance.now() < scene.resumeEnd;
    const latest = () => snapshots[snapshots.length - 1];
    const ownState = () => (me() ? latest()?.players.get(me().slot) : null);

    // ---- server state ----
    function applySnapshot(data) {
      const now = performance.now();
      const snapshot = Core.parseSnapshot(data, now);
      snapshots.push(snapshot);
      if (snapshots.length > 8) snapshots.shift();
      if (shared.round) Object.assign(shared.round, { left: data.left, wave: data.wave });
      let counted = false;
      for (const player of shared.round?.players || []) {
        const state = snapshot.players.get(player.slot);
        if (!state || (state.kills === player.kills && state.revives === player.revives)) continue;
        Object.assign(player, { kills: state.kills, revives: state.revives });
        counted = true;
      }
      if (counted) renderPlayers();
      reconcile(snapshot, now);
    }

    // The server is right, but it reports where the figure was one round trip ago.
    function reconcile(snapshot, now) {
      const mine = me() && snapshot.players.get(me().slot);
      if (!mine) { self.known = false; return; }
      const sentAt = input.sentTimes.get(mine.seq);
      if (sentAt !== undefined) {
        self.lag = self.lag * 0.8 + Math.min(500, now - sentAt) * 0.2;
        input.sentTimes.delete(mine.seq);
      }
      if (!self.known || mine.down) { Object.assign(self, { x: mine.x, y: mine.y, known: true, history: [] }); return; }
      const then = [...self.history].reverse().find((entry) => entry.time <= now - self.lag) || self;
      const dx = mine.x - then.x, dy = mine.y - then.y;
      if (Math.hypot(dx, dy) > 90) Object.assign(self, { x: mine.x, y: mine.y, history: [] });
      else {
        self.x += dx * 0.25; self.y += dy * 0.25;
        for (const entry of self.history) { entry.x += dx * 0.25; entry.y += dy * 0.25; }
      }
    }

    async function load() {
      let result;
      try {
        result = await ctx.partyAction("swarmwatch.state");
      } catch (error) {
        scene.message = ctx.partyErrorText(error);
        render();
        return;
      }
      const previous = shared.round;
      shared = { round: result.round, clientId: result.client_id, canManage: Boolean(result.can_manage), rules: result.rules || null };
      const round = shared.round;
      if (previous?.id !== round?.id) {
        snapshots = [];
        scene.sparks = []; scene.rings = []; scene.beams = []; scene.angles.clear();
        self.known = false;
      }
      if (result.snapshot) applySnapshot(result.snapshot);
      scene.phaseEnd = performance.now() + (round?.phase_ms || 0);
      // A frame's timestamp can be older than this moment: without a delay there is nothing to count.
      scene.resumeEnd = round?.resume_ms ? performance.now() + round.resume_ms : 0;
      roundSounds(previous, round);
      render();
      ensureLoop();
    }

    function roundSounds(previous, round) {
      const cue = Controls.flowCue(previous, round);
      if (cue) { sound(cue); return; }
      if (!previous || !round || previous.id !== round.id) return;
      if (previous.status === "running" && round.status === "finished" && round.result) sound(round.result === "won" ? "win" : "lose");
      else if (previous.phase !== "wave" && round.phase === "wave") sound("go");
    }

    async function action(name, extra = {}) {
      try {
        await ctx.partyAction(`swarmwatch.${name}`, { ...(shared.round ? { round: shared.round.id } : {}), ...extra });
        scene.message = "";
      } catch (error) {
        scene.message = ctx.partyErrorText(error);
      }
      await load();
    }

    function pick(index) {
      const mine = me();
      const name = mine?.choices[index];
      if (!name || mine.picked || shared.round.phase !== "pick" || frozen()) return;
      mine.picked = true; // no second click while the answer is on its way
      sound("pickup");
      render();
      action("pick", { upgrade: name, wave: shared.round.wave });
    }

    // ---- effects ----
    function burst(x, y, colour, count, speed) {
      const born = performance.now();
      for (let i = 0; i < count; i += 1) {
        const a = Math.random() * Math.PI * 2, force = speed * (0.3 + Math.random());
        scene.sparks.push({ x, y, vx: Math.cos(a) * force, vy: Math.sin(a) * force, born, colour });
      }
      if (scene.sparks.length > 500) scene.sparks.splice(0, scene.sparks.length - 500);
    }

    function ringAt(x, y, radius, colour, life = 300) {
      scene.rings.push({ x, y, radius, colour, born: performance.now(), life });
    }

    function applyEffects(effects) {
      const own = me()?.slot;
      for (const [type, ...args] of effects || []) {
        if (type === "s") {
          if (args[0] === own) sound(kids() ? "move" : "laser");
        } else if (type === "d") {
          const [x, y, kind] = args;
          burst(x, y, (kids() ? Core.KIDS_LOOKS : Core.LOOKS)[kind], kind === 6 ? 90 : 9, kind === 6 ? 260 : 110);
          sound(kind === 6 ? "explode" : "hit");
        } else if (type === "b") {
          ringAt(args[0], args[1], args[2], kids() ? "#bfeaff" : "#ffb03b", 220);
        } else if (type === "q") {
          ringAt(args[0], args[1], 120, kids() ? "#ffd94d" : "#ff3b52", 450);
          sound("attack");
        } else if (type === "h") {
          if (args[0] === own) { scene.hurtUntil = performance.now() + 220; sound("bounce"); }
        } else if (type === "x") {
          burst(args[0], args[1], Core.playerColour(args[2]), 30, 160);
          sound("stop");
        } else if (type === "r") {
          ringAt(args[0], args[1], 60, "#7dff9a", 500);
          sound("pickup");
        } else if (type === "w") {
          sound("point");
        } else if (type === "u") {
          // A turret acted: a line to its target, a ring for a pulse or a heal.
          const [id, x, y] = args;
          const turret = latest()?.turrets.find((item) => item.id === id);
          if (!turret) continue;
          const colour = TURRET_COLOURS[TURRETS[turret.kind]] || "#ffd24a";
          if (x || y) scene.beams.push({ x1: turret.x, y1: turret.y, x2: x, y2: y, colour, born: performance.now(), life: 120 });
          else ringAt(turret.x, turret.y, TURRETS[turret.kind] === "medic" ? 60 : 90, colour, 300);
        }
      }
    }

    function onTick(data) {
      if (!shared.round || data.round !== shared.round.id) return;
      applyEffects(data.fx);
      applySnapshot(data);
      ensureLoop();
    }

    // ---- input ----
    function sendInput(now) {
      if (!playing() || frozen()) return;
      const [x, y] = moveFrom(input.held);
      const fire = input.firing && shared.round.phase === "wave";
      const report = `${x},${y},${fire},${fire ? Math.round(self.aim * 20) : ""},${input.dash}`;
      const moving = x || y || fire;
      const changed = report !== input.sent;
      if (now - input.sentAt < SEND_GAP_MS || (!changed && !(moving && now - input.sentAt > KEEPALIVE_MS))) return;
      input.sent = report;
      input.sentAt = now;
      input.seq = Math.max(input.seq + 1, Date.now());
      input.sentTimes.set(input.seq, now);
      if (input.sentTimes.size > 40) input.sentTimes.delete(input.sentTimes.keys().next().value);
      ctx.partyAction("swarmwatch.input", {
        round: shared.round.id, seq: input.seq, x, y, aim: self.aim, fire, dash: input.dash,
      }).catch(() => { input.sent = ""; });
    }

    function release() {
      input.held.clear();
      input.firing = false;
    }

    function dash() {
      const now = performance.now();
      if (!playing() || frozen() || ownState()?.down || now < self.dashReady) return;
      self.dashUntil = now + Core.DASH_TICKS * Core.TICK * 1000;
      self.dashReady = now + Core.dashCooldown(me().upgrades) * Core.TICK * 1000;
      input.dash = Math.max(input.dash + 1, Date.now());
      input.sentAt = 0; // leave at once
      sendInput(now);
    }

    function pointer(event) {
      const box = node("swarmwatch-canvas").getBoundingClientRect();
      input.mouse = [
        ((event.clientX - box.left) / box.width) * Core.WIDTH,
        ((event.clientY - box.top) / box.height) * Core.HEIGHT,
      ];
    }

    function advance(now) {
      const dt = Math.min(0.1, (now - scene.last) / 1000 || 0);
      scene.last = now;
      if (!playing() || frozen() || !self.known) return dt;
      const down = ownState()?.down;
      const [mx, my] = moveFrom(input.held);
      if (!down && (mx || my)) {
        const speed = Core.speedOf(me().upgrades) * (now < self.dashUntil ? Core.DASH_FACTOR : 1);
        [self.x, self.y] = Core.stepPlayer(self.x, self.y, mx, my, speed, dt);
      }
      if (input.mouse) self.aim = Math.atan2(input.mouse[1] - self.y, input.mouse[0] - self.x);
      else if (mx || my) self.aim = Math.atan2(my, mx);
      self.history.push({ time: now, x: self.x, y: self.y });
      while (self.history.length && now - self.history[0].time > 1000) self.history.shift();
      sendInput(now);
      return dt;
    }

    // ---- drawing ----
    // The whole arena and the choice of an upgrade stay on the screen.
    function fitStage() {
      const stage = node("swarmwatch-stage");
      if (document.body.classList.contains("minigame-fullscreen")) return; // fullscreen.js sizes it
      const top = stage.getBoundingClientRect().top + window.scrollY;
      const height = Math.max(STAGE_MIN_PX, Math.floor(window.innerHeight - top - STAGE_BOTTOM_PX));
      const width = `min(100%, ${Math.floor(height * Core.WIDTH / Core.HEIGHT)}px)`;
      if (stage.style.width !== width) stage.style.width = width;
    }

    function resize() {
      fitStage();
      const canvas = node("swarmwatch-canvas");
      const box = canvas.parentElement.getBoundingClientRect();
      const [width] = Controls.renderSize(box.width, box.width * Core.HEIGHT / Core.WIDTH, window.devicePixelRatio);
      const height = Math.round(width * Core.HEIGHT / Core.WIDTH);
      if (canvas.width !== width || canvas.height !== height) Object.assign(canvas, { width, height });
    }

    function paintArena(g) {
      const child = kids();
      const ground = g.createRadialGradient(0, 0, 60, 0, 0, Core.WIDTH * 0.62);
      ground.addColorStop(0, child ? "#24486b" : "#111c33");
      ground.addColorStop(1, child ? "#122a45" : "#04060e");
      g.fillStyle = ground;
      g.fillRect(-Core.WIDTH / 2, -Core.HEIGHT / 2, Core.WIDTH, Core.HEIGHT);
      g.strokeStyle = "rgba(120,200,255,0.07)";
      g.lineWidth = 1;
      for (let x = -Core.WIDTH / 2; x <= Core.WIDTH / 2; x += 48) {
        g.beginPath(); g.moveTo(x, -Core.HEIGHT / 2); g.lineTo(x, Core.HEIGHT / 2); g.stroke();
      }
      for (let y = -Core.HEIGHT / 2; y <= Core.HEIGHT / 2; y += 48) {
        g.beginPath(); g.moveTo(-Core.WIDTH / 2, y); g.lineTo(Core.WIDTH / 2, y); g.stroke();
      }
      g.strokeStyle = "rgba(34,229,255,0.5)";
      g.lineWidth = 3;
      g.strokeRect(-Core.WIDTH / 2 + 2, -Core.HEIGHT / 2 + 2, Core.WIDTH - 4, Core.HEIGHT - 4);
    }

    function stamp(g, image, x, y, width, height, angle) {
      if (!angle) { g.drawImage(image, x - width / 2, y - height / 2, width, height); return; }
      g.save();
      g.translate(x, y);
      g.rotate(angle);
      g.drawImage(image, -width / 2, -height / 2, width, height);
      g.restore();
    }

    function drawCreatures(g, at, scale, poses) {
      const child = kids();
      const targets = [...poses.values()].filter((pose) => !pose.down);
      for (const [id, enemy] of Core.sample(snapshots, at, "enemies")) {
        const radius = Core.ENEMY_RADII[enemy.kind];
        const size = radius * 4 + 20;
        let near = null, best = Infinity;
        for (const pose of targets) {
          const distance = (pose.x - enemy.x) ** 2 + (pose.y - enemy.y) ** 2;
          if (distance < best) { best = distance; near = pose; }
        }
        const angle = near ? Math.atan2(near.y - enemy.y, near.x - enemy.x) : scene.angles.get(id) || 0;
        scene.angles.set(id, angle);
        const image = Controls.sprite(`swarm:${enemy.kind}:${child}`, size, size, scale, (c) => Core.paintCreature(c, enemy.kind, child));
        stamp(g, image, enemy.x, enemy.y, size, size, angle);
        if (enemy.hp < 1 && (enemy.kind === 2 || enemy.kind === 4 || enemy.kind === 6)) {
          g.fillStyle = "rgba(0,0,0,0.6)";
          g.fillRect(enemy.x - radius, enemy.y - radius - 11, radius * 2, 4);
          g.fillStyle = "#ffd24a";
          g.fillRect(enemy.x - radius, enemy.y - radius - 11, radius * 2 * enemy.hp, 4);
        }
      }
      if (scene.angles.size > 600) scene.angles.clear();
    }

    // A turret is a round base in its owner's colour with a coloured core for its kind.
    function drawTurrets(g, newest, now) {
      const child = kids();
      for (const turret of newest.turrets) {
        const kind = TURRETS[turret.kind];
        g.fillStyle = "rgba(10,18,30,0.85)";
        g.beginPath(); g.arc(turret.x, turret.y, 14, 0, Math.PI * 2); g.fill();
        g.strokeStyle = Core.playerColour(turret.slot);
        g.lineWidth = 3;
        g.beginPath(); g.arc(turret.x, turret.y, 14, 0, Math.PI * 2); g.stroke();
        g.fillStyle = TURRET_COLOURS[kind] || "#ffd24a";
        g.beginPath();
        if (child) g.arc(turret.x, turret.y, 6 + Math.sin(now / 300 + turret.id), 0, Math.PI * 2);
        else if (kind === "medic") { g.rect(turret.x - 2.5, turret.y - 7, 5, 14); g.rect(turret.x - 7, turret.y - 2.5, 14, 5); }
        else if (kind === "pulse") g.arc(turret.x, turret.y, 7, 0, Math.PI * 2);
        else if (kind === "lancer") { g.moveTo(turret.x, turret.y - 9); g.lineTo(turret.x + 6, turret.y + 7); g.lineTo(turret.x - 6, turret.y + 7); g.closePath(); }
        else g.rect(turret.x - 6, turret.y - 6, 12, 12);
        g.fill();
      }
    }

    function drawPlayers(g, now, scale, poses) {
      const child = kids();
      const time = now / 1000;
      for (const player of shared.round?.players || []) {
        const pose = poses.get(player.slot);
        if (!pose) continue;
        const own = player.client_id === shared.clientId;
        const colour = Core.playerColour(player.slot);
        if (pose.down) {
          g.globalAlpha = 0.45;
          g.fillStyle = colour;
          g.beginPath(); g.arc(pose.x, pose.y, Core.PLAYER_RADIUS, 0, Math.PI * 2); g.fill();
          g.globalAlpha = 1;
          g.strokeStyle = "rgba(125,255,154,0.35)";
          g.lineWidth = 2;
          g.beginPath(); g.arc(pose.x, pose.y, Core.REVIVE_REACH, 0, Math.PI * 2); g.stroke();
          g.strokeStyle = "#7dff9a";
          g.lineWidth = 4;
          g.beginPath(); g.arc(pose.x, pose.y, Core.PLAYER_RADIUS + 6, -Math.PI / 2, -Math.PI / 2 + pose.revive * Math.PI * 2); g.stroke();
          g.fillStyle = "#e9fbff";
          g.font = "700 14px system-ui, sans-serif";
          g.textAlign = "center";
          g.fillText(child ? "z z z" : t("ui.swarmwatch_help", "HELP!"), pose.x, pose.y + 5);
        } else {
          const image = Controls.sprite(`swarm-player:${colour}:${child}:${own}`, 72, 72, scale, (c) => Core.paintPlayer(c, colour, child, own));
          stamp(g, image, pose.x, pose.y, 72, 72, pose.aim);
        }
        const blades = player.upgrades.orbit || 0;
        if (blades && !pose.down && shared.round.phase === "wave") {
          const turn = (latest().tick * Core.TICK + (now - latest().time) / 1000) * Core.ORBIT_SPEED;
          g.fillStyle = child ? "#bfeaff" : colour;
          for (let i = 0; i < blades; i += 1) {
            const a = turn + (i / blades) * Math.PI * 2;
            g.beginPath(); g.arc(pose.x + Math.cos(a) * Core.ORBIT_RADIUS, pose.y + Math.sin(a) * Core.ORBIT_RADIUS, 7 + Math.sin(time * 9 + i), 0, Math.PI * 2); g.fill();
          }
        }
        g.fillStyle = "rgba(233,251,255,0.85)";
        g.font = "600 12px system-ui, sans-serif";
        g.textAlign = "center";
        g.fillText(player.name, pose.x, pose.y - Core.PLAYER_RADIUS - 16);
        const share = Core.clamp(pose.hp / player.max_hp, 0, 1);
        g.fillStyle = "rgba(0,0,0,0.6)";
        g.fillRect(pose.x - 20, pose.y - Core.PLAYER_RADIUS - 12, 40, 4);
        g.fillStyle = share > 0.5 ? "#7dff5a" : share > 0.25 ? "#ffd24a" : "#ff5d6c";
        g.fillRect(pose.x - 20, pose.y - Core.PLAYER_RADIUS - 12, 40 * share, 4);
      }
    }

    function draw(now) {
      const g = scene.ctx2d;
      const canvas = g.canvas;
      const scale = canvas.width / Core.WIDTH;
      const child = kids();
      const arena = Controls.sprite(`swarm-arena:${child}`, Core.WIDTH, Core.HEIGHT, scale, paintArena);
      // Copied pixel for pixel: stretching the whole picture every frame costs time.
      g.setTransform(1, 0, 0, 1, 0, 0);
      g.drawImage(arena, 0, 0);
      g.setTransform(scale, 0, 0, scale, 0, 0);
      const round = shared.round;
      const newest = latest();
      if (!round || round.status === "lobby" || !newest) return;

      const at = now - DELAY_MS;
      const poses = Core.sample(snapshots, at, "players");
      const mine = me();
      if (mine && self.known && poses.has(mine.slot)) {
        const state = newest.players.get(mine.slot);
        poses.set(mine.slot, { ...state, x: self.x, y: self.y, aim: self.aim });
      }
      drawCreatures(g, at, scale, poses);
      const elapsed = frozen() || round.status !== "running" ? 0 : (at - newest.time) / 1000;
      for (const shot of newest.shots) {
        const [x, y] = Core.flying(shot, elapsed);
        const colour = Core.playerColour(shot.slot);
        const image = Controls.sprite(`swarm-shot:${colour}:${child}`, 36, 36, scale, (c) => Core.paintShot(c, colour, child));
        stamp(g, image, x, y, 36, 36, child ? 0 : Math.atan2(shot.vy, shot.vx));
      }
      const orb = Controls.sprite(`swarm-orb:${child}`, 36, 36, scale, (c) => Core.paintOrb(c, child));
      for (const item of newest.orbs) {
        const [x, y] = Core.flying(item, elapsed);
        stamp(g, orb, x, y, 36, 36, 0);
      }
      drawTurrets(g, newest, now);
      drawPlayers(g, now, scale, poses);

      scene.beams = scene.beams.filter((beam) => now - beam.born < beam.life);
      for (const beam of scene.beams) {
        g.globalAlpha = 1 - (now - beam.born) / beam.life;
        g.strokeStyle = beam.colour;
        g.lineWidth = 3;
        g.beginPath(); g.moveTo(beam.x1, beam.y1); g.lineTo(beam.x2, beam.y2); g.stroke();
      }
      g.globalAlpha = 1;
      scene.rings = scene.rings.filter((ring) => now - ring.born < ring.life);
      for (const ring of scene.rings) {
        const age = Math.max(0, (now - ring.born) / ring.life);
        g.globalAlpha = 1 - age;
        g.strokeStyle = ring.colour;
        g.lineWidth = 3;
        g.beginPath(); g.arc(ring.x, ring.y, ring.radius * (0.35 + 0.65 * age), 0, Math.PI * 2); g.stroke();
      }
      scene.sparks = scene.sparks.filter((spark) => now - spark.born < 600);
      for (const spark of scene.sparks) {
        const age = Math.max(0, (now - spark.born) / 1000);
        g.globalAlpha = Math.max(0, 1 - age / 0.6);
        g.fillStyle = spark.colour;
        g.fillRect(spark.x + spark.vx * age - 2, spark.y + spark.vy * age - 2, 4, 4);
      }
      g.globalAlpha = 1;
      if (now < scene.hurtUntil && !child) {
        g.strokeStyle = "rgba(255,70,90,0.7)";
        g.lineWidth = 16;
        g.strokeRect(0, 0, Core.WIDTH, Core.HEIGHT);
      }
    }

    function frame(now) {
      scene.frame = 0;
      if (!ctx.isActive()) { release(); window.LLNGFx?.setBusy(false); return; }
      resize();
      advance(now);
      draw(now);
      renderHud(now);
      // A still image is enough without a running game.
      const running = Boolean(shared.round) && shared.round.status !== "lobby" && shared.round.status !== "finished";
      // The animated background rests while a round is drawn.
      window.LLNGFx?.setBusy(running);
      if (running) scene.frame = window.requestAnimationFrame(frame);
    }

    function ensureLoop() {
      if (scene.frame || !ctx.isActive()) return;
      scene.ctx2d ||= node("swarmwatch-canvas").getContext("2d", { alpha: false });
      scene.frame = window.requestAnimationFrame(frame);
    }

    // ---- panel ----
    function renderHud(now) {
      const round = shared.round;
      const fill = Controls.fill;
      const overlay = node("swarmwatch-overlay");
      let text = Controls.overlayText(t, round, Math.max(0, scene.resumeEnd - now));
      if (!text && round?.status === "finished") {
        text = round.stopped ? t(...Controls.TEXT.stoppedShort)
          : round.result === "won" ? t("ui.swarmwatch_won_short", "Victory") : t("ui.swarmwatch_lost_short", "Overrun");
      } else if (!text && round?.status === "running" && round.phase === "prepare") {
        text = String(Math.max(1, Math.ceil((scene.phaseEnd - now) / 1000)));
      }
      if (overlay.textContent !== text) overlay.textContent = text;
      overlay.hidden = !text;
      const hud = node("swarmwatch-hud");
      hud.hidden = !round || round.status === "lobby";
      const timer = node("swarmwatch-pick-timer");
      if (!node("swarmwatch-pick").hidden) {
        const left = round.paused ? round.phase_ms : Math.max(0, scene.phaseEnd - now);
        const label = fill(t("ui.swarmwatch_pick_title", "Pick an upgrade ({s} s)"), { s: Math.ceil(left / 1000) });
        if (timer.textContent !== label) timer.textContent = label;
      }
      if (hud.hidden) return;
      const parts = [fill(t("ui.swarmwatch_hud_wave", "Wave {wave}/{max}"), { wave: round.wave, max: round.max_wave })];
      if (round.status === "running" && round.phase === "wave") parts.push(fill(t("ui.swarmwatch_hud_left", "{n} creatures left"), { n: round.left ?? 0 }));
      const state = ownState();
      if (state) {
        parts.push(fill(t("ui.swarmwatch_hud_health", "Health {hp}/{max}"), { hp: state.hp, max: me().max_hp }));
        if (round.status === "running" && round.phase === "wave") parts.push(now >= self.dashReady ? t("ui.swarmwatch_dash_ready", "Dash ready") : t("ui.swarmwatch_dash_wait", "Dash …"));
      }
      const line = parts.join("   ·   ");
      if (hud.textContent !== line) hud.textContent = line;
    }

    function renderPick() {
      const panel = node("swarmwatch-pick");
      const mine = me();
      const open = playing() && shared.round.phase === "pick" && !mine.picked;
      panel.hidden = !open;
      const offered = open ? `${shared.round.id}:${shared.round.wave}:${mine.choices.join(",")}:${kids()}` : "";
      if (offered === scene.offered) return;
      scene.offered = offered;
      const list = node("swarmwatch-pick-list");
      list.replaceChildren();
      (open ? mine.choices : []).forEach((name, index) => {
        const [title, text] = upgradeText(t, name);
        const button = document.createElement("button");
        button.type = "button";
        const head = document.createElement("strong");
        head.textContent = `${index + 1} · ${title}${mine.upgrades[name] ? ` (${mine.upgrades[name] + 1})` : ""}`;
        const body = document.createElement("span");
        body.textContent = text;
        button.append(head, body);
        button.addEventListener("click", () => pick(index));
        list.append(button);
      });
    }

    function renderPlayers() {
      const list = node("swarmwatch-players");
      const round = shared.round;
      list.replaceChildren();
      const players = [...(round?.players || [])];
      // At the end the list is the ranking.
      if (round?.status === "finished") players.sort((a, b) => b.kills - a.kills || b.revives - a.revives || a.slot - b.slot);
      for (const player of players) {
        const item = document.createElement("li");
        item.className = "swarmwatch-guard";
        item.style.setProperty("--guard", Core.playerColour(player.slot));
        const name = document.createElement("span");
        name.className = "swarmwatch-guard-name";
        name.textContent = player.name;
        const info = document.createElement("span");
        info.className = "swarmwatch-guard-info";
        if (player.waiting) info.textContent = t("ui.swarmwatch_guard_waiting", "steps in soon");
        else if (round.status !== "lobby") {
          info.textContent = Controls.fill(t("ui.swarmwatch_stats", "{kills} kills · {revives} helped up"), { kills: player.kills, revives: player.revives });
          if (player.picked && round.phase === "pick") info.textContent += " ✔";
        }
        const upgrades = document.createElement("span");
        upgrades.className = "swarmwatch-guard-upgrades";
        upgrades.textContent = upgradeSummary(t, player.upgrades);
        item.append(name, info, upgrades);
        list.append(item);
      }
    }

    // The weapons the player may use: the blaster and what the upgrade tree unlocked.
    function weaponsOf(mine) {
      const names = new Set(shared.rules?.base_weapons || ["blaster"]);
      for (const step of shared.rules?.tree || []) {
        if (step.unlocks[0] === "weapon" && (mine?.unlocked || []).includes(step.id)) names.add(step.unlocks[1]);
      }
      return (shared.rules?.weapons || []).filter((name) => names.has(name));
    }

    function renderWeapons() {
      const box = node("swarmwatch-weapons");
      const mine = me();
      const names = mine && shared.round?.status !== "lobby" ? weaponsOf(mine) : [];
      box.hidden = names.length < 2;
      const key = JSON.stringify([names, mine?.weapon, kids()]);
      if (box.hidden || box.dataset.key === key) return;
      box.dataset.key = key;
      const label = document.createElement("span");
      label.textContent = t("ui.swarmwatch_weapon_label", "Weapon (Q)");
      box.replaceChildren(label, ...names.map((name) => {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = name === "blaster" ? t("ui.swarmwatch_weapon_blaster", "Blaster") : t(`ui.techtree_item_${name}`, name);
        button.setAttribute("aria-pressed", String(mine.weapon === name));
        button.addEventListener("click", () => action("arm", { weapon: name }));
        return button;
      }));
    }

    // The tree is shown between two games: in the lobby and after a game (LLNG-532).
    function renderTree() {
      const round = shared.round;
      const mine = me();
      const view = Tree.bindDialog({ open: "swarmwatch-tree-open", dialog: "swarmwatch-tree", body: "swarmwatch-tree-body", close: "swarmwatch-tree-close" }, t);
      const box = view.body;
      const open = Boolean(round && shared.rules?.tree && ["lobby", "finished"].includes(round.status) && mine);
      view.update(open, mine?.points);
      if (!open) {
        box.dataset.key = "";
        return;
      }
      const key = JSON.stringify([mine.points, mine.unlocked, kids()]);
      if (box.dataset.key === key) return;
      box.dataset.key = key;
      Tree.render(box, {
        tree: shared.rules.tree, unlocked: mine.unlocked || [], points: mine.points || 0, canSpend: true, t,
        onUnlock: (nodeId) => action("unlock", { node: nodeId }),
      });
    }

    function render() {
      const round = shared.round;
      const mine = me();
      const status = round?.status || "";
      const show = (id, visible) => { node(id).hidden = !visible; };
      show("swarmwatch-create", !round || status === "finished" && !mine);
      show("swarmwatch-join", ["lobby", "running", "finished"].includes(status) && !mine && round.players.length < round.max_players);
      show("swarmwatch-leave", Boolean(mine) && status !== "running"); // while it runs: give up
      show("swarmwatch-start", status === "lobby" && canSteer());
      show("swarmwatch-rematch", status === "finished" && canSteer());
      node("swarmwatch-status").textContent = scene.message || statusLine(t, round, shared.clientId);
      const active = status === "running";
      controls?.update({
        pause: active && (Boolean(mine) || canSteer()), paused: Boolean(round?.paused),
        stop: active && canSteer(), reset: (active || status === "finished") && canSteer(),
        next: status === "finished",
        giveUp: active && Boolean(mine),
      });
      renderPick();
      renderTree();
      renderWeapons();
      renderPlayers();
      ctx.setBadge(status === "lobby" && !mine ? String(round.players.length) : "");
    }

    function applyText() {
      for (const [id, key, fallback] of STATIC_TEXT) if (node(id)) node(id).textContent = t(key, fallback);
      controls?.applyText();
      node("swarmwatch-canvas").setAttribute("aria-label", t("ui.swarmwatch_canvas", "Arena"));
      scene.offered = "";
      render();
    }

    function onKey(event, down) {
      const key = event.key.toLowerCase();
      if (!down) {
        input.held.delete(key);
        return;
      }
      if (!ctx.isActive() || !playing() || event.ctrlKey || event.altKey || event.metaKey) return;
      if (event.target.closest?.("input, textarea, select")) return;
      if (KEY_AXES[key]) input.held.add(key);
      else if (key === " ") { if (!event.repeat) dash(); }
      else if (["1", "2", "3"].includes(key) && shared.round.phase === "pick") { if (!event.repeat) pick(Number(key) - 1); }
      else if (key === "q") {
        if (event.repeat) return;
        const names = weaponsOf(me());
        if (names.length > 1) action("arm", { weapon: names[(names.indexOf(me().weapon) + 1) % names.length] });
      }
      else return;
      event.preventDefault();
    }

    function bind() {
      ctx.registerPlaying?.(playing); // the controller drives the game only while a round runs (LLNG-522)
      controls = Controls.create({
        prefix: "swarmwatch", onGiveUp: () => action("leave"), t, isActive: ctx.isActive,
        onPause: (paused) => { release(); action("pause", { paused }); }, onStop: () => action("stop"), onReset: () => action("reset"),
      });
      ctx.onPartyEvent("swarmwatch.round", () => load().catch(() => {}));
      ctx.onPartyEvent("swarmwatch.tick", onTick);
      for (const type of ["party.resync", "games.resync"]) ctx.onPartyEvent(type, () => load().catch(() => {}));
      for (const name of ["create", "join", "leave", "start", "rematch"]) {
        node(`swarmwatch-${name}`).addEventListener("click", () => action(name));
      }
      const canvas = node("swarmwatch-canvas");
      canvas.addEventListener("pointermove", pointer);
      canvas.addEventListener("pointerdown", (event) => {
        if (event.button !== 0) return;
        event.preventDefault();
        canvas.focus({ preventScroll: true });
        pointer(event);
        input.firing = true;
      });
      window.addEventListener("pointerup", () => { input.firing = false; });
      window.addEventListener("blur", release);
      document.addEventListener("keydown", (event) => onKey(event, true));
      document.addEventListener("keyup", (event) => onKey(event, false));
      window.addEventListener("resize", () => ensureLoop());
    }

    return { applyText, load: () => load().then(ensureLoop), bind };
  }

  const api = { create, moveFrom, statusLine, upgradeText, upgradeSummary, UPGRADES };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.SwarmwatchUI = api;
})();
