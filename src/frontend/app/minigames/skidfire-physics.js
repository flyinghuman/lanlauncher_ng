// Skidfire (LLNG-389): the car physics of party/skidfire.py, operation for
// operation, so the window can predict its own car between the server's
// snapshots. Keep both files in step; tests/core/test_skidfire_ui.py compares them.
(() => {
  const C = {
    WORLD_W: 2400, WORLD_H: 1600, TRACK_WIDTH: 150, NEAREST_WINDOW: 10, CAR_R: 16, ACCEL: 420, BOOST_ACCEL: 1.6,
    BRAKE: 760, REVERSE_ACCEL: 300, REVERSE_MAX: 150, COAST: 160, MAX_SPEED: 440, OFF_MAX: 170, OFF_DRAG: 900,
    BOOST_FACTOR: 1.45, STEER_RATE: 2.9, STEER_FULL_SPEED: 160, SPIN_RATE: 9, SPIN_DRAG: 2.5, WALL_BOUNCE: 0.35,
    TICK: 1 / 60,
  };

  function wrapAngle(angle) {
    if (angle > Math.PI) angle -= 2 * Math.PI;
    else if (angle <= -Math.PI) angle += 2 * Math.PI;
    return angle;
  }

  function nearest(points, x, y, hint = -1) {
    const count = points.length;
    let best = 0, bestSq = Infinity;
    const visit = (index) => {
      const [ax, ay] = points[index];
      const [bx, by] = points[(index + 1) % count];
      const dx = bx - ax, dy = by - ay;
      const lengthSq = dx * dx + dy * dy;
      let t = lengthSq > 0 ? ((x - ax) * dx + (y - ay) * dy) / lengthSq : 0;
      t = Math.min(1, Math.max(0, t));
      const px = ax + dx * t - x, py = ay + dy * t - y;
      const distanceSq = px * px + py * py;
      if (distanceSq < bestSq) { best = index; bestSq = distanceSq; }
    };
    if (hint < 0) for (let index = 0; index < count; index += 1) visit(index);
    else for (let offset = -C.NEAREST_WINDOW; offset <= C.NEAREST_WINDOW; offset += 1) visit(((hint + offset) % count + count) % count);
    return [best, Math.sqrt(bestSq)];
  }

  function stepCar(car, throttle, brake, steer, offTrack, dt) {
    let limit = (offTrack ? C.OFF_MAX : C.MAX_SPEED) * (car.power ?? 1);
    const boosting = car.boost > 0;
    if (boosting) {
      limit = limit * C.BOOST_FACTOR;
      car.boost = car.boost - dt;
    }
    if (car.spin > 0) {
      car.spin = car.spin - dt;
      car.angle = car.angle + C.SPIN_RATE * dt;
      car.speed = car.speed - car.speed * C.SPIN_DRAG * dt;
    } else {
      let speed = car.speed;
      if (throttle && !brake) {
        speed = speed + (speed < 0 ? C.BRAKE : C.ACCEL * (boosting ? C.BOOST_ACCEL : 1)) * dt;
      } else if (brake) {
        speed = speed - (speed > 0 ? C.BRAKE : C.REVERSE_ACCEL) * dt;
        if (speed < -C.REVERSE_MAX) speed = -C.REVERSE_MAX;
      } else if (speed > 0) {
        speed = Math.max(0, speed - C.COAST * dt);
      } else {
        speed = Math.min(0, speed + C.COAST * dt);
      }
      if (speed > limit) speed = Math.max(limit, speed - C.OFF_DRAG * dt);
      const grip = Math.min(1, Math.abs(speed) / C.STEER_FULL_SPEED);
      const direction = speed >= 0 ? 1 : -1;
      car.angle = car.angle + steer * C.STEER_RATE * grip * direction * dt;
      car.speed = speed;
    }
    car.angle = wrapAngle(car.angle);
    car.x = car.x + Math.cos(car.angle) * car.speed * dt;
    car.y = car.y + Math.sin(car.angle) * car.speed * dt;
    if (car.x < C.CAR_R || car.x > C.WORLD_W - C.CAR_R || car.y < C.CAR_R || car.y > C.WORLD_H - C.CAR_R) {
      car.x = Math.min(C.WORLD_W - C.CAR_R, Math.max(C.CAR_R, car.x));
      car.y = Math.min(C.WORLD_H - C.CAR_R, Math.max(C.CAR_R, car.y));
      car.speed = -car.speed * C.WALL_BOUNCE;
    }
  }

  // One server tick for the own car: surface from the track, then the physics.
  function tickCar(car, input, points, dt = C.TICK) {
    let [seg, distance] = nearest(points, car.x, car.y, car.seg ?? -1);
    if (distance > C.TRACK_WIDTH * 1.5) [seg, distance] = nearest(points, car.x, car.y);
    const steer = (input.right ? 1 : 0) - (input.left ? 1 : 0);
    stepCar(car, input.throttle, input.brake, steer, distance > C.TRACK_WIDTH / 2, dt);
    car.seg = nearest(points, car.x, car.y, seg)[0];
  }

  const api = { C, wrapAngle, nearest, stepCar, tickCar };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else window.SkidfirePhysics = api;
})();
