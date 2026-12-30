// Minigame control bar (LLNG-387): pause/resume, stop, reset and the sound
// switch, the same in every game. The game says which buttons apply and does
// the work in its callbacks; P pauses and M switches the sound while the
// game is in view. Stop and reset ask first, as they end the game for all.
// The bar goes into #<prefix>-controls unless the game names another boxId.
(() => {
  const TEXT = {
    pause: ["ui.minigame_pause", "Pause"],
    resume: ["ui.minigame_resume", "Resume"],
    stop: ["ui.minigame_stop", "Stop"],
    reset: ["ui.minigame_reset", "Reset"],
    giveUp: ["ui.minigame_give_up", "Give up"],
    next: ["ui.minigame_next_round", "Next round: you can join or leave now."],
    giveUpConfirm: ["ui.minigame_give_up_confirm", "Give up this game? It goes on without you."],
    soundOn: ["ui.minigame_sound_on", "Sound on"],
    soundOff: ["ui.minigame_sound_off", "Sound off"],
    stopConfirm: ["ui.minigame_stop_confirm", "End the game now for everyone? Nothing of it counts."],
    resetConfirm: ["ui.minigame_reset_confirm", "Start the game again from the beginning for everyone? The score starts at zero."],
    keys: ["ui.minigame_control_keys", "P pauses, M switches the sound."],
    pausedBy: ["ui.minigame_paused_by", "Paused by {name}."],
    paused: ["ui.minigame_paused", "Paused."],
    pausedShort: ["ui.minigame_paused_short", "Paused"],
    resuming: ["ui.minigame_resuming", "Continues in {s} s."],
    stopped: ["ui.minigame_stopped", "The game was stopped."],
    stoppedShort: ["ui.minigame_stopped_short", "Stopped"],
  };

  const fill = (text, params) => Object.entries(params || {}).reduce((out, [key, value]) => out.split(`{${key}}`).join(String(value)), text);

  // Status words for the pause fields every game round carries (paused, paused_by, resume_ms, stopped).
  function flowText(t, flow, resumeLeftMs) {
    if (!flow) return "";
    if (flow.paused) return flow.paused_by ? fill(t(...TEXT.pausedBy), { name: flow.paused_by }) : t(...TEXT.paused);
    const left = resumeLeftMs ?? flow.resume_ms ?? 0;
    if (left > 0) return fill(t(...TEXT.resuming), { s: Math.ceil(left / 1000) });
    if (flow.stopped) return t(...TEXT.stopped);
    return "";
  }

  // Big word on the game canvas while paused or about to continue.
  function overlayText(t, flow, resumeLeftMs) {
    if (flow?.paused) return t(...TEXT.pausedShort);
    if (resumeLeftMs > 0) return String(Math.ceil(resumeLeftMs / 1000));
    return "";
  }

  // Which cue a change of the shared round deserves (same round only).
  function flowCue(previous, next) {
    if (!previous || !next || previous.id !== next.id) return "";
    if (!previous.stopped && next.stopped) return "stop";
    if (!previous.paused && next.paused) return "pause";
    if (previous.paused && !next.paused) return "resume";
    return "";
  }

  function create(options) {
    const { prefix, t, isActive } = options;
    const sound = options.sound || (typeof window !== "undefined" ? window.MinigameSound : null);
    const box = document.getElementById(options.boxId || `${prefix}-controls`);
    const state = { pause: false, paused: false, stop: false, reset: false, giveUp: false, next: false };
    const buttons = {};
    if (!box) return { update() {}, applyText() {}, state };
    box.classList.add("minigame-controls");
    for (const name of ["pause", "giveUp", "stop", "reset", "sound"]) {
      const button = document.createElement("button");
      button.type = "button";
      button.id = `${prefix}-control-${name}`;
      button.dataset.mgControl = name;
      buttons[name] = button;
      box.append(button);
    }
    const hint = document.createElement("span");
    hint.className = "minigame-controls-hint";
    box.append(hint);
    const nextRound = document.createElement("strong");
    nextRound.className = "minigame-controls-next";
    nextRound.hidden = true;
    box.append(nextRound);

    const ask = (text) => (window.LLNGDialog ? window.LLNGDialog.confirm(text, { danger: true }) : true);
    const confirmNeeded = () => (options.confirm ? options.confirm() : true);

    function pauseToggle() {
      if (!state.pause) return;
      options.onPause?.(!state.paused);
    }

    buttons.pause.addEventListener("click", pauseToggle);
    buttons.stop.addEventListener("click", async () => {
      if (!state.stop || (confirmNeeded() && !await ask(t(...TEXT.stopConfirm))) || !state.stop) return;
      options.onStop?.();
    });
    buttons.reset.addEventListener("click", async () => {
      if (!state.reset || (confirmNeeded() && !await ask(t(...TEXT.resetConfirm))) || !state.reset) return;
      options.onReset?.();
    });
    // Always asked: there is no way back into a running game.
    buttons.giveUp.addEventListener("click", async () => {
      if (!state.giveUp || !await ask(t(...TEXT.giveUpConfirm)) || !state.giveUp) return;
      options.onGiveUp?.();
    });
    buttons.sound.addEventListener("click", () => sound?.toggle());
    sound?.onChange(() => render());

    document.addEventListener("keydown", (event) => {
      if (!isActive() || event.ctrlKey || event.altKey || event.metaKey || event.repeat) return;
      if (event.target.closest?.("input, textarea, select")) return;
      const key = event.key.toLowerCase();
      if (key === "p" && state.pause) pauseToggle();
      else if (key === "m") sound?.toggle();
      else return;
      event.preventDefault();
    });

    function render() {
      buttons.pause.hidden = !state.pause;
      buttons.pause.textContent = state.paused ? `▶ ${t(...TEXT.resume)}` : `⏸ ${t(...TEXT.pause)}`;
      buttons.pause.setAttribute("aria-pressed", String(state.paused));
      nextRound.hidden = !state.next;
      nextRound.textContent = t(...TEXT.next);
      buttons.giveUp.hidden = !state.giveUp;
      buttons.giveUp.textContent = `🏳 ${t(...TEXT.giveUp)}`;
      buttons.stop.hidden = !state.stop;
      buttons.stop.textContent = `⏹ ${t(...TEXT.stop)}`;
      buttons.reset.hidden = !state.reset;
      buttons.reset.textContent = `↺ ${t(...TEXT.reset)}`;
      const on = sound ? sound.enabled() : false;
      buttons.sound.textContent = on ? `🔊 ${t(...TEXT.soundOn)}` : `🔇 ${t(...TEXT.soundOff)}`;
      buttons.sound.setAttribute("aria-pressed", String(on));
      hint.textContent = t(...TEXT.keys);
    }

    function update(next) {
      Object.assign(state, next);
      render();
    }

    render();
    return { update, applyText: render, state };
  }

  // LLNG-473: the drawing surface has at most about as many pixels as a 1080p screen. A
  // large screen scales the picture up instead of shading two to four times the pixels.
  const MAX_PIXELS = 1920 * 1080;
  function renderSize(width, height, devicePixelRatio) {
    const ratio = Math.min(1.5, devicePixelRatio || 1, Math.sqrt(MAX_PIXELS / Math.max(1, width * height)));
    return [Math.max(320, Math.round(width * ratio)), Math.max(240, Math.round(height * ratio))];
  }

  // LLNG-483: drawings with a blurred glow are expensive; each is made once and then
  // only copied. paint draws around (0, 0); scale is the pixels per unit on screen.
  const sprites = new Map();
  function sprite(key, width, height, scale, paint) {
    const id = `${key}@${scale.toFixed(3)}`;
    let canvas = sprites.get(id);
    if (!canvas) {
      if (sprites.size >= 200) sprites.clear();
      canvas = document.createElement("canvas");
      canvas.width = Math.ceil(width * scale);
      canvas.height = Math.ceil(height * scale);
      const g = canvas.getContext("2d");
      g.setTransform(scale, 0, 0, scale, canvas.width / 2, canvas.height / 2);
      paint(g);
      sprites.set(id, canvas);
    }
    return canvas;
  }

  // Where to draw a moving thing: it keeps its pace (vx, vy per second) and a correction
  // from the server fades in instead of making it jump. A large one is taken at once.
  const EASE_MS = 80;
  const SNAP = 90;
  function follow(shown, key, x, y, vx, vy, now) {
    const last = shown.get(key);
    let px = x, py = y;
    if (last) {
      const seconds = Math.min(0.1, Math.max(0, (now - last.at) / 1000));
      const ex = last.x + vx * seconds - x, ey = last.y + vy * seconds - y;
      if (Math.hypot(ex, ey) < SNAP) {
        const keep = Math.exp((-seconds * 1000) / EASE_MS);
        px = x + ex * keep;
        py = y + ey * keep;
      }
    }
    shown.set(key, { x: px, y: py, at: now });
    return [px, py];
  }

  const api = { create, flowText, overlayText, flowCue, fill, renderSize, sprite, follow, TEXT };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.MinigameControls = api;
})();
