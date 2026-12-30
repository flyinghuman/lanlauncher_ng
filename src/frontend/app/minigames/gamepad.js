// Game controller for the minigames (LLNG-522). The games read the keyboard (and the mouse for aiming), so the
// controller is translated into the same events: stick and d-pad become the movement keys of the game, the
// buttons its action keys, the right stick moves the aiming cursor and the trigger fires. The translation is
// pure (tested in Node); the bridge dispatches the events while a round is running and then claims the
// controller from the menu navigation. Select hands the controller back to the menu and takes it again.
(() => {
  const DEAD = 0.45;
  const AIM_DEAD = 0.2;
  // Standard mapping: 0 A, 1 B, 2 X, 3 Y, 4 LB, 5 RB, 6 LT, 7 RT, 8 Select, 9 Start, 12-15 d-pad.
  const ARROWS = { left: "ArrowLeft", right: "ArrowRight", up: "ArrowUp", down: "ArrowDown" };
  const PAUSE = { 9: "p" };

  // move: which directions the stick and d-pad press; repeat: keys that repeat while held (the game steps
  // once per key press); buttons: button -> key; aim: right stick moves the cursor, fire: buttons that press it.
  const PROFILES = {
    rowstorm: { move: ["left", "right", "up", "down"], repeat: ["ArrowLeft", "ArrowRight", "ArrowDown"], buttons: { 0: "ArrowUp", 1: "z", 2: "c", 3: " ", 5: " ", ...PAUSE } },
    glowtrail: { move: ["left", "right", "up", "down"], buttons: { 0: " ", 5: " ", 3: "v", 2: "f", ...PAUSE } },
    pulseball: { move: ["left", "right", "up"], buttons: { 0: "ArrowUp", 1: " ", 2: " ", ...PAUSE } },
    skidfire: { move: ["left", "right", "up", "down"], buttons: { 0: " ", 2: "q", 1: "e", 3: "v", ...PAUSE } },
    arcfall: {
      move: ["left", "right", "up", "down"], repeat: ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"],
      buttons: { 0: " ", 2: "1", 3: "2", 1: "3", 4: "4", 5: "5", ...PAUSE }, shiftButtons: [6],
    },
    // Left stick flies (WASD), A up, B down, X sets, Y turns, LB/RB look around, the triggers take parts.
    turfline: { move: ["left", "right", "up", "down"], buttons: { ...PAUSE } },
    colony: {
      move: ["left", "right", "up", "down"], moveKeys: { left: "a", right: "d", up: "w", down: "s" },
      buttons: { 0: " ", 1: "Shift", 2: "e", 3: "r", 4: "ArrowLeft", 5: "ArrowRight", 6: "1", 7: "2", 8: "x", ...PAUSE },
    },
    swarmwatch: { move: ["left", "right", "up", "down"], buttons: { 0: " ", 2: "1", 3: "2", 1: "3", ...PAUSE }, aim: true, fire: [5, 7] },
    bulwark: {
      move: ["left", "right", "up", "down"], buttons: { 0: " ", 2: "q", 3: "v", 1: "r", 8: "7", 4: "tool", ...PAUSE },
      aim: true, fire: [5, 7],
    },
  };

  // Directions pressed by the left stick or the d-pad.
  function directions(axes, pressed) {
    const x = (axes && axes[0]) || 0;
    const y = (axes && axes[1]) || 0;
    return {
      left: Boolean(pressed[14]) || x < -DEAD,
      right: Boolean(pressed[15]) || x > DEAD,
      up: Boolean(pressed[12]) || y < -DEAD,
      down: Boolean(pressed[13]) || y > DEAD,
    };
  }

  // The keys the controller holds now, the aiming stick and whether it fires.
  function intents(profile, axes, pressed) {
    const dirs = directions(axes, pressed);
    const keys = new Set();
    for (const name of profile.move || []) if (dirs[name]) keys.add((profile.moveKeys || ARROWS)[name]);
    for (const [index, key] of Object.entries(profile.buttons || {})) if (pressed[index] && key !== "tool") keys.add(key);
    const aimX = (axes && axes[2]) || 0;
    const aimY = (axes && axes[3]) || 0;
    const aim = profile.aim && Math.hypot(aimX, aimY) > AIM_DEAD ? [aimX, aimY] : null;
    return {
      keys,
      aim,
      fire: (profile.fire || []).some((index) => pressed[index]),
      shift: (profile.shiftButtons || []).some((index) => pressed[index]),
    };
  }

  // What changed between two frames: keys to press and to lift.
  function diff(before, after) {
    return {
      down: [...after].filter((key) => !before.has(key)),
      up: [...before].filter((key) => !after.has(key)),
    };
  }

  function keyEvent(type, key, shift, repeat = false) {
    return new KeyboardEvent(type, { key, shiftKey: Boolean(shift), repeat, bubbles: true, cancelable: true });
  }

  function create({ isEnabled }) {
    const games = new Map();
    const bridge = { held: new Set(), pressed: [], loop: 0, away: false, repeatAt: 0, cursor: null, firing: false, tool: 0, lastFrame: 0, selectWas: false };

    function registerGame(name, isActive, playing) {
      games.set(name, { isActive, playing });
    }

    function active() {
      if (!isEnabled()) return null;
      for (const [name, game] of games) {
        if (PROFILES[name] && game.isActive() && game.playing()) return name;
      }
      return null;
    }

    // True while the controller belongs to a running game: the menu navigation then stays quiet.
    function claims() {
      return Boolean(active()) && !bridge.away;
    }

    function release() {
      for (const key of bridge.held) document.body.dispatchEvent(keyEvent("keyup", key, false));
      bridge.held = new Set();
      if (bridge.firing) endFire();
    }

    function canvasOf(name) {
      return document.getElementById(name === "rowstorm" ? "rowstorm-field" : `${name}-canvas`);
    }

    function pointerEvent(type, canvas) {
      const box = canvas.getBoundingClientRect();
      return new PointerEvent(type, { clientX: bridge.cursor.x + box.left, clientY: bridge.cursor.y + box.top, button: 0, buttons: type === "pointerup" ? 0 : 1, pointerId: 1, bubbles: true, cancelable: true });
    }

    function endFire() {
      bridge.firing = false;
      window.dispatchEvent(new PointerEvent("pointerup", { button: 0, pointerId: 1, bubbles: true }));
    }

    function frame(now) {
      bridge.loop = 0;
      const pads = navigator.getGamepads ? [...navigator.getGamepads()].filter(Boolean) : [];
      const name = pads.length ? active() : null;
      if (!name) {
        release();
        bridge.away = false;
        if (pads.length && isEnabled()) bridge.loop = window.requestAnimationFrame(frame);
        return;
      }
      const pad = pads[0];
      const pressed = pad.buttons.map((button) => button.pressed);
      // Select gives the controller back to the menu (and takes it again): to leave fullscreen, chat, party dock.
      if (pressed[8] && !bridge.selectWas) {
        bridge.away = !bridge.away;
        release();
      }
      bridge.selectWas = Boolean(pressed[8]);
      if (!bridge.away) drive(name, pad, pressed, now);
      bridge.pressed = pressed;
      bridge.loop = window.requestAnimationFrame(frame);
    }

    function drive(name, pad, pressed, now) {
      const profile = PROFILES[name];
      const wanted = intents(profile, pad.axes, pressed);
      const change = diff(bridge.held, wanted.keys);
      for (const key of change.up) document.body.dispatchEvent(keyEvent("keyup", key, wanted.shift));
      for (const key of change.down) document.body.dispatchEvent(keyEvent("keydown", key, wanted.shift));
      // Keys that step once per press (aiming, moving a piece) repeat while held, like a keyboard.
      const repeating = (profile.repeat || []).filter((key) => wanted.keys.has(key));
      if (change.down.some((key) => repeating.includes(key))) bridge.repeatAt = now + 260;
      else if (repeating.length && now >= bridge.repeatAt) {
        for (const key of repeating) document.body.dispatchEvent(keyEvent("keydown", key, wanted.shift));
        bridge.repeatAt = now + 90;
      }
      // The tool key of the builder cycles 1..6 with each press of LB.
      if (profile.buttons[4] === "tool" && pressed[4] && !bridge.pressed[4]) {
        bridge.tool = (bridge.tool % 6) + 1;
        document.body.dispatchEvent(keyEvent("keydown", String(bridge.tool), false));
        document.body.dispatchEvent(keyEvent("keyup", String(bridge.tool), false));
      }
      bridge.held = wanted.keys;
      if (profile.aim) aim(name, wanted, now);
    }

    // The right stick moves a cursor over the playing field; the trigger presses the mouse button there.
    function aim(name, wanted, now) {
      const canvas = canvasOf(name);
      if (!canvas) return;
      const box = canvas.getBoundingClientRect();
      if (!bridge.cursor) bridge.cursor = { x: box.width / 2, y: box.height / 2 };
      const seconds = Math.min(0.05, (now - bridge.lastFrame) / 1000 || 0);
      bridge.lastFrame = now;
      if (wanted.aim) {
        bridge.cursor.x = Math.max(0, Math.min(box.width, bridge.cursor.x + wanted.aim[0] * box.width * 0.9 * seconds));
        bridge.cursor.y = Math.max(0, Math.min(box.height, bridge.cursor.y + wanted.aim[1] * box.height * 0.9 * seconds));
        canvas.dispatchEvent(pointerEvent("pointermove", canvas));
      }
      if (wanted.fire && !bridge.firing) {
        bridge.firing = true;
        canvas.dispatchEvent(pointerEvent("pointerdown", canvas));
      } else if (!wanted.fire && bridge.firing) endFire();
    }

    function start() {
      if (!bridge.loop) bridge.loop = window.requestAnimationFrame(frame);
    }

    window.addEventListener("gamepadconnected", start);
    window.addEventListener("blur", release);
    if (typeof navigator !== "undefined" && navigator.getGamepads && [...navigator.getGamepads()].some(Boolean)) start();
    return { register: registerGame, claims, active, start, state: bridge };
  }

  const api = { PROFILES, directions, intents, diff, create };
  if (typeof module === "object" && module.exports) module.exports = api;
  else window.MinigameGamepad = api;
})();
