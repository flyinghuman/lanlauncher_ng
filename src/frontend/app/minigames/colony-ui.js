// Space Engineer (LLNG-610): the window part. It flies the own astronaut and
// reports where it is; the server decides about parts, runs bots and economy.
// The planet is drawn in plain WebGL2.
(() => {
  const NODE = typeof module !== "undefined" && module.exports;
  const Controls = NODE ? require("./controls.js") : window.MinigameControls;
  const Core = NODE ? require("./colony-core.js") : window.ColonyCore;
  const playSound = (name) => { if (!NODE) window.MinigameSound?.play(name); };

  const SEND_GAP_MS = 100;
  const STAGE_MIN_PX = 380;
  const STAGE_BOTTOM_PX = 44;
  const ALIVE_MS = 15000;   // the server ends a game nobody has open
  const CLICK_PX = 6;       // a pointer that moved less was a click, not a look around
  const AUTO_SPEED = 9;
  const MAP_PX = 300;       // drawn at twice the shown size, so it stays sharp
  const MAP_GAP_MS = 80;
  const SUIT_COLOURS = [[0.13, 0.9, 1], [1, 0.25, 0.95], [1, 0.7, 0.12], [0.5, 1, 0.23], [0.6, 0.42, 1], [1, 0.3, 0.37]];
  const BUILDING_NAMES = {
    habitat: "Living quarters", canteen: "Canteen", icewell: "Ice well", oxygen: "Oxygen plant", farm: "Fields",
    forest: "Tree dome", mine: "Ore mine", smelter: "Smelter", solar: "Solar plant", wind: "Wind turbines",
    geothermal: "Geothermal plant", battery: "Battery store", hydrogen: "Hydrogen plant", shield: "Shield generator",
    warehouse: "Warehouse", lab: "Research lab", refinery: "Fuel refinery", alloyworks: "Alloy works", factory: "Factory",
    shipyard: "Shipyard",
  };
  const BUILDING_HINTS = {
    habitat: "room for residents", canteen: "meals", icewell: "water from the ice", oxygen: "air to breathe", farm: "food",
    forest: "wood", mine: "ore", smelter: "iron from ore", solar: "power, best in summer", wind: "power, best in winter",
    geothermal: "steady power", battery: "stores power", hydrogen: "stores surplus as hydrogen", shield: "keeps air in and meteorites out",
    warehouse: "more room for every good", lab: "research that unlocks more", refinery: "fuel from water",
    alloyworks: "alloy from iron and ore", factory: "ship machines", shipyard: "builds the spaceship, stage by stage",
  };
  const KIND_NAMES = { foundation: "Foundation", frame: "Frame", wall: "Wall", window: "Window", roof: "Roof", module: "Equipment" };
  const STOCK_NAMES = {
    iron: "Iron", wood: "Wood", ore: "Ore", water: "Water", food: "Food", charge: "Battery", hydrogen: "Hydrogen",
    alloy: "Alloy", fuel: "Fuel", machines: "Machines", research: "Research",
  };
  const GIVES_NAMES = { housing: "Places to live", meals: "Meals", water: "Water supply", oxygen: "Air", food: "Food supply" };
  const STAGE_NAMES = ["hull", "tanks", "engines", "cockpit"];
  const STAGE_TEXT = { hull: "Hull", tanks: "Tanks", engines: "Engines", cockpit: "Cockpit" };
  const NEEDS = { housing: "living quarters", meals: "canteens", water: "water", oxygen: "oxygen", food: "food" };
  const STATIC_TEXT = [
    ["colony-rules", "ui.colony_rules", "Build a colony on a distant planet, together. Everybody holds different part types: fetch a part at the landing pad, fly to its glowing place, turn it until it fits and set it. Two goals: grow to 1,000,000 residents and build a spaceship."],
    ["colony-create", "ui.colony_create", "Open a colony"], ["colony-join", "ui.colony_join", "Join"],
    ["colony-leave", "ui.colony_leave", "Leave"], ["colony-start", "ui.colony_start", "Start"],
    ["colony-build-label", "ui.colony_build_label", "Build"], ["colony-players-label", "ui.colony_players", "Builders"],
    ["colony-keys", "ui.colony_keys", "WASD fly, Space up, Shift down, drag the mouse or use the arrow keys to look. 1–6 take a part at the pad, R turns it, E sets it, X puts it away, L brings the landing pad here. Or use the mouse: click the pad to choose a part, a glowing place to set it, a building to see it; right-click turns."],
  ];

  const name = (t, kind) => t(`ui.colony_building_${kind}`, BUILDING_NAMES[kind]);
  const partName = (t, kind) => t(`ui.colony_part_${kind}`, KIND_NAMES[kind]);
  const number = (value) => Math.round(Number(value) || 0).toLocaleString(globalThis.document?.documentElement?.lang || "en");

  // ---- pure helpers (tested in Node) ----
  function statusLine(t, round, selfId) {
    const fill = Controls.fill;
    if (!round) return t("ui.colony_no_round", "No colony is open.");
    if (round.status === "lobby") {
      return fill(t("ui.colony_waiting", "Waiting for builders: {names}"), { names: round.players.map((p) => p.name).join(", ") });
    }
    const flow = Controls.flowText(t, round, 0);
    if (flow) return flow;
    if (round.status === "finished") return t("ui.colony_saved", "The colony is saved. Open it again to build on.");
    if (!round.players.some((player) => player.client_id === selfId)) return t("ui.colony_watching", "You are watching. Join to help.");
    return t("ui.colony_running", "Build together: everybody holds other parts.");
  }

  // The builder's part types with the number of places that could take one now.
  function neededParts(board, kinds) {
    return kinds.map((kind) => ({
      kind,
      count: board.buildings.reduce((sum, b) => sum + (b.project ? b.parts.filter((p) => p[1] === kind && !p[6] && p[8]).length : 0), 0),
    }));
  }

  // One condition of the server, [key, have, need, met], in words.
  function conditionText(t, [key, have, need, met]) {
    const fill = Controls.fill, mark = met ? "✓" : "✗";
    let text;
    if (key.startsWith("building:")) text = fill(t("ui.colony_cond_building", "{name} stands"), { name: name(t, key.slice(9)) });
    else if (key === "research") text = fill(t("ui.colony_cond_research", "Research {have} of {need}"), { have: number(have), need: number(need) });
    else if (key === "lab") text = fill(t("ui.colony_cond_lab", "Research lab level {need} (now {have})"), { have, need });
    else if (key === "power") text = t("ui.colony_cond_power", "Enough power");
    else if (key === "intact") text = t("ui.colony_cond_intact", "Finished and undamaged");
    else if (key === "sites") text = fill(t("ui.colony_cond_sites", "A free building site ({have} of {need} in use)"), { have, need });
    else text = `${t(`ui.colony_stock_${key}`, STOCK_NAMES[key])} ${number(have)} / ${number(need)}`;
    return `${mark} ${text}`;
  }

  // What a building does right now, one line each; the server works out the numbers.
  function productionLines(t, info) {
    const fill = Controls.fill, now = info.production, lines = [];
    const stock = (key) => t(`ui.colony_stock_${key}`, STOCK_NAMES[key]);
    const amount = (value) => (Math.round(value * 10) / 10).toLocaleString(globalThis.document?.documentElement?.lang || "en");
    for (const [key, value] of Object.entries(now.makes)) lines.push({ text: fill(t("ui.colony_makes", "Makes {amount} {what} a second"), { amount: amount(value), what: stock(key) }) });
    for (const [key, value] of Object.entries(now.uses)) lines.push({ text: fill(t("ui.colony_uses", "Uses {amount} {what} a second"), { amount: amount(value), what: stock(key) }) });
    if (now.power > 0) lines.push({ text: fill(t("ui.colony_gives_power", "Power: +{amount}"), { amount: amount(now.power) }) });
    if (now.power < 0) lines.push({ text: fill(t("ui.colony_takes_power", "Needs power: {amount}"), { amount: amount(-now.power) }) });
    for (const [key, value] of Object.entries(now.gives)) lines.push({ text: `${t(`ui.colony_gives_${key}`, GIVES_NAMES[key])}: ${number(value)}` });
    for (const [key, value] of Object.entries(now.stores)) lines.push({ text: fill(t("ui.colony_holds", "Stores {amount} {what}"), { amount: number(value), what: stock(key) }) });
    if (now.shield > 0) lines.push({ text: fill(t("ui.colony_gives_shield", "Shield: {amount}"), { amount: number(now.shield) }) });
    for (const reason of now.reasons) {
      const [why, what] = reason.split(":");
      const text = why === "full" ? t("ui.colony_why_full", "Stopped: the store is full.")
        : why === "missing" ? fill(t("ui.colony_why_missing", "Slowed: not enough {what}."), { what: stock(what) })
          : why === "power" ? t("ui.colony_why_power", "Slowed: not enough power.")
            : t("ui.colony_why_winter", "Winter: less food and wood.");
      lines.push({ text, warn: true });
    }
    return lines;
  }

  // What to do next, in one line.
  function hint(t, board, me, slot, atDepot) {
    const fill = Controls.fill;
    if (!me) return "";
    if (!me.carry && !board.buildings.some((building) => building.project)) return t("ui.colony_hint_plan", "Choose what to build next in the list on the right.");
    if (me.carry) {
      if (!slot) return fill(t("ui.colony_hint_no_slot", "No free place for your {part} yet: others have to build first. X puts it away."), { part: partName(t, me.carry) });
      if (slot.distance > 4.5) return fill(t("ui.colony_hint_fly", "Fly to the glowing place ({metres} m)."), { metres: Math.round(slot.distance) });
      if (!slot.fits) return t("ui.colony_hint_turn", "Turn the part with R until it fits.");
      return t("ui.colony_hint_place", "E: set the part.");
    }
    const usable = me.kinds.filter((kind) => board.buildings.some((b) => b.project && b.parts.some((p) => p[1] === kind && !p[6] && p[8])));
    if (!usable.length) return t("ui.colony_hint_wait", "Your parts are not needed right now: the others are building their share.");
    const list = usable.map((kind) => `${me.kinds.indexOf(kind) + 1} ${partName(t, kind)}`).join(", ");
    return fill(atDepot ? t("ui.colony_hint_take", "Take a part: {parts}") : t("ui.colony_hint_depot", "Fly to the landing pad for: {parts}"), { parts: list });
  }

  function create(ctx) {
    const t = (key, fallback) => ctx.t(key, fallback);
    const node = (id) => document.getElementById(id);
    const sound = (name) => { if (ctx.isActive()) playSound(name); };
    const shared = { round: null, selfId: "", canManage: false, rules: null, board: null, economy: null, terrain: null };
    const body = { x: 5, y: 1, z: 0, vx: 0, vy: 0, vz: 0, yaw: 0 };
    const view = { yaw: -Math.PI / 2, pitch: 0.45, distance: 11, held: new Set(), frame: 0, last: 0, sent: 0, seq: 0, turn: 0, placed: false, message: "", meteor: null, gl: null, others: new Map(), menu: "", camera: null, mapped: 0, auto: null, moving: null, hud: null, info: null, shown: null, asked: 0, liftoff: 0, economyShown: "" };
    let controls = null;

    const me = () => shared.round?.players.find((player) => player.client_id === shared.selfId) || null;
    const running = () => shared.round?.status === "running" && !shared.round.paused;
    const playing = () => Boolean(me() && running());

    async function load() {
      let result;
      try {
        result = await ctx.partyAction("colony.state");
      } catch (error) {
        view.message = ctx.partyErrorText(error);
        render();
        return;
      }
      const before = shared.round?.id;
      shared.round = result.round || null;
      shared.selfId = result.client_id;
      shared.canManage = Boolean(result.can_manage);
      shared.rules = result.rules;
      shared.board = result.board || { buildings: [], options: {}, upgrades: [], full: [] };
      shared.economy = result.economy || null;
      shared.terrain = result.terrain || { things: [] };
      const mine = me();
      if (mine && (before !== shared.round.id || !view.placed)) {
        Object.assign(body, { x: mine.x, y: mine.y, z: mine.z, vx: 0, vy: 0, vz: 0 });
        view.turn = mine.turn;
        view.placed = true;
        // Look at the building site, or at the landing pad.
        const site = shared.board.buildings.find((building) => building.project) || { x: 0, z: 0 };
        view.yaw = Math.atan2(site.x - mine.x, site.z - mine.z);
      }
      if (view.gl) view.gl.dirty = true;
      if (!shared.round || shared.round.status !== "running") { view.hud = null; view.moving = null; view.auto = null; view.liftoff = 0; }
      render();
      refreshInfo(true);
      ensureLoop();
    }

    async function action(type, extra = {}) {
      try {
        view.message = "";
        await ctx.partyAction(`colony.${type}`, { ...(shared.round ? { round: shared.round.id } : {}), ...extra });
      } catch (error) {
        view.message = ctx.partyErrorText(error);
        sound("stop");
        render();
        return false;
      }
      if (["create", "join", "leave", "start", "reset", "stop"].includes(type)) await load();
      return true;
    }

    function onBoard(data) {
      if (!shared.round || data.round !== shared.round.id) return;
      if (!shared.board || !Core.applyUpdate(shared.board, data.update)) { load().catch(() => {}); return; }
      shared.round.players = data.players;
      shared.economy = data.economy;
      if (view.gl) view.gl.dirty = true;
      render();
      refreshInfo();
      ensureLoop();
    }

    function onTick(data) {
      if (!shared.round || data.round !== shared.round.id) return;
      const byId = new Map(shared.round.players.map((player) => [player.client_id, player]));
      let changed = false;
      for (const [id, x, y, z, yaw, carry, turn] of data.players) {
        const player = byId.get(id);
        if (!player) continue;
        if (player.carry !== carry) changed = true;
        Object.assign(player, { x, y, z, yaw, carry, turn });
      }
      if (changed) { render(); refreshInfo(); }
      ensureLoop();
    }

    function slotFor(mine, reach) {
      if (!mine?.carry || !shared.board) return null;
      return Core.findSlot(shared.board, mine.carry, view.turn, [body.x, body.y, body.z], shared.rules, reach);
    }

    const atDepot = () => shared.rules && Math.hypot(body.x - depot()[0], body.y - 1, body.z - depot()[1]) <= shared.rules.depot_reach;

    function report(now, force = false) {
      if (!playing() || (!force && now - view.sent < SEND_GAP_MS)) return Promise.resolve();
      view.sent = now;
      view.seq += 1;
      return ctx.partyAction("colony.input", { round: shared.round.id, x: body.x, y: body.y, z: body.z, yaw: body.yaw, turn: view.turn, seq: view.seq }).catch(() => {});
    }

    async function place(chosen = null) {
      const slot = chosen || slotFor(me(), shared.rules.reach);
      if (!slot || !me()?.carry) return;
      await report(performance.now(), true);
      if (await action("place", { building: slot.building, part: slot.part, turn: view.turn })) sound("drop");
    }

    async function take(index) {
      const kind = me()?.kinds[index];
      if (!kind) return;
      await report(performance.now(), true);
      if (await action("take", { kind })) sound("pickup");
    }

    // ---- the mouse and the HUD ------------------------------------------------------
    const canSteer = () => Boolean(shared.round && (shared.canManage || shared.round.creator_id === shared.selfId));
    const depot = () => shared.board?.depot || [0, 0];
    const depotFits = (x, z) => Math.hypot(x - shared.rules.hub[0], z - shared.rules.hub[1]) >= 7
      && shared.board.buildings.every((building) => Math.hypot(building.x - x, building.z - z) >= 9);

    function closeHud() {
      view.hud = null;
      view.info = null;
      renderHud();
      node("colony-canvas").focus({ preventScroll: true });
    }

    async function moveDepot(x, z) {
      view.moving = null;
      if (await action("depot", { x, z })) sound("drop");
      render();
    }

    async function openParts() {
      view.hud = { type: "parts" };
      renderHud();
    }

    function openBuilding(building) {
      view.hud = { type: "building", building };
      view.info = null;
      refreshInfo(true);
    }

    async function refreshInfo(now = false) {
      const hud = view.hud;
      if (hud?.type !== "building") { renderHud(); return; }
      if (!now && performance.now() - view.asked < 900) return;
      view.asked = performance.now();
      let info;
      try {
        info = await ctx.partyAction("colony.inspect", { round: shared.round.id, building: hud.building });
      } catch {
        if (view.hud === hud) closeHud();
        return;
      }
      if (view.hud !== hud) return;
      view.info = info;
      renderHud();
    }

    // What the HUD shows: a title, lines of text and buttons.
    function hudContent() {
      const mine = me(), lines = [], buttons = [];
      if (view.hud.type === "parts") {
        if (!mine) return null;
        neededParts(shared.board, mine.kinds).forEach(({ kind, count }, index) => {
          buttons.push({ text: `${index + 1} ${partName(t, kind)} – ${Controls.fill(t("ui.colony_needed", "{count} needed"), { count })}`, off: !playing(), primary: count > 0,
            run: () => { closeHud(); take(index); } });
        });
        return { title: t("ui.colony_take_title", "Which part?"), lines, buttons };
      }
      const info = view.info;
      if (!info) return null;
      const state = info.damaged ? t("ui.colony_damaged", "Damaged: it needs repair.") : info.project === "upgrade" ? t("ui.colony_upgrading", "Upgrade")
        : info.project === "build" ? t("ui.colony_building", "Under construction") : "";
      lines.push({ text: Controls.fill(t("ui.colony_level", "Level {level} of {max}"), { level: info.level, max: info.max_level }) });
      if (state) lines.push({ text: state, warn: info.damaged });
      if (info.level) {
        lines.push({ text: info.connected ? t("ui.colony_connected", "Connected to the rail tubes.") : t("ui.colony_unconnected", "Waiting for the building crew to lay the rail tube."), warn: !info.connected });
        lines.push(...productionLines(t, info));
      }
      const ship = shared.economy?.ship;
      if (info.kind === "shipyard" && ship) {
        STAGE_NAMES.forEach((stage, index) => lines.push({ text: `${index < ship.stages ? "✓" : "○"} ${t(`ui.colony_stage_${stage}`, STAGE_TEXT[stage])}` }));
        lines.push({ text: Controls.fill(t("ui.colony_ship_fuel", "Fuel aboard: {have} of {need}"), { have: number(ship.fuel), need: number(ship.fuel_needed) }) });
        if (ship.ready && !ship.launched) buttons.push({ text: t("ui.colony_launch", "Launch the spaceship"), off: !playing(), primary: true, run: () => action("launch") });
      }
      if (info.upgrade.length) {
        lines.push({ text: Controls.fill(t("ui.colony_upgrade_needs", "Level {level} needs:"), { level: info.level + 1 }), head: true });
        for (const row of info.upgrade) lines.push({ text: conditionText(t, row), warn: !row[3] });
        buttons.push({ text: t("ui.colony_upgrade_start", "Start the upgrade"), primary: true, off: !playing() || info.upgrade.some((row) => !row[3]),
          run: async () => { if (await action("plan", { building: info.id })) { sound("pickup"); refreshInfo(true); } } });
      }
      if (info.project === "build" && canSteer()) buttons.push({ text: t("ui.colony_cancel_site", "Tear down (material comes back)"), off: !playing(), run: async () => { if (await action("cancel", { building: info.id })) closeHud(); } });
      return { title: name(t, info.kind), lines, buttons };
    }

    // Stock numbers change every second. Only the lines are written again then: a button that
    // was replaced between press and release would swallow the click.
    function renderHud() {
      const panel = node("colony-hud");
      const content = view.hud && shared.board ? hudContent() : null;
      panel.hidden = !content;
      if (!content) { view.shown = null; panel.replaceChildren(); return; }
      if (!view.shown) {
        const head = document.createElement("header");
        const title = document.createElement("h4");
        const close = document.createElement("button");
        close.type = "button";
        close.textContent = "✕";
        close.addEventListener("click", closeHud);
        head.append(title, close);
        const text = document.createElement("div"), actions = document.createElement("div");
        text.className = actions.className = "colony-hud-part";
        panel.replaceChildren(head, text, actions);
        view.shown = { title, close, text, actions, lines: "", buttons: "", run: [] };
      }
      const shown = view.shown;
      shown.title.textContent = content.title;
      shown.close.setAttribute("aria-label", t("ui.colony_close", "Close"));
      const lines = JSON.stringify(content.lines);
      if (lines !== shown.lines) {
        shown.lines = lines;
        shown.text.replaceChildren(...content.lines.map((line) => {
          const item = document.createElement("p");
          item.textContent = line.text;
          item.classList.toggle("colony-warn", Boolean(line.warn));
          item.classList.toggle("colony-hud-head", Boolean(line.head));
          return item;
        }));
      }
      shown.run = content.buttons.map((entry) => entry.run);
      const buttons = JSON.stringify(content.buttons.map((b) => [b.text, b.off, b.primary]));
      if (buttons === shown.buttons) return;
      shown.buttons = buttons;
      shown.actions.replaceChildren(...content.buttons.map((entry, index) => {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = entry.text;
        button.disabled = entry.off;
        button.classList.toggle("colony-primary", Boolean(entry.primary));
        button.addEventListener("click", () => { shown.run[index](); node("colony-canvas").focus({ preventScroll: true }); });
        return button;
      }));
    }

    function renderTools() {
      const mine = me(), active = playing();
      node("colony-tools").hidden = !active;
      node("colony-move").textContent = view.moving ? t("ui.colony_move_cancel", "Cancel moving") : t("ui.colony_move", "Move landing pad");
      node("colony-turn").hidden = !mine?.carry;
      node("colony-away").hidden = !mine?.carry;
    }

    function pointerRay(event) {
      const canvas = node("colony-canvas"), box = canvas.getBoundingClientRect(), camera = view.camera;
      return Core.viewRay(camera.eye, camera.target, camera.fov, box.width / box.height,
        ((event.clientX - box.left) / box.width) * 2 - 1, 1 - ((event.clientY - box.top) / box.height) * 2);
    }

    function turnPart() {
      if (!playing()) return;
      view.turn = (view.turn + 1) % 4;
      report(performance.now(), true);
      sound("rotate");
    }

    // Fly there on its own, then do the thing; any flying key takes over.
    function flyTo(at, within, then) {
      view.auto = { at, within, then };
      ensureLoop();
    }

    function onClick(event) {
      if (!view.camera || !shared.board) return;
      const ray = pointerRay(event);
      const mine = me();
      if (view.moving) {
        const ground = Core.pick({ buildings: [], depot: [1e9, 1e9] }, shared.rules, ray);
        if (ground && playing()) moveDepot(ground.at[0], ground.at[2]);
        return;
      }
      const hit = Core.pick(shared.board, shared.rules, ray, mine?.carry || "");
      view.auto = null;
      if (!hit || hit.type === "ground") { closeHud(); return; }
      if (hit.type === "building") { openBuilding(hit.building); return; }
      closeHud();
      if (!playing()) return;
      if (hit.type === "pad") flyTo([hit.at[0], 1.5, hit.at[2]], shared.rules.depot_reach - 3, openParts);
      else flyTo([hit.at[0], hit.at[1], hit.at[2]], shared.rules.reach - 1.5, () => place({ building: hit.building, part: hit.part }));
    }

    function goal() {
      const mine = me();
      if (!playing() || !view.placed || !shared.board) return null;
      return Core.nextTarget(shared.board, mine, slotFor(mine, Infinity), [body.x, body.y, body.z]);
    }

    function drawMap(now, force = false) {
      const canvas = node("colony-map");
      const shown = Boolean(shared.round?.status === "running" && shared.board && shared.rules);
      canvas.hidden = !shown;
      if (!shown || (!force && now - view.mapped < MAP_GAP_MS)) return;
      view.mapped = now;
      const paint = canvas.getContext("2d");
      const mine = me(), next = goal(), board = shared.board;
      const at = mine && view.placed ? [body.x, body.z] : null;
      const places = [...board.buildings.map((b) => [b.x, b.z]), depot(), shared.rules.hub, ...(at ? [at] : [])];
      const radius = Math.max(35, ...places.map(([x, z]) => Math.hypot(x, z) + 8));
      const spot = (x, z) => Core.mapPoint(x, z, view.yaw, radius, MAP_PX);
      const rgb = (colour) => `rgb(${colour.map((v) => Math.round(v * 255)).join(",")})`;
      const square = ([x, z], size, colour, open = false) => {
        const [px, py] = spot(x, z);
        paint.fillStyle = paint.strokeStyle = colour;
        if (open) { paint.lineWidth = 3; paint.strokeRect(px - size / 2, py - size / 2, size, size); }
        else paint.fillRect(px - size / 2, py - size / 2, size, size);
      };
      const dot = ([x, z], size, colour) => {
        paint.fillStyle = colour;
        paint.beginPath();
        paint.arc(...spot(x, z), size, 0, Math.PI * 2);
        paint.fill();
      };
      paint.clearRect(0, 0, MAP_PX, MAP_PX);
      for (const building of board.buildings) square([building.x, building.z], 12, rgb(Core.BUILDING_COLOURS[building.kind]), Boolean(building.project));
      square(shared.rules.hub, 10, "#22e5ff");
      square(depot(), 16, "#ffcc33");
      for (const player of shared.round.players) {
        if (player.client_id !== shared.selfId) dot([player.x, player.z], 5, rgb(SUIT_COLOURS[(player.slot - 1) % SUIT_COLOURS.length]));
      }
      if (!at) return;
      if (next) {
        const end = [next.at[0], next.at[2]];
        paint.strokeStyle = "#39ff88";
        paint.lineWidth = 3;
        paint.setLineDash([7, 6]);
        paint.beginPath();
        paint.moveTo(...spot(...at));
        paint.lineTo(...spot(...end));
        paint.stroke();
        paint.setLineDash([]);
        paint.beginPath();
        paint.arc(...spot(...end), 10 + 3 * Math.sin(now / 200), 0, Math.PI * 2);
        paint.stroke();
      }
      // Oneself: a wedge that points where the astronaut looks.
      const [x, y] = spot(...at);
      paint.save();
      paint.translate(x, y);
      paint.rotate(view.yaw - body.yaw);
      paint.fillStyle = "#ffffff";
      paint.beginPath();
      paint.moveTo(0, -13);
      paint.lineTo(9, 9);
      paint.lineTo(0, 4);
      paint.lineTo(-9, 9);
      paint.closePath();
      paint.fill();
      paint.restore();
    }

    function autopilot(seconds) {
      const auto = view.auto;
      const delta = auto.at.map((value, i) => value - [body.x, body.y, body.z][i]);
      const distance = Math.hypot(...delta);
      if (distance <= auto.within) {
        view.auto = null;
        body.vx = body.vy = body.vz = 0;
        auto.then();
        return;
      }
      const step = Math.min(distance, AUTO_SPEED * seconds) / distance;
      body.x += delta[0] * step;
      body.y = Math.max(1, body.y + delta[1] * step);
      body.z += delta[2] * step;
      body.yaw = Math.atan2(delta[0], delta[2]);
    }

    // ---- drawing ------------------------------------------------------------------
    function createRenderer(canvas) {
      const G = window.GlowtrailGL;
      const gl = canvas.getContext("webgl2", { antialias: true });
      if (!gl || !G) return null;
      const compile = (type, source) => {
        const shader = gl.createShader(type);
        gl.shaderSource(shader, source);
        gl.compileShader(shader);
        return shader;
      };
      const program = gl.createProgram();
      gl.attachShader(program, compile(gl.VERTEX_SHADER, `#version 300 es
        layout(location=0) in vec3 p; layout(location=1) in vec3 n; layout(location=2) in vec4 c;
        uniform mat4 m; out vec4 colour; out float depth;
        void main() {
          float light = 0.45 + 0.55 * max(0.0, dot(n, normalize(vec3(0.5, 0.8, 0.3))));
          colour = vec4(c.rgb * light, c.a); gl_Position = m * vec4(p, 1.0); depth = gl_Position.w;
        }`));
      gl.attachShader(program, compile(gl.FRAGMENT_SHADER, `#version 300 es
        precision mediump float; in vec4 colour; in float depth; uniform vec3 fog; out vec4 result;
        void main() { float f = clamp((depth - 60.0) / 200.0, 0.0, 0.85); result = vec4(mix(colour.rgb, fog, f), colour.a); }`));
      gl.linkProgram(program);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null;
      const uniforms = { m: gl.getUniformLocation(program, "m"), fog: gl.getUniformLocation(program, "fog") };
      const mesh = () => {
        const array = gl.createVertexArray(), buffer = gl.createBuffer();
        gl.bindVertexArray(array);
        gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
        const stride = Core.FLOATS * 4;
        [[0, 3, 0], [1, 3, 12], [2, 4, 24]].forEach(([location, size, offset]) => {
          gl.enableVertexAttribArray(location);
          gl.vertexAttribPointer(location, size, gl.FLOAT, false, stride, offset);
        });
        return { array, buffer, count: 0 };
      };
      const upload = (target, data, usage) => {
        gl.bindBuffer(gl.ARRAY_BUFFER, target.buffer);
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), usage);
        target.count = data.length / Core.FLOATS;
      };
      return { gl, G, program, uniforms, mesh, upload, still: mesh(), tubes: mesh(), sites: mesh(), moving: mesh(), clear: mesh(), settled: "", laid: "", dirty: true };
    }

    function pushBuildings(out, buildings) {
      for (const building of buildings) {
        for (const part of building.parts) {
          if (!part[6]) continue;
          Core.pushShape(out, Core.partBoxes(part[1], building.kind, shared.rules), Core.partPosition(building, part, shared.rules), part[5]);
        }
      }
      return out;
    }

    // A grown colony takes many milliseconds to mesh, so finished buildings are
    // only rebuilt when their set changes; building sites follow every part.
    const settled = () => (shared.board?.buildings || []).filter((building) => !building.project);
    // The first rock tells planets apart: a reset starts again with the same building numbers.
    const settledKey = () => `${shared.economy?.season}|${shared.terrain?.things?.[0]}|${settled().map((building) => `${building.id}:${building.parts.length}`).join()}`;

    // ---- rail tubes, the landing pad and the ship -------------------------------
    const places = () => new Map(shared.board.buildings.map((building) => [building.id, [building.x, building.z]]));

    function pushRail(out, from, to, height, width, colour) {
      const dx = to[0] - from[0], dz = to[1] - from[1];
      if (Math.abs(dx) + Math.abs(dz) < 0.01) return;
      Core.pushBox(out, from[0] + dx / 2, height, from[1] + dz / 2, Math.abs(dx) + width, width, Math.abs(dz) + width, colour);
    }

    // Changes rarely: pad, terminal and tubes. A tube under construction grows with the crew.
    function tubeMesh() {
      const out = [], [px, pz] = depot(), [hx, hz] = shared.rules.hub;
      Core.pushBox(out, px, 0.06, pz, 9, 0.12, 9, [0.24, 0.27, 0.34]);
      Core.pushBox(out, px, 0.14, pz, 5, 0.06, 0.6, [1, 0.8, 0.2]);
      Core.pushBox(out, px, 0.14, pz, 0.6, 0.06, 5, [1, 0.8, 0.2]);
      for (const corner of [[-4, -4], [4, -4], [-4, 4], [4, 4]]) Core.pushBox(out, px + corner[0], 1, pz + corner[1], 0.3, 2, 0.3, [0.13, 0.9, 1]);
      Core.pushBox(out, hx, 0.8, hz, 4, 1.6, 4, [0.3, 0.34, 0.45]);
      Core.pushBox(out, hx, 1.9, hz, 2.4, 0.6, 2.4, [0.13, 0.9, 1]);
      const at = places();
      for (const [from, to, done] of shared.economy?.tubes || []) {
        const start = to === 0 ? shared.rules.hub : at.get(to), end = at.get(from);
        if (!start || !end) continue;
        const points = [start, [start[0], end[1]], end];
        let left = Core.pathLength(points) * done;
        for (let i = 1; i < points.length && left > 0; i += 1) {
          const length = Core.pathLength([points[i - 1], points[i]]);
          const stop = length > left ? Core.alongPath([points[i - 1], points[i]], left) : points[i];
          pushRail(out, points[i - 1], stop, 0.75, 0.45, [0.5, 0.56, 0.68]);
          for (let s = 3; s < Math.min(length, left); s += 6) {
            const post = Core.alongPath([points[i - 1], points[i]], s);
            Core.pushBox(out, post[0], 0.27, post[1], 0.22, 0.55, 0.22, [0.28, 0.3, 0.38]);
          }
          left -= length;
        }
      }
      return out;
    }

    const tubeKey = () => `${depot()}|${(shared.economy?.tubes || []).join(";")}|${shared.board?.buildings.length}`;

    // Goods ride from the works to the terminal, ingredients from there to the works.
    function pushGoods(out, now) {
      const tubes = shared.economy?.tubes || [];
      if (!tubes.length) return;
      const at = places(), done = new Set(tubes.filter((tube) => tube[2] >= 1).map((tube) => tube[0]));
      const stopped = shared.round?.paused || shared.round?.status !== "running";
      if (!stopped) view.flow = now;
      const seconds = (view.flow || 0) / 1000;
      for (const building of shared.board.buildings) {
        const spec = shared.rules.specs[building.kind];
        if (!done.has(building.id) || building.damaged || !building.level || !spec.makes) continue;
        const path = Core.tubePath(tubes, at, shared.rules.hub, building.id), length = Core.pathLength(path);
        if (!length) continue;
        const ride = (good, backwards, offset) => {
          const travelled = (seconds * 6 + offset) % length;
          const spot = Core.alongPath(path, backwards ? length - travelled : travelled);
          Core.pushBox(out, spot[0], 1.2, spot[1], 0.55, 0.45, 0.55, Core.GOODS_COLOURS[good]);
        };
        Object.keys(spec.makes).forEach((good, i) => ride(good, false, building.id * 7 + i * 3));
        Object.keys(spec.uses || {}).forEach((good, i) => ride(good, true, building.id * 11 + i * 5));
      }
    }

    // The automatic building crew: a cart and its drone at the growing end of the tube.
    function pushCrew(out, now) {
      const tube = (shared.economy?.tubes || []).find((item) => item[2] < 1);
      if (!tube) return;
      const at = places(), start = tube[1] === 0 ? shared.rules.hub : at.get(tube[1]), end = at.get(tube[0]);
      if (!start || !end) return;
      const points = [start, [start[0], end[1]], end];
      const [x, z] = Core.alongPath(points, Core.pathLength(points) * tube[2]);
      Core.pushBox(out, x, 0.45, z, 1.3, 0.6, 1.3, [1, 0.75, 0.1]);
      Core.pushBox(out, x, 2.2 + 0.3 * Math.sin(now / 220), z, 0.7, 0.25, 0.7, [1, 0.75, 0.1]);
      if (Math.floor(now / 140) % 2) Core.pushBox(out, x, 1.2, z, 0.2, 0.2, 0.2, [1, 1, 0.8]);
    }

    // The ship grows beside the shipyard, one stage at a time, and flies when launched.
    function pushShip(out, ghosts, now) {
      const ship = shared.economy?.ship;
      const yard = shared.board?.buildings.find((building) => building.kind === "shipyard");
      if (!yard || !ship) return;
      const age = view.liftoff ? (now - view.liftoff) / 1000 : 0;
      if (ship.launched && (!view.liftoff || age > 8)) return;
      const x = yard.x + 6.5, z = yard.z, lift = age > 1 ? (age - 1) ** 2 * 3 : 0;
      if (ship.stages >= 1) Core.pushBox(out, x, 3 + lift, z, 2.2, 5, 2.2, [0.9, 0.92, 0.96]);
      if (ship.stages >= 2) for (const side of [-1.6, 1.6]) Core.pushBox(out, x + side, 2.4 + lift, z, 0.9, 3.8, 0.9, [1, 0.55, 0.1]);
      if (ship.stages >= 3) for (const side of [-1.6, 0, 1.6]) Core.pushBox(out, x + side, 0.3 + lift, z, 0.8, 0.6, 0.8, [0.25, 0.27, 0.34]);
      if (ship.stages >= 4) {
        Core.pushBox(out, x, 6.2 + lift, z, 1.6, 1.4, 1.6, [0.9, 0.92, 0.96]);
        Core.pushBox(out, x, 6.3 + lift, z, 1.7, 0.6, 1.7, [0.3, 0.8, 1]);
        Core.pushBox(out, x, 7.4 + lift, z, 0.6, 1.1, 0.6, [1, 0.3, 0.45]);
      }
      if (age > 0.4) for (let i = 0; i < 6; i += 1) {
        const tail = ((now / 90 + i) % 6);
        Core.pushBox(ghosts, x, lift - tail * 1.4, z, 2.4 - tail * 0.3, 1.2, 2.4 - tail * 0.3, [1, 0.6, 0.15], 0.8 - tail * 0.12);
      }
    }

    // Ground, rocks and every finished building.
    function stillMesh() {
      const out = [], rules = shared.rules;
      const winter = shared.economy?.season === "winter";
      const size = 14;
      for (let x = -rules.half - 40; x < rules.half + 40; x += size) {
        for (let z = -rules.half - 40; z < rules.half + 40; z += size) {
          const shade = 0.9 + 0.2 * Math.abs(Math.sin(x * 12.9898 + z * 78.233));
          const ground = winter ? [0.62 * shade, 0.66 * shade, 0.76 * shade] : [0.5 * shade, 0.3 * shade, 0.24 * shade];
          Core.pushBox(out, x + size / 2, -0.5, z + size / 2, size, 1, size, ground);
        }
      }
      for (const [kind, x, z, s] of shared.terrain?.things || []) {
        const colour = kind === "ice" ? [0.75, 0.9, 1] : kind === "crystal" ? [0.6, 0.35, 0.95] : [0.36, 0.24, 0.22];
        if (kind === "crystal") {
          Core.pushBox(out, x, s, z, s * 0.35, s * 2, s * 0.35, colour);
          Core.pushBox(out, x + s * 0.4, s * 0.5, z, s * 0.25, s, s * 0.25, colour);
        } else {
          Core.pushBox(out, x, s * 0.35, z, s * 1.4, s * 0.7, s, colour);
          Core.pushBox(out, x + s * 0.2, s * 0.85, z, s * 0.7, s * 0.4, s * 0.6, colour);
        }
      }
      return pushBuildings(out, settled());
    }

    function draw(now) {
      const canvas = node("colony-canvas"), renderer = view.gl;
      const { gl, G, uniforms } = renderer;
      const box = canvas.getBoundingClientRect();
      const [width, height] = Controls.renderSize(box.width, box.height, window.devicePixelRatio);
      if (canvas.width !== width || canvas.height !== height) { canvas.width = width; canvas.height = height; }
      if (renderer.dirty) {
        const key = settledKey();
        if (key !== renderer.settled) { renderer.upload(renderer.still, stillMesh(), gl.STATIC_DRAW); renderer.settled = key; }
        renderer.upload(renderer.sites, pushBuildings([], (shared.board?.buildings || []).filter((building) => building.project)), gl.DYNAMIC_DRAW);
        renderer.dirty = false;
      }
      const laid = tubeKey();
      if (laid !== renderer.laid) { renderer.upload(renderer.tubes, tubeMesh(), gl.DYNAMIC_DRAW); renderer.laid = laid; }
      const solid = [], ghosts = [], rules = shared.rules;
      const mine = me(), pulse = 0.5 + 0.5 * Math.sin(now / 180);
      for (const player of shared.round?.players || []) {
        const own = player.client_id === shared.selfId;
        let at = [player.x, player.y, player.z], yaw = player.yaw, turn = player.turn;
        if (own && view.placed) { at = [body.x, body.y, body.z]; yaw = body.yaw; turn = view.turn; }
        else {
          // Ease towards the last report, so others and bots glide.
          const shown = view.others.get(player.client_id) || at.slice();
          for (let i = 0; i < 3; i += 1) shown[i] += (at[i] - shown[i]) * 0.2;
          view.others.set(player.client_id, shown);
          at = shown;
        }
        const colour = SUIT_COLOURS[(player.slot - 1) % SUIT_COLOURS.length];
        Core.pushAstronaut(solid, at, yaw, colour);
        if (player.carry) {
          const ahead = [at[0] + Math.sin(yaw) * 1.1, at[1], at[2] + Math.cos(yaw) * 1.1];
          Core.pushShape(solid, Core.partBoxes(player.carry, "", rules), ahead, turn, 1, null, 0.45);
        }
      }
      // Open slots: faint outlines, the own part's places glow, the aimed one shows the fit.
      const aimed = slotFor(mine, rules.reach), guide = aimed || slotFor(mine, Infinity);
      for (const building of shared.board?.buildings || []) {
        if (!building.project) continue;
        const tint = Core.BUILDING_COLOURS[building.kind];
        Core.pushBox(solid, building.x, 0.05, building.z, 9, 0.1, 7, tint.map((v) => v * 0.45));
        for (const part of building.parts) {
          if (part[6]) continue;
          const at = Core.partPosition(building, part, rules);
          const wanted = mine?.carry === part[1] && part[8];
          const isAimed = aimed && aimed.building === building.id && aimed.part === part[0];
          const colour = isAimed ? (aimed.fits ? [0.3, 1, 0.4] : [1, 0.6, 0.1]) : wanted ? [0.2, 0.95, 1] : [0.85, 0.9, 1];
          const alpha = isAimed ? 0.75 : wanted ? 0.35 + 0.25 * pulse : part[8] ? 0.16 : 0.06;
          Core.pushShape(ghosts, Core.partBoxes(part[1], building.kind, rules), at, part[5], alpha, colour);
        }
      }
      if (guide && !aimed) {
        // A beam over the next place for the carried part.
        Core.pushBox(ghosts, guide.at[0], guide.at[1] + 14, guide.at[2], 0.25, 26, 0.25, [0.2, 0.95, 1], 0.5);
      }
      const economy = shared.economy;
      if (economy && economy.shield > 0) {
        const radius = 62, strength = Math.min(1, economy.shield / Math.max(1, economy.shield_needed));
        for (let i = 0; i < 48; i += 1) {
          const angle = (i / 48) * Math.PI * 2;
          Core.pushBox(ghosts, Math.cos(angle) * radius, 2 + 4 * strength, Math.sin(angle) * radius, 0.3, 4 + 8 * strength, 0.3, [0.25, 0.9, 1], 0.25 + 0.2 * pulse);
        }
      }
      if (view.meteor) {
        const age = (now - view.meteor.at) / 1400;
        if (age >= 1) view.meteor = null;
        else {
          const height0 = view.meteor.held ? 22 : 2, drop = height0 + (1 - Math.min(1, age * 1.6)) * 60;
          Core.pushBox(solid, view.meteor.x, drop, view.meteor.z, 1.6, 1.6, 1.6, [1, 0.45, 0.1]);
          if (age > 0.62) Core.pushBox(ghosts, view.meteor.x, height0, view.meteor.z, age * 14, view.meteor.held ? 0.3 : age * 6, age * 14, view.meteor.held ? [0.3, 0.9, 1] : [1, 0.6, 0.2], (1 - age) * 1.4);
        }
      }
      pushGoods(solid, now);
      pushCrew(solid, now);
      pushShip(solid, ghosts, now);
      // The pointer to the next place, floating above the own astronaut.
      const next = goal();
      if (next) {
        const from = [body.x, body.y + 2.3, body.z];
        const dir = next.at.map((value, i) => value - [body.x, body.y, body.z][i]);
        if (Math.hypot(...dir) > 3) Core.pushArrow(ghosts, from, dir, [0.25, 1, 0.45], 0.9 + 0.08 * Math.sin(now / 160), 0.45);
      }
      if (view.moving) {
        const [x, z] = view.moving, colour = depotFits(x, z) ? [0.3, 1, 0.4] : [1, 0.3, 0.3];
        Core.pushBox(ghosts, x, 0.4, z, 9, 0.5, 9, colour, 0.45);
      }
      renderer.upload(renderer.moving, solid, gl.STREAM_DRAW);
      renderer.upload(renderer.clear, ghosts, gl.STREAM_DRAW);

      const target = view.placed && mine ? [body.x, body.y + 1, body.z] : [0, 2, 0];
      const distance = mine ? view.distance : 85;
      const yaw = mine ? view.yaw : now / 9000;
      const pitch = mine ? view.pitch : 0.75;
      const eye = [
        target[0] - Math.sin(yaw) * Math.cos(pitch) * distance,
        Math.max(0.6, target[1] + Math.sin(pitch) * distance),
        target[2] - Math.cos(yaw) * Math.cos(pitch) * distance,
      ];
      view.camera = { eye, target, fov: 1.05 };
      const matrix = G.multiply(G.perspective(1.05, width / height, 0.3, 500), G.lookAt(eye, target, [0, 1, 0]));
      const winter = economy?.season === "winter";
      const sky = winter ? [0.09, 0.11, 0.2] : [0.16, 0.07, 0.16];
      gl.viewport(0, 0, width, height);
      gl.clearColor(sky[0], sky[1], sky[2], 1);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);
      gl.useProgram(renderer.program);
      gl.uniformMatrix4fv(uniforms.m, false, matrix);
      gl.uniform3f(uniforms.fog, sky[0], sky[1], sky[2]);
      for (const mesh of [renderer.still, renderer.tubes, renderer.sites, renderer.moving, renderer.clear]) {
        const seeThrough = mesh === renderer.clear;
        if (seeThrough) { gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false); }
        gl.bindVertexArray(mesh.array);
        gl.drawArrays(gl.TRIANGLES, 0, mesh.count);
        if (seeThrough) { gl.disable(gl.BLEND); gl.depthMask(true); }
      }
    }

    function frame(now) {
      view.frame = 0;
      if (!ctx.isActive() || !shared.rules) { view.held.clear(); window.LLNGFx?.setBusy(false); return; }
      const seconds = Math.min(0.05, view.last ? (now - view.last) / 1000 : 0.016);
      view.last = now;
      const held = view.held;
      if (held.has("arrowleft")) view.yaw += 2 * seconds;
      if (held.has("arrowright")) view.yaw -= 2 * seconds;
      if (held.has("arrowup")) view.pitch = Math.max(-0.1, view.pitch - seconds);
      if (held.has("arrowdown")) view.pitch = Math.min(1.35, view.pitch + seconds);
      if (playing()) {
        const axis = (plus, minus) => (held.has(plus) ? 1 : 0) - (held.has(minus) ? 1 : 0);
        const keys = { forward: axis("w", "s"), side: axis("d", "a"), lift: axis(" ", "shift") };
        if (keys.forward || keys.side || keys.lift) view.auto = null;
        if (view.auto) autopilot(seconds);
        else Core.fly(body, keys, view.yaw, seconds, shared.rules);
        report(now);
      }
      if (view.gl) draw(now);
      drawMap(now);
      renderHint();
      const live = shared.round?.status === "running";
      window.LLNGFx?.setBusy(live);
      if (live) view.frame = window.requestAnimationFrame(frame);
    }

    function ensureLoop() {
      if (view.frame || !ctx.isActive() || !shared.rules) return;
      const stage = node("colony-stage");
      const top = stage.getBoundingClientRect().top + window.scrollY;
      if (!document.fullscreenElement) stage.style.height = `${Math.max(STAGE_MIN_PX, Math.floor(window.innerHeight - top - STAGE_BOTTOM_PX))}px`;
      else stage.style.height = "";
      if (!view.gl) view.gl = createRenderer(node("colony-canvas"));
      node("colony-nogl").hidden = Boolean(view.gl);
      view.last = 0;
      view.frame = window.requestAnimationFrame(frame);
    }

    // ---- panels -------------------------------------------------------------------
    function renderHint() {
      const overlay = node("colony-hint");
      const mine = me();
      let text = mine && running() ? hint(t, shared.board, mine, slotFor(mine, Infinity), atDepot()) : "";
      if (view.moving) text = t("ui.colony_move_hint", "Click where the landing pad should be. Green means it fits there.");
      overlay.hidden = !text;
      if (overlay.textContent !== text) overlay.textContent = text;
    }

    function renderColony() {
      const box = node("colony-economy"), economy = shared.economy;
      box.replaceChildren();
      if (!economy) return;
      const fill = Controls.fill;
      const line = (text, warn = false) => {
        const item = document.createElement("p");
        item.textContent = text;
        item.classList.toggle("colony-warn", warn);
        box.append(item);
      };
      line(fill(t("ui.colony_population", "Residents: {count} of {goal}"), { count: number(economy.population), goal: number(economy.goal) }));
      const progress = document.createElement("progress");
      progress.max = 1;
      // Logarithmic: every tenfold step is visible on the way to a million.
      progress.value = Math.log10(Math.max(1, economy.population)) / Math.log10(economy.goal);
      box.append(progress);
      const season = economy.season === "winter" ? t("ui.colony_winter", "Winter") : t("ui.colony_summer", "Summer");
      line(fill(t("ui.colony_season", "{season}, {seconds} s left"), { season, seconds: economy.season_left }));
      line(fill(t("ui.colony_power", "Power: {made} of {needed} needed"), { made: number(economy.power_made), needed: number(economy.power_needed) }), economy.supplied < 1);
      line(fill(t("ui.colony_shield", "Shield: {have} of {need}"), { have: number(economy.shield), need: number(economy.shield_needed) }), economy.shield < economy.shield_needed);
      line(Object.entries(STOCK_NAMES).map(([key, fallback]) => `${t(`ui.colony_stock_${key}`, fallback)} ${number(economy.stock[key])}`).join(" · "));
      line(fill(t("ui.colony_lacking", "Growth needs more {what}."), { what: t(`ui.colony_need_${economy.lacking}`, NEEDS[economy.lacking]) }), true);
      const ship = economy.ship;
      if (ship) line(fill(t("ui.colony_ship", "Spaceship: stage {stages} of {of}, fuel {fuel} of {need}"), { stages: ship.stages, of: ship.of, fuel: number(ship.fuel), need: number(ship.fuel_needed) }));
      if (economy.won) line(t("ui.colony_won", "One million residents: your colony has made it!"));
      if (ship?.launched) line(t("ui.colony_launched", "Your spaceship is on its way to the stars!"));
    }

    function renderMenu() {
      const menu = node("colony-build");
      const board = shared.board, economy = shared.economy;
      const active = Boolean(playing() && board && economy);
      node("colony-build-label").hidden = !active;
      // Rebuilt only on a change, so buttons do not vanish under the pointer.
      const affordable = (cost) => Object.entries(cost).every(([key, amount]) => economy.stock[key] >= amount);
      const entries = [];
      if (active) {
        const price = (cost) => Object.entries(cost).map(([key, amount]) => `${number(amount)} ${t(`ui.colony_stock_${key}`, STOCK_NAMES[key])}`).join(", ");
        for (const building of board.buildings.filter((item) => item.project)) {
          const open = building.parts.filter((part) => !part[6]).length;
          const label = building.project === "repair" ? t("ui.colony_repair", "Repair") : building.project === "upgrade" ? t("ui.colony_upgrading", "Upgrade") : t("ui.colony_building", "Under construction");
          entries.push({ text: `${label}: ${name(t, building.kind)} – ${Controls.fill(t("ui.colony_parts_left", "{count} parts left"), { count: open })}`,
            title: "", off: false, run: () => openBuilding(building.id) });
        }
        for (const [kind, option] of Object.entries(board.options)) {
          const count = board.buildings.filter((item) => item.kind === kind).length;
          if (kind === "shipyard" && count) continue;
          // Research counts up by itself, so the list asks the stock, not the last answer.
          const missing = option.missing.map((row) => (row[0] === "research" ? ["research", economy.stock.research, row[2], economy.stock.research >= row[2]] : row)).filter((row) => !row[3]);
          const hintText = t(`ui.colony_hint_${kind}`, BUILDING_HINTS[kind]);
          entries.push({ text: `${missing.length ? "🔒 " : ""}${name(t, kind)}${count ? ` ×${count}` : ""} – ${price(option.cost)}`,
            title: [hintText, ...missing.map((row) => conditionText(t, row))].join("\n"),
            off: board.full.includes(kind) || missing.length > 0 || !affordable(option.cost), run: () => action("plan", { kind }) });
        }
        for (const id of board.upgrades) {
          const building = board.buildings.find((item) => item.id === id);
          if (!building) continue;
          entries.push({ text: `▲ ${name(t, building.kind)} ${building.level} → ${building.level + 1}`, title: t(`ui.colony_hint_${building.kind}`, BUILDING_HINTS[building.kind]),
            off: false, run: () => openBuilding(building.id) });
        }
      }
      const signature = JSON.stringify(entries.map((entry) => [entry.text, entry.off]));
      if (signature === view.menu) return;
      view.menu = signature;
      menu.replaceChildren(...entries.map((entry) => {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = entry.text;
        button.title = entry.title;
        button.disabled = entry.off;
        button.addEventListener("click", () => { entry.run(); node("colony-canvas").focus({ preventScroll: true }); });
        return button;
      }));
    }

    function render() {
      const round = shared.round, mine = me();
      node("colony-status").textContent = view.message || statusLine(t, round, shared.selfId);
      const steer = Boolean(round && (shared.canManage || round.creator_id === shared.selfId));
      node("colony-create").hidden = Boolean(round && (round.status !== "finished" || mine));
      node("colony-join").hidden = !(round && !mine);
      node("colony-leave").hidden = !(round && round.status !== "running" && mine);
      node("colony-start").hidden = !(round && round.status !== "running" && steer);
      const live = round?.status === "running";
      controls?.update({
        pause: Boolean(live && (mine || steer)), paused: Boolean(round?.paused),
        next: round?.status === "finished",
        giveUp: Boolean(live && mine),
        stop: Boolean(round && round.status !== "finished" && steer), reset: Boolean(round && round.status !== "lobby" && steer),
      });
      node("colony-players").replaceChildren(...(round?.players || []).map((player) => {
        const item = document.createElement("li");
        const colour = SUIT_COLOURS[(player.slot - 1) % SUIT_COLOURS.length];
        item.style.borderColor = `rgb(${colour.map((v) => Math.round(v * 255)).join(",")})`;
        const kinds = player.kinds.map((kind) => partName(t, kind)).join(", ");
        item.textContent = `${player.name}${player.bot ? ` (${t("ui.colony_bot", "bot")})` : ""}: ${kinds}${player.carry ? ` ▶ ${partName(t, player.carry)}` : ""}`;
        return item;
      }));
      renderColony();
      renderMenu();
      renderTools();
      renderHud();
      renderHint();
      drawMap(performance.now(), true);
      ctx.setBadge(round?.status === "lobby" && !mine ? String(round.players.length) : "");
    }

    function applyText() {
      for (const [id, key, fallback] of STATIC_TEXT) if (node(id)) node(id).textContent = t(key, fallback);
      node("colony-nogl").textContent = t("ui.colony_no_webgl", "This game needs 3D graphics (WebGL 2), which is not available here.");
      view.menu = "";
      view.shown = null;
      node("colony-turn").textContent = t("ui.colony_turn", "Turn");
      node("colony-away").textContent = t("ui.colony_put_away", "Put away");
      render();
    }

    const KEYS = new Set(["w", "a", "s", "d", " ", "shift", "arrowleft", "arrowright", "arrowup", "arrowdown"]);

    function onKey(event, down) {
      const key = event.key.toLowerCase();
      if (!down) { view.held.delete(key); return; }
      if (!ctx.isActive() || !playing() || event.ctrlKey || event.altKey || event.metaKey) return;
      if (key === "escape" && (view.hud || view.moving)) { view.moving = null; closeHud(); renderTools(); event.preventDefault(); return; }
      if (event.target.closest?.("input, textarea, select, button")) return;
      if (KEYS.has(key)) view.held.add(key);
      else if (event.repeat) return;
      else if (key === "r") turnPart();
      else if (key === "l") moveDepot(body.x, body.z);
      else if (key === "e") place();
      else if (key === "x") action("drop");
      else if (key >= "1" && key <= "6") take(Number(key) - 1);
      else return;
      event.preventDefault();
    }

    function bind() {
      controls = Controls.create({
        prefix: "colony", onGiveUp: () => action("leave"), t, isActive: ctx.isActive,
        onPause: (paused) => { view.held.clear(); action("pause", { paused }); }, onStop: () => action("stop"),
        onReset: async () => { if (await window.LLNGDialog.confirm(t("ui.colony_reset_confirm", "Give up this colony and land on a new planet? Everything built is lost."), { danger: true })) action("reset"); },
      });
      ctx.onPartyEvent("colony.round", () => load().catch(() => {}));
      ctx.onPartyEvent("colony.board", onBoard);
      ctx.onPartyEvent("colony.tick", onTick);
      ctx.onPartyEvent("colony.economy", (data) => {
        if (!shared.round || data.round !== shared.round.id) return;
        if (view.gl && shared.economy?.season !== data.economy.season) view.gl.dirty = true;
        shared.economy = data.economy;
        renderColony();
        renderMenu();
        refreshInfo();
      });
      ctx.onPartyEvent("colony.launch", (data) => {
        if (!shared.round || data.round !== shared.round.id) return;
        view.liftoff = performance.now();
        sound("shield");
        ensureLoop();
      });
      // Says that the game is still open here; without that it ends after a while.
      window.setInterval(() => {
        if (me() && shared.round.status !== "finished" && ctx.isActive() && !document.hidden) {
          ctx.partyAction("colony.alive", { round: shared.round.id }).catch(() => {});
        }
      }, ALIVE_MS);
      ctx.onPartyEvent("colony.meteor", (data) => {
        const building = shared.board?.buildings.find((item) => item.id === data.building);
        const angle = Math.random() * Math.PI * 2;
        view.meteor = { at: performance.now(), held: data.held, x: building ? building.x : Math.cos(angle) * 30, z: building ? building.z : Math.sin(angle) * 30 };
        sound(data.held ? "shield" : "explode");
        ensureLoop();
      });
      for (const type of ["party.resync", "games.resync"]) ctx.onPartyEvent(type, () => load().catch(() => {}));
      ctx.registerPlaying?.(playing); // the controller drives the game only while a round runs (LLNG-522)
      for (const type of ["create", "join", "leave", "start"]) node(`colony-${type}`).addEventListener("click", () => action(type));
      const canvas = node("colony-canvas");
      // A clicked button keeps the focus and would swallow the flying keys (Space presses it again).
      for (const id of ["colony-controls", "colony-create", "colony-join", "colony-start"]) {
        node(id).addEventListener("click", () => canvas.focus({ preventScroll: true }));
      }
      let drag = null;
      canvas.addEventListener("pointerdown", (event) => {
        if (event.button !== 0) return;
        drag = { x: event.clientX, y: event.clientY, moved: 0 };
        canvas.focus({ preventScroll: true });
        canvas.setPointerCapture(event.pointerId);
      });
      canvas.addEventListener("pointermove", (event) => {
        if (view.moving && view.camera) {
          const ground = Core.pick({ buildings: [], depot: [1e9, 1e9] }, shared.rules, pointerRay(event));
          if (ground) view.moving = [ground.at[0], ground.at[2]];
        }
        if (!drag) return;
        const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
        drag.moved += Math.abs(dx) + Math.abs(dy);
        Object.assign(drag, { x: event.clientX, y: event.clientY });
        if (drag.moved < CLICK_PX) return;
        view.yaw -= dx * 0.006;
        view.pitch = Math.max(-0.1, Math.min(1.35, view.pitch + dy * 0.004));
        ensureLoop();
      });
      canvas.addEventListener("pointerup", (event) => {
        if (drag && drag.moved < CLICK_PX) onClick(event);
        drag = null;
      });
      canvas.addEventListener("pointercancel", () => { drag = null; });
      canvas.addEventListener("contextmenu", (event) => { event.preventDefault(); turnPart(); });
      node("colony-move").addEventListener("click", () => {
        view.moving = view.moving ? null : depot().slice();
        closeHud();
        renderTools();
        renderHint();
      });
      node("colony-turn").addEventListener("click", () => { turnPart(); canvas.focus({ preventScroll: true }); });
      node("colony-away").addEventListener("click", () => { action("drop"); canvas.focus({ preventScroll: true }); });
      canvas.addEventListener("wheel", (event) => {
        event.preventDefault();
        view.distance = Math.max(5, Math.min(60, view.distance * Math.exp(Math.max(-200, Math.min(200, event.deltaY)) * 0.0015)));
        ensureLoop();
      }, { passive: false });
      document.addEventListener("keydown", (event) => onKey(event, true));
      document.addEventListener("keyup", (event) => onKey(event, false));
      window.addEventListener("blur", () => view.held.clear());
      window.addEventListener("resize", () => ensureLoop());
    }

    return { applyText, load: () => load().then(ensureLoop), bind };
  }

  const api = { create, statusLine, hint, neededParts, conditionText, productionLines };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.ColonyUI = api;
})();
