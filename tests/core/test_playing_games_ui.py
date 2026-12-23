"""The start view shows which games are being played (LLNG-595)."""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("node"), "Node.js is needed for frontend logic tests")
class PlayingGamesTests(unittest.TestCase):
    def test_only_online_players_of_library_games_count(self) -> None:
        source = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        start = source.index("  function playingGames(")
        end = source.index("  function playersOf(", start)
        script = r'''
const assert = require("assert");
''' + source[start:end] + r'''
const games = playingGames([
  {online: true, nickname: "A", activity: {game_id: "Quake"}},
  {online: true, nickname: "B", activity: {game_id: "quake"}},
  {online: false, nickname: "C", activity: {game_id: "quake"}},
  {online: true, nickname: "D", activity: {game_id: "minigame:skat", minigame: true}},
  {online: true, nickname: "E", activity: {}},
]);
assert.deepEqual([...games], [["quake", ["A", "B"]]]);
'''
        subprocess.run(["node", "-"], input=script, check=True, text=True, capture_output=True)
