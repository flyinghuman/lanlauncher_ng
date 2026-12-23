// Players share the simulation. Artwork, text and sound follow this device.
(() => {
  const games = {
    whiteoutvalley: ["move carry meal", "gather stoke shelter kitchen heater transmit", "wood coal food"],
    metrolink: ["blue gold pink remove pin", "bus0 bus1 bus2 grant capacity", "cash score overload"],
    tinytrains: ["track remove train switch signal depot upgrade pin", "", "cash score"],
    raftcolony: [
      "collect extend move garden filter stove repair recycle meal",
      "ready depart west east supply",
      "wood food water distance speed",
    ],
    islandzero: ["move", "gather craft build ready depart", "wood food ore tools ship"],
    rocketfactory: [
      "produce engine tank payload",
      "test fuel check launch",
      "stock engine tank payload mass balance thrust fuel test check",
    ],
  };
  const colors = { blue: "#54c8ff", gold: "#ffcc51", pink: "#ff77ae", track: "#dfd7bc", trail: "#e3cc97" };
  const symbols = {
    fire: "🔥",
    mine: "⛏",
    lake: "🐟",
    snow: "❄",
    shelter: "🏠",
    heater: "♨",
    kitchen: "🍲",
    radio: "📡",
    wreck: "⚙",
    station: "●",
    forest: "🌲",
    yard: "◇",
    mill: "🪵",
    factory: "🏭",
    town: "🏘",
    depot: "🏫",
    deck: "▤",
    sea: "≈",
    drift: "🪵",
    garden: "🌱",
    filter: "💧",
    stove: "🍳",
    camp: "⛺",
    beach: "🏝",
    cave: "⛰",
    fruit: "🍎",
    reef: "🪸",
    volcano: "🌋",
    engine: "🔥",
    tank: "▥",
    payload: "🛰",
    nose: "▲",
    bay: "▢",
    base: "▼",
  };
  const toys = {
    fire: "🎄",
    kitchen: "☕",
    radio: "🎵",
    wreck: "🎁",
    shelter: "🏡",
    station: "🐾",
    factory: "🧸",
    town: "🏰",
    drift: "🦆",
    sea: "🐬",
    deck: "🛟",
    volcano: "🎉",
    camp: "🏴‍☠️",
    engine: "⭐",
    payload: "👽",
    mill: "🧱",
  };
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
      for (const [k, b] of Object.entries(buttons))
        b.textContent =
          k === "expedition"
            ? t(k)
            : name === "whiteoutvalley" && k === "start"
              ? t("winter")
              : ctx.t("ui.swarmwatch_" + k);
      for (const [k, b] of Object.entries(tools)) {
        b.textContent = name === "whiteoutvalley" && k === "meal" && ctx.kids() ? t("cocoa") : t(k);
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
        else if (
          (next.board.storm && !round.board.storm) ||
          (next.board.overload === 19 && round.board.overload !== 19) ||
          (next.board.phase === "retry" && round.board.phase !== "retry")
        )
          window.MinigameSound?.play("point");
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
        else {
          if (round?.board.mission && ["carry", "meal"].includes(extra.tool)) tool = "move";
          window.MinigameSound?.play("move");
        }
      } catch (error) {
        message = ctx.partyErrorText(error);
      } finally {
        busy = false;
        render();
      }
    }
    function stats(d) {
      const values = metrics.map((k) => t(k) + " " + d[k]);
      values.unshift("◷ " + (d.deadline ? d.deadline - d.time : d.time));
      if (d.mission) {
        values.push(
          t(d.mission),
          t("day") + " " + d.day + "/5",
          d.night ? "☾" : "☀",
          d.temperature + " °C",
          t("wind") + (d.gust === 1 ? " →" : " ←"),
        );
        if (d.storm) values.push(t("storm"));
        else if (d.forecast >= 0) values.push(t("forecast") + " " + d.forecast + " s");
        if (d.mission === "expedition") {
          values.push(t("parts") + " " + d.parts, t("radio") + " " + d.repairs + "/3");
          if (d.rescue >= 0) values.push(t("return") + " " + d.rescue + " s");
          else values.push("⚙ 1 + " + t("wood") + " 2 + " + t("coal") + " 1");
        }
      }
      if (d.fleet) {
        values.push("🔵 " + d.fleet[0] + " 🟡 " + d.fleet[1] + " 🟣 " + d.fleet[2], "↑ " + d.bonus);
        values.push(t("week") + " " + (1 + Math.floor(d.time / 60)));
        if (d.rush) values.push(t("rush"));
        if (d.closed >= 0) values.push(t("closed") + " " + (d.closed + 1));
        if (d.upgrade) values.push(t(d.upgrade));
      }
      if (d.trains)
        values.push(
          t("orders") + " " + d.orders + "/3",
          t("waits") + " " + d.waits,
          "🚂 " + d.trains.length,
          "⚠ " + d.trains.filter((x) => x.blocked).length,
        );
      if (d.crew) {
        if (d.wind)
          values.push(
            t("wind") + (d.wind > 0 ? " →" : " ←"),
            "⛵ " + (d.sail ? ["←", "·", "→"][d.heading + 1] : t("dock")),
          );
        if (d.ship !== undefined)
          values.push(t("missing") + " " + (3 - d.ship) + " × (4 " + t("wood") + " + 2 " + t("ore") + ")");
        if (d.warning >= 0) values.push("⚠ " + (d.warning + 1));
      }
      if (d.phase) {
        values.push(t(d.phase), d.queue.map(t).join(" → "));
        if (d.phase === "flight")
          values.push(t("altitude") + " " + d.altitude, t("speed") + " " + d.speed, "↔ " + d.offset);
      }
      return values.filter(Boolean).join("  ·  ");
    }
    function canTarget(d, i) {
      const n = d.nodes[i],
        here = d.crew?.[uid]?.at;
      if (d.mission) {
        if (d.crew[uid]?.down) return false;
        if (tool === "carry")
          return n.warm && i !== here && Object.values(d.crew).some((p) => p.at === here && p.down);
        if (tool === "meal")
          return (
            d.nodes.some((v) => v.kind === "kitchen") &&
            Object.values(d.crew).some((p) => p.at === i && (p.energy < 100 || p.warmth < 100))
          );
        return Math.abs((here % 5) - (i % 5)) + Math.abs(Math.floor(here / 5) - Math.floor(i / 5)) === 1;
      }
      if (d.phase)
        return tool === "produce" ? i < 3 : !n.part && ["payload", "tank", "tank", "engine"][i - 3] === tool;
      if (d.ship !== undefined)
        return !n.closed && d.links.some(([a, b]) => (a === here && b === i) || (b === here && a === i));
      if (d.wind) {
        const adjacent = (j) => Math.abs((i % 5) - (j % 5)) + Math.abs(Math.floor(i / 5) - Math.floor(j / 5)) === 1;
        const deck = (v) => !["sea", "drift"].includes(v.kind);
        switch (tool) {
          case "collect":
            return n.kind === "drift";
          case "extend":
            return !deck(n) && d.nodes.some((v, j) => deck(v) && adjacent(j));
          case "repair":
            return n.broken;
          case "move":
            return deck(n) && adjacent(here);
          case "meal":
            return Object.values(d.crew).some((p) => p.at === i && p.energy < 5);
          case "recycle":
            return ["stove", "garden", "filter"].includes(n.kind);
          default:
            return n.kind === "deck" && !n.broken;
        }
      }
      if (tool === "train") return ["forest", "mill", "factory"].includes(n.kind);
      if (tool === "depot") return n.kind === "yard";
      return true;
    }
    function draw(d, enabled) {
      const kids = ctx.kids();
      stage.classList.toggle("coop-kids", kids);
      const flying = d.phase === "flight";
      const art = stage.querySelector("canvas") || document.createElement("canvas");
      art.width = 1200;
      art.height = 600;
      const g = art.getContext("2d");
      const water = d.crew,
        space = d.phase;
      const grad = g.createLinearGradient(0, 0, 1200, 600);
      grad.addColorStop(0, space ? "#221c4d" : water ? "#074e70" : "#193544");
      grad.addColorStop(1, kids ? "#9165be" : space ? "#090d24" : water ? "#119d9b" : "#102034");
      g.fillStyle = grad;
      g.fillRect(0, 0, 1200, 600);
      for (let j = 0; j < 320; j++) {
        g.fillStyle = space ? "#ffffff99" : "#aadada12";
        const x = space || water ? (j * 137) % 1200 : (j % 25) * 50,
          y = space || water ? (j * 73) % 600 : Math.floor(j / 25) * 50;
        g.fillRect(x, y, space ? 2 : water ? 27 : 42, space ? 2 : water ? 3 : 42);
      }
      if (d.ship !== undefined) {
        g.fillStyle = "#286756";
        g.strokeStyle = "#cdbb85";
        g.lineWidth = 10;
        g.beginPath();
        g.ellipse(608, 310, 562, 278, 0, 0, Math.PI * 2);
        g.stroke();
        g.fill();
      }
      function shape(points, color, stroke = false) {
        g.beginPath();
        for (const [x, y] of points) g.lineTo(x, y);
        if (stroke) {
          g.strokeStyle = color;
          g.lineWidth = 5;
          g.stroke();
        } else {
          g.fillStyle = color;
          g.fill();
        }
      }
      if (d.mission) {
        const sky = g.createLinearGradient(0, 0, 0, 600);
        sky.addColorStop(0, d.night ? "#141936" : d.storm ? "#465a79" : "#1979a9");
        sky.addColorStop(0.24, d.night ? "#374666" : "#c3edf7");
        sky.addColorStop(1, d.night ? "#182749" : "#659dc2");
        g.fillStyle = sky;
        g.fillRect(0, 0, 1200, 600);
        g.fillStyle = d.night ? "#fffee6" : "#ffe695";
        g.beginPath();
        g.arc(940, 55, 33, 0, Math.PI * 2);
        g.fill();
        for (let j = 0; j < 10; j++) {
          const x = j * 145 - 45,
            y = 10 + ((j * 37) % 65);
          shape(
            [
              [x - 160, 141],
              [x, y],
              [x + 164, 141],
            ],
            d.night ? "#253659" : "#447399",
          );
          shape(
            [
              [x, y],
              [x + 164, 141],
              [x + 30, 141],
            ],
            d.night ? "#2d4865" : "#5991b3",
          );
          shape(
            [
              [x - 55, y + (141 - y) * 0.34],
              [x, y],
              [x + 55, y + (141 - y) * 0.34],
              [x + 12, y + 22],
              [x - 8, y + 30],
            ],
            "#f2faff",
          );
        }
        for (const n of d.nodes) {
          const x = n.x * 12,
            y = n.y * 6;
          g.fillStyle = n.warm ? "#ffc46188" : "#c2eaff28";
          g.strokeStyle = n.warm ? "#ffd274" : "#e7f9ff55";
          g.lineWidth = n.warm ? 4 : 1;
          g.beginPath();
          g.roundRect(x - 115, y - 78, 230, 156, 24);
          g.fill();
          g.stroke();
          if (n.kind === "lake") {
            g.fillStyle = "#408cb6";
            g.beginPath();
            g.ellipse(x, y, 104, 68, 0, 0, 2 * Math.PI);
            g.fill();
            shape(
              [
                [x - 75, y + 31],
                [x - 18, y + 47],
                [x + 28, y + 30],
                [x + 82, y + 36],
              ],
              "#b2eeff",
              true,
            );
          }
          if (n.kind === "forest") {
            for (const a of [-78, 0, 78]) {
              shape(
                [
                  [x + a - 36, y + 35],
                  [x + a, y - 72],
                  [x + a + 36, y + 35],
                ],
                "#20546a",
              );
              shape(
                [
                  [x + a - 21, y - 20],
                  [x + a, y - 72],
                  [x + a + 21, y - 20],
                ],
                "#e6faff",
              );
            }
          }
          if (n.heat) {
            const glow = g.createRadialGradient(x, y, 4, x, y, 97);
            glow.addColorStop(0, "#ff8336");
            glow.addColorStop(1, "#ffb30000");
            g.fillStyle = glow;
            g.fillRect(x - 100, y - 100, 200, 200);
          }
          if (kids && n.kind === "snow") {
            g.font = "40px sans-serif";
            g.fillText("⛄", x - 20, y - 29);
          }
        }
        g.fillStyle = "#f4fcff";
        for (let j = 0; j < (d.storm ? 550 : 120); j++) {
          const x = (j * 173 + d.time * (1200 + 9 * d.gust)) % 1200,
            y = (j * 47 + d.time * 11) % 600;
          g.fillRect(x, y, d.storm ? 11 : 3, 2);
        }
      }
      if (d.fleet || d.trains) {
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
          if (d.trains) {
            shape(
              [
                [x - 12, y],
                [x, y - 34],
                [x + 12, y],
              ],
              kids ? "#669daa" : "#225e58",
            );
            shape(
              [
                [x - 9, y - 14],
                [x, y - 38],
                [x + 9, y - 14],
              ],
              "#458a73",
            );
          } else {
            g.fillStyle = "#8acbe723";
            g.fillRect(x, y, 16, 30);
            g.fillRect(x + 20, y + 10, 13, 20);
          }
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
      if (d.ship !== undefined) {
        const tide = d.time >= 60 ? 100 : 10;
        shape(
          [
            [0, 600],
            [0, 310],
            [tide, 355],
            [tide + 80, 535],
            [440, 600],
          ],
          "#238dbb",
        );
        shape(
          [
            [950, 255],
            [1070, 98],
            [1180, 255],
          ],
          "#654d54",
        );
        shape(
          [
            [1020, 168],
            [1070, 98],
            [1120, 168],
          ],
          kids ? "#e99cff" : "#e56c39",
        );
        for (let i = 0; i < 3; i++) {
          g.fillStyle = i < d.ship ? "#ffd98f" : "#0004";
          g.fillRect(86 + i * 45, 395, 41, 20);
        }
      }
      if (space && !flying) {
        const body = kids ? "#ffb84d" : "#9abad5";
        shape(
          [
            [710, 345],
            [585, 466],
            [585, 372],
            [718, 221],
          ],
          "#e4675a",
        );
        shape(
          [
            [850, 345],
            [975, 466],
            [975, 372],
            [842, 221],
          ],
          "#e4675a",
        );
        shape(
          [
            [690, 390],
            [690, 153],
            [780, 35],
            [870, 153],
            [870, 390],
          ],
          body,
        );
        shape(
          [
            [780, 35],
            [870, 153],
            [870, 390],
            [780, 390],
          ],
          "#456987",
        );
        shape(
          [
            [690, 153],
            [780, 35],
            [870, 153],
          ],
          kids ? "#ff78ae" : "#d75f59",
        );
        shape(
          [
            [722, 378],
            [838, 378],
            [871, 470],
            [689, 470],
          ],
          "#405471",
        );
        for (const x of [660, 900]) {
          g.fillStyle = body;
          g.beginPath();
          g.roundRect(x - 35, 166, 70, 218, 32);
          g.fill();
        }
        for (const y of [138, 300, 462]) {
          shape(
            [
              [80, y],
              [360, y],
              [412, y - 26],
              [464, y - 26],
            ],
            "#536c90",
            true,
          );
        }
      }
      if (space) {
        g.fillStyle = "#999fc4";
        g.beginPath();
        g.ellipse(600, 625, 800, 110, 0, 0, Math.PI * 2);
        g.fill();
        g.fillStyle = "#88ffcc";
        g.fillRect(550, 505, 100, 12);
        g.font = "64px sans-serif";
        if (flying)
          g.fillText(kids ? "🛸" : "🚀", 560 + Math.max(-500, Math.min(500, d.offset * 10)), 508 - 4 * d.altitude);
        else if (kids) g.fillText("🍪", 960, 135);
      }
      function line(a, b, k, preview = false) {
        const p = d.nodes[a],
          q = d.nodes[b];
        g.strokeStyle = colors[k] || "#ffffff";
        g.lineWidth = k === "trail" ? 5 : 10;
        if (k === "trail") {
          const blocked = p.closed || q.closed || a === d.warning || b === d.warning;
          g.strokeStyle = blocked
            ? "#ff8971"
            : d.warning >= 0 || d.nodes.some((v) => v.closed)
              ? "#85ffe0"
              : colors.trail;
        }
        g.setLineDash(preview ? [15, 12] : k === "trail" ? [10, 8] : []);
        g.beginPath();
        g.moveTo(p.x * 12, p.y * 6);
        g.lineTo(q.x * 12, q.y * 6);
        g.stroke();
      }
      for (const link of d.links) line(...link);
      for (const [a, key, , b] of Object.values(d.plans || {})) line(a, b, key, true);
      for (const [a, b] of d.traffic || []) {
        const p = d.nodes[a],
          q = d.nodes[b];
        g.font = "32px sans-serif";
        g.fillText(d.trains ? "🚂" : kids ? "🐰" : "🚇", (p.x + q.x) * 6 - 18, (p.y + q.y) * 3);
      }
      if (!art.parentElement) stage.prepend(art);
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
          stage.append(b);
        }
        b.hidden = flying;
        b.style.left = n.x + "%";
        b.style.top = n.y + "%";
        const k = n.part || n.kind;
        const icon = (kids && toys[k]) || symbols[k];
        const danger =
          n.closed || n.signal || n.broken || i === d.closed || i === d.warning || n.queue?.length >= 18;
        b.disabled = !enabled || !canTarget(d, i);
        b.classList.toggle("danger", !!danger);
        const here = round.players.filter(
          (p) =>
            d.crew?.[p.client_id]?.at === i || d.plans?.[p.client_id]?.[0] === i || d.pins?.[p.client_id] === i,
        );
        b.classList.toggle(
          "mine",
          here.some((p) => p.client_id === uid),
        );
        let label = i + 1 + " " + (n.seen === false ? "?" : icon + " " + (n.queue ? n.queue.length : t(k)));
        if (n.heat !== undefined && (k === "heater" || k === "fire")) label += " " + n.heat + " s";
        if (n.level) label += " · " + n.stock + " ↑" + n.level;
        if (n.queue?.length) label += " →" + (1 + n.queue[0]) + (n.delay ? " · " + t(n.delay) : "");
        if (d.switches?.[i] >= 0) label += " ↱" + (d.switches[i] + 1);
        if (here.length)
          label +=
            "\n" +
            here
              .map(
                (p) =>
                  (d.crew?.[p.client_id]?.down ? (kids ? "⛄" : "✚") : "") +
                  (d.pins?.[p.client_id] === i
                    ? "⚑"
                    : d.plans?.[p.client_id]
                      ? t(d.plans[p.client_id][1]) + " "
                      : "") +
                  p.name.slice(0, 5),
              )
              .join(" ");
        for (const train of d.trains || [])
          if (train.at === i)
            label +=
              "\n" +
              (train.blocked ? "⚠" : kids ? "🚃" : "🚂") +
              train.number +
              " · " +
              train.load +
              " →" +
              (1 + (train.load ? train.target : train.source));
        b.textContent = (danger ? "⚠ " : "") + label;
        b.title = n.queue ? n.queue.map((v) => v + 1).join(", ") : label;
        if (n.zone?.length) b.title += "\n♨ " + n.zone.map((v) => v + 1).join(", ");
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
        expedition: owner && r.status === "lobby",
        rematch: owner && r.status === "finished",
      };
      for (const [k, b] of Object.entries(buttons)) b.hidden = !visible[k];
      controls?.update({
        pause: running && (mine || owner),
        paused: r?.paused,
        stop: running && owner,
        reset: owner && r.status !== "lobby",
      });
      for (const [k, b] of Object.entries(tools)) {
        b.hidden =
          !running ||
          !mine ||
          (d.phase === "flight"
            ? !["west", "east", "burn"].includes(k)
            : !targeted.includes(k) && !direct.includes(k));
        b.disabled = !active;
        if (k === "transmit") b.hidden = b.hidden || d?.mission !== "expedition";
        if (active && d.mission) {
          const p = d.crew[uid],
            n = d.nodes[p.at];
          const valid = {
            gather:
              ["forest", "mine", "lake"].includes(n.kind) || (n.kind === "wreck" && d.mission === "expedition"),
            stoke: ["fire", "heater"].includes(n.kind) && n.heat <= 90,
            kitchen: n.kind === "snow",
            heater: n.kind === "snow",
            shelter: n.kind === "snow",
            transmit: n.kind === "radio" && d.repairs < 3,
          };
          b.disabled = p.down || valid[k] === false;
        }
        if (targeted.includes(k)) b.setAttribute("aria-pressed", String(k === tool));
      }
      stage.hidden = !r;
      const people = r?.players
        .map(({ client_id: id, name: n }) => {
          const p = d.crew?.[id],
            vote = d.votes?.[id],
            counts = d.contributions?.[id];
          return (
            (id === uid ? "◆ " : "") +
            n +
            (p?.ready ? " ✓" : "") +
            (d.mission ? (p.down ? (ctx.kids() ? " ⛄" : " ✚") : "") + " ♨" + p.warmth + " ⚡" + p.energy : "") +
            (d.wind ? " ⚡" + p.energy : "") +
            (vote ? " " + t(vote) : "") +
            (counts
              ? " " +
                Object.entries(counts)
                  .map(([k, v]) => t(k) + " ×" + v)
                  .join(" ")
              : "")
          );
        })
        .join(" · ");
      el("status").textContent = [
        message,
        controlsApi.flowText(ctx.t, r),
        d?.result && t(d.mission ? "snow_" + d.result : d.result),
        people,
        d && stats(d),
      ]
        .filter(Boolean)
        .join("   |   ");
      if (d) draw(d, active);
    }
    function bind() {
      for (const k of words("create join leave start rematch")) buttons[k] = button("toolbar", k, () => act(k));
      if (name === "whiteoutvalley")
        buttons.expedition = button("toolbar", "expedition", () => act("start", { mission: "expedition" }));
      for (const k of [...targeted, ...direct, ...(name === "rocketfactory" ? ["west", "east", "burn"] : [])]) {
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
