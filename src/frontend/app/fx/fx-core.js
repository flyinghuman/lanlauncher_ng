// HUD effects (LLNG-380): pure helpers shared by the effect engine and the UI layer.
// No DOM access here, so Node can test every decision (see tests/core/test_fx_core.py).
(function (root) {
  "use strict";

  const ACCENTS = {
    cyan: { primary: "#22e6ff", secondary: "#7c5cff", rgb: [34, 230, 255] },
    magenta: { primary: "#ff3df2", secondary: "#3dd6ff", rgb: [255, 61, 242] },
    amber: { primary: "#ffb02e", secondary: "#ff5a36", rgb: [255, 176, 46] },
    lime: { primary: "#9dff3a", secondary: "#22e6c8", rgb: [157, 255, 58] },
    violet: { primary: "#a77bff", secondary: "#ff4fa3", rgb: [167, 123, 255] },
  };

  const DEFAULT_PREFERENCES = {
    effects: "high",
    seasonal: true,
    sounds: true,
    accent: "cyan",
    reduced_motion: false,
    spectrum: true,
    network_graph: true,
    cursor_trail: true,
    gamepad: true,
    boot_sequence: true,
  };

  function preferences(raw) {
    const result = { ...DEFAULT_PREFERENCES };
    if (raw && typeof raw === "object") {
      for (const key of Object.keys(DEFAULT_PREFERENCES)) {
        if (typeof raw[key] === typeof DEFAULT_PREFERENCES[key]) result[key] = raw[key];
      }
    }
    if (!["high", "low", "off"].includes(result.effects)) result.effects = "high";
    if (!ACCENTS[result.accent]) result.accent = "cyan";
    return result;
  }

  // Anonymous Gregorian algorithm (Meeus/Jones/Butcher); month is 0-based like Date.
  function easterSunday(year) {
    const a = year % 19;
    const b = Math.floor(year / 100);
    const c = year % 100;
    const d = Math.floor(b / 4);
    const e = b % 4;
    const f = Math.floor((b + 8) / 25);
    const g = Math.floor((b - f + 1) / 3);
    const h = (19 * a + b - d - g + 15) % 30;
    const i = Math.floor(c / 4);
    const k = c % 4;
    const l = (32 + 2 * e + 2 * i - h - k) % 7;
    const m = Math.floor((a + 11 * h + 22 * l) / 451);
    const month = Math.floor((h + l - 7 * m + 114) / 31) - 1;
    const day = ((h + l - 7 * m + 114) % 31) + 1;
    return { month, day };
  }

  function dayDistance(date, month, day) {
    const target = new Date(date.getFullYear(), month, day);
    const today = new Date(date.getFullYear(), date.getMonth(), date.getDate());
    return Math.round((today - target) / 86400000);
  }

  // Which seasonal decorations apply at a local date and time.
  function seasonalFlags(date) {
    const month = date.getMonth();
    const day = date.getDate();
    const hour = date.getHours();
    const easter = easterSunday(date.getFullYear());
    const easterDistance = dayDistance(date, easter.month, easter.day);
    return {
      snow: month === 11,
      countdown: month === 11 && day === 31,
      // Fireworks from one minute before midnight until 01:00 on New Year's Day.
      fireworks: (month === 11 && day === 31 && hour === 23 && date.getMinutes() >= 59) || (month === 0 && day === 1 && hour < 1),
      halloween: month === 9 && day >= 24,
      easter: easterDistance >= -2 && easterDistance <= 1,
    };
  }

  // Seconds until the next New Year's midnight, only on 31 December.
  function newYearCountdown(date) {
    if (date.getMonth() !== 11 || date.getDate() !== 31) return null;
    const midnight = new Date(date.getFullYear() + 1, 0, 1, 0, 0, 0);
    return Math.max(0, Math.ceil((midnight - date) / 1000));
  }

  function formatCountdown(seconds) {
    const value = Math.max(0, Math.floor(seconds));
    const pad = (n) => String(n).padStart(2, "0");
    return `${pad(Math.floor(value / 3600))}:${pad(Math.floor((value % 3600) / 60))}:${pad(value % 60)}`;
  }

  // How the render loop should run. The launcher sits next to running games, so it
  // stops drawing when the window is hidden or has been unfocused for a while.
  function renderPlan({ prefs, systemReducedMotion = false, hidden = false, unfocusedMs = 0 }) {
    const p = preferences(prefs);
    if (p.effects === "off") return { mode: "off", fps: 0, scale: 0 };
    const scale = p.effects === "low" ? 0.5 : 1;
    if (p.reduced_motion || systemReducedMotion) return { mode: "static", fps: 0, scale };
    if (hidden) return { mode: "paused", fps: 0, scale };
    if (unfocusedMs > 4000) return { mode: "paused", fps: 0, scale };
    if (unfocusedMs > 0) return { mode: "running", fps: 12, scale };
    return { mode: "running", fps: p.effects === "low" ? 30 : 60, scale };
  }

  // Log-spaced bands so bass and treble get a fair share of the bars.
  function spectrumBins(data, count) {
    const length = data ? data.length : 0;
    const bins = new Array(count).fill(0);
    if (!length || count <= 0) return bins;
    const usable = Math.max(2, Math.floor(length * 0.75));
    for (let index = 0; index < count; index += 1) {
      const start = Math.floor(Math.pow(usable, index / count));
      const end = Math.max(start + 1, Math.floor(Math.pow(usable, (index + 1) / count)));
      let sum = 0;
      for (let j = start; j < end && j < length; j += 1) sum += data[j];
      bins[index] = Math.min(1, sum / (end - start) / 255);
    }
    return bins;
  }

  function bassLevel(data) {
    if (!data || !data.length) return 0;
    const count = Math.min(6, data.length);
    let sum = 0;
    for (let index = 0; index < count; index += 1) sum += data[index];
    return sum / count / 255;
  }

  // Visual stand-in for clients that do not play the audio themselves.
  function pseudoSpectrum(timeSeconds, count) {
    const bins = [];
    const beat = Math.pow(Math.max(0, Math.sin(timeSeconds * Math.PI * 2 * 2)), 8);
    for (let index = 0; index < count; index += 1) {
      const x = index / count;
      const wave = 0.5 + 0.5 * Math.sin(timeSeconds * (1.7 + x * 3.1) + index * 0.9);
      const wobble = 0.5 + 0.5 * Math.sin(timeSeconds * 0.63 + index * 2.3);
      const value = (0.18 + 0.5 * wave * wobble) * (1 - x * 0.55) + beat * (1 - x) * 0.35;
      bins.push(Math.max(0, Math.min(1, value)));
    }
    return bins;
  }

  function normalizeSearch(text) {
    return String(text || "")
      .toLowerCase()
      .normalize("NFD")
      .replace(/[̀-ͯ]/g, "")
      .replace(/ß/g, "ss");
  }

  // Every word of the query must appear somewhere in the text.
  function searchMatches(query, text) {
    const words = normalizeSearch(query).split(/\s+/).filter(Boolean);
    if (!words.length) return true;
    const haystack = normalizeSearch(text);
    return words.every((word) => haystack.includes(word));
  }

  // Spatial navigation for gamepads: the closest candidate in the pressed direction,
  // weighting sideways offset higher so movement stays in rows and columns.
  function nextFocusIndex(current, candidates, direction) {
    const cx = current.left + current.width / 2;
    const cy = current.top + current.height / 2;
    let best = -1;
    let bestScore = Infinity;
    candidates.forEach((rect, index) => {
      const x = rect.left + rect.width / 2;
      const y = rect.top + rect.height / 2;
      const dx = x - cx;
      const dy = y - cy;
      let primary;
      let secondary;
      if (direction === "left") [primary, secondary] = [-dx, dy];
      else if (direction === "right") [primary, secondary] = [dx, dy];
      else if (direction === "up") [primary, secondary] = [-dy, dx];
      else [primary, secondary] = [dy, dx];
      if (primary <= 1) return;
      const score = primary + Math.abs(secondary) * 2.5;
      if (score < bestScore) {
        bestScore = score;
        best = index;
      }
    });
    return best;
  }

  // Standard gamepad mapping: left stick or d-pad (buttons 12-15).
  function gamepadDirection(axes, pressed, deadzone = 0.5) {
    const x = axes && axes.length > 0 ? axes[0] : 0;
    const y = axes && axes.length > 1 ? axes[1] : 0;
    if (pressed[12] || y < -deadzone) return "up";
    if (pressed[13] || y > deadzone) return "down";
    if (pressed[14] || x < -deadzone) return "left";
    if (pressed[15] || x > deadzone) return "right";
    return null;
  }

  const GAMEPAD_BUTTONS = { 0: "confirm", 1: "back", 4: "previous-tab", 5: "next-tab", 9: "menu" };

  // Detects games whose install finished since the last catalog render.
  function installTransitions(previous, items) {
    const next = new Map();
    const completed = [];
    for (const item of items || []) {
      const id = String(item.id || "");
      if (!id) continue;
      const stateName = item.installing ? "installing" : item.installed ? "installed" : "missing";
      if (previous && previous.get(id) === "installing" && stateName === "installed") completed.push(item);
      next.set(id, stateName);
    }
    return { next, completed };
  }

  // Average colour of an RGBA buffer ignoring transparent, near-black and near-white
  // pixels, so a cover's glow follows its artwork instead of its frame.
  function averageColor(pixels) {
    let r = 0;
    let g = 0;
    let b = 0;
    let n = 0;
    for (let index = 0; index + 3 < pixels.length; index += 4) {
      const alpha = pixels[index + 3];
      const red = pixels[index];
      const green = pixels[index + 1];
      const blue = pixels[index + 2];
      const max = Math.max(red, green, blue);
      const min = Math.min(red, green, blue);
      if (alpha < 128 || max < 30 || min > 225) continue;
      r += red;
      g += green;
      b += blue;
      n += 1;
    }
    if (!n) return null;
    return [Math.round(r / n), Math.round(g / n), Math.round(b / n)];
  }

  // Network graph positions: self in the centre, others on rings of up to 10.
  function graphLayout(nodes, width, height, timeSeconds) {
    const cx = width * 0.72;
    const cy = height * 0.55;
    const base = Math.min(width, height) * 0.16;
    // The party server is the hub of all connections (LLNG-634); without one, oneself.
    const centre = nodes.find((node) => node.hub) || nodes.find((node) => node.self);
    const others = nodes.filter((node) => node !== centre);
    const placed = centre ? [{ ...centre, x: cx, y: cy }] : [];
    others.forEach((node, index) => {
      const ring = Math.floor(index / 10);
      const inRing = Math.min(10, others.length - ring * 10);
      const angle = (index % 10) / inRing * Math.PI * 2 + timeSeconds * (0.03 + ring * 0.01) * (ring % 2 ? -1 : 1);
      const radius = base * (1 + ring * 0.7);
      placed.push({ ...node, x: cx + Math.cos(angle) * radius * 1.5, y: cy + Math.sin(angle) * radius });
    });
    return placed;
  }

  // Snow pile on top of an element: a flake adds to one column, and a column that
  // stands much higher than a neighbour slides over, so drifts stay rounded.
  // The outer columns hold less, as snow falls off the edges.
  function depositSnow(heights, column, amount, max) {
    const count = heights.length;
    if (!count || column < 0 || column >= count) return;
    const limit = (index) => (index === 0 || index === count - 1 ? max * 0.35 : index === 1 || index === count - 2 ? max * 0.7 : max);
    heights[column] = Math.min(limit(column), heights[column] + amount);
    // Let the excess cascade outwards until no step is steeper than 2.5 px.
    for (let pass = 0; pass < 6; pass += 1) {
      let movedAny = false;
      for (const direction of [-1, 1]) {
        for (let index = column; index + direction >= 0 && index + direction < count; index += direction) {
          const next = index + direction;
          const excess = heights[index] - heights[next] - 2.5;
          if (excess <= 0) break;
          const moved = Math.min(excess / 2, limit(next) - heights[next]);
          if (moved <= 0) break;
          heights[index] -= moved;
          heights[next] += moved;
          movedAny = true;
        }
      }
      if (!movedAny) break;
    }
  }

  const api = {
    ACCENTS,
    DEFAULT_PREFERENCES,
    GAMEPAD_BUTTONS,
    averageColor,
    bassLevel,
    depositSnow,
    easterSunday,
    formatCountdown,
    gamepadDirection,
    graphLayout,
    installTransitions,
    newYearCountdown,
    nextFocusIndex,
    preferences,
    pseudoSpectrum,
    renderPlan,
    searchMatches,
    seasonalFlags,
    spectrumBins,
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.LLNGFxCore = api;
})(typeof self !== "undefined" ? self : this);
