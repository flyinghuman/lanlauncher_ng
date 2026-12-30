// Card games (LLNG-383): the window part of the card tables. The party server
// deals, checks every move and runs the bots; this file shows the table, the
// own hand and the score sheet and sends moves. Each game adds its centre,
// controls and log texts in GAMES; ctx hands in the launcher's helpers.
(() => {
  const NODE = typeof module !== "undefined" && module.exports;
  const Controls = NODE ? require("./controls.js") : window.MinigameControls;
  const playSound = (name) => { if (!NODE) window.MinigameSound?.play(name); };
  const SUIT_SYMBOLS = { C: "♣", S: "♠", H: "♥", D: "♦", X: "★" };
  const SUIT_NAMES = { C: ["ui.cards_suit_C", "Clubs"], S: ["ui.cards_suit_S", "Spades"], H: ["ui.cards_suit_H", "Hearts"], D: ["ui.cards_suit_D", "Diamonds"] };
  const RANK_NAMES = { T: ["ui.cards_rank_T", "10"], J: ["ui.cards_rank_J", "J"], Q: ["ui.cards_rank_Q", "Q"], K: ["ui.cards_rank_K", "K"], A: ["ui.cards_rank_A", "A"] };
  const STATIC_TEXT = [
    ["cards-create", "ui.cards_create", "Open a table"], ["cards-join", "ui.cards_join", "Sit down"],
    ["cards-leave", "ui.cards_leave", "Stand up"], ["cards-add-bot", "ui.cards_add_bot", "Add bot"],
    ["cards-start", "ui.cards_start", "Deal"], ["cards-next", "ui.cards_next", "Next deal"],
    ["cards-close", "ui.cards_close", "Close table"], ["cards-score-label", "ui.cards_scores", "Score sheet"],
    ["cards-log-label", "ui.cards_log", "Moves"], ["minigame-tab-cards", "ui.cards_tab", "Card games"],
  ];

  // ---- pure helpers (tested in Node) ----
  function rankLabel(rank, t) {
    const entry = RANK_NAMES[rank];
    return entry ? t(entry[0], entry[1]) : rank;
  }

  function cardLabel(card, t) {
    if (card[0] === "X") return `★${t("ui.romme_joker", "Joker")}`;
    return `${SUIT_SYMBOLS[card[0]] || "?"}${rankLabel(card[1], t)}`;
  }

  const suitName = (suit, t) => t(...(SUIT_NAMES[suit] || ["", suit]));

  const fill = (text, params) => Object.entries(params || {}).reduce((out, [key, value]) => out.split(`{${key}}`).join(String(value)), text);

  // Rows of the score sheet: one per deal with each seat's change, then the totals.
  function scoreRows(history, seats) {
    const rows = (history || []).map((entry) => ({ deal: entry.deal, cells: seats.map((_seat, index) => entry.deltas?.[index] ?? 0), entry }));
    return { rows, totals: seats.map((seat) => seat.score) };
  }

  // Who leads the score sheet; ties share the lead.
  function leaders(seats, lowerWins) {
    if (!seats.length) return [];
    const best = (lowerWins ? Math.min : Math.max)(...seats.map((seat) => seat.score));
    return seats.map((seat, index) => (seat.score === best ? index : -1)).filter((index) => index >= 0);
  }

  // ---- Mau-Mau ----
  const MAUMAU = {
    rules: ["ui.cards_maumau_rules", "Follow suit or rank. 7: the next player draws two (7s stack). 8: the next player is skipped. Jack: goes on anything but a jack and names the suit. Press Mau before your second-last card, or you draw two. First one out wins; the rest score their cards as penalty points (fewer is better)."],
    logText(entry, name, t) {
      const keys = {
        play: ["ui.cards_log_play", "{name} plays {card}"], draw: ["ui.cards_log_draw", "{name} draws {n}"],
        pass: ["ui.cards_log_pass", "{name} passes"], mau: ["ui.cards_log_mau", "{name}: Mau!"],
        forgot_mau: ["ui.cards_log_forgot_mau", "{name} forgot Mau and draws {n}"], win: ["ui.cards_log_win", "{name}: Mau-Mau! Wins the deal."],
      }[entry.action];
      if (!keys) return "";
      let text = fill(t(keys[0], keys[1]), { name, n: entry.count ?? 1, card: entry.card ? cardLabel(entry.card, t) : "" });
      if (entry.wish) text += ` – ${fill(t("ui.cards_log_wish", "wishes {suit}"), { suit: suitName(entry.wish, t) })}`;
      return text;
    },
  };

  const GAMES = { maumau: MAUMAU };

  function create(ctx) {
    // Sounds only for the game in view.
    const sound = (name) => { if (ctx.isActive()) playSound(name); };
    const node = (id) => document.getElementById(id);
    const t = (key, fallback) => ctx.t(key, fallback);
    let game = "maumau";
    let shared = { table: null, clientId: "", canManage: false };
    const ui = { mau: false, wishFor: "", message: "", busy: false, selected: [] };
    let controls = null;
    const element = (tag, text, className) => {
      const result = document.createElement(tag);
      if (text !== undefined && text !== null) result.textContent = text;
      if (className) result.className = className;
      return result;
    };
    const button = (text, onClick, className) => {
      const result = element("button", text, className);
      result.type = "button";
      result.addEventListener("click", onClick);
      return result;
    };
    const table = () => shared.table;
    const mySeat = () => (table() ? table().my_seat : null);
    const seated = () => mySeat() !== null && mySeat() !== undefined;
    const canSteer = () => Boolean(table()) && (table().creator_id === shared.clientId || shared.canManage);
    const nameOf = (index) => table()?.seats[index]?.name || "?";
    const paused = () => Boolean(table()?.paused);

    function cardNode(card, { playable = false, onClick = null, small = false, selected = false } = {}) {
      const result = element("span", null, `playing-card suit-${card[0]}`);
      result.classList.toggle("is-playable", playable);
      result.classList.toggle("is-small", small);
      result.classList.toggle("is-selected", selected);
      const joker = card[0] === "X";
      result.append(element("span", joker ? "★" : rankLabel(card[1], t), "playing-card-rank"), element("span", SUIT_SYMBOLS[card[0]], "playing-card-suit"));
      result.title = joker ? t("ui.romme_joker", "Joker") : `${suitName(card[0], t)} ${rankLabel(card[1], t)}`;
      result.setAttribute("aria-label", result.title);
      if (onClick) {
        result.setAttribute("role", "button");
        result.tabIndex = 0;
        result.addEventListener("click", onClick);
        result.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); onClick(); } });
      }
      return result;
    }

    const backs = (count) => {
      const result = element("span", null, "card-backs");
      for (let index = 0; index < Math.min(count, 12); index += 1) result.append(element("span", null, "card-back"));
      result.append(element("span", String(count), "card-backs-count"));
      return result;
    };

    async function move(payload) {
      if (ui.busy || paused()) return;
      ui.busy = true;
      try {
        await ctx.partyAction("cards.move", { game, table: table().id, move: payload });
        ui.message = "";
      } catch (error) {
        ui.message = ctx.partyErrorText(error);
      } finally {
        ui.busy = false;
      }
      await load();
    }

    // ---- per-game parts: Mau-Mau ----
    function maumauCentre(centre, pub) {
      const myTurn = pub.turn === mySeat();
      const stock = element("div", null, "cards-stock");
      stock.append(backs(pub.stock));
      if (myTurn && !pub.drawn_pending) {
        stock.classList.add("is-playable");
        stock.title = pub.pending ? fill(t("ui.cards_draw_n", "Draw {n}"), { n: pub.pending }) : t("ui.cards_draw", "Draw a card");
        stock.addEventListener("click", () => move({ type: "draw" }));
      }
      const pile = element("div", null, "cards-pile");
      pile.append(cardNode(pub.top));
      if (pub.wish) pile.append(element("span", `${SUIT_SYMBOLS[pub.wish]} ${suitName(pub.wish, t)}`, `cards-wish suit-${pub.wish}`));
      if (pub.pending) pile.append(element("span", `+${pub.pending}`, "cards-pending"));
      centre.append(stock, pile);
    }

    function maumauControls(controls, pub, mine) {
      if (!mine || pub.turn !== mySeat() || table().status !== "playing") return;
      if (ui.wishFor) {
        controls.append(element("span", t("ui.cards_wish", "Wish a suit:"), "cards-controls-label"));
        for (const suit of "CSHD") {
          controls.append(button(`${SUIT_SYMBOLS[suit]} ${suitName(suit, t)}`, () => {
            const card = ui.wishFor;
            ui.wishFor = "";
            move({ type: "play", card, wish: suit, mau: ui.mau });
          }, `suit-${suit}`));
        }
        controls.append(button(t("ui.cards_cancel", "Cancel"), () => { ui.wishFor = ""; render(); }));
        return;
      }
      if (pub.drawn_pending) controls.append(button(t("ui.cards_pass", "Keep it and pass"), () => move({ type: "pass" })));
      else controls.append(button(pub.pending ? fill(t("ui.cards_draw_n", "Draw {n}"), { n: pub.pending }) : t("ui.cards_draw", "Draw a card"), () => move({ type: "draw" })));
      if (mine.hand.length === 2) {
        const mau = button(t("ui.cards_mau", "Mau!"), () => { ui.mau = !ui.mau; render(); }, "cards-mau");
        mau.classList.toggle("is-on", ui.mau);
        mau.setAttribute("aria-pressed", String(ui.mau));
        controls.append(mau);
      }
    }

    function maumauPlay(card) {
      if (card[1] === "J") {
        ui.wishFor = card;
        render();
        return;
      }
      move({ type: "play", card, mau: ui.mau });
    }

    // ---- rendering ----
    function renderSeats() {
      const box = node("cards-seats");
      box.replaceChildren();
      const current = table();
      const pub = current?.public;
      for (const [index, seat] of (current?.seats || []).entries()) {
        const item = element("div", null, "cards-seat");
        item.classList.toggle("is-turn", pub?.turn === index && current.status === "playing");
        item.classList.toggle("is-me", index === mySeat());
        const head = element("div", null, "cards-seat-head");
        head.append(element("strong", seat.name));
        if (seat.bot) head.append(element("span", t("ui.cards_bot", "bot"), "cards-tag"));
        if (current.dealer === index && current.status !== "lobby") head.append(element("span", t("ui.cards_dealer", "dealer"), "cards-tag"));
        for (const tag of GAMES[game].seatTags?.(pub, index, t) || []) head.append(element("span", tag, "cards-tag is-role"));
        item.append(head);
        if (pub?.hands) {
          const shown = element("div", null, "cards-revealed");
          for (const card of pub.hands[index] || []) shown.append(cardNode(card, { small: true }));
          item.append(shown);
        } else if (pub?.counts) {
          item.append(backs(pub.counts[index]));
        }
        if (["lobby", "finished"].includes(current.status) && seat.bot && canSteer()) {
          item.append(button("✕", () => action("remove_bot", { seat: index }), "cards-remove"));
        }
        box.append(item);
      }
    }

    function renderCentre() {
      const centre = node("cards-centre");
      centre.replaceChildren();
      const current = table();
      if (!current?.public) return;
      if (game === "maumau") maumauCentre(centre, current.public);
      else GAMES[game].centre?.(centre, current.public, helpers());
    }

    function renderHand() {
      const hand = node("cards-hand");
      hand.replaceChildren();
      const mine = table()?.mine;
      if (!mine) return;
      const playable = new Set(paused() ? [] : mine.playable || []);
      if (paused()) {
        for (const card of mine.hand) hand.append(cardNode(card));
        return;
      }
      for (const card of GAMES[game].order?.(mine.hand, ui) || mine.hand) {
        const handler = GAMES[game].handClick
          ? () => GAMES[game].handClick(card, helpers())
          : playable.has(card) ? () => maumauPlay(card) : null;
        const shown = cardNode(card, {
          playable: playable.has(card) || Boolean(GAMES[game].selectable?.(table().public, mine, card)),
          selected: ui.selected.includes(card), onClick: handler,
        });
        const extra = GAMES[game].cardClass?.(card, mine);
        if (extra) shown.classList.add(extra);
        hand.append(shown);
      }
    }

    function renderControls() {
      const controls = node("cards-controls");
      controls.replaceChildren();
      const current = table();
      if (!current?.public || paused()) return;
      if (game === "maumau") maumauControls(controls, current.public, current.mine);
      else GAMES[game].controls?.(controls, current.public, current.mine, helpers());
    }

    function renderScores() {
      const sheet = node("cards-scores");
      sheet.replaceChildren();
      const current = table();
      if (!current) return;
      const head = element("tr");
      head.append(element("th", "#"));
      for (const seat of current.seats) head.append(element("th", seat.name));
      sheet.append(head);
      const { rows, totals } = scoreRows(current.history, current.seats);
      for (const row of rows) {
        const line = element("tr");
        line.append(element("td", String(row.deal)));
        for (const value of row.cells) line.append(element("td", value > 0 && !current.lower_wins ? `+${value}` : String(value)));
        if (row.entry.text || GAMES[game].historyText) line.title = GAMES[game].historyText?.(row.entry, nameOf, t) || "";
        sheet.append(line);
      }
      const total = element("tr", null, "cards-total");
      total.append(element("td", "Σ"));
      const best = leaders(current.seats, current.lower_wins);
      totals.forEach((value, index) => {
        const cell = element("td", String(value));
        cell.classList.toggle("is-leader", best.includes(index) && rows.length > 0);
        total.append(cell);
      });
      sheet.append(total);
    }

    function renderLog() {
      const list = node("cards-log");
      list.replaceChildren();
      for (const entry of (table()?.public?.log || []).slice().reverse()) {
        const text = GAMES[game].logText(entry, nameOf(entry.seat), t);
        if (text) list.append(element("li", text));
      }
    }

    function statusText() {
      const current = table();
      if (ui.message) return ui.message;
      if (!current) return t("ui.cards_no_table", "No table is open.");
      if (current.status === "lobby") {
        return fill(t("ui.cards_waiting", "Seats: {n} of {min}–{max}. {names}"), {
          n: current.seats.length, min: current.min_players, max: current.max_players, names: current.seats.map((seat) => seat.name).join(", "),
        });
      }
      const flow = Controls.flowText(t, current, 0);
      if (current.paused || (current.status === "finished" && current.stopped)) return flow;
      const special = GAMES[game].status?.(current, helpers());
      if (special) return special;
      if (current.status === "finished") return t("ui.cards_deal_over", "The deal is over.");
      const turn = current.public?.turn;
      if (turn === mySeat()) return t("ui.cards_your_turn", "Your turn.");
      return fill(t("ui.cards_turn_of", "{name} is on turn."), { name: nameOf(turn) });
    }

    function render() {
      const current = table();
      const status = current?.status || "";
      const show = (id, visible) => { node(id).hidden = !visible; };
      const full = current && current.seats.length >= current.max_players;
      show("cards-create", !current);
      show("cards-join", ["lobby", "finished"].includes(status) && !seated() && !full);
      show("cards-leave", seated() && status !== "playing"); // then: give up
      show("cards-add-bot", ["lobby", "finished"].includes(status) && canSteer() && !full);
      show("cards-start", status === "lobby" && canSteer());
      show("cards-next", status === "finished" && (seated() || shared.canManage));
      show("cards-close", Boolean(current) && canSteer());
      controls?.update({
        pause: status === "playing" && (seated() || canSteer()), paused: paused(),
        stop: status === "playing" && canSteer(), reset: ["playing", "finished"].includes(status) && canSteer(),
        next: status === "finished",
        giveUp: status === "playing" && seated(),
      });
      node("cards-rules").textContent = t(...GAMES[game].rules);
      node("cards-status").textContent = statusText();
      node("cards-table").hidden = !current;
      renderSeats();
      renderCentre();
      renderControls();
      renderHand();
      renderScores();
      renderLog();
    }

    function helpers() {
      return { t, fill, element, button, cardNode, backs, move, render, ui, table, mySeat, nameOf, suitName, cardLabel, rankLabel, SUIT_SYMBOLS };
    }

    async function load() {
      try {
        const result = await ctx.partyAction("cards.state", { game });
        const previous = shared.table;
        shared = { table: result.table, clientId: result.client_id, canManage: Boolean(result.can_manage) };
        tableSounds(previous, shared.table);
        // A new deal or a changed hand clears what was half chosen.
        if (!previous || previous.deal !== shared.table?.deal || previous.status !== shared.table?.status) {
          Object.assign(ui, { mau: false, wishFor: "", selected: [], aside: [], ouvert: false, schneider: false, schwarz: false });
        }
        // Cards that have left the hand are no longer chosen or set aside.
        const held = new Set(shared.table?.mine?.hand || []);
        ui.selected = ui.selected.filter((card) => held.has(card));
        ui.aside = (ui.aside || []).filter((group) => group.every((card) => held.has(card)));
      } catch (error) {
        ui.message = ctx.partyErrorText(error);
      }
      render();
    }

    function tableSounds(previous, current) {
      const cue = Controls.flowCue(previous, current);
      if (cue) {
        sound(cue);
        return;
      }
      if (!previous || !current || previous.id !== current.id) return;
      if (previous.deal !== current.deal) sound("card");
      else if (previous.status === "playing" && current.status === "finished") sound("point");
      else if (current.status === "playing" && current.public?.turn === current.my_seat && previous.public?.turn !== current.my_seat) sound("turn");
      else if ((current.public?.log || []).length !== (previous.public?.log || []).length) sound("card");
    }

    async function action(name, extra = {}) {
      try {
        await ctx.partyAction(`cards.${name}`, { game, ...(table() ? { table: table().id } : {}), ...extra });
        ui.message = "";
      } catch (error) {
        ui.message = ctx.partyErrorText(error);
      }
      await load();
    }

    function selectGame(name) {
      if (!GAMES[name]) return;
      game = name;
      shared = { ...shared, table: null };
      ui.message = "";
      for (const item of document.querySelectorAll("[data-cards-game]")) {
        item.classList.toggle("active", item.dataset.cardsGame === name);
        item.setAttribute("aria-selected", String(item.dataset.cardsGame === name));
      }
      load().catch(() => {});
    }

    function applyText() {
      for (const [id, key, fallback] of STATIC_TEXT) if (node(id)) node(id).textContent = t(key, fallback);
      controls?.applyText();
      render();
    }

    function bind() {
      controls = Controls.create({
        prefix: "cards", onGiveUp: () => action("leave"), boxId: "cards-flow", t, isActive: ctx.isActive,
        onPause: (pause) => action("pause", { paused: pause }), onStop: () => action("stop"), onReset: () => action("reset"),
      });
      ctx.onPartyEvent("cards.changed", (data) => {
        if ((data.game === game || data.round === null) && ctx.isActive()) load().catch(() => {});
      });
      for (const type of ["party.resync", "games.resync"]) ctx.onPartyEvent(type, () => { if (ctx.isActive()) load().catch(() => {}); });
      for (const name of ["create", "join", "leave", "start", "next", "close"]) {
        node(`cards-${name}`).addEventListener("click", () => action(name));
      }
      node("cards-add-bot").addEventListener("click", () => action("add_bot"));
      for (const item of document.querySelectorAll("[data-cards-game]")) {
        item.addEventListener("click", () => selectGame(item.dataset.cardsGame));
      }
    }

    return { applyText, load, bind, showVariant: selectGame };
  }

  const api = { create, GAMES, cardLabel, rankLabel, scoreRows, leaders, fill, SUIT_SYMBOLS };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.CardsUI = api;
})();
