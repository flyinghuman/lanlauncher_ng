// Space Engineer (LLNG-610): flying, picking the right slot and the shapes of
// everything, free of the DOM so Node can test it. World y points up; turn 0
// faces -z and every further turn goes a quarter clockwise, as on the server.
(() => {
  const GRAVITY = 1.6;       // a small planet
  const THRUST_UP = 9;
  const THRUST_DOWN = 6;
  const THRUST_SIDE = 16;
  const DRAG = 1.9;
  const FLOATS = 10;         // position, normal, rgba

  const PART_COLOURS = {
    foundation: [0.55, 0.56, 0.6], frame: [0.95, 0.72, 0.2], wall: [0.82, 0.85, 0.9],
    window: [0.82, 0.85, 0.9], roof: [0.85, 0.38, 0.28], module: [0.3, 0.75, 0.8],
  };
  // Each building has its own trim, so the colony can be read from above.
  const BUILDING_COLOURS = {
    habitat: [0.95, 0.55, 0.3], canteen: [0.9, 0.35, 0.55], icewell: [0.45, 0.8, 1], oxygen: [0.5, 0.95, 0.85],
    farm: [0.45, 0.8, 0.3], forest: [0.2, 0.55, 0.25], mine: [0.6, 0.45, 0.3], smelter: [1, 0.45, 0.15],
    solar: [0.2, 0.35, 0.85], wind: [0.92, 0.94, 0.98], geothermal: [0.8, 0.25, 0.2], battery: [0.95, 0.85, 0.25],
    hydrogen: [0.65, 0.55, 0.95], shield: [0.25, 0.9, 1],
  };

  // Velocity and position after one step of the jetpack; keys are -1, 0 or 1.
  function fly(body, keys, cameraYaw, seconds, rules) {
    const forward = [Math.sin(cameraYaw), Math.cos(cameraYaw)];
    const right = [-forward[1], forward[0]];
    let x = forward[0] * keys.forward + right[0] * keys.side;
    let z = forward[1] * keys.forward + right[1] * keys.side;
    const length = Math.hypot(x, z);
    if (length > 0) { x /= length; z /= length; body.yaw = Math.atan2(x, z); }
    const damping = Math.exp(-DRAG * seconds);
    body.vx = body.vx * damping + x * THRUST_SIDE * seconds;
    body.vz = body.vz * damping + z * THRUST_SIDE * seconds;
    const lift = keys.lift > 0 ? THRUST_UP : keys.lift < 0 ? -THRUST_DOWN : 0;
    body.vy = body.vy * damping + (lift - GRAVITY) * seconds;
    const speed = Math.hypot(body.vx, body.vy, body.vz);
    const top = rules.max_speed * 0.8;
    if (speed > top) { body.vx *= top / speed; body.vy *= top / speed; body.vz *= top / speed; }
    body.x = Math.max(-rules.half, Math.min(rules.half, body.x + body.vx * seconds));
    body.y += body.vy * seconds;
    body.z = Math.max(-rules.half, Math.min(rules.half, body.z + body.vz * seconds));
    if (body.y < 1) { body.y = 1; body.vy = 0; }
    if (body.y > rules.top) { body.y = rules.top; body.vy = 0; }
    return body;
  }

  const heightOf = (level, rules) => (level === 0 ? rules.plinth / 2 : rules.plinth + (level - 0.5) * rules.cell);

  // A part as the server sends it: [id, kind, x, y, z, turn, done, tier, placeable].
  function partPosition(building, part, rules) {
    return [building.x + part[2] * rules.cell, heightOf(part[3], rules), building.z + part[4] * rules.cell];
  }

  // The open slot a builder holding `kind` would use: the nearest one within reach,
  // one that fits the turn first. Without reach: simply the nearest (the guide).
  function findSlot(board, kind, turn, position, rules, reach = rules.reach) {
    let best = null;
    for (const building of board.buildings) {
      if (!building.project) continue;
      for (const part of building.parts) {
        if (part[1] !== kind || part[6] || !part[8]) continue;
        const at = partPosition(building, part, rules);
        const distance = Math.hypot(at[0] - position[0], at[1] - position[1], at[2] - position[2]);
        if (distance > reach) continue;
        const fits = !rules.turning.includes(kind) || part[5] === turn;
        const score = distance + (fits || reach === Infinity ? 0 : 100);
        if (!best || score < best.score) best = { building: building.id, part: part[0], fits, at, turn: part[5], distance, score };
      }
    }
    return best;
  }

  // Applies the server's short update to the board. False when shapes changed
  // (a new or grown building), so the whole state has to be read again.
  function applyUpdate(board, update) {
    const known = new Map(board.buildings.map((building) => [building.id, building]));
    const buildings = [];
    for (const [id, level, project, damaged, count, digits] of update.buildings) {
      const building = known.get(id);
      if (!building || building.parts.length !== count) return false;
      Object.assign(building, { level, project, damaged });
      building.parts.forEach((part, index) => {
        part[6] = !digits || digits[index] === "1";
        part[8] = !digits || digits[index] !== "0";
      });
      buildings.push(building);
    }
    Object.assign(board, { buildings, options: update.options, upgrades: update.upgrades, full: update.full });
    return true;
  }

  // ---- shapes: boxes of [x, y, z, width, height, depth, colour] around the cell centre ----
  function partBoxes(kind, building, rules) {
    const c = rules.cell, base = PART_COLOURS[kind], trim = BUILDING_COLOURS[building] || base;
    const dark = base.map((v) => v * 0.55);
    switch (kind) {
      case "foundation":
        return [[0, 0, 0, c, rules.plinth, c, base], [0, rules.plinth / 2, 0, c * 0.8, 0.04, c * 0.8, dark]];
      case "frame":
        return [-1, 1].flatMap((sx) => [-1, 1].map((sz) => [sx * c * 0.42, 0, sz * c * 0.42, 0.2, c, 0.2, base]))
          .concat([[0, c * 0.46, 0, c, 0.16, c, trim]]);
      case "wall":
        return [[0, 0, -c * 0.4, c, c, 0.22, base], [0, -c * 0.18, -c * 0.47, c, 0.3, 0.12, trim], [-c * 0.3, c * 0.25, -c * 0.47, 0.25, 0.25, 0.12, dark]];
      case "window":
        return [[0, c * 0.34, -c * 0.4, c, c * 0.32, 0.22, base], [0, -c * 0.34, -c * 0.4, c, c * 0.32, 0.22, base],
          [0, 0, -c * 0.42, c * 0.86, c * 0.36, 0.1, [0.45, 0.85, 1]], [0, 0, -c * 0.47, 0.1, c * 0.36, 0.1, trim]];
      case "roof":
        return [[0, -c * 0.4, 0, c, 0.22, c, base], [0, -c * 0.24, -c * 0.2, c * 0.9, 0.16, c * 0.5, base], [0, -c * 0.08, -c * 0.32, c * 0.8, 0.2, 0.22, trim]];
      default: // module: what the building is for, with a nose that shows the front
        return moduleBoxes(building, c, trim, dark);
    }
  }

  function moduleBoxes(building, c, trim, dark) {
    const nose = [0, -c * 0.38, -c * 0.45, 0.3, 0.2, 0.3, [1, 1, 1]];
    switch (building) {
      case "solar": return [[0, -c * 0.3, 0, c * 0.9, 0.1, c * 0.9, trim], [0, -c * 0.45, 0, 0.2, c * 0.2, 0.2, dark], nose];
      case "wind": return [[0, 0, 0, 0.22, c, 0.22, trim], [0, c * 0.45, -0.2, c * 1.3, 0.16, 0.08, trim], [0, c * 0.45, -0.2, 0.16, c * 1.3, 0.08, trim], nose];
      case "farm": return [[-c * 0.25, -c * 0.3, 0, 0.3, 0.45, c * 0.8, trim], [c * 0.25, -c * 0.3, 0, 0.3, 0.45, c * 0.8, trim], [0, -c * 0.46, 0, c * 0.95, 0.1, c * 0.95, [0.4, 0.28, 0.18]], nose];
      case "forest": return [[0, -c * 0.25, 0, 0.25, c * 0.5, 0.25, [0.45, 0.3, 0.18]], [0, c * 0.1, 0, c * 0.6, c * 0.35, c * 0.6, trim], [0, c * 0.36, 0, c * 0.35, c * 0.25, c * 0.35, trim], nose];
      case "shield": return [[0, -c * 0.25, 0, c * 0.5, c * 0.5, c * 0.5, dark], [0, c * 0.15, 0, c * 0.3, c * 0.3, c * 0.3, trim], [0, c * 0.4, 0, 0.1, c * 0.3, 0.1, trim], nose];
      default: return [[0, -c * 0.22, 0, c * 0.6, c * 0.56, c * 0.6, trim], [c * 0.15, c * 0.18, 0, 0.3, c * 0.3, 0.3, dark], nose];
    }
  }

  function turned(x, z, turn) {
    for (let step = 0; step < (turn & 3); step += 1) [x, z] = [-z, x];
    return [x, z];
  }

  const FACES = [
    [[0, 0, -1], [[1, 0, 0], [0, 0, 0], [0, 1, 0], [1, 1, 0]]], [[0, 0, 1], [[0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]]],
    [[-1, 0, 0], [[0, 0, 0], [0, 0, 1], [0, 1, 1], [0, 1, 0]]], [[1, 0, 0], [[1, 0, 1], [1, 0, 0], [1, 1, 0], [1, 1, 1]]],
    [[0, 1, 0], [[0, 1, 1], [1, 1, 1], [1, 1, 0], [0, 1, 0]]], [[0, -1, 0], [[0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1]]],
  ];

  // Triangles of one box into a plain array.
  function pushBox(out, x, y, z, w, h, d, colour, alpha = 1) {
    for (const [normal, corners] of FACES) {
      for (const index of [0, 1, 2, 0, 2, 3]) {
        const corner = corners[index];
        out.push(x + (corner[0] - 0.5) * w, y + (corner[1] - 0.5) * h, z + (corner[2] - 0.5) * d,
          normal[0], normal[1], normal[2], colour[0], colour[1], colour[2], alpha);
      }
    }
  }

  function pushShape(out, boxes, at, turn, alpha = 1, colour = null, scale = 1) {
    for (const [x, y, z, w, h, d, own] of boxes) {
      const [rx, rz] = turned(x, z, turn);
      const odd = turn & 1;
      pushBox(out, at[0] + rx * scale, at[1] + y * scale, at[2] + rz * scale, (odd ? d : w) * scale, h * scale, (odd ? w : d) * scale, colour || own, alpha);
    }
  }

  // An astronaut, about 1.6 m, looking along yaw (rounded to quarters for the boxes).
  function pushAstronaut(out, at, yaw, colour) {
    const turn = ((Math.round((Math.PI - yaw) / (Math.PI / 2)) % 4) + 4) % 4;
    pushShape(out, [
      [0, 0, 0, 0.6, 0.7, 0.4, [0.95, 0.96, 0.98]], [0, 0.6, 0, 0.5, 0.45, 0.5, [0.95, 0.96, 0.98]],
      [0, 0.6, -0.24, 0.36, 0.24, 0.08, colour], [0, 0.05, 0.3, 0.45, 0.55, 0.22, colour],
      [-0.18, -0.55, 0, 0.22, 0.45, 0.26, [0.75, 0.77, 0.8]], [0.18, -0.55, 0, 0.22, 0.45, 0.26, [0.75, 0.77, 0.8]],
      [-0.4, 0.02, 0, 0.16, 0.55, 0.2, colour], [0.4, 0.02, 0, 0.16, 0.55, 0.2, colour],
    ], at, turn);
  }

  const api = { FLOATS, PART_COLOURS, BUILDING_COLOURS, fly, heightOf, partPosition, findSlot, applyUpdate, partBoxes, turned, pushBox, pushShape, pushAstronaut };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.ColonyCore = api;
})();
