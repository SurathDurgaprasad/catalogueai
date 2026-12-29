"""Read products.xlsx into rows (keeping Excel row numbers) and Products."""
from __future__ import annotations

from pathlib import Path

import openpyxl

from .models import Product, RawRow

SHEET_NAME = "Products"
TIER_PREFIX = "dealer_price_"
REQUIRED_FIELDS = ("sku", "name", "category", "size", "material", "mrp", "moq", "photo")
TEXT_FIELDS = ("sku", "name", "category", "size", "material", "photo", "facts")


def _norm_header(h) -> str:
    return str(h or "").strip().lower().replace(" ", "_")


def load_rows(xlsx: str | Path) -> list[RawRow]:
    wb = openpyxl.load_workbook(xlsx, data_only=True, read_only=True)
    ws = wb[SHEET_NAME] if SHEET_NAME in wb.sheetnames else wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    if not rows:
        return []
    headers = [_norm_header(h) for h in rows[0]]
    out: list[RawRow] = []
    for idx, values in enumerate(rows[1:], start=2):
        if values is None or all(v is None or str(v).strip() == "" for v in values):
            continue
        out.append(RawRow(row=idx, values={h: v for h, v in zip(headers, values) if h}))
    return out


def tier_columns(row: RawRow) -> list[str]:
    return [k for k in row.values if k.startswith(TIER_PREFIX)]


def tier_name(column: str) -> str:
    return column[len(TIER_PREFIX):].replace("_", " ").title()


def is_blank(v) -> bool:
    return v is None or (isinstance(v, str) and v.strip() == "")


def to_number(v) -> float | None:
    if isinstance(v, bool) or is_blank(v):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", "").strip())
    except ValueError:
        return None


def _text(v) -> str:
    return "" if is_blank(v) else str(v).strip()


def to_product(r: RawRow) -> Product:
    v = r.values
    facts = [f.strip() for f in _text(v.get("facts")).split(";") if f.strip()]
    return Product(
        sku=_text(v.get("sku")),
        name=_text(v.get("name")),
        category=_text(v.get("category")),
        size=_text(v.get("size")),
        material=_text(v.get("material")),
        mrp=to_number(v.get("mrp")) or 0.0,
        tiers={tier_name(c): to_number(v.get(c)) or 0.0 for c in tier_columns(r)},
        moq=int(to_number(v.get("moq")) or 0),
        photo=_text(v.get("photo")),
        facts=facts,
        row=r.row,
    )


def to_products(rows: list[RawRow]) -> list[Product]:
    return [to_product(r) for r in rows]
