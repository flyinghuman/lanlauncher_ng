"""A computer player for Rowstorm (LLNG-403).

People simulate their own field in their window (``rowstorm.js``); a bot has
no window, so the machine that runs the round keeps its field here. The rules
follow the window's: twelve columns, 22 rows, the same pieces, row clears,
special blocks and their effects. A bot does not steer a falling piece: once
per step it puts the next piece where a simple rating likes it best.
"""

from __future__ import annotations

import random

WIDTH = 12
HEIGHT = 22
SIZE = WIDTH * HEIGHT
EMPTY = "0"
INVENTORY_MAX = 18
SWITCH_CLEAR_ROWS = 6
LINE_SCORES = (0, 100, 300, 500, 800)
ATTACK_ROWS = (0, 0, 1, 2, 4)
SPECIAL_CODES = "abcglnopqrsz"
HELPFUL = "cgln"
# Used on an opponent; a bot never starts a field switch.
HARMFUL = "abopqrz"
PIECES = {
    "I": (4, "1", ((0, 1), (1, 1), (2, 1), (3, 1))),
    "O": (2, "2", ((0, 0), (1, 0), (0, 1), (1, 1))),
    "T": (3, "3", ((1, 0), (0, 1), (1, 1), (2, 1))),
    "S": (3, "4", ((1, 0), (2, 0), (0, 1), (1, 1))),
    "Z": (3, "5", ((0, 0), (1, 0), (1, 1), (2, 1))),
    "J": (3, "1", ((0, 0), (0, 1), (1, 1), (2, 1))),
    "L": (3, "2", ((2, 0), (0, 1), (1, 1), (2, 1))),
}
# How often a bot takes a worse place than the best one; keeps it beatable.
SLIP_CHANCE = 0.07


def _shape(kind: str, rotation: int) -> tuple[tuple[int, int], ...]:
    box, _colour, cells = PIECES[kind]
    for _turn in range(rotation):
        cells = tuple((box - 1 - y, x) for x, y in cells)
    return cells


def _flush(cells) -> tuple[tuple[int, int], ...]:
    left, top = min(x for x, _y in cells), min(y for _x, y in cells)
    return tuple(sorted((x - left, y - top) for x, y in cells))


# Every distinct way a piece can lie, pushed into the corner of its box.
SHAPES = {kind: tuple(dict.fromkeys(_flush(_shape(kind, turn)) for turn in range(4))) for kind in PIECES}


def decode(text: object) -> list[str]:
    cells = str(text or "")
    return [cells[i] if i < len(cells) and (cells[i] in "012345" or cells[i] in SPECIAL_CODES) else EMPTY
            for i in range(SIZE)]


