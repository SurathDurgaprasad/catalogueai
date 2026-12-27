"""Reads the seller's workbook and writes a blank template.

Workbook layout (sheet names are case-insensitive):
  Business       two columns: Field | Value
  Products       one row per product, headers in row 1
  Dealer prices  optional: Dealer | SKU | Price
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from .model import Business, Catalogue, DealerPrice, Product

BUSINESS_FIELDS = [
    ("Business name", "name", True),
    ("Tagline", "tagline", False),
    ("Phone", "phone", False),
    ("WhatsApp number", "whatsapp", False),
    ("Email", "email", False),
    ("Address", "address", False),
    ("Catalogue URL", "catalogue_url", False),
    ("Currency", "currency", False),
    ("Brand colour", "brand_colour", False),
    ("Logo file", "logo_file", False),
]

PRODUCT_COLUMNS = [
    # header, attribute, required, width, help
    ("SKU", "sku", True, 12, "Unique code"),
    ("Product name", "name", True, 30, ""),
    ("Category", "category", True, 18, ""),
    ("Price", "price", True, 10, "Selling price, numbers only"),
    ("MRP", "mrp", False, 10, "Optional list price"),
    ("Sold as", "pack", False, 16, "e.g. set of 2"),
    ("Price unit", "unit", False, 14, "e.g. per set"),
    ("Material", "material", False, 22, ""),
    ("Colour", "colour", False, 18, "Use your own colour name"),
    ("Dimensions", "dimensions", False, 22, ""),
    ("Weight", "weight", False, 10, ""),
    ("Features (best first, one per line)", "features", False, 46, "Copy uses the first three"),
    ("Care", "care", False, 24, ""),
    ("Minimum order", "moq", False, 14, ""),
    ("Stock", "stock", False, 14, "In stock / Made to order / Out of stock"),
    ("Image file", "image_file", False, 22, "File name in the images folder"),
]

STOCK_VALUES = ["In stock", "Made to order", "Out of stock"]


@dataclass
class LoadResult:
    catalogue: Catalogue | None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _clean(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def _money(v, label, row, errors, required):
    s = _clean(v).replace(",", "").replace("₹", "").replace("Rs.", "").replace("Rs", "").strip()
    if not s:
        if required:
            errors.append(f"Products row {row}: {label} is missing.")
        return None
    try:
        val = float(s)
    except ValueError:
        errors.append(f"Products row {row}: {label} '{_clean(v)}' is not a number.")
        return None
    if val < 0:
        errors.append(f"Products row {row}: {label} cannot be negative.")
    return val


def _sheet(wb, name):
    for ws in wb.worksheets:
        if ws.title.strip().lower() == name:
            return ws
    return None


def load_catalogue(xlsx: Path, images_dir: Path | None = None) -> LoadResult:
    res = LoadResult(None)
    try:
        wb = load_workbook(xlsx, data_only=True, read_only=True)
    except Exception as exc:  # noqa: BLE001 - surface any openpyxl failure to the user
        res.errors.append(f"Could not open the workbook: {exc}")
        return res

    ws = _sheet(wb, "business")
    if ws is None:
        res.errors.append("The workbook has no 'Business' sheet.")
        return res
    raw = {}
    for r in ws.iter_rows(min_row=1, values_only=True):
        if r and r[0]:
            raw[_clean(r[0]).rstrip(" *").lower()] = _clean(r[1] if len(r) > 1 else "")
    biz_kwargs = {}
    for label, attr, required in BUSINESS_FIELDS:
        val = raw.get(label.lower(), "")
        if required and not val:
            res.errors.append(f"Business sheet: '{label}' is required.")
        if val:
            biz_kwargs[attr] = val
    if biz_kwargs.get("whatsapp"):
        biz_kwargs["whatsapp"] = re.sub(r"\D", "", biz_kwargs["whatsapp"])
    colour = biz_kwargs.get("brand_colour", "")
    if colour and not re.fullmatch(r"#[0-9a-fA-F]{6}", colour):
        res.warnings.append(f"Brand colour '{colour}' is not like #a04a28; using the default.")
        biz_kwargs.pop("brand_colour")
    business = Business(**biz_kwargs) if biz_kwargs.get("name") else None

    ws = _sheet(wb, "products")
    if ws is None:
        res.errors.append("The workbook has no 'Products' sheet.")
        return res
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        res.errors.append("The Products sheet is empty.")
        return res
    header = [_clean(h).lower() for h in rows[0]]
    col_index = {}
    for label, attr, required, _w, _h in PRODUCT_COLUMNS:
        key = label.lower()
        idx = next((i for i, h in enumerate(header) if h == key or h.split(" (")[0] == key.split(" (")[0]), None)
        if idx is None and required:
            res.errors.append(f"Products sheet: column '{label}' is missing.")
        col_index[attr] = idx

    products: list[Product] = []
    seen = set()
    for n, r in enumerate(rows[1:], start=2):
        if not r or all(_clean(c) == "" for c in r):
            continue
        get = lambda a: r[col_index[a]] if col_index.get(a) is not None and col_index[a] < len(r) else None  # noqa: E731
        sku = _clean(get("sku"))
        name = _clean(get("name"))
        if not sku:
            res.errors.append(f"Products row {n}: SKU is missing.")
            continue
        if sku in seen:
            res.errors.append(f"Products row {n}: SKU {sku} appears twice.")
            continue
        seen.add(sku)
        if not name:
            res.errors.append(f"Products row {n}: product name is missing.")
        price = _money(get("price"), "Price", n, res.errors, True)
        mrp = _money(get("mrp"), "MRP", n, res.errors, False)
        if price is not None and mrp is not None and mrp < price:
            res.warnings.append(f"Products row {n}: MRP is below the price, so no saving is shown.")
            mrp = None
        feats = [f.strip(" -•\t") for f in re.split(r"[\n;]", _clean(get("features"))) if f.strip(" -•\t")]
        stock = _clean(get("stock"))
        if stock and stock not in STOCK_VALUES:
            res.warnings.append(f"Products row {n}: stock '{stock}' is not one of {', '.join(STOCK_VALUES)}.")
        image = _clean(get("image_file"))
        if image and images_dir is not None and not (images_dir / image).is_file():
            res.warnings.append(f"Products row {n}: image '{image}' was not found; a placeholder is used.")
            image = ""
        products.append(Product(
            sku=sku, name=name, category=_clean(get("category")) or "Other",
            price=price or 0.0, mrp=mrp, unit=_clean(get("unit")), pack=_clean(get("pack")),
            material=_clean(get("material")), colour=_clean(get("colour")),
            dimensions=_clean(get("dimensions")), weight=_clean(get("weight")),
            features=feats, care=_clean(get("care")), moq=_clean(get("moq")),
            stock=stock, image_file=image, row=n,
        ))
    if not products:
        res.errors.append("The Products sheet has no product rows.")

    dealer_prices: list[DealerPrice] = []
    ws = _sheet(wb, "dealer prices")
    if ws is not None:
        for n, r in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if not r or not _clean(r[0]):
                continue
            dealer, sku = _clean(r[0]), _clean(r[1] if len(r) > 1 else "")
            if sku not in seen:
                res.warnings.append(f"Dealer prices row {n}: SKU '{sku}' is not in Products; skipped.")
                continue
            p = _money(r[2] if len(r) > 2 else None, "Dealer price", n, res.errors, True)
            if p is not None:
                dealer_prices.append(DealerPrice(dealer, sku, p))

    if not res.errors and business:
        res.catalogue = Catalogue(business, products, dealer_prices)
    return res


def write_template(path: Path, business: dict | None = None, products: list[dict] | None = None,
                   dealer_prices: list[tuple] | None = None) -> None:
    """Writes a styled input workbook. With no data it is a blank template."""
    wb = Workbook()
    head_fill = PatternFill("solid", fgColor="2B2D7C")
    head_font = Font(bold=True, color="FFFFFF")

    ws = wb.active
    ws.title = "Business"
    ws.append(["Field", "Value"])
    for label, attr, required, in BUSINESS_FIELDS:
        ws.append([label + (" *" if required else ""), (business or {}).get(attr, "")])
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 60

    wp = wb.create_sheet("Products")
    wp.append([c[0] for c in PRODUCT_COLUMNS])
    for p in products or []:
        row = []
        for _label, attr, *_ in PRODUCT_COLUMNS:
            v = p.get(attr, "")
            row.append("\n".join(v) if isinstance(v, list) else v)
        wp.append(row)
    for i, (_l, _a, _r, width, _h) in enumerate(PRODUCT_COLUMNS, start=1):
        wp.column_dimensions[wp.cell(1, i).column_letter].width = width
    for row in wp.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    for col in ("D", "E"):
        for c in wp[col][1:]:
            c.number_format = "#,##0"
    dv = DataValidation(type="list", formula1='"' + ",".join(STOCK_VALUES) + '"', allow_blank=True)
    wp.add_data_validation(dv)
    dv.add("O2:O1000")
    wp.freeze_panes = "C2"

    wd = wb.create_sheet("Dealer prices")
    wd.append(["Dealer", "SKU", "Price"])
    for d in dealer_prices or []:
        wd.append(list(d))
    for c, w in zip("ABC", (28, 12, 10)):
        wd.column_dimensions[c].width = w

    wh = wb.create_sheet("How to fill")
    wh.append(["Column", "Required", "Notes"])
    for label, _a, required, _w, help_ in PRODUCT_COLUMNS:
        wh.append([label, "Yes" if required else "", help_])
    wh.column_dimensions["A"].width = 36
    wh.column_dimensions["C"].width = 50

    for sheet in wb.worksheets:
        for c in sheet[1]:
            c.fill, c.font = head_fill, head_font
    wb.save(path)
