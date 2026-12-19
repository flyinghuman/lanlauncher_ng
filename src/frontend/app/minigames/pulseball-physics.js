// Pulseball (LLNG-386): the physics of party/pulseball.py, operation for
// operation, so the window can predict its own dome and extrapolate the ball
// between the server's snapshots with the same numbers the server computes.
// Keep both files in step; tests/core/test_pulseball_ui.py compares them.
(() => {
  const C = {
    WIDTH: 800, NET_X: 400, NET_HALF: 6, NET_HEIGHT: 150, BLOB_R: 38, BALL_R: 17,
    BLOB_SPEED: 360, JUMP_SPEED: 780, BLOB_GRAVITY: 2000, BALL_GRAVITY: 1000, HIT_SPEED: 680,
    MAX_BALL_SPEED: 900, WALL_BOUNCE: 0.9, NET_BOUNCE: 0.7, NET_TOP_TILT: 0.25, SUBSTEP: 1 / 120, MAX_TOUCHES: 3,
  };

  function blobRange(team) {
    return team === 0 ? [C.BLOB_R, C.NET_X - C.NET_HALF - C.BLOB_R] : [C.NET_X + C.NET_HALF + C.BLOB_R, C.WIDTH - C.BLOB_R];
  }

  function stepBlob(blob, left, right, jump, team, dt) {
    blob.vx = ((right ? 1 : 0) - (left ? 1 : 0)) * C.BLOB_SPEED;
    if (jump && blob.y <= C.BLOB_R) blob.vy = C.JUMP_SPEED;
    blob.vy = blob.vy - C.BLOB_GRAVITY * dt;
    blob.y = blob.y + blob.vy * dt;
    if (blob.y < C.BLOB_R) {
      blob.y = C.BLOB_R;
      blob.vy = 0;
    }
    const [low, high] = blobRange(team);
    blob.x = Math.min(high, Math.max(low, blob.x + blob.vx * dt));
  }

  function stepBall(ball, dt) {
    if (ball.frozen) return;
    ball.vy = ball.vy - C.BALL_GRAVITY * dt;
    ball.x = ball.x + ball.vx * dt;
    ball.y = ball.y + ball.vy * dt;
    if (ball.x < C.BALL_R) {
      ball.x = C.BALL_R;
      ball.vx = Math.abs(ball.vx) * C.WALL_BOUNCE;
    } else if (ball.x > C.WIDTH - C.BALL_R) {
      ball.x = C.WIDTH - C.BALL_R;
      ball.vx = -Math.abs(ball.vx) * C.WALL_BOUNCE;
    }
    const cy = Math.min(C.NET_HEIGHT, Math.max(0, ball.y));
    const dx = ball.x - C.NET_X;
    const dy = ball.y - cy;
    const reach = C.BALL_R + C.NET_HALF;
    const distanceSq = dx * dx + dy * dy;
    if (distanceSq < reach * reach) {
      const distance = Math.sqrt(distanceSq);
      let nx, ny;
      if (distance === 0) {
        nx = ball.vx > 0 ? -1 : 1;
        ny = 0;
      } else {
        nx = dx / distance;
        ny = dy / distance;
      }
      ball.x = C.NET_X + nx * reach;
      ball.y = cy + ny * reach;
      if (ny > 0 && Math.abs(nx) < C.NET_TOP_TILT) {
        nx = dx >= 0 ? C.NET_TOP_TILT : -C.NET_TOP_TILT;
        ny = Math.sqrt(1 - nx * nx);
      }
      const normalSpeed = ball.vx * nx + ball.vy * ny;
      if (normalSpeed < 0) {
        ball.vx = ball.vx - (1 + C.NET_BOUNCE) * normalSpeed * nx;
        ball.vy = ball.vy - (1 + C.NET_BOUNCE) * normalSpeed * ny;
      }
    }
  }

  function collide(ball, blob) {
    const dx = ball.x - blob.x;
    const dy = ball.y - blob.y;
    const reach = C.BLOB_R + C.BALL_R;
    const distanceSq = dx * dx + dy * dy;
    if (distanceSq >= reach * reach) return false;
    const distance = Math.sqrt(distanceSq);
    const nx = distance > 0 ? dx / distance : 0;
    const ny = distance > 0 ? dy / distance : 1;
    ball.x = blob.x + nx * reach;
    ball.y = blob.y + ny * reach;
    if ((ball.vx - blob.vx) * nx + (ball.vy - blob.vy) * ny >= 0 && !ball.frozen) return false;
    ball.vx = nx * C.HIT_SPEED + blob.vx * 0.35;
    ball.vy = ny * C.HIT_SPEED + Math.max(0, blob.vy) * 0.3;
    const speedSq = ball.vx * ball.vx + ball.vy * ball.vy;
    if (speedSq > C.MAX_BALL_SPEED * C.MAX_BALL_SPEED) {
      const scale = C.MAX_BALL_SPEED / Math.sqrt(speedSq);
      ball.vx = ball.vx * scale;
      ball.vy = ball.vy * scale;
    }
    ball.frozen = false;
    return true;
  }

  // Advance a copy of the ball by `seconds` in server substeps (walls and net only).
  // The part of a step that is left over: without it things move in jerks of one step.
  function between(state, seconds, steps, floor) {
    const rest = Math.max(-C.SUBSTEP, Math.min(C.SUBSTEP, seconds - steps * C.SUBSTEP));
    if (seconds <= 0 || steps >= 60) return state;
    state.x += state.vx * rest;
    state.y = Math.max(floor, state.y + state.vy * rest);
    return state;
  }

  function extrapolateBall(ball, seconds) {
    const next = { ...ball };
    const steps = Math.min(60, Math.max(0, Math.round(seconds / C.SUBSTEP)));
    for (let index = 0; index < steps; index += 1) {
      stepBall(next, C.SUBSTEP);
      if (next.y <= C.BALL_R) {
        next.y = C.BALL_R;
        return next;
      }
    }
    return between(next, seconds, steps, C.BALL_R);
  }

  // Another player's dome: keep its direction, let a jump play out.
  function extrapolateBlob(blob, team, seconds) {
    const next = { ...blob };
    const steps = Math.min(60, Math.max(0, Math.round(seconds / C.SUBSTEP)));
    for (let index = 0; index < steps; index += 1) stepBlob(next, next.vx < 0, next.vx > 0, false, team, C.SUBSTEP);
    return between(next, seconds, steps, C.BLOB_R);
  }

  const api = { C, blobRange, stepBlob, stepBall, collide, extrapolateBall, extrapolateBlob };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.PulseballPhysics = api;
})();
