#!/usr/bin/env python3
"""Draws the desktop backgrounds of the netboot image (ADR-0008). Original artwork, dedicated to the public domain
(CC0), suitable for all ages; no third-party material. Needs Pillow. Output: <folder> (default: the overlay folder)."""

from __future__ import annotations

import math
import random
import sys
import zlib
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

W, H = 1920, 1080


def gradient(top, bottom):
    image = Image.new("RGB", (W, H))
    pixels = image.load()
    for y in range(H):
        t = y / (H - 1)
        row = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        for x in range(W):
            pixels[x, y] = row
    return image


def glow(image, strength=18):
    blurred = image.filter(ImageFilter.GaussianBlur(strength))
    return Image.blend(image, Image.eval(Image.merge("RGB", [blurred.getchannel(i) for i in range(3)]), lambda v: min(255, v * 2)), 0.35)


def synth_grid(seed):
    img = gradient((12, 6, 38), (70, 12, 90))
    d = ImageDraw.Draw(img)
    horizon = int(H * 0.58)
    d.ellipse((W / 2 - 260, horizon - 260, W / 2 + 260, horizon + 260), fill=(255, 120, 80))
    for i in range(10):
        y = horizon - 260 + i * 52
        d.rectangle((W / 2 - 270, y + 26, W / 2 + 270, y + 26 + 4 + i * 2), fill=(70, 12, 90))
    d.rectangle((0, horizon, W, H), fill=(14, 4, 34))
    for i in range(-30, 31):
        d.line((W / 2 + i * 12, horizon, W / 2 + i * 190, H), fill=(255, 60, 200), width=2)
    y, step = horizon, 6
    while y < H:
        d.line((0, y, W, y), fill=(60, 220, 255), width=2)
        step *= 1.28
        y += step
    return glow(img)


def invaders(seed):
    rnd = random.Random(seed)
    img = gradient((4, 10, 30), (10, 30, 60))
    d = ImageDraw.Draw(img)
    sprite = ["00100000100", "00010001000", "00111111100", "01101110110", "11111111111", "10111111101", "10100000101", "00011011000"]
    for row in range(5):
        for col in range(9):
            cx, cy = 260 + col * 170, 140 + row * 120
            colour = [(80, 255, 140), (80, 220, 255), (255, 220, 80), (255, 120, 200), (160, 140, 255)][row]
            for j, line in enumerate(sprite):
                for i, bit in enumerate(line):
                    if bit == "1":
                        d.rectangle((cx + i * 8, cy + j * 8, cx + i * 8 + 7, cy + j * 8 + 7), fill=colour)
    for _ in range(140):
        x, y = rnd.randrange(W), rnd.randrange(H)
        d.rectangle((x, y, x + 2, y + 2), fill=(200, 220, 255))
    d.polygon([(W / 2 - 40, H - 80), (W / 2 + 40, H - 80), (W / 2, H - 150)], fill=(80, 255, 140))
    d.line((W / 2, H - 160, W / 2, H - 420), fill=(255, 255, 255), width=4)
    return glow(img, 10)


def gamepad(seed):
    img = gradient((18, 22, 40), (6, 8, 18))
    d = ImageDraw.Draw(img)
    cx, cy = W / 2, H / 2 + 20
    body = [(cx - 330, cy - 60), (cx - 200, cy - 150), (cx + 200, cy - 150), (cx + 330, cy - 60), (cx + 390, cy + 170), (cx + 300, cy + 230), (cx + 170, cy + 120), (cx - 170, cy + 120), (cx - 300, cy + 230), (cx - 390, cy + 170)]
    d.polygon(body, outline=(70, 200, 255), width=6)
    d.line(body + [body[0]], fill=(70, 200, 255), width=6, joint="curve")
    d.ellipse((cx - 250, cy - 70, cx - 150, cy + 30), outline=(255, 120, 200), width=6)
    d.ellipse((cx + 90, cy + 10, cx + 190, cy + 110), outline=(255, 120, 200), width=6)
    d.rectangle((cx - 120, cy - 40, cx - 90, cy + 40), outline=(70, 200, 255), width=5)
    d.rectangle((cx - 160, cy - 10, cx - 50, cy + 20), outline=(70, 200, 255), width=5)
    for dx, dy, colour in ((130, -70, (255, 220, 80)), (180, -20, (255, 90, 120)), (80, -20, (80, 255, 140)), (130, 30, (110, 160, 255))):
        d.ellipse((cx + dx - 22, cy + dy - 22, cx + dx + 22, cy + dy + 22), outline=colour, width=5)
    return glow(img, 14)


