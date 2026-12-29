"""Generate a made-up sample products.xlsx and drawn product photos.

All businesses, products and numbers here are invented for demonstration.
"""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from PIL import Image, ImageDraw

HEADERS = ["sku", "name", "category", "size", "material", "mrp",
           "dealer_price_gold", "dealer_price_silver", "dealer_price_bronze",
           "moq", "photo", "facts"]

# (sku, name, category, size, material, mrp, gold, silver, bronze, moq, shape, colour, facts)
SAMPLE_PRODUCTS = [
    ("KW-KAD-001", "Deep Kadai with Lid", "Cookware", "26 cm, 3.5 L", "Hard-anodised aluminium",
     1899, 1350, 1450, 1550, 24, "kadai", (70, 74, 82),
     "Riveted handles; Glass lid included; Flat base"),
    ("KW-TAW-002", "Flat Dosa Tawa", "Cookware", "28 cm", "Carbon steel",
     899, 610, 660, 720, 36, "tawa", (52, 54, 58),
     "Induction compatible; Wooden handle; 4 mm thick base"),
    ("KW-FRY-003", "Shallow Fry Pan", "Cookware", "24 cm", "Aluminium with non-stick coating",
     1249, 860, 920, 990, 24, "pan", (40, 40, 44),
     "Non-stick coating; Bakelite handle; Gas stove use"),
    ("KW-PRC-004", "Inner-Lid Pressure Cooker", "Pressure Cookers", "5 L", "Stainless steel",
     2799, 1990, 2120, 2260, 12, "cooker", (182, 188, 196),
     "Inner-lid design; Gasket included; Safety valve"),
    ("KW-PRC-005", "Compact Pressure Cooker", "Pressure Cookers", "3 L", "Aluminium",
     1599, 1120, 1200, 1290, 12, "cooker", (200, 200, 205),
     "Outer-lid design; Gasket included; Weight valve"),
    ("KW-STO-006", "Round Storage Container Set", "Storage", "3 pieces: 500 ml, 1 L, 1.5 L", "Stainless steel",
     999, 690, 740, 800, 48, "container", (190, 196, 204),
     "Airtight lid; Stackable; Set of 3"),
    ("KW-STO-007", "Masala Box with 7 Bowls", "Storage", "20 cm diameter", "Stainless steel",
     749, 510, 550, 600, 48, "masala", (196, 200, 206),
     "7 bowls with spoon; See-through lid"),
    ("KW-STO-008", "Water Bottle", "Storage", "1 L", "Copper",
     1099, 760, 810, 870, 60, "bottle", (184, 115, 51),
     "Screw cap; Hand-wash only"),
    ("KW-SRV-009", "Dinner Plate Set", "Serveware", "6 plates, 28 cm", "Melamine",
     1299, 880, 940, 1010, 24, "plate", (236, 229, 214),
     "Set of 6; Floral rim print"),
    ("KW-SRV-010", "Serving Bowl with Lid", "Serveware", "1.2 L", "Double-wall stainless steel",
     849, 580, 620, 670, 36, "bowl", (176, 182, 190),
     "Double-wall body; Steel lid; Side handles"),
    ("KW-SRV-011", "Tumbler Set", "Serveware", "6 tumblers, 300 ml each", "Brass",
     1499, 1050, 1120, 1200, 24, "tumbler", (196, 160, 72),
     "Set of 6; Hammered finish"),
    ("KW-TLS-012", "Kitchen Ladle Set", "Tools", "3 pieces", "Stainless steel",
     499, 330, 360, 395, 72, "ladle", (170, 176, 184),
     "Hanging loop; Set of 3: ladle, skimmer, turner"),
]

CATEGORY_BG = {
    "Cookware": (246, 228, 210),
    "Pressure Cookers": (222, 232, 226),
    "Storage": (226, 230, 240),
    "Serveware": (244, 236, 222),
    "Tools": (236, 232, 228),
}


def _shade(c, d):
    return tuple(max(0, min(255, x + d)) for x in c)


