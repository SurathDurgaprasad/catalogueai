"""Shared image, font, colour and QR helpers."""
from __future__ import annotations

import io
import urllib.parse
from functools import lru_cache
from pathlib import Path

import qrcode
from PIL import Image, ImageDraw, ImageFont

FONT_DIRS = [Path("/usr/share/fonts/truetype/dejavu"), Path(__file__).parent / "fonts"]


def font_path(bold: bool = False) -> str:
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    for d in FONT_DIRS:
        if (d / name).is_file():
            return str(d / name)
    raise FileNotFoundError(f"{name} not found; install fonts-dejavu or copy it into catalogueai/fonts/")


@lru_cache(maxsize=64)
def pil_font(size: int, bold: bool = False):
    return ImageFont.truetype(font_path(bold), size)


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t: float):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def placeholder_image(label: str, colour: str, size: int = 900) -> Image.Image:
    base = hex_to_rgb(colour)
    img = Image.new("RGB", (size, size), mix(base, (255, 255, 255), 0.82))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((size * .3, size * .3, size * .7, size * .7), radius=40, outline=base, width=10)
    f = pil_font(int(size * .05), True)
    w = d.textlength(label[:24], font=f)
    d.text(((size - w) / 2, size * .76), label[:24], fill=base, font=f)
    return img


def load_product_image(images_dir: Path | None, name: str, label: str, colour: str) -> Image.Image:
    if images_dir and name:
        p = images_dir / name
        if p.is_file():
            img = Image.open(p)
            img.load()
            return img.convert("RGB")
    return placeholder_image(label, colour)


def square(img: Image.Image, size: int) -> Image.Image:
    w, h = img.size
    s = min(w, h)
    img = img.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s))
    return img.resize((size, size), Image.LANCZOS)


def qr_image(data: str, box: int = 10, fg="#111111", bg="#ffffff") -> Image.Image:
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=box, border=2)
    q.add_data(data)
    q.make(fit=True)
    return q.make_image(fill_color=fg, back_color=bg).convert("RGB")


def png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def whatsapp_link(number: str, text: str) -> str:
    return f"https://wa.me/{number}?text={urllib.parse.quote(text)}" if number else ""
