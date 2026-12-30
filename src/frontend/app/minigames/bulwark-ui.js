// Bulwark (LLNG-436): the window part. The server simulates; this file shows
// the snapshots a moment late (so movement stays smooth), predicts the own
// avatar from the held keys and sends input and building orders. ctx hands in
// the launcher's helpers.
(() => {
  const NODE = typeof module !== "undefined" && module.exports;
  const Controls = NODE ? require("./controls.js") : window.MinigameControls;
  const Core = NODE ? require("./bulwark-core.js") : window.BulwarkCore;
  const Tree = NODE ? require("./techtree.js") : window.MinigameTechTree;
  const playSound = (name) => { if (!NODE) window.MinigameSound?.play(name); };

  // Show the others this far in the past; snapshots arrive every 100 ms.
  const DELAY_MS = 130;
  const SEND_GAP_MS = 75;
  const KEEPALIVE_MS = 400;
  // A plan is sent when it changes and repeated while it stays; others drop a silent one.
  const PLAN_GAP_MS = 100;
  const PLAN_REPEAT_MS = 1500;
  const PLAN_KEEP_MS = 4000;
  const STAGE_MIN_PX = 340;
  const STAGE_BOTTOM_PX = 44;

  const STATIC_TEXT = [
    ["bulwark-rules", "ui.bulwark_rules", "Defend the core together. Between waves you spend mana on walls, towers and weapons; during a wave you shoot yourself. Walls redirect the attackers, but the way to the core can never be closed."],
    ["bulwark-create", "ui.bulwark_create", "Open a game"], ["bulwark-join", "ui.bulwark_join", "Join"],
    ["bulwark-leave", "ui.bulwark_leave", "Leave"], ["bulwark-start", "ui.bulwark_start", "Start"],
    ["bulwark-rematch", "ui.bulwark_rematch", "Play again"], ["bulwark-ready", "ui.bulwark_ready", "Ready (R)"],
    ["bulwark-players-label", "ui.bulwark_players", "Defenders"],
    ["bulwark-keys", "ui.bulwark_keys", "WASD or arrows move, space jumps over walls and towers, the mouse aims, hold its button to fire. Wheel or + and - zoom. 1–4 build, 5 upgrades, 6 sells, 7 strengthens the shield, Esc back to the weapon, Q switches the weapon, R ready, V camera."],
  ];
  const TOOLS = [
    ["wall", "ui.bulwark_tool_wall", "Wall"], ["gun", "ui.bulwark_tool_gun", "Gun tower"],
    ["cannon", "ui.bulwark_tool_cannon", "Cannon"], ["frost", "ui.bulwark_tool_frost", "Frost tower"],
    ["upgrade", "ui.bulwark_tool_upgrade", "Upgrade"], ["sell", "ui.bulwark_tool_sell", "Sell"],
    // Unlocked by the upgrade tree (LLNG-532); they have no number key.
    ["mortar", "ui.techtree_item_mortar", "Mortar tower"], ["sniper", "ui.techtree_item_sniper", "Sniper tower"],
    ["flame", "ui.techtree_item_flame", "Flame tower"], ["tesla", "ui.techtree_item_tesla", "Tesla tower"],
    ["storm", "ui.techtree_item_storm", "Storm tower"],
  ];
  const NUMBERED_TOOLS = 6;
  const WEAPONS = [
    ["carbine", "ui.bulwark_weapon_carbine", "Carbine"], ["scatter", "ui.bulwark_weapon_scatter", "Scatter gun"],
    ["launcher", "ui.bulwark_weapon_launcher", "Launcher"],
    ["burst", "ui.techtree_item_burst", "Burst gun"], ["rail", "ui.techtree_item_rail", "Rail rifle"],
    ["flamer", "ui.techtree_item_flamer", "Flamethrower"], ["arc", "ui.techtree_item_arc", "Arc caster"],
  ];
  const CAMERA_TEXT = { follow: ["ui.bulwark_camera_follow", "Follow camera"], map: ["ui.bulwark_camera_map", "Whole map"] };
  const TOWER_COLOURS = {
    gun: [1, 0.8, 0.3], cannon: [1, 0.45, 0.2], frost: [0.45, 0.85, 1], mortar: [0.8, 0.55, 0.3], sniper: [0.9, 0.9, 1],
    flame: [1, 0.35, 0.1], tesla: [0.6, 0.6, 1], storm: [0.75, 0.45, 1],
  };
  const STRUCTURE_ORDER = ["wall", "gun", "cannon", "frost", "mortar", "sniper", "flame", "tesla", "storm"];
  const WATER_COLOUR = [0.3, 0.7, 1];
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

  function planMessage(plan, sent, now) {
    const key = plan ? `${plan.tool},${plan.x},${plan.y}` : "";
    if (key === sent.key && (!plan || now - sent.at < PLAN_REPEAT_MS)) return null;
    if (now - sent.at < PLAN_GAP_MS) return null;
    sent.key = key;
    sent.at = now;
    return plan || { tool: "" };
  }

  function statusLine(t, round, selfId) {
    const fill = Controls.fill;
    if (!round) return t("ui.bulwark_no_round", "No game is open.");
    if (round.status === "lobby") {
      return fill(t("ui.bulwark_waiting", "Waiting for defenders: {names}"), { names: round.players.map((p) => p.name).join(", ") });
    }
    const flow = Controls.flowText(t, round, 0);
    if (round.status === "finished") {
      if (round.stopped) return flow;
      if (round.result === "won") return fill(t("ui.bulwark_won", "Victory! All {waves} waves repelled."), { waves: round.max_wave });
      return fill(t("ui.bulwark_lost", "The core fell in wave {wave}."), { wave: round.wave });
    }
    if (flow) return flow;
    if (!round.players.some((player) => player.client_id === selfId)) return t("ui.bulwark_watching", "You are watching. Join to help.");
    if (round.phase === "wave") return fill(t("ui.bulwark_wave_running", "Wave {wave} is attacking!"), { wave: round.wave });
    return fill(t("ui.bulwark_building", "Build phase – wave {wave} comes next."), { wave: round.wave + 1 });
  }

  // The host's share as a difference to the normal amount.
  function incomeText(t, income) {
    if (income === 100) return t("ui.bulwark_income_normal", "normal");
    return `${income > 100 ? "+" : "−"}${Math.abs(income - 100)} %`;
  }

  function create(ctx) {
    const sound = (name) => { if (ctx.isActive()) playSound(name); };
    const G = NODE ? null : window.GlowtrailGL;
    const node = (id) => document.getElementById(id);
    const t = (key, fallback) => ctx.t(key, fallback);
    const kids = () => Boolean(ctx.kids?.());
    let shared = { round: null, clientId: "", canManage: false, rules: null };
    const board = { structures: new Map(), routes: [], blocked: new Set() };
    let snapshots = [];
    const self = { x: 0, y: 0, aim: 0, history: [], lag: 100, known: false, jumpUntil: 0 };
    const input = { held: new Set(), mouse: null, firing: false, jump: 0, seq: 0, sent: "", sentAt: 0, sentTimes: new Map() };
    const scene = {
      renderer: null, ctx2d: null, setup: false, frame: 0, last: 0, camera: "follow", tool: "", hover: null, cam: null,
      effects: [], sparks: [], recoil: new Map(), towerAim: new Map(), heading: new Map(), scenery: null,
      message: "", buildEnd: 0, resumeEnd: 0, leakUntil: 0,
      zoom: 1, plans: new Map(), planSent: { key: "", at: -1e9 },
    };
    let controls = null;

    const me = () => shared.round?.players.find((player) => player.client_id === shared.clientId) || null;
    const canSteer = () => Boolean(shared.round) && (shared.round.creator_id === shared.clientId || shared.canManage);
    const playing = () => shared.round?.status === "running" && Boolean(me());
    const frozen = () => Boolean(shared.round?.paused) || performance.now() < scene.resumeEnd;
    const building = () => playing() && shared.round.phase === "build";

    // ---- server state ----
    function applyBoard(data) {
      if (shared.round && data.shield !== undefined) Object.assign(shared.round, { shield: data.shield, shield_max: data.shield_max, shield_level: data.shield_level });
      board.structures = new Map((data.structures || []).map(([x, y, kind, level, owner]) => [Core.cellKey(x, y), { x, y, kind, level, owner }]));
      board.routes = data.routes || board.routes;
      board.blocked = new Set(board.structures.keys());
      for (const [x, y] of shared.map?.core || []) board.blocked.add(Core.cellKey(x, y));
      // Lakes and rocks block like buildings; in the air (a jump) only they and the core do.
      board.air = new Set(Core.CORE_BLOCKED);
      for (const [x, y] of [...(shared.map?.lakes || []), ...(shared.map?.rocks || [])]) {
        board.blocked.add(Core.cellKey(x, y));
        board.air.add(Core.cellKey(x, y));
      }
      if (data.players && shared.round) shared.round.players = data.players;
      scene.renderer?.setRoutes(board.routes);
    }

    function applySnapshot(data) {
      const now = performance.now();
      const snapshot = Core.parseSnapshot(data, now);
      snapshots.push(snapshot);
      if (snapshots.length > 8) snapshots.shift();
      if (shared.round) Object.assign(shared.round, { core: data.core, shield: data.shield, left: data.left, wave: data.wave, phase: data.phase });
      reconcile(snapshot, now);
    }

    // The server is right, but it reports where the avatar was one round trip ago.
    function reconcile(snapshot, now) {
      const mine = me() && snapshot.players.get(me().slot);
      if (!mine) return;
      const sentAt = input.sentTimes.get(mine.seq);
      if (sentAt !== undefined) {
        self.lag = self.lag * 0.8 + Math.min(500, now - sentAt) * 0.2;
        input.sentTimes.delete(mine.seq);
      }
      if (!self.known) { Object.assign(self, { x: mine.x, y: mine.y, known: true, history: [] }); return; }
      const then = [...self.history].reverse().find((entry) => entry.time <= now - self.lag) || self;
      const dx = mine.x - then.x, dy = mine.y - then.y;
      if (Math.hypot(dx, dy) > 1.5) Object.assign(self, { x: mine.x, y: mine.y, history: [] });
      else {
        self.x += dx * 0.25; self.y += dy * 0.25;
        for (const entry of self.history) { entry.x += dx * 0.25; entry.y += dy * 0.25; }
      }
    }

    async function load() {
      let result;
      try {
        result = await ctx.partyAction("bulwark.state");
      } catch (error) {
        scene.message = ctx.partyErrorText(error);
        render();
        return;
      }
      const previous = shared.round;
      shared = { round: result.round, clientId: result.client_id, canManage: Boolean(result.can_manage), rules: result.rules, map: result.map };
      const round = shared.round;
      if (previous?.id !== round?.id) {
        snapshots = [];
        scene.effects = []; scene.sparks = []; scene.towerAim.clear(); scene.recoil.clear();
        self.known = false;
      }
      applyBoard(result.board || result.preview || { structures: [], routes: [] });
      if (result.snapshot) applySnapshot(result.snapshot);
      scene.buildEnd = performance.now() + (round?.phase_ms || 0);
      scene.resumeEnd = performance.now() + (round?.resume_ms || 0);
      if (!building()) scene.tool = "";
      roundSounds(previous, round);
      render();
      ensureLoop();
    }

    function roundSounds(previous, round) {
      const cue = Controls.flowCue(previous, round);
      if (cue) { sound(cue); return; }
      if (!previous || !round || previous.id !== round.id) return;
      if (previous.phase === "build" && round.phase === "wave") sound("attack");
      else if (previous.status === "running" && round.status === "finished" && round.result) sound(round.result === "won" ? "win" : "lose");
      else if (previous.phase === "wave" && round.phase === "build") sound("point");
    }

    async function action(name, extra = {}) {
      try {
        await ctx.partyAction(`bulwark.${name}`, { ...(shared.round ? { round: shared.round.id } : {}), ...extra });
        scene.message = "";
      } catch (error) {
        scene.message = ctx.partyErrorText(error);
      }
      // Building answers with a board event; the other actions change the round.
      if (["build", "sell", "upgrade", "arm", "power", "gift", "shield"].includes(name)) render();
      else await load();
    }

    // ---- effects ----
    function burst(x, y, z, colour, count, speed) {
      const born = performance.now();
      for (let i = 0; i < count; i += 1) {
        const angle = Math.random() * Math.PI * 2, force = speed * (0.3 + Math.random());
        scene.sparks.push({ x, y, z, vx: Math.cos(angle) * force, vy: speed * (0.4 + Math.random()), vz: Math.sin(angle) * force, born, colour });
      }
      if (scene.sparks.length > 900) scene.sparks.splice(0, scene.sparks.length - 900);
    }

    function applyEffects(effects) {
      const born = performance.now();
      for (const [type, ...args] of effects || []) {
        if (type === "s") {
          const [slot, x, y, weapon] = args;
          scene.effects.push({ type: "shot", slot, to: [x / 10, y / 10], weapon, born, life: weapon === 2 ? 160 : 90 });
          if (slot === me()?.slot) sound(weapon === 2 ? "launch" : "laser");
        } else if (type === "t") {
          const [x, y, ex, ey, kind] = args;
          const key = Core.cellKey(x, y);
          scene.towerAim.set(key, Math.atan2(ey / 10 - y - 0.5, ex / 10 - x - 0.5));
          scene.recoil.set(key, born);
          const colour = kids() ? WATER_COLOUR : TOWER_COLOURS[STRUCTURE_ORDER[kind]] || TOWER_COLOURS.gun;
          scene.effects.push({ type: "beam", from: [x + 0.5, 0.86, y + 0.5], to: [ex / 10, 0.6, ey / 10], colour, born, life: kind === 2 ? 150 : 80 });
        } else if (type === "f") {
          const [x, y, reach] = args;
          scene.effects.push({ type: "ring", x: x + 0.5, y: y + 0.5, radius: reach / 10, colour: TOWER_COLOURS.frost, born, life: 420 });
        } else if (type === "b") {
          const [x, y, radius] = args;
          scene.effects.push({ type: "flash", x: x / 10, y: y / 10, radius: radius / 10, born, life: 260 });
          burst(x / 10, 0.3, y / 10, kids() ? WATER_COLOUR : [1, 0.55, 0.15], 26, 3.2);
          sound("explode");
        } else if (type === "d") {
          const [x, y, kind] = args;
          burst(x / 10, 0.5, y / 10, kind === 4 ? [1, 0.3, 0.2] : [0.55, 0.9, 0.35], kind === 4 ? 90 : 12, kind === 4 ? 5 : 2.2);
          sound("hit");
        } else if (type === "c") {
          const [x, y, , slot] = args;
          burst(x / 10, 0.4, y / 10, [0.6, 0.5, 1], 16, 2);
          if (slot === me()?.slot) sound("pickup");
        } else if (type === "h") {
          const [x, y, broke] = args;
          burst(x / 10, 0.8, y / 10, [0.45, 0.85, 1], broke ? 80 : 6, broke ? 4 : 1.6);
          sound(broke ? "crash" : "shield");
        } else if (type === "l") {
          scene.leakUntil = born + 350;
          burst(16, 1.2, 12, [1, 0.2, 0.2], 24, 3);
          sound("crash");
        }
      }
    }

    function onTick(data) {
      if (!shared.round || data.round !== shared.round.id) return;
      applyEffects(data.fx);
      applySnapshot(data);
      ensureLoop();
    }

    function onBoard(data) {
      if (!shared.round || data.round !== shared.round.id) return;
      applyBoard(data);
      render();
      ensureLoop();
    }

    // ---- input ----
    function sendInput(now) {
      if (!playing() || frozen()) return;
      const [x, y] = moveFrom(input.held);
      const fire = input.firing && !(scene.tool && building());
      const report = `${x},${y},${fire},${fire ? Math.round(self.aim * 20) : ""},${input.jump}`;
      const moving = x || y || fire;
      const changed = report !== input.sent;
      if (now - input.sentAt < SEND_GAP_MS || (!changed && !(moving && now - input.sentAt > KEEPALIVE_MS))) return;
      input.sent = report;
      input.sentAt = now;
      input.seq = Math.max(input.seq + 1, Date.now());
      input.sentTimes.set(input.seq, now);
      if (input.sentTimes.size > 40) input.sentTimes.delete(input.sentTimes.keys().next().value);
      const dist = input.mouse ? Math.hypot(input.mouse[0] - self.x, input.mouse[1] - self.y) : 5;
      ctx.partyAction("bulwark.input", {
        round: shared.round.id, seq: input.seq, x, y, aim: self.aim, dist: Math.min(40, dist), fire, jump: input.jump,
      }).catch(() => {});
    }

    function release() {
      input.held.clear();
      input.firing = false;
    }

    function jump() {
      const now = performance.now();
      if (!playing() || frozen() || now < self.jumpUntil) return;
      self.jumpUntil = now + Core.JUMP_SECONDS * 1000;
      input.jump = Math.max(input.jump + 1, Date.now());
      input.sentAt = 0; // leave at once
      sendInput(now);
    }

    function sendPlan(now) {
      if (!playing() || frozen()) return;
      const cell = scene.tool && building() && scene.hover;
      const message = planMessage(cell ? { tool: scene.tool, x: cell[0], y: cell[1] } : null, scene.planSent, now);
      if (message) ctx.partyAction("bulwark.plan", { round: shared.round.id, ...message }).catch(() => {});
    }

    function onPlan(data) {
      if (!shared.round || data.round !== shared.round.id || data.slot === me()?.slot) return;
      if (data.tool) scene.plans.set(data.slot, { ...data, at: performance.now() });
      else scene.plans.delete(data.slot);
      ensureLoop();
    }

    // What the others are about to build.
    function otherPlans(now) {
      for (const [slot, plan] of scene.plans) if (now - plan.at > PLAN_KEEP_MS || shared.round?.phase !== "build") scene.plans.delete(slot);
      return [...scene.plans.values()];
    }

    function zoom(factor) {
      scene.zoom = Core.clampZoom(scene.zoom * factor);
      ensureLoop();
    }

    function chooseTool(tool) {
      scene.tool = scene.tool === tool ? "" : tool;
      render();
      ensureLoop();
    }

    // True where nothing can be built: the square of a portal, a lake or a rock.
    function inZone(x, y) {
      return (shared.map?.zones || []).some(([x0, y0, x1, y1]) => x >= x0 && x <= x1 && y >= y0 && y <= y1)
        || [...(shared.map?.lakes || []), ...(shared.map?.rocks || [])].some(([tx, ty]) => tx === x && ty === y);
    }

    function useTool() {
      const cell = scene.hover;
      if (!cell || !scene.tool) return;
      const [x, y] = cell;
      if (scene.tool === "upgrade") action("upgrade", { x, y });
      else if (scene.tool === "sell") action("sell", { x, y });
      else if (inZone(x, y)) { sound("hit"); return; }
      else action("build", { x, y, kind: scene.tool });
      sound("drop");
    }

    function pointer(event) {
      const canvas = node("bulwark-canvas");
      const box = canvas.getBoundingClientRect();
      const nx = ((event.clientX - box.left) / box.width) * 2 - 1;
      const ny = 1 - ((event.clientY - box.top) / box.height) * 2;
      let point = null;
      if (scene.renderer && scene.cam) point = Core.groundPoint(scene.cam, nx, ny, canvas.width / canvas.height, scene.tool ? 0 : 0.55);
      else if (scene.flat) point = [((nx + 1) / 2 * canvas.width - scene.flat.left) / scene.flat.cell, ((1 - ny) / 2 * canvas.height - scene.flat.top) / scene.flat.cell];
      input.mouse = point;
      const inside = point && point[0] >= 0 && point[1] >= 0 && point[0] < Core.WIDTH && point[1] < Core.HEIGHT;
      scene.hover = inside ? [Math.floor(point[0]), Math.floor(point[1])] : null;
    }

    // ---- drawing ----
    function setup() {
      if (scene.setup) return;
      scene.setup = true;
      const canvas = node("bulwark-canvas");
      try {
        scene.renderer = window.BulwarkRender.create(canvas, Core, G);
      } catch (error) {
        console.error(error);
        scene.renderer = null;
      }
      if (scene.renderer) {
        scene.renderer.setRoutes(board.routes);
        scene.scenery = Core.emptyParts();
        Core.sceneryModel(scene.scenery);
      } else {
        // A canvas that already gave out a WebGL context cannot draw in 2D.
        scene.ctx2d = canvas.getContext("2d");
      }
    }

    function fitStage() {
      if (document.body.classList.contains("minigame-fullscreen")) return; // fullscreen.js sizes it
      const stage = node("bulwark-stage");
      const top = stage.getBoundingClientRect().top + window.scrollY;
      const height = `${Math.max(STAGE_MIN_PX, Math.floor(window.innerHeight - top - STAGE_BOTTOM_PX))}px`;
      if (stage.style.height !== height) stage.style.height = height;
    }

    function resize() {
      fitStage();
      const canvas = node("bulwark-canvas");
      const box = canvas.parentElement.getBoundingClientRect();
      const [width, height] = Controls.renderSize(box.width, box.height, window.devicePixelRatio);
      if (canvas.width !== width || canvas.height !== height) Object.assign(canvas, { width, height });
    }

    function advance(now) {
      const dt = Math.min(0.1, (now - scene.last) / 1000 || 0);
      scene.last = now;
      if (!playing() || frozen() || !self.known) return dt;
      const [mx, my] = moveFrom(input.held);
      if (mx || my) [self.x, self.y] = Core.stepAvatar(self.x, self.y, mx, my, dt, now < self.jumpUntil ? board.air || Core.CORE_BLOCKED : board.blocked);
      if (input.mouse) self.aim = Math.atan2(input.mouse[1] - self.y, input.mouse[0] - self.x);
      else if (mx || my) self.aim = Math.atan2(my, mx);
      self.history.push({ time: now, x: self.x, y: self.y });
      while (self.history.length && now - self.history[0].time > 1000) self.history.shift();
      sendInput(now);
      return dt;
    }

    function drawScene(now) {
      const canvas = node("bulwark-canvas");
      const time = now / 1000;
      const solid = Core.emptyParts(), glow = Core.emptyParts(), lights = [];
      for (const [name, list] of Object.entries(scene.scenery)) for (const value of list) solid[name].push(value);
      for (const item of board.structures.values()) {
        const key = Core.cellKey(item.x, item.y);
        if (item.kind === "wall") {
          const near = [[1, 0], [-1, 0], [0, 1], [0, -1]].filter(([dx, dy]) => board.structures.has(Core.cellKey(item.x + dx, item.y + dy)));
          Core.wallModel(solid, item.x, item.y, near, item.level);
        } else {
          const recoil = Math.max(0, 1 - (now - (scene.recoil.get(key) || 0)) / 180);
          Core.towerModel(solid, item.x, item.y, item.kind, item.level, TOWER_COLOURS[item.kind], scene.towerAim.get(key) ?? Math.PI, recoil, kids());
        }
      }
      const round = shared.round;
      Core.coreModel(solid, round ? round.core / round.core_max : 1, time);
      if (round && round.status !== "lobby") Core.shieldModel(glow, shared.rules.shield_radius, round.shield_level, round.shield / round.shield_max, time);
      const leaking = now < scene.leakUntil;
      lights.push({ x: 16, y: 2.4, z: 12, reach: 9, colour: leaking ? [2.4, 0.3, 0.3] : [0.35, 0.95, 1.2] });
      // Lakes and rocks (LLNG-527).
      for (const [x, y] of shared.map?.lakes || []) {
        const shimmer = 0.5 + 0.5 * Math.sin(time * 1.6 + x * 0.7 + y * 0.5);
        Core.placer(solid, x + 0.5, y + 0.5, 0)("box", 0, 0.03, 0, 1.0, 0.08, 1.0, [0.12 + 0.05 * shimmer, 0.36 + 0.08 * shimmer, 0.7 + 0.1 * shimmer]);
        if (shimmer > 0.93) Core.placer(glow, x + 0.5, y + 0.5, 0)("box", 0, 0.09, 0, 0.5, 0.02, 0.12, [0.8, 0.95, 1], 0.5);
      }
      for (const [x, y] of shared.map?.rocks || []) {
        const h = ((x * 73856093) ^ (y * 19349663)) >>> 0;
        const part = Core.placer(solid, x + 0.5, y + 0.5, (h % 628) / 100, 0.9 + (h % 5) / 20);
        part("sphere", 0, 0.28, 0, 0.95, 0.62 + (h % 3) * 0.1, 0.8, [0.4, 0.4, 0.43]);
        part("sphere", 0.22, 0.14, 0.18, 0.5, 0.36, 0.45, [0.5, 0.49, 0.5]);
      }
      // The free zone around each portal: nothing can be built there (LLNG-526).
      for (const [x0, y0, x1, y1] of shared.map?.zones || []) {
        Core.placer(glow, (x0 + x1 + 1) / 2, (y0 + y1 + 1) / 2, 0)("box", 0, 0.04, 0, x1 - x0 + 1, 0.05, y1 - y0 + 1, [1, 0.35, 0.15], 0.16);
      }
      // Gates glow from the wave they open in.
      const next = round ? round.wave + (round.phase === "build" ? 1 : 0) : 1;
      for (const [x, y, first] of shared.map?.gates || []) {
        const open = next >= first;
        const colour = open ? [1, 0.25, 0.1] : [0.25, 0.25, 0.3];
        const part = Core.placer(solid, x + 0.5, y + 0.5, x === 0 || x === Core.WIDTH - 1 ? Math.PI / 2 : 0);
        for (const side of [-0.75, 0.75]) part("box", side, 0.9, 0, 0.35, 1.8, 0.5, [0.2, 0.18, 0.2]);
        part("box", 0, 1.9, 0, 1.9, 0.3, 0.55, [0.2, 0.18, 0.2]);
        part("sphere", 0, 2.2, 0, 0.3, 0.3, 0.3, colour, open ? 1 : 0.2);
        if (open && lights.length < 4) lights.push({ x: x + 0.5, y: 1.5, z: y + 0.5, reach: 5, colour: [1.3, 0.35, 0.12] });
      }

      const at = now - DELAY_MS;
      for (const [id, enemy] of Core.sample(snapshots, at, "enemies")) {
        const heading = enemy.heading ?? scene.heading.get(id) ?? 0;
        scene.heading.set(id, heading);
        Core.enemyModel(solid, enemy.x, enemy.y, enemy.kind, heading, time + id, enemy.slow);
        if (enemy.hp < 1) {
          const top = enemy.kind === 4 ? 3.1 : enemy.kind === 2 ? 1.8 : 1.45;
          const bar = Core.placer(glow, enemy.x, enemy.y, 0);
          bar("box", -0.3 * (1 - enemy.hp), top, 0, 0.6 * enemy.hp, 0.06, 0.04, [1 - enemy.hp, enemy.hp, 0.15], 0.9);
        }
      }
      if (scene.heading.size > 600) scene.heading.clear();
      const others = Core.sample(snapshots, at, "players");
      let focus = null;
      for (const player of round?.status === "lobby" ? [] : round?.players || []) {
        const own = player.client_id === shared.clientId && self.known;
        const pose = own ? self : others.get(player.slot);
        if (!pose) continue;
        const moving = own ? input.held.size > 0 : true;
        const before = scene.heading.get(`p${player.slot}`);
        const walking = own ? moving : Boolean(before) && Math.hypot(before[0] - pose.x, before[1] - pose.y) > 0.01;
        scene.heading.set(`p${player.slot}`, [pose.x, pose.y]);
        const left = pose === self ? (self.jumpUntil - now) / 1000 : pose.air || 0;
        const standing = Core.collides(pose.x, pose.y, board.blocked) ? 0.9 : 0;
        const lift = left > 0 ? Math.max(Core.jumpHeight(left), standing) : standing;
        Core.avatarModel(solid, pose.x, pose.y, pose.aim, player.slot, player.weapon, time, walking, kids(), lift);
        if (own) focus = [pose.x, pose.y];
      }

      const latest = snapshots[snapshots.length - 1];
      for (const box of latest?.boxes || []) {
        const position = Core.boxPosition(box, round?.paused ? 0 : (now - latest.time) / 50);
        Core.manaBoxModel(solid, glow, position, time, box.id);
        if (lights.length < 7) lights.push({ x: position[0], y: position[1] + 0.6, z: position[2], reach: 2.5, colour: [0.5, 0.35, 1.4] });
      }

      scene.effects = scene.effects.filter((effect) => now - effect.born < effect.life);
      for (const effect of scene.effects) {
        const fade = 1 - (now - effect.born) / effect.life;
        if (effect.type === "shot" || effect.type === "beam") {
          let { from, to, colour } = effect;
          if (effect.type === "shot") {
            const own = effect.slot === me()?.slot && self.known;
            const pose = own ? self : others.get(effect.slot);
            if (!pose) continue;
            from = [pose.x + Math.cos(pose.aim) * 0.5, 0.6, pose.y + Math.sin(pose.aim) * 0.5];
            to = [effect.to[0], 0.55, effect.to[1]];
            colour = kids() ? WATER_COLOUR : Core.rgb(Core.playerColour(effect.slot));
          }
          const dx = to[0] - from[0], dz = to[2] - from[2];
          const part = Core.placer(glow, (from[0] + to[0]) / 2, (from[2] + to[2]) / 2, Math.atan2(dz, dx));
          part("box", 0, (from[1] + to[1]) / 2, 0, Math.hypot(dx, dz), 0.06, 0.06, colour, fade);
          if (lights.length < 8) lights.push({ x: from[0], y: 1, z: from[2], reach: 3, colour: colour.map((v) => v * fade) });
        } else if (effect.type === "ring") {
          for (let i = 0; i < 24; i += 1) {
            const a = (i / 24) * Math.PI * 2, r = effect.radius * (1 - fade * 0.6);
            Core.placer(glow, effect.x + Math.cos(a) * r, effect.y + Math.sin(a) * r, a)("box", 0, 0.15, 0, 0.1, 0.1, 0.35, effect.colour, fade * 0.8);
          }
        } else {
          const size = effect.radius * (1.6 - fade);
          Core.placer(glow, effect.x, effect.y, 0)("sphere", 0, 0.3, 0, size, size, size, kids() ? WATER_COLOUR : [1, 0.5, 0.12], fade * 0.8);
          const light = kids() ? [0.4 * fade, fade, 2 * fade] : [2 * fade, fade, 0.3 * fade];
          if (lights.length < 8) lights.push({ x: effect.x, y: 1.2, z: effect.y, reach: 6, colour: light });
        }
      }
      scene.sparks = scene.sparks.filter((spark) => now - spark.born < 900);
      for (const spark of scene.sparks) {
        const age = (now - spark.born) / 1000;
        const y = Math.max(0.04, spark.y + spark.vy * age - 4.9 * age * age);
        Core.placer(glow, spark.x + spark.vx * age, spark.z + spark.vz * age, age * 9)("box", 0, y, 0, 0.09, 0.09, 0.09, spark.colour, 1 - age / 0.9);
      }

      for (const plan of otherPlans(now)) {
        const colour = plan.tool === "sell" ? [1, 0.3, 0.2] : Core.rgb(Core.playerColour(plan.slot));
        const mark = Core.placer(glow, plan.x + 0.5, plan.y + 0.5, 0);
        mark("box", 0, 0.07, 0, 0.94, 0.08, 0.94, colour, 0.3);
        for (const [dx, dz] of [[-0.42, -0.42], [-0.42, 0.42], [0.42, -0.42], [0.42, 0.42]]) mark("box", dx, 0.45, dz, 0.09, 0.75, 0.09, colour, 0.75);
      }

      // What the chosen tool would do on the cell under the mouse.
      if (scene.tool && building() && scene.hover) {
        const [x, y] = scene.hover;
        const item = board.structures.get(Core.cellKey(x, y));
        const stats = shared.rules?.structures[item && scene.tool === "upgrade" ? item.kind : scene.tool];
        const blocked = scene.tool !== "sell" && scene.tool !== "upgrade" && inZone(x, y);
        const colour = scene.tool === "sell" || blocked ? [1, 0.3, 0.2] : [0.3, 1, 0.6];
        Core.placer(glow, x + 0.5, y + 0.5, 0)("box", 0, 0.06, 0, 0.94, 0.08, 0.94, colour, 0.35);
        const range = stats?.range ? stats.range + 0.5 * (item && scene.tool === "upgrade" ? item.level : 0) : 0;
        for (let i = 0; range && i < 48; i += 1) {
          const a = (i / 48) * Math.PI * 2;
          Core.placer(glow, x + 0.5 + Math.cos(a) * range, y + 0.5 + Math.sin(a) * range, a)("box", 0, 0.08, 0, 0.06, 0.06, 0.22, colour, 0.7);
        }
      }

      scene.cam = Core.camera(focus ? scene.camera : "map", focus, canvas.width / canvas.height, scene.zoom);
      scene.renderer.draw({
        cam: scene.cam, solid, glow, lights, time, wave: round ? Math.max(1, next) : 1,
        grid: !round || round.phase === "build" || round.status === "lobby",
      });
    }

    function draw2d() {
      const context = scene.ctx2d;
      const canvas = context.canvas;
      const cell = Math.min(canvas.width / Core.WIDTH, canvas.height / Core.HEIGHT);
      const left = (canvas.width - cell * Core.WIDTH) / 2, top = (canvas.height - cell * Core.HEIGHT) / 2;
      scene.flat = { cell, left, top };
      const rect = (x, y, size, colour) => { context.fillStyle = colour; context.fillRect(left + (x - size / 2) * cell, top + (y - size / 2) * cell, size * cell, size * cell); };
      context.fillStyle = "#0d1410";
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.strokeStyle = "#47603f";
      context.strokeRect(left, top, cell * Core.WIDTH, cell * Core.HEIGHT);
      for (const [x, y] of shared.map?.lakes || []) { context.fillStyle = "#2c6fb3"; context.fillRect(left + x * cell, top + y * cell, cell, cell); }
      for (const [x, y] of shared.map?.rocks || []) { context.fillStyle = "#6a6a70"; context.fillRect(left + x * cell, top + y * cell, cell, cell); }
      for (const [x0, y0, x1, y1] of shared.map?.zones || []) {
        context.fillStyle = "rgba(255,90,40,0.18)";
        context.fillRect(left + x0 * cell, top + y0 * cell, (x1 - x0 + 1) * cell, (y1 - y0 + 1) * cell);
      }
      for (const route of board.routes) for (const [x, y] of route) rect(x + 0.5, y + 0.5, 0.3, "#6b4a2a");
      for (const item of board.structures.values()) rect(item.x + 0.5, item.y + 0.5, 0.9, { wall: "#8a857c", gun: "#ffcc4d", cannon: "#ff7a33", frost: "#73d9ff", mortar: "#cc8c4d", sniper: "#e6e6ff", flame: "#ff5a1a", tesla: "#9999ff", storm: "#bf73ff" }[item.kind]);
      rect(16, 12, 2, "#59e8ff");
      if (shared.round?.shield > 0) {
        context.strokeStyle = `rgba(110,220,255,${0.25 + 0.6 * (shared.round.shield / shared.round.shield_max)})`;
        context.lineWidth = 1 + (shared.round.shield_level || 1);
        context.beginPath();
        context.arc(left + 16 * cell, top + 12 * cell, shared.rules.shield_radius * cell, 0, Math.PI * 2);
        context.stroke();
        context.lineWidth = 1;
      }
      const latest = snapshots[snapshots.length - 1];
      for (const enemy of latest?.enemies.values() || []) rect(enemy.x, enemy.y, enemy.kind === 4 ? 1.4 : enemy.kind === 2 ? 0.8 : 0.5, ["#6a9a3a", "#d07a25", "#77708a", "#9a4fc0", "#d02020"][enemy.kind]);
      for (const box of latest?.boxes || []) rect(box.x, box.y, 0.4, "#9a7bff");
      for (const player of shared.round?.players || []) {
        const own = player.client_id === shared.clientId && self.known;
        const pose = own ? self : latest?.players.get(player.slot);
        if (pose) rect(pose.x, pose.y, 0.7, Core.playerColour(player.slot));
      }
      for (const plan of otherPlans(performance.now())) {
        context.strokeStyle = Core.playerColour(plan.slot);
        context.strokeRect(left + plan.x * cell, top + plan.y * cell, cell, cell);
      }
      if (scene.tool && scene.hover) rect(scene.hover[0] + 0.5, scene.hover[1] + 0.5, 1, "rgba(80,255,160,0.35)");
    }

    function frame(now) {
      scene.frame = 0;
      if (!ctx.isActive()) { release(); window.LLNGFx?.setBusy(false); return; }
      resize();
      advance(now);
      sendPlan(now);
      if (scene.renderer) drawScene(now);
      else if (scene.ctx2d) draw2d();
      renderHud(now);
      // A still image is enough without a running game.
      const running = shared.round?.status === "running";
      // The animated background rests while a round is drawn.
      window.LLNGFx?.setBusy(running);
      if (running) scene.frame = window.requestAnimationFrame(frame);
    }

    function ensureLoop() {
      if (scene.frame || !ctx.isActive()) return;
      setup();
      scene.frame = window.requestAnimationFrame(frame);
    }

    // ---- panel ----
    function renderHud(now) {
      const round = shared.round;
      const overlay = node("bulwark-overlay");
      let text = Controls.overlayText(t, round, Math.max(0, scene.resumeEnd - now));
      if (!text && round?.status === "finished") {
        text = round.stopped ? t(...Controls.TEXT.stoppedShort)
          : round.result === "won" ? t("ui.bulwark_won_short", "Victory") : t("ui.bulwark_lost_short", "Defeat");
      }
      if (overlay.textContent !== text) overlay.textContent = text;
      overlay.hidden = !text;
      const hud = node("bulwark-hud");
      hud.hidden = !round || round.status === "lobby";
      if (hud.hidden) return;
      const fill = Controls.fill;
      const seconds = Math.max(0, Math.ceil((scene.buildEnd - now) / 1000));
      const parts = [
        fill(t("ui.bulwark_hud_wave", "Wave {wave}/{max}"), { wave: round.wave, max: round.max_wave }),
        fill(t("ui.bulwark_hud_shield", "Shield {hp}/{max}"), { hp: Math.ceil(round.shield), max: round.shield_max }),
        fill(t("ui.bulwark_hud_core", "Core {hp}/{max}"), { hp: round.core, max: round.core_max }),
      ];
      const mine = me();
      if (mine) parts.push(fill(t("ui.bulwark_hud_mana", "Mana {mana}"), { mana: mine.mana }));
      if (round.status === "running") {
        parts.push(round.phase === "build"
          ? fill(t("ui.bulwark_hud_next", "Next wave in {s} s"), { s: round.paused ? Math.ceil(round.phase_ms / 1000) : seconds })
          : fill(t("ui.bulwark_hud_left", "{n} attackers left"), { n: round.left ?? 0 }));
        if (round.phase === "build") parts.push(fill(t("ui.bulwark_hud_reward", "Next wave pays {mana}"), { mana: round.next_reward }));
      }
      const line = parts.join("   ·   ");
      if (hud.textContent !== line) hud.textContent = line;
    }

    // The towers and weapons the player may use: the plain ones and what the tree unlocked.
    function unlockedNames(mine) {
      const names = new Set([...(shared.rules?.base_structures || []), ...(shared.rules?.base_weapons || []), "upgrade", "sell"]);
      for (const node of shared.rules?.tree || []) {
        if ((mine?.unlocked || []).includes(node.id)) names.add(node.unlocks[1]);
      }
      return names;
    }

    // The tree is shown between two games: in the lobby and after a game (LLNG-532).
    function renderTree() {
      const round = shared.round;
      const mine = me();
      const view = Tree.bindDialog({ open: "bulwark-tree-open", dialog: "bulwark-tree", body: "bulwark-tree-body", close: "bulwark-tree-close" }, t);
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

    function renderShop() {
      const round = shared.round;
      const mine = me();
      const shop = node("bulwark-shop");
      shop.hidden = !playing();
      if (shop.hidden || !shared.rules) return;
      const fill = Controls.fill;
      const known = unlockedNames(mine);
      TOOLS.forEach(([name, key, fallback], index) => {
        const button = node(`bulwark-tool-${name}`);
        const price = shared.rules.structures[name]?.cost;
        button.hidden = !(index < NUMBERED_TOOLS || known.has(name));
        button.textContent = `${index < NUMBERED_TOOLS ? `${index + 1} ` : ""}${t(key, fallback)}${price ? ` (${price})` : ""}`;
        button.disabled = round.phase !== "build" && name !== "upgrade";
        button.setAttribute("aria-pressed", String(scene.tool === name));
      });
      for (const [name, key, fallback] of WEAPONS) {
        const button = node(`bulwark-weapon-${name}`);
        button.hidden = !(shared.rules.base_weapons.includes(name) || known.has(name));
        const price = shared.rules.weapons[name].price;
        button.textContent = mine.owned.includes(name) ? t(key, fallback) : `${t(key, fallback)} (${price})`;
        button.setAttribute("aria-pressed", String(mine.weapon === name));
      }
      const power = node("bulwark-power");
      power.textContent = mine.power >= shared.rules.max_power
        ? t("ui.bulwark_power_max", "Damage: maximum")
        : fill(t("ui.bulwark_power", "Damage level {level} → {next} ({price})"), { level: mine.power, next: mine.power + 1, price: 80 * mine.power });
      power.disabled = mine.power >= shared.rules.max_power;
      const shield = node("bulwark-shield");
      const next = shared.rules.shield_levels[round.shield_level];
      shield.textContent = next
        ? fill(t("ui.bulwark_shield", "7 Shield level {level} → {next} ({price})"), { level: round.shield_level, next: round.shield_level + 1, price: next.price })
        : t("ui.bulwark_shield_max", "Shield: maximum");
      shield.disabled = !next;
    }

    function renderPlayers() {
      const list = node("bulwark-players");
      const round = shared.round;
      list.replaceChildren();
      for (const player of round?.players || []) {
        const item = document.createElement("li");
        item.className = "bulwark-defender";
        item.style.setProperty("--defender", Core.playerColour(player.slot));
        const name = document.createElement("span");
        name.className = "bulwark-defender-name";
        name.textContent = player.name;
        const info = document.createElement("span");
        info.className = "bulwark-defender-info";
        info.textContent = round.status === "lobby" ? "" : Controls.fill(t("ui.bulwark_stats", "{mana} mana · {kills} kills"), { mana: player.mana, kills: player.kills });
        if (player.ready && round.phase === "build") info.textContent += " ✔";
        item.append(name, info);
        if (playing() && player.client_id !== shared.clientId) {
          const gift = document.createElement("button");
          gift.type = "button";
          gift.textContent = "+50";
          gift.title = t("ui.bulwark_gift", "Give 50 mana");
          gift.setAttribute("aria-label", gift.title);
          gift.addEventListener("click", () => action("gift", { slot: player.slot }));
          item.append(gift);
        }
        list.append(item);
      }
    }

    function render() {
      const round = shared.round;
      const mine = me();
      const status = round?.status || "";
      const show = (id, visible) => { node(id).hidden = !visible; };
      show("bulwark-create", !round || status === "finished" && !mine);
      show("bulwark-join", ["lobby", "running", "finished"].includes(status) && !mine && round.players.length < 8);
      show("bulwark-leave", Boolean(mine) && status !== "running"); // while it runs: give up
      show("bulwark-start", status === "lobby" && canSteer());
      show("bulwark-rematch", status === "finished" && canSteer());
      show("bulwark-ready", building() && !mine?.ready);
      // The host picks how much mana there is; everybody else reads it.
      show("bulwark-settings", Boolean(round) && canSteer());
      const select = node("bulwark-income");
      if (round && shared.rules) {
        if (select.options.length !== shared.rules.income_choices.length) {
          select.replaceChildren(...shared.rules.income_choices.map((value) => {
            const option = document.createElement("option");
            option.value = String(value);
            return option;
          }));
        }
        for (const option of select.options) option.textContent = incomeText(t, Number(option.value));
        select.value = String(round.income);
        const maps = node("bulwark-map");
        if (maps.options.length !== (shared.rules.maps || []).length) {
          maps.replaceChildren(...(shared.rules.maps || []).map((key) => {
            const option = document.createElement("option");
            option.value = key;
            return option;
          }));
        }
        for (const option of maps.options) option.textContent = t(`ui.bulwark_map_${option.value}`, option.value);
        maps.value = round.map || "meadow";
        // A running game keeps its map.
        maps.disabled = round.status === "running";
      }
      node("bulwark-camera").textContent = t(...CAMERA_TEXT[scene.camera]);
      const share = round && !canSteer() && round.income !== 100 ? `  ·  ${t("ui.bulwark_income", "Mana")} ${incomeText(t, round.income)}` : "";
      node("bulwark-status").textContent = scene.message || statusLine(t, round, shared.clientId) + share;
      const active = status === "running";
      controls?.update({
        pause: active && (Boolean(mine) || canSteer()), paused: Boolean(round?.paused),
        stop: active && canSteer(), reset: (active || status === "finished") && canSteer(),
        next: status === "finished",
        giveUp: active && Boolean(mine),
      });
      renderShop();
      renderTree();
      renderPlayers();
      ctx.setBadge(status === "lobby" && !mine ? String(round.players.length) : "");
    }

    function applyText() {
      for (const [id, key, fallback] of STATIC_TEXT) if (node(id)) node(id).textContent = t(key, fallback);
      controls?.applyText();
      node("bulwark-income-label").textContent = t("ui.bulwark_income_label", "Mana per wave");
      node("bulwark-map-label").textContent = t("ui.bulwark_map_label", "Map");
      node("bulwark-canvas").setAttribute("aria-label", t("ui.bulwark_canvas", "Battlefield"));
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
      const tool = Number(key) >= 1 && Number(key) <= NUMBERED_TOOLS ? TOOLS[Number(key) - 1] : null;
      if (KEY_AXES[key]) input.held.add(key);
      else if (key === " ") { if (!event.repeat) jump(); }
      else if (key === "+" || key === "-") zoom(key === "+" ? 1 / 1.2 : 1.2);
      else if (event.repeat) return;
      else if (tool) { if (building() || tool[0] === "upgrade") chooseTool(tool[0]); }
      else if (key === "7") action("shield");
      else if (key === "escape" && scene.tool) { scene.tool = ""; render(); }
      else if (key === "r") { if (building()) action("ready"); }
      else if (key === "v") node("bulwark-camera").click();
      else if (key === "q") {
        const owned = WEAPONS.map(([name]) => name).filter((name) => me().owned.includes(name));
        action("arm", { weapon: owned[(owned.indexOf(me().weapon) + 1) % owned.length] });
      } else return;
      event.preventDefault();
    }

    function bind() {
      ctx.registerPlaying?.(playing); // the controller drives the game only while a round runs (LLNG-522)
      controls = Controls.create({
        prefix: "bulwark", onGiveUp: () => action("leave"), t, isActive: ctx.isActive,
        onPause: (paused) => { release(); action("pause", { paused }); }, onStop: () => action("stop"), onReset: () => action("reset"),
      });
      ctx.onPartyEvent("bulwark.round", () => load().catch(() => {}));
      ctx.onPartyEvent("bulwark.board", onBoard);
      ctx.onPartyEvent("bulwark.plan", onPlan);
      node("bulwark-zoom-in").addEventListener("click", () => zoom(1 / 1.25));
      node("bulwark-zoom-out").addEventListener("click", () => zoom(1.25));
      node("bulwark-canvas").addEventListener("wheel", (event) => {
        event.preventDefault();
        zoom(Math.exp(Math.max(-200, Math.min(200, event.deltaY)) * 0.0015));
        pointer(event);
      }, { passive: false });
      ctx.onPartyEvent("bulwark.tick", onTick);
      for (const type of ["party.resync", "games.resync"]) ctx.onPartyEvent(type, () => load().catch(() => {}));
      for (const name of ["create", "join", "leave", "start", "rematch", "ready"]) {
        node(`bulwark-${name}`).addEventListener("click", () => action(name));
      }
      node("bulwark-camera").addEventListener("click", () => {
        scene.camera = scene.camera === "follow" ? "map" : "follow";
        render();
        ensureLoop();
      });
      for (const [name] of TOOLS) node(`bulwark-tool-${name}`).addEventListener("click", () => chooseTool(name));
      for (const [name] of WEAPONS) node(`bulwark-weapon-${name}`).addEventListener("click", () => action("arm", { weapon: name }));
      node("bulwark-power").addEventListener("click", () => action("power"));
      node("bulwark-shield").addEventListener("click", () => action("shield"));
      node("bulwark-map").addEventListener("change", (event) => action("configure", { map: event.target.value }));
      node("bulwark-income").addEventListener("change", (event) => action("configure", { income: Number(event.target.value) }));
      const canvas = node("bulwark-canvas");
      canvas.addEventListener("pointermove", (event) => { pointer(event); if (shared.round?.status !== "running") ensureLoop(); });
      canvas.addEventListener("pointerdown", (event) => {
        if (event.button !== 0) return;
        event.preventDefault();
        canvas.focus({ preventScroll: true });
        pointer(event);
        if (scene.tool && (building() || scene.tool === "upgrade") && playing()) useTool();
        else input.firing = true;
      });
      canvas.addEventListener("contextmenu", (event) => { event.preventDefault(); scene.tool = ""; render(); });
      window.addEventListener("pointerup", () => { input.firing = false; });
      window.addEventListener("blur", release);
      document.addEventListener("keydown", (event) => onKey(event, true));
      document.addEventListener("keyup", (event) => onKey(event, false));
      window.addEventListener("resize", () => ensureLoop());
    }

    return { applyText, load: () => load().then(ensureLoop), bind };
  }

  const api = { create, moveFrom, planMessage, statusLine, incomeText };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.BulwarkUI = api;
})();
