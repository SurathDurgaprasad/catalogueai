"""Renders 1080x1080 WhatsApp-shareable product cards (PNG)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

from .assets import hex_to_rgb, load_product_image, mix, pil_font, qr_image, square, whatsapp_link
from .copywriter import money
from .model import Business, Product, ProductCopy

SIZE = 1080


def _wrap(d: ImageDraw.ImageDraw, text: str, font, width: int, max_lines: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if d.textlength(trial, font=font) <= width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(" .,") + "…"
    return lines


def enquiry_text(b: Business, p: Product) -> str:
    return f"Hi {b.name}, I'm interested in {p.name} (code {p.sku}). Is it available?"


def render_card(path: Path, b: Business, p: Product, copy: ProductCopy, images_dir: Path | None) -> None:
    brand = hex_to_rgb(b.brand_colour)
    ink, light = (24, 22, 20), (255, 255, 255)
    card = Image.new("RGB", (SIZE, SIZE), mix(brand, light, .92))
    photo = square(load_product_image(images_dir, p.image_file, p.name, b.brand_colour), 600)
    card.paste(photo, (SIZE - 600, 0))
    d = ImageDraw.Draw(card)
    # left column
    x, y, colw = 56, 64, SIZE - 600 - 90
    d.text((x, y), b.name, fill=brand, font=pil_font(30, True))
    y += 70
    for ln in _wrap(d, copy.headline, pil_font(50, True), colw, 4):
        d.text((x, y), ln, fill=ink, font=pil_font(50, True))
        y += 62
    y += 18
    d.text((x, y), money(p.price, b.currency), fill=brand, font=pil_font(64, True))
    if p.mrp:
        pw = d.textlength(money(p.price, b.currency), font=pil_font(64, True))
        mrp = money(p.mrp, b.currency)
        f = pil_font(30)
        d.text((x + pw + 18, y + 26), mrp, fill=(120, 120, 120), font=f)
        mw = d.textlength(mrp, font=f)
        d.line((x + pw + 18, y + 45, x + pw + 18 + mw, y + 45), fill=(120, 120, 120), width=3)
    y += 84
    sub = " ".join(s for s in (p.unit, f"({p.pack})" if p.pack else "") if s)
    if sub:
        d.text((x, y), sub, fill=(100, 100, 100), font=pil_font(28))
        y += 44
    if p.stock:
        f = pil_font(26, True)
        tw = d.textlength(p.stock, font=f)
        ok = p.stock != "Out of stock"
        d.rounded_rectangle((x, y, x + tw + 36, y + 46), radius=23, fill=brand if ok else (120, 120, 120))
        d.text((x + 18, y + 8), p.stock, fill=light, font=f)
    # bottom band
    band_top = 640
    d.rectangle((0, band_top, SIZE, SIZE), fill=brand)
    by = band_top + 44
    f = pil_font(32)
    for hl in copy.highlights:
        lines = _wrap(d, hl, f, SIZE - 2 * 56 - 300, 2)
        d.ellipse((56, by + 12, 70, by + 26), fill=mix(brand, light, .7))
        for ln in lines:
            d.text((90, by), ln, fill=light, font=f)
            by += 42
        by += 14
    wa = whatsapp_link(b.whatsapp, enquiry_text(b, p))
    if wa:
        q = qr_image(wa, 6).resize((220, 220))
        card.paste(q, (SIZE - 56 - 220, band_top + 50))
        d.text((SIZE - 56 - 220, band_top + 284), "Scan to ask on WhatsApp", fill=light, font=pil_font(20))
    d.text((56, SIZE - 66), f"Code {p.sku}" + (f"  ·  WhatsApp +{b.whatsapp}" if b.whatsapp else ""),
           fill=mix(brand, light, .75), font=pil_font(26))
    card.save(path, optimize=True)