def circuit(seed):
    rnd = random.Random(seed)
    img = gradient((6, 20, 24), (4, 40, 50))
    d = ImageDraw.Draw(img)
    for _ in range(90):
        x, y = rnd.randrange(0, W, 40), rnd.randrange(0, H, 40)
        colour = rnd.choice([(60, 255, 200), (60, 200, 255), (255, 200, 60)])
        for _ in range(rnd.randrange(3, 8)):
            nx, ny = x + rnd.choice([-1, 0, 1]) * rnd.randrange(40, 200, 40), y + rnd.choice([-1, 0, 1]) * rnd.randrange(40, 200, 40)
            d.line((x, y, nx, ny), fill=colour, width=3)
            x, y = nx, ny
        d.ellipse((x - 7, y - 7, x + 7, y + 7), outline=colour, width=3)
    return glow(img, 8)


def hexes(seed):
    img = gradient((30, 8, 40), (8, 8, 30))
    d = ImageDraw.Draw(img)
    size = 60
    for row in range(-1, 14):
        for col in range(-1, 24):
            x = col * size * 1.5 + 20
            y = row * size * 1.732 + (size * 0.866 if col % 2 else 0)
            pts = [(x + size * math.cos(math.radians(60 * k)), y + size * math.sin(math.radians(60 * k))) for k in range(6)]
            t = (math.sin(col * 0.5) + math.cos(row * 0.6) + 2) / 4
            d.polygon(pts, outline=(int(120 + 120 * t), int(60 + 60 * (1 - t)), 255), width=2)
    return glow(img, 12)


def racing(seed):
    img = gradient((250, 120, 40), (40, 10, 70))
    d = ImageDraw.Draw(img)
    vanish = (W / 2, H * 0.4)
    d.polygon([(vanish[0] - 20, vanish[1]), (vanish[0] + 20, vanish[1]), (W + 600, H), (-600, H)], fill=(30, 28, 40))
    for k in range(14):
        t0, t1 = (k / 14) ** 2, ((k + 0.5) / 14) ** 2
        x0, y0 = vanish[0], vanish[1] + (H - vanish[1]) * t0
        x1, y1 = vanish[0], vanish[1] + (H - vanish[1]) * t1
        w0, w1 = 4 + 40 * t0, 4 + 40 * t1
        d.polygon([(x0 - w0, y0), (x0 + w0, y0), (x1 + w1, y1), (x1 - w1, y1)], fill=(255, 240, 160))
    d.rectangle((0, vanish[1] - 4, W, vanish[1] + 2), fill=(255, 200, 120))
    return glow(img, 10)


def starfield(seed):
    rnd = random.Random(seed)
    img = gradient((2, 4, 20), (16, 6, 44))
    d = ImageDraw.Draw(img)
    for _ in range(420):
        x, y, r = rnd.randrange(W), rnd.randrange(H), rnd.choice([1, 1, 1, 2, 3])
        d.ellipse((x - r, y - r, x + r, y + r), fill=(220, 230, 255))
    d.ellipse((W * 0.62, H * 0.2, W * 0.62 + 300, H * 0.2 + 300), fill=(90, 120, 255))
    d.ellipse((W * 0.62 + 60, H * 0.2 + 20, W * 0.62 + 330, H * 0.2 + 300), fill=(14, 10, 40))
    d.ellipse((W * 0.2, H * 0.55, W * 0.2 + 120, H * 0.55 + 120), fill=(255, 150, 90))
    return glow(img, 6)


def waves(seed):
    img = gradient((8, 30, 60), (4, 8, 24))
    d = ImageDraw.Draw(img)
    for k in range(26):
        pts = [(x, H * 0.5 + math.sin(x / 140 + k * 0.35) * (40 + k * 6) + k * 14 - 160) for x in range(0, W + 20, 20)]
        colour = (int(40 + k * 8), int(220 - k * 4), 255)
        d.line(pts, fill=colour, width=3)
    return glow(img, 9)


PAINTERS = {
    "01-synth-grid": synth_grid, "02-invaders": invaders, "03-gamepad": gamepad, "04-circuit": circuit,
    "05-hexes": hexes, "06-racing": racing, "07-starfield": starfield, "08-waves": waves,
}


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "overlay/usr/share/wallpapers/llng"
    out.mkdir(parents=True, exist_ok=True)
    for name, painter in PAINTERS.items():
        painter(zlib.crc32(name.encode())).save(out / f"{name}.jpg", quality=88)
    (out / "LICENSE.txt").write_text(
        "These backgrounds were drawn by the LANLauncherNG project with tools/netboot/make-wallpapers.py.\n"
        "They are dedicated to the public domain (CC0 1.0). Suitable for all ages. No third-party material.\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
