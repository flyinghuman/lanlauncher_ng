"""Card table window helpers and markup (LLNG-383)."""

from __future__ import annotations

import json
import random
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from src.core.party import romme

SCRIPT = r"""
const assert = require("assert");
const U = require(process.argv[2]);
const t = (_key, fallback) => fallback;
assert.equal(U.cardLabel("HT", t), "♥10");
assert.equal(U.cardLabel("CJ", t), "♣J");
assert.equal(U.cardLabel("SJ", (key, fallback) => (key === "ui.cards_rank_J" ? "B" : fallback)), "♠B");
assert.equal(U.fill("{a} and {a}", { a: 1 }), "1 and 1");

const seats = [{ name: "A", score: 12 }, { name: "B", score: 0 }, { name: "C", score: 0 }];
const sheet = U.scoreRows([{ deal: 1, deltas: [12, 0, 0] }], seats);
assert.deepEqual(sheet.rows[0].cells, [12, 0, 0]);
assert.deepEqual(sheet.totals, [12, 0, 0]);
assert.deepEqual(U.leaders(seats, true), [1, 2], "penalty points: the lowest leads");
assert.deepEqual(U.leaders(seats, false), [0]);

const log = U.GAMES.maumau.logText;
assert.equal(log({ action: "play", card: "SJ", wish: "H" }, "Ada", t), "Ada plays ♠J – wishes Hearts");
assert.equal(log({ action: "draw", count: 4 }, "Ada", t), "Ada draws 4");
assert.equal(log({ action: "forgot_mau", count: 2 }, "Ada", t), "Ada forgot Mau and draws 2");
assert.equal(log({ action: "unknown" }, "Ada", t), "");
"""

SKAT_SCRIPT = r"""
const assert = require("assert");
const K = require(process.argv[2]);
const t = (_key, fallback) => fallback;
const fill = (text, params) => Object.entries(params).reduce((out, [k, v]) => out.split(`{${k}}`).join(String(v)), text);
assert.equal(K.gameName("H", t), "Hearts");
assert.equal(K.gameName("grand", t), "Grand");
assert.equal(K.announcement({ game: "C", hand: true, schneider_announced: true }, t), "Clubs hand schneider announced");
assert.equal(K.announcement({ game: "null", ouvert: true }, t), "Null ouvert");
assert.deepEqual(K.BID_VALUES.slice(0, 6), [18, 20, 22, 23, 24, 27]);
assert.deepEqual(K.bidChoices({ next_bid: 33 }, K.BID_VALUES).slice(0, 3), [33, 35, 36]);
const won = { game: "H", hand: false, points: 75, score: 30, won: true, with: true, matadors: 2, schneider: false, schwarz: false, overbid: false };
assert.equal(K.outcomeText(won, "Ada", t, fill), "Ada wins Hearts with 75 points: +30 (with 2)");
const lost = { ...won, won: false, score: -80, points: 80, overbid: true, bid: 36, with: false };
assert.equal(K.outcomeText(lost, "Ada", t, fill), "Ada loses Hearts with 80 points: -80 (without 2, overbid (36))");
assert.equal(K.outcomeText({ thrown_in: true }, "", t, fill), "Everybody passed – thrown in.");
assert.deepEqual(K.SKAT.seatTags({ phase: "bidding", roles: { "1": "middlehand" }, passed: [1], declarer: null }, 1, t),
  ["middlehand", "passed"]);
assert.equal(K.SKAT.logText({ action: "declare", game: "grand", hand: true }, "Bo", t), "Bo announces Grand hand");
"""

