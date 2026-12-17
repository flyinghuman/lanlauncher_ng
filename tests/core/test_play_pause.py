from __future__ import annotations

import unittest

from src.core.sync.play_pause import RESUME_AFTER_SECONDS, SCAN_SECONDS, PlayPause


class PlayPauseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = 1000.0
        self.game = ""
        self.on = True
        self.calls: list[str] = []
        self.maintained: list[float] = []
        self.pause = PlayPause(
            enabled=lambda: self.on,
            running_game=lambda: self.game,
            pause=lambda: self.calls.append("pause") or True,
            resume=lambda: self.calls.append("resume"),
            maintain=lambda: self.maintained.append(self.now),
            clock=lambda: self.now,
        )

    def step(self, seconds: float = SCAN_SECONDS) -> None:
        self.now += seconds
        self.pause.tick()

    def test_pauses_for_a_game_and_resumes_after_the_grace_time(self) -> None:
        self.game = "demo"
        self.step()
        self.step()
        self.game = ""
        self.step()
        self.assertEqual(self.calls, ["pause"])
        self.step(RESUME_AFTER_SECONDS)
        self.assertEqual(self.calls, ["pause", "resume"])

    def test_maintains_on_every_scan_while_paused(self) -> None:
        self.game = "demo"
        self.step()
        self.step()
        self.assertEqual(len(self.maintained), 2)
        self.game = ""
        self.step(RESUME_AFTER_SECONDS)
        self.assertEqual(len(self.maintained), 2)

    def test_switching_the_option_off_resumes_at_once(self) -> None:
        self.game = "demo"
        self.step()
        self.on = False
        self.step(0)
        self.assertEqual(self.calls, ["pause", "resume"])

    def test_a_manual_start_is_not_undone_during_the_same_game(self) -> None:
        self.game = "demo"
        self.step()
        self.pause.user_override()
        self.step()
        self.game = ""
        self.step(RESUME_AFTER_SECONDS)
        self.assertEqual(self.calls, ["pause"])
        self.game = "demo"
        self.step()
        self.assertEqual(self.calls, ["pause", "pause"])


if __name__ == "__main__":
    unittest.main()
