"""The field a Rowstorm bot plays on (LLNG-403)."""

from __future__ import annotations

import random
import unittest

from src.core.party import rowstorm_bot as B
from src.core.party.rowstorm import FIELD_PATTERN


def _field(seed: int = 1) -> B.BotField:
    return B.BotField(random.Random(seed))


class BotFieldTests(unittest.TestCase):
    def test_pieces_match_the_window_rules(self) -> None:
        self.assertEqual((B.WIDTH, B.HEIGHT), (12, 22))
        self.assertEqual({kind: len(shapes) for kind, shapes in B.SHAPES.items()},
                         {"I": 2, "O": 1, "T": 4, "S": 2, "Z": 2, "J": 4, "L": 4})
        self.assertTrue(all(len(cells) == 4 for shapes in B.SHAPES.values() for cells in shapes))

    def test_a_bot_clears_rows_and_survives_a_long_time(self) -> None:
        # Without its occasional slips; with them it lasts some hundred pieces.
        original = B.SLIP_CHANCE
        B.SLIP_CHANCE = 0.0
        self.addCleanup(setattr, B, "SLIP_CHANCE", original)
        field = _field()
        sent = sum(field.step() for _ in range(400))
        self.assertFalse(field.over)
        self.assertGreater(field.lines, 60)
        self.assertGreater(sent, 0, "clearing several rows at once sends rows")
        self.assertLess(field.height(), 16)
        self.assertEqual(field.pieces, 400)
        self.assertTrue(FIELD_PATTERN.fullmatch(field.encode()))
        self.assertLessEqual(len(field.inv), B.INVENTORY_MAX)

    def test_a_cleared_row_gives_its_specials_and_sprinkles_a_new_one(self) -> None:
        field = _field()
        field.grid[-12:] = list("1a1111111110")  # the last column stays open for an upright I
        for row in (2, 3, 4):
            field.grid[-12 * row:-12 * (row - 1)] = list("111111111110")
        field.grid[-60:-48] = list("220000000000")
        field.bag = ["I"]
        original = B.SLIP_CHANCE
        B.SLIP_CHANCE = 0.0
        self.addCleanup(setattr, B, "SLIP_CHANCE", original)
        self.assertEqual(field.step(), 4)
        self.assertEqual((field.lines, field.inv[:1]), (4, ["a"]))
        self.assertEqual(sum(cell != "0" for cell in field.grid), 2)
        self.assertEqual(sum(cell in B.SPECIAL_CODES for cell in field.grid), 2, "one per cleared row, two blocks are left")

    def test_garbage_fills_from_below_and_a_full_field_ends_the_game(self) -> None:
        field = _field()
        field.add_garbage(3)
        self.assertEqual(sum(cell != "0" for cell in field.grid), 33)
        self.assertEqual(field.height(), 3)
        field.add_garbage(19)
        self.assertFalse(field.over)
        field.add_garbage(1)
        self.assertTrue(field.over)
        self.assertEqual(field.step(), 0)

    def test_special_blocks_change_the_field(self) -> None:
        field = _field()
        field.add_garbage(4)
        field.apply("c")
        self.assertEqual(field.height(), 3)
        field.apply("z")
        self.assertTrue(all(field.grid[i] == "0" for i in range(B.SIZE) if i % 12 % 2 == 0))
        field.apply("l")
        self.assertTrue(all("0" not in row.rstrip("0") for row in
                            (field.encode()[y * 12:(y + 1) * 12] for y in range(22))))
        field.grid[-1] = "o"
        field.grid[-2] = "q"
        field.apply("b")
        self.assertFalse(any(cell in B.SPECIAL_CODES for cell in field.grid))
        field.grid[-13] = "o"
        blocks = sum(cell != "0" for cell in field.grid)
        field.apply("o")
        self.assertEqual(sum(cell != "0" for cell in field.grid), blocks - 1, "the bomb goes, its surroundings are scattered")
        field.apply("r")
        field.apply("q")
        field.apply("g")
        field.apply("n")
        self.assertEqual(field.encode(), "0" * 264)

    def test_a_switch_clears_the_top_rows(self) -> None:
        field = _field()
        field.grid[-1] = "2"
        old = field.switch("5" * 264)
        self.assertEqual(old, "0" * 263 + "2")
        self.assertEqual(field.encode(), "0" * 72 + "5" * 192)

    def test_helpful_blocks_wait_for_a_high_field_and_harmful_ones_go_out(self) -> None:
        field = _field()
        field.inv = ["n", "s", "a"]
        self.assertEqual(field.choose_special(), ("a", False))
        self.assertIsNone(field.choose_special())
        self.assertEqual(field.inv, ["n", "s"])
        field.add_garbage(11)
        self.assertEqual(field.choose_special(), ("n", True))
        field.inv = list("sssssssssss")
        self.assertIsNone(field.choose_special())
        self.assertEqual(len(field.inv), 10, "what a bot never uses is thrown away")


if __name__ == "__main__":
    unittest.main()
