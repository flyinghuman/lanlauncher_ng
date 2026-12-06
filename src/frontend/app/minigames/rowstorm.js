// Rowstorm (LLNG-379): falling four-block pieces, full rows disappear, and
// special blocks let players help themselves or disturb each other.
// Pure game rules without any DOM access, so they can be tested on their own.
(() => {
  const WIDTH = 12;
  const HEIGHT = 22;
  const SIZE = WIDTH * HEIGHT;
  const EMPTY = "0";
  const INVENTORY_MAX = 18;
  const LOCK_DELAY = 500;
  const LOCK_RESETS = 15;
  // After a field switch the top rows are cleared so nobody is out at once.
  const SWITCH_CLEAR_ROWS = 6;
  const LINE_SCORES = [0, 100, 300, 500, 800];
  // Rows sent to every opponent for clearing that many rows at once.
  const ATTACK_ROWS = [0, 0, 1, 2, 4];
  const KICKS = [[0, 0], [-1, 0], [1, 0], [0, -1], [-2, 0], [2, 0]];
  const PIECES = {
    I: { box: 4, colour: "1", cells: [[0, 1], [1, 1], [2, 1], [3, 1]] },
    O: { box: 2, colour: "2", cells: [[0, 0], [1, 0], [0, 1], [1, 1]] },
    T: { box: 3, colour: "3", cells: [[1, 0], [0, 1], [1, 1], [2, 1]] },
    S: { box: 3, colour: "4", cells: [[1, 0], [2, 0], [0, 1], [1, 1]] },
    Z: { box: 3, colour: "5", cells: [[0, 0], [1, 0], [1, 1], [2, 1]] },
    J: { box: 3, colour: "1", cells: [[0, 0], [0, 1], [1, 1], [2, 1]] },
    L: { box: 3, colour: "2", cells: [[2, 0], [0, 1], [1, 1], [2, 1]] },
  };
  // code -> whether one would normally use it on oneself
  const SPECIALS = {
    a: { helpful: false }, b: { helpful: false }, c: { helpful: true }, g: { helpful: true },
    l: { helpful: true }, n: { helpful: true }, o: { helpful: false }, p: { helpful: false },
    q: { helpful: false }, r: { helpful: false }, s: { helpful: false }, z: { helpful: false },
  };
  const CODES = Object.keys(SPECIALS);

  // Small seeded generator (mulberry32).
  function random(game, stream) {
    game.seeds[stream] = (game.seeds[stream] + 0x6d2b79f5) | 0;
    const seed = game.seeds[stream];
    let value = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    value = (value + Math.imul(value ^ (value >>> 7), 61 | value)) ^ value;
    return ((value ^ (value >>> 14)) >>> 0) / 4294967296;
  }

  const below = (game, stream, limit) => Math.floor(random(game, stream) * limit);
  const colour = (game, stream) => String(1 + below(game, stream, 5));

  // All players of a round draw from the same shuffled bags of seven.
  function draw(game) {
    if (!game.bag.length) {
      game.bag = Object.keys(PIECES);
      for (let i = game.bag.length - 1; i > 0; i -= 1) {
        const j = below(game, "bag", i + 1);
        [game.bag[i], game.bag[j]] = [game.bag[j], game.bag[i]];
      }
    }
    game.drawn += 1;
    return game.bag.pop();
  }

  function createGame(seed) {
    const game = {
      grid: new Array(SIZE).fill(EMPTY),
      // Separate streams: what happens to one field never changes the piece order.
      seeds: { bag: seed | 0, garbage: (seed ^ 0x5bd1e995) | 0, fx: (seed ^ 0x2545f491) | 0 },
      bag: [], drawn: 0, next: [], hold: "", held: false, piece: null, inv: [],
      score: 0, lines: 0, over: false, zebra: 0, frozen: false, outbox: [],
      fallTimer: 0, lockTimer: 0, lockResets: 0,
    };
    game.next = [draw(game), draw(game)];
    spawn(game);
    return game;
  }

  function shape(type, rotation) {
    const { box, cells } = PIECES[type];
    let result = cells;
    for (let turn = 0; turn < rotation; turn += 1) result = result.map(([x, y]) => [box - 1 - y, x]);
    return result;
  }

  const pieceCells = (piece) => shape(piece.type, piece.r).map(([x, y]) => [piece.x + x, piece.y + y]);

  // Rows above the field are free.
  function fits(game, piece) {
    return pieceCells(piece).every(([x, y]) => x >= 0 && x < WIDTH && y < HEIGHT && (y < 0 || game.grid[y * WIDTH + x] === EMPTY));
  }

  function newPiece(type) {
    const top = Math.min(...PIECES[type].cells.map(([, y]) => y));
    return { type, r: 0, x: Math.floor((WIDTH - PIECES[type].box) / 2), y: -top };
  }

  function place(game, type) {
    const piece = newPiece(type);
    game.fallTimer = 0;
    game.lockTimer = 0;
    game.lockResets = 0;
    if (!fits(game, piece)) {
      game.over = true;
      game.piece = null;
      return;
    }
    game.piece = piece;
  }

  function spawn(game) {
    const type = game.next.shift();
    game.next.push(draw(game));
    game.held = false;
    place(game, type);
  }

  const grounded = (game) => Boolean(game.piece) && !fits(game, { ...game.piece, y: game.piece.y + 1 });

  function shift(game, candidate) {
    if (game.over || !game.piece || !fits(game, candidate)) return false;
    const wasGrounded = grounded(game);
    game.piece = candidate;
    // Moving a resting piece buys time, but not for ever.
    if (wasGrounded && game.lockResets < LOCK_RESETS) {
      game.lockResets += 1;
      game.lockTimer = 0;
    }
    return true;
  }

  const move = (game, dx) => Boolean(game.piece) && shift(game, { ...game.piece, x: game.piece.x + dx });

  // direction 1 turns clockwise, -1 the other way.
  function rotate(game, direction) {
    if (!game.piece) return false;
    const r = (game.piece.r + (direction > 0 ? 1 : 3)) % 4;
    return KICKS.some(([dx, dy]) => shift(game, { ...game.piece, r, x: game.piece.x + dx, y: game.piece.y + dy }));
  }

  function softDrop(game) {
    if (game.over || !game.piece || grounded(game)) return false;
    game.piece = { ...game.piece, y: game.piece.y + 1 };
    game.fallTimer = 0;
    return true;
  }

  function ghostY(game) {
    if (!game.piece) return 0;
    let y = game.piece.y;
    while (fits(game, { ...game.piece, y: y + 1 })) y += 1;
    return y;
  }

  function hardDrop(game) {
    if (game.over || !game.piece || game.frozen) return false;
    const y = ghostY(game);
    game.score += y - game.piece.y;
    game.piece = { ...game.piece, y };
    lock(game);
    return true;
  }

  function hold(game) {
    if (game.over || !game.piece || game.held) return false;
    const stored = game.hold;
    game.hold = game.piece.type;
    if (stored) place(game, stored);
    else spawn(game);
    game.held = true;
    return true;
  }

  const level = (game) => 1 + Math.floor(game.lines / 10);
  const fallInterval = (game) => Math.max(80, Math.round(1000 * 0.85 ** (level(game) - 1)));

  // Advance the clock: gravity, and locking once a piece has rested long enough.
  function tick(game, ms) {
    if (game.over || !game.piece) return;
    if (grounded(game)) {
      game.fallTimer = 0;
      game.lockTimer += ms;
      if (game.lockTimer >= LOCK_DELAY && !game.frozen) lock(game);
      return;
    }
    game.fallTimer += ms;
    while (game.fallTimer >= fallInterval(game) && !grounded(game)) {
      game.fallTimer -= fallInterval(game);
      game.piece = { ...game.piece, y: game.piece.y + 1 };
    }
  }

  const rowCells = (grid, y) => grid.slice(y * WIDTH, (y + 1) * WIDTH);
  const emptyRow = () => new Array(WIDTH).fill(EMPTY);

  // Remove full rows; returns their number and the special blocks they held,
  // bottom row first.
  function clearRows(game) {
    const kept = [];
    const found = [];
    let count = 0;
    for (let y = HEIGHT - 1; y >= 0; y -= 1) {
      const row = rowCells(game.grid, y);
      if (row.every((cell) => cell !== EMPTY)) {
        count += 1;
        found.push(...row.filter((cell) => cell in SPECIALS));
      } else kept.unshift(row);
    }
    while (kept.length < HEIGHT) kept.unshift(emptyRow());
    game.grid = kept.flat();
    return { count, found };
  }

  // Every cleared row turns one ordinary block of the own field into a special one.
  function sprinkle(game, count) {
    for (let n = 0; n < count; n += 1) {
      const plain = [];
      game.grid.forEach((cell, index) => { if (cell !== EMPTY && !(cell in SPECIALS)) plain.push(index); });
      if (!plain.length) return;
      game.grid[plain[below(game, "fx", plain.length)]] = CODES[below(game, "fx", CODES.length)];
    }
  }

  function lock(game) {
    let outside = false;
    for (const [x, y] of pieceCells(game.piece)) {
      if (y < 0) outside = true;
      else game.grid[y * WIDTH + x] = PIECES[game.piece.type].colour;
    }
    game.piece = null;
    const { count, found } = clearRows(game);
    if (count) {
      game.score += LINE_SCORES[Math.min(count, 4)] * level(game);
      game.lines += count;
      game.inv = [...game.inv, ...found].slice(0, INVENTORY_MAX);
      sprinkle(game, count);
      if (ATTACK_ROWS[Math.min(count, 4)]) game.outbox.push({ type: "lines", count: ATTACK_ROWS[Math.min(count, 4)] });
    } else if (outside) {
      game.over = true;
      return;
    }
    spawn(game);
  }

  // After the field changed under the falling piece: lift it until it fits.
  function settlePiece(game) {
    while (!game.over && game.piece && !fits(game, game.piece)) {
      if (game.piece.y < -3) {
        game.over = true;
        game.piece = null;
      } else game.piece = { ...game.piece, y: game.piece.y - 1 };
    }
  }

  // Rows from below, each full except for one hole.
  function addGarbage(game, count) {
    for (let n = 0; n < count && !game.over; n += 1) {
      if (rowCells(game.grid, 0).some((cell) => cell !== EMPTY)) game.over = true;
      const hole = below(game, "garbage", WIDTH);
      const row = Array.from({ length: WIDTH }, (_, x) => (x === hole ? EMPTY : colour(game, "garbage")));
      game.grid = [...game.grid.slice(WIDTH), ...row];
    }
    settlePiece(game);
  }

  const occupied = (grid) => grid.map((cell, i) => (cell === EMPTY ? -1 : i)).filter((i) => i >= 0);

  function columnGravity(game) {
    for (let x = 0; x < WIDTH; x += 1) {
      const stack = [];
      for (let y = 0; y < HEIGHT; y += 1) if (game.grid[y * WIDTH + x] !== EMPTY) stack.push(game.grid[y * WIDTH + x]);
      for (let y = 0; y < HEIGHT; y += 1) game.grid[y * WIDTH + x] = y < HEIGHT - stack.length ? EMPTY : stack[y - (HEIGHT - stack.length)];
    }
  }

  // 3x3 around every bomb is blown away; the blocks come down somewhere higher.
  function explodeBombs(game) {
    const bombs = occupied(game.grid).filter((i) => game.grid[i] === "o");
    const hit = new Set();
    for (const index of bombs) {
      for (let dy = -1; dy <= 1; dy += 1) {
        for (let dx = -1; dx <= 1; dx += 1) {
          const x = (index % WIDTH) + dx;
          const y = Math.floor(index / WIDTH) + dy;
          if (x >= 0 && x < WIDTH && y >= 0 && y < HEIGHT && game.grid[y * WIDTH + x] !== EMPTY) hit.add(y * WIDTH + x);
        }
      }
    }
    const debris = [...hit].filter((i) => game.grid[i] !== "o").length;
    for (const index of hit) game.grid[index] = EMPTY;
    for (let n = 0; n < debris; n += 1) {
      const free = [];
      for (let i = 0; i < SIZE / 2; i += 1) if (game.grid[i] === EMPTY) free.push(i);
      if (!free.length) return;
      game.grid[free[below(game, "fx", free.length)]] = colour(game, "fx");
    }
  }

  const EFFECTS = {
    a: (game) => addGarbage(game, 1),
    b: (game) => { game.grid = game.grid.map((cell) => (cell in SPECIALS ? colour(game, "fx") : cell)); },
    c: (game) => { game.grid = [...emptyRow(), ...game.grid.slice(0, SIZE - WIDTH)]; },
    g: (game) => {
      columnGravity(game);
      const { count } = clearRows(game);
      game.lines += count;
      game.score += LINE_SCORES[Math.min(count, 4)] * level(game);
    },
    l: (game) => {
      game.grid = Array.from({ length: HEIGHT }, (_, y) => {
        const row = rowCells(game.grid, y).filter((cell) => cell !== EMPTY);
        return [...row, ...emptyRow().slice(row.length)];
      }).flat();
    },
    n: (game) => { game.grid.fill(EMPTY); },
    o: explodeBombs,
    p: (game) => {
      if (!game.piece) return;
      const others = Object.keys(PIECES).filter((type) => type !== game.piece.type);
      const type = others[below(game, "fx", others.length)];
      const x = Math.max(0, Math.min(game.piece.x, WIDTH - PIECES[type].box));
      game.piece = { type, r: 0, x, y: game.piece.y };
    },
    q: (game) => {
      game.grid = Array.from({ length: HEIGHT }, (_, y) => {
        const row = rowCells(game.grid, y);
        const by = below(game, "fx", 5) - 2;
        return row.map((_, x) => row[(x - by + WIDTH) % WIDTH]);
      }).flat();
    },
    r: (game) => {
      for (let n = 0; n < 10; n += 1) {
        const filled = occupied(game.grid);
        if (!filled.length) return;
        game.grid[filled[below(game, "fx", filled.length)]] = EMPTY;
      }
    },
    // Switching needs both players, see switchGrid().
    s: () => {},
    z: (game) => {
      const parity = game.zebra;
      game.zebra = 1 - parity;
      game.grid = game.grid.map((cell, i) => ((i % WIDTH) % 2 === parity ? EMPTY : cell));
    },
  };

  function applySpecial(game, code) {
    if (game.over || !Object.hasOwn(EFFECTS, code)) return false;
    EFFECTS[code](game);
    settlePiece(game);
    return true;
  }

  // Take over another field; returns the old one in its compact form.
  function switchGrid(game, text) {
    const old = encode(game);
    game.grid = decode(text);
    game.grid.fill(EMPTY, 0, SWITCH_CLEAR_ROWS * WIDTH);
    settlePiece(game);
    return old;
  }

  const useSpecial = (game) => game.inv.shift() || "";
  const refundSpecial = (game, code) => { game.inv = [code, ...game.inv].slice(0, INVENTORY_MAX); };

  const encode = (game) => game.grid.join("");
  const decode = (text) => Array.from({ length: SIZE }, (_, i) => {
    const cell = String(text)[i];
    return cell && ((cell >= "0" && cell <= "5") || Object.hasOwn(SPECIALS, cell)) ? cell : EMPTY;
  });
  const encodePiece = (game) => (game.piece ? `${game.piece.type},${game.piece.r},${game.piece.x},${game.piece.y}` : "");
  function decodePiece(text) {
    const [type, r, x, y] = String(text || "").split(",");
    if (!Object.hasOwn(PIECES, type || "")) return null;
    return { type, r: Number(r) % 4, x: Number(x), y: Number(y) };
  }

  // Continue after the window was reloaded: same piece order, saved field.
  function restore(seed, saved) {
    const game = createGame(seed);
    while (game.drawn < saved.pieces) spawn(Object.assign(game, { grid: new Array(SIZE).fill(EMPTY) }));
    game.grid = decode(saved.field);
    game.inv = [...String(saved.inv || "")].filter((code) => Object.hasOwn(SPECIALS, code));
    game.hold = Object.hasOwn(PIECES, saved.hold || "") ? saved.hold : "";
    game.score = saved.score || 0;
    game.lines = saved.lines || 0;
    settlePiece(game);
    return game;
  }

  const piecesPerMinute = (pieces, ms) => (ms > 0 ? Math.round((pieces * 60000) / ms * 10) / 10 : 0);
  const averageLevel = (levels) => (levels.length ? Math.round((levels.reduce((a, b) => a + b, 0) / levels.length) * 10) / 10 : 0);

  const api = {
    WIDTH, HEIGHT, EMPTY, INVENTORY_MAX, SWITCH_CLEAR_ROWS, PIECES, SPECIALS,
    createGame, restore, pieceCells, move, rotate, softDrop, hardDrop, hold, tick, ghostY, level, fallInterval,
    addGarbage, applySpecial, switchGrid, useSpecial, refundSpecial, encode, decode, encodePiece, decodePiece,
    piecesPerMinute, averageLevel,
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.Rowstorm = api;
})();
