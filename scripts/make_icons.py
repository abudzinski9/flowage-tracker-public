"""Draw the home-screen / app icons (water-level tube in the site palette).
Writes site/icons/apple-touch-icon.png (180), icon-192.png, icon-512.png.
Needs Pillow. Run: python scripts/make_icons.py
"""
import os
from PIL import Image, ImageDraw

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "site", "icons")
DEEP_BLUE = (22, 53, 95)
DARK_RED = (92, 18, 32)
WATER_TOP = (91, 154, 224)
WATER_BOT = (31, 78, 140)
TUBE = (238, 243, 250)
RED = (218, 44, 63)
TICK = (255, 255, 255)


def draw(size):
    s = size * 4  # draw big, shrink for smooth edges
    img = Image.new("RGB", (s, s), DEEP_BLUE)
    px = img.load()
    # background: diagonal gradient deep blue -> dark red (same as the site header)
    for y in range(s):
        for x in range(s):
            t = (x + y) / (2 * (s - 1))
            px[x, y] = tuple(int(DEEP_BLUE[i] + (DARK_RED[i] - DEEP_BLUE[i]) * t) for i in range(3))
    d = ImageDraw.Draw(img, "RGBA")
    # gauge tube
    tx0, tx1 = int(s * 0.36), int(s * 0.60)
    ty0, ty1 = int(s * 0.14), int(s * 0.86)
    r = int((tx1 - tx0) * 0.28)
    d.rounded_rectangle([tx0, ty0, tx1, ty1], radius=r, fill=TUBE)
    # water fills the lower ~58% of the tube, with a gradient
    level = ty0 + int((ty1 - ty0) * 0.42)
    water = Image.new("RGB", (s, s))
    wp = water.load()
    for y in range(s):
        t = min(1, max(0, (y - level) / max(1, ty1 - level)))
        c = tuple(int(WATER_TOP[i] + (WATER_BOT[i] - WATER_TOP[i]) * t) for i in range(3))
        for x in range(s):
            wp[x, y] = c
    mask = Image.new("L", (s, s), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([tx0, ty0, tx1, ty1], radius=r, fill=255)
    md.rectangle([0, 0, s, level], fill=0)
    img.paste(water, (0, 0), mask)
    # wave on the water surface
    import math
    amp = s * 0.012
    pts = [(x, level + amp * math.sin(x / s * 2 * math.pi * 3)) for x in range(tx0, tx1 + 1)]
    wave = Image.new("L", (s, s), 0)
    wd = ImageDraw.Draw(wave)
    wd.polygon(pts + [(tx1, level + amp * 4), (tx0, level + amp * 4)], fill=150)
    tube_mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(tube_mask).rounded_rectangle([tx0, ty0, tx1, ty1], radius=r, fill=255)
    from PIL import ImageChops
    wave = ImageChops.multiply(wave, tube_mask)
    img.paste(Image.new("RGB", (s, s), (127, 176, 230)), (0, 0), wave)
    # tick marks to the right of the tube
    for i in range(1, 6):
        y = ty0 + (ty1 - ty0) * i / 6
        d.line([(tx1 + s * 0.03, y), (tx1 + s * 0.10, y)], fill=TICK + (200,), width=max(2, int(s * 0.012)))
    # red pointer at the water level, left of the tube
    pw = s * 0.09
    ph = s * 0.05
    tip = tx0 - s * 0.015
    d.polygon([(tip - pw, level - ph), (tip, level), (tip - pw, level + ph)], fill=RED)
    return img.resize((size, size), Image.LANCZOS)


def main():
    os.makedirs(OUT, exist_ok=True)
    for name, size in (("apple-touch-icon.png", 180), ("icon-192.png", 192), ("icon-512.png", 512)):
        draw(size).save(os.path.join(OUT, name), optimize=True)
        print("wrote", os.path.join("site", "icons", name), size)


if __name__ == "__main__":
    main()
