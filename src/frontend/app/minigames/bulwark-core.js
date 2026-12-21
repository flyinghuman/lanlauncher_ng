// Bulwark (LLNG-436): everything of the window part that needs no DOM, so Node
// can test it: the mirrored avatar movement, the camera and the mouse ray,
// snapshot interpolation and the models. World x is the map's x, world z the
// map's y, world y points up. Models are lists of parts (primitive, offset,
// size, colour); the renderer draws every primitive instanced.
(() => {
  const WIDTH = 32;
  const HEIGHT = 24;
  const AVATAR_SPEED = 4.5;
  const AVATAR_RADIUS = 0.3;
  const JUMP_TICKS = 12;
  const JUMP_SECONDS = JUMP_TICKS / 20;
  const ZOOM_MIN = 0.45;
  const ZOOM_MAX = 2.5;
  const FOV = 0.8;
  const BOX_FLIGHT_TICKS = 24;
  const PLAYER_COLOURS = ["#2fd0ff", "#ff4fd8", "#ffc13b", "#7dff5a", "#a47bff", "#ff5d6c", "#c8f4ff", "#ff8a2a"];

  function rgb(hex) {
    const value = parseInt(String(hex).replace("#", ""), 16);
    return [((value >> 16) & 255) / 255, ((value >> 8) & 255) / 255, (value & 255) / 255];
  }

  const playerColour = (slot) => PLAYER_COLOURS[(Math.max(1, slot) - 1) % PLAYER_COLOURS.length];
  const cellKey = (x, y) => y * WIDTH + x;
  const CORE_BLOCKED = new Set([[15, 11], [16, 11], [15, 12], [16, 12]].map(([x, y]) => cellKey(x, y)));

  // ---- movement (mirrors bulwark_rules.py; keep the order of operations) ----
  function collides(x, y, blocked) {
    const r = AVATAR_RADIUS;
    if (x - r < 0 || y - r < 0 || x + r > WIDTH || y + r > HEIGHT) return true;
    for (let cy = Math.floor(y - r); cy <= Math.floor(y + r); cy += 1) {
      for (let cx = Math.floor(x - r); cx <= Math.floor(x + r); cx += 1) {
        if (blocked.has(cellKey(cx, cy))) return true;
      }
    }
    return false;
  }

  function stepAvatar(x, y, mx, my, dt, blocked) {
    const length = Math.sqrt(mx * mx + my * my);
    if (length > 1) { mx /= length; my /= length; }
    // Whoever landed on a wall can walk off it: what is under the feet does not block.
    if (collides(x, y, blocked)) {
      const r = AVATAR_RADIUS;
      blocked = new Set(blocked);
      for (let cy = Math.floor(y - r); cy <= Math.floor(y + r); cy += 1) {
        for (let cx = Math.floor(x - r); cx <= Math.floor(x + r); cx += 1) blocked.delete(cellKey(cx, cy));
      }
    }
    const nx = x + mx * AVATAR_SPEED * dt;
    if (!collides(nx, y, blocked)) x = nx;
    const ny = y + my * AVATAR_SPEED * dt;
    if (!collides(x, ny, blocked)) y = ny;
    return [x, y];
  }

  // How high a jumper is, `left` seconds before landing.
  const jumpHeight = (left) => (left > 0 ? 1.3 * Math.sin(Math.PI * Math.min(1, left / JUMP_SECONDS)) : 0);
  const clampZoom = (zoom) => Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, zoom));

  // ---- camera and mouse ----
  // The camera never turns, so "up" on the keyboard is always north on the map.
  // zoom above 1 looks from further out.
  function camera(mode, focus, aspect, zoom = 1) {
    if (mode === "map" || !focus) {
      // Far enough to see the whole map, also in a narrow window.
      const distance = zoom * Math.max(HEIGHT * 1.35, (WIDTH * 1.34) / (2 * Math.tan(FOV / 2) * aspect));
      return { eye: [WIDTH / 2, distance * 0.86, HEIGHT / 2 + distance * 0.5], target: [WIDTH / 2, 0, HEIGHT / 2 + 0.8], fov: FOV };
    }
    return { eye: [focus[0], 12.5 * zoom, focus[1] - 0.6 + 9.1 * zoom], target: [focus[0], 0, focus[1] - 0.6], fov: FOV };
  }

  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const normalize = (a) => {
    const length = Math.hypot(a[0], a[1], a[2]) || 1;
    return [a[0] / length, a[1] / length, a[2] / length];
  };

  // Where the ray through a screen point (ndc, -1..1, y up) meets the plane at height y.
  function groundPoint(cam, ndcX, ndcY, aspect, height = 0) {
    const forward = normalize(sub(cam.target, cam.eye));
    const right = normalize(cross(forward, [0, 1, 0]));
    const up = cross(right, forward);
    const half = Math.tan(cam.fov / 2);
    const dir = [0, 1, 2].map((i) => forward[i] + right[i] * ndcX * half * aspect + up[i] * ndcY * half);
    if (dir[1] > -1e-6) return null;
    const t = (height - cam.eye[1]) / dir[1];
    return [cam.eye[0] + dir[0] * t, cam.eye[2] + dir[2] * t];
  }

  // ---- snapshots ----
  function parseSnapshot(data, time) {
    const enemies = new Map();
    for (const [id, kind, x, y, hp, slow] of data.e || []) enemies.set(id, { kind, x: x / 20, y: y / 20, hp: hp / 100, slow: Boolean(slow) });
    const players = new Map();
    for (const [slot, x, y, aim, seq, air] of data.p || []) players.set(slot, { x: x / 100, y: y / 100, aim: aim / 100, seq, air: (air || 0) / 20 });
    const boxes = (data.m || []).map(([id, x, y, fromX, fromY, age]) => ({ id, x: x / 20, y: y / 20, from: [fromX / 20, fromY / 20], age }));
    return { time, tick: data.tick, enemies, players, boxes };
  }

  // A mana box on its way from the fallen attacker: [x, height, y].
  function boxPosition(box, ticksSince) {
    const t = Math.min(1, (box.age + ticksSince) / BOX_FLIGHT_TICKS);
    return [box.from[0] + (box.x - box.from[0]) * t, 0.2 + Math.sin(Math.PI * t) * 3, box.from[1] + (box.y - box.from[1]) * t];
  }

  function manaBoxModel(solid, glow, position, time, id) {
    const [x, height, y] = position;
    const bob = height > 0.21 ? 0 : Math.sin(time * 3 + id) * 0.05;
    const turn = time * (height > 0.21 ? 9 : 1) + id;
    placer(solid, x, y, turn)("box", 0, height + 0.08 + bob, 0, 0.34, 0.34, 0.34, [0.35, 0.2, 0.75], 0.55);
    placer(solid, x, y, turn)("box", 0, height + 0.08 + bob, 0, 0.38, 0.09, 0.38, [0.55, 0.9, 1], 0.9);
    placer(glow, x, y, 0)("sphere", 0, height + 0.08 + bob, 0, 0.75, 0.75, 0.75, [0.4, 0.3, 1], 0.22);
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
    const t = span > 0 ? Math.max(0, Math.min(1, (time - older.time) / span)) : 1;
    const out = new Map();
    for (const [id, b] of newer[field]) {
      const a = older[field].get(id) || b;
      const item = { ...b, x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t };
      if (field === "players") item.aim = lerpAngle(a.aim, b.aim, t);
      else item.heading = b.x === a.x && b.y === a.y ? null : Math.atan2(b.y - a.y, b.x - a.x);
      out.set(id, item);
    }
    return out;
  }

  // ---- primitives: interleaved position and normal ----
  function boxMesh() {
    const out = [];
    const faces = [
      [[1, 0, 0], [0, 1, 0], [0, 0, 1]], [[-1, 0, 0], [0, 0, 1], [0, 1, 0]], [[0, 1, 0], [0, 0, 1], [1, 0, 0]],
      [[0, -1, 0], [1, 0, 0], [0, 0, 1]], [[0, 0, 1], [1, 0, 0], [0, 1, 0]], [[0, 0, -1], [0, 1, 0], [1, 0, 0]],
    ];
    for (const [n, u, v] of faces) {
      const corner = (a, b) => out.push(...[0, 1, 2].map((i) => (n[i] + u[i] * a + v[i] * b) / 2), ...n);
      corner(-1, -1); corner(1, -1); corner(1, 1); corner(-1, -1); corner(1, 1); corner(-1, 1);
    }
    return new Float32Array(out);
  }

  // Cylinder of diameter 1 and height 1 around y; top radius 0 makes a cone.
  function coneMesh(top, sides = 10) {
    const out = [];
    const lift = (0.5 - top / 2);
    for (let i = 0; i < sides; i += 1) {
      const a = (i / sides) * Math.PI * 2, b = ((i + 1) / sides) * Math.PI * 2;
      const point = (angle, y, r) => [Math.cos(angle) * r, y, Math.sin(angle) * r];
      const normal = (angle) => normalize([Math.cos(angle), lift, Math.sin(angle)]);
      const vertex = (p, n) => out.push(...p, ...n);
      vertex(point(a, -0.5, 0.5), normal(a)); vertex(point(b, 0.5, top / 2), normal(b)); vertex(point(b, -0.5, 0.5), normal(b));
      vertex(point(a, -0.5, 0.5), normal(a)); vertex(point(a, 0.5, top / 2), normal(a)); vertex(point(b, 0.5, top / 2), normal(b));
      if (top > 0) {
        vertex([0, 0.5, 0], [0, 1, 0]); vertex(point(b, 0.5, top / 2), [0, 1, 0]); vertex(point(a, 0.5, top / 2), [0, 1, 0]);
      }
    }
    return new Float32Array(out);
  }

  function sphereMesh(rings = 7, sides = 10) {
    const out = [];
    const point = (r, s) => {
      const lat = (r / rings) * Math.PI - Math.PI / 2, lon = (s / sides) * Math.PI * 2;
      return [Math.cos(lat) * Math.cos(lon), Math.sin(lat), Math.cos(lat) * Math.sin(lon)];
    };
    const vertex = (n) => out.push(n[0] / 2, n[1] / 2, n[2] / 2, ...n);
    for (let r = 0; r < rings; r += 1) {
      for (let s = 0; s < sides; s += 1) {
        vertex(point(r, s)); vertex(point(r + 1, s + 1)); vertex(point(r, s + 1));
        vertex(point(r, s)); vertex(point(r + 1, s)); vertex(point(r + 1, s + 1));
      }
    }
    return new Float32Array(out);
  }

  // ---- models ----
  // part(list, primitive, forward, up, side, length, height, width, colour, glow)
  // places one primitive relative to a base point that looks along `yaw`.
  function placer(out, x, z, yaw, scale = 1) {
    const c = Math.cos(yaw), s = Math.sin(yaw);
    return (shape, f, u, side, l, h, w, colour, glow = 0, turn = 0) => {
      out[shape].push(
        x + (f * c - side * s) * scale, u * scale, z + (f * s + side * c) * scale,
        l * scale, h * scale, w * scale, yaw + turn, colour[0], colour[1], colour[2], glow,
      );
    };
  }

  const emptyParts = () => ({ box: [], cylinder: [], cone: [], sphere: [] });
  const INSTANCE_FLOATS = 11;

  const STONE = [0.5, 0.48, 0.45], DARK = [0.16, 0.17, 0.2], METAL = [0.55, 0.58, 0.64], WOOD = [0.42, 0.29, 0.17];

  function wallModel(out, x, y, neighbours, level = 1) {
    const part = placer(out, x + 0.5, y + 0.5, 0);
    // Spikes on top from level 2 (they hurt attackers walking along the wall), taller and more at level 3.
    if (level >= 2) {
      const height = level >= 3 ? 0.5 : 0.3;
      for (const [dx, dy] of [[-0.28, -0.28], [-0.28, 0.28], [0.28, -0.28], [0.28, 0.28]]) part("cone", dx, 0.93 + height / 2, dy, 0.14, height, 0.14, level >= 3 ? [1, 0.45, 0.25] : [0.8, 0.8, 0.85], level >= 3 ? 0.4 : 0);
      if (level >= 3) part("cone", 0, 0.93 + 0.4, 0, 0.18, 0.8, 0.18, [1, 0.45, 0.25], 0.5);
    }
    part("box", 0, 0.4, 0, 0.72, 0.8, 0.72, STONE);
    part("box", 0, 0.86, 0, 0.82, 0.14, 0.82, [0.6, 0.58, 0.54]);
    // Arms towards neighbouring walls close the gap.
    for (const [dx, dy] of neighbours) part("box", dx * 0.36, 0.34, dy * 0.36, dx ? 0.3 : 0.5, 0.68, dy ? 0.3 : 0.5, STONE);
  }

  const WATER = [0.3, 0.7, 1];

  // Kids mode (LLNG-475): a water tower and a water balloon thrower instead of gun and cannon.
  function waterTower(out, x, y, kind, level, aim, recoil) {
    const head = placer(out, x + 0.5, y + 0.5, aim);
    const size = 1 + 0.14 * (level - 1);
    if (kind === "gun") {
      for (const [dx, dy] of [[-0.18, -0.18], [-0.18, 0.18], [0.18, -0.18], [0.18, 0.18]]) head("box", dx, 0.78, dy, 0.07, 0.34, 0.07, WOOD);
      head("cylinder", 0, 1.12, 0, 0.56 * size, 0.38 * size, 0.56 * size, WATER, 0.25);
      head("cone", 0, 1.12 + 0.3 * size, 0, 0.62 * size, 0.22, 0.62 * size, [0.9, 0.3, 0.3]);
      head("box", 0.42 - recoil * 0.1, 1.05, 0, 0.4, 0.1, 0.1, METAL);
    } else {
      head("cylinder", 0, 0.74, 0, 0.46 * size, 0.24, 0.46 * size, WOOD);
      head("box", 0.12 - recoil * 0.18, 0.92, 0, 0.6, 0.1, 0.16, METAL);
      head("sphere", 0.42 - recoil * 0.3, 1.08, 0, 0.34 * size, 0.38 * size, 0.34 * size, WATER, 0.35);
    }
  }

  function towerModel(out, x, y, kind, level, colour, aim, recoil, kids = false) {
    const base = placer(out, x + 0.5, y + 0.5, 0);
    base("box", 0, 0.2, 0, 0.9, 0.4, 0.9, STONE);
    base("cylinder", 0, 0.5, 0, 0.66, 0.24, 0.66, DARK);
    for (let i = 0; i < level; i += 1) base("sphere", -0.34 + i * 0.17, 0.46, 0.4, 0.12, 0.12, 0.12, colour, 1);
    if (kids && kind !== "frost") {
      waterTower(out, x, y, kind, level, aim, recoil);
      return;
    }
    const head = placer(out, x + 0.5, y + 0.5, aim);
    const size = 1 + 0.14 * (level - 1);
    if (kind === "gun") {
      head("box", -0.05 - recoil * 0.1, 0.82, 0, 0.42 * size, 0.3 * size, 0.36 * size, METAL);
      for (const side of [-0.09, 0.09]) head("box", 0.35 - recoil * 0.1, 0.86, side * size, 0.52, 0.08, 0.08, DARK);
      head("sphere", 0.1, 1.0, 0, 0.16, 0.16, 0.16, colour, 0.7);
    } else if (kind === "cannon") {
      head("sphere", -0.05, 0.82, 0, 0.56 * size, 0.46 * size, 0.56 * size, METAL);
      head("box", 0.34 - recoil * 0.18, 0.9, 0, 0.66, 0.2 * size, 0.2 * size, DARK);
      head("box", 0.66 - recoil * 0.18, 0.9, 0, 0.1, 0.27 * size, 0.27 * size, colour, 0.3);
    } else if (kind === "mortar") {
      head("cylinder", -0.05, 0.78, 0, 0.6 * size, 0.3 * size, 0.6 * size, METAL);
      head("cylinder", 0.2 - recoil * 0.1, 1.0, 0, 0.3 * size, 0.7 * size, 0.3 * size, DARK);
      head("sphere", 0.2, 1.38, 0, 0.18, 0.18, 0.18, colour, 0.5);
    } else if (kind === "sniper") {
      head("box", -0.1 - recoil * 0.08, 0.84, 0, 0.36 * size, 0.28 * size, 0.28 * size, METAL);
      head("box", 0.5 - recoil * 0.1, 0.9, 0, 0.95, 0.07, 0.07, DARK);
      head("sphere", 0.05, 1.06, 0, 0.14, 0.14, 0.14, colour, 0.8);
    } else if (kind === "flame") {
      head("cylinder", 0, 0.78, 0, 0.5 * size, 0.34 * size, 0.5 * size, DARK);
      head("cylinder", 0.34, 0.86, 0, 0.3, 0.3, 0.3, [0.6, 0.2, 0.1]);
      head("cone", 0.62, 0.88, 0, 0.3, 0.34 + recoil * 0.2, 0.3, colour, 0.9);
    } else if (kind === "tesla") {
      head("cylinder", 0, 0.78, 0, 0.36 * size, 0.5 * size, 0.36 * size, METAL);
      for (let i = 0; i < 3; i += 1) {
        const a = (i / 3) * Math.PI * 2;
        head("box", Math.cos(a) * 0.2, 1.1, Math.sin(a) * 0.2, 0.05, 0.4, 0.05, colour, 0.8);
      }
      head("sphere", 0, 1.38, 0, 0.2 + recoil * 0.1, 0.2 + recoil * 0.1, 0.2 + recoil * 0.1, colour, 1);
    } else if (kind === "storm") {
      head("sphere", 0, 0.9, 0, 0.62 * size, 0.5 * size, 0.62 * size, METAL);
      for (let i = 0; i < 4; i += 1) {
        const a = (i / 4) * Math.PI * 2;
        head("cone", Math.cos(a) * 0.3, 1.25, Math.sin(a) * 0.3, 0.16, 0.45, 0.16, colour, 0.7);
      }
      head("sphere", 0, 1.3, 0, 0.26 + recoil * 0.1, 0.26 + recoil * 0.1, 0.26 + recoil * 0.1, colour, 1);
    } else {
      const ice = [0.55, 0.85, 1];
      head("cone", 0, 1.02, 0, 0.34 * size, 0.8 * size, 0.34 * size, ice, 0.55);
      for (let i = 0; i < 3; i += 1) {
        const a = (i / 3) * Math.PI * 2;
        head("cone", Math.cos(a) * 0.27, 0.78, Math.sin(a) * 0.27, 0.16, 0.42, 0.16, ice, 0.4);
      }
    }
  }

  const ENEMY_LOOKS = [
    { body: [0.38, 0.55, 0.22], eye: [1, 0.85, 0.2], scale: 1 },    // walker
    { body: [0.75, 0.42, 0.12], eye: [1, 0.3, 0.2], scale: 0.85 },  // runner
    { body: [0.34, 0.33, 0.4], eye: [1, 0.15, 0.1], scale: 1.45 },  // brute
    { body: [0.45, 0.2, 0.55], eye: [0.3, 1, 0.9], scale: 0.95 },   // flyer
    { body: [0.55, 0.08, 0.08], eye: [1, 0.9, 0.3], scale: 2.4 },   // boss
  ];

  function enemyModel(out, x, y, kind, yaw, time, slow) {
    const look = ENEMY_LOOKS[kind] || ENEMY_LOOKS[0];
    const body = slow ? look.body.map((v, i) => v * 0.55 + [0.25, 0.4, 0.55][i]) : look.body;
    const part = placer(out, x, y, yaw, look.scale);
    const stride = Math.sin(time * (kind === 1 ? 17 : kind === 2 ? 6 : 10) + x * 3 + y * 5);
    if (kind === 3) {
      const hover = 0.95 + Math.sin(time * 4 + x) * 0.1;
      part("sphere", 0, hover, 0, 0.5, 0.36, 0.42, body);
      for (const side of [-1, 1]) part("box", -0.05, hover + stride * 0.14, side * 0.4, 0.3, 0.05, 0.48, [0.3, 0.12, 0.38]);
      part("sphere", 0.24, hover + 0.04, 0, 0.14, 0.14, 0.2, look.eye, 1);
      return;
    }
    for (const side of [-1, 1]) {
      part("box", stride * side * 0.14, 0.14, side * 0.13, 0.16, 0.28, 0.14, DARK);
      part("box", -stride * side * 0.12 + 0.04, 0.45, side * 0.27, 0.14, 0.3, 0.1, body);
    }
    part(kind === 2 ? "box" : "sphere", 0, 0.48, 0, 0.42, 0.46, 0.44, body);
    part("sphere", 0.1, 0.82, 0, 0.32, 0.3, 0.32, body);
    for (const side of [-0.07, 0.07]) part("sphere", 0.25, 0.84, side, 0.07, 0.07, 0.07, look.eye, 1);
    if (kind === 2 || kind === 4) {
      for (const side of [-1, 1]) part("cone", -0.02, 0.74, side * 0.27, 0.16, 0.3, 0.16, METAL);
    }
    if (kind === 4) {
      for (const side of [-1, 1]) part("cone", 0.08, 1.08, side * 0.14, 0.1, 0.34, 0.1, [0.9, 0.85, 0.7]);
    }
  }

  function avatarModel(out, x, y, yaw, slot, weapon, time, moving, kids = false, lift = 0) {
    const colour = rgb(playerColour(slot));
    const ground = placer(out, x, y, yaw);
    const part = (shape, f, u, ...rest) => ground(shape, f, u + lift, ...rest);
    const stride = moving ? Math.sin(time * 12) : 0;
    for (const side of [-1, 1]) part("box", stride * side * 0.13, 0.17, side * 0.11, 0.15, 0.34, 0.13, DARK);
    part("box", 0, 0.55, 0, 0.26, 0.42, 0.38, colour);
    part("box", -0.17, 0.57, 0, 0.14, 0.3, 0.28, METAL);
    part("sphere", 0.02, 0.92, 0, 0.3, 0.3, 0.3, [0.85, 0.68, 0.55]);
    part("sphere", -0.01, 0.98, 0, 0.34, 0.24, 0.34, colour);
    part("box", 0.13, 0.93, 0, 0.07, 0.07, 0.22, [0.7, 0.95, 1], 0.9);
    if (kids) {
      // A bright water pistol with its tank; bigger ones for the other two.
      const wide = weapon === "launcher" ? 0.2 : weapon === "scatter" ? 0.15 : 0.1;
      part("box", 0.28, 0.55, 0.22, 0.42, wide, wide, [1, 0.75, 0.15]);
      part("sphere", 0.16, 0.66, 0.22, 0.2, 0.2, 0.2, WATER, 0.4);
    } else if (weapon === "rail") {
      part("box", 0.4, 0.58, 0.22, 0.9, 0.07, 0.07, [0.7, 0.8, 1]);
      part("box", 0.1, 0.54, 0.22, 0.26, 0.16, 0.1, METAL);
    } else if (weapon === "burst") {
      part("box", 0.3, 0.56, 0.22, 0.5, 0.1, 0.1, DARK);
      part("box", 0.3, 0.62, 0.22, 0.34, 0.06, 0.12, [1, 0.8, 0.3]);
    } else if (weapon === "flamer") {
      part("cylinder", 0.22, 0.6, 0.22, 0.2, 0.46, 0.2, [0.7, 0.25, 0.1]);
      part("cone", 0.56, 0.6, 0.22, 0.22, 0.2, 0.22, [1, 0.5, 0.1], 0.9);
    } else if (weapon === "arc") {
      part("box", 0.3, 0.56, 0.22, 0.46, 0.1, 0.1, [0.4, 0.4, 0.9]);
      part("sphere", 0.56, 0.56, 0.22, 0.14, 0.14, 0.14, [0.7, 0.7, 1], 0.9);
    } else if (weapon === "launcher") {
      part("cylinder", 0.08, 0.76, 0.24, 0.2, 0.2, 0.2, DARK);
      part("box", 0.22, 0.76, 0.24, 0.6, 0.18, 0.18, METAL);
    } else if (weapon === "scatter") {
      part("box", 0.28, 0.54, 0.22, 0.4, 0.14, 0.18, METAL);
      part("box", 0.08, 0.5, 0.22, 0.18, 0.18, 0.12, WOOD);
    } else {
      part("box", 0.3, 0.56, 0.22, 0.56, 0.09, 0.09, DARK);
      part("box", 0.14, 0.52, 0.22, 0.22, 0.15, 0.1, METAL);
    }
    // A ring of light marks the team colour on the ground.
    for (let i = 0; i < 12; i += 1) {
      const a = (i / 12) * Math.PI * 2 + time;
      ground("box", Math.cos(a) * 0.48, 0.02, Math.sin(a) * 0.48, 0.1, 0.02, 0.1, colour, 1);
    }
  }

  function coreModel(out, health, time) {
    const part = placer(out, 16, 12, 0);
    part("box", 0, 0.14, 0, 1.96, 0.28, 1.96, STONE);
    part("cylinder", 0, 0.38, 0, 1.4, 0.22, 1.4, DARK);
    const colour = [1 - health * 0.75, 0.25 + health * 0.65, 0.3 + health * 0.7];
    const bob = Math.sin(time * 2) * 0.08;
    part("cone", 0, 1.56 + bob, 0, 0.8, 0.8, 0.8, colour, 0.85, time * 0.7);
    part("sphere", 0, 1.08 + bob, 0, 0.8, 0.42, 0.8, colour, 0.85);
    for (let i = 0; i < 4; i += 1) {
      const a = (i / 4) * Math.PI * 2 + Math.PI / 4;
      part("box", Math.cos(a) * 1.05, 0.62, Math.sin(a) * 1.05, 0.22, 0.9, 0.22, STONE);
      part("sphere", Math.cos(a) * 1.05, 1.18, Math.sin(a) * 1.05, 0.2, 0.2, 0.2, colour, 1);
    }
  }

  // The shield as a dome of light: brighter the fuller it is, one ring per level.
  const SHIELD_COLOURS = [[0.25, 0.7, 1], [0.3, 1, 0.8], [0.6, 0.55, 1], [1, 0.8, 0.3], [1, 0.45, 0.85]];

  function shieldModel(out, radius, level, share, time) {
    if (share <= 0) return;
    const colour = SHIELD_COLOURS[Math.max(1, Math.min(5, level)) - 1];
    const part = placer(out, 16, 12, 0);
    part("sphere", 0, 0, 0, radius * 2, radius * 1.5, radius * 2, colour, 0.04 + 0.09 * share);
    for (let ring = 0; ring < level; ring += 1) {
      const height = ring * 0.32;
      const around = radius * Math.sqrt(Math.max(0, 1 - (height / (radius * 0.75)) ** 2));
      for (let i = 0; i < 48; i += 1) {
        const a = (i / 48) * Math.PI * 2 + time * (ring % 2 ? -0.25 : 0.25);
        placer(out, 16 + Math.cos(a) * around, 12 + Math.sin(a) * around, a)(
          "box", 0, height + 0.05, 0, 0.05, 0.05, around * 0.09, colour, 0.25 + 0.55 * share);
      }
    }
  }

  // Trees and rocks around the map, the same in every window.
  function sceneryModel(out) {
    let seed = 7;
    const random = () => { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; };
    for (let i = 0; i < 520; i += 1) {
      const x = -14 + random() * (WIDTH + 28), y = -12 + random() * (HEIGHT + 22);
      if (x > -1.2 && x < WIDTH + 1.2 && y > -1.2 && y < HEIGHT + 1.2) continue;
      const part = placer(out, x, y, random() * 6.3, 0.8 + random() * 0.9);
      if (random() < 0.72) {
        const green = [0.08 + random() * 0.06, 0.24 + random() * 0.14, 0.12];
        part("cylinder", 0, 0.3, 0, 0.22, 0.6, 0.22, WOOD);
        part("cone", 0, 0.98, 0, 1.15, 1.0, 1.15, green);
        part("cone", 0, 1.55, 0, 0.8, 0.85, 0.8, green);
      } else {
        part("sphere", 0, 0.16, 0, 0.8, 0.55, 0.65, [0.36, 0.36, 0.38]);
      }
    }
    // Low palisade around the playing field.
    for (let x = 0; x <= WIDTH; x += 1) {
      for (const y of [-0.3, HEIGHT + 0.3]) placer(out, x, y, 0)("box", 0, 0.22, 0, 0.16, 0.44, 0.16, WOOD);
    }
    for (let y = 0; y <= HEIGHT; y += 1) {
      for (const x of [-0.3, WIDTH + 0.3]) placer(out, x, y, 0)("box", 0, 0.22, 0, 0.16, 0.44, 0.16, WOOD);
    }
  }

  const api = {
    WIDTH, HEIGHT, AVATAR_SPEED, AVATAR_RADIUS, JUMP_TICKS, JUMP_SECONDS, CORE_BLOCKED, jumpHeight, clampZoom, FOV, INSTANCE_FLOATS, PLAYER_COLOURS, rgb, playerColour, cellKey,
    collides, stepAvatar, camera, groundPoint, parseSnapshot, sample, lerpAngle, boxMesh, coneMesh, sphereMesh,
    emptyParts, placer, BOX_FLIGHT_TICKS, boxPosition, manaBoxModel, shieldModel, wallModel, towerModel, enemyModel, avatarModel, coreModel, sceneryModel,
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.BulwarkCore = api;
})();
