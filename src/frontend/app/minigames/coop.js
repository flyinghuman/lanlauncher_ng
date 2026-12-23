// Players share the simulation. Artwork, text and sound follow this device.
(() => {
  // Per game: tools that need a tile, direct actions, numbers in the status line.
  const games = {
    metrolink: ["blue gold pink remove pin", "bus0 bus1 bus2 grant wagon", "cash score overload"],
    raftcolony: ["grab extend garden filter stove recycle", "ready depart west east supply", "wood food water"],
  };
  const colors = { blue: "#54c8ff", gold: "#ffcc51", pink: "#ff77ae" };
  const buildings = ["garden", "filter", "stove"];
  const symbols = { station: "●", deck: "▤", drift: "🪵", garden: "🌱", filter: "💧", stove: "🍳" };
  const toys = { station: "🐾", drift: "🦆", deck: "🛟" };
  const words = (s) => (s ? s.split(" ") : []);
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
      busy = false;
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
      if (d.convoys) {
        values.push(t("depot_wagons") + " " + d.depot);
        values.push(t("week") + " " + (1 + Math.floor(d.time / 60)));
        if (d.rush) values.push(t("rush"));
        if (d.closed >= 0) values.push(t("closed") + " " + (d.closed + 1));
        if (d.upgrade) values.push(t(d.upgrade));
      }
      return values.join("  ·  ");
    }
    // ---- Raft Colony: one tool works out what a tile needs ----
    const afloat = (n) => n.kind !== "sea" && n.kind !== "drift";
    const beside = (i, j) => Math.abs((i % 5) - (j % 5)) + Math.abs(Math.floor(i / 5) - Math.floor(j / 5)) === 1;
    function raftAction(d, i) {
      if (tool !== "grab") return tool;
      // The guide points at a meal: that goes first, also on a damaged tile.
      const task = d.tasks?.[0];
      if (task?.key === "feed" && task.node === i) return "meal";
      const n = d.nodes[i];
      if (n.broken) return "repair";
      if (n.kind === "drift") return "collect";
      const hungry = Object.values(d.crew).some((p) => p.at === i && p.energy < 5);
      if (hungry && d.food && d.water && d.nodes.some((v) => v.kind === "stove" && !v.broken)) return "meal";
      return "move";
    }
    function extendable(d, i) {
      return (
        !afloat(d.nodes[i]) &&
        d.nodes.some((v, j) => afloat(v) && beside(i, j)) &&
        d.nodes.filter((v) => !afloat(v)).length > 1
      );
    }
    function canTarget(d, i) {
      if (!d.crew) return true;
      const n = d.nodes[i],
        me = d.crew[uid];
      switch (raftAction(d, i)) {
        case "collect":
          return n.kind === "drift";
        case "repair":
          return n.broken && d.wood >= 1;
        case "meal":
          return true;
        case "move":
          return !!me?.energy && afloat(n) && beside(i, me.at);
        case "extend":
          return d.wood >= 1 && extendable(d, i);
        case "recycle":
          return buildings.includes(n.kind);
        default:
          return n.kind === "deck" && !n.broken && d.wood >= 2;
      }
    }
    // The first task of the server's list; "ready" turns into waiting once this player is.
    function nextTask(d) {
      const task = d.tasks?.[0];
      if (task?.key === "ready" && d.crew[uid]?.ready) return { key: "wait_crew", tool: "", node: -1 };
      return task;
    }
    function renderGuide(d, running) {
      const box = el("guide");
      box.hidden = !running;
      if (!running) return;
      if (!box.parts) {
        box.parts = ["coop-now", "coop-then", "coop-voyage"].map((cls) => {
          const line = document.createElement("div");
          line.className = cls;
          box.append(line);
          return line;
        });
      }
      const [now, then, voyage] = box.parts;
      const task = nextTask(d);
      const waiting = round.players.filter((p) => !d.crew[p.client_id]?.ready).map((p) => p.name);
      now.textContent = task
        ? "➤ " + t("next") + ": " + t("task_" + task.key) + (task.key === "wait_crew" ? " " + waiting.join(", ") : "")
        : "";
      then.textContent = d.tasks
        .slice(1, 3)
        .map((x) => t("then") + ": " + t("short_" + x.key))
        .join("  ·  ");
      const island = t("island") + " " + (d.stop + 1) + "/3: " + (100 * (d.stop + 1) - d.distance) + " " + t("miles_left");
      voyage.textContent = (
        d.sail
          ? [
              island,
              t("speed") + " " + d.speed + " (" + t("base") + " 2, " + t("tail") + " +" + d.tail + ", " +
                t("damage") + " −" + d.damage + ", " + t("tilt") + " −" + d.tilt + ")",
              t("wind") + (d.wind > 0 ? " →" : " ←") + " (" + d.next_wind + " s)",
              t("storm") + " " + d.next_storm + " s",
            ]
          : [t("dock"), island, t("storm") + " " + d.next_storm + " s"]
      ).join("  ·  ");
    }
    function tileLabel(d, i, kids) {
      const n = d.nodes[i],
        icon = (kids && toys[n.kind]) || symbols[n.kind];
      if (n.broken) return "⚠ " + icon + " " + t("broken");
      if (n.kind === "drift") return icon + " " + t("drift") + " +2";
      if (n.kind === "sea") return "+ " + t("deck");
      return icon + " " + t("tile_" + n.kind);
    }
    function draw(d, enabled) {
      const kids = ctx.kids();
      stage.classList.toggle("coop-kids", kids);
      const art = stage.querySelector("canvas") || document.createElement("canvas");
      art.width = 1200;
      art.height = 600;
      const g = art.getContext("2d");
      const water = d.crew;
      const grad = g.createLinearGradient(0, 0, 1200, 600);
      grad.addColorStop(0, water ? "#074e70" : "#193544");
      grad.addColorStop(1, kids ? "#9165be" : water ? "#119d9b" : "#102034");
      g.fillStyle = grad;
      g.fillRect(0, 0, 1200, 600);
      for (let j = 0; j < 320; j++) {
        g.fillStyle = "#aadada12";
        const x = water ? (j * 137) % 1200 : (j % 25) * 50,
          y = water ? (j * 73) % 600 : Math.floor(j / 25) * 50;
        g.fillRect(x, y, water ? 27 : 42, water ? 3 : 42);
      }
      if (d.convoys) {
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
      }
      if (d.wind) {
        for (const n of d.nodes) {
          if (["sea", "drift"].includes(n.kind)) continue;
          const x = n.x * 12 - 114,
            y = n.y * 6 - 78;
          g.fillStyle = "#372533";
          g.fillRect(x, y, 228, 162);
          for (let row = 0; row < 5; row++) {
            g.fillStyle = n.broken ? "#995341" : row % 2 ? "#c9945d" : "#dfaf70";
            g.fillRect(x + 3, y + row * 31, 222, 29);
            g.fillStyle = "#755135";
            for (const end of [13, 215]) g.fillRect(x + end, y + row * 31 + 12, 5, 5);
          }
        }
        g.fillStyle = "#cafff3";
        g.fillRect(90, 35, 1020, 4);
        g.font = "36px sans-serif";
        for (const x of [430, 770, 1110]) g.fillText(kids ? "🏝" : "⚑", x - 14, 50);
        g.fillText("⛵", 70 + Math.min(300, d.distance) * 3.4, 48);
      }
      function line(a, b, k, preview = false) {
        const p = d.nodes[a],
          q = d.nodes[b];
        g.strokeStyle = colors[k] || "#ffffff";
        g.lineWidth = 10;
        g.setLineDash(preview ? [15, 12] : []);
        g.beginPath();
        g.moveTo(p.x * 12, p.y * 6);
        g.lineTo(q.x * 12, q.y * 6);
        g.stroke();
      }
      for (const link of d.links) line(...link);
      for (const [a, key, , b] of Object.values(d.plans || {})) line(a, b, key, true);
      if (!art.parentElement) stage.prepend(art);
      if (d.convoys) drawConvoys(d);
      const task = d.crew && round.status === "running" ? nextTask(d) : null;
      d.nodes.forEach((n, i) => {
        let b = stage.querySelector('[data-site="' + i + '"]');
        if (!b) {
          b = document.createElement("button");
          b.type = "button";
          b.dataset.site = i;
          b.onclick = () => {
            const board = round?.board;
            act("play", { tool: board?.crew ? raftAction(board, i) : tool, node: i });
          };
          b.onpointerenter = () => {
            const plan = round?.board.plans?.[uid];
            if (plan && plan[1] === tool && plan[3] !== i && !b.disabled)
              ctx.partyAction(name + ".play", { round: round.id, tool: "preview", node: i }).catch(() => {});
          };
          stage.append(b);
        }
        b.style.left = n.x + "%";
        b.style.top = n.y + "%";
        const here = round.players.filter(
          (p) =>
            d.crew?.[p.client_id]?.at === i || d.plans?.[p.client_id]?.[0] === i || d.pins?.[p.client_id] === i,
        );
        // Open water shows only where something can be done.
        b.hidden = !!d.crew && n.kind === "sea" && !(tool === "extend" && extendable(d, i));
        const danger = n.broken || i === d.closed || n.queue?.length >= 18;
        b.disabled = !enabled || !canTarget(d, i);
        b.classList.toggle("danger", !!danger);
        b.classList.toggle("coop-next", task?.node === i);
        b.classList.toggle(
          "mine",
          here.some((p) => p.client_id === uid),
        );
        let label = d.crew
          ? tileLabel(d, i, kids)
          : i + 1 + " " + ((kids && toys[n.kind]) || symbols[n.kind]) + " " + n.queue.length;
        if (n.queue?.length) label += " →" + (1 + n.queue[0]) + (n.delay ? " · " + t(n.delay) : "");
        if (here.length)
          label +=
            "\n" +
            here
              .map(
                (p) =>
                  (d.pins?.[p.client_id] === i
                    ? "⚑"
                    : d.plans?.[p.client_id]
                      ? t(d.plans[p.client_id][1]) + " "
                      : "") +
                  p.name.slice(0, 5) +
                  (d.crew ? " ⚡" + d.crew[p.client_id].energy : ""),
              )
              .join(" ");
        b.textContent = (danger && !n.broken ? "⚠ " : "") + label;
        b.title = n.queue ? n.queue.map((v) => v + 1).join(", ") : label;
      });
    }
    // Loco and wagons glide between the positions of two server ticks (CSS transition).
    function drawConvoys(d) {
      if (!d.convoys.length) return;
      let layer = stage.querySelector(".coop-trains");
      if (!layer) {
        layer = document.createElement("div");
        layer.className = "coop-trains";
        stage.append(layer);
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
        box.style.left = a.x + (b.x - a.x) * part + "%";
        box.style.top = a.y + (b.y - a.y) * part + "%";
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
        create: !r || r.status === "finished",
        join: r && !mine && r.status !== "finished" && r.players.length < r.max_players,
        leave: mine,
        start: owner && r.status === "lobby",
        rematch: owner && r.status === "finished",
      };
      for (const [k, b] of Object.entries(buttons)) b.hidden = !visible[k];
      controls?.update({
        pause: running && (mine || owner),
        paused: r?.paused,
        stop: running && owner,
        reset: owner && r.status !== "lobby",
      });
      const task = d?.crew && running ? nextTask(d) : null;
      for (const [k, b] of Object.entries(tools)) {
        b.hidden = !running || !mine;
        b.disabled = !active;
        if (d?.crew) {
          // Only what makes sense here: the dock has other buttons than the open sea.
          if (["ready", "depart"].includes(k)) b.hidden = b.hidden || d.sail;
          if (["west", "east"].includes(k)) {
            b.hidden = b.hidden || !d.sail;
            b.setAttribute("aria-pressed", String(d.heading === (k === "east" ? 1 : -1)));
          }
          if (k === "supply") b.hidden = b.hidden || d.sail || !d.stop || !!d.taken;
          if (active && k === "ready") b.disabled = !!d.crew[uid]?.ready;
          if (active && k === "depart") b.disabled = !Object.values(d.crew).every((p) => p.ready);
        }
        b.classList.toggle("coop-next", task?.tool === k);
        if (active && d.convoys && k.startsWith("bus")) {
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
      if (name === "raftcolony") {
        renderGuide(d, !!running);
        // While a round runs the guide says what to do; the rules would only push the raft down.
        el("rules").hidden = !!running;
      }
      stage.hidden = !r;
      if (name === "metrolink") {
        el("trains").hidden = !r || !d.convoys.length;
        if (r) renderTrains(d, active);
      }
      const people = r?.players
        .map(({ client_id: id, name: n }) => {
          const p = d.crew?.[id],
            vote = d.votes?.[id];
          return (
            (id === uid ? "◆ " : "") +
            n +
            (p?.ready ? " ✓" : "") +
            (p ? " ⚡" + p.energy : "") +
            (vote ? " " + t(vote) : "")
          );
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
    function bind() {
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
  window.CoopGames = { names: Object.keys(games), create };
})();
