// LLNG-487: every minigame can fill the window. The minigame panel covers the launcher
// and the playing field is sized so that the controls around it stay visible. The real
// fullscreen of the system is asked for as well; without it the window is filled.
(() => {
  const NODE = typeof module !== "undefined" && module.exports;
  // Width by height of the stages that keep their shape.
  const ASPECT = { metrolink: 2, skidfire: 5 / 3, pulseball: 5 / 3, swarmwatch: 3 / 2 };
  const FILL = ["glowtrail", "bulwark", "colony", "arcfall", "turfline"];
  const ZOOM = { rowstorm: ".rowstorm-area", cards: ".cards-layout" };
  const MIN_HEIGHT = 240;

  // ---- pure helpers (tested in Node) ----
  function stageSize(available, width, aspect) {
    const height = Math.max(MIN_HEIGHT, Math.floor(available));
    if (!aspect) return { width: null, height };
    const fitted = Math.min(width, Math.floor(height * aspect));
    return { width: fitted, height: Math.floor(fitted / aspect) };
  }
  const zoomFactor = (available, height, width, room) =>
    Math.max(0.6, Math.min(3, available / Math.max(1, height), room / Math.max(1, width)));

  let text = null;
  let timer = 0;
  let sized = null;
  const active = () => document.body.classList.contains("minigame-fullscreen");

  function restore() {
    if (sized) for (const name of ["width", "height", "maxHeight", "zoom"]) sized.style[name] = "";
    sized = null;
  }

  function fit() {
    if (!active()) return;
    const panel = document.getElementById("minigames-panel");
    if (panel.hidden) { leave(); return; }
    const game = panel.querySelector("[data-minigame-panel]:not([hidden])");
    const name = game?.dataset.minigamePanel;
    const target = game && (ZOOM[name] ? game.querySelector(ZOOM[name]) : document.getElementById(`${name}-stage`));
    if (sized && sized !== target) restore();
    if (!target || !target.getClientRects().length) return;
    sized = target;
    const before = target.getBoundingClientRect();
    if (ZOOM[name]) {
      target.style.zoom = "";
      const box = target.getBoundingClientRect();
      // The zoomed box is measured in its own units: its content, not the stretched row.
      const width = [...target.children].reduce((sum, child) => sum + child.getBoundingClientRect().width, 0);
      target.style.zoom = String(zoomFactor(window.innerHeight - box.top - 12, box.height, width + 40, box.width));
    } else if (FILL.includes(name) || ASPECT[name]) {
      // Controls under the stage that must stay visible with it.
      const under = { arcfall: "arcfall-aim", metrolink: "metrolink-trains" }[name];
      const aim = under ? document.getElementById(under) : null;
      const below = aim && !aim.hidden ? aim.offsetHeight + 8 : 0;
      // Its own width without a size set is the room of its column.
      target.style.width = "";
      target.style.height = "";
      target.style.maxHeight = "none";
      const room = target.getBoundingClientRect().width;
      const size = stageSize(window.innerHeight - target.getBoundingClientRect().top - below - 12, room, ASPECT[name]);
      if (size.width) target.style.width = `${size.width}px`;
      target.style.height = `${size.height}px`;
    }
    const after = target.getBoundingClientRect();
    // The games draw again at the new size; nothing happens while it stays.
    if (Math.abs(after.width - before.width) > 1 || Math.abs(after.height - before.height) > 1) window.dispatchEvent(new Event("resize"));
  }

  function label() {
    const button = document.getElementById("minigames-fullscreen");
    if (!button || !text) return;
    button.textContent = active() ? `✕ ${text("ui.minigames_fullscreen_exit", "Leave fullscreen")}` : `⛶ ${text("ui.minigames_fullscreen", "Fullscreen")}`;
    button.setAttribute("aria-pressed", String(active()));
  }

  function enter() {
    document.body.classList.add("minigame-fullscreen");
    document.documentElement.requestFullscreen?.().catch(() => {});
    timer = window.setInterval(fit, 300);
    label();
    fit();
  }

  function leave() {
    if (!active()) return;
    document.body.classList.remove("minigame-fullscreen");
    window.clearInterval(timer);
    restore();
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    label();
    window.dispatchEvent(new Event("resize"));
  }

  function applyText(t) {
    text = t;
    label();
    for (const [id, key, fallback] of [["bulwark-zoom-in", "ui.bulwark_zoom_in", "Zoom in"], ["bulwark-zoom-out", "ui.bulwark_zoom_out", "Zoom out"]]) {
      const button = document.getElementById(id);
      if (button) { button.title = t(key, fallback); button.setAttribute("aria-label", t(key, fallback)); }
    }
  }

  function bind(t) {
    applyText(t);
    document.getElementById("minigames-fullscreen").addEventListener("click", () => (active() ? leave() : enter()));
    document.addEventListener("fullscreenchange", () => { if (!document.fullscreenElement) leave(); });
    // Esc leaves, unless a game used it (Bulwark puts its tool away).
    window.addEventListener("keydown", (event) => { if (event.key === "Escape" && !event.defaultPrevented) leave(); });
    window.addEventListener("resize", () => { if (active()) window.requestAnimationFrame(fit); });
  }

  const api = { bind, applyText, stageSize, zoomFactor, ASPECT };
  if (NODE) module.exports = api;
  else window.MinigameFullscreen = api;
})();
