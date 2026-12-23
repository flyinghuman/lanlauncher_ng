// Glowtrail (LLNG-382): matrix maths and geometry for the WebGL view, free of
// the DOM so Node can test it. Grid x maps to world x, grid y to world z, and
// world y points up. Matrices are column-major Float32Arrays as WebGL wants.
(() => {
  const FLOATS_PER_VERTEX = 7; // x, y, z, r, g, b, a
  const WALL_HEIGHT = 1;
  const WALL_HALF = 0.09;
  const WALL_VERTICES = 30;
  const COLOURS = ["#22e5ff", "#ff3df2", "#ffb020", "#7dff3a", "#9a6bff", "#ff4d5e", "#b8f1ff", "#ff7a1a"];
  const DIRECTIONS = [[0, -1], [1, 0], [0, 1], [-1, 0]];

  function rgb(hex) {
    const value = parseInt(String(hex).replace("#", ""), 16);
    return [((value >> 16) & 255) / 255, ((value >> 8) & 255) / 255, (value & 255) / 255];
  }

  const slotColour = (slot) => COLOURS[(Math.max(1, slot) - 1) % COLOURS.length];

  function perspective(fovy, aspect, near, far) {
    const f = 1 / Math.tan(fovy / 2);
    const nf = 1 / (near - far);
    return new Float32Array([f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * nf, -1, 0, 0, 2 * far * near * nf, 0]);
  }

  function lookAt(eye, target, up) {
    let zx = eye[0] - target[0], zy = eye[1] - target[1], zz = eye[2] - target[2];
    let length = Math.hypot(zx, zy, zz) || 1;
    zx /= length; zy /= length; zz /= length;
    let xx = up[1] * zz - up[2] * zy, xy = up[2] * zx - up[0] * zz, xz = up[0] * zy - up[1] * zx;
    length = Math.hypot(xx, xy, xz) || 1;
    xx /= length; xy /= length; xz /= length;
    const yx = zy * xz - zz * xy, yy = zz * xx - zx * xz, yz = zx * xy - zy * xx;
    return new Float32Array([
      xx, yx, zx, 0, xy, yy, zy, 0, xz, yz, zz, 0,
      -(xx * eye[0] + xy * eye[1] + xz * eye[2]),
      -(yx * eye[0] + yy * eye[1] + yz * eye[2]),
      -(zx * eye[0] + zy * eye[1] + zz * eye[2]), 1,
    ]);
  }

  function multiply(a, b) {
    const out = new Float32Array(16);
    for (let col = 0; col < 4; col += 1) {
      for (let row = 0; row < 4; row += 1) {
        let sum = 0;
        for (let k = 0; k < 4; k += 1) sum += a[k * 4 + row] * b[col * 4 + k];
        out[col * 4 + row] = sum;
      }
    }
    return out;
  }

  function transformPoint(m, p) {
    const x = m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12];
    const y = m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13];
    const z = m[2] * p[0] + m[6] * p[1] + m[10] * p[2] + m[14];
    const w = m[3] * p[0] + m[7] * p[1] + m[11] * p[2] + m[15];
    return [x / w, y / w, z / w];
  }

  // Model matrix: rotate around y by yaw, then move to (x, 0, z).
  function placement(x, z, yaw, scale = 1) {
    const c = Math.cos(yaw) * scale, s = Math.sin(yaw) * scale;
    return new Float32Array([c, 0, -s, 0, 0, scale, 0, 0, s, 0, c, 0, x, 0, z, 1]);
  }

  // Heading of a grid direction as a yaw angle (0 = towards -z, i.e. north).
  const yawOf = (direction) => -direction * (Math.PI / 2);

  function angleTowards(from, to, step) {
    let delta = ((to - from + Math.PI) % (Math.PI * 2) + Math.PI * 2) % (Math.PI * 2) - Math.PI;
    if (Math.abs(delta) <= step) return to;
    return from + Math.sign(delta) * step;
  }

  // Eases an angle towards a target (short way round): the remaining gap shrinks
  // by the same share every moment, so the chase camera swings round softly
  // after a turn instead of snapping (LLNG-435). tau is the time for about 63 %.
  function smoothAngle(from, to, seconds, tau) {
    const delta = ((to - from + Math.PI) % (Math.PI * 2) + Math.PI * 2) % (Math.PI * 2) - Math.PI;
    return from + delta * (1 - Math.exp(-Math.max(0, seconds) / tau));
  }

  const cellCentre = (cell) => [cell[0] + 0.5, cell[1] + 0.5];

  function pushQuad(out, a, b, bottom, top, colour, alphaBottom, alphaTop) {
    const [r, g, bl] = colour;
    const v = (p, y, alpha) => out.push(p[0], y, p[1], r, g, bl, alpha);
    v(a, bottom, alphaBottom); v(b, bottom, alphaBottom); v(b, top, alphaTop);
    v(a, bottom, alphaBottom); v(b, top, alphaTop); v(a, top, alphaTop);
  }

  // A glowing wall from point a to point b ([x, z] in world units): a thin box
  // with faint sides, a bright band along the top edge and a bright lid. The
  // thickness keeps it visible from straight behind (chase camera); the ends
  // reach half a thickness further so corners close.
  function pushWall(out, a, b, colour, height = WALL_HEIGHT, half = WALL_HALF) {
    const length = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
    const dx = (b[0] - a[0]) / length, dz = (b[1] - a[1]) / length;
    const nx = -dz * half, nz = dx * half;
    const a0 = [a[0] - dx * half, a[1] - dz * half], b0 = [b[0] + dx * half, b[1] + dz * half];
    const left = [[a0[0] + nx, a0[1] + nz], [b0[0] + nx, b0[1] + nz]];
    const right = [[b0[0] - nx, b0[1] - nz], [a0[0] - nx, a0[1] - nz]];
    for (const [p, q] of [left, right]) {
      pushQuad(out, p, q, 0, height * 0.86, colour, 0.5, 0.18);
      pushQuad(out, p, q, height * 0.86, height, colour, 0.95, 0.95);
    }
    const [r, g, bl] = colour;
    const lid = [left[0], left[1], right[0], right[1]];
    for (const index of [0, 1, 2, 0, 2, 3]) out.push(lid[index][0], height, lid[index][1], r, g, bl, 0.9);
    return WALL_VERTICES;
  }

  // Walls for trail[from..to] (cell indices, inclusive end), one per step.
  function trailWalls(trail, from, to, colour) {
    const out = [];
    for (let index = Math.max(1, from); index <= Math.min(to, trail.length - 1); index += 1) {
      pushWall(out, cellCentre(trail[index - 1]), cellCentre(trail[index]), colour);
    }
    return out;
  }

  function borderWalls(size) {
    const out = [];
    const colour = rgb("#9fefff");
    const corners = [[0, 0], [size, 0], [size, size], [0, size], [0, 0]];
    for (let index = 1; index < corners.length; index += 1) pushWall(out, corners[index - 1], corners[index], colour, 1.6);
    return out;
  }

  // A small box for a bike, pointing towards -z, centred on the origin.
  function bikeBox(colour) {
    const out = [];
    const [r, g, b] = colour;
    const L = 0.48, W = 0.2, H = 0.42;
    const faces = [
      [[-W, 0, -L], [W, 0, -L], [W, H, -L], [-W, H, -L], 1.0],
      [[W, 0, L], [-W, 0, L], [-W, H, L], [W, H, L], 0.45],
      [[-W, H, -L], [W, H, -L], [W, H, L], [-W, H, L], 0.85],
      [[-W, 0, L], [-W, 0, -L], [-W, H, -L], [-W, H, L], 0.6],
      [[W, 0, -L], [W, 0, L], [W, H, L], [W, H, -L], 0.6],
    ];
    for (const [p0, p1, p2, p3, light] of faces) {
      for (const p of [p0, p1, p2, p0, p2, p3]) out.push(p[0], p[1], p[2], r * light, g * light, b * light, 1);
    }
    return out;
  }

  // Where to draw a bike between two ticks: t = 0 at the previous cell, 1 at the current one.
  function interpolate(previous, current, t) {
    const clamped = Math.max(0, Math.min(1, t));
    const a = cellCentre(previous), b = cellCentre(current);
    return [a[0] + (b[0] - a[0]) * clamped, a[1] + (b[1] - a[1]) * clamped];
  }

  // Chase camera behind the bike, or a tilted view of the whole arena.
  // Top-down looks straight down on the whole arena with north up; looking
  // straight down needs another up vector than the other modes.
  const TOP_FOV = 0.9;

  function camera(mode, head, yaw, size) {
    if (mode === "top") {
      const centre = size / 2;
      const height = (size / 2) / Math.tan(TOP_FOV / 2) * 1.1;
      return { eye: [centre, height, centre], target: [centre, 0, centre], up: [0, 0, -1], fov: TOP_FOV };
    }
    if (mode === "overview" || !head) {
      const centre = size / 2;
      return { eye: [centre, size * 0.92, centre + size * 0.62], target: [centre, 0, centre + size * 0.06] };
    }
    const fx = -Math.sin(yaw), fz = -Math.cos(yaw);
    return {
      eye: [head[0] - fx * 7, 4.2, head[1] - fz * 7],
      target: [head[0] + fx * 5, 0.4, head[1] + fz * 5],
    };
  }

  // Relative turn for a key, from the rider's point of view.
  function turnFor(key) {
    const lower = String(key || "").toLowerCase();
    if (lower === "arrowleft" || lower === "a") return "left";
    if (lower === "arrowright" || lower === "d") return "right";
    return "";
  }

  // The direction on the map a key stands for (north, east, south, west), or -1.
  function headingFor(key) {
    const lower = String(key || "").toLowerCase();
    return [["arrowup", "w"], ["arrowright", "d"], ["arrowdown", "s"], ["arrowleft", "a"]].findIndex((keys) => keys.includes(lower));
  }

  const api = {
    FLOATS_PER_VERTEX, WALL_VERTICES, COLOURS, DIRECTIONS, rgb, slotColour, perspective, lookAt, multiply, transformPoint, placement,
    yawOf, angleTowards, smoothAngle, cellCentre, pushWall, trailWalls, borderWalls, bikeBox, interpolate, camera, turnFor, headingFor,
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.GlowtrailGL = api;
})();
