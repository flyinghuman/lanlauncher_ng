"""The upgrade tree in the windows of Bulwark and Swarm Watch (LLNG-532)."""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from src.core.party import bulwark_rules as BR
from src.core.party import swarmwatch_rules as SR

MINIGAMES = Path("src/frontend/app/minigames")
LOCALES = Path("src/frontend/app/locales")

SCRIPT = r"""
const assert = require("assert");
const fs = require("fs");
const T = require(process.argv[1]);
const trees = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
for (const tree of Object.values(trees)) {
  const columns = T.branches(tree);
  assert.deepStrictEqual(columns.map((c) => c.nodes.length), columns.map(() => 3));
  for (const column of columns) assert.deepStrictEqual(column.nodes.map((n) => n.tier), [1, 2, 3]);
  const first = tree[0], second = tree.find((n) => n.requires === first.id);
  assert.strictEqual(T.stateOf(first, [], 0), "needs-point");
  assert.strictEqual(T.stateOf(first, [], 1), "open");
  assert.strictEqual(T.stateOf(second, [], 5), "needs-step", "no point helps without the step before");
  assert.strictEqual(T.stateOf(second, [first.id], 1), "open");
  assert.strictEqual(T.stateOf(first, [first.id], 1), "done");
}

// Drawing: a stub of the few DOM calls the module makes.
class El {
  constructor(tag) { this.tag = tag; this.children = []; this.dataset = {}; this.className = ""; this.textContent = ""; this.listeners = {}; this.disabled = false; }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  setAttribute() {}
  addEventListener(name, fn) { this.listeners[name] = fn; }
}
global.document = { createElement: (tag) => new El(tag) };
const tree = trees.bulwark;
const box = new El("div");
const sent = [];
const t = (key, fallback) => key;
T.render(box, { tree, unlocked: ["artillery1"], points: 1, canSpend: true, t, onUnlock: (id) => sent.push(id) });
const buttons = [];
const walk = (item) => { if (item.tag === "button") buttons.push(item); item.children.forEach((c) => c && c.children && walk(c)); };
walk(box);
assert.strictEqual(buttons.length, tree.length);
const byNode = Object.fromEntries(buttons.map((b) => [b.dataset.node, b]));
assert.ok(byNode.artillery1.className.includes("is-done") && byNode.artillery1.disabled);
assert.ok(byNode.artillery2.className.includes("is-open") && !byNode.artillery2.disabled);
assert.ok(byNode.artillery3.className.includes("is-needs-step") && byNode.artillery3.disabled);
byNode.artillery2.listeners.click();
assert.deepStrictEqual(sent, ["artillery2"]);
T.render(box, { tree, unlocked: [], points: 1, canSpend: false, t, onUnlock: () => sent.push("x") });
const locked = [];
const collect = (item) => { if (item.tag === "button") locked.push(item); item.children.forEach((c) => c && c.children && collect(c)); };
collect(box);
assert.ok(locked.every((b) => b.disabled), "nothing to spend while a game runs");
"""


def _tree(nodes) -> list[dict]:
    return [{**node, "unlocks": list(node["unlocks"])} for node in nodes]


class TechTreeUiTests(unittest.TestCase):
    def test_branches_states_and_clicks(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "trees.json"
            path.write_text(json.dumps({"bulwark": _tree(BR.TREE), "swarmwatch": _tree(SR.TREE)}), encoding="utf-8")
            result = subprocess.run(["node", "-e", SCRIPT, str((MINIGAMES / "techtree.js").resolve()), str(path)],
                                    capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_every_text_of_both_trees_exists_in_both_languages(self) -> None:
        keys = {"ui.techtree_title", "ui.techtree_hint", "ui.techtree_points", "ui.techtree_unlocked", "ui.techtree_unlock",
                "ui.techtree_needs_step", "ui.techtree_needs_point", "ui.swarmwatch_weapon_label", "ui.swarmwatch_weapon_blaster"}
        for tree in (BR.TREE, SR.TREE):
            for node in tree:
                kind, item = node["unlocks"]
                keys |= {f"ui.techtree_branch_{node['branch']}", f"ui.techtree_kind_{kind}",
                         f"ui.techtree_item_{item}", f"ui.techtree_desc_{item}"}
        for kind in SR.TURRETS:
            keys |= {f"ui.swarmwatch_up_turret_{kind}{suffix}" for suffix in ("", "_text", "_kids", "_text_kids")}
        for source in ("bulwark.py", "swarmwatch.py", "techtree.py"):
            text = Path("src/core/party", source).read_text(encoding="utf-8")
            keys |= {f"status.error_{message}" for message in re.findall(r'"(party_(?:techtree|bulwark_locked|swarmwatch_locked)[a-z_]*)"', text)}
        for language in ("en", "de"):
            texts = json.loads((LOCALES / language / "ui.json").read_text(encoding="utf-8-sig"))
            self.assertEqual(sorted(keys - set(texts)), [], language)

    def test_the_panels_have_a_button_for_every_tower_weapon_and_the_tree_boxes(self) -> None:
        html = Path("src/frontend/app/index.html").read_text(encoding="utf-8")
        for name in set(BR.STRUCTURES) - {"wall"} | {"upgrade", "sell"}:
            self.assertIn(f'id="bulwark-tool-{name}"', html, name)
        for name in BR.WEAPONS:
            self.assertIn(f'id="bulwark-weapon-{name}"', html, name)
        for name in ("bulwark-tree", "swarmwatch-tree", "swarmwatch-weapons"):
            self.assertIn(f'id="{name}"', html)
        # The tree opens in a dialog so it takes no room on the game page.
        for game in ("bulwark", "swarmwatch"):
            for part in ("open", "body", "close"):
                self.assertIn(f'id="{game}-tree-{part}"', html)
        self.assertIn("/app/minigames/techtree.js", html)
        script = (MINIGAMES / "bulwark-ui.js").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'STRUCTURE_ORDER = \[(.*?)\]', script)[0].replace('"', "").replace(" ", "").split(","),
                         list(BR.STRUCTURES), "effects carry the index of the tower kind")
        swarm = (MINIGAMES / "swarmwatch-ui.js").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'const TURRETS = \[(.*?)\]', swarm)[0].replace('"', "").replace(" ", "").split(","),
                         list(SR.TURRETS), "the snapshot carries the index of the turret kind")


if __name__ == "__main__":
    unittest.main()