def draw_photo(shape: str, colour, bg, path: Path, size: int = 800) -> None:
    img = Image.new("RGB", (size, size), bg)
    d = ImageDraw.Draw(img)
    s = size / 800
    S = lambda *xs: [x * s for x in xs]  # noqa: E731
    dark, light = _shade(colour, -40), _shade(colour, 45)
    # soft floor shadow
    d.ellipse(S(170, 600, 630, 660), fill=_shade(bg, -28))
    if shape == "kadai":
        d.chord(S(170, 260, 630, 620), 0, 180, fill=colour, outline=dark, width=int(6 * s))
        d.rectangle(S(170, 430, 630, 445), fill=dark)
        d.ellipse(S(110, 410, 190, 460), outline=dark, width=int(14 * s))
        d.ellipse(S(610, 410, 690, 460), outline=dark, width=int(14 * s))
        d.chord(S(200, 330, 600, 520), 180, 360, fill=(210, 225, 232), outline=dark, width=int(5 * s))
        d.ellipse(S(375, 315, 425, 345), fill=dark)
    elif shape in ("tawa", "pan"):
        d.ellipse(S(140, 380, 560, 560), fill=colour, outline=dark, width=int(6 * s))
        d.ellipse(S(175, 400, 525, 535), fill=light if shape == "tawa" else _shade(colour, 15))
        handle = (150, 100, 60) if shape == "tawa" else (30, 30, 30)
        d.rounded_rectangle(S(540, 445, 720, 485), radius=int(18 * s), fill=handle)
    elif shape == "cooker":
        d.rounded_rectangle(S(230, 330, 570, 610), radius=int(40 * s), fill=colour, outline=dark, width=int(6 * s))
        d.ellipse(S(220, 300, 580, 370), fill=light, outline=dark, width=int(5 * s))
        d.rounded_rectangle(S(560, 315, 740, 350), radius=int(15 * s), fill=(30, 30, 30))
        d.rectangle(S(388, 250, 412, 305), fill=(30, 30, 30))
        d.ellipse(S(375, 235, 425, 265), fill=(30, 30, 30))
    elif shape == "container":
        for i, (w, h) in enumerate([(320, 150), (260, 120), (200, 95)]):
            x0 = 400 - w / 2
            y1 = 620 - sum([150, 120, 95][:i]) - i * 10
            d.rounded_rectangle(S(x0, y1 - h, x0 + w, y1), radius=int(16 * s), fill=_shade(colour, -i * 10), outline=dark, width=int(4 * s))
            d.rectangle(S(x0 - 8, y1 - h - 4, x0 + w + 8, y1 - h + 14), fill=dark)
    elif shape == "masala":
        d.ellipse(S(160, 300, 640, 620), fill=colour, outline=dark, width=int(6 * s))
        pts = [(400, 460)] + [(400 + 150 * c, 460 + 100 * t) for c, t in
                              [(1, 0), (0.5, 0.87), (-0.5, 0.87), (-1, 0), (-0.5, -0.87), (0.5, -0.87)]]
        spice = [(200, 60, 30), (230, 170, 40), (120, 70, 40), (90, 120, 50), (180, 40, 40), (220, 120, 40), (110, 60, 30)]
        for (x, y), c in zip(pts, spice):
            d.ellipse(S(x - 55, y - 38, x + 55, y + 38), fill=light, outline=dark, width=int(3 * s))
            d.ellipse(S(x - 42, y - 28, x + 42, y + 28), fill=c)
    elif shape == "bottle":
        d.rounded_rectangle(S(320, 250, 480, 620), radius=int(50 * s), fill=colour, outline=dark, width=int(6 * s))
        d.rectangle(S(360, 200, 440, 255), fill=dark)
        d.rounded_rectangle(S(350, 170, 450, 210), radius=int(10 * s), fill=_shade(colour, -60))
        d.line(S(345, 300, 345, 560), fill=light, width=int(10 * s))
    elif shape == "plate":
        for i in range(3):
            o = i * 18
            d.ellipse(S(150 + o, 380 - o, 650 - o, 600 - o), fill=colour, outline=_shade(colour, -50), width=int(4 * s))
        d.ellipse(S(220, 395, 580, 545), outline=(200, 90, 110), width=int(8 * s))
    elif shape == "bowl":
        d.chord(S(220, 320, 580, 620), 0, 180, fill=colour, outline=dark, width=int(6 * s))
        d.ellipse(S(220, 430, 580, 510), fill=light, outline=dark, width=int(5 * s))
        d.chord(S(240, 380, 560, 500), 180, 360, fill=_shade(colour, 20), outline=dark, width=int(4 * s))
        d.ellipse(S(380, 365, 420, 390), fill=dark)
    elif shape == "tumbler":
        for i, x in enumerate([230, 400, 570]):
            d.polygon(S(x - 70, 330 + (i % 2) * 20, x + 70, 330 + (i % 2) * 20, x + 55, 610, x - 55, 610), fill=colour, outline=dark)
            d.ellipse(S(x - 70, 318 + (i % 2) * 20, x + 70, 344 + (i % 2) * 20), fill=light, outline=dark)
    elif shape == "ladle":
        for i, x in enumerate([260, 400, 540]):
            d.rectangle(S(x - 9, 170, x + 9, 470), fill=colour, outline=dark)
            if i == 0:
                d.chord(S(x - 75, 420, x + 75, 570), 0, 180, fill=colour, outline=dark, width=int(4 * s))
            elif i == 1:
                d.ellipse(S(x - 70, 460, x + 70, 580), fill=colour, outline=dark, width=int(4 * s))
                for hx in (-30, 0, 30):
                    for hy in (495, 525, 555):
                        d.ellipse(S(x + hx - 6, hy - 6, x + hx + 6, hy + 6), fill=dark)
            else:
                d.rounded_rectangle(S(x - 60, 465, x + 60, 575), radius=int(12 * s), fill=colour, outline=dark, width=int(4 * s))
            d.ellipse(S(x - 14, 150, x + 14, 178), outline=dark, width=int(5 * s))
    img.save(path, "PNG")


