"""Static web catalogue: index.html + styles.css + app.js + images. No server needed."""
from __future__ import annotations

import json
import shutil
from datetime import date
from html import escape
from importlib import resources
from pathlib import Path

from ..config import Config
from ..models import Product
from .common import by_category, money
from .sharecards import whatsapp_url


def _card(p: Product, copy: str, cfg: Config) -> str:
    search = " ".join([p.sku, p.name, p.category, p.size, p.material, copy]).lower()
    url = whatsapp_url(cfg.whatsapp_number, p)
    return f"""
      <article class="product" data-category="{escape(p.category)}" data-search="{escape(search)}">
        <div class="photo"><img src="images/{escape(p.photo)}" alt="{escape(p.name)}" loading="lazy" width="400" height="400"></div>
        <div class="body">
          <p class="tag"><span class="rivet" aria-hidden="true"></span>{escape(p.sku)}</p>
          <h3>{escape(p.name)}</h3>
          <p class="spec">{escape(p.size)}<br>{escape(p.material)}</p>
          <p class="copy">{escape(copy)}</p>
          <dl class="terms">
            <div><dt>MRP</dt><dd>&#8377;{money(p.mrp)}</dd></div>
            <div><dt>Minimum order</dt><dd>{p.moq} units</dd></div>
          </dl>
          <a class="enquire" href="{escape(url)}" target="_blank" rel="noopener">Enquire on WhatsApp</a>
        </div>
      </article>"""


def build_web_catalogue(products: list[Product], copies: dict, photos_dir, out_dir, cfg: Config) -> Path:
    out_dir, photos_dir = Path(out_dir), Path(photos_dir)
    (out_dir / "images").mkdir(parents=True, exist_ok=True)
    for p in products:
        shutil.copy2(photos_dir / p.photo, out_dir / "images" / p.photo)
    assets = resources.files("catalogueai") / "web_assets"
    for name in ("styles.css", "app.js"):
        (out_dir / name).write_text((assets / name).read_text(encoding="utf-8"), encoding="utf-8")

    groups = by_category(products)
    copy_of = {p.sku: (copies[p.sku].text if p.sku in copies else "") for p in products}
    data = {
        "categories": [c for c, _ in groups],
        "products": [{"sku": p.sku, "name": p.name, "category": p.category, "image": f"images/{p.photo}",
                      "whatsapp": whatsapp_url(cfg.whatsapp_number, p)} for p in products],
    }
    data_json = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    tabs = ['<button type="button" class="tab" aria-pressed="true" data-filter="">All <span>{}</span></button>'.format(len(products))]
    tabs += [f'<button type="button" class="tab" aria-pressed="false" data-filter="{escape(c)}">{escape(c)} <span>{len(items)}</span></button>'
             for c, items in groups]
    sections = "\n".join(
        f'<section class="category" data-category="{escape(c)}" aria-labelledby="cat-{i}">'
        f'<h2 id="cat-{i}">{escape(c)}</h2><div class="grid">'
        + "".join(_card(p, copy_of[p.sku], cfg) for p in items) + "</div></section>"
        for i, (c, items) in enumerate(groups))
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(cfg.business_name)} product catalogue</title>
<link rel="stylesheet" href="styles.css">
</head>
<body>
<header class="masthead">
  <div class="wrap">
    <h1>{escape(cfg.business_name)}</h1>
    <p class="lede">Dealer catalogue, {date.today().year}. {len(products)} products. Search or pick a category, then enquire on WhatsApp for dealer prices.</p>
    <div class="controls">
      <label class="search"><span class="visually-hidden">Search products</span>
        <input id="q" type="search" placeholder="Search by name, SKU, size or material" autocomplete="off">
      </label>
      <div class="tabs" role="group" aria-label="Filter by category">{''.join(tabs)}</div>
    </div>
  </div>
</header>
<main class="wrap">
  <p id="status" class="status" role="status" aria-live="polite">Showing all {len(products)} products</p>
  {sections}
  <div id="empty" class="empty" hidden>
    <p>No products match your search.</p>
    <button type="button" id="reset" class="reset">Clear search and filters</button>
  </div>
</main>
<footer class="wrap foot">
  <p>WhatsApp {escape(cfg.whatsapp_number)}. Email {escape(cfg.contact_email)}. Prices are MRP in Indian rupees; dealer prices are shared on enquiry.</p>
</footer>
<script id="catalogue-data" type="application/json">{data_json}</script>
<script src="app.js"></script>
</body>
</html>
"""
    (out_dir / "index.html").write_text(html, encoding="utf-8")
    return out_dir / "index.html"
