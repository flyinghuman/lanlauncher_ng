// Skat (LLNG-384): the Skat parts of the card table window. The rules and the
// scoring run on the party server (party/skat.py); this adds bidding, skat,
// declaration and trick display to CardsUI.
(() => {
  const BASE = { C: 12, S: 11, H: 10, D: 9, grand: 24 };
  const NULL_VALUES = { "false,false": 23, "true,false": 35, "false,true": 46, "true,true": 59 };
  const ROLE_TEXT = {
    forehand: ["ui.skat_forehand", "forehand"], middlehand: ["ui.skat_middlehand", "middlehand"], rearhand: ["ui.skat_rearhand", "rearhand"],
  };

  function gameName(game, t) {
    if (game === "grand") return t("ui.skat_grand", "Grand");
    if (game === "null") return t("ui.skat_null", "Null");
    return t(`ui.cards_suit_${game}`, { C: "Clubs", S: "Spades", H: "Hearts", D: "Diamonds" }[game] || game);
  }

  // "Hearts hand schneider announced" and so on.
  function announcement(info, t) {
    const parts = [gameName(info.game, t)];
    if (info.hand) parts.push(t("ui.skat_hand", "hand"));
    if (info.ouvert) parts.push(t("ui.skat_ouvert", "ouvert"));
    if (info.schwarz_announced) parts.push(t("ui.skat_schwarz_announced", "schwarz announced"));
    else if (info.schneider_announced) parts.push(t("ui.skat_schneider_announced", "schneider announced"));
    return parts.join(" ");
  }

  // One line for the result of a deal, also used as the score sheet tooltip.
  function outcomeText(outcome, name, t, fill) {
    if (!outcome || outcome.thrown_in) return t("ui.skat_thrown_in", "Everybody passed – thrown in.");
    const game = announcement({ ...outcome, hand: outcome.hand }, t);
    let text;
    if (outcome.game === "null") {
      text = fill(t(outcome.won ? "ui.skat_result_null_won" : "ui.skat_result_null_lost",
        outcome.won ? "{name} wins {game}: {score}" : "{name} loses {game}: {score}"), { name, game, score: outcome.score });
    } else {
      text = fill(t(outcome.won ? "ui.skat_result_won" : "ui.skat_result_lost",
        outcome.won ? "{name} wins {game} with {points} points: {score}" : "{name} loses {game} with {points} points: {score}"),
      { name, game, points: outcome.points, score: outcome.score > 0 ? `+${outcome.score}` : outcome.score });
      const extras = [fill(t(outcome.with ? "ui.skat_with" : "ui.skat_without", outcome.with ? "with {n}" : "without {n}"), { n: outcome.matadors })];
      if (outcome.schneider) extras.push(t("ui.skat_schneider", "schneider"));
      if (outcome.schwarz) extras.push(t("ui.skat_schwarz", "schwarz"));
      if (outcome.overbid) extras.push(fill(t("ui.skat_overbid", "overbid ({bid})"), { bid: outcome.bid }));
      text += ` (${extras.join(", ")})`;
    }
    return text;
  }

  // The bids a bidder can choose from right now.
  function bidChoices(pub, values) {
    return values.filter((value) => value >= pub.next_bid).slice(0, 14);
  }

  const BID_VALUES = (() => {
    const values = new Set([23, 35, 46, 59]);
    for (const base of [9, 10, 11, 12]) for (let multiplier = 2; multiplier <= 18; multiplier += 1) values.add(base * multiplier);
    for (let multiplier = 2; multiplier <= 11; multiplier += 1) values.add(24 * multiplier);
    return [...values].sort((a, b) => a - b);
  })();

  const SKAT = {
    rules: ["ui.skat_rules", "Three players, 32 cards, 10 each and two in the skat. Bid for the right to play alone; then pick up the skat and put two cards away, or play hand. You need 61 of 120 points (null: no trick at all). A won game scores its value, a lost one twice its value negative."],

    seatTags(pub, index, t) {
      if (!pub) return [];
      const tags = [];
      const role = pub.roles?.[String(index)];
      if (role && ["bidding", "skat", "discard", "declare"].includes(pub.phase)) tags.push(t(...ROLE_TEXT[role]));
      if (pub.declarer === index && pub.phase !== "bidding") tags.push(t("ui.skat_declarer", "declarer"));
      if (pub.phase === "bidding" && pub.passed.includes(index)) tags.push(t("ui.skat_passed", "passed"));
      if (pub.phase === "playing" || pub.phase === "done") {
        tags.push(this.fillText(t("ui.skat_tricks", "{n} tricks"), { n: pub.tricks[index] }));
      }
      return tags;
    },

    fillText(text, params) {
      return Object.entries(params).reduce((out, [key, value]) => out.split(`{${key}}`).join(String(value)), text);
    },

    centre(centre, pub, h) {
      const { t, fill, element, cardNode, backs, nameOf } = h;
      const info = element("div", null, "skat-info");
      if (pub.phase === "bidding") {
        info.append(element("strong", fill(t("ui.skat_bid_now", "Bid: {bid}"), { bid: pub.bid || "–" })));
        if (pub.stage === 3) info.append(element("span", fill(t("ui.skat_last_chance", "{name} may play at 18"), { name: nameOf(pub.bidder) })));
        else info.append(element("span", fill(t("ui.skat_says_to", "{bidder} bids to {listener}"), { bidder: nameOf(pub.bidder), listener: nameOf(pub.listener) })));
        centre.append(info, backs(2));
        return;
      }
      if (pub.game) info.append(element("strong", `${nameOf(pub.declarer)}: ${announcement({ ...pub, hand: pub.hand_game }, t)}`));
      else info.append(element("strong", fill(t("ui.skat_declarer_is", "{name} plays for {bid}"), { name: nameOf(pub.declarer), bid: pub.bid })));
      centre.append(info);
      if (["skat", "discard", "declare"].includes(pub.phase)) {
        centre.append(backs(pub.phase === "skat" ? 2 : 0));
        return;
      }
      const trick = element("div", null, "skat-trick");
      const shown = pub.trick.length ? pub.trick : pub.last_trick;
      for (const item of shown) {
        const slot = element("div", null, "skat-trick-card");
        slot.classList.toggle("is-last", !pub.trick.length);
        slot.append(cardNode(item.card), element("span", nameOf(item.seat)));
        trick.append(slot);
      }
      centre.append(trick);
      if (pub.open_hand) {
        const open = element("div", null, "skat-open-hand");
        open.append(element("span", t("ui.skat_open_hand", "Open cards of the declarer:")));
        for (const card of pub.open_hand) open.append(cardNode(card, { small: true }));
        centre.append(open);
      }
      if (pub.phase === "done") {
        const skat = element("div", null, "skat-open-hand");
        skat.append(element("span", t("ui.skat_skat", "Skat:")));
        for (const card of pub.skat || []) skat.append(cardNode(card, { small: true }));
        centre.append(skat);
      }
    },

    controls(controls, pub, mine, h) {
      const { t, fill, element, button, move, ui, mySeat, render } = h;
      if (!mine || pub.turn !== mySeat()) return;
      if (pub.phase === "bidding") {
        if (pub.bid_turn === "listener") {
          controls.append(button(fill(t("ui.skat_hold", "Yes ({bid})"), { bid: pub.bid }), () => move({ type: "hold" })));
        } else if (pub.stage === 3) {
          controls.append(button(t("ui.skat_play_18", "Play at 18"), () => move({ type: "bid", value: 18 })));
        } else {
          const select = element("select", null, "skat-bid-select");
          select.setAttribute("aria-label", t("ui.skat_bid_value", "Bid value"));
          for (const value of bidChoices(pub, BID_VALUES)) {
            const option = element("option", String(value));
            option.value = String(value);
            select.append(option);
          }
          controls.append(select, button(t("ui.skat_bid", "Bid"), () => move({ type: "bid", value: Number(select.value) })));
        }
        controls.append(button(t("ui.skat_pass", "Pass"), () => move({ type: "pass" })));
        return;
      }
      if (pub.phase === "skat") {
        controls.append(button(t("ui.skat_pickup", "Pick up the skat"), () => move({ type: "pickup" })),
          button(t("ui.skat_play_hand", "Play hand"), () => move({ type: "hand" })));
        return;
      }
      if (pub.phase === "discard") {
        controls.append(element("span", t("ui.skat_discard_hint", "Choose two cards to put away."), "cards-controls-label"));
        const away = button(t("ui.skat_discard", "Put away"), () => {
          const cards = ui.selected.slice();
          ui.selected = [];
          move({ type: "discard", cards });
        });
        away.disabled = ui.selected.length !== 2;
        controls.append(away);
        return;
      }
      if (pub.phase === "declare") {
        const hand = pub.hand_game;
        const option = (key, label, allowed) => {
          if (!allowed) { ui[key] = false; return; }
          const box = element("label", null, "skat-option");
          const input = element("input");
          input.type = "checkbox";
          input.checked = Boolean(ui[key]);
          input.addEventListener("change", () => { ui[key] = input.checked; render(); });
          box.append(input, document.createTextNode(` ${label}`));
          controls.append(box);
        };
        option("ouvert", t("ui.skat_ouvert_option", "Ouvert (open cards)"), true);
        option("schneider", t("ui.skat_schneider_option", "Announce schneider"), hand);
        option("schwarz", t("ui.skat_schwarz_option", "Announce schwarz"), hand);
        const games = element("div", null, "skat-games");
        for (const game of ["C", "S", "H", "D", "grand", "null"]) {
          const nullValue = NULL_VALUES[`${hand},${Boolean(ui.ouvert)}`];
          const label = game === "null" ? `${gameName(game, t)} (${nullValue})` : `${h.SUIT_SYMBOLS[game] || ""} ${gameName(game, t)} (${BASE[game]})`;
          const choose = button(label.trim(), () => move({
            type: "declare", game, ouvert: Boolean(ui.ouvert),
            schneider: game !== "null" && Boolean(ui.schneider), schwarz: game !== "null" && Boolean(ui.schwarz),
          }), game.length === 1 ? `suit-${game}` : "");
          // Open suit or grand games are only possible as hand games.
          choose.disabled = (game === "null" && nullValue < pub.bid) || (ui.ouvert && game !== "null" && !hand);
          games.append(choose);
        }
        controls.append(games);
      }
    },

    selectable(pub, mine, _card) {
      return pub?.phase === "discard" && Boolean(mine) && mine.hand.length === 12;
    },

    handClick(card, h) {
      const { ui, table, move, render } = h;
      const pub = table().public;
      const mine = table().mine;
      if (pub.phase === "discard" && mine.hand.length === 12) {
        ui.selected = ui.selected.includes(card) ? ui.selected.filter((item) => item !== card) : [...ui.selected, card].slice(-2);
        render();
        return;
      }
      if (pub.phase === "playing" && (mine.playable || []).includes(card)) move({ type: "play", card });
    },

    logText(entry, name, t) {
      const fill = this.fillText;
      switch (entry.action) {
        case "bid": return fill(t("ui.skat_log_bid", "{name}: {value}"), { name, value: entry.value });
        case "hold": return fill(t("ui.skat_log_hold", "{name}: yes"), { name });
        case "pass": return fill(t("ui.skat_log_pass", "{name}: pass"), { name });
        case "declarer": return fill(t("ui.skat_log_declarer", "{name} plays for {value}"), { name, value: entry.value });
        case "hand": return fill(t("ui.skat_log_hand", "{name} plays hand"), { name });
        case "pickup": return fill(t("ui.skat_log_pickup", "{name} picks up the skat"), { name });
        case "discard": return fill(t("ui.skat_log_discard", "{name} puts two cards away"), { name });
        case "declare": return fill(t("ui.skat_log_declare", "{name} announces {game}"), { name, game: announcement(entry, t) });
        case "play": return fill(t("ui.cards_log_play", "{name} plays {card}"), { name, card: window.CardsUI.cardLabel(entry.card, t) });
        case "trick": return fill(t("ui.skat_log_trick", "{name} takes the trick ({points})"), { name, points: entry.points });
        case "thrown_in": return t("ui.skat_thrown_in", "Everybody passed – thrown in.");
        default: return "";
      }
    },

    status(table, h) {
      const pub = table.public;
      if (!pub) return "";
      if (pub.phase === "done") return outcomeText(pub.outcome, h.nameOf(pub.declarer), h.t, h.fill);
      return "";
    },

    historyText(entry, nameOf, t) {
      const outcome = entry.skat;
      const fill = (text, params) => Object.entries(params).reduce((out, [key, value]) => out.split(`{${key}}`).join(String(value)), text);
      return outcomeText(outcome, outcome?.declarer !== undefined ? nameOf(outcome.declarer) : "", t, fill);
    },
  };

  const api = { SKAT, gameName, announcement, outcomeText, bidChoices, BID_VALUES };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else if (window.CardsUI) window.CardsUI.GAMES.skat = SKAT;
})();
