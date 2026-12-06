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
    const state = { pause: false, paused: false, stop: false, reset: false };
    const buttons = {};
    if (!box) return { update() {}, applyText() {}, state };
    box.classList.add("minigame-controls");
    for (const name of ["pause", "stop", "reset", "sound"]) {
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

    const ask = (text) => typeof window.confirm !== "function" || window.confirm(text);
    const confirmNeeded = () => (options.confirm ? options.confirm() : true);

    function pauseToggle() {
      if (!state.pause) return;
      options.onPause?.(!state.paused);
    }

    buttons.pause.addEventListener("click", pauseToggle);
    buttons.stop.addEventListener("click", () => {
      if (!state.stop || (confirmNeeded() && !ask(t(...TEXT.stopConfirm)))) return;
      options.onStop?.();
    });
    buttons.reset.addEventListener("click", () => {
      if (!state.reset || (confirmNeeded() && !ask(t(...TEXT.resetConfirm)))) return;
      options.onReset?.();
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

  const api = { create, flowText, overlayText, flowCue, fill, TEXT };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.MinigameControls = api;
})();
