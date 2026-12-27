"""Renders the interactive catalogue page: one static HTML file plus an img/ folder.

The page needs no server: search, filters, product details and the enquiry list run
in the browser. The enquiry form prepares a WhatsApp message and an email text for
the buyer to send themselves, so no buyer data is collected by the page.
"""
from __future__ import annotations

import html
import json
from dataclasses import asdict
from pathlib import Path

from .assets import load_product_image, square, whatsapp_link
from .cards import enquiry_text
from .copywriter import money
from .model import Catalogue, ProductCopy

TEMPLATE = Path(__file__).with_name("site_template.html")


def render_site(out_dir: Path, cat: Catalogue, copies: dict[str, ProductCopy], images_dir: Path | None,
                *, pdf_name: str = "", embed: bool = False) -> Path:
    """Writes index.html (and img/ unless embed). Returns the HTML path."""
    out_dir.mkdir(parents=True, exist_ok=True)
    img_dir = out_dir / "img"
    b = cat.business
    items = []
    for p in cat.products:
        if p.sku not in copies:
            continue
        c = copies[p.sku]
        img = square(load_product_image(images_dir, p.image_file, p.name, b.brand_colour), 640)
        fname = f"{p.sku}.jpg"
        if not embed:
            img_dir.mkdir(exist_ok=True)
            img.save(img_dir / fname, "JPEG", quality=84, optimize=True)
            src = f"img/{fname}"
        else:
            import base64, io
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=80, optimize=True)
            src = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        items.append({
            "sku": p.sku, "name": c.headline, "category": p.category,
            "price": p.price, "priceText": money(p.price, b.currency),
            "mrpText": money(p.mrp, b.currency) if p.mrp else "",
            "unit": p.unit, "pack": p.pack, "stock": p.stock,
            "summary": c.summary, "highlights": c.highlights,
            "specs": [list(s) for s in c.specs], "img": src,
            "wa": whatsapp_link(b.whatsapp, enquiry_text(b, p)),
        })
    business = {k: v for k, v in asdict(b).items() if k != "logo_file"}
    data = json.dumps({"business": business, "products": items, "pdf": pdf_name}, ensure_ascii=False)
    data = data.replace("</", "<\\/")
    page = TEMPLATE.read_text("utf-8")
    page = (page.replace("{{TITLE}}", html.escape(f"{b.name} catalogue"))
                .replace("{{BRAND}}", b.brand_colour)
                .replace("{{NAME}}", html.escape(b.name))
                .replace("{{TAGLINE}}", html.escape(b.tagline))
                .replace("{{DATA}}", data))
    out = out_dir / "index.html"
    out.write_text(page, "utf-8")
    return out