UI_FILES = sorted(Path("src/frontend/app/minigames").glob("*.js"))
CARD_UI = [path for path in UI_FILES if path.name in {"cards-ui.js", "skat-ui.js", "romme-ui.js"}]
CARD_BACKEND = [Path("src/core/party/cards.py"), Path("src/core/party/maumau.py"), Path("src/core/party/skat.py"), Path("src/core/party/romme.py")]


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class CardsScriptTests(unittest.TestCase):
    def test_helpers(self) -> None:
        source = Path("src/frontend/app/minigames/cards-ui.js").resolve()
        result = subprocess.run(["node", "-", str(source)], input=SCRIPT, capture_output=True, text=True, timeout=30,
                                check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_skat_helpers(self) -> None:
        source = Path("src/frontend/app/minigames/skat-ui.js").resolve()
        result = subprocess.run(["node", "-", str(source)], input=SKAT_SCRIPT, capture_output=True, text=True,
                                timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


    def test_romme_window_counts_like_the_server(self) -> None:
        rng = random.Random(5)
        cards = romme.deck()
        groups = []
        # Mostly near-melds, so that both outcomes are common.
        for _ in range(4000):
            pool = rng.choice([
                [card for card in cards if card[0] in (rng.choice("CSHD"), "X")],
                [card for card in cards if card[1] in (rng.choice(romme.RANKS), "X")],
            ])
            groups.append(rng.sample(pool, rng.randint(3, 5)))
        groups += [["HA0", "H20", "H30"], ["HQ0", "HK0", "HA0"], ["HK0", "HA0", "H20"], ["XX0", "XX1", "H50"]]
        expected = [(romme.classify(group) or {}).get("points", 0) for group in groups]
        source = Path("src/frontend/app/minigames/romme-ui.js").resolve()
        script = (
            "const U=require(process.argv[2]);const groups=" + json.dumps(groups)
            + ";process.stdout.write(JSON.stringify(groups.map(U.groupPoints)));"
        )
        result = subprocess.run(["node", "-", str(source)], input=script, capture_output=True, text=True,
                                timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), expected)
        self.assertGreater(sum(map(bool, expected)), 100)


    def test_romme_helpers(self) -> None:
        source = Path("src/frontend/app/minigames/romme-ui.js").resolve()
        script = r"""
const assert = require("assert");
const U = require(process.argv[2]);
const run = { kind: "run", cards: ["H50", "XX0", "H70"], faces: ["H5", "H6", "H7"] };
assert.equal(U.canSwap(run, "H60"), true);
assert.equal(U.canSwap(run, "S60"), false);
const set = { kind: "set", cards: ["H70", "S70", "XX0"], faces: ["H7", "S7", "X7"] };
assert.equal(U.canSwap(set, "C70"), false);
assert.equal(U.canSwap({ kind: "set", cards: ["H70", "S70", "D70", "XX0"], faces: ["H7", "S7", "D7", "X7"] }, "C70"), true);
assert.equal(U.canSwap(set, "H71"), false);
const hand = ["C90", "S20", "H90", "XX0"];
assert.deepEqual(U.orderHand(hand, { aside: [["S20"]] }), ["C90", "H90", "XX0"]);
assert.deepEqual(U.orderHand(hand, { byRank: true }), ["S20", "C90", "H90", "XX0"]);
"""
        result = subprocess.run(["node", "-", str(source)], input=script, capture_output=True, text=True,
                                timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


class CardsMarkupTests(unittest.TestCase):
    def test_panel_elements_texts_and_errors(self) -> None:
        html = Path("src/frontend/app/index.html").read_text(encoding="utf-8")
        self.assertIn('data-minigame="cards"', html)
        self.assertIn('src="/app/minigames/cards-ui.js"', html)
        keys: set[str] = set()
        for path in CARD_UI:
            script = path.read_text(encoding="utf-8")
            for element_id in re.findall(r'node\("(cards-[a-z-]+)"\)', script):
                self.assertIn(f'id="{element_id}"', html, element_id)
            keys |= set(re.findall(r'"(ui\.(?:cards|skat|romme)_[a-zA-Z_]+)"', script))
        messages = {message for path in CARD_BACKEND if path.exists()
                    for message in re.findall(r'"(party_(?:cards|skat|romme)_[a-z_]+)"', path.read_text(encoding="utf-8"))}
        for language in ("en", "de"):
            texts = Path(f"src/frontend/app/locales/{language}/ui.json").read_text(encoding="utf-8")
            for key in keys:
                self.assertIn(f'"{key}"', texts, f"{language}: {key}")
            for message in messages:
                self.assertIn(f'"status.error_{message}"', texts, f"{language}: {message}")


if __name__ == "__main__":
    unittest.main()
