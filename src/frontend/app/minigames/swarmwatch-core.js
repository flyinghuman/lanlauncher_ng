// Swarm Watch (LLNG-498): everything of the window part that needs no DOM, so
// Node can test it: the mirrored movement, snapshot blending and the painting
// of the creatures. Each look is painted around (0, 0) once and then copied
// (see controls.js sprite). Kids mode paints soap bubbles and friendly blobs.
(() => {
  const WIDTH = 960;
  const HEIGHT = 640;
  const PLAYER_RADIUS = 13;
  const PLAYER_SPEED = 190;
  const PLAYER_HP = 100;
  const DASH_FACTOR = 3.2;
  const DASH_TICKS = 4;
  const DASH_COOLDOWN_TICKS = 50;
  const REVIVE_REACH = 44;
  const ORBIT_RADIUS = 52;
  const ORBIT_SPEED = 3.6;
  const TICK = 1 / 20;
  const PLAYER_COLOURS = ["#2fd0ff", "#ff4fd8", "#ffc13b", "#7dff5a", "#a47bff", "#ff5d6c", "#c8f4ff", "#ff8a2a"];
  const ENEMY_RADII = [12, 9, 21, 13, 17, 7, 42];

  const playerColour = (slot) => PLAYER_COLOURS[(Math.max(1, slot) - 1) % PLAYER_COLOURS.length];
  const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
  const speedOf = (upgrades) => PLAYER_SPEED * (1 + 0.1 * (upgrades?.speed || 0));
  const dashCooldown = (upgrades) => DASH_COOLDOWN_TICKS - 10 * (upgrades?.dash || 0);

  // Mirrors swarmwatch_rules.step_player; keep the order of operations.
  function stepPlayer(x, y, mx, my, speed, dt) {
    const length = Math.sqrt(mx * mx + my * my);
    if (length > 1) { mx /= length; my /= length; }
    x = clamp(x + mx * speed * dt, PLAYER_RADIUS, WIDTH - PLAYER_RADIUS);
    y = clamp(y + my * speed * dt, PLAYER_RADIUS, HEIGHT - PLAYER_RADIUS);
    return [x, y];
  }

  function parseSnapshot(data, time) {
    const enemies = new Map((data.e || []).map(([id, kind, x, y, hp]) => [id, { kind, x, y, hp: hp / 100 }]));
    const players = new Map((data.p || []).map(([slot, x, y, aim, seq, hp, down, revive, dash, cooldown, kills, revives]) => [
      slot, { x: x / 10, y: y / 10, aim: aim / 100, seq, hp, down: Boolean(down), revive: revive / 100, dash, cooldown, kills, revives },
    ]));
    const moving = (list) => (list || []).map(([id, x, y, vx, vy, slot]) => ({ id, x, y, vx, vy, slot }));

    const turrets = (data.t || []).map(([id, kind, x, y, slot]) => ({ id, kind, x, y, slot }));
    return { time, tick: data.tick, enemies, players, shots: moving(data.s), orbs: moving(data.o), turrets };
  }

  function lerpAngle(a, b, t) {
    const delta = ((b - a + Math.PI) % (Math.PI * 2) + Math.PI * 2) % (Math.PI * 2) - Math.PI;
    return a + delta * t;
  }

  // The picture at `time`, between the two snapshots around it.
  function sample(buffer, time, field) {
    if (!buffer.length) return new Map();
    let older = buffer[0], newer = buffer[buffer.length - 1];
    for (let i = buffer.length - 1; i > 0; i -= 1) {
      if (buffer[i - 1].time <= time) { older = buffer[i - 1]; newer = buffer[i]; break; }
    }
    const span = newer.time - older.time;
    const t = span > 0 ? clamp((time - older.time) / span, 0, 1) : 1;
    const out = new Map();
    for (const [id, b] of newer[field]) {
      const a = older[field].get(id) || b;
      const item = { ...b, x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t };
      if (field === "players") item.aim = lerpAngle(a.aim, b.aim, t);
      out.set(id, item);
    }
    return out;
  }

  // Shots and orbs fly straight: placed from the newest report by their speed.
  function flying(item, seconds) {
    const dt = clamp(seconds, -0.15, 0.2);
    return [item.x + item.vx * dt, item.y + item.vy * dt];
  }

  // ---- painting (all around 0, 0) ----
  const circle = (g, x, y, r) => { g.beginPath(); g.arc(x, y, r, 0, Math.PI * 2); g.fill(); };
  function polygon(g, points) {
    g.beginPath();
    points.forEach(([x, y], index) => (index ? g.lineTo(x, y) : g.moveTo(x, y)));
    g.closePath();
    g.fill();
  }
  const ring = (count, radius, turn = 0) => Array.from({ length: count }, (_value, index) => {
    const a = turn + (index / count) * Math.PI * 2;
    return [Math.cos(a) * radius, Math.sin(a) * radius];
  });

  const LOOKS = ["#6fe04a", "#ff9b2f", "#8f97ad", "#c35bff", "#2fe0c2", "#2fe0c2", "#ff3b52"];
  const KIDS_LOOKS = ["#9be67a", "#ffc46b", "#b7c4e8", "#e2a6ff", "#8ff0de", "#8ff0de", "#ff9db0"];

  // A creature looks to the right (angle 0); the window turns the picture.
  function paintCreature(g, kind, kids) {
    const r = ENEMY_RADII[kind] || ENEMY_RADII[0];
    const colour = (kids ? KIDS_LOOKS : LOOKS)[kind] || LOOKS[0];
    g.shadowColor = colour;
    g.shadowBlur = kids ? 6 : 10;
    g.fillStyle = colour;
    if (kids) {
      circle(g, 0, 0, r);
      g.shadowBlur = 0;
      g.fillStyle = "rgba(255,255,255,0.45)";
      circle(g, -r * 0.35, -r * 0.4, r * 0.28);
      for (const side of [-1, 1]) {
        g.fillStyle = "#ffffff";
        circle(g, r * 0.32, side * r * 0.34, r * 0.24);
        g.fillStyle = "#24304a";
        circle(g, r * 0.4, side * r * 0.34, r * 0.12);
      }
      g.strokeStyle = "#24304a";
      g.lineWidth = Math.max(1, r * 0.09);
      g.beginPath();
      g.arc(r * 0.45, 0, r * 0.3, -0.9, 0.9);
      g.stroke();
      return;
    }
    if (kind === 1) polygon(g, [[r * 1.5, 0], [-r, -r], [-r * 0.4, 0], [-r, r]]);
    else if (kind === 2) polygon(g, ring(6, r * 1.1));
    else if (kind === 6) polygon(g, ring(20, 1).map(([x, y], i) => [x * r * (i % 2 ? 1.3 : 0.95), y * r * (i % 2 ? 1.3 : 0.95)]));
    else if (kind === 4) { circle(g, -r * 0.3, -r * 0.35, r * 0.7); circle(g, -r * 0.3, r * 0.35, r * 0.7); circle(g, r * 0.3, 0, r * 0.7); }
    else circle(g, 0, 0, r);
    g.shadowBlur = 0;
    // Legs for the crawlers, a mouth for the spitter, a dark core for the rest.
    g.strokeStyle = colour;
    g.lineWidth = 2;
    if (kind === 0 || kind === 5) {
      for (const [x, y] of ring(6, r * 1.45, Math.PI / 6)) { g.beginPath(); g.moveTo(x * 0.6, y * 0.6); g.lineTo(x, y); g.stroke(); }
    }
    g.fillStyle = "rgba(6,10,18,0.6)";
    circle(g, -r * 0.15, 0, r * 0.55);
    if (kind === 3) circle(g, r * 0.75, 0, r * 0.35);
    g.fillStyle = kind === 6 ? "#ffd24a" : "#ff4040";
    for (const side of [-1, 1]) circle(g, r * 0.42, side * r * 0.3, Math.max(1.6, r * 0.13));
  }

  // The player looks to the right; the blaster (or bubble wand) points ahead.
  function paintPlayer(g, colour, kids, own) {
    const r = PLAYER_RADIUS;
    g.shadowColor = colour;
    g.shadowBlur = own ? 20 : 12;
    g.fillStyle = colour;
    if (kids) {
      g.fillRect(r * 0.6, 3, r * 0.9, 4);
      g.strokeStyle = colour;
      g.lineWidth = 3;
      g.beginPath();
      g.arc(r * 1.75, 5, 5, 0, Math.PI * 2);
      g.stroke();
    } else {
      g.fillRect(r * 0.5, 2, r * 1.25, 6);
    }
    circle(g, 0, 0, r);
    g.shadowBlur = 0;
    g.fillStyle = "rgba(5,10,20,0.55)";
    circle(g, 0, 0, r * 0.66);
    g.fillStyle = "#e9fbff";
    g.fillRect(r * 0.2, -r * 0.5, r * 0.3, r);
    if (own) {
      g.strokeStyle = "#ffffff";
      g.lineWidth = 2;
      g.beginPath();
      g.arc(0, 0, r, 0, Math.PI * 2);
      g.stroke();
    }
  }

  function paintShot(g, colour, kids) {
    g.shadowColor = colour;
    g.shadowBlur = 8;
    if (kids) {
      g.fillStyle = "rgba(190,235,255,0.35)";
      circle(g, 0, 0, 6);
      g.strokeStyle = colour;
      g.lineWidth = 1.5;
      g.beginPath();
      g.arc(0, 0, 6, 0, Math.PI * 2);
      g.stroke();
      g.fillStyle = "#ffffff";
      circle(g, -2, -2, 1.5);
      return;
    }
    g.fillStyle = colour;
    g.fillRect(-9, -2.5, 16, 5);
    g.fillStyle = "#ffffff";
    g.fillRect(-2, -1.5, 8, 3);
  }

  function paintOrb(g, kids) {
    const colour = kids ? "#ffd94d" : "#ff4fd8";
    g.shadowColor = colour;
    g.shadowBlur = 12;
    g.fillStyle = colour;
    if (kids) polygon(g, ring(10, 1).map(([x, y], i) => [x * (i % 2 ? 3 : 7), y * (i % 2 ? 3 : 7)]));
    else circle(g, 0, 0, 5);
    g.shadowBlur = 0;
    g.fillStyle = "#ffffff";
    circle(g, 0, 0, 2);
  }

  const api = {
    WIDTH, HEIGHT, PLAYER_RADIUS, PLAYER_SPEED, PLAYER_HP, DASH_FACTOR, DASH_TICKS, DASH_COOLDOWN_TICKS,
    REVIVE_REACH, ORBIT_RADIUS, ORBIT_SPEED, TICK, PLAYER_COLOURS, ENEMY_RADII, LOOKS, KIDS_LOOKS,
    playerColour, clamp, speedOf, dashCooldown, stepPlayer, parseSnapshot, sample, flying, lerpAngle,
    paintCreature, paintPlayer, paintShot, paintOrb,
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.SwarmwatchCore = api;
})();
