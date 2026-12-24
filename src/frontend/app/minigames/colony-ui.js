// Space Engineer (LLNG-610): the window part. It flies the own astronaut and
// reports where it is; the server decides about parts, runs bots and economy.
// The planet is drawn in plain WebGL2.
(() => {
  const NODE = typeof module !== "undefined" && module.exports;
  const Controls = NODE ? require("./controls.js") : window.MinigameControls;
  const Core = NODE ? require("./colony-core.js") : window.ColonyCore;
  const playSound = (name) => { if (!NODE) window.MinigameSound?.play(name); };

  const SEND_GAP_MS = 100;
  const STAGE_MIN_PX = 380;
  const STAGE_BOTTOM_PX = 44;
  const SUIT_COLOURS = [[0.13, 0.9, 1], [1, 0.25, 0.95], [1, 0.7, 0.12], [0.5, 1, 0.23], [0.6, 0.42, 1], [1, 0.3, 0.37]];
  const BUILDING_NAMES = {
    habitat: "Living quarters", canteen: "Canteen", icewell: "Ice well", oxygen: "Oxygen plant", farm: "Fields",
    forest: "Tree dome", mine: "Ore mine", smelter: "Smelter", solar: "Solar plant", wind: "Wind turbines",
    geothermal: "Geothermal plant", battery: "Battery store", hydrogen: "Hydrogen plant", shield: "Shield generator",
  };
  const BUILDING_HINTS = {
    habitat: "room for residents", canteen: "meals", icewell: "water from the ice", oxygen: "air to breathe", farm: "food",
    forest: "wood", mine: "ore", smelter: "iron from ore", solar: "power, best in summer", wind: "power, best in winter",
    geothermal: "steady power", battery: "stores power", hydrogen: "stores surplus as hydrogen", shield: "keeps air in and meteorites out",
  };
  const KIND_NAMES = { foundation: "Foundation", frame: "Frame", wall: "Wall", window: "Window", roof: "Roof", module: "Equipment" };
  const STOCK_NAMES = { iron: "Iron", wood: "Wood", ore: "Ore", water: "Water", food: "Food", charge: "Battery", hydrogen: "Hydrogen" };
  const NEEDS = { housing: "living quarters", meals: "canteens", water: "water", oxygen: "oxygen", food: "food" };
  const STATIC_TEXT = [
    ["colony-rules", "ui.colony_rules", "Build a colony on a distant planet, together. Everybody holds different part types: fetch a part at the landing pad, fly to its glowing place, turn it until it fits and set it. Grow to 1,000,000 residents."],
    ["colony-create", "ui.colony_create", "Open a colony"], ["colony-join", "ui.colony_join", "Join"],
    ["colony-leave", "ui.colony_leave", "Leave"], ["colony-start", "ui.colony_start", "Start"],
    ["colony-build-label", "ui.colony_build_label", "Build"], ["colony-players-label", "ui.colony_players", "Builders"],
    ["colony-keys", "ui.colony_keys", "WASD fly, Space up, Shift down, drag the mouse or use the arrow keys to look. 1–6 take a part at the pad, R turns it, E sets it, X puts it away."],
  ];

  const name = (t, kind) => t(`ui.colony_building_${kind}`, BUILDING_NAMES[kind]);
  const partName = (t, kind) => t(`ui.colony_part_${kind}`, KIND_NAMES[kind]);
  const number = (value) => Math.round(Number(value) || 0).toLocaleString(document?.documentElement?.lang || "en");

  // ---- pure helpers (tested in Node) ----
  function statusLine(t, round, selfId) {
    const fill = Controls.fill;
    if (!round) return t("ui.colony_no_round", "No colony is open.");
    if (round.status === "lobby") {
      return fill(t("ui.colony_waiting", "Waiting for builders: {names}"), { names: round.players.map((p) => p.name).join(", ") });
    }
    const flow = Controls.flowText(t, round, 0);
    if (flow) return flow;
    if (round.status === "finished") return t("ui.colony_saved", "The colony is saved. Open it again to build on.");
    if (!round.players.some((player) => player.client_id === selfId)) return t("ui.colony_watching", "You are watching. Join to help.");
    return t("ui.colony_running", "Build together: everybody holds other parts.");
  }

  // What to do next, in one line.
  function hint(t, board, me, slot, atDepot) {
    const fill = Controls.fill;
    if (!me) return "";
    if (!board.buildings.some((building) => building.project)) return t("ui.colony_hint_plan", "Choose what to build next in the list on the right.");
    if (me.carry) {
      if (!slot) return fill(t("ui.colony_hint_no_slot", "No free place for your {part} yet: others have to build first. X puts it away."), { part: partName(t, me.carry) });
      if (slot.distance > 4.5) return fill(t("ui.colony_hint_fly", "Fly to the glowing place ({metres} m)."), { metres: Math.round(slot.distance) });
      if (!slot.fits) return t("ui.colony_hint_turn", "Turn the part with R until it fits.");
      return t("ui.colony_hint_place", "E: set the part.");
    }
    const usable = me.kinds.filter((kind) => board.buildings.some((b) => b.project && b.parts.some((p) => p[1] === kind && !p[6] && p[8])));
    if (!usable.length) return t("ui.colony_hint_wait", "Your parts are not needed right now: the others are building their share.");
    const list = usable.map((kind) => `${me.kinds.indexOf(kind) + 1} ${partName(t, kind)}`).join(", ");
    return fill(atDepot ? t("ui.colony_hint_take", "Take a part: {parts}") : t("ui.colony_hint_depot", "Fly to the landing pad for: {parts}"), { parts: list });
  }

  function create(ctx) {
    const t = (key, fallback) => ctx.t(key, fallback);
    const node = (id) => document.getElementById(id);
    const sound = (name) => { if (ctx.isActive()) playSound(name); };
    const shared = { round: null, selfId: "", canManage: false, rules: null, board: null, economy: null, terrain: null };
    const body = { x: 5, y: 1, z: 0, vx: 0, vy: 0, vz: 0, yaw: 0 };
    const view = { yaw: -Math.PI / 2, pitch: 0.45, distance: 11, held: new Set(), frame: 0, last: 0, sent: 0, seq: 0, turn: 0, placed: false, message: "", meteor: null, gl: null, others: new Map(), menu: "" };
    let controls = null;

    const me = () => shared.round?.players.find((player) => player.client_id === shared.selfId) || null;
    const running = () => shared.round?.status === "running" && !shared.round.paused;
    const playing = () => Boolean(me() && running());

    async function load() {
      let result;
      try {
        result = await ctx.partyAction("colony.state");
      } catch (error) {
        view.message = ctx.partyErrorText(error);
        render();
        return;
      }
      const before = shared.round?.id;
      shared.round = result.round || null;
      shared.selfId = result.client_id;
      shared.canManage = Boolean(result.can_manage);
      shared.rules = result.rules;
      shared.board = result.board || { buildings: [], options: {}, upgrades: {} };
      shared.economy = result.economy || null;
      shared.terrain = result.terrain || { things: [] };
      const mine = me();
      if (mine && (before !== shared.round.id || !view.placed)) {
        Object.assign(body, { x: mine.x, y: mine.y, z: mine.z, vx: 0, vy: 0, vz: 0 });
        view.turn = mine.turn;
        view.placed = true;
        // Look at the building site, or at the landing pad.
        const site = shared.board.buildings.find((building) => building.project) || { x: 0, z: 0 };
        view.yaw = Math.atan2(site.x - mine.x, site.z - mine.z);
      }
      if (view.gl) view.gl.dirty = true;
      render();
      ensureLoop();
    }

    async function action(type, extra = {}) {
      try {
        view.message = "";
        await ctx.partyAction(`colony.${type}`, { ...(shared.round ? { round: shared.round.id } : {}), ...extra });
      } catch (error) {
        view.message = ctx.partyErrorText(error);
        sound("stop");
        render();
        return false;
      }
      if (["create", "join", "leave", "start", "reset", "stop"].includes(type)) await load();
      return true;
    }

    function onBoard(data) {
      if (!shared.round || data.round !== shared.round.id) return;
      if (!shared.board || !Core.applyUpdate(shared.board, data.update)) { load().catch(() => {}); return; }
      shared.round.players = data.players;
      shared.economy = data.economy;
      if (view.gl) view.gl.dirty = true;
      render();
      ensureLoop();
    }

    function onTick(data) {
      if (!shared.round || data.round !== shared.round.id) return;
      const byId = new Map(shared.round.players.map((player) => [player.client_id, player]));
      let changed = false;
      for (const [id, x, y, z, yaw, carry, turn] of data.players) {
        const player = byId.get(id);
        if (!player) continue;
        if (player.carry !== carry) changed = true;
        Object.assign(player, { x, y, z, yaw, carry, turn });
      }
      if (changed) render();
      ensureLoop();
    }

    function slotFor(mine, reach) {
      if (!mine?.carry || !shared.board) return null;
      return Core.findSlot(shared.board, mine.carry, view.turn, [body.x, body.y, body.z], shared.rules, reach);
    }

    const atDepot = () => shared.rules && Math.hypot(body.x - shared.rules.depot[0], body.y - shared.rules.depot[1], body.z - shared.rules.depot[2]) <= shared.rules.depot_reach;

    function report(now, force = false) {
      if (!playing() || (!force && now - view.sent < SEND_GAP_MS)) return Promise.resolve();
      view.sent = now;
      view.seq += 1;
      return ctx.partyAction("colony.input", { round: shared.round.id, x: body.x, y: body.y, z: body.z, yaw: body.yaw, turn: view.turn, seq: view.seq }).catch(() => {});
    }

    async function place() {
      const slot = slotFor(me(), shared.rules.reach);
      if (!slot) return;
      await report(performance.now(), true);
      if (await action("place", { building: slot.building, part: slot.part, turn: view.turn })) sound("drop");
    }

    async function take(index) {
      const kind = me()?.kinds[index];
      if (!kind) return;
      await report(performance.now(), true);
      if (await action("take", { kind })) sound("pickup");
    }

    // ---- drawing ------------------------------------------------------------------
    function createRenderer(canvas) {
      const G = window.GlowtrailGL;
      const gl = canvas.getContext("webgl2", { antialias: true });
      if (!gl || !G) return null;
      const compile = (type, source) => {
        const shader = gl.createShader(type);
        gl.shaderSource(shader, source);
        gl.compileShader(shader);
        return shader;
      };
      const program = gl.createProgram();
      gl.attachShader(program, compile(gl.VERTEX_SHADER, `#version 300 es
        layout(location=0) in vec3 p; layout(location=1) in vec3 n; layout(location=2) in vec4 c;
        uniform mat4 m; out vec4 colour; out float depth;
        void main() {
          float light = 0.45 + 0.55 * max(0.0, dot(n, normalize(vec3(0.5, 0.8, 0.3))));
          colour = vec4(c.rgb * light, c.a); gl_Position = m * vec4(p, 1.0); depth = gl_Position.w;
        }`));
      gl.attachShader(program, compile(gl.FRAGMENT_SHADER, `#version 300 es
        precision mediump float; in vec4 colour; in float depth; uniform vec3 fog; out vec4 result;
        void main() { float f = clamp((depth - 60.0) / 200.0, 0.0, 0.85); result = vec4(mix(colour.rgb, fog, f), colour.a); }`));
      gl.linkProgram(program);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null;
      const uniforms = { m: gl.getUniformLocation(program, "m"), fog: gl.getUniformLocation(program, "fog") };
      const mesh = () => {
        const array = gl.createVertexArray(), buffer = gl.createBuffer();
        gl.bindVertexArray(array);
        gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
        const stride = Core.FLOATS * 4;
        [[0, 3, 0], [1, 3, 12], [2, 4, 24]].forEach(([location, size, offset]) => {
          gl.enableVertexAttribArray(location);
          gl.vertexAttribPointer(location, size, gl.FLOAT, false, stride, offset);
        });
        return { array, buffer, count: 0 };
      };
      const upload = (target, data, usage) => {
        gl.bindBuffer(gl.ARRAY_BUFFER, target.buffer);
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), usage);
        target.count = data.length / Core.FLOATS;
      };
      return { gl, G, program, uniforms, mesh, upload, still: mesh(), sites: mesh(), moving: mesh(), clear: mesh(), settled: "", dirty: true };
    }

    function pushBuildings(out, buildings) {
      for (const building of buildings) {
        for (const part of building.parts) {
          if (!part[6]) continue;
          Core.pushShape(out, Core.partBoxes(part[1], building.kind, shared.rules), Core.partPosition(building, part, shared.rules), part[5]);
        }
      }
      return out;
    }

    // A grown colony takes many milliseconds to mesh, so finished buildings are
    // only rebuilt when their set changes; building sites follow every part.
    const settled = () => (shared.board?.buildings || []).filter((building) => !building.project);
    // The first rock tells planets apart: a reset starts again with the same building numbers.
    const settledKey = () => `${shared.economy?.season}|${shared.terrain?.things?.[0]}|${settled().map((building) => `${building.id}:${building.parts.length}`).join()}`;

    // Ground, landing pad, rocks and every finished building.
    function stillMesh() {
      const out = [], rules = shared.rules;
      const winter = shared.economy?.season === "winter";
      const size = 14;
      for (let x = -rules.half - 40; x < rules.half + 40; x += size) {
        for (let z = -rules.half - 40; z < rules.half + 40; z += size) {
          const shade = 0.9 + 0.2 * Math.abs(Math.sin(x * 12.9898 + z * 78.233));
          const ground = winter ? [0.62 * shade, 0.66 * shade, 0.76 * shade] : [0.5 * shade, 0.3 * shade, 0.24 * shade];
          Core.pushBox(out, x + size / 2, -0.5, z + size / 2, size, 1, size, ground);
        }
      }
      Core.pushBox(out, 0, 0.06, 0, 9, 0.12, 9, [0.24, 0.27, 0.34]);
      Core.pushBox(out, 0, 0.14, 0, 5, 0.06, 0.6, [1, 0.8, 0.2]);
      Core.pushBox(out, 0, 0.14, 0, 0.6, 0.06, 5, [1, 0.8, 0.2]);
      for (const corner of [[-4, -4], [4, -4], [-4, 4], [4, 4]]) Core.pushBox(out, corner[0], 1, corner[1], 0.3, 2, 0.3, [0.13, 0.9, 1]);
      for (const [kind, x, z, s] of shared.terrain?.things || []) {
        const colour = kind === "ice" ? [0.75, 0.9, 1] : kind === "crystal" ? [0.6, 0.35, 0.95] : [0.36, 0.24, 0.22];
        if (kind === "crystal") {
          Core.pushBox(out, x, s, z, s * 0.35, s * 2, s * 0.35, colour);
          Core.pushBox(out, x + s * 0.4, s * 0.5, z, s * 0.25, s, s * 0.25, colour);
        } else {
          Core.pushBox(out, x, s * 0.35, z, s * 1.4, s * 0.7, s, colour);
          Core.pushBox(out, x + s * 0.2, s * 0.85, z, s * 0.7, s * 0.4, s * 0.6, colour);
        }
      }
      return pushBuildings(out, settled());
    }

    function draw(now) {
      const canvas = node("colony-canvas"), renderer = view.gl;
      const { gl, G, uniforms } = renderer;
      const box = canvas.getBoundingClientRect();
      const [width, height] = Controls.renderSize(box.width, box.height, window.devicePixelRatio);
      if (canvas.width !== width || canvas.height !== height) { canvas.width = width; canvas.height = height; }
      if (renderer.dirty) {
        const key = settledKey();
        if (key !== renderer.settled) { renderer.upload(renderer.still, stillMesh(), gl.STATIC_DRAW); renderer.settled = key; }
        renderer.upload(renderer.sites, pushBuildings([], (shared.board?.buildings || []).filter((building) => building.project)), gl.DYNAMIC_DRAW);
        renderer.dirty = false;
      }
      const solid = [], ghosts = [], rules = shared.rules;
      const mine = me(), pulse = 0.5 + 0.5 * Math.sin(now / 180);
      for (const player of shared.round?.players || []) {
        const own = player.client_id === shared.selfId;
        let at = [player.x, player.y, player.z], yaw = player.yaw, turn = player.turn;
        if (own && view.placed) { at = [body.x, body.y, body.z]; yaw = body.yaw; turn = view.turn; }
        else {
          // Ease towards the last report, so others and bots glide.
          const shown = view.others.get(player.client_id) || at.slice();
          for (let i = 0; i < 3; i += 1) shown[i] += (at[i] - shown[i]) * 0.2;
          view.others.set(player.client_id, shown);
          at = shown;
        }
        const colour = SUIT_COLOURS[(player.slot - 1) % SUIT_COLOURS.length];
        Core.pushAstronaut(solid, at, yaw, colour);
        if (player.carry) {
          const ahead = [at[0] + Math.sin(yaw) * 1.1, at[1], at[2] + Math.cos(yaw) * 1.1];
          Core.pushShape(solid, Core.partBoxes(player.carry, "", rules), ahead, turn, 1, null, 0.45);
        }
      }
      // Open slots: faint outlines, the own part's places glow, the aimed one shows the fit.
      const aimed = slotFor(mine, rules.reach), guide = aimed || slotFor(mine, Infinity);
      for (const building of shared.board?.buildings || []) {
        if (!building.project) continue;
        const tint = Core.BUILDING_COLOURS[building.kind];
        Core.pushBox(solid, building.x, 0.05, building.z, 9, 0.1, 7, tint.map((v) => v * 0.45));
        for (const part of building.parts) {
          if (part[6]) continue;
          const at = Core.partPosition(building, part, rules);
          const wanted = mine?.carry === part[1] && part[8];
          const isAimed = aimed && aimed.building === building.id && aimed.part === part[0];
          const colour = isAimed ? (aimed.fits ? [0.3, 1, 0.4] : [1, 0.6, 0.1]) : wanted ? [0.2, 0.95, 1] : [0.85, 0.9, 1];
          const alpha = isAimed ? 0.75 : wanted ? 0.35 + 0.25 * pulse : part[8] ? 0.16 : 0.06;
          Core.pushShape(ghosts, Core.partBoxes(part[1], building.kind, rules), at, part[5], alpha, colour);
        }
      }
      if (guide && !aimed) {
        // A beam over the next place for the carried part.
        Core.pushBox(ghosts, guide.at[0], guide.at[1] + 14, guide.at[2], 0.25, 26, 0.25, [0.2, 0.95, 1], 0.5);
      }
      const economy = shared.economy;
      if (economy && economy.shield > 0) {
        const radius = 62, strength = Math.min(1, economy.shield / Math.max(1, economy.shield_needed));
        for (let i = 0; i < 48; i += 1) {
          const angle = (i / 48) * Math.PI * 2;
          Core.pushBox(ghosts, Math.cos(angle) * radius, 2 + 4 * strength, Math.sin(angle) * radius, 0.3, 4 + 8 * strength, 0.3, [0.25, 0.9, 1], 0.25 + 0.2 * pulse);
        }
      }
      if (view.meteor) {
        const age = (now - view.meteor.at) / 1400;
        if (age >= 1) view.meteor = null;
        else {
          const height0 = view.meteor.held ? 22 : 2, drop = height0 + (1 - Math.min(1, age * 1.6)) * 60;
          Core.pushBox(solid, view.meteor.x, drop, view.meteor.z, 1.6, 1.6, 1.6, [1, 0.45, 0.1]);
          if (age > 0.62) Core.pushBox(ghosts, view.meteor.x, height0, view.meteor.z, age * 14, view.meteor.held ? 0.3 : age * 6, age * 14, view.meteor.held ? [0.3, 0.9, 1] : [1, 0.6, 0.2], (1 - age) * 1.4);
        }
      }
      renderer.upload(renderer.moving, solid, gl.STREAM_DRAW);
      renderer.upload(renderer.clear, ghosts, gl.STREAM_DRAW);

      const target = view.placed && mine ? [body.x, body.y + 1, body.z] : [0, 2, 0];
      const distance = mine ? view.distance : 85;
      const yaw = mine ? view.yaw : now / 9000;
      const pitch = mine ? view.pitch : 0.75;
      const eye = [
        target[0] - Math.sin(yaw) * Math.cos(pitch) * distance,
        Math.max(0.6, target[1] + Math.sin(pitch) * distance),
        target[2] - Math.cos(yaw) * Math.cos(pitch) * distance,
      ];
      const matrix = G.multiply(G.perspective(1.05, width / height, 0.3, 500), G.lookAt(eye, target, [0, 1, 0]));
      const winter = economy?.season === "winter";
      const sky = winter ? [0.09, 0.11, 0.2] : [0.16, 0.07, 0.16];
      gl.viewport(0, 0, width, height);
      gl.clearColor(sky[0], sky[1], sky[2], 1);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);
      gl.useProgram(renderer.program);
      gl.uniformMatrix4fv(uniforms.m, false, matrix);
      gl.uniform3f(uniforms.fog, sky[0], sky[1], sky[2]);
      for (const mesh of [renderer.still, renderer.sites, renderer.moving, renderer.clear]) {
        const seeThrough = mesh === renderer.clear;
        if (seeThrough) { gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false); }
        gl.bindVertexArray(mesh.array);
        gl.drawArrays(gl.TRIANGLES, 0, mesh.count);
        if (seeThrough) { gl.disable(gl.BLEND); gl.depthMask(true); }
      }
    }

    function frame(now) {
      view.frame = 0;
      if (!ctx.isActive() || !shared.rules) { view.held.clear(); window.LLNGFx?.setBusy(false); return; }
      const seconds = Math.min(0.05, view.last ? (now - view.last) / 1000 : 0.016);
      view.last = now;
      const held = view.held;
      if (held.has("arrowleft")) view.yaw += 2 * seconds;
      if (held.has("arrowright")) view.yaw -= 2 * seconds;
      if (held.has("arrowup")) view.pitch = Math.max(-0.1, view.pitch - seconds);
      if (held.has("arrowdown")) view.pitch = Math.min(1.35, view.pitch + seconds);
      if (playing()) {
        const axis = (plus, minus) => (held.has(plus) ? 1 : 0) - (held.has(minus) ? 1 : 0);
        Core.fly(body, { forward: axis("w", "s"), side: axis("d", "a"), lift: axis(" ", "shift") }, view.yaw, seconds, shared.rules);
        report(now);
      }
      if (view.gl) draw(now);
      renderHint();
      const live = shared.round?.status === "running";
      window.LLNGFx?.setBusy(live);
      if (live) view.frame = window.requestAnimationFrame(frame);
    }

    function ensureLoop() {
      if (view.frame || !ctx.isActive() || !shared.rules) return;
      const stage = node("colony-stage");
      const top = stage.getBoundingClientRect().top + window.scrollY;
      if (!document.fullscreenElement) stage.style.height = `${Math.max(STAGE_MIN_PX, Math.floor(window.innerHeight - top - STAGE_BOTTOM_PX))}px`;
      else stage.style.height = "";
      if (!view.gl) view.gl = createRenderer(node("colony-canvas"));
      node("colony-nogl").hidden = Boolean(view.gl);
      view.last = 0;
      view.frame = window.requestAnimationFrame(frame);
    }

    // ---- panels -------------------------------------------------------------------
    function renderHint() {
      const overlay = node("colony-hint");
      const mine = me();
      const text = mine && running() ? hint(t, shared.board, mine, slotFor(mine, Infinity), atDepot()) : "";
      overlay.hidden = !text;
      if (overlay.textContent !== text) overlay.textContent = text;
    }

    function renderColony() {
      const box = node("colony-economy"), economy = shared.economy;
      box.replaceChildren();
      if (!economy) return;
      const fill = Controls.fill;
      const line = (text, warn = false) => {
        const item = document.createElement("p");
        item.textContent = text;
        item.classList.toggle("colony-warn", warn);
        box.append(item);
      };
      line(fill(t("ui.colony_population", "Residents: {count} of {goal}"), { count: number(economy.population), goal: number(economy.goal) }));
      const progress = document.createElement("progress");
      progress.max = 1;
      // Logarithmic: every tenfold step is visible on the way to a million.
      progress.value = Math.log10(Math.max(1, economy.population)) / Math.log10(economy.goal);
      box.append(progress);
      const season = economy.season === "winter" ? t("ui.colony_winter", "Winter") : t("ui.colony_summer", "Summer");
      line(fill(t("ui.colony_season", "{season}, {seconds} s left"), { season, seconds: economy.season_left }));
      line(fill(t("ui.colony_power", "Power: {made} of {needed} needed"), { made: number(economy.power_made), needed: number(economy.power_needed) }), economy.supplied < 1);
      line(fill(t("ui.colony_shield", "Shield: {have} of {need}"), { have: number(economy.shield), need: number(economy.shield_needed) }), economy.shield < economy.shield_needed);
      line(Object.entries(STOCK_NAMES).map(([key, fallback]) => `${t(`ui.colony_stock_${key}`, fallback)} ${number(economy.stock[key])}`).join(" · "));
      line(fill(t("ui.colony_lacking", "Growth needs more {what}."), { what: t(`ui.colony_need_${economy.lacking}`, NEEDS[economy.lacking]) }), true);
      if (economy.won) line(t("ui.colony_won", "One million residents: your colony has made it!"));
    }

    function renderMenu() {
      const menu = node("colony-build");
      const board = shared.board, economy = shared.economy;
      const active = Boolean(playing() && board && economy);
      node("colony-build-label").hidden = !active;
      // Rebuilt only on a change, so buttons do not vanish under the pointer.
      const affordable = (cost) => Object.entries(cost).every(([key, amount]) => economy.stock[key] >= amount);
      const entries = [];
      if (active) {
        const price = (cost) => Object.entries(cost).map(([key, amount]) => `${number(amount)} ${t(`ui.colony_stock_${key}`, STOCK_NAMES[key])}`).join(", ");
        for (const building of board.buildings.filter((item) => item.project)) {
          const open = building.parts.filter((part) => !part[6]).length;
          const label = building.project === "repair" ? t("ui.colony_repair", "Repair") : building.project === "upgrade" ? t("ui.colony_upgrading", "Upgrade") : t("ui.colony_building", "Under construction");
          entries.push({ text: `${label}: ${name(t, building.kind)} – ${Controls.fill(t("ui.colony_parts_left", "{count} parts left"), { count: open })}`,
            title: "", off: building.project !== "build" || !(shared.canManage || shared.round.creator_id === shared.selfId), run: () => action("cancel", { building: building.id }) });
        }
        for (const [kind, cost] of Object.entries(board.options)) {
          const count = board.buildings.filter((item) => item.kind === kind).length;
          entries.push({ text: `${name(t, kind)}${count ? ` ×${count}` : ""} – ${price(cost)}`, title: t(`ui.colony_hint_${kind}`, BUILDING_HINTS[kind]),
            off: board.full || !affordable(cost), run: () => action("plan", { kind }) });
        }
        for (const [id, cost] of Object.entries(board.upgrades)) {
          const building = board.buildings.find((item) => String(item.id) === id);
          if (!building) continue;
          entries.push({ text: `▲ ${name(t, building.kind)} ${building.level} → ${building.level + 1} – ${price(cost)}`, title: t(`ui.colony_hint_${building.kind}`, BUILDING_HINTS[building.kind]),
            off: !affordable(cost), run: () => action("plan", { building: building.id }) });
        }
      }
      const signature = JSON.stringify(entries.map((entry) => [entry.text, entry.off]));
      if (signature === view.menu) return;
      view.menu = signature;
      menu.replaceChildren(...entries.map((entry) => {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = entry.text;
        button.title = entry.title;
        button.disabled = entry.off;
        button.addEventListener("click", () => { entry.run(); node("colony-canvas").focus({ preventScroll: true }); });
        return button;
      }));
    }

    function render() {
      const round = shared.round, mine = me();
      node("colony-status").textContent = view.message || statusLine(t, round, shared.selfId);
      const steer = Boolean(round && (shared.canManage || round.creator_id === shared.selfId));
      node("colony-create").hidden = Boolean(round && round.status !== "finished");
      node("colony-join").hidden = !(round && round.status !== "finished" && !mine);
      node("colony-leave").hidden = !(round && round.status !== "finished" && mine);
      node("colony-start").hidden = !(round && round.status === "lobby" && steer);
      const live = round?.status === "running";
      controls?.update({
        pause: Boolean(live && (mine || steer)), paused: Boolean(round?.paused),
        stop: Boolean(round && round.status !== "finished" && steer), reset: Boolean(round && round.status !== "lobby" && steer),
      });
      node("colony-players").replaceChildren(...(round?.players || []).map((player) => {
        const item = document.createElement("li");
        const colour = SUIT_COLOURS[(player.slot - 1) % SUIT_COLOURS.length];
        item.style.borderColor = `rgb(${colour.map((v) => Math.round(v * 255)).join(",")})`;
        const kinds = player.kinds.map((kind) => partName(t, kind)).join(", ");
        item.textContent = `${player.name}${player.bot ? ` (${t("ui.colony_bot", "bot")})` : ""}: ${kinds}${player.carry ? ` ▶ ${partName(t, player.carry)}` : ""}`;
        return item;
      }));
      renderColony();
      renderMenu();
      renderHint();
      ctx.setBadge(round?.status === "lobby" && !mine ? String(round.players.length) : "");
    }

    function applyText() {
      for (const [id, key, fallback] of STATIC_TEXT) if (node(id)) node(id).textContent = t(key, fallback);
      node("colony-nogl").textContent = t("ui.colony_no_webgl", "This game needs 3D graphics (WebGL 2), which is not available here.");
      view.menu = "";
      render();
    }

    const KEYS = new Set(["w", "a", "s", "d", " ", "shift", "arrowleft", "arrowright", "arrowup", "arrowdown"]);

    function onKey(event, down) {
      const key = event.key.toLowerCase();
      if (!down) { view.held.delete(key); return; }
      if (!ctx.isActive() || !playing() || event.ctrlKey || event.altKey || event.metaKey) return;
      if (event.target.closest?.("input, textarea, select, button")) return;
      if (KEYS.has(key)) view.held.add(key);
      else if (event.repeat) return;
      else if (key === "r") { view.turn = (view.turn + 1) % 4; report(performance.now(), true); sound("rotate"); }
      else if (key === "e") place();
      else if (key === "x") action("drop");
      else if (key >= "1" && key <= "6") take(Number(key) - 1);
      else return;
      event.preventDefault();
    }

    function bind() {
      controls = Controls.create({
        prefix: "colony", t, isActive: ctx.isActive,
        onPause: (paused) => { view.held.clear(); action("pause", { paused }); }, onStop: () => action("stop"),
        onReset: () => { if (window.confirm(t("ui.colony_reset_confirm", "Give up this colony and land on a new planet? Everything built is lost."))) action("reset"); },
      });
      ctx.onPartyEvent("colony.round", () => load().catch(() => {}));
      ctx.onPartyEvent("colony.board", onBoard);
      ctx.onPartyEvent("colony.tick", onTick);
      ctx.onPartyEvent("colony.economy", (data) => {
        if (!shared.round || data.round !== shared.round.id) return;
        if (view.gl && shared.economy?.season !== data.economy.season) view.gl.dirty = true;
        shared.economy = data.economy;
        renderColony();
        renderMenu();
      });
      ctx.onPartyEvent("colony.meteor", (data) => {
        const building = shared.board?.buildings.find((item) => item.id === data.building);
        const angle = Math.random() * Math.PI * 2;
        view.meteor = { at: performance.now(), held: data.held, x: building ? building.x : Math.cos(angle) * 30, z: building ? building.z : Math.sin(angle) * 30 };
        sound(data.held ? "shield" : "explode");
        ensureLoop();
      });
      for (const type of ["party.resync", "games.resync"]) ctx.onPartyEvent(type, () => load().catch(() => {}));
      ctx.registerPlaying?.(playing); // the controller drives the game only while a round runs (LLNG-522)
      for (const type of ["create", "join", "leave", "start"]) node(`colony-${type}`).addEventListener("click", () => action(type));
      const canvas = node("colony-canvas");
      // A clicked button keeps the focus and would swallow the flying keys (Space presses it again).
      for (const id of ["colony-controls", "colony-create", "colony-join", "colony-start"]) {
        node(id).addEventListener("click", () => canvas.focus({ preventScroll: true }));
      }
      let drag = null;
      canvas.addEventListener("pointerdown", (event) => { drag = [event.clientX, event.clientY]; canvas.focus({ preventScroll: true }); canvas.setPointerCapture(event.pointerId); });
      canvas.addEventListener("pointermove", (event) => {
        if (!drag) return;
        view.yaw -= (event.clientX - drag[0]) * 0.006;
        view.pitch = Math.max(-0.1, Math.min(1.35, view.pitch + (event.clientY - drag[1]) * 0.004));
        drag = [event.clientX, event.clientY];
        ensureLoop();
      });
      canvas.addEventListener("pointerup", () => { drag = null; });
      canvas.addEventListener("wheel", (event) => {
        event.preventDefault();
        view.distance = Math.max(5, Math.min(60, view.distance * Math.exp(Math.max(-200, Math.min(200, event.deltaY)) * 0.0015)));
        ensureLoop();
      }, { passive: false });
      document.addEventListener("keydown", (event) => onKey(event, true));
      document.addEventListener("keyup", (event) => onKey(event, false));
      window.addEventListener("blur", () => view.held.clear());
      window.addEventListener("resize", () => ensureLoop());
    }

    return { applyText, load: () => load().then(ensureLoop), bind };
  }

  const api = { create, statusLine, hint };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.ColonyUI = api;
})();