def generate_sample(dest: str | Path, with_errors: bool = False) -> tuple[Path, Path]:
    """Write dest/products.xlsx and dest/photos/*.png. Returns (xlsx, photos_dir).

    with_errors=True writes a sheet seeded with validation problems for demos.
    """
    dest = Path(dest)
    photos = dest / "photos"
    photos.mkdir(parents=True, exist_ok=True)

    rows = []
    for (sku, name, cat, size, mat, mrp, g, si, b, moq, shape, colour, facts) in SAMPLE_PRODUCTS:
        photo = f"{sku.lower()}.png"
        draw_photo(shape, colour, CATEGORY_BG[cat], photos / photo)
        rows.append([sku, name, cat, size, mat, mrp, g, si, b, moq, photo, facts])

    if with_errors:
        rows[1][10] = "kw-taw-002-missing.png"   # row 3: missing photo
        rows[3][0] = rows[2][0]                    # row 5: duplicate SKU of row 4
        rows[5][8] = rows[5][5] + 100              # row 7: bronze price above MRP
        rows[7][1] = None                          # row 9: blank name

    xlsx = dest / "products.xlsx"
    _write_workbook(rows, xlsx)
    return xlsx, photos


def _write_workbook(rows: list[list], path: Path) -> Path:
    """Products sheet (header in row 1) plus a 'How to fill' guide sheet."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Products"
    bold = Font(name="Arial", bold=True, color="FFFFFF")
    for c, h in enumerate(HEADERS, start=1):
        cell = ws.cell(row=1, column=c, value=h)
        cell.font = bold
        cell.fill = PatternFill("solid", fgColor="2F3B33")
    for r, values in enumerate(rows, start=2):
        for c, v in enumerate(values, start=1):
            ws.cell(row=r, column=c, value=v).font = Font(name="Arial", color="0000FF")
    ws["L1"].comment = Comment("Semicolon-separated facts. Generated copy may only restate these.", "catalogueai")
    for col, w in zip("ABCDEFGHIJKL", [13, 30, 18, 26, 30, 9, 11, 11, 11, 7, 20, 55]):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"

    guide = wb.create_sheet("How to fill")
    lines = [
        "How to fill the Products sheet (sample data is invented)",
        "One product per row on the 'Products' sheet. Header row must stay as row 1.",
        "Required: sku, name, category, size, material, mrp, moq, photo, and every dealer_price_<tier> column.",
        "dealer_price_<tier>: add or rename tier columns freely (e.g. dealer_price_platinum). Each must be <= mrp.",
        "moq: whole number of units, at least 1.",
        "photo: file name inside the photos/ folder, e.g. kw-kad-001.png.",
        "facts: semicolon-separated facts. Generated copy may ONLY restate facts in this row.",
        "Example row: KW-KAD-001 | Deep Kadai with Lid | Cookware | 26 cm, 3.5 L | Hard-anodised aluminium | 1899 | 1350 | 1450 | 1550 | 24 | kw-kad-001.png | Riveted handles; Glass lid included",
    ]
    for i, line in enumerate(lines, start=1):
        cell = guide.cell(row=i, column=1, value=line)
        cell.font = Font(name="Arial", bold=(i == 1))
        cell.alignment = Alignment(wrap_text=False)
    guide.column_dimensions["A"].width = 120

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def write_template(path: str | Path) -> Path:
    """A blank input workbook: the header row and the 'How to fill' sheet, no products."""
    return _write_workbook([], Path(path))
