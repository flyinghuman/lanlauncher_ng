// Players share the simulation. Artwork, text and sound follow this device.
(() => {
  // Per game: tools that need a tile, direct actions, numbers in the status line.
  const games = {
    metrolink: ["blue gold pink remove pin", "bus0 bus1 bus2 grant wagon", "cash score overload"],
  };
  const colors = { blue: "#54c8ff", gold: "#ffcc51", pink: "#ff77ae" };
  const symbols = { station: "●" };
  const toys = { station: "🐾" };
  const words = (s) => (s ? s.split(" ") : []);
  const ZOOM_MAX = 3;
  // View of the map: scale and offset as shares of the stage, which may change its size.
  function clampView({ s, x, y }) {
    const scale = Math.min(ZOOM_MAX, Math.max(1, s));
    const inside = (v) => Math.min(0, Math.max(1 - scale, v));
    return { s: scale, x: inside(x), y: inside(y) };
  }
  // Zoom so that the point under the pointer (px, py: shares of the stage) stays there.
  function zoomAt(view, px, py, factor) {
    const s = Math.min(ZOOM_MAX, Math.max(1, view.s * factor)),
      k = s / view.s;
    return clampView({ s, x: px - (px - view.x) * k, y: py - (py - view.y) * k });
  }
  // Sideways offset (board units, 1200 × 600) of one colour among the lines between two stops.
  function laneOffset(d, a, b, colour, extra = []) {
    const [i, j] = a < b ? [a, b] : [b, a];
    const found = [...d.links, ...extra].filter(([p, q]) => (p === i && q === j) || (p === j && q === i)).map((l) => l[2]);
    const lanes = ["blue", "gold", "pink"].filter((k) => found.includes(k));
    if (lanes.length < 2 || !lanes.includes(colour)) return { x: 0, y: 0 };
    const dx = (d.nodes[j].x - d.nodes[i].x) * 12,
      dy = (d.nodes[j].y - d.nodes[i].y) * 6,
      length = Math.hypot(dx, dy) || 1,
      off = (lanes.indexOf(colour) - (lanes.length - 1) / 2) * 16;
    return { x: (-dy / length) * off, y: (dx / length) * off };
  }
  function create(name, ctx) {
    const [targeted, direct, metrics] = games[name].map(words);
    const el = (key) => document.getElementById(name + "-" + key);
    const t = (key) => ctx.t("ui.coop_" + key);
    const stage = el("stage"),
      controlsApi = window.MinigameControls;
    let round,
      uid,
      manager,
      controls,
      tool = targeted[0],
      message = "",
      lastRoom = "",
      busy = false,
      // The part of the map that is zoomed, and everything on it.
      view = { s: 1, x: 0, y: 0 },
      world = null,
      drag = null,
      dragged = false;
    const buttons = {},
      tools = {};
    function button(container, key, fn) {
      const b = document.createElement("button");
      b.type = "button";
      b.addEventListener("click", fn);
      el(container).append(b);
      return b;
    }
    function applyText() {
      document.querySelector('[data-minigame="' + name + '"]').textContent = t(name);
      el("rules").textContent = t(name + "_rules");
      for (const [k, b] of Object.entries(buttons)) b.textContent = ctx.t("ui.swarmwatch_" + k);
      for (const [k, b] of Object.entries(tools)) {
        b.textContent = t(k);
        if (colors[k]) b.style.borderBottom = "4px solid " + colors[k];
      }
      controls?.applyText();
      render();
    }
    async function load() {
      const state = await ctx.partyAction(name + ".state");
      uid = state.client_id;
      manager = state.can_manage;
      update(state.round);
    }
    function update(next) {
      if (lastRoom === ctx.room() && round && next && next.seq < round.seq) return;
      if (round?.id !== next?.id || lastRoom !== ctx.room()) {
        tool = targeted[0];
        message = "";
        stage.replaceChildren();
        world = null;
        view = { s: 1, x: 0, y: 0 };
      }
      lastRoom = ctx.room();
      if (round?.id === next?.id && next && ctx.isActive()) {
        if (next.board.result && !round.board.result)
          window.MinigameSound?.play(next.board.result === "won" ? "line" : "drop");
        else if (next.board.overload === 19 && round.board.overload !== 19) window.MinigameSound?.play("point");
      }
      round = next;
      render();
    }
    async function act(action, extra = {}) {
      if (busy) return;
      busy = true;
      message = "";
      try {
        await ctx.partyAction(name + "." + action, { round: round?.id, ...extra });
        if (action !== "play") await load();
        else window.MinigameSound?.play("move");
      } catch (error) {
        message = ctx.partyErrorText(error);
      } finally {
        busy = false;
        render();
      }
    }
    function stats(d) {
      const values = metrics.map((k) => t(k) + " " + d[k]);
      values.unshift("◷ " + d.time);
      values.push(t("depot_wagons") + " " + d.depot);
      values.push(t("week") + " " + (1 + Math.floor(d.time / 60)));
      if (d.rush) values.push(t("rush"));
      if (d.closed >= 0) values.push(t("closed") + " " + (d.closed + 1));
      if (d.upgrade) values.push(t(d.upgrade));
      return values.join("  ·  ");
    }
    function draw(d, enabled) {
      const kids = ctx.kids();
      stage.classList.toggle("coop-kids", kids);
      // Metro Link can be zoomed: its map lives in one layer that is moved and scaled.
      if (!world) {
        world = document.createElement("div");
        world.className = "coop-world";
        stage.append(world);
        stage.classList.toggle("coop-zoomable", true);
        applyView();
      }
      const art = stage.querySelector("canvas") || document.createElement("canvas");
      // Twice the board units, so that lines stay sharp when zoomed in.
      const density = 2;
      art.width = 1200 * density;
      art.height = 600 * density;
      const g = art.getContext("2d");
      g.scale(density, density);
      const grad = g.createLinearGradient(0, 0, 1200, 600);
      grad.addColorStop(0, "#193544");
      grad.addColorStop(1, kids ? "#9165be" : "#102034");
      g.fillStyle = grad;
      g.fillRect(0, 0, 1200, 600);
      for (let j = 0; j < 320; j++) {
        g.fillStyle = "#aadada12";
        g.fillRect((j % 25) * 50, Math.floor(j / 25) * 50, 42, 42);
      }
      g.beginPath();
      g.moveTo(420, -15);
      g.bezierCurveTo(500, 255, 90, 280, 140, 615);
      g.lineWidth = 44;
      g.strokeStyle = "#26789c";
      g.stroke();
      g.lineWidth = 30;
      g.strokeStyle = "#235c80";
      g.stroke();
      for (let i = 0; i < 48; i++) {
        const x = (i * 167) % 1200,
          y = (i * 97) % 600;
        g.fillStyle = "#8acbe723";
        g.fillRect(x, y, 16, 30);
        g.fillRect(x + 20, y + 10, 13, 20);
      }
      function line(a, b, k, preview = false) {
        const p = d.nodes[a],
          q = d.nodes[b];
        g.strokeStyle = colors[k] || "#ffffff";
        g.lineWidth = 10;
        g.setLineDash(preview ? [15, 12] : []);
        const lane = laneOffset(d, a, b, k, preview ? [[a, b, k]] : []);
        g.beginPath();
        g.moveTo(p.x * 12 + lane.x, p.y * 6 + lane.y);
        g.lineTo(q.x * 12 + lane.x, q.y * 6 + lane.y);
        g.stroke();
      }
      for (const link of d.links) line(...link);
      for (const [a, key, , b] of Object.values(d.plans || {})) line(a, b, key, true);
      if (!art.parentElement) world.prepend(art);
      drawConvoys(d);
      d.nodes.forEach((n, i) => {
        let b = stage.querySelector('[data-site="' + i + '"]');
        if (!b) {
          b = document.createElement("button");
          b.type = "button";
          b.dataset.site = i;
          b.onclick = () => act("play", { tool, node: i });
          b.onpointerenter = () => {
            const plan = round?.board.plans?.[uid];
            if (plan && plan[1] === tool && plan[3] !== i && !b.disabled)
              ctx.partyAction(name + ".play", { round: round.id, tool: "preview", node: i }).catch(() => {});
          };
          world.append(b);
        }
        b.style.left = n.x + "%";
        b.style.top = n.y + "%";
        const here = round.players.filter(
          (p) => d.plans?.[p.client_id]?.[0] === i || d.pins?.[p.client_id] === i,
        );
        const danger = i === d.closed || n.queue.length >= 18;
        b.disabled = !enabled;
        b.classList.toggle("danger", danger);
        b.classList.toggle(
          "mine",
          here.some((p) => p.client_id === uid),
        );
        let label = i + 1 + " " + ((kids && toys[n.kind]) || symbols[n.kind]) + " " + n.queue.length;
        if (n.queue.length) label += " →" + (1 + n.queue[0]) + (n.delay ? " · " + t(n.delay) : "");
        if (here.length)
          label +=
            "\n" +
            here
              .map(
                (p) =>
                  (d.pins?.[p.client_id] === i ? "⚑" : d.plans?.[p.client_id] ? t(d.plans[p.client_id][1]) + " " : "") +
                  p.name.slice(0, 5),
              )
              .join(" ");
        b.textContent = (danger ? "⚠ " : "") + label;
        b.title = n.queue.map((v) => v + 1).join(", ");
      });
    }
    // Loco and wagons glide between the positions of two server ticks (CSS transition).
    function drawConvoys(d) {
      if (!d.convoys.length) return;
      let layer = stage.querySelector(".coop-trains");
      if (!layer) {
        layer = document.createElement("div");
        layer.className = "coop-trains";
        world.append(layer);
      }
      d.convoys.forEach((train, i) => {
        let box = layer.children[i];
        if (!box) {
          box = document.createElement("div");
          box.className = "coop-train";
          const cars = document.createElement("div");
          cars.className = "coop-cars";
          const load = document.createElement("span");
          load.className = "coop-load";
          box.append(cars);
          box.append(load);
          layer.append(box);
        }
        const [cars, load] = box.children;
        const a = d.nodes[train.at],
          b = d.nodes[train.to],
          part = train.progress / train.duration;
        // A train keeps to its own line where several run side by side.
        if (train.to !== train.at) {
          const lane = laneOffset(d, train.at, train.to, ["blue", "gold", "pink"][train.line]);
          box.dataset.dx = lane.x / 12;
          box.dataset.dy = lane.y / 6;
        }
        box.style.left = a.x + (b.x - a.x) * part + Number(box.dataset.dx || 0) + "%";
        box.style.top = a.y + (b.y - a.y) * part + Number(box.dataset.dy || 0) + "%";
        // Heading of the link, or of the last one while standing. The board is twice as wide as high.
        if (train.to !== train.at) box.dataset.angle = (Math.atan2(b.y - a.y, 2 * (b.x - a.x)) * 180) / Math.PI;
        const angle = Number(box.dataset.angle || 0),
          leftwards = Math.abs(angle) > 90;
        cars.style.transform = "rotate(" + (leftwards ? angle - 180 : angle) + "deg)";
        cars.style.flexDirection = leftwards ? "row" : "row-reverse";
        const shape = train.wagons + "/" + train.double;
        if (box.dataset.shape !== shape) {
          box.dataset.shape = shape;
          cars.replaceChildren();
          for (let car = 0; car <= train.wagons; car++) {
            const part = document.createElement("i");
            part.className = car ? (train.double ? "coop-wagon double" : "coop-wagon") : "coop-loco";
            cars.append(part);
          }
        }
        cars.style.color = colors[["blue", "gold", "pink"][train.line]];
        load.textContent = train.riders.length + "/" + train.seats;
      });
    }
    // One row per train; the buttons stay while the numbers change every second.
    function renderTrains(d, enabled) {
      const list = el("trains");
      if (list.round !== round.id) {
        list.round = round.id;
        list.rows = [];
        list.replaceChildren();
      }
      const lines = ["blue", "gold", "pink"],
        prices = d.prices;
      d.convoys.forEach((train, i) => {
        let row = list.rows[i];
        if (!row) {
          row = list.rows[i] = { box: document.createElement("div"), text: document.createElement("span") };
          row.box.className = "coop-train-row";
          row.box.style.borderLeft = "5px solid " + colors[lines[train.line]];
          row.box.append(row.text);
          for (const k of ["wagon", "speed", "double"]) {
            const b = document.createElement("button");
            b.type = "button";
            b.addEventListener("click", () => act("play", { tool: k + i }));
            row.box.append(b);
            row[k] = b;
          }
          list.append(row.box);
        }
        const number = d.convoys.slice(0, i + 1).filter((other) => other.line === train.line).length;
        const load = (ctx.kids() ? "🐾 " : "👤 ") + train.riders.length + "/" + train.seats;
        row.text.textContent = [
          t(lines[train.line]) + " " + number,
          load,
          "🚃 " + train.wagons + "/" + prices.wagons + (train.double ? " " + t("is_double") : ""),
          t("speed") + " " + (train.speed + 1) + "/" + (prices.speed.length + 1),
        ].join(" · ");
        const cost = prices.speed[train.speed];
        row.wagon.textContent = t("add_wagon");
        row.speed.textContent = t("faster") + (cost ? " (" + cost + ")" : "");
        row.double.textContent = t("double_deck") + (train.double ? "" : " (" + prices.double + ")");
        row.wagon.disabled = !enabled || !d.depot || train.wagons >= prices.wagons;
        row.speed.disabled = !enabled || !cost || d.cash < cost;
        row.double.disabled = !enabled || train.double || d.cash < prices.double;
      });
    }
    function render() {
      const r = round,
        d = r?.board,
        running = r?.status === "running";
      const mine = r?.players.some((p) => p.client_id === uid),
        owner = !!r && (manager || r.creator_id === uid);
      const active = running && mine && !r.paused && !r.resume_ms;
      const visible = {
        create: !r || r.status === "finished" && !mine,
        join: r && !mine && r.players.length < r.max_players,
        leave: mine && !running, // while it runs: give up
        start: owner && r.status === "lobby",
        rematch: owner && r.status === "finished",
      };
      for (const [k, b] of Object.entries(buttons)) b.hidden = !visible[k];
      controls?.update({
        pause: running && (mine || owner),
        giveUp: running && Boolean(mine),
        next: r?.status === "finished",
        paused: r?.paused,
        stop: running && owner,
        reset: owner && r.status !== "lobby",
      });
      for (const [k, b] of Object.entries(tools)) {
        b.hidden = !running || !mine;
        b.disabled = !active;
        if (active && k.startsWith("bus")) {
          const line = Number(k.slice(3)),
            colour = ["blue", "gold", "pink"][line];
          b.textContent = t(k) + " (" + d.prices.train + ")";
          b.disabled =
            d.cash < d.prices.train ||
            !d.links.some((link) => link[2] === colour) ||
            d.convoys.filter((train) => train.line === line).length >= d.prices.trains;
        }
        if (targeted.includes(k)) b.setAttribute("aria-pressed", String(k === tool));
      }
      stage.hidden = !r;
      if (name === "metrolink") {
        el("trains").hidden = !r || !d.convoys.length;
        if (r) renderTrains(d, active);
      }
      const people = r?.players
        .map(({ client_id: id, name: n }) => {
          const vote = d.votes?.[id];
          return (id === uid ? "◆ " : "") + n + (vote ? " " + t(vote) : "");
        })
        .join(" · ");
      el("status").textContent = [
        message,
        controlsApi.flowText(ctx.t, r),
        d?.result && t(d.result),
        people,
        d && stats(d),
      ]
        .filter(Boolean)
        .join("   |   ");
      if (d) draw(d, active);
    }
    function applyView() {
      if (world) world.style.transform = `translate(${view.x * 100}%, ${view.y * 100}%) scale(${view.s})`;
      // Touch scrolls the page unless the map is zoomed.
      stage.classList.toggle("coop-zoomed", view.s > 1);
    }
    // Mouse wheel zooms around the pointer, dragging moves the zoomed map.
    function bindZoom() {
      const at = (event) => {
        const box = stage.getBoundingClientRect();
        return [(event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height, box];
      };
      stage.addEventListener(
        "wheel",
        (event) => {
          if (!world || (view.s === 1 && event.deltaY > 0)) return; // the page scrolls on
          event.preventDefault();
          const [px, py] = at(event);
          view = zoomAt(view, px, py, event.deltaY < 0 ? 1.2 : 1 / 1.2);
          applyView();
        },
        { passive: false },
      );
      stage.addEventListener("pointerdown", (event) => {
        dragged = false;
        if (event.button === 0 && view.s > 1) drag = { x: event.clientX, y: event.clientY, view };
      });
      stage.addEventListener("pointermove", (event) => {
        if (!drag) return;
        const [, , box] = at(event),
          dx = event.clientX - drag.x,
          dy = event.clientY - drag.y;
        if (!dragged && Math.hypot(dx, dy) < 5) return;
        if (!dragged) stage.setPointerCapture?.(event.pointerId);
        dragged = true;
        view = clampView({ s: view.s, x: drag.view.x + dx / box.width, y: drag.view.y + dy / box.height });
        applyView();
      });
      for (const type of ["pointerup", "pointercancel"]) stage.addEventListener(type, () => (drag = null));
      // A drag that ends on a station is not a click on it.
      stage.addEventListener(
        "click",
        (event) => {
          if (dragged) event.stopPropagation();
          dragged = false;
        },
        true,
      );
    }
    function bind() {
      if (name === "metrolink") bindZoom();
      for (const k of words("create join leave start rematch")) buttons[k] = button("toolbar", k, () => act(k));
      for (const k of [...targeted, ...direct]) {
        tools[k] = button("tools", k, () => {
          if (targeted.includes(k)) {
            tool = k;
            message = "";
            render();
          } else act("play", { tool: k });
        });
      }
      controls = controlsApi.create({
        prefix: name,
        t: ctx.t,
        isActive: ctx.isActive,
        onPause: (paused) => act("pause", { paused }),
        onGiveUp: () => act("leave"),
        onStop: () => act("stop"),
        onReset: () => act("reset"),
      });
      for (const key of ["round", "tick"])
        ctx.onPartyEvent(name + "." + key, (data) => {
          if (ctx.isActive()) update(data.round);
        });
      for (const key of ["games.resync", "party.resync", "party.connection"])
        ctx.onPartyEvent(key, () => {
          if (ctx.isActive()) load().catch(() => {});
        });
      applyText();
    }
    return { bind, applyText, load };
  }
  window.CoopGames = { names: Object.keys(games), create, zoomAt, laneOffset };
})();
