"""The Tools section of the left navigation (LLNG-501), run under Node."""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS_JS = REPO_ROOT / "src" / "frontend" / "app" / "tools.js"
APP_JS = REPO_ROOT / "src" / "frontend" / "app" / "app.js"
INDEX_HTML = REPO_ROOT / "src" / "frontend" / "app" / "index.html"


def _node(script: str):
    result = subprocess.run(["node", "-"], input=script, check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class ToolsUiTests(unittest.TestCase):
    def test_rows_and_actions_follow_the_sync_phase(self) -> None:
        out = _node(
            f"""
const tools = require({json.dumps(str(TOOLS_JS))});
const item = {{ id: "img", title: "Image", version: "2", size_gb: "3.5", tool_type: "netboot-image" }};
const phases = [{{}}, {{ active: true, progress_percent: 40 }}, {{ progress_percent: 100 }}].map((s) => {{
  const model = tools.rowModel(item, s);
  return [model.phase, model.percent, tools.actionsFor(model)];
}});
console.log(JSON.stringify(phases));
"""
        )
        self.assertEqual(out, [["missing", 0, ["download"]], ["downloading", 40, ["stop"]], ["ready", 100, ["remove"]]])

    def test_the_tab_shows_only_with_a_tool_or_when_forced(self) -> None:
        out = _node(
            f"""
const tools = require({json.dumps(str(TOOLS_JS))});
global.document = {{ getElementById: () => null }};
const seen = [];
const make = (items) => tools.create({{
  apiGet: async () => ({{ items }}),
  t: (key, fallback) => fallback,
  onVisibility: (visible) => seen.push(visible),
}});
(async () => {{
  await make([]).load();
  await make([]).load({{ forceVisible: true }});
  await make([{{ id: "a" }}]).load();
  console.log(JSON.stringify(seen));
}})();
"""
        )
        self.assertEqual(out, [False, True, True])

    def test_the_page_wires_the_tools_tab(self) -> None:
        html = INDEX_HTML.read_text(encoding="utf-8")
        script = APP_JS.read_text(encoding="utf-8")
        self.assertIn('id="tab-tools-btn"', html)
        self.assertIn('id="tools-panel"', html)
        self.assertIn('src="/app/tools.js"', html)
        # Tools are listed on their own and never among the game tiles.
        self.assertIn("/catalog/games?kind=tool", TOOLS_JS.read_text(encoding="utf-8"))
        self.assertIn('[el.toolsPanel, "tools"]', script)


if __name__ == "__main__":
    unittest.main()
