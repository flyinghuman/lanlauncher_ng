// HUD effects (LLNG-380): one Canvas2D render loop for the background, the overlay
// (snow, fireworks, bursts, cursor trail) and the jukebox spectrum. Plain Canvas2D
// is enough here; glow sprites are rendered once and only copied per frame, because
// shadowBlur on every frame would be the expensive part.
(function () {
  "use strict";
  const C = window.LLNGFxCore;
  if (!C) return;

  const TAU = Math.PI * 2;
  // Width of one snow pile column in CSS pixels.
  const SNOW_COLUMN = 5;
  const rand = (min, max) => min + Math.random() * (max - min);
  const rgba = (rgb, alpha) => `rgba(${rgb[0]},${rgb[1]},${rgb[2]},${alpha})`;

  function hexToRgb(hex) {
    const value = parseInt(hex.slice(1), 16);
    return [(value >> 16) & 255, (value >> 8) & 255, value & 255];
  }

  function glowSprite(rgb, size = 64) {
    const canvas = document.createElement("canvas");
    canvas.width = size;
    canvas.height = size;
    const ctx = canvas.getContext("2d");
    const gradient = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
    gradient.addColorStop(0, rgba(rgb, 1));
    gradient.addColorStop(0.25, rgba(rgb, 0.55));
    gradient.addColorStop(1, rgba(rgb, 0));
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, size, size);
    return canvas;
  }

  class Engine {
    constructor() {
      this.bg = document.getElementById("fx-bg");
      this.overlay = document.getElementById("fx-overlay");
      this.spectrumCanvas = document.getElementById("fx-spectrum");
      this.ok = Boolean(this.bg && this.overlay && this.spectrumCanvas && this.bg.getContext);
      if (!this.ok) return;
      this.bgCtx = this.bg.getContext("2d");
      this.ovCtx = this.overlay.getContext("2d");
      this.spCtx = this.spectrumCanvas.getContext("2d");
      this.plan = { mode: "off", fps: 0, scale: 0 };
      this.prefs = C.preferences({});
      this.flags = C.seasonalFlags(new Date());
      this.time = 0;
      this.last = 0;
      this.lastDraw = 0;
      this.raf = 0;
      this.mouse = { x: 0.5, y: 0.5 };
      this.trail = [];
      this.nodes = [];
      this.traffic = 0;
      this.bass = 0;
      this.spectrumSource = null;
      this.spectrumActive = false;
      this.spectrumLevels = [];
      this.spectrumPeaks = [];
      this.streams = [];
      this.particles = [];
      this.flakes = [];
      this.surfaces = new Map();
      this.surfaceCheck = 0;
      this.sparks = [];
      this.rockets = [];
      this.nextRocket = 0;
      this.bats = [];
      this.eggs = [];
      this.setAccent("cyan");
      window.addEventListener("resize", () => this.resize());
      if (window.ResizeObserver) {
        new ResizeObserver(() => {
          if (Math.abs((this.spectrumCanvas.clientWidth || 0) - (this.spectrumWidth || 0)) > 1) this.resize();
        }).observe(this.spectrumCanvas);
      }
      // A top bar that changes height moves the snow area: check the layout at once.
      const topbar = document.querySelector(".topbar");
      if (topbar && window.ResizeObserver) {
        new ResizeObserver(() => { this.surfaceCheck = 0; }).observe(topbar);
      }
      window.addEventListener("pointermove", (event) => this.onPointer(event), { passive: true });
      this.resize();
    }

    setAccent(name) {
      const accent = C.ACCENTS[name] || C.ACCENTS.cyan;
      this.rgb = accent.rgb;
      this.rgb2 = hexToRgb(accent.secondary);
      this.sprite = glowSprite(this.rgb);
      this.sprite2 = glowSprite(this.rgb2);
      this.whiteSprite = glowSprite([255, 255, 255], 32);
      this.gridTile = null;
      this.gradientCache = null;
    }

    setPreferences(prefs) {
      this.prefs = C.preferences(prefs);
      this.setAccent(this.prefs.accent);
      this.populate();
    }

    setPlan(plan) {
      // Pausing keeps the last frame on the canvases as it is; resizing would clear
      // them (and the snow piles), so only real mode or quality changes resize.
      const involvesPause = plan.mode === "paused" || this.plan.mode === "paused";
      const changed = plan.scale !== this.plan.scale || (plan.mode !== this.plan.mode && !involvesPause);
      this.plan = plan;
      if (changed) {
        this.resize();
        this.populate();
      }
      document.body.classList.toggle("fx-off", plan.mode === "off");
      if (plan.mode === "running") this.start();
      else {
        this.stop();
        if (plan.mode === "static") this.drawFrame(0, true);
        if (plan.mode === "off") this.clearAll();
      }
    }

    start() {
      if (this.raf) return;
      this.last = performance.now();
      const tick = (now) => {
        this.raf = window.requestAnimationFrame(tick);
        const interval = 1000 / Math.max(1, this.plan.fps);
        if (now - this.lastDraw < interval - 2) return;
        const dt = Math.min(0.1, (now - this.last) / 1000);
        this.last = now;
        this.lastDraw = now;
        this.time += dt;
        this.drawFrame(dt, false);
      };
      this.raf = window.requestAnimationFrame(tick);
    }

    stop() {
      if (this.raf) window.cancelAnimationFrame(this.raf);
      this.raf = 0;
    }

    clearAll() {
      for (const [canvas, ctx] of [[this.bg, this.bgCtx], [this.overlay, this.ovCtx], [this.spectrumCanvas, this.spCtx]]) {
        ctx.setTransform(1, 0, 0, 1, 0, 0);
        ctx.clearRect(0, 0, canvas.width, canvas.height);
      }
    }

    resize() {
      if (!this.ok) return;
      const dpr = Math.min(window.devicePixelRatio || 1, this.plan.scale >= 1 ? 1.5 : 1);
      this.dpr = dpr;
      this.width = window.innerWidth;
      this.height = window.innerHeight;
      for (const canvas of [this.bg, this.overlay]) {
        canvas.width = Math.round(this.width * dpr);
        canvas.height = Math.round(this.height * dpr);
      }
      // The spectrum spans the content area only (not the sidebar).
      this.spectrumWidth = this.spectrumCanvas.clientWidth || this.width;
      this.spectrumCanvas.width = Math.round(this.spectrumWidth * dpr);
      this.spectrumCanvas.height = Math.round(72 * dpr);
      this.gridTile = null;
      this.gradientCache = null;
      this.surfaces.clear();
      if (this.plan.mode === "static") this.drawFrame(0, true);
    }

    populate() {
      const scale = Math.max(0.35, this.plan.scale || 1);
      const w = this.width || window.innerWidth;
      const h = this.height || window.innerHeight;
      this.streams = Array.from({ length: Math.round((w / 70) * scale) }, () => this.newStream(true));
      this.particles = Array.from({ length: Math.round(42 * scale) }, () => ({
        x: rand(0, w), y: rand(0, h), r: rand(6, 26), vy: rand(-12, -3), vx: rand(-4, 4), a: rand(0.05, 0.22), alt: Math.random() < 0.35,
      }));
      this.flakes = Array.from({ length: Math.round(170 * scale) }, () => this.newFlake(true));
      this.eggs = [];
      this.bats = [];
    }

    newStream(anywhere) {
      return {
        x: Math.round(rand(0, this.width || 1000) / 14) * 14,
        y: anywhere ? rand(-400, this.height || 800) : rand(-400, -40),
        speed: rand(40, 140),
        length: rand(60, 220),
        a: rand(0.04, 0.14),
      };
    }

    newFlake(anywhere) {
      // Snow comes from below the top bar and only over the content area.
      const left = this.snowLeft || 0;
      const top = this.snowTop || 0;
      return {
        x: rand(left, this.width || 1000),
        y: anywhere ? rand(top, this.height || 800) : rand(top - 30, top),
        r: rand(0.8, 2.8),
        vy: rand(18, 55),
        sway: rand(6, 22),
        phase: rand(0, TAU),
      };
    }

    onPointer(event) {
      this.mouse.x = event.clientX / Math.max(1, this.width);
      this.mouse.y = event.clientY / Math.max(1, this.height);
      if (this.prefs.cursor_trail && this.plan.mode === "running") {
        this.trail.push({ x: event.clientX, y: event.clientY, t: performance.now() });
        if (this.trail.length > 24) this.trail.shift();
      }
    }

    // ---- inputs from the UI layer ----
    setNodes(nodes) {
      this.nodes = Array.isArray(nodes) ? nodes.slice(0, 40) : [];
    }

    setTraffic(bps) {
      // 0 at idle, about 0.5 at 10 MB/s, 1 at roughly 1 GB/s.
      this.traffic = Math.max(0, Math.min(1, Math.log10(1 + Math.max(0, bps)) / 9));
    }

    setSpectrum(active, source) {
      this.spectrumActive = Boolean(active);
      this.spectrumSource = source || null;
      this.spectrumCanvas.classList.toggle("is-visible", this.spectrumActive && this.prefs.spectrum && this.plan.mode !== "off");
      document.body.classList.toggle("fx-spectrum-on", this.spectrumActive && this.prefs.spectrum && this.plan.mode !== "off");
    }

    burst(x, y, count = 70) {
      if (this.plan.mode !== "running") return;
      const colors = [this.rgb, this.rgb2, [255, 255, 255]];
      for (let index = 0; index < count; index += 1) {
        const angle = rand(0, TAU);
        const speed = rand(60, 420);
        this.sparks.push({ x, y, vx: Math.cos(angle) * speed, vy: Math.sin(angle) * speed, life: rand(0.6, 1.4), age: 0, rgb: colors[index % 3], g: 160 });
      }
    }

    celebrate(seconds = 6) {
      this.celebrateUntil = this.time + seconds;
    }

    // ---- drawing ----
    drawFrame(dt, isStatic) {
      if (!this.ok) return;
      if (Math.floor(this.time) !== this.flagSecond) {
        this.flagSecond = Math.floor(this.time);
        this.flags = C.seasonalFlags(new Date());
      }
      this.updateBass(dt);
      this.drawBackground(dt, isStatic);
      this.drawOverlay(dt, isStatic);
      this.drawSpectrum(dt);
    }

    updateBass(dt) {
      let target = 0;
      this.frequencyData = null;
      if (this.spectrumActive) {
        // Real analyser data when this device plays the music, otherwise a calm beat.
        const data = this.spectrumSource ? this.spectrumSource() : null;
        this.frequencyData = data;
        target = data ? C.bassLevel(data) : Math.pow(Math.max(0, Math.sin(this.time * Math.PI * 4)), 10) * 0.45;
      }
      this.bass += (target - this.bass) * Math.min(1, dt * (target > this.bass ? 18 : 4));
    }

    gridPattern() {
      if (this.gridTile) return this.gridTile;
      const r = 26;
      const w = Math.sqrt(3) * r;
      const h = 3 * r;
      const tile = document.createElement("canvas");
      tile.width = Math.round(w * this.dpr);
      tile.height = Math.round(h * this.dpr);
      const ctx = tile.getContext("2d");
      ctx.scale(this.dpr, this.dpr);
      ctx.strokeStyle = rgba(this.rgb, 0.075);
      ctx.lineWidth = 1;
      const hex = (cx, cy) => {
        ctx.beginPath();
        for (let index = 0; index < 6; index += 1) {
          const angle = Math.PI / 6 + index * (Math.PI / 3);
          const px = cx + Math.cos(angle) * r;
          const py = cy + Math.sin(angle) * r;
          if (index === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        }
        ctx.closePath();
        ctx.stroke();
      };
      for (const [cx, cy] of [[0, 0], [w, 0], [w / 2, h / 2], [0, h], [w, h]]) hex(cx, cy);
      this.gridTile = { canvas: tile, w, h, pattern: this.bgCtx.createPattern(tile, "repeat") };
      return this.gridTile;
    }

    drawBackground(dt, isStatic) {
      const ctx = this.bgCtx;
      const w = this.width;
      const h = this.height;
      ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      // Hex grid with drift and mouse parallax.
      const grid = this.gridPattern();
      const ox = ((this.time * 4 + (this.mouse.x - 0.5) * 24) % grid.w + grid.w) % grid.w;
      const oy = ((this.time * 7 + (this.mouse.y - 0.5) * 24) % grid.h + grid.h) % grid.h;
      ctx.save();
      ctx.translate(-ox, -oy);
      ctx.scale(1 / this.dpr, 1 / this.dpr);
      ctx.fillStyle = grid.pattern;
      ctx.globalAlpha = 0.9 + this.bass * 0.6;
      ctx.fillRect(0, 0, (w + grid.w * 2) * this.dpr, (h + grid.h * 2) * this.dpr);
      ctx.restore();
      ctx.globalAlpha = 1;

      // Slow scan band.
      const scanY = ((this.time / 9) % 1) * (h + 300) - 150;
      const scan = ctx.createLinearGradient(0, scanY - 120, 0, scanY + 120);
      scan.addColorStop(0, rgba(this.rgb, 0));
      scan.addColorStop(0.5, rgba(this.rgb, 0.045 + this.bass * 0.05));
      scan.addColorStop(1, rgba(this.rgb, 0));
      ctx.fillStyle = scan;
      ctx.fillRect(0, scanY - 120, w, 240);

      ctx.globalCompositeOperation = "lighter";
      // Bass glow from the bottom edge.
      if (this.bass > 0.02) {
        ctx.globalAlpha = Math.min(0.55, this.bass * 0.7);
        const size = Math.max(w, h) * (0.6 + this.bass * 0.4);
        ctx.drawImage(this.sprite2, w / 2 - size / 2, h - size * 0.3, size, size * 0.6);
        ctx.globalAlpha = 1;
      }

      // Data streams; faster while data is being transferred.
      const speedFactor = 0.6 + this.traffic * 2.4;
      for (const stream of this.streams) {
        if (!isStatic) stream.y += stream.speed * speedFactor * dt;
        if (stream.y - stream.length > h) Object.assign(stream, this.newStream(false));
        const segments = 6;
        for (let index = 0; index < segments; index += 1) {
          ctx.fillStyle = rgba(this.rgb, stream.a * (1 - index / segments) * (0.7 + this.traffic));
          ctx.fillRect(stream.x, stream.y - (index + 1) * (stream.length / segments), 1.5, stream.length / segments - 3);
        }
      }

      // Drifting light particles that swell with the bass.
      for (const particle of this.particles) {
        if (!isStatic) {
          particle.x += particle.vx * dt;
          particle.y += particle.vy * dt * (1 + this.bass * 2);
          if (particle.y < -40) {
            particle.y = h + 40;
            particle.x = rand(0, w);
          }
        }
        const size = particle.r * 2 * (1 + this.bass * 0.8);
        ctx.globalAlpha = particle.a;
        ctx.drawImage(particle.alt ? this.sprite2 : this.sprite, particle.x - size / 2, particle.y - size / 2, size, size);
      }
      ctx.globalAlpha = 1;
      ctx.globalCompositeOperation = "source-over";

      if (this.prefs.network_graph) this.drawGraph(ctx, w, h);
    }

    drawGraph(ctx, w, h) {
      if (this.nodes.length < 2) return;
      const layout = C.graphLayout(this.nodes, w, h, this.time);
      const centre = layout.find((node) => node.hub) || layout.find((node) => node.self) || layout[0];
      // Strong enough to show as a glowing structure through the frosted panels.
      ctx.lineWidth = 2;
      for (const node of layout) {
        if (node === centre) continue;
        ctx.strokeStyle = rgba(this.rgb, node.playing ? 0.5 : 0.3);
        ctx.beginPath();
        ctx.moveTo(centre.x, centre.y);
        ctx.lineTo(node.x, node.y);
        ctx.stroke();
        // Packets travel faster and more often with more traffic.
        const packets = 1 + Math.round(this.traffic * 3);
        for (let index = 0; index < packets; index += 1) {
          const phase = (this.time * (0.15 + this.traffic * 0.6) + index / packets + (node.x % 7) / 7) % 1;
          const px = node.x + (centre.x - node.x) * phase;
          const py = node.y + (centre.y - node.y) * phase;
          ctx.globalAlpha = 0.8;
          ctx.drawImage(this.whiteSprite, px - 7, py - 7, 14, 14);
        }
        ctx.globalAlpha = 1;
      }
      const showLabels = layout.length <= 24;
      ctx.font = "11px Bahnschrift, 'DejaVu Sans Condensed', sans-serif";
      ctx.textAlign = "center";
      for (const node of layout) {
        const size = node.self ? 64 : 44;
        ctx.globalAlpha = node.self ? 1 : 0.85;
        ctx.drawImage(node.playing ? this.sprite2 : this.sprite, node.x - size / 2, node.y - size / 2, size, size);
        ctx.globalAlpha = 1;
        ctx.strokeStyle = rgba(this.rgb, 0.8);
        ctx.beginPath();
        ctx.arc(node.x, node.y, node.self ? 11 : 6, 0, TAU);
        ctx.stroke();
        if (showLabels && node.label) {
          ctx.fillStyle = rgba([220, 240, 255], 0.75);
          ctx.fillText(String(node.label).slice(0, 18), node.x, node.y + (node.self ? 24 : 18));
        }
      }
    }

    collectSurfaces(now) {
      if (now - this.surfaceCheck < 700) return;
      this.surfaceCheck = now;
      // Elements reaching the top of the window (sidebar, top bar) only block snow;
      // the panels below catch it and build up a pile.
      const sidebar = document.querySelector(".hud-sidebar");
      const topbar = document.querySelector(".topbar");
      const sideRect = sidebar && !sidebar.hidden ? sidebar.getBoundingClientRect() : null;
      const topRect = topbar ? topbar.getBoundingClientRect() : null;
      const snowLeft = sideRect && sideRect.width < this.width * 0.5 ? sideRect.right : 0;
      const snowTop = topRect && topRect.top <= 4 ? topRect.bottom : 0;
      // The snow area moved (e.g. the top bar grew on a small screen when the update
      // hint appeared): flakes and piles from the old layout would cut through the new
      // bar, so start the snow afresh inside the new area.
      const moved = this.snowTop !== undefined
        && (Math.abs(snowTop - this.snowTop) > 2 || Math.abs(snowLeft - (this.snowLeft || 0)) > 2);
      this.snowLeft = snowLeft;
      this.snowTop = snowTop;
      if (moved) this.restartSnow();
      const seen = new Set();
      const elements = document.querySelectorAll(".tab-panel:not([hidden]) .panel, .tab-panel.panel:not([hidden]), .party-dock:not([hidden]), .hud-toast");
      let count = 0;
      for (const element of elements) {
        if (count >= 24) break;
        const rect = element.getBoundingClientRect();
        if (rect.width < 60 || rect.top < this.snowTop || rect.top > this.height - 20) continue;
        count += 1;
        seen.add(element);
        const known = this.surfaces.get(element);
        // Compare against the element's own rectangle; the pile keeps growing while it stays put.
        if (known && Math.abs(known.rect.top - rect.top) < 2 && Math.abs(known.rect.left - rect.left) < 2 && Math.abs(known.rect.width - rect.width) < 2) {
          known.bottom = rect.bottom;
          continue;
        }
        this.surfaces.set(element, {
          rect: { top: rect.top, left: rect.left, width: rect.width },
          left: rect.left + 2, top: rect.top, bottom: rect.bottom, width: rect.width - 4,
          heights: new Float32Array(Math.max(2, Math.ceil((rect.width - 4) / SNOW_COLUMN))),
        });
      }
      for (const element of [...this.surfaces.keys()]) if (!seen.has(element)) this.surfaces.delete(element);
    }

    restartSnow() {
      this.surfaces.clear();
      const scale = Math.max(0.35, this.plan.scale || 1);
      this.flakes = Array.from({ length: Math.round(170 * scale) }, () => this.newFlake(true));
    }

    drawOverlay(dt, isStatic) {
      const ctx = this.ovCtx;
      const w = this.width;
      const h = this.height;
      ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);
      const seasonal = this.prefs.seasonal;
      if (seasonal && this.flags.snow) this.drawSnow(ctx, dt, isStatic, w, h);
      if (isStatic) return;
      if (seasonal && this.flags.halloween) this.drawBats(ctx, dt, w, h);
      if (seasonal && this.flags.easter) this.drawEggs(ctx, dt, w, h);
      if ((seasonal && this.flags.fireworks) || (this.celebrateUntil || 0) > this.time) this.launchRockets(dt, w, h);
      this.drawRockets(ctx, dt);
      this.drawSparks(ctx, dt);
      if (this.prefs.cursor_trail) this.drawTrail(ctx);
    }

    drawSnow(ctx, dt, isStatic, w, h) {
      this.collectSurfaces(performance.now());
      const surfaces = [...this.surfaces.values()];
      const maxPile = this.plan.scale < 1 ? 12 : 18;
      // Flakes are only drawn below the top bar and right of the sidebar.
      ctx.save();
      ctx.beginPath();
      ctx.rect(this.snowLeft || 0, this.snowTop || 0, w, h);
      ctx.clip();
      ctx.fillStyle = "rgba(255,255,255,0.85)";
      for (const flake of this.flakes) {
        if (!isStatic) {
          flake.y += flake.vy * dt;
          flake.x += Math.sin(this.time * 0.9 + flake.phase) * flake.sway * dt;
          if (flake.x < this.snowLeft || flake.x > w + 10 || flake.y > h + 10) {
            Object.assign(flake, this.newFlake(false));
            continue;
          }
          // Every flake that reaches an element stays on it: on the pile when it
          // lands from above, on the nearest column when it drifts in sideways.
          let landed = false;
          for (const surface of surfaces) {
            if (flake.x < surface.left || flake.x > surface.left + surface.width || flake.y > surface.bottom) continue;
            const column = Math.min(surface.heights.length - 1, Math.floor((flake.x - surface.left) / SNOW_COLUMN));
            if (flake.y >= surface.top - surface.heights[column]) {
              C.depositSnow(surface.heights, column, flake.r * 0.12, maxPile);
              landed = true;
              break;
            }
          }
          if (landed) {
            Object.assign(flake, this.newFlake(false));
            continue;
          }
        }
        ctx.beginPath();
        ctx.arc(flake.x, flake.y, flake.r, 0, TAU);
        ctx.fill();
      }
      ctx.restore();
      for (const surface of surfaces) this.drawPile(ctx, surface);
    }

    drawPile(ctx, surface) {
      const heights = surface.heights;
      let any = false;
      for (let index = 0; index < heights.length; index += 1) if (heights[index] > 0.3) any = true;
      if (!any) return;
      const xAt = (index) => surface.left + index * SNOW_COLUMN + SNOW_COLUMN / 2;
      ctx.beginPath();
      ctx.moveTo(surface.left, surface.top);
      ctx.lineTo(xAt(0), surface.top - heights[0]);
      // Smooth drift outline through the column midpoints.
      for (let index = 1; index < heights.length; index += 1) {
        const midX = (xAt(index - 1) + xAt(index)) / 2;
        const midY = surface.top - (heights[index - 1] + heights[index]) / 2;
        ctx.quadraticCurveTo(xAt(index - 1), surface.top - heights[index - 1], midX, midY);
      }
      ctx.lineTo(xAt(heights.length - 1), surface.top - heights[heights.length - 1]);
      ctx.lineTo(surface.left + surface.width, surface.top);
      ctx.closePath();
      ctx.fillStyle = "rgba(245,250,255,0.94)";
      ctx.fill();
      // A faint blue shade at the base gives the pile some depth.
      ctx.strokeStyle = "rgba(170,200,235,0.55)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(surface.left, surface.top + 0.5);
      ctx.lineTo(surface.left + surface.width, surface.top + 0.5);
      ctx.stroke();
    }

    launchRockets(dt, w, h) {
      if (this.time < this.nextRocket) return;
      this.nextRocket = this.time + rand(0.35, 1.1);
      const hue = Math.floor(rand(0, 360));
      this.rockets.push({ x: rand(w * 0.15, w * 0.85), y: h + 10, vy: -rand(h * 0.55, h * 0.85), vx: rand(-40, 40), fuse: rand(0.9, 1.5), age: 0, hue });
    }

    drawRockets(ctx, dt) {
      ctx.globalCompositeOperation = "lighter";
      this.rockets = this.rockets.filter((rocket) => {
        rocket.age += dt;
        rocket.x += rocket.vx * dt;
        rocket.y += rocket.vy * dt;
        rocket.vy += 220 * dt;
        ctx.globalAlpha = 0.9;
        ctx.drawImage(this.whiteSprite, rocket.x - 5, rocket.y - 5, 10, 10);
        if (rocket.age < rocket.fuse) return true;
        const rgb = hslToRgb(rocket.hue / 360, 1, 0.62);
        for (let index = 0; index < 90; index += 1) {
          const angle = rand(0, TAU);
          const speed = rand(40, 260);
          this.sparks.push({ x: rocket.x, y: rocket.y, vx: Math.cos(angle) * speed, vy: Math.sin(angle) * speed, life: rand(1, 2), age: 0, rgb, g: 90 });
        }
        return false;
      });
      ctx.globalAlpha = 1;
      ctx.globalCompositeOperation = "source-over";
    }

    drawSparks(ctx, dt) {
      if (!this.sparks.length) return;
      ctx.globalCompositeOperation = "lighter";
      this.sparks = this.sparks.filter((spark) => {
        spark.age += dt;
        if (spark.age >= spark.life) return false;
        spark.vx *= 1 - dt * 1.8;
        spark.vy = spark.vy * (1 - dt * 1.8) + spark.g * dt;
        spark.x += spark.vx * dt;
        spark.y += spark.vy * dt;
        const alpha = 1 - spark.age / spark.life;
        ctx.fillStyle = rgba(spark.rgb, alpha);
        ctx.fillRect(spark.x - 1.2, spark.y - 1.2, 2.4, 2.4);
        return true;
      });
      if (this.sparks.length > 2500) this.sparks.splice(0, this.sparks.length - 2500);
      ctx.globalCompositeOperation = "source-over";
    }

    drawTrail(ctx) {
      const now = performance.now();
      this.trail = this.trail.filter((point) => now - point.t < 380);
      if (this.trail.length < 2) return;
      ctx.lineCap = "round";
      ctx.globalCompositeOperation = "lighter";
      for (let index = 1; index < this.trail.length; index += 1) {
        const a = this.trail[index - 1];
        const b = this.trail[index];
        const life = 1 - (now - b.t) / 380;
        ctx.strokeStyle = rgba(index % 2 ? this.rgb : this.rgb2, life * 0.55);
        ctx.lineWidth = 1 + life * 5 * (index / this.trail.length);
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
      }
      ctx.globalCompositeOperation = "source-over";
    }

    drawBats(ctx, dt, w, h) {
      if (this.bats.length < 3 && Math.random() < dt * 0.25) {
        const left = Math.random() < 0.5;
        this.bats.push({ x: left ? -30 : w + 30, y: rand(h * 0.08, h * 0.5), vx: (left ? 1 : -1) * rand(70, 150), phase: rand(0, TAU), size: rand(10, 20) });
      }
      ctx.fillStyle = "rgba(20,8,30,0.85)";
      ctx.strokeStyle = "rgba(255,140,40,0.35)";
      this.bats = this.bats.filter((bat) => {
        bat.x += bat.vx * dt;
        bat.y += Math.sin(this.time * 2 + bat.phase) * 20 * dt;
        const flap = Math.sin(this.time * 14 + bat.phase) * bat.size * 0.6;
        const s = bat.size;
        ctx.beginPath();
        ctx.moveTo(bat.x, bat.y);
        ctx.quadraticCurveTo(bat.x - s * 0.6, bat.y - flap, bat.x - s, bat.y + s * 0.1);
        ctx.quadraticCurveTo(bat.x - s * 0.5, bat.y + s * 0.15, bat.x, bat.y + s * 0.3);
        ctx.quadraticCurveTo(bat.x + s * 0.5, bat.y + s * 0.15, bat.x + s, bat.y + s * 0.1);
        ctx.quadraticCurveTo(bat.x + s * 0.6, bat.y - flap, bat.x, bat.y);
        ctx.fill();
        ctx.stroke();
        return bat.x > -60 && bat.x < w + 60;
      });
    }

    drawEggs(ctx, dt, w, h) {
      const colors = ["#ffd1e8", "#c9f7ff", "#fff3b0", "#d9ffc9", "#e6d6ff"];
      if (this.eggs.length < 8 && Math.random() < dt * 0.5) {
        this.eggs.push({ x: rand(20, w - 20), y: h + 30, vy: -rand(14, 32), spin: rand(-0.4, 0.4), angle: 0, color: colors[Math.floor(rand(0, colors.length))], size: rand(10, 18) });
      }
      this.eggs = this.eggs.filter((egg) => {
        egg.y += egg.vy * dt;
        egg.angle += egg.spin * dt;
        ctx.save();
        ctx.translate(egg.x, egg.y);
        ctx.rotate(egg.angle);
        ctx.globalAlpha = 0.55;
        ctx.fillStyle = egg.color;
        ctx.beginPath();
        ctx.ellipse(0, 0, egg.size * 0.75, egg.size, 0, 0, TAU);
        ctx.fill();
        ctx.strokeStyle = "rgba(255,255,255,0.8)";
        ctx.beginPath();
        ctx.moveTo(-egg.size * 0.7, 0);
        ctx.lineTo(egg.size * 0.7, 0);
        ctx.stroke();
        ctx.restore();
        return egg.y > -40;
      });
      ctx.globalAlpha = 1;
    }

    drawSpectrum(dt) {
      const visible = this.spectrumActive && this.prefs.spectrum && this.plan.mode === "running";
      const ctx = this.spCtx;
      const w = this.spectrumWidth || this.width;
      const h = 72;
      ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);
      if (!visible) return;
      const count = Math.max(16, Math.min(96, Math.floor(w / 16)));
      const values = this.frequencyData ? C.spectrumBins(this.frequencyData, count) : C.pseudoSpectrum(this.time, count);
      if (this.spectrumLevels.length !== count) {
        this.spectrumLevels = new Array(count).fill(0);
        this.spectrumPeaks = new Array(count).fill(0);
      }
      if (!this.gradientCache) {
        const gradient = ctx.createLinearGradient(0, h, 0, 0);
        gradient.addColorStop(0, rgba(this.rgb, 0.85));
        gradient.addColorStop(1, rgba(this.rgb2, 0.85));
        this.gradientCache = gradient;
      }
      const barWidth = w / count;
      ctx.fillStyle = this.gradientCache;
      for (let index = 0; index < count; index += 1) {
        const target = values[index];
        const level = this.spectrumLevels[index];
        this.spectrumLevels[index] = target > level ? target : Math.max(0, level - dt * 1.6);
        this.spectrumPeaks[index] = Math.max(this.spectrumLevels[index], this.spectrumPeaks[index] - dt * 0.5);
        const barHeight = Math.max(2, this.spectrumLevels[index] * (h - 8));
        const x = index * barWidth + 1.5;
        ctx.fillRect(x, h - barHeight, barWidth - 3, barHeight);
        ctx.fillRect(x, h - this.spectrumPeaks[index] * (h - 8) - 4, barWidth - 3, 2);
      }
    }
  }

  function hslToRgb(hue, saturation, lightness) {
    const k = (n) => (n + hue * 12) % 12;
    const a = saturation * Math.min(lightness, 1 - lightness);
    const f = (n) => lightness - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1)));
    return [Math.round(f(0) * 255), Math.round(f(8) * 255), Math.round(f(4) * 255)];
  }

  window.LLNGFxEngine = Engine;
})();
