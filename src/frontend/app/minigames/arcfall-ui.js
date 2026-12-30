// Arcfall (LLNG-390): the window part. The server owns the ridge, the turns
// and the flight of every charge; a shot arrives as a finished path that this
// file plays back, before it blows the crater into the shown ridge. The
// player whose turn it is sets angle and power with keys, sliders or the
// buttons and fires. Bonus crates hover over the ridge (LLNG-399): a charge
// that flies through one collects other charges, a shield or a repair.
(() => {
  const NODE = typeof module !== "undefined" && module.exports;
  const Controls = NODE ? require("./controls.js") : window.MinigameControls;
  const playSound = (name) => { if (!NODE) window.MinigameSound?.play(name); };
  const COLOURS = ["#22e5ff", "#ff3df2", "#ffb020", "#7dff5a", "#a07bff", "#ff5a5a"];
  const MAX_PLAYERS = 6;
  const PIVOT = 12;
  const BARREL = 22;
  // Charges in key order (1–4): key, name, what it does.
  const WEAPONS = [
    ["plasma", "ui.arcfall_weapon_plasma", "Plasma", "ui.arcfall_weapon_plasma_hint", "The standard charge, never runs out."],
    ["nova", "ui.arcfall_weapon_nova", "Nova", "ui.arcfall_weapon_nova_hint", "A wide, heavy blast."],
    ["splitter", "ui.arcfall_weapon_splitter", "Splitter", "ui.arcfall_weapon_splitter_hint", "Splits into three small charges at the top of its arc."],
    ["drill", "ui.arcfall_weapon_drill", "Drill", "ui.arcfall_weapon_drill_hint", "Little damage, but a deep hole: turrets fall into it."],
  ];
  const PICKUPS = {
    nova: ["ui.arcfall_weapon_nova", "Nova", "#ff8a3d"], splitter: ["ui.arcfall_weapon_splitter", "Splitter", "#ff3df2"],
    drill: ["ui.arcfall_weapon_drill", "Drill", "#ffd25a"], shield: ["ui.arcfall_pickup_shield", "Shield", "#5ab4ff"],
    repair: ["ui.arcfall_pickup_repair", "Repair", "#7dff5a"],
  };
  const STATIC_TEXT = [
    ["arcfall-rules", "ui.arcfall_rules", "Artillery on a neon ridge for two to six turrets. Take turns: set angle and power, mind the wind and fire. Craters change the ground, turrets fall into them. Shoot through the hovering crates to collect other charges, shields and repairs. The last turret standing wins."],
    ["arcfall-create", "ui.arcfall_create", "Open a duel"], ["arcfall-join", "ui.arcfall_join", "Join"],
    ["arcfall-leave", "ui.arcfall_leave", "Leave"], ["arcfall-wrap-label", "ui.arcfall_wrap", "Charges come back on the other side"], ["arcfall-add-bot", "ui.arcfall_add_bot", "Add bot"],
    ["arcfall-coop-label", "ui.arcfall_coop", "Co-op against the bots"], ["arcfall-start", "ui.arcfall_start", "Start"], ["arcfall-rematch", "ui.arcfall_rematch", "Rematch"],
    ["arcfall-record", "ui.arcfall_record", "Enter into tournament"], ["arcfall-players-label", "ui.arcfall_players", "Turrets"],
    ["arcfall-angle-label", "ui.arcfall_angle", "Angle"], ["arcfall-power-label", "ui.arcfall_power", "Power"],
    ["arcfall-fire", "ui.arcfall_fire", "Fire"], ["arcfall-weapons-label", "ui.arcfall_weapons", "Charge"],
    ["arcfall-keys", "ui.arcfall_keys", "Drag the knob of the protractor at your turret: its direction is the angle, its distance the power (the mouse wheel changes the power). Or left/right turn the barrel, up/down change the power (with Shift in steps of 5). Space, Enter or a double-click on the protractor fires. 1–4 choose the charge."],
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

  const WORLD_WIDTH = 1200;
  const leapt = (from, to) => Math.abs(to - from) > WORLD_WIDTH / 2;

  // The stage takes the whole width; in a low window the empty sky is cut off at the top, never
  // as far as the bonus crates (they hover up to 610 of the 700 high field).
  function stageHeight(width, room) {
    return Math.round(Math.min((width * 7) / 12, Math.max(width * 0.54, room)));
  }

  // Where the charge is after ms of flight (between the samples), and whether it landed.
  function pathAt(shot, ms) {
    const path = shot.path;
    // Never before the launch: a frame's time stamp can be a little older than the shot.
    const position = Math.max(0, ms) / shot.sample_ms;
    if (position >= path.length - 1) return { x: path[path.length - 1][0], y: path[path.length - 1][1], done: true, index: path.length - 1 };
    const index = Math.floor(position);
    const share = position - index;
    const [x1, y1] = path[index], [x2, y2] = path[index + 1];
    // A charge that came in on the other side went on over the edge, not back across the field.
    const step = leapt(x1, x2) ? x2 - x1 - Math.sign(x2 - x1) * WORLD_WIDTH : x2 - x1;
    const x = x1 + step * share;
    return { x: leapt(x1, x2) ? (x + WORLD_WIDTH) % WORLD_WIDTH : x, y: y1 + (y2 - y1) * share, done: false, index };
  }

  // A shot with a split charge: first the whole charge, then its parts side by side.
  function shotAt(shot, ms) {
    const main = pathAt(shot, ms);
    const parts = shot.parts || [];
    if (!main.done || !parts.length) return { main, parts: [], done: main.done };
    const start = (shot.path.length - 1) * shot.sample_ms;
    const flights = parts.map((part) => pathAt({ path: part.path, sample_ms: shot.sample_ms }, ms - start));
    return { main: null, parts: flights, done: flights.every((flight) => flight.done) };
  }

  // Which charge a number key chooses, if the player has it.
  function weaponForKey(key, ammo) {
    const entry = WEAPONS[Number(key) - 1];
    if (!entry || !/^[1-9]$/.test(key)) return "";
    return entry[0] === "plasma" || (ammo || {})[entry[0]] > 0 ? entry[0] : "";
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
      if (round.winner_team === "players") return t("ui.arcfall_coop_won", "The bots are beaten: you won together.");
      if (round.winner_team === "bots") return t("ui.arcfall_coop_lost", "The bots won. Try again together.");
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
    // Kids mode (LLNG-475): water balloons instead of charges, water tubs instead of turrets.
    const kids = () => Boolean(ctx.kids?.());
    const sound = (name) => { if (ctx.isActive()) playSound(name); };
    const node = (id) => document.getElementById(id);
    let shared = { round: null, clientId: "", canManage: false };
    let controls = null;
    // terrain/turrets are what the window shows: during a flight they stay as before the shot.
    const view = { terrain: null, terrainVersion: 0, hp: {}, ys: {}, shields: {}, crates: [], shot: null, shotAt: 0, heldMs: 0, flightPaused: false, trace: null, effects: [], lastShot: "" };
    const scene = { ctx2d: null, layers: null, overlayText: null, frame: 0, message: "", turnSeen: 0, tickSecond: 0, loadedAt: 0, aim: null, aimTimer: 0, turnShown: 0, windDots: [], windAt: 0, dragging: false, pointer: null };

    let preview = null; // an empty ridge while no duel is open
    const me = () => shared.round?.players.find((player) => player.client_id === shared.clientId) || null;
    // What the canvas shows: the duel, or the empty ridge.
    const stage = () => shared.round
      || (preview && { ...preview, players: [], crates: [], wind: 0, status: "", paused: false, crate_r: 20 });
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
    function fitStage() {
      if (document.body.classList.contains("minigame-fullscreen")) return; // fullscreen.js sizes it
      const stage = node("arcfall-stage");
      if (!stage.clientWidth) return;
      // The room for the aiming controls stays reserved, so the picture does not jump between turns.
      const aim = node("arcfall-aim");
      if (!aim.hidden) scene.aimHeight = aim.offsetHeight + 10;
      const top = stage.getBoundingClientRect().top + window.scrollY;
      const spectrum = document.body.classList.contains("fx-spectrum-on") ? 44 : 0;
      const height = `${stageHeight(stage.clientWidth, window.innerHeight - top - (scene.aimHeight || 90) - 16 - spectrum)}px`;
      if (stage.style.height !== height) stage.style.height = height;
    }

    function resize() {
      const canvas = node("arcfall-canvas");
      fitStage();
      const box = canvas.parentElement.getBoundingClientRect();
      const ratio = Math.min(2, window.devicePixelRatio || 1);
      const width = Math.max(320, Math.min(1920, Math.round(box.width * ratio)));
      const height = Math.round((width * box.height) / Math.max(1, box.width)) || Math.round((width * 7) / 12);
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width;
        canvas.height = height;
      }
    }

    function shotMs(now) {
      if (!view.shot) return 0;
      return view.flightPaused ? view.heldMs : view.heldMs + Math.max(0, now - view.shotAt);
    }

    // One landing (the charge itself or one of its parts): crater, flash, sound, once.
    function explode(flight) {
      if (flight.exploded) return;
      flight.exploded = true;
      if (!flight.crater) return;
      const [x, y, radius] = flight.crater;
      carve(view.terrain, shared.round.column, x, y, radius);
      view.terrainVersion += 1;
      view.effects.push({ x, y, radius, at: performance.now() });
      sound("explode");
    }

    // Crates the charge has reached by now leave the sky; the name of the find floats up.
    function collect(shot, ms) {
      for (const pickup of shot.pickups || []) {
        const [id, kind, at] = pickup;
        if (ms < at || pickup.done) continue;
        pickup.done = true;
        const crate = view.crates.find((item) => item[0] === id);
        view.crates = view.crates.filter((item) => item[0] !== id);
        if (!crate || !Number.isFinite(ms)) continue;
        const [key, fallback, colour] = PICKUPS[kind] || ["", kind, "#e9fbff"];
        view.effects.push({ x: crate[2], y: crate[3], radius: 26, at: performance.now(), colour, text: key ? t(key, fallback) : fallback });
        sound(kind === "shield" ? "shield" : "pickup");
      }
    }

    function finishShot() {
      const shot = view.shot;
      view.shot = null;
      if (!shot) return;
      collect(shot, Infinity);
      explode(shot);
      for (const part of shot.parts || []) explode(part);
      if (shot.crates) view.crates = shot.crates;
      for (const [slot, y] of shot.falls) view.ys[slot] = y;
      for (const [slot, hp] of Object.entries(shot.hp)) view.hp[slot] = hp;
      for (const [slot, shield] of Object.entries(shot.shields || {})) view.shields[slot] = shield;
      const mine = me();
      if (mine && shot.damage.some(([slot]) => slot === mine.slot)) sound("hit");
      if (mine && shot.slot === mine.slot) view.trace = [shot.path, ...(shot.parts || []).map((part) => part.path)].flat();
      renderPlayers();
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
      const round = stage();
      if (!round) return;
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
      drawCrates(g, now, scale, sx, sy, round.crate_r || 20);
      // Turrets (they have no place on the ridge before the start).
      for (const player of round.status === "lobby" ? [] : round.players) {
        const hp = view.hp[player.slot] ?? player.hp;
        if (hp <= 0 && !view.shot || !player.x) continue; // no x: joined for the next round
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
        if (kids()) {
          // A tub of water with a balloon resting on it.
          g.rect(sx(x - 14), sy(y + 11), 28 * scale, 11 * scale);
          g.fill();
          g.fillStyle = "#5ac8ff";
          g.beginPath();
          g.arc(sx(x), sy(y + 14), 7 * scale, 0, Math.PI * 2);
        } else {
          g.arc(sx(x), sy(y), 14 * scale, Math.PI, 0);
        }
        g.fill();
        g.restore();
        const shield = view.shields[player.slot] ?? player.shield ?? 0;
        if (shield > 0 && hp > 0) {
          g.save();
          g.strokeStyle = `rgba(90, 180, 255, ${Math.min(0.95, 0.35 + shield / 120)})`;
          g.shadowColor = "#5ab4ff";
          g.shadowBlur = 10 * scale;
          g.lineWidth = Math.max(1.5, 2.5 * scale);
          g.beginPath();
          g.arc(sx(x), sy(y), 26 * scale, Math.PI, 0);
          g.stroke();
          g.restore();
          g.fillStyle = "#5ab4ff";
          g.fillRect(sx(x - 20), sy(y + 35), (40 * scale * Math.min(90, shield)) / 90, 2.5 * scale);
        }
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
        const shot = view.shot;
        const ms = shotMs(now);
        const state = shotAt(shot, ms);
        collect(shot, ms);
        // A steep shot leaves the top of the picture: an arrow at the edge shows where it is.
        for (const flying of [state.main, ...state.parts]) {
          if (flying && !flying.done && flying.y > canvas.height / scale) drawAbove(g, scale, sx(flying.x));
        }
        const size = { nova: 7, splitter: 4.5, drill: 5.5 }[shot.weapon] || 5;
        if (state.main) drawCharge(g, scale, sx, sy, shot.path, state.main, size);
        else if (!shot.splitShown) {
          shot.splitShown = true;
          sound("special");
        }
        state.parts.forEach((position, index) => {
          const part = shot.parts[index];
          if (position.done) explode(part);
          else drawCharge(g, scale, sx, sy, part.path, position, 3.5);
        });
        if (state.done) finishShot();
      }
      // Explosions fade out over 0.7 s.
      view.effects = view.effects.filter((effect) => now - effect.at < 700);
      for (const effect of view.effects) {
        const share = (now - effect.at) / 700;
        g.save();
        g.globalAlpha = 1 - share;
        g.shadowColor = effect.colour || (kids() ? "#2f9bff" : "#ffb020");
        g.shadowBlur = 30 * scale;
        g.strokeStyle = effect.colour || (kids() ? "#8fd8ff" : "#ffdd77");
        if (effect.text) {
          g.font = `700 ${Math.max(11, Math.round(15 * scale))}px sans-serif`;
          g.textAlign = "center";
          g.fillStyle = effect.colour;
          g.fillText(effect.text, sx(effect.x), sy(effect.y + 30 + share * 30));
        }
        g.lineWidth = Math.max(2, 5 * scale * (1 - share));
        g.beginPath();
        g.arc(sx(effect.x), sy(effect.y), effect.radius * scale * (0.4 + share * 0.8), 0, Math.PI * 2);
        g.stroke();
        g.restore();
      }
      if (["running", "finished"].includes(round.status)) drawHud(g, now, scale);
    }

    function drawAbove(g, scale, x) {
      g.fillStyle = kids() ? "#8fd8ff" : "#fff0a0";
      g.beginPath();
      g.moveTo(x, 4 * scale);
      g.lineTo(x - 11 * scale, 24 * scale);
      g.lineTo(x + 11 * scale, 24 * scale);
      g.fill();
    }

    function drawCharge(g, scale, sx, sy, path, position, size) {
      const start = Math.max(0, position.index - 12);
      g.strokeStyle = kids() ? "rgba(120, 200, 255, 0.5)" : "rgba(255, 240, 160, 0.5)";
      g.lineWidth = Math.max(1, 2 * scale);
      g.beginPath();
      for (let index = start; index <= position.index; index += 1) {
        const [x, y] = path[index];
        (index === start || leapt(path[index - 1][0], x) ? g.moveTo : g.lineTo).call(g, sx(x), sy(y));
      }
      if (!leapt(path[position.index][0], position.x)) g.lineTo(sx(position.x), sy(position.y));
      g.stroke();
      g.save();
      g.shadowColor = kids() ? "#2f9bff" : "#fff0a0";
      g.shadowBlur = 16 * scale;
      g.fillStyle = kids() ? "#7fd0ff" : "#fffbe0";
      g.beginPath();
      g.arc(sx(position.x), sy(position.y), Math.max(2.5, size * scale), 0, Math.PI * 2);
      g.fill();
      g.restore();
    }

    // Bonus crates: a bobbing box in the colour of its content, with a small sign for it.
    function drawCrates(g, now, scale, sx, sy, radius) {
      for (const [id, kind, x, worldY] of view.crates) {
        const colour = (PICKUPS[kind] || [])[2] || "#e9fbff";
        const cx = sx(x), cy = sy(worldY + Math.sin(now / 600 + id) * 4);
        const half = radius * 0.8 * scale, unit = radius * scale;
        g.save();
        g.shadowColor = colour;
        g.shadowBlur = 10 * scale;
        g.strokeStyle = colour;
        g.fillStyle = "rgba(3, 6, 13, 0.8)";
        g.lineWidth = Math.max(1.5, 2 * scale);
        g.beginPath();
        g.rect(cx - half, cy - half, half * 2, half * 2);
        g.fill();
        g.stroke();
        g.shadowBlur = 0;
        g.fillStyle = colour;
        g.beginPath();
        if (kind === "nova") {
          g.arc(cx, cy, unit * 0.22, 0, Math.PI * 2);
          g.fill();
          g.beginPath();
          g.arc(cx, cy, unit * 0.48, 0, Math.PI * 2);
          g.stroke();
        } else if (kind === "splitter") {
          for (const dx of [-0.38, 0, 0.38]) { g.moveTo(cx + dx * unit + unit * 0.13, cy); g.arc(cx + dx * unit, cy + Math.abs(dx) * unit * 0.6 - unit * 0.1, unit * 0.13, 0, Math.PI * 2); }
          g.fill();
        } else if (kind === "drill") {
          g.moveTo(cx - unit * 0.4, cy - unit * 0.4);
          g.lineTo(cx + unit * 0.4, cy - unit * 0.4);
          g.lineTo(cx, cy + unit * 0.5);
          g.closePath();
          g.fill();
        } else if (kind === "shield") {
          g.arc(cx, cy + unit * 0.3, unit * 0.5, Math.PI, 0);
          g.stroke();
        } else {
          g.fillRect(cx - unit * 0.12, cy - unit * 0.45, unit * 0.24, unit * 0.9);
          g.fillRect(cx - unit * 0.45, cy - unit * 0.12, unit * 0.9, unit * 0.24);
        }
        g.restore();
      }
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
      // The picture stands on the lower edge; a low window shows less sky.
      const y = Math.min(worldH, ((box.bottom - event.clientY) / box.width) * worldW);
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
          : round.winner_team === "players" ? t("ui.arcfall_coop_won_short", "Team wins")
          : round.winner_team === "bots" ? t("ui.arcfall_coop_lost_short", "Bots win")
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
      // Asked for first: an error while drawing must not freeze the picture for good.
      scene.frame = window.requestAnimationFrame(frame);
      resize();
      draw(now);
      renderOverlay();
    }

    function ensureLoop() {
      if (scene.frame || !ctx.isActive()) return;
      scene.ctx2d = scene.ctx2d || node("arcfall-canvas").getContext("2d");
      if (shared.round && shared.round.status !== "lobby") {
        scene.frame = window.requestAnimationFrame(frame);
        return;
      }
      // Without a duel, and in the lobby, the ridge is there as a still image.
      resize();
      draw(performance.now());
      node("arcfall-overlay").hidden = true;
      scene.overlayText = "";
    }

    // ---- charges ----
    function chooseWeapon(weapon) {
      const mine = me();
      if (!weapon || !mine || !mine.alive || shared.round.status !== "running" || mine.weapon === weapon) return;
      mine.weapon = weapon;
      renderWeapons();
      sound("rotate");
      ctx.partyAction("arcfall.weapon", { round: shared.round.id, weapon }).catch((error) => {
        scene.message = ctx.partyErrorText(error);
        load().catch(() => {});
      });
    }

    function renderWeapons() {
      const bar = node("arcfall-weapon-list");
      const mine = me();
      const usable = Boolean(mine?.alive) && shared.round.status === "running";
      const key = usable ? `${mine.weapon}|${JSON.stringify(mine.ammo || {})}` : "";
      if (bar.dataset.shown === key && bar.childElementCount) return;
      bar.dataset.shown = key;
      bar.replaceChildren();
      WEAPONS.forEach(([weapon, nameKey, name, hintKey, hint], index) => {
        const count = weapon === "plasma" ? "∞" : String(mine?.ammo?.[weapon] || 0);
        const button = document.createElement("button");
        button.type = "button";
        button.className = "arcfall-weapon";
        button.dataset.weapon = weapon;
        button.textContent = `${index + 1} · ${t(nameKey, name)} ${count}`;
        button.title = t(hintKey, hint);
        button.disabled = !usable || count === "0";
        button.setAttribute("aria-pressed", String(usable && mine.weapon === weapon));
        button.addEventListener("click", () => chooseWeapon(weapon));
        bar.append(button);
      });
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
        const shield = view.shields[player.slot] ?? player.shield ?? 0;
        hp.textContent = round.status === "lobby" ? "" : shownHp <= 0 ? "✝"
          : `${shownHp} HP${shield > 0 ? ` · ${fill(t("ui.arcfall_shield", "shield {n}"), { n: shield })}` : ""}`;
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
      show("arcfall-create", !round || status === "finished" && !mine);
      show("arcfall-join", open && !mine && round.players.length < MAX_PLAYERS);
      show("arcfall-leave", Boolean(mine) && open);
      show("arcfall-add-bot", open && canSteer() && round.players.length < MAX_PLAYERS);
      show("arcfall-start", status === "lobby" && canSteer());
      // Co-op against the bots is chosen before the match (LLNG-517).
      show("arcfall-coop-box", open && canSteer() && Boolean(round));
      node("arcfall-coop").checked = Boolean(round?.coop);
      show("arcfall-wrap-box", open && Boolean(round) && (canSteer() || Boolean(round.wrap)));
      node("arcfall-wrap").checked = Boolean(round?.wrap);
      node("arcfall-wrap").disabled = !canSteer();
      show("arcfall-rematch", status === "finished" && canSteer());
      show("arcfall-record", status === "finished" && shared.canManage && !round.recorded && !round.stopped
        && round.duel);
      show("arcfall-rules", !["running"].includes(status)); // the room goes to the field
      show("arcfall-stage", true); // the ridge shows as soon as the game is opened
      renderWeapons();
      const turn = myTurn();
      show("arcfall-aim", Boolean(mine) && status === "running");
      for (const id of ["arcfall-angle", "arcfall-power", "arcfall-fire"]) node(id).disabled = !turn;
      for (const button of document.querySelectorAll("[data-af-key]")) button.disabled = !turn;
      node("arcfall-status").textContent = scene.message || statusLine(t, round, shared.clientId, scene.aim);
      controls?.update({
        pause: status === "running" && (Boolean(mine) || canSteer()), paused: Boolean(round?.paused),
        next: status === "finished",
        giveUp: status === "running" && Boolean(mine),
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
      if (result.preview) preview = result.preview;
      scene.loadedAt = performance.now();
      const round = shared.round;
      if (!view.shot) {
        view.terrain = round ? [...round.terrain] : null;
        view.hp = {};
        view.ys = {};
        view.shields = {};
        view.crates = round?.crates || [];
      }
      if (!round || previous?.id !== round.id || previous?.heat !== round.heat) {
        view.trace = null;
        view.shot = null;
        view.terrain = round ? [...round.terrain] : null;
        view.crates = round?.crates || [];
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
      sound(data.weapon === "nova" ? "laser" : "launch");
      render();
      ensureLoop();
    }

    function onAim(data) {
      const round = shared.round;
      if (!round || data.round !== round.id) return;
      const player = round.players.find((item) => item.slot === data.slot);
      if (player && player.client_id !== shared.clientId) Object.assign(player, { angle: data.angle, power: data.power });
    }

    function onWeapon(data) {
      const round = shared.round;
      if (!round || data.round !== round.id) return;
      const player = round.players.find((item) => item.slot === data.slot);
      if (!player) return;
      player.weapon = data.weapon;
      if (player.client_id === shared.clientId) renderWeapons();
    }

    function onRound(data) {
      // Hold the flight time while paused so the playback continues where it was.
      const next = data?.round;
      if (!next) { // ended: the state brings the empty ridge
        load().catch(() => {});
        return;
      }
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
      ctx.registerPlaying?.(() => shared.round?.status === "running"); // the controller drives the game only while a round runs (LLNG-522)
      controls = Controls.create({
        prefix: "arcfall", t, isActive: ctx.isActive,
        onPause: (paused) => action("pause", { paused }), onStop: () => action("stop"), onReset: () => action("reset"),
        onGiveUp: () => action("giveup"),
      });
      ctx.onPartyEvent("arcfall.round", onRound);
      ctx.onPartyEvent("arcfall.shot", onShot);
      ctx.onPartyEvent("arcfall.aim", onAim);
      ctx.onPartyEvent("arcfall.weapon", onWeapon);
      for (const type of ["party.resync", "games.resync"]) ctx.onPartyEvent(type, () => load().catch(() => {}));
      for (const name of ["create", "join", "leave", "start", "rematch", "record"]) {
        node(`arcfall-${name}`).addEventListener("click", () => action(name));
      }
      node("arcfall-add-bot").addEventListener("click", () => action("add_bot"));
      node("arcfall-coop").addEventListener("change", (event) => action("configure", { coop: event.target.checked }));
      node("arcfall-wrap").addEventListener("change", (event) => action("configure", { wrap: event.target.checked }));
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
        const chosen = weaponForKey(event.key, me()?.ammo);
        if (chosen) {
          event.preventDefault();
          chooseWeapon(chosen);
          return;
        }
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

  const api = { create, aimStep, carve, pathAt, shotAt, stageHeight, weaponForKey, WEAPONS, windText, statusLine, fill, aimFromPoint, knobFor, moveWindDots, DIAL, COLOURS };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.ArcfallUI = api;
})();
