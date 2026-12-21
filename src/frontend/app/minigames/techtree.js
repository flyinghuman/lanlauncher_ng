// Upgrade tree of the cooperative minigames (LLNG-532): shows the branches of a game's tree, which step
// unlocks which tower, weapon or turret, and lets a player spend a point on the next step of a path.
// The server owns the points and checks every step; this file only draws and sends the click.
(() => {
  const NODE = typeof module !== "undefined" && module.exports;

  // The branches in the order they first appear, each with its steps from the first tier up.
  function branches(tree) {
    const order = [];
    const byName = new Map();
    for (const node of tree || []) {
      if (!byName.has(node.branch)) {
        byName.set(node.branch, []);
        order.push(node.branch);
      }
      byName.get(node.branch).push(node);
    }
    return order.map((name) => ({ name, nodes: byName.get(name).sort((a, b) => a.tier - b.tier) }));
  }

  // "done", "open" (can be bought now), "needs-point" (the step before is there, the point is not) or "needs-step".
  function stateOf(node, unlocked, points) {
    if (unlocked.includes(node.id)) return "done";
    if (node.requires && !unlocked.includes(node.requires)) return "needs-step";
    return points > 0 ? "open" : "needs-point";
  }

  const STATE_TEXT = {
    "needs-step": ["ui.techtree_needs_step", "Needs the step before"],
    "needs-point": ["ui.techtree_needs_point", "Needs a point"],
  };

  function element(tag, className, text) {
    const item = document.createElement(tag);
    if (className) item.className = className;
    if (text !== undefined) item.textContent = text;
    return item;
  }

  // options: tree, unlocked (ids), points, canSpend, t, onUnlock(nodeId)
  function render(container, options) {
    const { tree, unlocked = [], points = 0, canSpend = false, t, onUnlock } = options;
    container.replaceChildren();
    if (!tree || !tree.length) return;
    const head = element("div", "techtree-head");
    head.append(element("strong", "", t("ui.techtree_title", "Upgrade tree")),
      element("span", "techtree-points", t("ui.techtree_points", "Points: {n}").replace("{n}", String(points))));
    container.append(head, element("p", "settings-hint", t("ui.techtree_hint", "")));
    const grid = element("div", "techtree-grid");
    for (const { name, nodes } of branches(tree)) {
      const column = element("div", "techtree-branch");
      column.append(element("h4", "", t(`ui.techtree_branch_${name}`, name)));
      nodes.forEach((node, index) => {
        const [kind, item] = node.unlocks;
        const state = stateOf(node, unlocked, points);
        const button = element("button", `techtree-node is-${state}`);
        button.type = "button";
        button.dataset.node = node.id;
        button.disabled = state !== "open" || !canSpend;
        button.setAttribute("aria-pressed", String(state === "done"));
        const title = element("strong", "", `${node.tier}. ${t(`ui.techtree_item_${item}`, item)}`);
        const meta = element("small", "", t(`ui.techtree_kind_${kind}`, kind));
        const text = element("span", "", t(`ui.techtree_desc_${item}`, ""));
        const status = state === "done" ? t("ui.techtree_unlocked", "Unlocked")
          : state === "open" ? t("ui.techtree_unlock", "Unlock") : t(...STATE_TEXT[state]);
        button.append(title, meta, text, element("em", "", status));
        button.addEventListener("click", () => onUnlock && onUnlock(node.id));
        column.append(button);
        if (index < nodes.length - 1) column.append(element("div", "techtree-link", "↓"));
      });
      grid.append(column);
    }
    container.append(grid);
  }

  // The tree sits in a dialog so it takes no room on the game page: the button opens it, Close, Escape and a
  // click beside the dialog shut it. ids: open (button), dialog (backdrop), body, close.
  function bindDialog(ids, t) {
    const open = document.getElementById(ids.open);
    const dialog = document.getElementById(ids.dialog);
    const close = document.getElementById(ids.close);
    const hide = () => { dialog.hidden = true; };
    if (!dialog.dataset.bound) {
      dialog.dataset.bound = "1";
      open.addEventListener("click", () => { if (!open.hidden) dialog.hidden = false; });
      close.addEventListener("click", hide);
      dialog.addEventListener("click", (event) => { if (event.target === dialog) hide(); });
      document.addEventListener("keydown", (event) => { if (event.key === "Escape" && !dialog.hidden) hide(); });
    }
    return {
      body: document.getElementById(ids.body),
      // available: the tree can be used now; the button names the points so a spendable one is noticed.
      update(available, points) {
        open.hidden = !available;
        if (!available) dialog.hidden = true;
        open.textContent = t("ui.techtree_open", "Upgrade tree ({n})").replace("{n}", String(points || 0));
        close.textContent = t("ui.techtree_close", "Close");
        open.classList.toggle("is-ready", available && points > 0);
      },
    };
  }

  const api = { branches, stateOf, render, bindDialog };
  if (NODE) module.exports = api;
  else window.MinigameTechTree = api;
})();
