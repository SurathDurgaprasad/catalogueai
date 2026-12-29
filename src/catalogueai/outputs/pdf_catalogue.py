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

INK = colors.HexColor("#1E2B3A")
STEEL = colors.HexColor("#8C98A4")
STEEL_LIGHT = colors.HexColor("#C9CED3")
PAPER = colors.HexColor("#EEF1F3")
TURMERIC = colors.HexColor("#E0A526")

PAGE_W, PAGE_H = A4
MARGIN = 16 * mm

S_SECTION = ParagraphStyle("section", fontName="Helvetica-Bold", fontSize=26, leading=30, textColor=INK, spaceAfter=2)
S_SECTION_SUB = ParagraphStyle("sectionsub", fontName="Helvetica", fontSize=10, leading=13, textColor=STEEL, spaceAfter=8)
S_SKU = ParagraphStyle("sku", fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=STEEL)
S_NAME = ParagraphStyle("name", fontName="Helvetica-Bold", fontSize=12, leading=14.5, textColor=INK, spaceAfter=2)
S_META = ParagraphStyle("meta", fontName="Helvetica", fontSize=8.5, leading=11, textColor=STEEL)
S_COPY = ParagraphStyle("copy", fontName="Helvetica", fontSize=8.5, leading=11.5, textColor=INK, spaceBefore=3)
S_PRICE = ParagraphStyle("price", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=INK, spaceBefore=4)


def _cover(canvas, doc):
    cfg: Config = doc.cfg
    canvas.saveState()
    canvas.setFillColor(INK)
    canvas.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
    canvas.setFillColor(TURMERIC)
    canvas.rect(MARGIN, PAGE_H * 0.58, 40 * mm, 3 * mm, fill=1, stroke=0)
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica-Bold", 34)
    canvas.drawString(MARGIN, PAGE_H * 0.5, cfg.business_name)
    canvas.setFont("Helvetica", 22)
    canvas.drawString(MARGIN, PAGE_H * 0.5 - 14 * mm, f"Product Catalogue {date.today().year}")
    canvas.setFillColor(STEEL_LIGHT)
    canvas.setFont("Helvetica", 11)
    cats = ", ".join(doc.categories)
    canvas.drawString(MARGIN, PAGE_H * 0.5 - 26 * mm, f"{doc.product_count} products in {len(doc.categories)} categories: {cats}")
    canvas.drawString(MARGIN, MARGIN + 8 * mm, f"Enquiries on WhatsApp {cfg.whatsapp_number}  |  {cfg.contact_email}")
    canvas.setFont("Helvetica", 8)
    canvas.drawString(MARGIN, MARGIN, "Sample catalogue with invented data. Prices in Indian rupees (Rs.).")
    canvas.restoreState()


def _page(canvas, doc):
    cfg: Config = doc.cfg
    canvas.saveState()
    canvas.setStrokeColor(STEEL_LIGHT)
    canvas.line(MARGIN, 12 * mm, PAGE_W - MARGIN, 12 * mm)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(STEEL)
    canvas.drawString(MARGIN, 8 * mm, cfg.business_name)
    canvas.drawRightString(PAGE_W - MARGIN, 8 * mm, f"Page {doc.page}")
    canvas.restoreState()


def _card(p: Product, copy: str, photos_dir: Path, cfg: Config, width: float):
    img_w = 34 * mm
    img = Image(str(photos_dir / p.photo), width=img_w, height=img_w)
    text = [
        Paragraph(escape(p.sku), S_SKU),
        Paragraph(escape(p.name), S_NAME),
        Paragraph(escape(f"{p.size}. {p.material}."), S_META),
        Paragraph(escape(copy), S_COPY),
        Paragraph(f"MRP {cfg.currency_label} {money(p.mrp)}  <font size=8 color='#8C98A4'>MOQ {p.moq} units</font>", S_PRICE),
    ]
    t = Table([[img, text]], colWidths=[img_w + 4 * mm, width - img_w - 4 * mm])
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, -1), colors.white),
        ("BOX", (0, 0), (-1, -1), 0.6, STEEL_LIGHT),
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
        story.append(Paragraph(escape(cat), S_SECTION))
        story.append(Paragraph(f"{len(items)} product{'s' if len(items) != 1 else ''}", S_SECTION_SUB))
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
