"""Renders the A4 PDF catalogue and per-dealer price lists with ReportLab."""
from __future__ import annotations

from datetime import date
from itertools import groupby
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from .assets import font_path, hex_to_rgb, load_product_image, mix, qr_image, square, whatsapp_link
from .copywriter import money
from .model import Catalogue, DealerPrice, Product, ProductCopy

W, H = A4
M = 36  # page margin in points
_REG, _BOLD = "CatSans", "CatSans-Bold"


def _fonts():
    if _REG not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(_REG, font_path(False)))
        pdfmetrics.registerFont(TTFont(_BOLD, font_path(True)))


def _rgb(c):
    r, g, b = c if isinstance(c, tuple) else hex_to_rgb(c)
    return r / 255, g / 255, b / 255


class _Doc:
    def __init__(self, path: Path, cat: Catalogue, title: str):
        _fonts()
        self.c = Canvas(str(path), pagesize=A4)
        self.c.setTitle(title)
        self.c.setAuthor(cat.business.name)
        self.c.setCreator("CatalogueAI")
        self.cat = cat
        self.brand = hex_to_rgb(cat.business.brand_colour)
        self.page = 1
        self.fresh = False
        self.footer_ink = (110, 110, 110)

    def text(self, x, y, s, size=10, bold=False, colour=(30, 30, 30), right=False, centre=False):
        c = self.c
        c.setFillColorRGB(*_rgb(colour))
        c.setFont(_BOLD if bold else _REG, size)
        if right:
            c.drawRightString(x, y, s)
        elif centre:
            c.drawCentredString(x, y, s)
        else:
            c.drawString(x, y, s)

    def wrap(self, x, y, s, width, size=9, bold=False, colour=(60, 60, 60), leading=None, max_lines=99):
        leading = leading or size * 1.35
        lines = simpleSplit(s, _BOLD if bold else _REG, size, width)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = lines[-1].rstrip(" .,") + "…"
        for ln in lines:
            self.text(x, y, ln, size, bold, colour)
            y -= leading
        return y

    def footer(self):
        b = self.cat.business
        self.c.setStrokeColorRGB(*_rgb(mix(self.brand, (255, 255, 255), .6)))
        self.c.setLineWidth(.6)
        self.c.line(M, 30, W - M, 30)
        self.text(M, 18, b.name, 8, colour=self.footer_ink)
        contact = " · ".join(x for x in (b.phone, b.email) if x)
        self.text(W / 2, 18, contact, 8, colour=self.footer_ink, centre=True)
        self.text(W - M, 18, str(self.page), 8, colour=self.footer_ink, right=True)

    def next_page(self):
        if self.fresh:
            self.fresh = False
            return
        self.footer()
        self.c.showPage()
        self.page += 1

    def save(self):
        self.footer()
        self.c.save()


