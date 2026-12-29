"""PDF catalogue: cover, one section per category, product cards with photos."""
from __future__ import annotations

from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (Image, KeepTogether, NextPageTemplate, PageBreak, PageTemplate,
                                Paragraph, Spacer, Table, TableStyle, BaseDocTemplate, Frame)

from ..config import Config
from ..models import Product
from .common import by_category, money

# Same identity as the web catalogue: terracotta brand band, warm ink, brass accent.
INK = colors.HexColor("#251A12")
MUTED = colors.HexColor("#5F5348")
LINE = colors.HexColor("#DCD9D0")
GROUND = colors.HexColor("#F5F5F1")
CARD = colors.HexColor("#FAF5F2")       # brand at 6% on white
BRAND = colors.HexColor("#9C4524")
BRASS = colors.HexColor("#B98B2F")
ON_BRAND_SOFT = colors.HexColor("#F3DDD3")

PAGE_W, PAGE_H = A4
MARGIN = 16 * mm

S_SECTION = ParagraphStyle("section", fontName="Helvetica-Bold", fontSize=24, leading=28, textColor=colors.white)
S_SECTION_SUB = ParagraphStyle("sectionsub", fontName="Helvetica", fontSize=10, leading=13, textColor=ON_BRAND_SOFT,
                               alignment=2)
S_SKU = ParagraphStyle("sku", fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=MUTED)
S_NAME = ParagraphStyle("name", fontName="Helvetica-Bold", fontSize=12, leading=14.5, textColor=INK, spaceAfter=2)
S_META = ParagraphStyle("meta", fontName="Helvetica", fontSize=8.5, leading=11, textColor=MUTED)
S_COPY = ParagraphStyle("copy", fontName="Helvetica", fontSize=8.5, leading=11.5, textColor=INK, spaceBefore=3)
S_PRICE = ParagraphStyle("price", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=BRAND, spaceBefore=4)


def _cover(canvas, doc):
    cfg: Config = doc.cfg
    canvas.saveState()
    canvas.setFillColor(GROUND)
    canvas.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
    band_y = PAGE_H * 0.40
    canvas.setFillColor(BRAND)
    canvas.rect(0, band_y, PAGE_W, PAGE_H - band_y, fill=1, stroke=0)
    # mark: three fanned pages, as on the web pages
    for dx, col, rot in ((0, "#2C3E8F", -14), (4, "#F5F5F1", -2), (8, BRASS, 12)):
        canvas.saveState()
        canvas.translate(MARGIN + dx * mm, PAGE_H - MARGIN - 16 * mm)
        canvas.rotate(rot)
        canvas.setFillColor(colors.HexColor(col) if isinstance(col, str) else col)
        canvas.roundRect(0, 0, 7 * mm, 11 * mm, 1 * mm, fill=1, stroke=0)
        canvas.restoreState()
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica-Bold", 34)
    canvas.drawString(MARGIN, PAGE_H * 0.66, cfg.business_name)
    canvas.setFont("Helvetica", 22)
    canvas.drawString(MARGIN, PAGE_H * 0.66 - 14 * mm, f"Product Catalogue {date.today().year}")
    canvas.setFillColor(ON_BRAND_SOFT)
    canvas.setFont("Helvetica", 11)
    canvas.drawString(MARGIN, PAGE_H * 0.66 - 24 * mm,
                      f"{doc.product_count} products in {len(doc.categories)} categories")
    # photo strip straddling the band edge: one product from each category, up to four
    photos = doc.cover_photos[:4]
    if photos:
        gap = 4 * mm
        tile = (PAGE_W - 2 * MARGIN - gap * 3) / 4
        y = band_y - tile * 0.45
        for i, path in enumerate(photos):
            canvas.drawImage(str(path), MARGIN + i * (tile + gap), y, tile, tile, preserveAspectRatio=True, anchor="c")
        list_top = y - 12 * mm
    else:
        list_top = band_y - 14 * mm
    canvas.setFillColor(BRAND)
    canvas.setFont("Helvetica-Bold", 13)
    canvas.drawString(MARGIN, list_top, "Categories in this catalogue")
    canvas.setFont("Helvetica", 10.5)
    y = list_top - 7 * mm
    for i, (cat, n) in enumerate(doc.category_counts):
        if y < MARGIN + 22 * mm:
            canvas.setFillColor(MUTED)
            canvas.drawString(MARGIN, y, f"and {len(doc.category_counts) - i} more")
            break
        canvas.setFillColor(INK)
        canvas.drawString(MARGIN, y, cat)
        canvas.setFillColor(MUTED)
        canvas.drawString(MARGIN + 80 * mm, y, f"{n} product{'s' if n != 1 else ''}")
        y -= 6 * mm
    canvas.setStrokeColor(LINE)
    canvas.line(MARGIN, MARGIN + 13 * mm, PAGE_W - MARGIN, MARGIN + 13 * mm)
    canvas.setFillColor(INK)
    canvas.setFont("Helvetica", 11)
    canvas.drawString(MARGIN, MARGIN + 6 * mm, f"Enquiries on WhatsApp {cfg.whatsapp_number}  |  {cfg.contact_email}")
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(MARGIN, MARGIN, "Sample catalogue with invented data. Prices in Indian rupees (Rs.).")
    canvas.restoreState()


