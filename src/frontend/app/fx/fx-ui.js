// HUD effects (LLNG-380): the public facade window.LLNGFx. app.js reports what
// happens (tab changes, traffic, lobby, jukebox, installs, messages) through
// LLNGFx.emit(); everything visual or audible reacts here, so the launcher logic
// stays independent of the effects and works unchanged when they are off.
(function () {
  "use strict";
  const C = window.LLNGFxCore;
  if (!C) return;

  const state = {
    t: (key, fallback) => fallback,
    cycleTab: () => {},
    prefs: C.preferences({}),
    engine: null,
    plan: null,
    blurredAt: 0,
    audio: null,
    master: null,
    analyser: null,
    analyserData: null,
    mediaSource: null,
    lastHover: 0,
    jukebox: { playing: false, title: "" },
    stats: { online: 0, playing: 0, sharedGb: 0, down: 0, up: 0 },
    gamepadLoop: 0,
    gamepadRepeat: 0,
    gamepadPressed: [],
    coverColors: new Map(),
    newYearWished: false,
  };
  const reducedMotionQuery = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;

  // ---- render plan ----
  function evaluatePlan() {
    const plan = C.renderPlan({
      prefs: state.prefs,
      systemReducedMotion: Boolean(reducedMotionQuery && reducedMotionQuery.matches),
      hidden: document.hidden || state.busy,
      unfocusedMs: state.blurredAt ? Date.now() - state.blurredAt : 0,
    });
    const before = state.plan;
    state.plan = plan;
    document.body.dataset.fx = plan.mode;
    document.body.classList.toggle("fx-reduced", plan.mode === "static" || plan.mode === "off");
    if (state.engine && (!before || before.mode !== plan.mode || before.fps !== plan.fps || before.scale !== plan.scale)) {
      state.engine.setPlan(plan);
      updateSpectrum();
    }
  }

  // A game that needs the machine pauses the background effects (LLNG-473).
  function setBusy(busy) {
    if (Boolean(busy) === Boolean(state.busy)) return;
    state.busy = Boolean(busy);
    evaluatePlan();
  }

  function applyAccent() {
    const accent = C.ACCENTS[state.prefs.accent] || C.ACCENTS.cyan;
    const style = document.documentElement.style;
    style.setProperty("--hud-accent", accent.primary);
    style.setProperty("--hud-accent-2", accent.secondary);
    style.setProperty("--hud-accent-rgb", accent.rgb.join(", "));
  }

  // ---- sound: short synthesized cues, no audio files ----
  function audioContext() {
    if (state.audio) return state.audio;
    const Context = window.AudioContext || window.webkitAudioContext;
    if (!Context) return null;
    state.audio = new Context();
    state.master = state.audio.createGain();
    state.master.gain.value = 0.06;
    state.master.connect(state.audio.destination);
    return state.audio;
  }

  function tone(freq, duration, { type = "sine", delay = 0, slideTo = 0, gain = 1 } = {}) {
    const ctx = state.audio;
    if (!ctx || ctx.state !== "running") return;
    const start = ctx.currentTime + delay;
    const osc = ctx.createOscillator();
    const amp = ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, start);
    if (slideTo) osc.frequency.exponentialRampToValueAtTime(slideTo, start + duration);
    amp.gain.setValueAtTime(0.0001, start);
    amp.gain.exponentialRampToValueAtTime(gain, start + 0.008);
    amp.gain.exponentialRampToValueAtTime(0.0001, start + duration);
    osc.connect(amp).connect(state.master);
    osc.start(start);
    osc.stop(start + duration + 0.02);
  }

  const SOUNDS = {
    hover: () => tone(1800, 0.03, { type: "triangle", gain: 0.25 }),
    click: () => { tone(900, 0.05, { type: "square", gain: 0.25 }); tone(1350, 0.06, { type: "triangle", delay: 0.035, gain: 0.3 }); },
    tab: () => tone(320, 0.16, { type: "sawtooth", slideTo: 980, gain: 0.18 }),
    notify: () => [660, 880, 1320].forEach((f, i) => tone(f, 0.12, { type: "triangle", delay: i * 0.07, gain: 0.5 })),
    success: () => [523, 659, 784, 1046].forEach((f, i) => tone(f, 0.22, { type: "sine", delay: i * 0.08, gain: 0.6 })),
    error: () => tone(160, 0.25, { type: "square", slideTo: 90, gain: 0.35 }),
  };

  function play(name) {
    if (!state.prefs.sounds || !state.audio) return;
    const sound = SOUNDS[name];
    if (sound) sound();
  }

  function unlockAudio() {
    const ctx = audioContext();
    if (!ctx || ctx.state !== "suspended") return;
    // The jukebox may already play from before the first gesture: attach the
    // analyser once the context really runs instead of waiting for the next song.
    ctx.resume().then(() => {
      const audioElement = document.getElementById("jukebox-audio");
      if (audioElement && !audioElement.paused) {
        attachAnalyser(audioElement);
        updateSpectrum();
      }
    }).catch(() => {});
  }

  // ---- jukebox analyser ----
  function attachAnalyser(audioElement) {
    if (state.mediaSource || !audioElement) return;
    const ctx = audioContext();
    // Routing the element through a suspended context would mute it, so connect
    // only once the context runs (after the first click in the window).
    if (!ctx || ctx.state !== "running") return;
    try {
      state.mediaSource = ctx.createMediaElementSource(audioElement);
      state.analyser = ctx.createAnalyser();
      state.analyser.fftSize = 512;
      state.analyser.smoothingTimeConstant = 0.75;
      state.analyserData = new Uint8Array(state.analyser.frequencyBinCount);
      state.mediaSource.connect(state.analyser);
      state.analyser.connect(ctx.destination);
    } catch (_err) {
      state.mediaSource = null;
      state.analyser = null;
    }
  }

  function spectrumSource() {
    const audioElement = document.getElementById("jukebox-audio");
    if (!state.analyser || !audioElement || audioElement.paused) return null;
    state.analyser.getByteFrequencyData(state.analyserData);
    return state.analyserData;
  }

  function updateSpectrum() {
    const audioElement = document.getElementById("jukebox-audio");
    const local = Boolean(audioElement && !audioElement.paused);
    const playing = state.jukebox.playing || local;
    if (state.engine) state.engine.setSpectrum(playing, spectrumSource);
    const label = document.getElementById("fx-spectrum-title");
    if (label) {
      label.textContent = playing && state.jukebox.title ? `♪ ${state.jukebox.title}` : "";
      // The bars are drawn only by the running loop (not off, not as a still image).
      label.hidden = !(playing && state.prefs.spectrum && state.plan && ["running", "paused"].includes(state.plan.mode));
    }
  }

  // ---- toasts: "incoming transmission" ----
  function toast({ title = "", text = "", kind = "info", sound = "notify" } = {}) {
    const stack = document.getElementById("hud-toasts");
    if (!stack) return;
    const item = document.createElement("div");
    item.className = `hud-toast hud-toast-${kind}`;
    item.setAttribute("role", "status");
    const label = document.createElement("span");
    label.className = "hud-toast-label";
    label.textContent = state.t("ui.hud_transmission", "Incoming transmission");
    const heading = document.createElement("strong");
    heading.textContent = title;
    const body = document.createElement("p");
    body.textContent = text;
    item.append(label, heading, body);
    item.addEventListener("click", () => item.remove());
    stack.prepend(item);
    while (stack.children.length > 4) stack.lastElementChild.remove();
    play(sound);
    window.setTimeout(() => {
      item.classList.add("is-leaving");
      window.setTimeout(() => item.remove(), 400);
    }, 6500);
  }

  // ---- cover tilt and glow ----
  function bindCovers() {
    const list = document.getElementById("game-list");
    if (!list) return;
    list.addEventListener("pointermove", (event) => {
      if (!state.plan || state.plan.mode !== "running") return;
      const card = event.target.closest(".game-card");
      if (!card) return;
      const rect = card.getBoundingClientRect();
      const x = (event.clientX - rect.left) / rect.width - 0.5;
      const y = (event.clientY - rect.top) / rect.height - 0.5;
      card.style.setProperty("--tilt-x", `${(-y * 10).toFixed(2)}deg`);
      card.style.setProperty("--tilt-y", `${(x * 12).toFixed(2)}deg`);
      card.style.setProperty("--shine-x", `${((x + 0.5) * 100).toFixed(1)}%`);
      card.style.setProperty("--shine-y", `${((y + 0.5) * 100).toFixed(1)}%`);
    });
    list.addEventListener("pointerout", (event) => {
      const card = event.target.closest(".game-card");
      if (card && !card.contains(event.relatedTarget)) {
        card.style.removeProperty("--tilt-x");
        card.style.removeProperty("--tilt-y");
      }
    });
    // Image loads do not bubble; listen in the capture phase.
    list.addEventListener("load", (event) => {
      const image = event.target;
      if (!(image instanceof HTMLImageElement)) return;
      const card = image.closest(".game-card, .game-row");
      if (card) applyCoverColor(card, image);
    }, true);
  }

  function applyCoverColor(card, image) {
    const key = image.currentSrc || image.src;
    let rgb = state.coverColors.get(key);
    if (rgb === undefined) {
      rgb = null;
      try {
        const canvas = document.createElement("canvas");
        canvas.width = 12;
        canvas.height = 12;
        const ctx = canvas.getContext("2d", { willReadFrequently: true });
        ctx.drawImage(image, 0, 0, 12, 12);
        rgb = C.averageColor(ctx.getImageData(0, 0, 12, 12).data);
      } catch (_err) {
        rgb = null;
      }
      state.coverColors.set(key, rgb);
    }
    if (rgb) card.style.setProperty("--cover-rgb", rgb.join(", "));
  }

  // ---- gamepad and keyboard navigation ----
  const FOCUSABLE = "button:not([disabled]), a[href], input:not([disabled]):not([type=hidden]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])";

  function focusScope() {
    return document.querySelector("dialog[open]")
      || document.querySelector(".party-announcement-popup:not([hidden])")
      || [...document.querySelectorAll(".wizard-backdrop:not([hidden])")].pop()
      || document.body;
  }

  function visibleFocusables(scope) {
    return [...scope.querySelectorAll(FOCUSABLE)].filter((element) => {
      if (element.closest("[hidden]")) return false;
      const rect = element.getBoundingClientRect();
      return rect.width > 0 && rect.height > 0;
    });
  }

  function moveFocus(direction) {
    const scope = focusScope();
    const items = visibleFocusables(scope);
    if (!items.length) return;
    const current = document.activeElement && scope.contains(document.activeElement) && document.activeElement !== document.body ? document.activeElement : null;
    let target;
    if (!current) target = items[0];
    else {
      const others = items.filter((item) => item !== current);
      const index = C.nextFocusIndex(current.getBoundingClientRect(), others.map((item) => item.getBoundingClientRect()), direction);
      target = index >= 0 ? others[index] : null;
    }
    if (!target) return;
    target.focus({ preventScroll: true });
    target.scrollIntoView({ block: "nearest", inline: "nearest" });
    play("hover");
  }

  function gamepadAction(action) {
    const active = document.activeElement;
    if (action === "confirm" && active && active !== document.body) {
      active.click();
      play("click");
    } else if (action === "back") {
      const target = active && active !== document.body ? active : document.body;
      target.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
      const dialog = document.querySelector("dialog[open]");
      if (dialog) dialog.close();
      else if (active && active.blur) active.blur();
    } else if (action === "previous-tab") state.cycleTab(-1);
    else if (action === "next-tab") state.cycleTab(1);
    else if (action === "menu") document.getElementById("party-dock-toggle")?.click();
  }

  function pollGamepads() {
    state.gamepadLoop = 0;
    if (!state.prefs.gamepad) return;
    const pads = navigator.getGamepads ? [...navigator.getGamepads()].filter(Boolean) : [];
    if (!pads.length) return;
    const pad = pads[0];
    const pressed = pad.buttons.map((button) => button.pressed);
    // A running minigame owns the controller (LLNG-522); Select hands it back to the menu.
    if (window.LLNGGamepadBridge?.claims() || window.LLNGGameRunning) {
      state.gamepadPressed = pressed;
      state.gamepadLoop = window.requestAnimationFrame(pollGamepads);
      return;
    }
    const now = performance.now();
    const direction = C.gamepadDirection(pad.axes, pressed);
    if (direction && now > state.gamepadRepeat) {
      document.body.classList.add("gamepad-active");
      moveFocus(direction);
      state.gamepadRepeat = now + (state.gamepadHeld === direction ? 110 : 260);
      state.gamepadHeld = direction;
    } else if (!direction) {
      state.gamepadHeld = null;
      state.gamepadRepeat = 0;
    }
    for (const [index, action] of Object.entries(C.GAMEPAD_BUTTONS)) {
      if (pressed[index] && !state.gamepadPressed[index]) {
        document.body.classList.add("gamepad-active");
        gamepadAction(action);
      }
    }
    state.gamepadPressed = pressed;
    state.gamepadLoop = window.requestAnimationFrame(pollGamepads);
  }

  function bindInput() {
    window.addEventListener("gamepadconnected", (event) => {
      if (!state.prefs.gamepad) return;
      toast({ title: state.t("ui.hud_gamepad_connected", "Controller connected"), text: String(event.gamepad.id || "").slice(0, 60), kind: "info" });
      if (!state.gamepadLoop) state.gamepadLoop = window.requestAnimationFrame(pollGamepads);
    });
    window.addEventListener("pointerdown", () => {
      unlockAudio();
      document.body.classList.remove("gamepad-active");
    }, { passive: true });
    window.addEventListener("keydown", (event) => {
      unlockAudio();
      if (event.altKey && (event.key === "ArrowUp" || event.key === "ArrowDown")) {
        event.preventDefault();
        state.cycleTab(event.key === "ArrowUp" ? -1 : 1);
      }
    });
    document.addEventListener("pointerover", (event) => {
      const target = event.target.closest && event.target.closest("button, .app-tab, select, .game-card-btn");
      if (!target || target.contains(event.relatedTarget)) return;
      const now = performance.now();
      if (now - state.lastHover < 70) return;
      state.lastHover = now;
      play("hover");
    });
    document.addEventListener("click", (event) => {
      if (event.target.closest && event.target.closest("button:not(.app-tab)")) play("click");
    });
    window.addEventListener("focus", () => {
      state.blurredAt = 0;
      evaluatePlan();
    });
    window.addEventListener("blur", () => {
      state.blurredAt = Date.now();
      evaluatePlan();
      window.setTimeout(evaluatePlan, 4200);
    });
    document.addEventListener("visibilitychange", evaluatePlan);
    if (reducedMotionQuery && reducedMotionQuery.addEventListener) reducedMotionQuery.addEventListener("change", evaluatePlan);
    const audioElement = document.getElementById("jukebox-audio");
    if (audioElement) {
      audioElement.addEventListener("playing", () => {
        attachAnalyser(audioElement);
        updateSpectrum();
      });
      audioElement.addEventListener("pause", updateSpectrum);
      audioElement.addEventListener("emptied", updateSpectrum);
    }
  }

  // ---- sidebar indicator and panel trail ----
  function moveNavIndicator(tab) {
    const indicator = document.getElementById("hud-nav-indicator");
    const button = document.querySelector(`.app-tab[data-tab="${tab}"]`);
    if (!indicator || !button || button.hidden) {
      if (indicator) indicator.hidden = true;
      return;
    }
    const nav = indicator.parentElement;
    const top = button.getBoundingClientRect().top - nav.getBoundingClientRect().top + nav.scrollTop;
    const previous = Number(indicator.dataset.top || top);
    indicator.hidden = false;
    indicator.style.setProperty("--trail", `${Math.min(140, Math.abs(previous - top))}px`);
    indicator.classList.toggle("is-up", top < previous);
    indicator.classList.remove("is-moving");
    void indicator.offsetWidth;
    if (previous !== top) indicator.classList.add("is-moving");
    indicator.style.transform = `translateY(${top}px)`;
    indicator.style.height = `${button.offsetHeight}px`;
    indicator.dataset.top = String(top);
  }

  function panelTrail(tab) {
    const panel = document.querySelector(`[data-tab-panel="${tab}"]`);
    if (!panel) return;
    panel.classList.remove("hud-enter");
    void panel.offsetWidth;
    panel.classList.add("hud-enter");
    window.setTimeout(() => panel.classList.remove("hud-enter"), 1300);
  }

  // ---- HUD widget: lobby numbers, traffic and the New Year countdown ----
  function formatRate(bps) {
    const units = ["B/s", "KB/s", "MB/s", "GB/s"];
    let value = Math.max(0, Number(bps) || 0);
    let unit = 0;
    while (value >= 1024 && unit < units.length - 1) {
      value /= 1024;
      unit += 1;
    }
    return `${value >= 100 || unit === 0 ? value.toFixed(0) : value.toFixed(1)} ${units[unit]}`;
  }

  function formatSize(gb) {
    const value = Math.max(0, Number(gb) || 0);
    return value >= 1024 ? `${(value / 1024).toFixed(1)} TB` : `${value >= 100 ? value.toFixed(0) : value.toFixed(1)} GB`;
  }

  function renderStats() {
    const set = (id, text) => {
      const node = document.getElementById(id);
      if (node) node.textContent = text;
    };
    set("hud-stat-online", String(state.stats.online));
    set("hud-stat-playing", String(state.stats.playing));
    set("hud-stat-shared", formatSize(state.stats.sharedGb));
    set("hud-stat-down", formatRate(state.stats.down));
    set("hud-stat-up", formatRate(state.stats.up));
    const party = document.getElementById("hud-stats-party");
    if (party) party.hidden = state.stats.online <= 0;
  }

  function tickCountdown() {
    const box = document.getElementById("hud-countdown");
    if (!box) return;
    const now = new Date();
    const seconds = state.prefs.seasonal ? C.newYearCountdown(now) : null;
    box.hidden = seconds === null;
    if (seconds !== null) {
      document.getElementById("hud-countdown-value").textContent = C.formatCountdown(seconds);
      box.classList.toggle("is-final", seconds <= 60);
    }
    const flags = C.seasonalFlags(now);
    if (state.prefs.seasonal && flags.fireworks && now.getMonth() === 0 && !state.newYearWished) {
      state.newYearWished = true;
      toast({ title: state.t("ui.hud_happy_new_year", "Happy New Year!"), text: String(now.getFullYear()), kind: "success", sound: "success" });
    }
    document.body.classList.toggle("season-winter", state.prefs.seasonal && flags.snow);
    document.body.classList.toggle("season-halloween", state.prefs.seasonal && flags.halloween);
    document.body.classList.toggle("season-easter", state.prefs.seasonal && flags.easter);
  }

  // ---- boot sequence ----
  function bootLine(text, status = "ok") {
    const log = document.getElementById("startup-log");
    if (!log || !state.prefs.boot_sequence) return;
    const line = document.createElement("div");
    line.className = `boot-line boot-${status}`;
    const label = document.createElement("span");
    label.textContent = `> ${text}`;
    const mark = document.createElement("b");
    mark.textContent = status === "ok" ? "OK" : status === "fail" ? "!!" : "..";
    line.append(label, mark);
    log.append(line);
    while (log.children.length > 9) log.firstElementChild.remove();
  }

  function finishBoot(screen) {
    if (!screen || screen.hidden) return;
    if (!state.prefs.boot_sequence || !state.plan || state.plan.mode !== "running") {
      screen.hidden = true;
      return;
    }
    screen.classList.add("is-leaving");
    window.setTimeout(() => {
      screen.hidden = true;
      screen.classList.remove("is-leaving");
    }, 650);
  }

  // ---- public API ----
  function emit(type, detail = {}) {
    switch (type) {
      case "tab":
        moveNavIndicator(detail.tab);
        if (detail.user) {
          panelTrail(detail.tab);
          play("tab");
        }
        break;
      case "nav-changed":
        moveNavIndicator(detail.tab);
        break;
      case "traffic":
        state.stats.down = Number(detail.down || 0);
        state.stats.up = Number(detail.up || 0);
        if (state.engine) state.engine.setTraffic(state.stats.down + state.stats.up);
        renderStats();
        break;
      case "network":
        if (state.engine) state.engine.setNodes(detail.nodes || []);
        break;
      case "party":
        state.stats.online = Number(detail.online || 0);
        state.stats.playing = Number(detail.playing || 0);
        renderStats();
        break;
      case "shared":
        state.stats.sharedGb = Number(detail.gb || 0);
        renderStats();
        break;
      case "jukebox":
        state.jukebox = { playing: Boolean(detail.playing), title: String(detail.title || "") };
        updateSpectrum();
        break;
      case "install-complete": {
        let x = window.innerWidth / 2;
        let y = window.innerHeight / 2;
        const element = detail.element;
        if (element && element.getBoundingClientRect) {
          const rect = element.getBoundingClientRect();
          if (rect.width) {
            x = rect.left + rect.width / 2;
            y = rect.top + rect.height / 2;
          }
          element.classList.add("hud-flash");
          window.setTimeout(() => element.classList.remove("hud-flash"), 1600);
        }
        if (state.engine) state.engine.burst(x, y, 110);
        toast({ title: state.t("ui.hud_install_complete", "Installation complete"), text: String(detail.title || ""), kind: "success", sound: "success" });
        break;
      }
      case "toast":
        toast(detail);
        break;
      case "announcement":
        play("notify");
        break;
      case "celebrate":
        if (state.engine) state.engine.celebrate(Number(detail.seconds || 8));
        play("success");
        break;
      case "error":
        play("error");
        break;
      case "boot":
        bootLine(detail.text, detail.status);
        break;
      case "preferences":
        setPreferences(detail.preferences || {});
        break;
      default:
        break;
    }
  }

  function setPreferences(raw) {
    state.prefs = C.preferences(raw);
    applyAccent();
    if (state.engine) state.engine.setPreferences(state.prefs);
    state.plan = null;
    evaluatePlan();
    updateSpectrum();
    tickCountdown();
    if (state.prefs.gamepad && !state.gamepadLoop && navigator.getGamepads && [...navigator.getGamepads()].some(Boolean)) {
      state.gamepadLoop = window.requestAnimationFrame(pollGamepads);
    }
  }

  function init(options = {}) {
    if (typeof options.t === "function") state.t = options.t;
    if (typeof options.cycleTab === "function") state.cycleTab = options.cycleTab;
    if (state.initialized) return;
    state.initialized = true;
    const Engine = window.LLNGFxEngine;
    state.engine = Engine ? new Engine() : null;
    if (state.engine && !state.engine.ok) state.engine = null;
    state.blurredAt = document.hasFocus() ? 0 : Date.now();
    bindInput();
    bindCovers();
    setPreferences(options.preferences || {});
    window.setInterval(tickCountdown, 1000);
  }

  window.LLNGFx = { init, emit, setBusy, setPreferences, toast, finishBoot, play, preferences: () => ({ ...state.prefs }) };
})();
