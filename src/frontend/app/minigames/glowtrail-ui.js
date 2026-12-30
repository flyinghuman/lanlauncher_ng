// Glowtrail (LLNG-382): the window part. The server runs the simulation and
// sends the moves of every tick; this file keeps a copy of the trails, draws
// them in 3D with plain WebGL (a 2D top view when WebGL is missing) and sends
// turns and boosts. ctx hands in the launcher's helpers.
(() => {
  const NODE = typeof module !== "undefined" && module.exports;
  const Controls = NODE ? require("./controls.js") : window.MinigameControls;
  const playSound = (name) => { if (!NODE) window.MinigameSound?.play(name); };
  const STATIC_TEXT = [
    ["glowtrail-rules", "ui.glowtrail_rules", "Your bike leaves a wall of light. Whoever hits a wall or a trail is out; the last one riding wins."],
    ["glowtrail-create", "ui.glowtrail_create", "Open a round"], ["glowtrail-join", "ui.glowtrail_join", "Join"],
    ["glowtrail-leave", "ui.glowtrail_leave", "Leave"], ["glowtrail-add-bot", "ui.glowtrail_add_bot", "Add bot"],
    ["glowtrail-start", "ui.glowtrail_start", "Start"], ["glowtrail-rematch", "ui.glowtrail_rematch", "Rematch"],
    ["glowtrail-record", "ui.glowtrail_record", "Enter into tournament"],
    ["glowtrail-players-label", "ui.glowtrail_players", "Riders"],
    ["glowtrail-keys", "ui.glowtrail_keys", "Left/right or A/D turn, space or up boosts, V switches the camera (chase, overview, top-down), F follows another rider. In the overview and top-down views the steering can be switched to map directions: arrows or WASD then drive up, left, down, right; boost with space."],
  ];
  const CAMERA_TEXT = {
    chase: ["ui.glowtrail_camera_chase", "Chase camera"], overview: ["ui.glowtrail_camera_overview", "Overview"],
    top: ["ui.glowtrail_camera_top", "Top-down view"],
  };
  const CAMERAS = Object.keys(CAMERA_TEXT);
  // In the two views with north up, keys may mean directions on the map instead of left and right.
  const STEERING_KEY = "llng.glowtrail.steering";
  const PAD_HEADINGS = { up: 0, right: 1, down: 2, left: 3 };

  const VERTEX = `
    attribute vec3 aPos; attribute vec4 aColour;
    uniform mat4 uViewProj; uniform mat4 uModel; uniform float uPoint;
    varying vec4 vColour; varying float vDepth;
    void main() {
      vec4 world = uModel * vec4(aPos, 1.0);
      gl_Position = uViewProj * world;
      gl_PointSize = uPoint / max(gl_Position.w, 0.5);
      vColour = aColour; vDepth = gl_Position.w;
    }`;
  const FRAGMENT = `
    precision mediump float;
    varying vec4 vColour; varying float vDepth;
    uniform float uFog; uniform float uRound;
    void main() {
      if (uRound > 0.5 && length(gl_PointCoord - 0.5) > 0.5) discard;
      float fog = clamp(vDepth / uFog, 0.0, 1.0);
      gl_FragColor = vec4(vColour.rgb, vColour.a * (1.0 - fog * 0.8));
    }`;
  const FLOOR_VERTEX = `
    attribute vec2 aPos; uniform mat4 uViewProj; uniform float uSize;
    varying vec2 vGrid; varying float vDepth;
    void main() {
      vec2 p = aPos * uSize; vGrid = p;
      gl_Position = uViewProj * vec4(p.x, 0.0, p.y, 1.0); vDepth = gl_Position.w;
    }`;
  const FLOOR_FRAGMENT = `
    precision mediump float;
    varying vec2 vGrid; varying float vDepth; uniform vec3 uAccent; uniform float uFog;
    float line(vec2 p, float width) { vec2 f = abs(fract(p) - 0.5); return smoothstep(0.5 - width, 0.5, max(f.x, f.y)); }
    void main() {
      float minor = line(vGrid, 0.035), major = line(vGrid / 8.0, 0.012);
      float fog = clamp(vDepth / uFog, 0.0, 1.0);
      vec3 colour = vec3(0.012, 0.025, 0.05) + uAccent * (minor * 0.22 + major * 0.55) * (1.0 - fog);
      gl_FragColor = vec4(mix(colour, vec3(0.01, 0.015, 0.03), fog * 0.7), 1.0);
    }`;

  // ---- pure helpers (tested in Node) ----
  // Apply one tick event to the riders; returns false when a tick was missed.
  function applyTick(view, data) {
    if (data.tick !== view.tick + 1) return false;
    for (const rider of view.riders) {
      const moves = data.moves?.[String(rider.slot)] || [];
      rider.previous = rider.trail[rider.trail.length - 1];
      rider.lastMoves = moves.length;
      for (const cell of moves) rider.trail.push([cell[0], cell[1]]);
      // The wall's old end vanishes; remember where it was so the tail can slide.
      const expired = Math.min(Number(data.expired?.[String(rider.slot)]) || 0, rider.trail.length - 1);
      rider.expired = expired;
      if (expired > 0) {
        rider.tailPrev = rider.trail[0];
        rider.trail.splice(0, expired);
      }
      if (moves.length >= 1) {
        const last = rider.trail[rider.trail.length - 1];
        const before = rider.trail[rider.trail.length - 2];
        const index = [[0, -1], [1, 0], [0, 1], [-1, 0]].findIndex(([dx, dy]) => last[0] - before[0] === dx && last[1] - before[1] === dy);
        if (index >= 0) rider.dir = index;
      }
      if ((data.crashed || []).includes(rider.slot)) rider.alive = false;
      rider.boost = (data.boost || []).includes(rider.slot);
    }
    // Food boxes: eaten ones vanish, new ones appear (LLNG-528).
    if (view.boxes) {
      for (const [x, y] of data.box_taken || []) view.boxes.delete(`${x},${y}`);
      for (const [x, y] of data.box_new || []) view.boxes.add(`${x},${y}`);
    }
    view.tick = data.tick;
    return true;
  }

  function ridersFrom(round) {
    return (round?.players || []).map((player) => ({
      slot: player.slot, name: player.name, clientId: player.client_id, bot: player.bot, alive: player.alive,
      place: player.place, wins: player.wins, dir: player.dir, boost: player.boost,
      trail: (player.trail || [[player.x, player.y]]).map((cell) => [cell[0], cell[1]]),
      previous: null, lastMoves: 0, built: 0, expired: 0, tailPrev: null,
    }));
  }

  // Room kept below the stage: the panel's own edge, and the jukebox spectrum when it shows.
  // Time the chase camera takes to follow a new heading (about 63 % of the swing).
  const CAMERA_SWING_SECONDS = 0.45;
  const RESIZE_EVERY_MS = 250;
  const SETTLE_MS = 1500;
  const STAGE_BOTTOM_PX = 44;
  const SPECTRUM_STRIP_PX = 44;
  const STAGE_MIN_PX = 320;

  // Height of the stage so that it ends at the bottom of the window (LLNG-406).
  function stageHeight(top, viewport, reserve) {
    return Math.max(STAGE_MIN_PX, Math.floor(viewport - top - reserve));
  }

  function statusLine(t, round, selfId) {
    if (!round) return t("ui.glowtrail_no_round", "No round is open.");
    const names = round.players.map((player) => player.name).join(", ");
    if (round.status === "lobby") return t("ui.glowtrail_waiting", "Waiting for riders: {names}").replace("{names}", names);
    const flow = Controls.flowText(t, round, 0);
    if (round.status === "countdown") return flow || t("ui.glowtrail_countdown", "Get ready…");
    if (round.status === "running") {
      const mine = round.players.find((player) => player.client_id === selfId);
      if (flow) return flow;
      if (mine && !mine.alive) return t("ui.glowtrail_out", "You are out – place {place}.").replace("{place}", String(mine.place));
      return t("ui.glowtrail_running", "Heat {heat} running.").replace("{heat}", String(round.heat));
    }
    if (round.stopped) return flow;
    if (!round.winner) return t("ui.glowtrail_draw", "Draw – nobody survived.");
    return t("ui.glowtrail_winner", "{name} wins heat {heat}.").replace("{name}", round.winner).replace("{heat}", String(round.heat));
  }

  function create(ctx) {
    // Sounds only for the game in view.
    const sound = (name) => { if (ctx.isActive()) playSound(name); };
    const G = window.GlowtrailGL;
    const node = (id) => document.getElementById(id);
    let shared = { round: null, clientId: "", canManage: false };
    const view = { tick: 0, riders: [], size: 64, tickAt: 0, tickMs: 83, boxes: new Set() };
    const scene = {
      gl: null, ctx2d: null, frame: 0, camera: "chase", follow: 0, yaw: 0, lastFrame: 0, particles: [],
      programs: null, staticBuffer: null, staticVertices: 0, staticCapacity: 0, borderBuffer: null, borderVertices: 0,
      dynamicBuffer: null, sizedAt: 0, finishedAt: 0, ratio: 1, accent: [0.13, 0.9, 1], bikeBuffers: new Map(), floorBuffer: null, message: "", resumeEnd: 0, shownCount: "",
    };
    let controls = null;
    let steerByMap = window.localStorage?.getItem(STEERING_KEY) === "map";
    const byMap = () => steerByMap && scene.camera !== "chase";
    const t = (key, fallback) => ctx.t(key, fallback);
    const me = () => shared.round?.players.find((player) => player.client_id === shared.clientId) || null;
    const canSteer = () => Boolean(shared.round) && (shared.round.creator_id === shared.clientId || shared.canManage);
    const riding = () => ["countdown", "running"].includes(shared.round?.status) && Boolean(me()?.alive);
    const frozen = () => Boolean(shared.round?.paused) || performance.now() < scene.resumeEnd;

    // ---- WebGL setup ----
    function compile(gl, vertex, fragment) {
      const program = gl.createProgram();
      for (const [type, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
        const shader = gl.createShader(type);
        gl.shaderSource(shader, source);
        gl.compileShader(shader);
        if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader) || "shader");
        gl.attachShader(program, shader);
      }
      gl.linkProgram(program);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program) || "link");
      // Asked once: these lookups wait for the graphics process, far too slow for every frame.
      const cached = (read) => {
        const known = new Map();
        return (name) => (known.has(name) ? known : known.set(name, read(program, name))).get(name);
      };
      return {
        program,
        location: cached((p, name) => gl.getUniformLocation(p, name)),
        attribute: cached((p, name) => gl.getAttribLocation(p, name)),
      };
    }

    function setupCanvas() {
      if (scene.gl || scene.ctx2d) return;
      const canvas = node("glowtrail-canvas");
      let gl = null;
      try {
        gl = canvas.getContext("webgl", { antialias: true, alpha: false, powerPreference: "high-performance" });
      } catch (_err) { gl = null; }
      if (!gl) {
        scene.ctx2d = canvas.getContext("2d");
        return;
      }
      try {
        scene.programs = { colour: compile(gl, VERTEX, FRAGMENT), floor: compile(gl, FLOOR_VERTEX, FLOOR_FRAGMENT) };
      } catch (error) {
        console.error(error);
        scene.ctx2d = null;
        return;
      }
      scene.gl = gl;
      scene.staticBuffer = gl.createBuffer();
      scene.borderBuffer = gl.createBuffer();
      scene.dynamicBuffer = gl.createBuffer();
      scene.floorBuffer = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, scene.floorBuffer);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, 0, 1, 0, 1, 1, 0, 0, 1, 1, 0, 1]), gl.STATIC_DRAW);
    }

    function resetGeometry() {
      const gl = scene.gl;
      if (!gl) return;
      scene.staticCapacity = view.size * view.size * G.WALL_VERTICES * G.FLOATS_PER_VERTEX;
      gl.bindBuffer(gl.ARRAY_BUFFER, scene.staticBuffer);
      gl.bufferData(gl.ARRAY_BUFFER, scene.staticCapacity * 4, gl.DYNAMIC_DRAW);
      scene.staticVertices = 0;
      const border = G.borderWalls(view.size);
      gl.bindBuffer(gl.ARRAY_BUFFER, scene.borderBuffer);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(border), gl.STATIC_DRAW);
      scene.borderVertices = border.length / G.FLOATS_PER_VERTEX;
      for (const rider of view.riders) rider.built = 0;
      buildStatic();
    }

    // Walls up to where the bike was at the start of the last tick are fixed
    // (rebuilt every tick, since the old ends vanish); the piece the bike is
    // still driving along and the sliding tail end are drawn per frame.
    function buildStatic() {
      const gl = scene.gl;
      if (!gl) return;
      const parts = [];
      let total = 0;
      for (const rider of view.riders) {
        const upTo = rider.alive ? rider.trail.length - 1 - rider.lastMoves : rider.trail.length - 1;
        rider.built = Math.max(0, upTo);
        // While the tail slides (drawn per frame) the first piece is not part of the fixed walls.
        const walls = G.trailWalls(rider.trail, rider.expired > 0 ? 2 : 1, upTo, G.rgb(G.slotColour(rider.slot)));
        if (walls.length) { parts.push(walls); total += walls.length; }
      }
      if (total > scene.staticCapacity) return; // cannot happen: walls are capped per rider
      const floats = new Float32Array(total);
      let offset = 0;
      for (const part of parts) { floats.set(part, offset); offset += part.length; }
      scene.staticVertices = total / G.FLOATS_PER_VERTEX;
      if (!total) return;
      gl.bindBuffer(gl.ARRAY_BUFFER, scene.staticBuffer);
      gl.bufferSubData(gl.ARRAY_BUFFER, 0, floats);
    }

    function headOf(rider, progress) {
      if (!rider.alive || !rider.previous || !rider.lastMoves) return G.cellCentre(rider.trail[rider.trail.length - 1]);
      return G.interpolate(rider.previous, rider.trail[rider.trail.length - 1], progress);
    }

    function focusRider() {
      const mine = view.riders.find((rider) => rider.clientId === shared.clientId && rider.alive);
      if (mine) return mine;
      const alive = view.riders.filter((rider) => rider.alive);
      if (!alive.length) return null;
      return alive[scene.follow % alive.length];
    }

    function bindColour(program) {
      const gl = scene.gl;
      const position = program.attribute("aPos"), colour = program.attribute("aColour");
      gl.enableVertexAttribArray(position);
      gl.enableVertexAttribArray(colour);
      gl.vertexAttribPointer(position, 3, gl.FLOAT, false, 28, 0);
      gl.vertexAttribPointer(colour, 4, gl.FLOAT, false, 28, 12);
    }

    function drawGl(now) {
      const gl = scene.gl;
      const canvas = gl.canvas;
      const { colour, floor } = scene.programs;
      const progress = (now - view.tickAt) / view.tickMs;
      const target = focusRider();
      // Without a rider to follow only the arena views make sense.
      const mode = target || scene.camera === "top" ? scene.camera : "overview";
      const head = target ? headOf(target, progress) : null;
      if (target) {
        // Soft swing after a turn instead of snapping to the new heading (LLNG-435).
        scene.yaw = G.smoothAngle(scene.yaw, G.yawOf(target.dir), Math.min(1, (now - scene.lastFrame) / 1000), CAMERA_SWING_SECONDS);
      }
      scene.lastFrame = now;
      const cam = G.camera(mode, head, scene.yaw, view.size);
      const projection = G.perspective(cam.fov || (mode === "overview" ? 0.9 : 1.05), canvas.width / canvas.height, 0.1, view.size * 4);
      const viewProj = G.multiply(projection, G.lookAt(cam.eye, cam.target, cam.up || [0, 1, 0]));
      const fog = { overview: view.size * 2.2, top: view.size * 3 }[mode] || 46;

      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.clearColor(0.01, 0.015, 0.03, 1);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);
      gl.depthMask(true);
      gl.disable(gl.BLEND);

      gl.useProgram(floor.program);
      gl.uniformMatrix4fv(floor.location("uViewProj"), false, viewProj);
      gl.uniform1f(floor.location("uSize"), view.size);
      gl.uniform1f(floor.location("uFog"), fog);
      gl.uniform3fv(floor.location("uAccent"), scene.accent);
      gl.bindBuffer(gl.ARRAY_BUFFER, scene.floorBuffer);
      const floorPos = floor.attribute("aPos");
      gl.enableVertexAttribArray(floorPos);
      gl.vertexAttribPointer(floorPos, 2, gl.FLOAT, false, 0, 0);
      gl.drawArrays(gl.TRIANGLES, 0, 6);
      gl.disableVertexAttribArray(floorPos);

      gl.useProgram(colour.program);
      gl.uniformMatrix4fv(colour.location("uViewProj"), false, viewProj);
      gl.uniform1f(colour.location("uFog"), fog);
      gl.uniform1f(colour.location("uRound"), 0);
      gl.uniform1f(colour.location("uPoint"), 0);
      // Bikes: solid boxes.
      for (const rider of view.riders) {
        if (!rider.alive) continue;
        let buffer = scene.bikeBuffers.get(rider.slot);
        if (!buffer) {
          buffer = gl.createBuffer();
          gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
          gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(G.bikeBox(G.rgb(G.slotColour(rider.slot)))), gl.STATIC_DRAW);
          scene.bikeBuffers.set(rider.slot, buffer);
        }
        const position = headOf(rider, progress);
        gl.uniformMatrix4fv(colour.location("uModel"), false, G.placement(position[0], position[1], G.yawOf(rider.dir), rider.boost ? 1.15 : 1));
        gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
        bindColour(colour);
        gl.drawArrays(gl.TRIANGLES, 0, 30);
      }
      // Light walls: additive glow, no depth writes so they shine through each other.
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE);
      gl.depthMask(false);
      gl.uniformMatrix4fv(colour.location("uModel"), false, G.placement(0, 0, 0));
      for (const [buffer, count] of [[scene.staticBuffer, scene.staticVertices], [scene.borderBuffer, scene.borderVertices]]) {
        if (!count) continue;
        gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
        bindColour(colour);
        gl.drawArrays(gl.TRIANGLES, 0, count);
      }
      const live = [];
      for (const rider of view.riders) {
        if (!rider.alive || rider.built >= rider.trail.length) continue;
        const from = G.cellCentre(rider.trail[rider.built]);
        const to = headOf(rider, progress);
        if (Math.hypot(to[0] - from[0], to[1] - from[1]) > 0.01) G.pushWall(live, from, to, G.rgb(G.slotColour(rider.slot)));
      }
      for (const rider of view.riders) {
        if (rider.expired > 0 && rider.tailPrev && rider.trail.length >= 2) {
          const tail = G.interpolate(rider.tailPrev, rider.trail[0], progress);
          const next = G.cellCentre(rider.trail[1]);
          if (Math.hypot(next[0] - tail[0], next[1] - tail[1]) > 0.01) G.pushWall(live, tail, next, G.rgb(G.slotColour(rider.slot)));
        }
      }
      // Food boxes: golden, bobbing, with a crossed pair of light panes.
      for (const key of view.boxes) {
        const [bx, by] = key.split(",").map(Number);
        const bob = 0.12 * Math.sin(now / 260 + bx * 1.7 + by);
        const centre = [bx + 0.5, by + 0.5];
        G.pushWall(live, [centre[0] - 0.14, centre[1]], [centre[0] + 0.14, centre[1]], [1, 0.82, 0.2], 0.42 + bob, 0.2);
        G.pushWall(live, [centre[0], centre[1] - 0.14], [centre[0], centre[1] + 0.14], [1, 0.95, 0.55], 0.3 + bob, 0.14);
      }
      const points = updateParticles(now);
      if (live.length) {
        gl.bindBuffer(gl.ARRAY_BUFFER, scene.dynamicBuffer);
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(live), gl.STREAM_DRAW);
        bindColour(colour);
        gl.drawArrays(gl.TRIANGLES, 0, live.length / G.FLOATS_PER_VERTEX);
      }
      if (points.length) {
        gl.uniform1f(colour.location("uRound"), 1);
        gl.uniform1f(colour.location("uPoint"), 70 * scene.ratio);
        gl.bindBuffer(gl.ARRAY_BUFFER, scene.dynamicBuffer);
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(points), gl.STREAM_DRAW);
        bindColour(colour);
        gl.drawArrays(gl.POINTS, 0, points.length / G.FLOATS_PER_VERTEX);
      }
      gl.depthMask(true);
      gl.disable(gl.BLEND);
    }

    function spawnExplosion(rider) {
      const [x, z] = G.cellCentre(rider.trail[rider.trail.length - 1]);
      const colour = G.rgb(G.slotColour(rider.slot));
      const born = performance.now();
      for (let index = 0; index < 70; index += 1) {
        const angle = Math.random() * Math.PI * 2, speed = 1.5 + Math.random() * 5;
        scene.particles.push({ x, y: 0.4, z, vx: Math.cos(angle) * speed, vy: 2 + Math.random() * 5, vz: Math.sin(angle) * speed, born, colour });
      }
    }

    function updateParticles(now) {
      const out = [];
      scene.particles = scene.particles.filter((particle) => now - particle.born < 1400);
      for (const particle of scene.particles) {
        const age = (now - particle.born) / 1000;
        const y = Math.max(0, particle.y + particle.vy * age - 4.9 * age * age);
        out.push(particle.x + particle.vx * age, y, particle.z + particle.vz * age, ...particle.colour, Math.max(0, 1 - age / 1.4));
      }
      return out;
    }

    function draw2d() {
      const context = scene.ctx2d;
      const canvas = context.canvas;
      const cell = Math.min(canvas.width, canvas.height) / view.size;
      const left = (canvas.width - cell * view.size) / 2, top = (canvas.height - cell * view.size) / 2;
      context.fillStyle = "#03060d";
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.strokeStyle = "rgba(159,239,255,0.7)";
      context.strokeRect(left, top, cell * view.size, cell * view.size);
      for (const rider of view.riders) {
        context.fillStyle = G.slotColour(rider.slot);
        context.globalAlpha = rider.alive ? 1 : 0.4;
        for (const [x, y] of rider.trail) context.fillRect(left + x * cell, top + y * cell, cell, cell);
      }
      context.globalAlpha = 1;
    }

    // LLNG-406: the stage takes the height the window has left below it; with a
    // fixed limit it was a flat strip in a large window.
    function fitStage() {
      if (document.body.classList.contains("minigame-fullscreen")) return; // fullscreen.js sizes it
      const stage = node("glowtrail-stage");
      const top = stage.getBoundingClientRect().top + window.scrollY;
      const spectrum = document.body.classList.contains("fx-spectrum-on") ? SPECTRUM_STRIP_PX : 0;
      const height = `${stageHeight(top, window.innerHeight, STAGE_BOTTOM_PX + spectrum)}px`;
      if (stage.style.height !== height) stage.style.height = height;
    }

    function resize() {
      const canvas = node("glowtrail-canvas");
      fitStage();
      const box = canvas.parentElement.getBoundingClientRect();
      const [width, height] = Controls.renderSize(box.width, box.height, window.devicePixelRatio);
      scene.ratio = width / Math.max(1, box.width);
      scene.accent = G.rgb(getComputedStyle(document.documentElement).getPropertyValue("--hud-accent").trim() || "#22e5ff");
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width;
        canvas.height = height;
      }
    }

    function frame(now) {
      scene.frame = 0;
      if (!ctx.isActive() || !shared.round || shared.round.status === "lobby") {
        window.LLNGFx?.setBusy(false);
        return;
      }
      const finished = shared.round.status === "finished";
      // The animated background rests while a round is drawn (LLNG-482).
      window.LLNGFx?.setBusy(!finished);
      // Measuring forces a layout, so not on every frame.
      if (now - scene.sizedAt > RESIZE_EVERY_MS) {
        resize();
        scene.sizedAt = now;
      }
      if (scene.gl) drawGl(now);
      else if (scene.ctx2d) draw2d();
      renderOverlay();
      if (!finished) scene.finishedAt = 0;
      else if (!scene.finishedAt) scene.finishedAt = now;
      // A finished heat becomes a still picture once the explosions and the camera are done.
      if (finished && !scene.particles.length && now - scene.finishedAt > SETTLE_MS) return;
      scene.frame = window.requestAnimationFrame(frame);
    }

    function ensureLoop() {
      if (scene.frame || !ctx.isActive()) return;
      if (shared.round && shared.round.status !== "lobby") scene.frame = window.requestAnimationFrame(frame);
      else idleFrame();
    }

    // Without a round, and in the lobby, the empty arena is there as a still image
    // (the loop used to run through the whole lobby time behind a hidden stage).
    function idleFrame() {
      setupCanvas();
      resize();
      if (scene.gl) drawGl(performance.now());
      else if (scene.ctx2d) draw2d();
      node("glowtrail-overlay").hidden = true;
    }

    // ---- rendering of the panel ----
    function renderOverlay() {
      const overlay = node("glowtrail-overlay");
      const round = shared.round;
      let text = Controls.overlayText(t, round, Math.max(0, scene.resumeEnd - performance.now()));
      if (text) {
        // pause and resume count take precedence
      } else if (round?.status === "countdown") {
        const left = Math.ceil(Math.max(0, scene.countdownEnd - performance.now()) / 1000);
        text = left > 0 ? String(left) : t("ui.glowtrail_go", "Go!");
        if (text !== scene.shownCount) sound(left > 0 ? "tick" : "go");
      } else if (round?.status === "finished") {
        text = round.stopped ? t(...Controls.TEXT.stoppedShort) : round.winner || t("ui.glowtrail_draw_short", "Draw");
      }
      scene.shownCount = round?.status === "countdown" ? text : "";
      if (overlay.textContent !== text) overlay.textContent = text;
      overlay.hidden = !text;
    }

    function renderPlayers() {
      const list = node("glowtrail-players");
      const round = shared.round;
      list.replaceChildren();
      for (const player of round?.players || []) {
        const item = document.createElement("li");
        item.className = "glowtrail-rider";
        item.classList.toggle("is-out", !player.alive && round.status !== "lobby");
        item.style.setProperty("--rider", G.slotColour(player.slot));
        const name = document.createElement("span");
        name.className = "glowtrail-rider-name";
        name.textContent = player.name + (player.bot ? ` · ${t("ui.glowtrail_bot", "bot")}` : "");
        const wins = document.createElement("span");
        wins.className = "glowtrail-rider-wins";
        wins.textContent = t("ui.glowtrail_wins", "{n} wins").replace("{n}", String(player.wins));
        item.append(name, wins);
        if (player.place && round.status !== "lobby") {
          const place = document.createElement("span");
          place.className = "glowtrail-rider-place";
          place.textContent = `#${player.place}`;
          item.append(place);
        }
        if (player.bot && canSteer() && ["lobby", "finished"].includes(round.status)) {
          const remove = document.createElement("button");
          remove.type = "button";
          remove.textContent = "✕";
          remove.title = t("ui.glowtrail_remove_bot", "Remove bot");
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
      show("glowtrail-create", !round || status === "finished" && !mine);
      show("glowtrail-join", ["lobby", "finished"].includes(status) && !mine && round.players.length < 8);
      show("glowtrail-leave", Boolean(mine) && ["lobby", "finished"].includes(status));
      show("glowtrail-add-bot", ["lobby", "finished"].includes(status) && canSteer() && round.players.length < 8);
      show("glowtrail-start", status === "lobby" && canSteer());
      show("glowtrail-rematch", status === "finished" && canSteer());
      show("glowtrail-record", status === "finished" && shared.canManage && !round.recorded && round.duel);
      node("glowtrail-camera").textContent = t(...CAMERA_TEXT[scene.camera]);
      node("glowtrail-pad").hidden = !riding();
      const steering = node("glowtrail-steering");
      steering.hidden = scene.camera === "chase";
      steering.textContent = steerByMap
        ? t("ui.glowtrail_steering_map", "Steering: map directions")
        : t("ui.glowtrail_steering_rider", "Steering: left/right");
      steering.setAttribute("aria-pressed", String(steerByMap));
      for (const button of document.querySelectorAll('[data-gt-move="up"], [data-gt-move="down"]')) button.hidden = !byMap();
      node("glowtrail-status").textContent = scene.message || statusLine(t, round, shared.clientId);
      node("glowtrail-stage").hidden = false; // the arena shows as soon as the game is opened
      const active = ["countdown", "running"].includes(status);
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
      try {
        const result = await ctx.partyAction("glowtrail.state");
        const previous = shared.round;
        shared = { round: result.round, clientId: result.client_id, canManage: Boolean(result.can_manage) };
        roundSounds(previous, shared.round);
      } catch (error) {
        scene.message = ctx.partyErrorText(error);
        render();
        return;
      }
      const round = shared.round;
      const sizeChanged = round && round.size !== view.size;
      const racing = Boolean(round) && round.status !== "lobby";
      view.riders = racing ? ridersFrom(round) : [];
      view.tick = round?.tick || 0;
      view.size = round?.size || view.size;
      view.tickMs = round?.tick_ms || view.tickMs;
      view.tickAt = performance.now();
      view.heat = round?.heat || 0;
      view.boxes = new Set(racing ? (round.boxes || []).map(([x, y]) => `${x},${y}`) : []);
      if (round?.status === "countdown") scene.countdownEnd = performance.now() + (round.countdown_ms || 0);
      scene.resumeEnd = performance.now() + (round?.resume_ms || 0);
      if (racing || ctx.isActive()) {
        setupCanvas();
        resetGeometry();
      }
      if (racing) {
        if (sizeChanged) scene.yaw = 0;
        const mine = view.riders.find((rider) => rider.clientId === shared.clientId);
        if (mine) scene.yaw = G.yawOf(mine.dir);
      }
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

    async function action(name, extra = {}) {
      try {
        await ctx.partyAction(`glowtrail.${name}`, { ...(shared.round ? { round: shared.round.id } : {}), ...extra });
        scene.message = "";
      } catch (error) {
        scene.message = ctx.partyErrorText(error);
      }
      await load();
    }

    function steer(name, extra = {}) {
      if (!riding() || frozen()) return;
      sound(name === "boost" ? "boost" : "move");
      ctx.partyAction(`glowtrail.${name}`, { round: shared.round.id, ...extra }).catch(() => {});
    }

    function onTick(data) {
      if (!shared.round || data.round !== shared.round.id) return;
      if (data.heat !== view.heat || !applyTick(view, data)) {
        load().catch(() => {});
        return;
      }
      view.tickAt = performance.now();
      if (shared.round.status === "countdown") {
        shared.round.status = "running";
        render();
      }
      for (const rider of view.riders) {
        const player = shared.round.players.find((item) => item.slot === rider.slot);
        if (player && player.alive && !rider.alive) {
          player.alive = false;
          spawnExplosion(rider);
          sound("crash");
          render();
        }
      }
      buildStatic();
      ensureLoop();
    }

    function applyText() {
      for (const [id, key, fallback] of STATIC_TEXT) if (node(id)) node(id).textContent = t(key, fallback);
      controls?.applyText();
      node("glowtrail-canvas").setAttribute("aria-label", t("ui.glowtrail_canvas", "Arena"));
      node("glowtrail-follow").textContent = t("ui.glowtrail_follow", "Follow next");
      for (const button of document.querySelectorAll("[data-gt-move]")) {
        const [key, fallback] = {
          left: ["ui.glowtrail_turn_left", "Turn left"], boost: ["ui.glowtrail_boost", "Boost"], right: ["ui.glowtrail_turn_right", "Turn right"],
          up: ["ui.glowtrail_turn_up", "Go up"], down: ["ui.glowtrail_turn_down", "Go down"],
        }[button.dataset.gtMove];
        button.title = t(key, fallback);
        button.setAttribute("aria-label", button.title);
      }
      render();
    }

    function bind() {
      ctx.registerPlaying?.(riding); // the controller drives the game only while a round runs (LLNG-522)
      controls = Controls.create({
        prefix: "glowtrail", onGiveUp: () => action("giveup"), t, isActive: ctx.isActive,
        onPause: (paused) => action("pause", { paused }), onStop: () => action("stop"), onReset: () => action("reset"),
      });
      ctx.onPartyEvent("glowtrail.round", () => load().catch(() => {}));
      ctx.onPartyEvent("glowtrail.tick", onTick);
      for (const type of ["party.resync", "games.resync"]) ctx.onPartyEvent(type, () => load().catch(() => {}));
      for (const name of ["create", "join", "leave", "start", "rematch", "record"]) {
        node(`glowtrail-${name}`).addEventListener("click", () => action(name));
      }
      node("glowtrail-add-bot").addEventListener("click", () => action("add_bot"));
      node("glowtrail-camera").addEventListener("click", () => {
        scene.camera = CAMERAS[(CAMERAS.indexOf(scene.camera) + 1) % CAMERAS.length];
        render();
        ensureLoop();
      });
      node("glowtrail-follow").addEventListener("click", () => { scene.follow += 1; ensureLoop(); });
      node("glowtrail-steering").addEventListener("click", () => {
        steerByMap = !steerByMap;
        window.localStorage?.setItem(STEERING_KEY, steerByMap ? "map" : "rider");
        render();
      });
      for (const button of document.querySelectorAll("[data-gt-move]")) {
        button.addEventListener("pointerdown", (event) => {
          event.preventDefault();
          const move = button.dataset.gtMove;
          if (move === "boost") steer("boost");
          else steer("turn", byMap() ? { heading: PAD_HEADINGS[move] } : { turn: move });
        });
      }
      document.addEventListener("keydown", (event) => {
        if (!ctx.isActive() || !shared.round || event.ctrlKey || event.altKey || event.metaKey || event.repeat) return;
        if (event.target.closest?.("input, textarea, select")) return;
        const key = event.key.toLowerCase();
        const heading = byMap() ? G.headingFor(key) : -1;
        const turn = byMap() ? "" : G.turnFor(key);
        if (heading >= 0) steer("turn", { heading });
        else if (turn) steer("turn", { turn });
        // A controller pushed up (a synthetic key) is no boost: it has a button for that.
        else if (key === " " || (!byMap() && event.isTrusted !== false && (key === "arrowup" || key === "w"))) steer("boost");
        else if (key === "v") node("glowtrail-camera").click();
        else if (key === "f") node("glowtrail-follow").click();
        else return;
        event.preventDefault();
      });
      window.addEventListener("resize", () => { scene.sizedAt = 0; ensureLoop(); });
    }

    return { applyText, load: () => load().then(ensureLoop), bind };
  }

  const api = { create, applyTick, ridersFrom, statusLine, stageHeight };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.GlowtrailUI = api;
})();
