"""Dealer price lists, one per tier, as xlsx and PDF."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..config import Config
from ..models import Product
from .common import money

HEADERS = ["SKU", "Product", "Category", "Size", "MOQ", "MRP (Rs.)"]


def _tiers(products: list[Product]) -> list[str]:
    names: list[str] = []
    for p in products:
        for t in p.tiers:
            if t not in names:
                names.append(t)
    return names


def _sorted(products):
    return sorted(products, key=lambda p: (p.category.lower(), p.sku))


def build_tier_xlsx(products, tier: str, out: Path, cfg: Config) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = f"{tier} price list"[:31]
    arial = lambda **kw: Font(name="Arial", **kw)  # noqa: E731
    ws["A1"] = f"{cfg.business_name}: {tier} dealer price list"
    ws["A1"].font = arial(bold=True, size=14)
    ws["A2"] = (f"Prices from the product sheet; Discount vs MRP is a formula (1 - price / MRP). "
                f"Generated {date.today().isoformat()}. Contact {cfg.whatsapp_number}, {cfg.contact_email}.")
    ws["A2"].font = arial(italic=True, size=9, color="555555")
    hr = 4
    headers = HEADERS + [f"{tier} price (Rs.)", "Discount vs MRP"]
    thin = Side(style="thin", color="C9CED3")
    for c, h in enumerate(headers, start=1):
        cell = ws.cell(hr, c, h)
        cell.font = arial(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1E2B3A")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for i, p in enumerate(_sorted(products)):
        r = hr + 1 + i
        values = [p.sku, p.name, p.category, p.size, p.moq, p.mrp, p.tiers.get(tier, 0.0),
                  f"=IF(F{r}=0,0,1-G{r}/F{r})"]
        for c, v in enumerate(values, start=1):
            cell = ws.cell(r, c, v)
            cell.font = arial()
            cell.border = Border(bottom=thin)
        ws.cell(r, 6).number_format = "#,##0"
        ws.cell(r, 7).number_format = "#,##0"
        ws.cell(r, 8).number_format = "0.0%"
    for col, w in zip("ABCDEFGH", [13, 32, 18, 26, 7, 11, 14, 14]):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = ws.cell(hr + 1, 1)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out


def build_tier_pdf(products, tier: str, out: Path, cfg: Config) -> Path:
    styles = getSampleStyleSheet()
    out.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(out), pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=14 * mm, bottomMargin=14 * mm,
                            title=f"{tier} dealer price list", author=cfg.business_name)
    small = styles["BodyText"].clone("small", fontSize=8.5, leading=10.5)
    data = [HEADERS + [f"{tier} price (Rs.)", "Discount vs MRP"]]
    for p in _sorted(products):
        price = p.tiers.get(tier, 0.0)
        disc = 0 if not p.mrp else 1 - price / p.mrp
        data.append([p.sku, Paragraph(p.name, small), p.category, Paragraph(p.size, small), str(p.moq),
                     money(p.mrp), money(price), f"{disc:.1%}"])
    t = Table(data, repeatRows=1, colWidths=[28 * mm, 58 * mm, 34 * mm, 50 * mm, 16 * mm, 24 * mm, 30 * mm, 28 * mm], hAlign="LEFT")
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E2B3A")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("ALIGN", (4, 1), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EEF1F3")]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#C9CED3")),
    ]))
    story = [Paragraph(f"{cfg.business_name}: {tier} dealer price list", styles["Title"]),
             Paragraph(f"Generated {date.today().isoformat()}. Enquiries: WhatsApp {cfg.whatsapp_number}, "
                       f"{cfg.contact_email}. Confidential to {tier} tier dealers.", styles["BodyText"]),
             Spacer(1, 6 * mm), t]
    doc.build(story)
    return out


def build_price_lists(products: list[Product], out_dir, cfg: Config) -> list[Path]:
    out_dir = Path(out_dir)
    paths = []
    for tier in _tiers(products):
        slug = tier.lower().replace(" ", "-")
        paths.append(build_tier_xlsx(products, tier, out_dir / f"price-list-{slug}.xlsx", cfg))
        paths.append(build_tier_pdf(products, tier, out_dir / f"price-list-{slug}.pdf", cfg))
    return paths
