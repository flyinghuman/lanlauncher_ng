// The "Tools" section of the left navigation (LLNG-501): catalog entries of kind "tool", for example a
// netboot image. They are only downloaded (never installed or started) and are not game tiles.
(() => {
  // What a row shows, from the catalog item and its latest sync status ({} while unknown).
  function rowModel(item, status) {
    const percent = Math.max(0, Math.min(100, Math.round(Number(status?.progress_percent) || 0)));
    const active = Boolean(status?.active);
    let phase = "missing";
    if (active && percent < 100) phase = "downloading";
    else if (percent >= 100) phase = "ready";
    return {
      id: String(item?.id || ""),
      title: String(item?.title || item?.id || ""),
      version: String(item?.version || ""),
      sizeGb: Number(item?.size_gb) || 0,
      toolType: String(item?.tool_type || ""),
      phase,
      percent,
      paused: Boolean(status?.distribution_paused),
    };
  }

  // Which buttons a row offers in its phase.
  function actionsFor(model) {
    if (model.phase === "downloading") return ["stop"];
    if (model.phase === "ready") return ["remove"];
    return ["download"];
  }

  function create({ apiGet, t, onVisibility, locale = () => "en" }) {
    const ui = { items: [], status: {}, timer: 0 };
    const list = () => document.getElementById("tools-list");

    function node(tag, className, text) {
      const element = document.createElement(tag);
      if (className) element.className = className;
      if (text !== undefined) element.textContent = text;
      return element;
    }

    function actionLabel(action) {
      return {
        download: t("tools.download", "Download"),
        stop: t("tools.stop", "Stop"),
        remove: t("tools.remove", "Remove downloaded data"),
      }[action];
    }

    function render() {
      const target = list();
      if (!target) return;
      target.textContent = "";
      const empty = document.getElementById("tools-empty");
      if (empty) empty.hidden = ui.items.length > 0;
      for (const item of ui.items) {
        const model = rowModel(item, ui.status[item.id]);
        const row = node("li", `tools-row is-${model.phase}`);
        const head = node("div", "tools-row-head");
        head.append(node("strong", "tools-row-title", model.title));
        const facts = [model.version && `v${model.version}`, model.sizeGb > 0 && `${model.sizeGb.toFixed(1)} GB`]
          .filter(Boolean)
          .join(" · ");
        if (facts) head.append(node("span", "tools-row-facts", facts));
        row.append(head);
        const bar = node("div", "tools-row-bar");
        bar.setAttribute("role", "progressbar");
        bar.setAttribute("aria-valuemin", "0");
        bar.setAttribute("aria-valuemax", "100");
        bar.setAttribute("aria-valuenow", String(model.percent));
        const fill = node("div", "tools-row-fill");
        fill.style.width = `${model.percent}%`;
        bar.append(fill);
        row.append(bar);
        const stateText = {
          missing: t("tools.state_missing", "Not downloaded"),
          downloading: t("tools.state_downloading", "Downloading {percent}%").replace("{percent}", String(model.percent)),
          ready: t("tools.state_ready", "Downloaded"),
        }[model.phase];
        row.append(node("span", "tools-row-state", stateText));
        const buttons = node("div", "tools-row-actions");
        for (const action of actionsFor(model)) {
          const button = node("button", "", actionLabel(action));
          button.type = "button";
          button.dataset.toolAction = action;
          button.dataset.toolId = model.id;
          button.addEventListener("click", () => act(model.id, action));
          buttons.append(button);
        }
        row.append(buttons);
        target.append(row);
      }
    }

    async function pollStatus() {
      await Promise.all(
        ui.items.map(async (item) => {
          const payload = await apiGet(`/catalog/games/${encodeURIComponent(item.id)}/sync-status`).catch(() => null);
          if (payload?.result) ui.status[item.id] = payload.result;
        }),
      );
      render();
    }

    async function act(id, action) {
      const verb = { download: "download-start", stop: "sync-stop", remove: "sync-remove" }[action];
      await apiGet(`/catalog/games/${encodeURIComponent(id)}/${verb}`).catch(() => null);
      await pollStatus();
    }

    // The tab shows when the catalog has a tool; `forceVisible` keeps it for a server (netboot settings).
    async function load({ forceVisible = false } = {}) {
      const payload = await apiGet(`/catalog/games?kind=tool&page_size=0&locale=${encodeURIComponent(locale())}`).catch(() => null);
      ui.items = Array.isArray(payload?.items) ? payload.items : [];
      onVisibility(ui.items.length > 0 || forceVisible);
      render();
      return ui.items.length;
    }

    function start() {
      stop();
      pollStatus().catch(() => {});
      ui.timer = window.setInterval(() => pollStatus().catch(() => {}), 3000);
    }

    function stop() {
      if (ui.timer) window.clearInterval(ui.timer);
      ui.timer = 0;
    }

    return { load, render, start, stop, state: ui };
  }

  const api = { rowModel, actionsFor, create };
  if (typeof module === "object" && module.exports) module.exports = api;
  else window.LLNGTools = api;
})();
