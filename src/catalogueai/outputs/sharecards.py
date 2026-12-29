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
# Same identity as the PDF and web catalogue: terracotta band, warm ink, brass accent.
INK, MUTED, BRAND, BRASS = (37, 26, 18), (95, 83, 72), (156, 69, 36), (185, 139, 47)
TINT, LINE, ON_BRAND_SOFT = (250, 245, 242), (220, 217, 208), (243, 221, 211)
PHOTO_H, BAND_Y, PAD = 700, 1000, 56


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


def _cover_crop(photo: Image.Image, w: int, h: int) -> Image.Image:
    """Scale the photo to fill w x h and crop the overflow from the centre."""
    scale = max(w / photo.width, h / photo.height)
    resized = photo.resize((max(w, round(photo.width * scale)), max(h, round(photo.height * scale))), Image.LANCZOS)
    left, top = (resized.width - w) // 2, (resized.height - h) // 2
    return resized.crop((left, top, left + w, top + h))


def _fit(draw, text, size, width, bold=False, min_size=20):
    """The largest font size (down to min_size) at which text fits in width."""
    while size > min_size and draw.textlength(text, font=_font(size, bold)) > width:
        size -= 2
    return _font(size, bold)


def build_share_card(product: Product, photos_dir: Path, out: Path, cfg: Config) -> Path:
    url = whatsapp_url(cfg.whatsapp_number, product)
    card = Image.new("RGB", (W, H), TINT)
    d = ImageDraw.Draw(card)
    photo = Image.open(Path(photos_dir) / product.photo).convert("RGB")
    card.paste(_cover_crop(photo, W, PHOTO_H), (0, 0))

    # SKU on a swing tag tied to the photo
    tag_font = _font(30, bold=True)
    tw = d.textlength(product.sku, font=tag_font)
    d.rounded_rectangle((PAD - 8, 48, PAD + tw + 60, 106), radius=29, fill=(255, 255, 255), outline=LINE, width=2)
    d.ellipse((PAD + 8, 70, PAD + 22, 84), fill=BRASS)
    d.text((PAD + 36, 59), product.sku, font=tag_font, fill=INK)

    # name block on the light ground
    text_w = W - 2 * PAD
    d.text((PAD, PHOTO_H + 34), cfg.business_name, font=_fit(d, cfg.business_name, 30, text_w, True), fill=BRAND)
    y = PHOTO_H + 82
    name_font = _font(62, bold=True)
    lines = _wrap(d, product.name, name_font, text_w)
    if len(lines) > 2:  # keep two lines; shrink the second to fit what is left
        lines = [lines[0], " ".join(lines[1:])]
    for i, line in enumerate(lines):
        f = name_font if i == 0 else _fit(d, line, 62, text_w, True)
        d.text((PAD, y), line, font=f, fill=INK)
        y += 72
    meta = f"{product.size}  |  {product.material}"
    d.text((PAD, y + 4), meta, font=_fit(d, meta, 34, text_w), fill=MUTED)

    # terracotta band: price and minimum order, QR code to enquire
    d.rectangle((0, BAND_Y, W, H), fill=BRAND)
    qr_size, qr_x = 240, W - PAD - 240
    price = f"MRP {cfg.currency_label} {money(product.mrp)}"
    left_w = qr_x - PAD - 40
    d.text((PAD, BAND_Y + 52), price, font=_fit(d, price, 64, left_w, True), fill=(255, 255, 255))
    moq = f"Minimum order {product.moq} units"
    d.text((PAD, BAND_Y + 140), moq, font=_fit(d, moq, 34, left_w), fill=ON_BRAND_SOFT)

    qr = qrcode.QRCode(border=2, box_size=10, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(url)
    qr.make(fit=True)
    q = qr.make_image(fill_color=INK, back_color="white").get_image().convert("RGB")
    q = q.resize((qr_size, qr_size), Image.NEAREST)
    d.rounded_rectangle((qr_x - 10, BAND_Y + 26, qr_x + qr_size + 10, BAND_Y + 46 + qr_size), radius=16, fill=(255, 255, 255))
    card.paste(q, (qr_x, BAND_Y + 36))
    label = "Scan to enquire on WhatsApp"
    lf = _fit(d, label, 24, qr_size + 60)
    lw = d.textlength(label, font=lf)
    d.text((min(qr_x + qr_size / 2 - lw / 2, W - 28 - lw), H - 52), label, font=lf, fill=(255, 255, 255))

    meta = PngInfo()
    meta.add_text("wa_url", url)
    meta.add_text("sku", product.sku)
    out.parent.mkdir(parents=True, exist_ok=True)
    card.save(out, "PNG", pnginfo=meta)
    return out


def build_share_cards(products: list[Product], photos_dir, out_dir, cfg: Config) -> list[Path]:
    out_dir = Path(out_dir)
    return [build_share_card(p, Path(photos_dir), out_dir / f"{p.sku.lower()}.png", cfg) for p in products]
