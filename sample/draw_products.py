"""Draws the illustrative placeholder product photos for the fictional demo business.

Every image is generated here with Pillow, so the sample carries no third-party
photography. Run: python sample/draw_products.py sample/images
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

S = 1800  # drawn at 2x, saved at 900x900 for smooth edges


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def backdrop(top, bottom):
    img = Image.new("RGB", (S, S))
    d = ImageDraw.Draw(img)
    top, bottom = hexrgb(top), hexrgb(bottom)
    for y in range(S):
        d.line([(0, y), (S, y)], fill=lerp(top, bottom, y / S))
    # table edge
    d.rectangle([0, int(S * 0.72), S, S], fill=lerp(bottom, (255, 255, 255), 0.35))
    return img


def shadow(img, box, strength=90):
    layer = Image.new("L", img.size, 0)
    ImageDraw.Draw(layer).ellipse(box, fill=strength)
    layer = layer.filter(ImageFilter.GaussianBlur(40))
    dark = Image.new("RGB", img.size, (40, 30, 25))
    img.paste(dark, (0, 0), layer)


def shade(d, box, base, light_side="left"):
    """Fill a rectangle-ish body with a soft horizontal gradient for volume."""
    x0, y0, x1, y1 = box
    base = hexrgb(base)
    hi = lerp(base, (255, 255, 255), 0.35)
    lo = lerp(base, (0, 0, 0), 0.30)
    w = x1 - x0
    for x in range(x0, x1):
        t = (x - x0) / max(w, 1)
        c = lerp(hi, lo, t) if light_side == "left" else lerp(lo, hi, t)
        d.line([(x, y0), (x, y1)], fill=c)


def mask_paste(img, draw_fn, fill_fn):
    m = Image.new("L", img.size, 0)
    draw_fn(ImageDraw.Draw(m))
    layer = Image.new("RGB", img.size)
    fill_fn(ImageDraw.Draw(layer))
    img.paste(layer, (0, 0), m)


def body(img, shape, box, color, radius=60):
    def dmask(d):
        if shape == "ellipse":
            d.ellipse(box, fill=255)
        elif shape == "poly":
            d.polygon(box, fill=255)
        else:
            d.rounded_rectangle(box, radius=radius, fill=255)
    bb = box if shape != "poly" else (min(p[0] for p in box), min(p[1] for p in box),
                                     max(p[0] for p in box), max(p[1] for p in box))
    mask_paste(img, dmask, lambda d: shade(d, tuple(int(v) for v in bb), color))


# ---- one function per product -------------------------------------------

def mug_set(img, d):
    for i, (x, col) in enumerate([(430, "#3d6f8e"), (980, "#c96a3b")]):
        shadow(img, (x - 40, 1230, x + 470, 1330))
        d.rounded_rectangle((x + 330, 820, x + 520, 1080), radius=90, outline=hexrgb(col), width=48)
        body(img, "rect", (x, 700, x + 400, 1280), col, radius=70)
        d.ellipse((x, 670, x + 400, 740), fill=lerp(hexrgb(col), (20, 20, 20), 0.5))
        d.ellipse((x + 20, 680, x + 380, 732), fill=lerp(hexrgb(col), (60, 40, 30), 0.6))


def teak_tray(img, d):
    shadow(img, (250, 1180, 1550, 1330))
    body(img, "poly", [(330, 960), (1470, 960), (1580, 1230), (220, 1230)], "#8a5a33")
    body(img, "poly", [(400, 990), (1400, 990), (1480, 1180), (320, 1180)], "#a8733f")
    for x in (260, 1460):
        d.rounded_rectangle((x, 1030, x + 80, 1110), radius=30, fill=(70, 45, 25))


def copper_bottle(img, d):
    shadow(img, (650, 1280, 1150, 1360))
    body(img, "rect", (700, 520, 1100, 1320), "#c27a45", radius=150)
    body(img, "rect", (820, 380, 980, 560), "#a8632f", radius=30)
    for y in range(640, 1240, 70):
        d.arc((700, y, 1100, y + 60), 200, 340, fill=(230, 160, 110), width=6)


def plate_set(img, d):
    for i in range(4):
        y = 1180 - i * 46
        shadow(img, (380, y + 30, 1420, y + 150), 60)
        d.ellipse((400, y - 120, 1400, y + 120), fill=lerp((236, 232, 224), (170, 160, 150), i * 0.08))
        d.ellipse((400, y - 128, 1400, y + 108), fill=(246, 243, 236))
    d.ellipse((560, 878, 1240, 1050), fill=(226, 221, 210))
    d.ellipse((420, 852, 1380, 1092), outline=(42, 82, 120), width=18)


def brass_lamp(img, d):
    shadow(img, (560, 1300, 1240, 1400))
    body(img, "ellipse", (600, 1180, 1200, 1340), "#b8892e")
    body(img, "rect", (860, 760, 940, 1240), "#c89b3c", radius=30)
    body(img, "poly", [(560, 760), (1240, 760), (1100, 420), (700, 420)], "#d9b45c")
    glow = Image.new("L", img.size, 0)
    ImageDraw.Draw(glow).ellipse((620, 700, 1180, 940), fill=120)
    img.paste(Image.new("RGB", img.size, (255, 226, 150)), (0, 0), glow.filter(ImageFilter.GaussianBlur(60)))


def rattan_pendant(img, d):
    d.line([(900, 0), (900, 520)], fill=(50, 40, 35), width=14)
    body(img, "poly", [(900, 500), (1340, 1060), (460, 1060)], "#c99a5b")
    for k in range(-4, 5):
        d.line([(900, 520), (900 + k * 110, 1060)], fill=(150, 108, 60), width=8)
    for y in range(600, 1060, 70):
        half = (y - 500) * 440 / 560
        d.line([(900 - half, y), (900 + half, y)], fill=(170, 125, 72), width=6)
    glow = Image.new("L", img.size, 0)
    ImageDraw.Draw(glow).ellipse((620, 980, 1180, 1220), fill=150)
    img.paste(Image.new("RGB", img.size, (255, 230, 165)), (0, 0), glow.filter(ImageFilter.GaussianBlur(70)))


def cotton_throw(img, d):
    shadow(img, (330, 1220, 1470, 1350))
    cols = ["#2f5d62", "#e8dcc6", "#2f5d62", "#e8dcc6"]
    for i, c in enumerate(cols):
        y0 = 760 + i * 120
        body(img, "rect", (380, y0, 1420, y0 + 150), c, radius=60)
    for x in range(420, 1400, 60):
        d.line([(x, 1290), (x, 1330)], fill=(230, 220, 200), width=8)


def cushion_set(img, d):
    for x, col in [(320, "#9c3d3d"), (900, "#d6a640")]:
        shadow(img, (x, 1210, x + 600, 1320))
        body(img, "rect", (x, 640, x + 580, 1260), col, radius=140)
        for gx in range(x + 90, x + 520, 110):
            for gy in range(730, 1190, 110):
                d.ellipse((gx, gy, gx + 46, gy + 46), outline=(250, 240, 220), width=8)


def terracotta_planter(img, d):
    shadow(img, (560, 1280, 1240, 1380))
    for a, b, c in [((900, 820), (640, 420), "#4f7d3a"), ((900, 820), (1170, 380), "#5f8f45"),
                    ((900, 820), (900, 300), "#6aa04d"), ((900, 820), (720, 560), "#5f8f45")]:
        d.ellipse((min(a[0], b[0]) - 40, min(a[1], b[1]), max(a[0], b[0]) + 40, max(a[1], b[1]) + 120),
                  fill=hexrgb(c))
    body(img, "poly", [(600, 820), (1200, 820), (1120, 1330), (680, 1330)], "#c4673f")
    body(img, "rect", (570, 780, 1230, 880), "#b55a34", radius=20)


def jute_basket(img, d):
    shadow(img, (480, 1270, 1320, 1380))
    body(img, "poly", [(520, 760), (1280, 760), (1220, 1320), (580, 1320)], "#b89660")
    for y in range(800, 1320, 46):
        d.line([(540, y), (1260, y)], fill=(150, 120, 75), width=10)
    d.ellipse((520, 720, 1280, 810), fill=(120, 95, 60))
    for x in (600, 1140):
        d.arc((x - 30, 600, x + 90, 800), 180, 360, fill=(110, 85, 50), width=26)


def wind_chime(img, d):
    d.line([(900, 0), (900, 360)], fill=(60, 50, 40), width=10)
    body(img, "ellipse", (640, 340, 1160, 430), "#7a5a3a")
    for i, x in enumerate(range(700, 1120, 70)):
        ln = 520 + (i % 3) * 120
        d.line([(x, 400), (x, 460)], fill=(60, 50, 40), width=6)
        body(img, "rect", (x - 22, 460, x + 22, 460 + ln), "#c9a24a", radius=20)
    d.ellipse((840, 1140, 960, 1260), fill=(160, 120, 70))


def macrame_hanger(img, d):
    d.ellipse((860, 120, 940, 200), outline=(200, 180, 150), width=18)
    for k in (-1, 0, 1):
        d.line([(900, 200), (900 + k * 260, 900)], fill=(225, 210, 185), width=18)
    for y in (420, 620):
        d.line([(900 - (y - 200) * 260 / 700, y), (900 + (y - 200) * 260 / 700, y)], fill=(210, 190, 160), width=14)
    for a, b in [((780, 560), (500, 360)), ((1020, 560), (1300, 400)), ((900, 600), (900, 340))]:
        d.ellipse((min(a[0], b[0]) - 30, min(a[1], b[1]), max(a[0], b[0]) + 30, max(a[1], b[1]) + 100), fill=(90, 140, 70))
    body(img, "ellipse", (620, 820, 1180, 1220), "#e9e2d3")
    for x in range(820, 990, 40):
        d.line([(x, 1200), (x - 20, 1460)], fill=(225, 210, 185), width=10)


PRODUCTS = {
    "mug-set.png": (mug_set, "#f3e9dc", "#e2cfb6"),
    "teak-tray.png": (teak_tray, "#efe6da", "#d9c6ae"),
    "copper-bottle.png": (copper_bottle, "#eae6e1", "#d3cbc1"),
    "plate-set.png": (plate_set, "#e4ebee", "#c9d5da"),
    "brass-lamp.png": (brass_lamp, "#2d2a35", "#4b4656"),
    "rattan-pendant.png": (rattan_pendant, "#f1e8da", "#dfcfb5"),
    "cotton-throw.png": (cotton_throw, "#eee7dd", "#d8cbb8"),
    "cushion-set.png": (cushion_set, "#efe5d6", "#dccab0"),
    "terracotta-planter.png": (terracotta_planter, "#eef0e6", "#d7dbc6"),
    "jute-basket.png": (jute_basket, "#f0ebe2", "#dcd2c1"),
    "wind-chime.png": (wind_chime, "#e6ecef", "#cdd8de"),
    "macrame-hanger.png": (macrame_hanger, "#f2ece4", "#dfd3c3"),
}


def draw_logo(path: Path):
    img = Image.new("RGBA", (S // 2, S // 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = S // 4
    d.ellipse((c - 380, c - 380, c + 380, c + 380), fill=(160, 74, 40, 255))
    d.polygon([(c, c - 250), (c + 230, c + 170), (c - 230, c + 170)], fill=(246, 232, 210, 255))
    d.ellipse((c - 70, c - 10, c + 70, c + 130), fill=(160, 74, 40, 255))
    img.resize((450, 450), Image.LANCZOS).save(path)


def main(out: str):
    out_dir = Path(out)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, (fn, top, bottom) in PRODUCTS.items():
        img = backdrop(top, bottom)
        fn(img, ImageDraw.Draw(img))
        img.resize((900, 900), Image.LANCZOS).save(out_dir / name, optimize=True)
    draw_logo(out_dir / "logo.png")
    print(f"wrote {len(PRODUCTS)} product images and logo.png to {out_dir}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "sample/images")
