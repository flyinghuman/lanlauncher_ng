// Skidfire (LLNG-389): the window part. The server runs the race and sends
// snapshots 30 times a second on the game channel. This file sends held keys
// and item use, predicts the own car with the shared physics and draws the
// track from above with a camera that follows the own car (or the whole track).
(() => {
  const NODE = typeof module !== "undefined" && module.exports;
  const P = NODE ? require("./skidfire-physics.js") : window.SkidfirePhysics;
  const Controls = NODE ? require("./controls.js") : window.MinigameControls;
  const playSound = (name) => { if (!NODE) window.MinigameSound?.play(name); };
  const { C } = P;
  const COLOURS = ["#22e5ff", "#ff3df2", "#ffb020", "#7dff5a", "#a07bff", "#ff5a5a", "#f5f5f5", "#34ffc0"];
  const ITEM_ICONS = { oil: "◍", mine: "✹", laser: "═", missile: "➤", boost: "»", shield: "◈" };
  const ITEM_TEXT = {
    oil: ["ui.skidfire_item_oil", "Oil slick"], mine: ["ui.skidfire_item_mine", "Mine"], laser: ["ui.skidfire_item_laser", "Laser"],
    missile: ["ui.skidfire_item_missile", "Homing missile"], boost: ["ui.skidfire_item_boost", "Boost"], shield: ["ui.skidfire_item_shield", "Shield"],
  };
  const STATIC_TEXT = [
    ["skidfire-rules", "ui.skidfire_rules", "Race laps around the track seen from above. Drive through item boxes and fire what you get forwards or backwards: oil, mines, laser, homing missiles, boost or a shield. Cars further back get the stronger items."],
    ["skidfire-create", "ui.skidfire_create", "Open a race"], ["skidfire-join", "ui.skidfire_join", "Join"],
    ["skidfire-leave", "ui.skidfire_leave", "Leave"], ["skidfire-add-bot", "ui.skidfire_add_bot", "Add bot"],
    ["skidfire-start", "ui.skidfire_start", "Start"], ["skidfire-rematch", "ui.skidfire_rematch", "Rematch"],
    ["skidfire-record", "ui.skidfire_record", "Enter into tournament"], ["skidfire-track-label", "ui.skidfire_track", "Track"],
    ["skidfire-laps-label", "ui.skidfire_laps", "Laps"], ["skidfire-players-label", "ui.skidfire_drivers", "Drivers"],
    ["skidfire-keys", "ui.skidfire_keys", "Up/W accelerates, down/S brakes and reverses, left/right or A/D steer. Space or E fires the item forwards, Shift or Q backwards. V switches between the own car and the whole track."],
  ];
  const CAMERA_TEXT = { follow: ["ui.skidfire_camera_follow", "Follow car"], track: ["ui.skidfire_camera_track", "Whole track"] };
  const VIEW_WIDTH = 1100; // world units across the canvas in the follow camera

  const fill = (text, params) => Object.entries(params || {}).reduce((out, [key, value]) => out.split(`{${key}}`).join(String(value)), text);

  function inputFrom(held) {
    return {
      throttle: held.has("arrowup") || held.has("w") || held.has("pad-gas"),
      brake: held.has("arrowdown") || held.has("s") || held.has("pad-brake"),
      left: held.has("arrowleft") || held.has("a") || held.has("pad-left"),
      right: held.has("arrowright") || held.has("d") || held.has("pad-right"),
    };
  }

  function sameInput(a, b) {
    return Boolean(a && b) && ["throttle", "brake", "left", "right"].every((key) => a[key] === b[key]);
  }

  // Which item key fires which way.
  function useFor(key) {
    if (key === " " || key === "e") return "front";
    if (key === "shift" || key === "q") return "back";
    return "";
  }

  function carFrom(values) {
    const [x, y, angle, speed, spin, boost, shield, lap, item, place, cp] = values;
    return { x, y, angle, speed, spin, boost, shield, lap, item, place, cp: cp || 0 };
  }

  function ordinal(t, place) {
    return fill(t("ui.skidfire_place", "#{n}"), { n: place });
  }

  function statusLine(t, round, clientId) {
    if (!round) return t("ui.skidfire_none", "No race open. Open one and invite the others.");
    const track = round.tracks?.find((item) => item.key === round.track)?.name || round.track;
    const flow = Controls.flowText(t, round, 0);
    if (round.status === "lobby") {
      return fill(t("ui.skidfire_lobby", "Waiting for drivers: {names} – {track}, {laps} laps."), {
        names: round.players.map((player) => player.name).join(", "), track, laps: round.laps,
      });
    }
    if (round.status === "finished") {
      if (round.stopped) return flow;
      return fill(t("ui.skidfire_winner_line", "{name} wins on {track}."), { name: round.winner, track });
    }
    if (flow) return flow;
    if (round.status === "countdown") return t("ui.skidfire_countdown", "Engines on…");
    const mine = round.players.find((player) => player.client_id === clientId);
    const car = mine && round.snapshot?.cars?.[String(mine.slot)];
    if (!car) return fill(t("ui.skidfire_watching", "You are watching – {track}."), { track });
    const order = round.snapshot.order || [];
    return fill(t("ui.skidfire_running", "Lap {lap}/{laps} · position {place} of {cars}"), {
      lap: Math.max(1, car[7]), laps: round.laps, place: order.indexOf(mine.slot) + 1, cars: order.length,
    });
  }

  // Pull the own predicted car towards where the server had it; a big gap or a spin snaps.
  function reconcile(predicted, server, past) {
    const ex = server.x - past.x, ey = server.y - past.y;
    if (Math.abs(ex) > 80 || Math.abs(ey) > 80 || server.spin > 0) {
      Object.assign(predicted, { x: server.x, y: server.y, angle: server.angle, speed: server.speed });
      return true;
    }
    predicted.x += ex * 0.35;
    predicted.y += ey * 0.35;
    predicted.angle = P.wrapAngle(predicted.angle + P.wrapAngle(server.angle - past.angle) * 0.35);
    predicted.speed += (server.speed - past.speed) * 0.5;
    return false;
  }

  // The name of the track a lobby shows, or of the preview without a race.
  function trackName(round, previewKey) {
    if (!round) return previewKey || "";
    return (round.tracks || []).find((track) => track.key === round.track)?.name || "";
  }

  function create(ctx) {
    const t = ctx.t;
    const sound = (name) => { if (ctx.isActive()) playSound(name); };
    const node = (id) => document.getElementById(id);
    let shared = { round: null, clientId: "", canManage: false };
    let geometry = null;
    const preview = { track: "", geometry: null };
    let shownTrack = ""; // the track key the geometry belongs to ("" for the preview)
    let controls = null;
    const held = new Set();
    const live = {
      base: null, baseAt: 0, own: null, ownAt: 0, history: [], sent: null, rtt: 30,
      effects: [], trails: new Map(), camera: null, shown: new Map(),
    };
    const scene = { ctx2d: null, frame: 0, message: "", countdownEnd: 0, resumeEnd: 0, shownCount: "", camera: "" };

    const me = () => shared.round?.players.find((player) => player.client_id === shared.clientId) || null;
    const canSteer = () => Boolean(shared.round) && (shared.round.creator_id === shared.clientId || shared.canManage);
    const playing = () => Boolean(me()) && ["countdown", "running"].includes(shared.round?.status);
    const frozen = () => Boolean(shared.round?.paused) || performance.now() < scene.resumeEnd;
    const cameraMode = () => scene.camera || (playing() ? "follow" : "track");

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
      const mine = me();
      if (mine?.auto && (input.throttle || input.brake || input.left || input.right)) mine.auto = false; // back at the wheel
      const started = performance.now();
      ctx.partyAction("skidfire.input", { round: shared.round.id, ...input, seq: nextSeq() }).then(() => {
        live.rtt = live.rtt * 0.8 + Math.min(200, performance.now() - started) * 0.2;
      }).catch(() => { live.sent = null; });
    }

    function useItem(dir) {
      if (!playing() || frozen() || shared.round.status !== "running") return;
      ctx.partyAction("skidfire.use", { round: shared.round.id, dir }).catch(() => {});
    }

    function releaseAll() {
      if (!held.size) return;
      held.clear();
      sendInput();
    }

    // ---- snapshots ----
    function applySnapshot(data, { reset = false } = {}) {
      const now = performance.now();
      const cars = {};
      for (const [slot, values] of Object.entries(data.cars || {})) cars[slot] = carFrom(values);
      live.base = { ...data, cars };
      live.baseAt = now;
      const mine = me();
      const server = mine && cars[String(mine.slot)];
      // Once home, or while a bot drives it, the car is the server's.
      if (server && !server.place && !mine.auto) {
        if (!live.own || reset) {
          live.own = { ...server, power: 1, seg: -1 };
          live.history = [];
        } else {
          const past = pastOwn(now - live.rtt) || live.own;
          reconcile(live.own, server, past);
        }
        Object.assign(live.own, { spin: server.spin, boost: server.boost, shield: server.shield });
      } else {
        live.own = null;
      }
      if (!reset) for (const effect of data.fx || []) onEffect(effect, now);
    }

    function onEffect(effect, now) {
      const mine = me()?.slot;
      const [kind, slot] = effect;
      if (kind === "beam") {
        live.effects.push({ kind, at: now, line: effect.slice(2, 6), colour: COLOURS[(slot - 1) % COLOURS.length] });
        if (slot === mine) sound("laser");
      } else if (kind === "boom") {
        live.effects.push({ kind, at: now, x: effect[1], y: effect[2] });
        const focus = live.camera;
        if (!focus || Math.hypot(effect[1] - focus.x, effect[2] - focus.y) < 800) sound("explode");
      } else if (slot === mine) {
        if (kind === "pickup") sound("pickup");
        else if (kind === "use") sound({ missile: "launch", boost: "boost", shield: "shield", oil: "drop", mine: "drop" }[effect[2]] || "");
        else if (kind === "hit") sound(effect[2] === "oil" ? "skid" : "explode");
        else if (kind === "shielded") sound("shield");
        else if (kind === "lap") sound("lap");
        else if (kind === "gate") sound("pickup");
        else if (kind === "finish") sound(effect[2] === 1 ? "win" : "point");
      }
    }

    function pastOwn(at) {
      let best = null;
      for (const entry of live.history) if (entry.at <= at) best = entry;
      return best;
    }

    function stepOwn(now) {
      const mine = me();
      if (!live.own || !mine || !geometry || shared.round?.status !== "running" || frozen() || live.base?.cars[String(mine.slot)]?.place) {
        live.ownAt = now;
        return;
      }
      const input = inputFrom(held);
      let elapsed = Math.min(0.1, (now - (live.ownAt || now)) / 1000);
      live.ownAt = now;
      while (elapsed >= C.TICK) {
        P.tickCar(live.own, input, geometry.points);
        elapsed -= C.TICK;
      }
      live.ownAt -= elapsed * 1000;
      live.history.push({ at: now, x: live.own.x, y: live.own.y, angle: live.own.angle, speed: live.own.speed });
      while (live.history.length && live.history[0].at < now - 500) live.history.shift();
    }

    // ---- drawing ----
    function resize() {
      const canvas = node("skidfire-canvas");
      const box = canvas.parentElement.getBoundingClientRect();
      const [width] = Controls.renderSize(box.width, box.width * 0.6, window.devicePixelRatio);
      const height = Math.round(width * 0.6);
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width;
        canvas.height = height;
      }
    }

    function carPositions(now) {
      const result = [];
      if (!live.base) return result;
      const elapsed = frozen() ? 0 : Math.min(0.1, (now - live.baseAt) / 1000);
      const mine = me();
      for (const player of shared.round.players) {
        const server = live.base.cars[String(player.slot)];
        if (!server) continue;
        const own = mine && player.slot === mine.slot && live.own;
        const car = own ? { ...server, ...live.own } : {
          ...server, x: server.x + Math.cos(server.angle) * server.speed * elapsed, y: server.y + Math.sin(server.angle) * server.speed * elapsed,
        };
        const still = frozen() || shared.round.status !== "running" || Boolean(server.place);
        const vx = still ? 0 : Math.cos(car.angle) * car.speed, vy = still ? 0 : Math.sin(car.angle) * car.speed;
        if (own) {
          // The own car moves in fixed ticks: add the time since the last one, or it stutters.
          const rest = Math.min(C.TICK, Math.max(0, (now - live.ownAt) / 1000));
          car.x += vx * rest;
          car.y += vy * rest;
        }
        [car.x, car.y] = Controls.follow(live.shown, player.slot, car.x, car.y, vx, vy, now);
        result.push({ player, car, own: Boolean(own), mine: Boolean(mine) && player.slot === mine.slot });
      }
      return result;
    }

    function trackPath(g) {
      g.beginPath();
      geometry.points.forEach(([x, y], index) => (index ? g.lineTo(x, y) : g.moveTo(x, y)));
      g.closePath();
    }

    const WORLD_MARGIN = 40;
    function worldLayer(scale) {
      const detail = scale; // the size on screen: copying it must not resample
      const cache = scene.world;
      if (cache && cache.geometry === geometry && cache.detail === detail) return cache.canvas;
      const canvas = document.createElement("canvas");
      canvas.width = Math.ceil((C.WORLD_W + 2 * WORLD_MARGIN) * detail);
      canvas.height = Math.ceil((C.WORLD_H + 2 * WORLD_MARGIN) * detail);
      const g = canvas.getContext("2d");
      g.setTransform(detail, 0, 0, detail, WORLD_MARGIN * detail, WORLD_MARGIN * detail);
      g.strokeStyle = "rgba(34,229,255,0.06)";
      g.lineWidth = 1 / detail;
      for (let x = 0; x <= C.WORLD_W; x += 100) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, C.WORLD_H); g.stroke(); }
      for (let y = 0; y <= C.WORLD_H; y += 100) { g.beginPath(); g.moveTo(0, y); g.lineTo(C.WORLD_W, y); g.stroke(); }
      g.strokeStyle = "rgba(255,61,242,0.4)";
      g.lineWidth = 4;
      g.strokeRect(0, 0, C.WORLD_W, C.WORLD_H);
      paintTrack(g);
      scene.world = { geometry, detail, canvas };
      return canvas;
    }

    function paintTrack(g) {
      const width = geometry.width;
      g.lineJoin = "round";
      g.lineCap = "round";
      g.save();
      g.shadowColor = "#22e5ff";
      g.shadowBlur = 18;
      g.strokeStyle = "rgba(34,229,255,0.55)";
      g.lineWidth = width + 10;
      trackPath(g);
      g.stroke();
      g.restore();
      g.strokeStyle = "#121826";
      g.lineWidth = width;
      trackPath(g);
      g.stroke();
      g.strokeStyle = "rgba(233,251,255,0.12)";
      g.lineWidth = 3;
      g.setLineDash([30, 30]);
      trackPath(g);
      g.stroke();
      g.setLineDash([]);
      // Start and finish: a chequered band across the track.
      const [ax, ay] = geometry.points[0];
      const [bx, by] = geometry.points[1];
      const along = Math.atan2(by - ay, bx - ax);
      g.save();
      g.translate(ax, ay);
      g.rotate(along);
      const cells = 10, size = width / cells;
      for (let row = 0; row < 2; row += 1) {
        for (let cell = 0; cell < cells; cell += 1) {
          g.fillStyle = (row + cell) % 2 ? "#e9fbff" : "#0a0d14";
          g.fillRect(row * size - size, -width / 2 + cell * size, size, size);
        }
      }
      g.restore();
    }

    // Checkpoints (LLNG-525): a line across the track at each gate; the next one of the own car glows, the passed ones fade.
    function drawGates(g, now) {
      const gates = geometry.gates || [];
      if (!gates.length) return;
      const mine = me();
      const car = mine && live.base?.cars[String(mine.slot)];
      const passed = car ? car.cp : -1; // gates 1..cp are passed; the line is next when cp is the last gate
      const half = geometry.width / 2;
      gates.forEach(([x, y, angle], index) => {
        const number = index + 1;
        const next = car && number === passed + 1;
        g.save();
        g.translate(x, y);
        g.rotate(angle + Math.PI / 2);
        g.lineCap = "round";
        g.lineWidth = next ? 10 : 5;
        g.strokeStyle = next ? `rgba(255,214,64,${0.65 + 0.3 * Math.sin(now / 160)})` : number <= passed ? "rgba(120,255,170,0.18)" : "rgba(233,251,255,0.3)";
        g.beginPath();
        g.moveTo(0, -half);
        g.lineTo(0, half);
        g.stroke();
        g.restore();
      });
    }

    // Item boxes, turning slowly.
    function drawBoxes(g, now) {
      // In the preview (no race data yet) every box is shown.
      const ready = live.base ? live.base.boxes || "" : null;
      geometry.boxes.forEach(([x, y], index) => {
        if (ready !== null && ready[index] !== "1") return;
        g.save();
        g.translate(x, y);
        g.rotate(now / 600 + index);
        g.drawImage(Controls.sprite("box", 64, 64, scene.scale, (c) => {
          c.shadowColor = "#ffb020";
          c.shadowBlur = 16;
          c.fillStyle = "rgba(255,176,32,0.85)";
          c.fillRect(-12, -12, 24, 24);
        }), -32, -32, 64, 64);
        g.rotate(-(now / 600 + index));
        g.fillStyle = "#0a0d14";
        g.font = "800 16px system-ui, sans-serif";
        g.textAlign = "center";
        g.textBaseline = "middle";
        g.fillText("?", 0, 1);
        g.restore();
      });
    }

    function drawHazards(g, now) {
      for (const [, kind, x, y, armed] of live.base?.hazards || []) {
        if (kind === "oil") {
          const blob = g.createRadialGradient(x, y, 4, x, y, 32);
          blob.addColorStop(0, "rgba(40,10,60,0.95)");
          blob.addColorStop(1, "rgba(120,60,200,0)");
          g.fillStyle = blob;
          g.beginPath();
          g.ellipse(x, y, 34, 26, 0.6, 0, Math.PI * 2);
          g.fill();
        } else {
          const glow = armed && Math.floor(now / 250) % 2 ? 18 : 4;
          g.drawImage(Controls.sprite(`mine:${armed}:${glow}`, 56, 56, scene.scale, (c) => {
            c.shadowColor = "#ff3d5a";
            c.shadowBlur = glow;
            c.fillStyle = armed ? "#ff3d5a" : "#7a2a35";
            c.beginPath();
            c.arc(0, 0, 9, 0, Math.PI * 2);
            c.fill();
          }), x - 28, y - 28, 56, 56);
        }
      }
      const elapsed = frozen() ? 0 : Math.min(0.1, (now - live.baseAt) / 1000);
      const seen = new Set();
      for (const [id, mx, my, angle] of live.base?.missiles || []) {
        seen.add(id);
        const x = mx + Math.cos(angle) * 640 * elapsed, y = my + Math.sin(angle) * 640 * elapsed;
        const trail = live.trails.get(id) || [];
        trail.push([x, y]);
        if (trail.length > 14) trail.shift();
        live.trails.set(id, trail);
        trail.forEach(([tx, ty], index) => {
          g.fillStyle = `rgba(255,160,60,${(index / trail.length) * 0.5})`;
          g.beginPath();
          g.arc(tx, ty, 3 + index * 0.3, 0, Math.PI * 2);
          g.fill();
        });
        g.save();
        g.translate(x, y);
        g.rotate(angle);
        g.drawImage(Controls.sprite("missile", 64, 48, scene.scale, (c) => {
          c.shadowColor = "#ffa03c";
          c.shadowBlur = 14;
          c.fillStyle = "#ffe3b0";
          c.beginPath();
          c.moveTo(12, 0); c.lineTo(-8, -6); c.lineTo(-8, 6);
          c.closePath();
          c.fill();
        }), -32, -24, 64, 48);
        g.restore();
      }
      for (const id of live.trails.keys()) if (!seen.has(id)) live.trails.delete(id);
    }

    function paintCar(g, colour, own) {
      g.shadowColor = colour;
      g.shadowBlur = own ? 22 : 12;
      g.fillStyle = colour;
      g.beginPath();
      g.roundRect(-18, -10, 36, 20, 6);
      g.fill();
      g.shadowBlur = 0;
      g.fillStyle = "rgba(5,10,20,0.85)";
      g.fillRect(-2, -8, 10, 16);
      g.fillStyle = "#fff8d0";
      g.fillRect(15, -8, 3, 4);
      g.fillRect(15, 4, 3, 4);
      if (own) {
        g.strokeStyle = "#ffffff";
        g.lineWidth = 2;
        g.strokeRect(-18, -10, 36, 20);
      }
    }

    function drawCar(g, entry, now) {
      const { car, player, own } = entry;
      const colour = COLOURS[(player.slot - 1) % COLOURS.length];
      g.save();
      g.translate(car.x, car.y);
      g.fillStyle = "rgba(0,0,0,0.45)";
      g.beginPath();
      g.ellipse(4, 5, 21, 12, car.angle, 0, Math.PI * 2);
      g.fill();
      g.rotate(car.angle);
      if (car.boost > 0) {
        const flame = 14 + Math.random() * 10;
        g.fillStyle = "rgba(255,160,40,0.85)";
        g.beginPath();
        g.moveTo(-18, -5); g.lineTo(-18 - flame, 0); g.lineTo(-18, 5);
        g.fill();
      }
      g.drawImage(Controls.sprite(`car:${colour}:${own}`, 88, 72, scene.scale, (c) => paintCar(c, colour, own)), -44, -36, 88, 72);
      g.restore();
      if (car.shield > 0) {
        g.save();
        g.strokeStyle = `rgba(160,220,255,${0.5 + 0.3 * Math.sin(now / 90)})`;
        g.lineWidth = 3;
        g.beginPath();
        g.arc(car.x, car.y, 27, 0, Math.PI * 2);
        g.stroke();
        g.restore();
      }
      if (car.spin > 0) {
        g.fillStyle = "rgba(255,255,255,0.7)";
        for (let index = 0; index < 4; index += 1) {
          const angle = now / 60 + index * 1.6;
          g.fillRect(car.x + Math.cos(angle) * 24, car.y + Math.sin(angle) * 24, 3, 3);
        }
      }
    }

    function drawEffects(g, now) {
      live.effects = live.effects.filter((effect) => now - effect.at < 500);
      for (const effect of live.effects) {
        const age = (now - effect.at) / 500;
        if (effect.kind === "beam") {
          const [x1, y1, x2, y2] = effect.line;
          g.save();
          g.globalAlpha = 1 - age;
          g.shadowColor = effect.colour;
          g.shadowBlur = 20;
          g.strokeStyle = effect.colour;
          g.lineWidth = 5;
          g.beginPath(); g.moveTo(x1, y1); g.lineTo(x2, y2); g.stroke();
          g.strokeStyle = "#ffffff";
          g.lineWidth = 1.5;
          g.stroke();
          g.restore();
        } else if (effect.kind === "boom") {
          g.save();
          g.globalAlpha = 1 - age;
          g.fillStyle = "rgba(255,200,120,0.6)";
          g.beginPath();
          g.arc(effect.x, effect.y, 10 + age * 50, 0, Math.PI * 2);
          g.fill();
          g.strokeStyle = "#ffe3b0";
          g.lineWidth = 3;
          g.stroke();
          g.restore();
        }
      }
    }

    function drawMinimap(g, cars, width) {
      const box = { w: Math.min(220, width * 0.22), x: 0, y: 12 };
      box.h = box.w * C.WORLD_H / C.WORLD_W;
      box.x = width - box.w - 12;
      const scale = box.w / C.WORLD_W;
      g.fillStyle = "rgba(3,6,13,0.7)";
      g.fillRect(box.x - 4, box.y - 4, box.w + 8, box.h + 8);
      g.save();
      g.translate(box.x, box.y);
      g.scale(scale, scale);
      g.strokeStyle = "rgba(34,229,255,0.6)";
      g.lineWidth = geometry.width * 0.5;
      trackPath(g);
      g.stroke();
      for (const { car, player, own } of cars) {
        g.fillStyle = COLOURS[(player.slot - 1) % COLOURS.length];
        g.beginPath();
        g.arc(car.x, car.y, own ? 55 : 38, 0, Math.PI * 2);
        g.fill();
      }
      g.restore();
    }

    function drawHud(g, width, height) {
      const mine = me();
      const car = mine && live.base?.cars[String(mine.slot)];
      if (!car) return;
      const order = live.base.order || [];
      g.font = "800 26px system-ui, sans-serif";
      g.textAlign = "left";
      g.textBaseline = "top";
      const line = (text, y) => g.drawImage(Controls.sprite(`hud:${text}`, 360, 56, 1, (c) => {
        c.font = "800 26px system-ui, sans-serif";
        c.textBaseline = "top";
        c.fillStyle = "#e9fbff";
        c.shadowColor = "#22e5ff";
        c.shadowBlur = 10;
        c.fillText(text, -164, -14);
      }), 16 - 16, y - 14);
      line(fill(t("ui.skidfire_hud_lap", "Lap {lap}/{laps}"), { lap: Math.max(1, car.lap), laps: shared.round.laps }), 14);
      line(fill(t("ui.skidfire_hud_position", "Pos {place}/{cars}"), { place: order.indexOf(mine.slot) + 1, cars: order.length }), 46);
      const item = car.item;
      const boxX = width / 2 - 60;
      g.fillStyle = "rgba(3,6,13,0.75)";
      g.fillRect(boxX, 10, 120, 56);
      g.strokeStyle = item ? "#ffb020" : "rgba(233,251,255,0.25)";
      g.strokeRect(boxX, 10, 120, 56);
      g.textAlign = "center";
      g.fillStyle = item ? "#ffb020" : "rgba(233,251,255,0.35)";
      g.font = "800 26px system-ui, sans-serif";
      g.fillText(item ? ITEM_ICONS[item] : "–", width / 2, 14);
      g.font = "600 12px system-ui, sans-serif";
      g.fillText(item ? t(...ITEM_TEXT[item]) : t("ui.skidfire_no_item", "no item"), width / 2, 46);
      const speed = Math.abs(live.own?.speed ?? car.speed);
      g.fillStyle = "rgba(3,6,13,0.75)";
      g.fillRect(16, height - 26, 180, 12);
      g.fillStyle = car.boost > 0 ? "#ffb020" : "#22e5ff";
      g.fillRect(16, height - 26, 180 * Math.min(1, speed / (C.MAX_SPEED * C.BOOST_FACTOR)), 12);
    }

    function draw(now) {
      const g = scene.ctx2d;
      const canvas = g.canvas;
      g.setTransform(1, 0, 0, 1, 0, 0);
      g.fillStyle = "#03060d";
      g.fillRect(0, 0, canvas.width, canvas.height);
      if (!geometry) return;
      const cars = carPositions(now);
      let scale, cx, cy;
      const focus = cars.find((entry) => entry.mine) || cars.find((entry) => entry.player.slot === live.base?.order?.[0]) || null;
      if (cameraMode() === "follow" && focus) {
        scale = canvas.width / VIEW_WIDTH;
        cx = focus.car.x;
        cy = focus.car.y;
      } else {
        scale = Math.min(canvas.width / C.WORLD_W, canvas.height / C.WORLD_H);
        cx = C.WORLD_W / 2;
        cy = C.WORLD_H / 2;
      }
      live.camera = { x: cx, y: cy };
      // The camera sits on whole pixels, so the ground layer is a plain copy of the visible part.
      const left = Math.round(canvas.width / 2 - cx * scale), top = Math.round(canvas.height / 2 - cy * scale);
      g.drawImage(worldLayer(scale), Math.round(WORLD_MARGIN * scale) - left, Math.round(WORLD_MARGIN * scale) - top,
        canvas.width, canvas.height, 0, 0, canvas.width, canvas.height);
      g.setTransform(scale, 0, 0, scale, left, top);
      scene.scale = scale;
      drawGates(g, now);
      drawBoxes(g, now);
      drawHazards(g, now);
      for (const entry of cars) drawCar(g, entry, now);
      drawEffects(g, now);
      g.font = "600 13px system-ui, sans-serif";
      g.textAlign = "center";
      g.textBaseline = "alphabetic";
      for (const { car, player } of cars) {
        g.fillStyle = "rgba(233,251,255,0.85)";
        g.fillText(player.name, car.x, car.y - 26);
      }
      g.setTransform(1, 0, 0, 1, 0, 0);
      if (cameraMode() === "follow") drawMinimap(g, cars, canvas.width); // the whole track is the map already
      drawHud(g, canvas.width, canvas.height);
    }

    function renderOverlay() {
      const overlay = node("skidfire-overlay");
      const round = shared.round;
      let text = Controls.overlayText(t, round, Math.max(0, scene.resumeEnd - performance.now()));
      if (text) {
        // pause and resume count take precedence
      } else if (round?.status === "countdown") {
        const left = Math.ceil(Math.max(0, scene.countdownEnd - performance.now()) / 1000);
        text = left > 0 ? String(left) : t("ui.skidfire_go", "Go!");
        if (text !== scene.shownCount) sound(left > 0 ? "tick" : "go");
      } else if (round?.status === "finished") {
        text = round.stopped ? t(...Controls.TEXT.stoppedShort) : fill(t("ui.skidfire_winner", "{name} wins"), { name: round.winner });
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

    // Without a race, and in the lobby, the chosen track is there as a still image:
    // everyone sees the layout the host picks before the start.
    function idleFrame() {
      scene.ctx2d = scene.ctx2d || node("skidfire-canvas").getContext("2d", { alpha: false });
      resize();
      draw(performance.now());
      const name = trackName(shared.round, preview.track);
      if (name) {
        const g = scene.ctx2d;
        g.setTransform(1, 0, 0, 1, 0, 0);
        g.font = `800 ${Math.max(16, Math.round(g.canvas.width / 40))}px system-ui, sans-serif`;
        g.textAlign = "center";
        g.textBaseline = "top";
        g.fillStyle = "#e9fbff";
        g.shadowColor = "#22e5ff";
        g.shadowBlur = 10;
        g.fillText(name, g.canvas.width / 2, 14);
        g.shadowBlur = 0;
      }
      node("skidfire-overlay").hidden = true;
    }

    // ---- panel ----
    function renderPlayers() {
      const list = node("skidfire-players");
      const round = shared.round;
      list.replaceChildren();
      for (const player of round?.players || []) {
        const item = document.createElement("li");
        item.className = "skidfire-driver";
        item.style.setProperty("--driver", COLOURS[(player.slot - 1) % COLOURS.length]);
        const tags = [];
        if (player.bot) tags.push(t("ui.skidfire_bot", "bot"));
        if (player.auto) tags.push(t("ui.skidfire_auto", "bot drives"));
        if (player.client_id === shared.clientId) tags.push(t("ui.skidfire_you", "you"));
        const name = document.createElement("span");
        name.className = "skidfire-driver-name";
        name.textContent = player.name + (tags.length ? ` · ${tags.join(" · ")}` : "");
        const wins = document.createElement("span");
        wins.className = "skidfire-driver-wins";
        wins.textContent = fill(t("ui.skidfire_wins", "{n} wins"), { n: player.wins });
        item.append(name, wins);
        if (player.place && round.status === "finished") {
          const place = document.createElement("span");
          place.textContent = ordinal(t, player.place) + (player.finish_ms ? ` · ${(player.finish_ms / 1000).toFixed(1)} s` : "");
          item.append(place);
        }
        if (player.bot && canSteer() && ["lobby", "finished"].includes(round.status)) {
          const remove = document.createElement("button");
          remove.type = "button";
          remove.textContent = "✕";
          remove.title = t("ui.skidfire_remove_bot", "Remove bot");
          remove.setAttribute("aria-label", remove.title);
          remove.addEventListener("click", () => action("remove_bot", { slot: player.slot }));
          item.append(remove);
        }
        list.append(item);
      }
    }

    function renderSettings() {
      const round = shared.round;
      const trackSelect = node("skidfire-track"), lapSelect = node("skidfire-laps");
      const tracks = round?.tracks || [];
      if (trackSelect.options.length !== tracks.length) {
        trackSelect.replaceChildren(...tracks.map((track) => new Option(track.name, track.key)));
      }
      const laps = round?.lap_choices || [];
      if (lapSelect.options.length !== laps.length) lapSelect.replaceChildren(...laps.map((n) => new Option(String(n), String(n))));
      if (round) {
        trackSelect.value = round.track;
        lapSelect.value = String(round.laps);
      }
      const editable = Boolean(round) && ["lobby", "finished"].includes(round.status) && canSteer();
      trackSelect.disabled = !editable;
      lapSelect.disabled = !editable;
      node("skidfire-settings").hidden = !round;
    }

    function render() {
      const round = shared.round;
      const mine = me();
      const status = round?.status || "";
      const show = (id, visible) => { node(id).hidden = !visible; };
      const open = ["lobby", "finished"].includes(status);
      show("skidfire-create", !round || status === "finished");
      show("skidfire-join", status === "lobby" && !mine && round.players.length < 8);
      show("skidfire-leave", Boolean(mine) && open);
      show("skidfire-add-bot", open && canSteer() && round.players.length < 8);
      show("skidfire-start", status === "lobby" && canSteer());
      show("skidfire-rematch", status === "finished" && canSteer());
      const humans = (round?.players || []).filter((player) => !player.bot);
      show("skidfire-record", status === "finished" && shared.canManage && !round.recorded && !round.stopped
        && round.players.length === 2 && humans.length === 2);
      node("skidfire-pad").hidden = !playing();
      node("skidfire-camera").textContent = t(...CAMERA_TEXT[cameraMode()]);
      node("skidfire-status").textContent = scene.message || statusLine(t, round, shared.clientId);
      node("skidfire-stage").hidden = false; // the track shows as soon as the game is opened
      const active = ["countdown", "running"].includes(status);
      controls?.update({
        pause: active && (Boolean(mine) || canSteer()), paused: Boolean(round?.paused),
        stop: active && canSteer(), reset: (active || status === "finished") && canSteer(),
      });
      renderSettings();
      renderPlayers();
      ctx.setBadge(status === "lobby" && !mine ? String(round.players.length) : "");
    }

    function roundSounds(previous, round) {
      const cue = Controls.flowCue(previous, round);
      if (cue) sound(cue);
    }

    async function load() {
      let result;
      try {
        result = await ctx.partyAction("skidfire.state");
      } catch (error) {
        scene.message = ctx.partyErrorText(error);
        render();
        return;
      }
      apply(result);
    }

    // A state answer, or a round event of the race on the track this window already has.
    function apply(result) {
      const previous = shared.round;
      shared = { round: result.round, clientId: result.client_id, canManage: Boolean(result.can_manage) };
      roundSounds(previous, shared.round);
      const round = shared.round;
      shownTrack = round ? round.track : "";
      // No race open: the first track as a preview.
      if (result.preview) Object.assign(preview, result.preview);
      geometry = round?.geometry || (round ? geometry : preview.geometry) || geometry;
      if (round?.status === "countdown") scene.countdownEnd = performance.now() + (round.countdown_ms || 0);
      scene.resumeEnd = performance.now() + (round?.resume_ms || 0);
      if (round?.snapshot) {
        scene.ctx2d = scene.ctx2d || node("skidfire-canvas").getContext("2d", { alpha: false });
        applySnapshot(round.snapshot, { reset: true });
      } else {
        live.base = null;
        live.own = null;
      }
      if (!playing()) live.sent = null;
      render();
      ensureLoop();
    }

    async function action(name, extra = {}) {
      try {
        await ctx.partyAction(`skidfire.${name}`, { ...(shared.round ? { round: shared.round.id } : {}), ...extra });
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
      scene.ctx2d = scene.ctx2d || node("skidfire-canvas").getContext("2d", { alpha: false });
      const before = JSON.stringify(data.order);
      const changedOrder = JSON.stringify(live.base?.order) !== before;
      applySnapshot(data);
      round.snapshot = data;
      if (changedOrder) node("skidfire-status").textContent = scene.message || statusLine(t, round, shared.clientId);
      ensureLoop();
    }

    function applyText() {
      for (const [id, key, fallback] of STATIC_TEXT) if (node(id)) node(id).textContent = t(key, fallback);
      controls?.applyText();
      node("skidfire-canvas").setAttribute("aria-label", t("ui.skidfire_canvas", "Race track"));
      for (const button of document.querySelectorAll("[data-sf-key], [data-sf-use]")) {
        const [key, fallback] = {
          "pad-left": ["ui.skidfire_steer_left", "Steer left"], "pad-right": ["ui.skidfire_steer_right", "Steer right"],
          "pad-gas": ["ui.skidfire_gas", "Accelerate"], "pad-brake": ["ui.skidfire_brake", "Brake"],
          front: ["ui.skidfire_fire_front", "Fire forwards"], back: ["ui.skidfire_fire_back", "Fire backwards"],
        }[button.dataset.sfKey || button.dataset.sfUse];
        button.title = t(key, fallback);
        button.setAttribute("aria-label", button.title);
      }
      render();
    }

    const DRIVE_KEYS = new Set(["arrowleft", "arrowright", "arrowup", "arrowdown", "a", "d", "w", "s"]);

    function bind() {
      ctx.registerPlaying?.(playing); // the controller drives the game only while a round runs (LLNG-522)
      controls = Controls.create({
        prefix: "skidfire", t, isActive: ctx.isActive,
        onPause: (paused) => action("pause", { paused }), onStop: () => action("stop"), onReset: () => action("reset"),
      });
      ctx.onPartyEvent("skidfire.round", (data) => {
        // Round events carry everything but the track layout: only a new track (or a
        // closed race, for the preview) needs a request (LLNG-400).
        const next = data?.round;
        if (next && shared.clientId && geometry && next.track === shownTrack) {
          apply({ round: next, client_id: shared.clientId, can_manage: shared.canManage });
        } else load().catch(() => {});
      });
      ctx.onPartyEvent("skidfire.tick", onTick);
      for (const type of ["party.resync", "games.resync"]) ctx.onPartyEvent(type, () => load().catch(() => {}));
      for (const name of ["create", "join", "leave", "start", "rematch", "record"]) {
        node(`skidfire-${name}`).addEventListener("click", () => action(name));
      }
      node("skidfire-add-bot").addEventListener("click", () => action("add_bot"));
      const configure = () => action("configure", { track: node("skidfire-track").value, laps: Number(node("skidfire-laps").value) });
      node("skidfire-track").addEventListener("change", configure);
      node("skidfire-laps").addEventListener("change", configure);
      node("skidfire-camera").addEventListener("click", () => {
        scene.camera = cameraMode() === "follow" ? "track" : "follow";
        render();
      });
      for (const button of document.querySelectorAll("[data-sf-key]")) {
        const key = button.dataset.sfKey;
        const press = (event) => { event.preventDefault(); held.add(key); sendInput(); };
        const lift = () => { if (held.delete(key)) sendInput(); };
        button.addEventListener("pointerdown", press);
        for (const type of ["pointerup", "pointerleave", "pointercancel"]) button.addEventListener(type, lift);
      }
      for (const button of document.querySelectorAll("[data-sf-use]")) {
        button.addEventListener("pointerdown", (event) => { event.preventDefault(); useItem(button.dataset.sfUse); });
      }
      document.addEventListener("keydown", (event) => {
        if (!ctx.isActive() || !shared.round || event.ctrlKey || event.altKey || event.metaKey) return;
        if (event.target.closest?.("input, textarea, select")) return;
        const key = event.key.toLowerCase();
        if (key === "v" && !event.repeat) {
          node("skidfire-camera").click();
          event.preventDefault();
          return;
        }
        if (!playing()) return;
        const dir = useFor(key);
        if (dir) {
          event.preventDefault();
          if (!event.repeat) useItem(dir);
          return;
        }
        if (!DRIVE_KEYS.has(key)) return;
        event.preventDefault();
        if (event.repeat) return;
        held.add(key);
        sendInput();
      });
      document.addEventListener("keyup", (event) => {
        if (held.delete(event.key.toLowerCase())) sendInput();
      });
      window.addEventListener("blur", releaseAll);
      document.addEventListener("visibilitychange", () => { if (document.hidden) releaseAll(); });
      window.addEventListener("resize", () => ensureLoop());
    }

    return { applyText, load, bind };
  }

  const api = { create, inputFrom, sameInput, useFor, carFrom, statusLine, reconcile, fill, COLOURS };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.SkidfireUI = api;
})();