def _page(canvas, doc):
    cfg: Config = doc.cfg
    canvas.saveState()
    canvas.setStrokeColor(LINE)
    canvas.line(MARGIN, 12 * mm, PAGE_W - MARGIN, 12 * mm)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(MARGIN, 8 * mm, cfg.business_name)
    canvas.drawCentredString(PAGE_W / 2, 8 * mm, f"WhatsApp {cfg.whatsapp_number}  |  {cfg.contact_email}")
    canvas.drawRightString(PAGE_W - MARGIN, 8 * mm, f"Page {doc.page}")
    canvas.restoreState()


def _section_head(cat: str, n: int, width: float):
    t = Table([[Paragraph(escape(cat), S_SECTION),
                Paragraph(f"{n} product{'s' if n != 1 else ''}", S_SECTION_SUB)]],
              colWidths=[width * 0.7, width * 0.3])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), BRAND),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5 * mm),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5 * mm),
        ("TOPPADDING", (0, 0), (-1, -1), 4 * mm),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5 * mm),
        ("ROUNDEDCORNERS", [3, 3, 3, 3]),
    ]))
    return t


def _card(p: Product, copy: str, photos_dir: Path, cfg: Config, width: float):
    img_w = 34 * mm
    img = Image(str(photos_dir / p.photo), width=img_w, height=img_w)
    text = [
        Paragraph(escape(p.sku), S_SKU),
        Paragraph(escape(p.name), S_NAME),
        Paragraph(escape(f"{p.size}. {p.material}."), S_META),
        Paragraph(escape(copy), S_COPY),
        Paragraph(f"MRP {cfg.currency_label} {money(p.mrp)}  <font size=8 color='#5F5348'>MOQ {p.moq} units</font>", S_PRICE),
    ]
    t = Table([[img, text]], colWidths=[img_w + 4 * mm, width - img_w - 4 * mm])
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, -1), CARD),
        ("BOX", (0, 0), (-1, -1), 0.6, LINE),
        ("ROUNDEDCORNERS", [4, 4, 4, 4]),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


def build_pdf_catalogue(products: list[Product], copies: dict, photos_dir, out, cfg: Config) -> Path:
    out, photos_dir = Path(out), Path(photos_dir)
    out.parent.mkdir(parents=True, exist_ok=True)
    groups = by_category(products)
    doc = BaseDocTemplate(str(out), pagesize=A4, title=f"{cfg.business_name} Product Catalogue",
                          author=cfg.business_name, leftMargin=MARGIN, rightMargin=MARGIN,
                          topMargin=MARGIN, bottomMargin=18 * mm)
    doc.cfg = cfg
    doc.categories = [c for c, _ in groups]
    doc.category_counts = [(c, len(items)) for c, items in groups]
    doc.cover_photos = [photos_dir / items[0].photo for _, items in groups]
    doc.product_count = len(products)
    frame = Frame(MARGIN, 18 * mm, PAGE_W - 2 * MARGIN, PAGE_H - MARGIN - 18 * mm, id="body")
    doc.addPageTemplates([PageTemplate("cover", frames=[frame], onPage=_cover),
                          PageTemplate("body", frames=[frame], onPage=_page)])
    usable = PAGE_W - 2 * MARGIN
    col_w = (usable - 6 * mm) / 2
    story = [NextPageTemplate("body"), Spacer(1, 1), PageBreak()]
    for i, (cat, items) in enumerate(groups):
        if i:
            story.append(PageBreak())
        story.append(_section_head(cat, len(items), usable))
        story.append(Spacer(1, 6 * mm))
        cards = [_card(p, copies[p.sku].text if p.sku in copies else "", photos_dir, cfg, col_w) for p in items]
        rows = [cards[j:j + 2] + [""] * (2 - len(cards[j:j + 2])) for j in range(0, len(cards), 2)]
        for row in rows:
            grid = Table([row], colWidths=[col_w + 6 * mm, col_w])
            grid.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                      ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                      ("RIGHTPADDING", (0, 0), (0, -1), 6 * mm),
                                      ("BOTTOMPADDING", (0, 0), (-1, -1), 6 * mm)]))
            story.append(KeepTogether(grid))
    doc.build(story)
    return out