class BotField:
    """One bot's field, inventory and score."""

    def __init__(self, rng: random.Random | None = None) -> None:
        self.rng = rng or random.Random()
        self.grid = [EMPTY] * SIZE
        self.inv: list[str] = []
        self.bag: list[str] = []
        self.score = 0
        self.lines = 0
        self.pieces = 0
        self.zebra = 0
        self.over = False

    # -- reading ------------------------------------------------------------
    def encode(self) -> str:
        return "".join(self.grid)

    @property
    def level(self) -> int:
        return 1 + self.lines // 10

    def height(self) -> int:
        for y in range(HEIGHT):
            if any(cell != EMPTY for cell in self.grid[y * WIDTH:(y + 1) * WIDTH]):
                return HEIGHT - y
        return 0

    # -- placing a piece ----------------------------------------------------
    def _fits(self, grid: list[str], cells, x: int, y: int) -> bool:
        for dx, dy in cells:
            cx, cy = x + dx, y + dy
            if cx < 0 or cx >= WIDTH or cy >= HEIGHT:
                return False
            if cy >= 0 and grid[cy * WIDTH + cx] != EMPTY:
                return False
        return True

    @staticmethod
    def _rate(grid: list[str], cleared: int) -> float:
        heights = []
        holes = 0
        for x in range(WIDTH):
            top = HEIGHT
            for y in range(HEIGHT):
                if grid[y * WIDTH + x] != EMPTY:
                    top = y
                    break
            heights.append(HEIGHT - top)
            holes += sum(1 for y in range(top + 1, HEIGHT) if grid[y * WIDTH + x] == EMPTY)
        bumps = sum(abs(heights[x] - heights[x + 1]) for x in range(WIDTH - 1))
        return -0.51 * sum(heights) + 0.76 * cleared - 0.36 * holes - 0.18 * bumps

    def _options(self, kind: str) -> list[tuple[float, list[str]]]:
        """Every place the piece can be dropped into from above, best first."""
        colour = PIECES[kind][1]
        found = []
        for cells in SHAPES[kind]:
            for x in range(WIDTH):
                if not self._fits(self.grid, cells, x, -4):
                    continue
                y = -4
                while self._fits(self.grid, cells, x, y + 1):
                    y += 1
                if any(y + dy < 0 for _dx, dy in cells):
                    continue
                grid = list(self.grid)
                for dx, dy in cells:
                    grid[(y + dy) * WIDTH + x + dx] = colour
                full = sum(1 for row in range(HEIGHT) if EMPTY not in grid[row * WIDTH:(row + 1) * WIDTH])
                found.append((self._rate(grid, full), grid))
        found.sort(key=lambda item: item[0], reverse=True)
        return found

    def _draw(self) -> str:
        if not self.bag:
            self.bag = list(PIECES)
            self.rng.shuffle(self.bag)
        self.pieces += 1
        return self.bag.pop()

    def step(self) -> int:
        """Place the next piece; returns the rows this sends to the opponents."""
        if self.over:
            return 0
        kind = self._draw()
        box, _colour, cells = PIECES[kind]
        # As in the window: a piece that cannot appear at the top ends the game.
        if not self._fits(self.grid, cells, (WIDTH - box) // 2, -min(y for _x, y in cells)):
            self.over = True
            return 0
        options = self._options(kind)
        if not options:
            self.over = True
            return 0
        pick = 0
        if len(options) > 1 and self.rng.random() < SLIP_CHANCE:
            pick = self.rng.randrange(1, min(6, len(options)))
        self.grid = options[pick][1]
        count, found = self._clear_rows()
        if count:
            self.score += LINE_SCORES[min(count, 4)] * self.level
            self.lines += count
            self.inv = (self.inv + found)[:INVENTORY_MAX]
            self._sprinkle(count)
        self.score += 10
        return ATTACK_ROWS[min(count, 4)]

    # -- rows and special blocks ----------------------------------------------
    def _clear_rows(self) -> tuple[int, list[str]]:
        kept: list[list[str]] = []
        found: list[str] = []
        count = 0
        for y in range(HEIGHT - 1, -1, -1):
            row = self.grid[y * WIDTH:(y + 1) * WIDTH]
            if EMPTY not in row:
                count += 1
                found += [cell for cell in row if cell in SPECIAL_CODES]
            else:
                kept.insert(0, row)
        while len(kept) < HEIGHT:
            kept.insert(0, [EMPTY] * WIDTH)
        self.grid = [cell for row in kept for cell in row]
        return count, found

    def _sprinkle(self, count: int) -> None:
        for _n in range(count):
            plain = [i for i, cell in enumerate(self.grid) if cell != EMPTY and cell not in SPECIAL_CODES]
            if not plain:
                return
            self.grid[self.rng.choice(plain)] = self.rng.choice(SPECIAL_CODES)

    def _colour(self) -> str:
        return str(self.rng.randint(1, 5))

    def add_garbage(self, count: int) -> None:
        for _n in range(count):
            if self.over:
                return
            if any(cell != EMPTY for cell in self.grid[:WIDTH]):
                self.over = True
            hole = self.rng.randrange(WIDTH)
            self.grid = self.grid[WIDTH:] + [EMPTY if x == hole else self._colour() for x in range(WIDTH)]

    def switch(self, text: object) -> str:
        """Take over another field; returns the old one."""
        old = self.encode()
        self.grid = decode(text)
        self.grid[:SWITCH_CLEAR_ROWS * WIDTH] = [EMPTY] * (SWITCH_CLEAR_ROWS * WIDTH)
        return old

    def apply(self, code: str) -> None:
        """What a special block does to this field (the window's EFFECTS)."""
        if self.over:
            return
        grid = self.grid
        if code == "a":
            self.add_garbage(1)
        elif code == "b":
            self.grid = [self._colour() if cell in SPECIAL_CODES else cell for cell in grid]
        elif code == "c":
            self.grid = [EMPTY] * WIDTH + grid[:SIZE - WIDTH]
        elif code == "g":
            for x in range(WIDTH):
                stack = [grid[y * WIDTH + x] for y in range(HEIGHT) if grid[y * WIDTH + x] != EMPTY]
                column = [EMPTY] * (HEIGHT - len(stack)) + stack
                for y in range(HEIGHT):
                    grid[y * WIDTH + x] = column[y]
            count, _found = self._clear_rows()
            self.lines += count
            self.score += LINE_SCORES[min(count, 4)] * self.level
        elif code == "l":
            rows = []
            for y in range(HEIGHT):
                row = [cell for cell in grid[y * WIDTH:(y + 1) * WIDTH] if cell != EMPTY]
                rows += row + [EMPTY] * (WIDTH - len(row))
            self.grid = rows
        elif code == "n":
            self.grid = [EMPTY] * SIZE
        elif code == "o":
            self._explode()
        elif code == "q":
            rows = []
            for y in range(HEIGHT):
                row = grid[y * WIDTH:(y + 1) * WIDTH]
                by = self.rng.randrange(5) - 2
                rows += [row[(x - by) % WIDTH] for x in range(WIDTH)]
            self.grid = rows
        elif code == "r":
            for _n in range(10):
                filled = [i for i, cell in enumerate(grid) if cell != EMPTY]
                if not filled:
                    break
                grid[self.rng.choice(filled)] = EMPTY
        elif code == "z":
            parity = self.zebra
            self.zebra = 1 - parity
            self.grid = [EMPTY if (i % WIDTH) % 2 == parity else cell for i, cell in enumerate(grid)]

    def _explode(self) -> None:
        grid = self.grid
        hit: set[int] = set()
        for index, cell in enumerate(grid):
            if cell != "o":
                continue
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    x, y = index % WIDTH + dx, index // WIDTH + dy
                    if 0 <= x < WIDTH and 0 <= y < HEIGHT and grid[y * WIDTH + x] != EMPTY:
                        hit.add(y * WIDTH + x)
        debris = sum(1 for index in hit if grid[index] != "o")
        for index in hit:
            grid[index] = EMPTY
        for _n in range(debris):
            free = [i for i in range(SIZE // 2) if grid[i] == EMPTY]
            if not free:
                return
            grid[self.rng.choice(free)] = self._colour()

    # -- choosing a special block ---------------------------------------------
    def choose_special(self) -> tuple[str, bool] | None:
        """(code, on itself) for the special block to use now, or None."""
        tall = self.height() >= 10
        for code in self.inv:
            if code in HELPFUL and tall:
                self.inv.remove(code)
                return code, True
        for code in self.inv:
            if code in HARMFUL:
                self.inv.remove(code)
                return code, False
        # What it cannot use (or does not need yet) must not fill the inventory.
        if len(self.inv) > INVENTORY_MAX // 2:
            self.inv.pop(0)
        return None
