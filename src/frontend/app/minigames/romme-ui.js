// Rommé: the Rommé parts of the card table window. The rules run on the party
// server (party/romme.py); this adds choosing cards, setting groups aside for
// the first meld, the melds on the table and the step shown in the status line.
(() => {
  const RANKS = "23456789TJQKA";
  const isJoker = (card) => card[0] === "X";
  const cardPoints = (card) => (card[1] === "A" ? 11 : "TJQK".includes(card[1]) ? 10 : Number(card[1]));

  // Points of the meld these cards form, 0 if they form none. Mirrors classify()
  // on the server, which decides; this only shows the running total.
  function groupPoints(cards) {
    const real = cards.filter((card) => !isJoker(card));
    const size = cards.length;
    if (size < 3 || size - real.length > real.length) return 0;
    const ranks = new Set(real.map((card) => card[1]));
    const suits = new Set(real.map((card) => card[0]));
    if (ranks.size === 1 && suits.size === real.length && size <= 4) return size * cardPoints(real[0]);
    if (suits.size !== 1 || ranks.size !== real.length || size > 13) return 0;
    // Positions 0 (low ace) to 13 (high ace); the highest window counts.
    for (let start = 14 - size; start >= 0; start -= 1) {
      const inside = (position) => position >= start && position < start + size;
      const at = (card) => (card[1] === "A" ? (inside(13) ? 13 : 0) : RANKS.indexOf(card[1]) + 1);
      const taken = new Set(real.map(at));
      // Two free places side by side would be two jokers side by side.
      const adjacent = Array.from({ length: size - 1 }, (_, i) => start + i).some((p) => !taken.has(p) && !taken.has(p + 1));
      if (real.every((card) => inside(at(card))) && !adjacent) {
        let points = 0;
        for (let p = start; p < start + size; p += 1) points += p === 0 ? 1 : p === 13 ? 11 : Math.min(10, p + 1);
        return points;
      }
    }
    return 0;
  }

  // Whether this card can take a joker's place in a meld on the table.
  function canSwap(meld, card) {
    if (isJoker(card)) return false;
    return meld.cards.some((held, place) => {
      const face = meld.faces[place];
      if (!isJoker(held)) return false;
      if (meld.kind === "run") return face === card.slice(0, 2);
      return meld.cards.length === 4 && face[1] === card[1] && !meld.faces.some((f) => f[0] === card[0]);
    });
  }

  function orderHand(hand, ui) {
    const aside = new Set((ui.aside || []).flat());
    const rank = (card) => (isJoker(card) ? RANKS.length : RANKS.indexOf(card[1]));
    const rest = hand.filter((card) => !aside.has(card));
    // The server sends the hand by suit.
    return ui.byRank ? rest.sort((a, b) => rank(a) - rank(b) || a.localeCompare(b)) : rest;
  }

  const asideTotal = (ui) => (ui.aside || []).reduce((sum, group) => sum + groupPoints(group), 0);
  const fill = (text, params) => Object.entries(params).reduce((out, [key, value]) => out.split(`{${key}}`).join(String(value)), text);

  function resultText(outcome, nameOf, t) {
    if (!outcome) return "";
    if (outcome.blocked) return t("ui.romme_blocked", "The stock is used up: the deal is counted as it stands.");
    const key = outcome.hand_win
      ? ["ui.romme_result_hand", "{name} wins with a Hand-Rommé: penalty points count double."]
      : ["ui.romme_result", "{name} wins."];
    return fill(t(...key), { name: nameOf(outcome.winner) });
  }

  const myTurn = (h) => h.table().status === "playing" && h.table().public.turn === h.mySeat() && !h.table().paused;

  const ROMME = {
    rules: ["ui.cards_romme_rules", "Draw, meld, discard. Sets are 3–4 cards of one rank in different suits, runs 3 or more in a row of one suit; jokers fill gaps. The first meld needs 30 points without jokers. Out of turn you may knock for the discard: you get it with two stock cards unless the player on turn takes it. Then you may take the discard, add cards to melds and swap jokers. Whoever gets rid of the last card wins; the rest score their hands (fewer is better)."],
    seatTags(pub, index, t) {
      return pub?.opened?.[index] ? [t("ui.romme_opened", "melded")] : [];
    },

    order: orderHand,
    selectable: () => true,
    cardClass: (card, mine) => (card === mine.drawn ? "is-drawn" : ""),

    handClick(card, h) {
      const { ui, render } = h;
      ui.selected = ui.selected.includes(card) ? ui.selected.filter((item) => item !== card) : [...ui.selected, card];
      render();
    },

    centre(centre, pub, h) {
      const { t, element, cardNode, backs, move, ui, table, mySeat, nameOf } = h;
      const playing = myTurn(h);
      const drawing = playing && pub.phase === "draw";
      const piles = element("div", null, "romme-piles");
      const stock = element("div", null, "cards-stock");
      stock.append(backs(pub.stock));
      if (drawing) {
        stock.classList.add("is-playable");
        stock.title = t("ui.romme_draw", "Draw from the stock");
        stock.addEventListener("click", () => move({ type: "draw", from: "stock" }));
      }
      const pile = element("div", null, "cards-pile");
      if (pub.top) {
        const take = drawing && table().mine.hand.length > 1;
        pile.append(cardNode(pub.top, { playable: take, onClick: take ? () => move({ type: "draw", from: "discard" }) : null }));
      }
      piles.append(stock, pile);
      const melds = element("div", null, "romme-melds");
      const adding = playing && pub.phase === "play" && pub.opened[mySeat()] && ui.selected.length === 1;
      pub.melds.forEach((meld, index) => {
        const box = element("div", null, "romme-meld");
        box.title = nameOf(meld.owner);
        meld.cards.forEach((card, place) => {
          const shown = cardNode(card, { small: true });
          // What a joker stands for: ♥7 in a run, only the rank in a set.
          if (isJoker(card)) {
            const face = meld.faces[place];
            const stands = isJoker(face) ? h.rankLabel(face[1], t) : h.cardLabel(face, t);
            shown.append(element("span", stands, "romme-face"));
          }
          box.append(shown);
        });
        if (adding) {
          const card = ui.selected[0];
          box.classList.add("is-playable");
          box.setAttribute("role", "button");
          box.tabIndex = 0;
          const add = () => move({ type: canSwap(meld, card) ? "swap" : "layoff", card, meld: index });
          box.addEventListener("click", add);
          box.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); add(); } });
        }
        melds.append(box);
      });
      centre.append(piles, melds);
    },

    controls(controls, pub, mine, h) {
      if (!mine) return;
      const { t, element, button, cardNode, move, render, ui, table } = h;
      const playing = myTurn(h);
      const opened = pub.opened[h.mySeat()];
      if (playing && pub.phase === "draw") {
        controls.append(button(t("ui.romme_draw", "Draw from the stock"), () => move({ type: "draw", from: "stock" })));
        const take = button(t("ui.romme_take", "Take the discard"), () => move({ type: "draw", from: "discard" }));
        take.disabled = mine.hand.length < 2 || !pub.top;
        controls.append(take);
      }
      controls.append(button(ui.byRank ? t("ui.romme_sort_suit", "Sort by suit") : t("ui.romme_sort_rank", "Sort by rank"), () => {
        ui.byRank = !ui.byRank;
        render();
      }));
      if (table().status !== "playing") return;
      if (mine.can_knock && !table().paused) controls.append(button(t("ui.romme_knock", "Knock (discard + 2 cards)"), () => move({ type: "knock" })));
      const selected = groupPoints(ui.selected);
      const keep = button(fill(t("ui.romme_keep", "Set group aside ({n})"), { n: selected }), () => {
        ui.aside = [...(ui.aside || []), ui.selected];
        ui.selected = [];
        render();
      });
      // The first meld is made without jokers.
      keep.disabled = !selected || ui.selected.some(isJoker);
      if (!opened) controls.append(keep);
      const total = asideTotal(ui) + selected;
      const groups = [...(ui.aside || []), ...(selected ? [ui.selected] : [])];
      const meld = button(fill(t("ui.romme_meld", "Meld ({n})"), { n: total }), () => {
        // Cards that leave the hand drop out of the selection when the table reloads.
        move({ type: "meld", melds: groups });
      });
      // Cards chosen but forming no group would silently stay behind.
      meld.disabled = !playing || pub.phase !== "play" || !groups.length || (ui.selected.length > 0 && !selected)
        || (!opened && (total < pub.first_meld || groups.flat().some(isJoker)))
        // The last card has to be discarded.
        || groups.flat().length >= mine.hand.length;
      controls.append(meld);
      const drop = button(t("ui.romme_discard", "Discard"), () => {
        move({ type: "discard", card: ui.selected[0] });
      });
      drop.disabled = !playing || pub.phase !== "play" || ui.selected.length !== 1;
      controls.append(drop);
      if (ui.aside?.length) {
        const shelf = element("div", null, "romme-aside");
        shelf.append(element("span", fill(t("ui.romme_aside", "Set aside: {n} of {min}"), { n: asideTotal(ui), min: pub.first_meld })));
        for (const group of ui.aside) {
          const box = element("div", null, "romme-meld");
          for (const card of group) box.append(cardNode(card, { small: true }));
          shelf.append(box);
        }
        shelf.append(button(t("ui.romme_unkeep", "Take back"), () => { ui.aside = []; render(); }));
        controls.append(shelf);
      }
    },

    logText(entry, name, t) {
      const card = entry.card ? window.CardsUI.cardLabel(entry.card, t) : "";
      const keys = {
        draw: ["ui.romme_log_draw", "{name} draws from the stock"], take: ["ui.romme_log_take", "{name} takes {card}"],
        meld: ["ui.romme_log_meld", "{name} melds {n} cards ({points})"], layoff: ["ui.romme_log_layoff", "{name} adds {card}"],
        swap: ["ui.romme_log_swap", "{name} swaps {card} for a joker"], discard: ["ui.romme_log_discard", "{name} discards {card}"],
        win: entry.hand ? ["ui.romme_log_hand", "{name}: Hand-Rommé!"] : ["ui.romme_log_win", "{name} is out"],
        knock: ["ui.romme_log_knock", "{name} knocks"], claim: ["ui.romme_log_claim", "{name} gets {card} and two stock cards"],
        blocked: ["ui.romme_blocked", "The stock is used up: the deal is counted as it stands."],
      }[entry.action];
      return keys ? fill(t(...keys), { name, card, n: entry.count ?? "", points: entry.points ?? "" }) : "";
    },

    status(table, h) {
      const pub = table.public;
      if (!pub) return "";
      if (pub.phase === "done") return resultText(pub, h.nameOf, h.t);
      if (pub.turn !== h.mySeat()) {
        return pub.knocker === h.mySeat() && pub.knocker !== null
          ? h.t("ui.romme_knocked", "You knocked: unless the discard is taken, you get it with two stock cards.") : "";
      }
      if (pub.phase === "draw") {
        return h.t("ui.romme_step_draw", "Your turn: draw from the stock or take the discard.");
      }
      return pub.opened[h.mySeat()]
        ? h.t("ui.romme_step_play", "Meld, or choose one card and click a meld to add it. Then discard one card.")
        : h.t("ui.romme_step_first", "Meld at least 30 points without jokers (choose cards, set groups aside), or choose one card and discard it.");
    },

    historyText(entry, nameOf, t) {
      return resultText(entry.romme, nameOf, t);
    },
  };

  const api = { ROMME, groupPoints, canSwap, orderHand };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else if (window.CardsUI) window.CardsUI.GAMES.romme = ROMME;
})();
