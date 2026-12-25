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
    hydrogen: [0.65, 0.55, 0.95], shield: [0.25, 0.9, 1], warehouse: [0.72, 0.6, 0.42], lab: [0.85, 0.4, 1],
    refinery: [1, 0.75, 0.1], alloyworks: [0.7, 0.8, 0.9], factory: [0.5, 0.62, 0.75], shipyard: [1, 0.3, 0.45],
  };
  // The goods on the rail tubes.
  const GOODS_COLOURS = {
    iron: [0.75, 0.78, 0.85], wood: [0.65, 0.45, 0.25], ore: [0.55, 0.38, 0.28], water: [0.3, 0.65, 1], food: [0.55, 0.9, 0.3],
    alloy: [0.9, 0.95, 1], fuel: [1, 0.55, 0.1], machines: [0.3, 1, 0.8], research: [0.85, 0.4, 1],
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
    for (const [kind, option] of Object.entries(board.options || {})) option.missing = update.locked?.[kind] || [];
    Object.assign(board, { buildings, upgrades: update.upgrades, full: update.full, depot: update.depot });
    return true;
  }

  // ---- the mouse ----------------------------------------------------------------
  // The ray from the camera through a point of the view; nx and ny run from -1 to 1, up is positive.
  function viewRay(eye, target, fovY, aspect, nx, ny) {
    const unit = (v) => { const l = Math.hypot(...v) || 1; return v.map((c) => c / l); };
    const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
    const forward = unit(target.map((c, i) => c - eye[i]));
    const right = unit(cross(forward, [0, 1, 0]));
    const up = cross(right, forward);
    const half = Math.tan(fovY / 2);
    return { origin: eye, dir: unit(forward.map((c, i) => c + right[i] * nx * half * aspect + up[i] * ny * half)) };
  }

  // Distance along the ray to a box, or null.
  function hitBox(ray, min, max) {
    let near = 0, far = Infinity;
    for (let i = 0; i < 3; i += 1) {
      const inverse = 1 / (ray.dir[i] || 1e-9);
      let a = (min[i] - ray.origin[i]) * inverse, b = (max[i] - ray.origin[i]) * inverse;
      if (a > b) [a, b] = [b, a];
      near = Math.max(near, a);
      far = Math.min(far, b);
      if (near > far) return null;
    }
    return near;
  }

  function buildingBox(building, rules) {
    const half = rules.cell / 2;
    const xs = building.parts.map((part) => part[2] * rules.cell), zs = building.parts.map((part) => part[4] * rules.cell);
    const top = Math.max(1, ...building.parts.map((part) => heightOf(part[3], rules) + half));
    return [[building.x + Math.min(...xs) - half, 0, building.z + Math.min(...zs) - half],
      [building.x + Math.max(...xs) + half, top, building.z + Math.max(...zs) + half]];
  }

  // What is under the pointer: an open place for the carried part, the landing
  // pad, a building or else the ground.
  function pick(board, rules, ray, carried = "") {
    let slot = null, thing = null;
    const half = rules.cell / 2;
    for (const building of board.buildings) {
      if (building.project && carried) {
        for (const part of building.parts) {
          if (part[1] !== carried || part[6] || !part[8]) continue;
          const at = partPosition(building, part, rules);
          const distance = hitBox(ray, at.map((v) => v - half), at.map((v) => v + half));
          if (distance !== null && (!slot || distance < slot.distance)) slot = { type: "slot", building: building.id, part: part[0], at, turn: part[5], distance };
        }
      }
      const distance = hitBox(ray, ...buildingBox(building, rules));
      if (distance !== null && (!thing || distance < thing.distance)) thing = { type: "building", building: building.id, distance };
    }
    if (slot) return slot;
    const [x, z] = board.depot || [0, 0];
    const pad = hitBox(ray, [x - 4.5, 0, z - 4.5], [x + 4.5, 2, z + 4.5]);
    if (pad !== null && (!thing || pad < thing.distance)) return { type: "pad", at: [x, 1, z], distance: pad };
    if (thing) return thing;
    if (ray.dir[1] >= -1e-6) return null;
    const distance = -ray.origin[1] / ray.dir[1];
    return { type: "ground", at: [ray.origin[0] + ray.dir[0] * distance, 0, ray.origin[2] + ray.dir[2] * distance], distance };
  }

  // ---- where to go next ---------------------------------------------------------
  // The place a builder should head for: the slot for the carried part, else the pad
  // while one of the own part types is needed, else the nearest building site.
  function nextTarget(board, me, slot, position) {
    if (!me) return null;
    const open = (building) => building.parts.filter((part) => !part[6]);
    const sites = board.buildings.filter((building) => building.project);
    if (!sites.length) return null;
    if (me.carry && slot) return { kind: "slot", at: slot.at };
    if (!me.carry && sites.some((b) => open(b).some((part) => part[8] && me.kinds.includes(part[1])))) {
      const [x, z] = board.depot || [0, 0];
      return { kind: "pad", at: [x, 1, z] };
    }
    const away = (b) => Math.hypot(b.x - position[0], b.z - position[2]);
    const near = sites.reduce((best, b) => (away(b) < away(best) ? b : best));
    return { kind: "site", at: [near.x, 2, near.z] };
  }

  // A world point on the minimap, turned so that the looking direction points up.
  function mapPoint(x, z, yaw, radius, size) {
    const scale = size / 2 / radius, sin = Math.sin(yaw), cos = Math.cos(yaw);
    return [size / 2 + (-x * cos + z * sin) * scale, size / 2 - (x * sin + z * cos) * scale];
  }

  // A solid arrow from `at` along `dir`, about two metres long.
  function pushArrow(out, at, dir, colour, scale = 1, alpha = 1) {
    const unit = (v) => { const l = Math.hypot(...v) || 1; return v.map((c) => c / l); };
    const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
    const forward = unit(dir);
    const side = unit(Math.abs(forward[1]) > 0.99 ? [1, 0, 0] : cross(forward, [0, 1, 0]));
    const up = cross(side, forward);
    const point = (f, s, u) => at.map((c, i) => c + (forward[i] * f + side[i] * s + up[i] * u) * scale);
    const triangle = (a, b, c, normal, shade) => {
      for (const p of [a, b, c]) out.push(...p, ...normal, ...colour.map((v) => v * shade), alpha);
    };
    // Outline seen from above, extruded: head (tip and two wings) and shaft.
    for (const outline of [[[1.1, 0], [0.2, 0.55], [0.2, -0.55]], [[0.2, 0.2], [-0.9, 0.2], [-0.9, -0.2], [0.2, -0.2]]]) {
      const top = outline.map(([f, s]) => point(f, s, 0.14)), bottom = outline.map(([f, s]) => point(f, s, -0.14));
      for (let i = 1; i + 1 < outline.length; i += 1) {
        triangle(top[0], top[i], top[i + 1], up, 1);
        triangle(bottom[0], bottom[i + 1], bottom[i], up.map((v) => -v), 0.8);
      }
      outline.forEach((_, i) => {
        const j = (i + 1) % outline.length;
        const normal = unit(cross(up, top[j].map((c, k) => c - top[i][k])));
        triangle(top[i], top[j], bottom[j], normal, 0.9);
        triangle(top[i], bottom[j], bottom[i], normal, 0.9);
      });
    }
  }

  // ---- rail tubes ---------------------------------------------------------------
  // The corner points from a building to the central terminal: along x, then along z, per tube.
  function tubePath(tubes, places, hub, from) {
    const points = [];
    let node = from;
    for (let step = 0; step <= tubes.length && node !== 0; step += 1) {
      const tube = tubes.find((item) => item[0] === node);
      const start = places.get(node), end = tube && (tube[1] === 0 ? hub : places.get(tube[1]));
      if (!start || !end) return [];
      if (!points.length) points.push(start);
      points.push([end[0], start[1]], end);
      node = tube[1];
    }
    return points;
  }

  const pathLength = (points) => points.slice(1).reduce((sum, point, i) => sum + Math.hypot(point[0] - points[i][0], point[1] - points[i][1]), 0);

  // The point `distance` metres along the path.
  function alongPath(points, distance) {
    for (let i = 1; i < points.length; i += 1) {
      const a = points[i - 1], b = points[i], length = Math.hypot(b[0] - a[0], b[1] - a[1]);
      if (distance <= length || i === points.length - 1) {
        const share = length ? Math.max(0, Math.min(1, distance / length)) : 0;
        return [a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share];
      }
      distance -= length;
    }
    return points[0] || [0, 0];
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
      case "warehouse": return [[0, -c * 0.3, 0, c * 0.8, c * 0.4, c * 0.8, trim], [-c * 0.2, c * 0.05, 0, c * 0.35, c * 0.3, c * 0.35, dark], [c * 0.2, c * 0.05, c * 0.15, c * 0.3, c * 0.3, c * 0.3, trim], nose];
      case "lab": return [[0, -c * 0.3, 0, c * 0.7, c * 0.4, c * 0.7, dark], [0, c * 0.05, 0, c * 0.45, c * 0.3, c * 0.45, trim], [c * 0.2, c * 0.38, 0, 0.1, c * 0.35, 0.1, [1, 1, 1]], nose];
      case "refinery": return [[-c * 0.22, -c * 0.05, 0, c * 0.32, c * 0.9, c * 0.32, trim], [c * 0.22, -c * 0.15, 0, c * 0.32, c * 0.7, c * 0.32, trim], [0, c * 0.1, 0, c * 0.6, 0.14, 0.14, dark], nose];
      case "alloyworks": return [[0, -c * 0.25, 0, c * 0.75, c * 0.5, c * 0.65, dark], [-c * 0.2, c * 0.2, 0, 0.3, c * 0.45, 0.3, trim], [c * 0.2, c * 0.25, 0, 0.3, c * 0.55, 0.3, trim], [0, -c * 0.2, -c * 0.34, c * 0.3, c * 0.2, 0.08, [1, 0.5, 0.1]]];
      case "factory": return [[0, -c * 0.25, 0, c * 0.85, c * 0.5, c * 0.7, trim], [-c * 0.2, c * 0.1, 0, c * 0.3, c * 0.2, c * 0.7, dark], [c * 0.2, c * 0.1, 0, c * 0.3, c * 0.2, c * 0.7, dark], nose];
      case "shipyard": return [[0, -c * 0.4, 0, c * 0.95, c * 0.15, c * 0.95, dark], [-c * 0.35, 0, 0, 0.14, c, 0.14, trim], [c * 0.35, 0, 0, 0.14, c, 0.14, trim], [0, c * 0.45, 0, c * 0.85, 0.14, 0.14, trim], nose];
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

  const api = { FLOATS, PART_COLOURS, BUILDING_COLOURS, GOODS_COLOURS, viewRay, hitBox, pick, nextTarget, mapPoint, pushArrow, tubePath, pathLength, alongPath, fly, heightOf, partPosition, findSlot, applyUpdate, partBoxes, turned, pushBox, pushShape, pushAstronaut };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.ColonyCore = api;
})();
