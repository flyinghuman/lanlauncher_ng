// Arcfall (LLNG-390): the window part. The server owns the ridge, the turns
// and the flight of every charge; a shot arrives as a finished path that this
// file plays back, before it blows the crater into the shown ridge. The
// player whose turn it is sets angle and power with keys, sliders or the
// buttons and fires.
(() => {
  const NODE = typeof module !== "undefined" && module.exports;
  const Controls = NODE ? require("./controls.js") : window.MinigameControls;
  const playSound = (name) => { if (!NODE) window.MinigameSound?.play(name); };
  const COLOURS = ["#22e5ff", "#ff3df2", "#ffb020", "#7dff5a", "#a07bff", "#ff5a5a"];
  const MAX_PLAYERS = 6;
  const PIVOT = 12;
  const BARREL = 22;
  const STATIC_TEXT = [
    ["arcfall-rules", "ui.arcfall_rules", "Artillery on a neon ridge for two to six turrets. Take turns: set angle and power, mind the wind and fire. Craters change the ground, turrets fall into them. The last turret standing wins."],
    ["arcfall-create", "ui.arcfall_create", "Open a duel"], ["arcfall-join", "ui.arcfall_join", "Join"],
    ["arcfall-leave", "ui.arcfall_leave", "Leave"], ["arcfall-add-bot", "ui.arcfall_add_bot", "Add bot"],
    ["arcfall-start", "ui.arcfall_start", "Start"], ["arcfall-rematch", "ui.arcfall_rematch", "Rematch"],
    ["arcfall-record", "ui.arcfall_record", "Enter into tournament"], ["arcfall-players-label", "ui.arcfall_players", "Turrets"],
    ["arcfall-angle-label", "ui.arcfall_angle", "Angle"], ["arcfall-power-label", "ui.arcfall_power", "Power"],
    ["arcfall-fire", "ui.arcfall_fire", "Fire"],
    ["arcfall-keys", "ui.arcfall_keys", "Drag the knob of the protractor at your turret: its direction is the angle, its distance the power (the mouse wheel changes the power). Or left/right turn the barrel, up/down change the power (with Shift in steps of 5). Space, Enter or a double-click on the protractor fires."],
  ];

  const fill = (text, params) => Object.entries(params || {}).reduce((out, [key, value]) => out.split(`{${key}}`).join(String(value)), text);
  const clamp = (value, low, high) => Math.min(high, Math.max(low, value));

  // Angle 0 points right, 90 up, 180 left; the left key turns the barrel left.
  function aimStep(aim, key, big) {
    const step = big ? 5 : 1;
    const next = { ...aim };
    if (key === "arrowleft" || key === "a") next.angle = clamp(aim.angle + step, 0, 180);
    else if (key === "arrowright" || key === "d") next.angle = clamp(aim.angle - step, 0, 180);
    else if (key === "arrowup" || key === "w") next.power = clamp(aim.power + step, 5, 100);
    else if (key === "arrowdown" || key === "s") next.power = clamp(aim.power - step, 5, 100);
    else return null;
    return next;
  }

  // The same crater the server blows (arcfall.carve), so the shown ridge matches.
  function carve(terrain, column, x, y, radius) {
    const first = Math.max(0, Math.ceil((x - radius) / column));
    const last = Math.min(terrain.length - 1, Math.floor((x + radius) / column));
    for (let index = first; index <= last; index += 1) {
      const dx = index * column - x;
      const bottom = y - Math.sqrt(Math.max(0, radius * radius - dx * dx));
      if (terrain[index] > bottom) terrain[index] = Math.round(Math.max(24, bottom) * 10) / 10;
    }
    return terrain;
  }

  // Where the charge is after ms of flight (between the samples), and whether it landed.
  function pathAt(shot, ms) {
    const path = shot.path;
    const position = ms / shot.sample_ms;
    if (position >= path.length - 1) return { x: path[path.length - 1][0], y: path[path.length - 1][1], done: true, index: path.length - 1 };
    const index = Math.floor(position);
    const share = position - index;
    const [x1, y1] = path[index], [x2, y2] = path[index + 1];
    return { x: x1 + (x2 - x1) * share, y: y1 + (y2 - y1) * share, done: false, index };
  }

  // The protractor at the own turret (LLNG-393): the knob's direction from the
  // barrel pivot is the angle, its distance the power.
  const DIAL = { inner: 30, outer: 180 };
  function aimFromPoint(pivot, point) {
    const dx = point.x - pivot.x, dy = point.y - pivot.y;
    let angle = Math.round((Math.atan2(dy, dx) * 180) / Math.PI);
    if (angle < 0) angle = dx >= 0 ? 0 : 180; // below the horizon: lie flat on that side
    const share = (Math.hypot(dx, dy) - DIAL.inner) / (DIAL.outer - DIAL.inner);
    return { angle: clamp(angle, 0, 180), power: clamp(Math.round(5 + share * 95), 5, 100) };
  }

  function knobFor(pivot, aim) {
    const distance = DIAL.inner + ((aim.power - 5) / 95) * (DIAL.outer - DIAL.inner);
    const radians = (aim.angle * Math.PI) / 180;
    return { x: pivot.x + Math.cos(radians) * distance, y: pivot.y + Math.sin(radians) * distance };
  }

  // Background streaks that drift with the wind: few and faint, more and faster in a storm.
  function moveWindDots(dots, wind, windMax, dt, width, height, rng = Math.random) {
    while (dots.length < 60) dots.push({ x: rng() * width, y: 120 + rng() * (height - 160), length: 10 + rng() * 26, phase: rng() * 6.28 });
    const strength = Math.abs(wind) / (windMax || 1);
    for (const dot of dots) {
      dot.x += (wind * 1.6 + Math.sign(wind || 1) * 6) * dt * (0.6 + dot.length / 40);
      dot.phase += dt * 1.4;
      if (dot.x > width + 40) dot.x -= width + 80;
      if (dot.x < -40) dot.x += width + 80;
    }
    return 0.08 + 0.2 * strength;
  }

  function windText(t, wind) {
    if (!wind) return t("ui.arcfall_wind_calm", "No wind");
    return fill(t("ui.arcfall_wind", "Wind {arrow} {n}"), { arrow: wind > 0 ? "→" : "←", n: Math.abs(wind) });
  }

  function statusLine(t, round, clientId, aim) {
    if (!round) return t("ui.arcfall_none", "No duel open. Open one and invite the others.");
    if (round.status === "lobby") {
      return fill(t("ui.arcfall_lobby", "Waiting for players: {names}."), { names: round.players.map((player) => player.name).join(", ") });
    }
    const flow = Controls.flowText(t, round, 0);
    if (round.status === "finished") {
      if (round.stopped) return flow;
      return round.winner ? fill(t("ui.arcfall_winner_line", "Only {name} is still standing."), { name: round.winner })
        : t("ui.arcfall_draw", "Nobody is left standing.");
    }
    if (flow) return flow;
    const active = round.players.find((player) => player.slot === round.turn_slot);
    const mine = round.players.find((player) => player.client_id === clientId);
    const wind = windText(t, round.wind);
    if (round.phase === "flight") return fill(t("ui.arcfall_flying", "{name} fired. {wind}"), { name: active?.name || "", wind });
    if (mine && active === mine && !mine.auto) {
      return fill(t("ui.arcfall_your_turn", "Your turn: angle {angle}°, power {power}. {wind}"), {
        angle: aim?.angle ?? mine.angle, power: aim?.power ?? mine.power, wind,
      });
    }
    return fill(t("ui.arcfall_aiming", "{name} aims. {wind}"), { name: active?.name || "", wind });
  }

  function create(ctx) {
    const t = ctx.t;
    const sound = (name) => { if (ctx.isActive()) playSound(name); };
    const node = (id) => document.getElementById(id);
    let shared = { round: null, clientId: "", canManage: false };
    let controls = null;
    // terrain/turrets are what the window shows: during a flight they stay as before the shot.
    const view = { terrain: null, terrainVersion: 0, hp: {}, ys: {}, shot: null, shotAt: 0, heldMs: 0, flightPaused: false, trace: null, effects: [], lastShot: "" };
    const scene = { ctx2d: null, layers: null, overlayText: null, frame: 0, message: "", turnSeen: 0, tickSecond: 0, loadedAt: 0, aim: null, aimTimer: 0, turnShown: 0, windDots: [], windAt: 0, dragging: false, pointer: null };

    const me = () => shared.round?.players.find((player) => player.client_id === shared.clientId) || null;
    const canSteer = () => Boolean(shared.round) && (shared.round.creator_id === shared.clientId || shared.canManage);
    const myTurn = () => {
      const round = shared.round, mine = me();
      return Boolean(round && mine && round.status === "running" && round.phase === "aim" && !round.paused
        && round.turn_slot === mine.slot && mine.alive);
    };

    // ---- aiming ----
    function setAim(next, send = true) {
      scene.aim = next;
      node("arcfall-angle").value = String(next.angle);
      node("arcfall-power").value = String(next.power);
      node("arcfall-angle-value").textContent = `${next.angle}°`;
      node("arcfall-power-value").textContent = String(next.power);
      const mine = me();
      if (mine) Object.assign(mine, next);
      node("arcfall-status").textContent = scene.message || statusLine(t, shared.round, shared.clientId, scene.aim);
      if (!send || scene.aimTimer) return;
      // At most ten aim updates a second for the others.
      scene.aimTimer = window.setTimeout(() => {
        scene.aimTimer = 0;
        if (myTurn()) ctx.partyAction("arcfall.aim", { round: shared.round.id, ...scene.aim }).catch(() => {});
      }, 100);
    }

    async function fire() {
      if (!myTurn() || !scene.aim) return;
      try {
        await ctx.partyAction("arcfall.fire", { round: shared.round.id, ...scene.aim });
        scene.message = "";
      } catch (error) {
        scene.message = ctx.partyErrorText(error);
        render();
      }
    }

    // ---- drawing ----
    function resize() {
      const canvas = node("arcfall-canvas");
      const box = canvas.parentElement.getBoundingClientRect();
      const ratio = Math.min(2, window.devicePixelRatio || 1);
      const width = Math.max(320, Math.min(1600, Math.round(box.width * ratio)));
      const height = Math.round(width * 7 / 12);
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width;
        canvas.height = height;
      }
    }

    function shotMs(now) {
      if (!view.shot) return 0;
      return view.flightPaused ? view.heldMs : view.heldMs + (now - view.shotAt);
    }

    function finishShot() {
      const shot = view.shot;
      view.shot = null;
      if (!shot) return;
      if (shot.crater) {
        const [x, y, radius] = shot.crater;
        carve(view.terrain, shared.round.column, x, y, radius);
        view.terrainVersion += 1;
        view.effects.push({ x, y, radius, at: performance.now() });
        sound("explode");
      }
      for (const [slot, y] of shot.falls) view.ys[slot] = y;
      for (const [slot, hp] of Object.entries(shot.hp)) view.hp[slot] = hp;
      const mine = me();
      if (mine && shot.damage.some(([slot]) => slot === mine.slot)) sound("hit");
      if (mine && shot.slot === mine.slot) view.trace = shot.path;
    }

    // Sky grid and ridge as offscreen layers, redrawn only when the ground or the size changes.
    function staticLayers(canvas, round, terrain, scale) {
      const cache = scene.layers;
      const key = `${canvas.width}x${canvas.height}`;
      if (cache && cache.key === key && cache.terrain === terrain && cache.version === view.terrainVersion) return cache;
      const make = () => {
        const layer = document.createElement("canvas");
        layer.width = canvas.width;
        layer.height = canvas.height;
        return layer;
      };
      const sky = cache?.key === key ? cache.sky : make();
      const ridge = cache?.key === key ? cache.ridge : make();
      const [worldW, worldH] = round.world;
      const sx = (x) => x * scale;
      const sy = (y) => canvas.height - y * scale;
      if (cache?.key !== key) {
        const g = sky.getContext("2d");
        g.fillStyle = "#03060d";
        g.fillRect(0, 0, sky.width, sky.height);
        g.strokeStyle = "rgba(34, 229, 255, 0.07)";
        g.lineWidth = 1;
        g.beginPath();
        for (let x = 0; x <= worldW; x += 100) { g.moveTo(sx(x), 0); g.lineTo(sx(x), sky.height); }
        for (let y = 0; y <= worldH; y += 100) { g.moveTo(0, sy(y)); g.lineTo(sky.width, sy(y)); }
        g.stroke();
      }
      const g = ridge.getContext("2d");
      g.clearRect(0, 0, ridge.width, ridge.height);
      const column = round.column;
      g.beginPath();
      g.moveTo(0, ridge.height);
      terrain.forEach((height, index) => g.lineTo(sx(index * column), sy(height)));
      g.lineTo(ridge.width, ridge.height);
      g.closePath();
      const fillGradient = g.createLinearGradient(0, sy(460), 0, ridge.height);
      fillGradient.addColorStop(0, "#1a0f3a");
      fillGradient.addColorStop(1, "#070414");
      g.fillStyle = fillGradient;
      g.fill();
      g.shadowColor = "#a07bff";
      g.shadowBlur = 14 * scale;
      g.strokeStyle = "#c59bff";
      g.lineWidth = Math.max(1.5, 2.5 * scale);
      g.beginPath();
      terrain.forEach((height, index) => (index ? g.lineTo : g.moveTo).call(g, sx(index * column), sy(height)));
      g.stroke();
      scene.layers = { key, terrain, version: view.terrainVersion, sky, ridge };
      return scene.layers;
    }

    function draw(now) {
      const g = scene.ctx2d;
      const canvas = g.canvas;
      const round = shared.round;
      const [worldW, worldH] = round.world;
      const scale = canvas.width / worldW;
      const sx = (x) => x * scale;
      const sy = (y) => canvas.height - y * scale;
      // Sky and ridge come from cached layers (LLNG-394): blurring the whole ridge every
      // frame was the most expensive part of a frame and made slower machines stutter.
      const terrain = view.terrain || round.terrain;
      const layers = staticLayers(canvas, round, terrain, scale);
      g.drawImage(layers.sky, 0, 0);
      // Wind streaks behind the ridge.
      const dt = scene.windAt ? Math.min(0.1, (now - scene.windAt) / 1000) : 0;
      scene.windAt = now;
      const alpha = moveWindDots(scene.windDots, round.paused ? 0 : round.wind, round.wind_max, round.paused ? 0 : dt, worldW, worldH);
      g.save();
      g.strokeStyle = `rgba(160, 230, 255, ${alpha.toFixed(3)})`;
      g.lineWidth = Math.max(1, 1.4 * scale);
      g.lineCap = "round";
      const direction = Math.sign(round.wind) || 1;
      g.beginPath();
      for (const dot of scene.windDots) {
        const y = dot.y + Math.sin(dot.phase) * 6;
        g.moveTo(sx(dot.x), sy(y));
        g.lineTo(sx(dot.x - direction * dot.length * (0.4 + Math.abs(round.wind) / round.wind_max)), sy(y));
      }
      g.stroke();
      g.restore();
      g.drawImage(layers.ridge, 0, 0);
      // The last own shot as a dotted trace.
      if (view.trace) {
        g.fillStyle = "rgba(233, 251, 255, 0.35)";
        const dot = Math.max(1, 1.5 * scale);
        g.beginPath();
        for (const [x, y] of view.trace) { g.moveTo(sx(x) + dot, sy(y)); g.arc(sx(x), sy(y), dot, 0, Math.PI * 2); }
        g.fill();
      }
      // Turrets.
      for (const player of round.players) {
        const hp = view.hp[player.slot] ?? player.hp;
        if (hp <= 0 && !view.shot) continue;
        const colour = COLOURS[(player.slot - 1) % COLOURS.length];
        const x = player.x, y = view.ys[player.slot] ?? player.y;
        const angle = (player.angle * Math.PI) / 180;
        g.save();
        g.shadowColor = colour;
        g.shadowBlur = 12 * scale;
        g.strokeStyle = colour;
        g.lineWidth = Math.max(2, 4 * scale);
        g.beginPath();
        g.moveTo(sx(x), sy(y + PIVOT));
        g.lineTo(sx(x + Math.cos(angle) * BARREL), sy(y + PIVOT + Math.sin(angle) * BARREL));
        g.stroke();
        g.fillStyle = colour;
        g.beginPath();
        g.arc(sx(x), sy(y), 14 * scale, Math.PI, 0);
        g.fill();
        g.restore();
        if (round.status === "running" && player.slot === round.turn_slot) {
          g.strokeStyle = "#e9fbff";
          g.lineWidth = 1.5;
          g.beginPath();
          g.moveTo(sx(x), sy(y + 52));
          g.lineTo(sx(x - 6), sy(y + 62));
          g.lineTo(sx(x + 6), sy(y + 62));
          g.closePath();
          g.stroke();
        }
        // Name and health above.
        g.font = `${Math.max(10, Math.round(13 * scale))}px sans-serif`;
        g.textAlign = "center";
        g.fillStyle = "#e9fbff";
        g.fillText(player.name, sx(x), sy(y + 40));
        g.fillStyle = "rgba(255, 255, 255, 0.15)";
        g.fillRect(sx(x - 20), sy(y + 30), 40 * scale, 4 * scale);
        g.fillStyle = hp > 50 ? "#7dff5a" : hp > 25 ? "#ffb020" : "#ff5a5a";
        g.fillRect(sx(x - 20), sy(y + 30), (40 * scale * Math.max(0, hp)) / 100, 4 * scale);
      }
      if (myTurn() && !me().auto && scene.aim) drawDial(g, scale, sx, sy, now);
      // The charge in flight.
      if (view.shot) {
        const position = pathAt(view.shot, shotMs(now));
        const start = Math.max(0, position.index - 12);
        g.strokeStyle = "rgba(255, 240, 160, 0.5)";
        g.lineWidth = Math.max(1, 2 * scale);
        g.beginPath();
        for (let index = start; index <= position.index; index += 1) {
          const [x, y] = view.shot.path[index];
          (index === start ? g.moveTo : g.lineTo).call(g, sx(x), sy(y));
        }
        g.lineTo(sx(position.x), sy(position.y));
        g.stroke();
        g.save();
        g.shadowColor = "#fff0a0";
        g.shadowBlur = 16 * scale;
        g.fillStyle = "#fffbe0";
        g.beginPath();
        g.arc(sx(position.x), sy(position.y), Math.max(2.5, 5 * scale), 0, Math.PI * 2);
        g.fill();
        g.restore();
        if (position.done) finishShot();
      }
      // Explosions fade out over 0.7 s.
      view.effects = view.effects.filter((effect) => now - effect.at < 700);
      for (const effect of view.effects) {
        const share = (now - effect.at) / 700;
        g.save();
        g.globalAlpha = 1 - share;
        g.shadowColor = "#ffb020";
        g.shadowBlur = 30 * scale;
        g.strokeStyle = "#ffdd77";
        g.lineWidth = Math.max(2, 5 * scale * (1 - share));
        g.beginPath();
        g.arc(sx(effect.x), sy(effect.y), effect.radius * scale * (0.4 + share * 0.8), 0, Math.PI * 2);
        g.stroke();
        g.restore();
      }
      drawHud(g, now, scale);
    }

    function pivotOf(player) {
      return { x: player.x, y: (view.ys[player.slot] ?? player.y) + PIVOT };
    }

    // Protractor HUD around the own turret: degree marks, power rings and the knob.
    function drawDial(g, scale, sx, sy, now) {
      const pivot = pivotOf(me());
      const cx = sx(pivot.x), cy = sy(pivot.y);
      const knob = knobFor(pivot, scene.aim);
      g.save();
      g.lineWidth = Math.max(1, 1.2 * scale);
      g.strokeStyle = "rgba(34, 229, 255, 0.55)";
      g.fillStyle = "rgba(34, 229, 255, 0.06)";
      g.beginPath();
      g.arc(cx, cy, DIAL.outer * scale, Math.PI, 0);
      g.closePath();
      g.fill();
      g.stroke();
      for (const power of [25, 50, 75]) {
        g.strokeStyle = "rgba(34, 229, 255, 0.18)";
        g.beginPath();
        g.arc(cx, cy, (DIAL.inner + ((power - 5) / 95) * (DIAL.outer - DIAL.inner)) * scale, Math.PI, 0);
        g.stroke();
      }
      g.font = `${Math.max(9, Math.round(10 * scale))}px sans-serif`;
      g.fillStyle = "rgba(233, 251, 255, 0.7)";
      g.textAlign = "center";
      g.textBaseline = "middle";
      for (let degree = 0; degree <= 180; degree += 15) {
        const radians = (degree * Math.PI) / 180;
        const long = degree % 45 === 0;
        const r1 = DIAL.outer * scale, r2 = (DIAL.outer - (long ? 12 : 6)) * scale;
        g.strokeStyle = "rgba(34, 229, 255, 0.8)";
        g.beginPath();
        g.moveTo(cx + Math.cos(radians) * r1, cy - Math.sin(radians) * r1);
        g.lineTo(cx + Math.cos(radians) * r2, cy - Math.sin(radians) * r2);
        g.stroke();
        if (long) g.fillText(`${degree}°`, cx + Math.cos(radians) * (r1 + 12 * scale), cy - Math.sin(radians) * (r1 + 12 * scale));
      }
      // The needle with the power arc behind it.
      const radians = (scene.aim.angle * Math.PI) / 180;
      const pulse = 0.75 + 0.25 * Math.sin(now / 180);
      g.strokeStyle = `rgba(255, 210, 90, ${0.5 * pulse})`;
      g.lineWidth = Math.max(3, 5 * scale);
      g.beginPath();
      g.arc(cx, cy, Math.hypot(knob.x - pivot.x, knob.y - pivot.y) * scale, -radians - 0.12, -radians + 0.12);
      g.stroke();
      g.strokeStyle = "#ffd25a";
      g.lineWidth = Math.max(1.5, 2 * scale);
      g.setLineDash([4 * scale, 4 * scale]);
      g.beginPath();
      g.moveTo(cx, cy);
      g.lineTo(sx(knob.x), sy(knob.y));
      g.stroke();
      g.setLineDash([]);
      g.shadowColor = "#ffd25a";
      g.shadowBlur = 12 * scale;
      g.fillStyle = scene.dragging ? "#fff3c4" : "#ffd25a";
      g.beginPath();
      g.arc(sx(knob.x), sy(knob.y), (scene.dragging ? 9 : 7) * scale, 0, Math.PI * 2);
      g.fill();
      g.shadowBlur = 0;
      g.fillStyle = "#fff3c4";
      g.font = `600 ${Math.max(10, Math.round(12 * scale))}px sans-serif`;
      g.fillText(`${scene.aim.angle}° · ${scene.aim.power}`, sx(knob.x), sy(knob.y) - 16 * scale);
      g.restore();
    }

    // Pointer on the canvas in world units.
    function worldPoint(event) {
      const canvas = node("arcfall-canvas");
      const box = canvas.getBoundingClientRect();
      const [worldW, worldH] = shared.round.world;
      const x = ((event.clientX - box.left) / box.width) * worldW;
      const y = worldH - ((event.clientY - box.top) / box.height) * worldH;
      return { x, y };
    }

    function bindDial() {
      const canvas = node("arcfall-canvas");
      const aimAt = (event) => {
        const next = aimFromPoint(pivotOf(me()), worldPoint(event));
        if (next.angle !== scene.aim.angle || next.power !== scene.aim.power) setAim(next);
      };
      canvas.addEventListener("pointerdown", (event) => {
        if (!myTurn() || me().auto || !scene.aim) return;
        const pivot = pivotOf(me());
        const point = worldPoint(event);
        if (Math.hypot(point.x - pivot.x, point.y - pivot.y) > DIAL.outer + 40) return;
        event.preventDefault();
        scene.dragging = true;
        canvas.setPointerCapture?.(event.pointerId);
        aimAt(event);
      });
      canvas.addEventListener("pointermove", (event) => {
        if (scene.dragging && myTurn()) aimAt(event);
      });
      for (const type of ["pointerup", "pointercancel"]) canvas.addEventListener(type, () => { scene.dragging = false; });
      canvas.addEventListener("dblclick", (event) => {
        if (!myTurn() || !scene.aim) return;
        const pivot = pivotOf(me());
        const point = worldPoint(event);
        if (Math.hypot(point.x - pivot.x, point.y - pivot.y) <= DIAL.outer + 40) fire();
      });
      canvas.addEventListener("wheel", (event) => {
        if (!myTurn() || !scene.aim) return;
        event.preventDefault();
        setAim({ ...scene.aim, power: clamp(scene.aim.power + (event.deltaY < 0 ? 1 : -1) * (event.shiftKey ? 5 : 1), 5, 100) });
      }, { passive: false });
    }

    function drawHud(g, now, scale) {
      const round = shared.round;
      const canvas = g.canvas;
      const font = Math.max(12, Math.round(18 * scale));
      g.font = `600 ${font}px sans-serif`;
      g.textAlign = "center";
      g.fillStyle = "#e9fbff";
      g.fillText(windText(t, round.wind), canvas.width / 2, font * 1.6);
      // Wind arrow: length follows strength.
      const share = round.wind / round.wind_max;
      const middle = canvas.width / 2, y = font * 2.3, length = canvas.width * 0.12 * share;
      g.strokeStyle = "#22e5ff";
      g.lineWidth = Math.max(2, 3 * scale);
      g.beginPath();
      g.moveTo(middle, y);
      g.lineTo(middle + length, y);
      if (length) {
        const tip = Math.sign(length) * 8 * scale;
        g.lineTo(middle + length - tip, y - 6 * scale);
        g.moveTo(middle + length, y);
        g.lineTo(middle + length - tip, y + 6 * scale);
      }
      g.stroke();
      // Turn time.
      if (round.status === "running" && round.phase === "aim" && round.turn_ms) {
        const left = round.paused ? round.turn_left_ms : Math.max(0, round.turn_left_ms - (now - scene.loadedAt));
        const second = Math.ceil(left / 1000);
        if (myTurn() && second <= 5 && second > 0 && second !== scene.tickSecond) {
          scene.tickSecond = second;
          sound("tick");
        }
        g.fillStyle = "rgba(255, 255, 255, 0.12)";
        g.fillRect(0, 0, canvas.width, 4 * scale);
        g.fillStyle = left < 5000 ? "#ff5a5a" : "#22e5ff";
        g.fillRect(0, 0, (canvas.width * left) / round.turn_ms, 4 * scale);
      }
    }

    function renderOverlay() {
      const round = shared.round;
      const overlay = node("arcfall-overlay");
      let text = Controls.overlayText(t, round, 0);
      if (!text && round.status === "finished") {
        text = round.stopped ? t(...Controls.TEXT.stoppedShort)
          : round.winner ? fill(t("ui.arcfall_winner", "{name} wins"), { name: round.winner }) : t("ui.arcfall_draw_short", "Draw");
      }
      if (!text && myTurn() && !me().auto && scene.turnSeen === round.turn_id && performance.now() - scene.turnShown < 1200) text = t("ui.arcfall_your_turn_short", "Your turn");
      if (scene.overlayText === text) return;
      scene.overlayText = text;
      overlay.hidden = !text;
      overlay.textContent = text;
    }

    function frame(now) {
      scene.frame = 0;
      if (!ctx.isActive() || !shared.round || shared.round.status === "lobby") return;
      resize();
      draw(now);
      renderOverlay();
      scene.frame = window.requestAnimationFrame(frame);
    }

    function ensureLoop() {
      if (!scene.frame && ctx.isActive() && shared.round && shared.round.status !== "lobby") {
        scene.ctx2d = scene.ctx2d || node("arcfall-canvas").getContext("2d");
        scene.frame = window.requestAnimationFrame(frame);
      }
    }

    // ---- panel ----
    function renderPlayers() {
      const list = node("arcfall-players");
      const round = shared.round;
      list.replaceChildren();
      for (const player of round?.players || []) {
        const item = document.createElement("li");
        item.className = "arcfall-player";
        item.style.setProperty("--turret", COLOURS[(player.slot - 1) % COLOURS.length]);
        const tags = [];
        if (player.bot) tags.push(t("ui.arcfall_bot", "bot"));
        if (player.auto) tags.push(t("ui.arcfall_auto", "bot aims"));
        if (player.client_id === shared.clientId) tags.push(t("ui.arcfall_you", "you"));
        const name = document.createElement("span");
        name.className = "arcfall-player-name";
        name.textContent = player.name + (tags.length ? ` · ${tags.join(" · ")}` : "");
        const hp = document.createElement("span");
        hp.className = "arcfall-player-hp";
        const shownHp = view.hp[player.slot] ?? player.hp;
        hp.textContent = round.status === "lobby" ? "" : shownHp > 0 ? `${shownHp} HP` : "✝";
        const wins = document.createElement("span");
        wins.className = "arcfall-player-wins";
        wins.textContent = fill(t("ui.arcfall_wins", "{n} wins"), { n: player.wins });
        item.append(name, hp, wins);
        if (player.bot && canSteer() && ["lobby", "finished"].includes(round.status)) {
          const remove = document.createElement("button");
          remove.type = "button";
          remove.textContent = "✕";
          remove.title = t("ui.arcfall_remove_bot", "Remove bot");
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
      show("arcfall-create", !round || status === "finished");
      show("arcfall-join", status === "lobby" && !mine && round.players.length < MAX_PLAYERS);
      show("arcfall-leave", Boolean(mine) && open);
      show("arcfall-add-bot", open && canSteer() && round.players.length < MAX_PLAYERS);
      show("arcfall-start", status === "lobby" && canSteer());
      show("arcfall-rematch", status === "finished" && canSteer());
      const humans = (round?.players || []).filter((player) => !player.bot);
      show("arcfall-record", status === "finished" && shared.canManage && !round.recorded && !round.stopped
        && round.players.length === 2 && humans.length === 2);
      show("arcfall-stage", Boolean(round) && status !== "lobby");
      const turn = myTurn();
      show("arcfall-aim", Boolean(mine) && status === "running");
      for (const id of ["arcfall-angle", "arcfall-power", "arcfall-fire"]) node(id).disabled = !turn;
      for (const button of document.querySelectorAll("[data-af-key]")) button.disabled = !turn;
      node("arcfall-status").textContent = scene.message || statusLine(t, round, shared.clientId, scene.aim);
      controls?.update({
        pause: status === "running" && (Boolean(mine) || canSteer()), paused: Boolean(round?.paused),
        stop: status === "running" && canSteer(), reset: ["running", "finished"].includes(status) && canSteer(),
      });
      renderPlayers();
      ctx.setBadge(status === "lobby" && !mine ? String(round.players.length) : (turn ? "!" : ""));
    }

    function roundSounds(previous, round) {
      const cue = Controls.flowCue(previous, round);
      if (cue) sound(cue);
      if (!previous || !round || previous.id !== round.id) return;
      if (previous.status === "running" && round.status === "finished" && !round.stopped) {
        const mine = round.players.find((player) => player.client_id === shared.clientId);
        if (mine) sound(mine.place === 1 ? "win" : "lose");
      }
    }

    async function load() {
      let result;
      try {
        result = await ctx.partyAction("arcfall.state");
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
      scene.loadedAt = performance.now();
      const round = shared.round;
      if (!view.shot) {
        view.terrain = round ? [...round.terrain] : null;
        view.hp = {};
        view.ys = {};
      }
      if (!round || previous?.id !== round.id || previous?.heat !== round.heat) {
        view.trace = null;
        view.shot = null;
        view.terrain = round ? [...round.terrain] : null;
      }
      roundSounds(previous, round);
      const mine = me();
      if (myTurn() && scene.turnSeen !== round.turn_id) {
        scene.turnSeen = round.turn_id;
        scene.turnShown = performance.now();
        scene.tickSecond = 0;
        setAim({ angle: mine.angle, power: mine.power }, false);
        sound("turn");
        node("arcfall-canvas").focus({ preventScroll: true });
      } else if (mine && !scene.aim) {
        scene.aim = { angle: mine.angle, power: mine.power };
      }
      render();
      ensureLoop();
    }

    async function action(name, extra = {}) {
      try {
        await ctx.partyAction(`arcfall.${name}`, { ...(shared.round ? { round: shared.round.id } : {}), ...extra });
        scene.message = "";
      } catch (error) {
        scene.message = ctx.partyErrorText(error);
      }
      await load();
    }

    function onShot(data) {
      const round = shared.round;
      if (!round || data.round !== round.id || data.heat !== round.heat) return;
      // The same shot can arrive twice while the way to a hosted game changes (ADR-0005).
      const key = `${data.round}:${data.heat}:${data.turn_id}`;
      if (view.lastShot === key) return;
      view.lastShot = key;
      if (view.shot) finishShot();
      view.shot = data;
      view.shotAt = performance.now();
      view.heldMs = 0;
      view.flightPaused = Boolean(round.paused);
      round.phase = "flight";
      const shooter = round.players.find((player) => player.slot === data.slot);
      if (shooter) Object.assign(shooter, { angle: data.angle, power: data.power });
      sound("launch");
      render();
      ensureLoop();
    }

    function onAim(data) {
      const round = shared.round;
      if (!round || data.round !== round.id) return;
      const player = round.players.find((item) => item.slot === data.slot);
      if (player && player.client_id !== shared.clientId) Object.assign(player, { angle: data.angle, power: data.power });
    }

    function onRound(data) {
      // Hold the flight time while paused so the playback continues where it was.
      const next = data?.round;
      if (view.shot && next && !view.flightPaused && next.paused) {
        view.heldMs += performance.now() - view.shotAt;
        view.flightPaused = true;
      } else if (view.shot && next && view.flightPaused && !next.paused) {
        view.shotAt = performance.now();
        view.flightPaused = false;
      }
      // The event has the whole round: no extra request (it used to cost a round trip per change).
      if (data && "round" in data && shared.clientId) {
        apply({ round: data.round, client_id: shared.clientId, can_manage: shared.canManage });
        return;
      }
      load().catch(() => {});
    }

    function applyText() {
      for (const [id, key, fallback] of STATIC_TEXT) if (node(id)) node(id).textContent = t(key, fallback);
      controls?.applyText();
      node("arcfall-canvas").setAttribute("aria-label", t("ui.arcfall_canvas", "Battlefield"));
      for (const button of document.querySelectorAll("[data-af-key]")) {
        const [key, fallback] = {
          arrowleft: ["ui.arcfall_turn_left", "Barrel left"], arrowright: ["ui.arcfall_turn_right", "Barrel right"],
          arrowup: ["ui.arcfall_more_power", "More power"], arrowdown: ["ui.arcfall_less_power", "Less power"],
        }[button.dataset.afKey];
        button.title = t(key, fallback);
        button.setAttribute("aria-label", button.title);
      }
      render();
    }

    function bind() {
      controls = Controls.create({
        prefix: "arcfall", t, isActive: ctx.isActive,
        onPause: (paused) => action("pause", { paused }), onStop: () => action("stop"), onReset: () => action("reset"),
      });
      ctx.onPartyEvent("arcfall.round", onRound);
      ctx.onPartyEvent("arcfall.shot", onShot);
      ctx.onPartyEvent("arcfall.aim", onAim);
      for (const type of ["party.resync", "games.resync"]) ctx.onPartyEvent(type, () => load().catch(() => {}));
      for (const name of ["create", "join", "leave", "start", "rematch", "record"]) {
        node(`arcfall-${name}`).addEventListener("click", () => action(name));
      }
      node("arcfall-add-bot").addEventListener("click", () => action("add_bot"));
      node("arcfall-fire").addEventListener("click", fire);
      node("arcfall-angle").addEventListener("input", (event) => {
        if (myTurn()) setAim({ ...scene.aim, angle: Number(event.target.value) });
      });
      node("arcfall-power").addEventListener("input", (event) => {
        if (myTurn()) setAim({ ...scene.aim, power: Number(event.target.value) });
      });
      for (const button of document.querySelectorAll("[data-af-key]")) {
        button.addEventListener("click", () => {
          const next = myTurn() && scene.aim && aimStep(scene.aim, button.dataset.afKey, false);
          if (next) setAim(next);
        });
      }
      document.addEventListener("keydown", (event) => {
        if (!ctx.isActive() || !shared.round || event.ctrlKey || event.altKey || event.metaKey) return;
        if (event.target.closest?.("input, textarea, select")) return;
        if (!myTurn() || !scene.aim) return;
        const key = event.key.toLowerCase();
        if (key === " " || key === "enter") {
          event.preventDefault();
          if (!event.repeat) fire();
          return;
        }
        const next = aimStep(scene.aim, key, event.shiftKey);
        if (!next) return;
        event.preventDefault();
        setAim(next);
      });
      window.addEventListener("resize", () => ensureLoop());
      bindDial();
    }

    return { applyText, load, bind };
  }

  const api = { create, aimStep, carve, pathAt, windText, statusLine, fill, aimFromPoint, knobFor, moveWindDots, DIAL, COLOURS };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.ArcfallUI = api;
})();