def _image(doc: _Doc, images_dir, p: Product, x, y, w, h=None):
    """Draws the product photo centre-cropped to w x h (square when h is None)."""
    h = h or w
    img = load_product_image(images_dir, p.image_file, p.name, doc.cat.business.brand_colour)
    iw, ih = img.size
    target = w / h
    if iw / ih > target:
        nw = int(ih * target)
        img = img.crop(((iw - nw) // 2, 0, (iw - nw) // 2 + nw, ih))
    else:
        nh = int(iw / target)
        img = img.crop((0, (ih - nh) // 2, iw, (ih - nh) // 2 + nh))
    img = img.resize((int(w * 2.5), int(h * 2.5)))
    doc.c.drawImage(ImageReader(img), x, y, w, h)


def _cover(doc: _Doc, images_dir, products: list[Product]):
    c, b = doc.c, doc.cat.business
    edge = H * .40
    c.setFillColorRGB(*_rgb(doc.brand))
    c.rect(0, edge, W, H - edge, stroke=0, fill=1)
    light = (255, 255, 255)
    if b.logo_file and images_dir and (images_dir / b.logo_file).is_file():
        c.drawImage(str(images_dir / b.logo_file), M, H - M - 64, 64, 64, mask="auto")
    picks = products[:4]
    gap = 10
    size = (W - 2 * M - gap * (len(picks) - 1)) / max(len(picks), 1)
    y = edge + size / 2 + 150
    doc.text(M, y, b.name, 36, True, light)
    if b.tagline:
        doc.wrap(M, y - 30, b.tagline, W - 2 * M, 14, colour=mix(doc.brand, light, .85))
    doc.text(M, y - 80, f"Product catalogue · {date.today():%B %Y}", 12, True, light)
    cats = sorted({p.category for p in products})
    doc.text(M, y - 98, f"{len(products)} products in {len(cats)} ranges", 10, colour=mix(doc.brand, light, .75))
    for i, p in enumerate(picks):
        _image(doc, images_dir, p, M + i * (size + gap), edge - size / 2, size)
    y = edge - size / 2 - 44
    doc.text(M, y, "Ranges in this catalogue", 13, True, doc.brand)
    y -= 22
    for cat in cats:
        n = sum(1 for p in products if p.category == cat)
        doc.text(M, y, cat, 11)
        doc.text(W / 2, y, f"{n} products", 11, colour=(110, 110, 110))
        y -= 18


def _product_block(doc: _Doc, images_dir, p: Product, copy: ProductCopy, x, top, w, h):
    c, cur = doc.c, doc.cat.business.currency
    c.setFillColorRGB(*_rgb(mix(doc.brand, (255, 255, 255), .93)))
    c.roundRect(x, top - h, w, h, 8, stroke=0, fill=1)
    pad = 12
    ih = h * .50
    _image(doc, images_dir, p, x + pad, top - pad - ih, w - 2 * pad, ih)
    if p.stock:
        sw = c.stringWidth(p.stock, _BOLD, 8) + 14
        c.setFillColorRGB(*_rgb(doc.brand if p.stock != "Out of stock" else (110, 110, 110)))
        c.roundRect(x + pad + 8, top - pad - 24, sw, 16, 8, stroke=0, fill=1)
        doc.text(x + pad + 15, top - pad - 19, p.stock, 8, True, (255, 255, 255))
    tx, tw = x + pad, w - 2 * pad
    y = top - pad - ih - 20
    price = money(p.price, cur)
    pw = c.stringWidth(price, _BOLD, 14)
    y2 = doc.wrap(tx, y, copy.headline, tw - pw - 14, 12, True, (25, 25, 25), max_lines=2)
    doc.text(x + w - pad, y, price, 14, True, doc.brand, right=True)
    if p.mrp:
        mrp = "MRP " + money(p.mrp, cur)
        aw = c.stringWidth(money(p.mrp, cur), _REG, 8.5)
        doc.text(x + w - pad, y - 13, mrp, 8.5, colour=(130, 130, 130), right=True)
        c.setStrokeColorRGB(.55, .55, .55)
        c.line(x + w - pad - aw, y - 10, x + w - pad, y - 10)
    y = min(y2, y - 13) - 2
    sub = " · ".join(s for s in (f"Code {p.sku}", p.unit, p.pack) if s)
    doc.text(tx, y, sub, 8.5, colour=(110, 110, 110))
    y -= 16
    for hl in copy.highlights:
        c.setFillColorRGB(*_rgb(doc.brand))
        c.circle(tx + 2.5, y + 3, 2, stroke=0, fill=1)
        y = doc.wrap(tx + 10, y, hl, tw - 10, 9.5, colour=(45, 45, 45), max_lines=2) - 3
    y -= 4
    for label, val in [s for s in copy.specs if s[0] in ("Material", "Dimensions")]:
        if y < top - h + 14:
            break
        doc.text(tx, y, label, 8, True, (100, 100, 100))
        y = doc.wrap(tx + 62, y, val, tw - 62, 8, colour=(70, 70, 70), max_lines=1) - 1


def render_catalogue(path: Path, cat: Catalogue, copies: dict[str, ProductCopy], images_dir: Path | None) -> int:
    """Writes the catalogue PDF. Returns its page count."""
    products = [p for p in cat.products if p.sku in copies]
    doc = _Doc(path, cat, f"{cat.business.name} catalogue")
    _cover(doc, images_dir, products)
    per_page, col_w, block_h = 4, (W - 2 * M - 14) / 2, 0
    for category, items in groupby(sorted(products, key=lambda p: (p.category, p.name)), key=lambda p: p.category):
        items = list(items)
        for start in range(0, len(items), per_page):
            doc.next_page()
            doc.c.setFillColorRGB(*_rgb(doc.brand))
            doc.c.rect(0, H - 78, W, 78, stroke=0, fill=1)
            doc.text(M, H - 50, category, 22, True, (255, 255, 255))
            doc.text(W - M, H - 50, f"{len(items)} products", 10, colour=(255, 255, 255), right=True)
            block_h = (H - 78 - 50 - 14) / 2
            for i, p in enumerate(items[start:start + per_page]):
                col, row = i % 2, i // 2
                x = M + col * (col_w + 14)
                top = H - 96 - row * (block_h + 14)
                _product_block(doc, images_dir, p, copies[p.sku], x, top, col_w, block_h)
    _price_list(doc, products, None)
    _contact(doc)
    doc.save()
    return doc.page


def _price_list(doc: _Doc, products: list[Product], dealer: list[DealerPrice] | None, title="Price list"):
    cur = doc.cat.business.currency
    dmap = {d.sku: d.price for d in dealer or []}
    rows = [p for p in sorted(products, key=lambda p: (p.category, p.name)) if dealer is None or p.sku in dmap]
    cols = [("Code", M), ("Product", M + 62), ("Sold as", M + 300), ("List price", W - M - 90)]
    cols.append(("Your price" if dealer else "MRP", W - M))
    y = 0
    for i, p in enumerate(rows):
        if i == 0 or y < 60:
            doc.next_page()
            doc.text(M, H - 60, title, 22, True, doc.brand)
            y = H - 96
            for label, x in cols:
                doc.text(x, y, label, 9, True, (90, 90, 90), right=label in ("List price", "MRP", "Your price"))
            y -= 8
            doc.c.setStrokeColorRGB(*_rgb(doc.brand))
            doc.c.line(M, y, W - M, y)
            y -= 16
        doc.text(cols[0][1], y, p.sku, 9, colour=(90, 90, 90))
        doc.text(cols[1][1], y, p.name[:44], 9.5)
        doc.text(cols[2][1], y, (p.pack or p.unit)[:22], 9, colour=(90, 90, 90))
        doc.text(cols[3][1], y, money(p.price, cur), 9.5, right=True)
        last = money(dmap[p.sku], cur) if dealer else (money(p.mrp, cur) if p.mrp else "")
        doc.text(cols[4][1], y, last, 9.5, bold=bool(dealer), colour=doc.brand if dealer else (30, 30, 30), right=True)
        y -= 7
        doc.c.setStrokeColorRGB(.88, .88, .88)
        doc.c.line(M, y, W - M, y)
        y -= 14
    doc.text(M, y - 10, "Prices as given in the seller's price list. Please check stock before ordering.",
             8, colour=(120, 120, 120))


def _contact(doc: _Doc):
    b = doc.cat.business
    doc.next_page()
    c = doc.c
    c.setFillColorRGB(*_rgb(doc.brand))
    c.rect(0, 0, W, H, stroke=0, fill=1)
    light = (255, 255, 255)
    doc.footer_ink = mix(doc.brand, light, .7)
    doc.text(M, H - 120, "Order or ask a question", 26, True, light)
    y = H - 160
    for label, val in (("Phone", b.phone), ("WhatsApp", f"+{b.whatsapp}" if b.whatsapp else ""),
                       ("Email", b.email), ("Address", b.address)):
        if val:
            doc.text(M, y, label, 10, True, mix(doc.brand, light, .7))
            y = doc.wrap(M + 80, y, val, W - 2 * M - 80, 12, colour=light, leading=16) - 8
    qrs = []
    if b.catalogue_url:
        qrs.append(("Scan for the online catalogue", b.catalogue_url))
    wa = whatsapp_link(b.whatsapp, f"Hi {b.name}, I saw your catalogue and have a question.")
    if wa:
        qrs.append(("Scan to message us on WhatsApp", wa))
    for i, (label, data) in enumerate(qrs):
        x = M + i * 250
        img = qr_image(data, 10)
        c.setFillColorRGB(1, 1, 1)
        c.roundRect(x, 150, 200, 200, 10, stroke=0, fill=1)
        c.drawImage(ImageReader(img), x + 14, 164, 172, 172)
        doc.text(x, 128, label, 10, colour=light)


def render_dealer_price_list(path: Path, cat: Catalogue, dealer: str, products: list[Product]) -> None:
    rows = [d for d in cat.dealer_prices if d.dealer == dealer]
    doc = _Doc(path, cat, f"{cat.business.name} price list for {dealer}")
    doc.fresh = True
    _price_list(doc, products, rows, title=f"Price list for {dealer}")
    doc.text(M, 50, f"Prepared {date.today():%d %B %Y} for {dealer}. Valid until the seller changes it.", 8,
             colour=(120, 120, 120))
    doc.save()
