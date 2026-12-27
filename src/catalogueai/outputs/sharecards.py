"""WhatsApp QR share cards (PNG, 1080x1350)."""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import quote

import qrcode
from PIL import Image, ImageDraw, ImageFont
from PIL.PngImagePlugin import PngInfo

from ..config import Config
from ..models import Product
from .common import money

W, H = 1080, 1350
INK, STEEL, LEAF, PAPER = (30, 43, 58), (140, 152, 164), (46, 110, 82), (238, 241, 243)


def whatsapp_url(number: str, product: Product) -> str:
    digits = re.sub(r"\D", "", number)
    msg = (f"Hello, I would like to enquire about {product.name} (SKU {product.sku}, "
           f"{product.size}). Please share dealer price and availability.")
    return f"https://wa.me/{digits}?text={quote(msg)}"


def _font(size: int, bold: bool = False):
    names = (["bahnschrift.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"] if bold
             else ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"])
    for n in names:
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _wrap(draw, text, font, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if draw.textlength(trial, font=font) <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def build_share_card(product: Product, photos_dir: Path, out: Path, cfg: Config) -> Path:
    url = whatsapp_url(cfg.whatsapp_number, product)
    card = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(card)
    photo = Image.open(Path(photos_dir) / product.photo).convert("RGB")
    photo.thumbnail((W, 760))
    card.paste(photo, ((W - photo.width) // 2, 0))
    # SKU tag
    tag_font = _font(30, bold=True)
    tw = d.textlength(product.sku, font=tag_font)
    d.rounded_rectangle((48, 48, 48 + tw + 64, 104), radius=10, fill=(201, 206, 211), outline=STEEL, width=2)
    d.ellipse((60, 70, 72, 82), fill=STEEL)
    d.text((84, 58), product.sku, font=tag_font, fill=INK)

    y = 800
    for line in _wrap(d, product.name, _font(64, bold=True), W - 96)[:2]:
        d.text((48, y), line, font=_font(64, bold=True), fill=INK)
        y += 74
    d.text((48, y + 6), f"{product.size}  |  {product.material}", font=_font(34), fill=STEEL)
    d.text((48, y + 70), f"MRP {cfg.currency_label} {money(product.mrp)}", font=_font(58, bold=True), fill=INK)
    d.text((48, y + 142), f"Minimum order {product.moq} units", font=_font(32), fill=INK)

    qr = qrcode.QRCode(border=2, box_size=10, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(url)
    qr.make(fit=True)
    q = qr.make_image(fill_color=INK, back_color="white").get_image().convert("RGB")
    q = q.resize((300, 300), Image.NEAREST)
    card.paste(q, (W - 48 - 300, H - 48 - 300 - 40))
    d.text((W - 48 - 300, H - 78), "Scan to enquire on WhatsApp", font=_font(24), fill=LEAF)
    d.text((48, H - 78), cfg.business_name, font=_font(28, bold=True), fill=STEEL)

    meta = PngInfo()
    meta.add_text("wa_url", url)
    meta.add_text("sku", product.sku)
    out.parent.mkdir(parents=True, exist_ok=True)
    card.save(out, "PNG", pnginfo=meta)
    return out


def build_share_cards(products: list[Product], photos_dir, out_dir, cfg: Config) -> list[Path]:
    out_dir = Path(out_dir)
    return [build_share_card(p, Path(photos_dir), out_dir / f"{p.sku.lower()}.png", cfg) for p in products]
