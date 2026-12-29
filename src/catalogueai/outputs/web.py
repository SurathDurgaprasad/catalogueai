"""Static web catalogue: index.html + styles.css + app.js + images. No server needed."""
from __future__ import annotations

import json
import re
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
      <article class="product" data-category="{escape(p.category)}" data-search="{escape(search)}" data-sku="{escape(p.sku)}">
        <div class="photo"><img src="images/{escape(p.photo)}" alt="{escape(p.name)}" loading="lazy" width="400" height="400"></div>
        <div class="body">
          <p class="tag"><span class="rivet" aria-hidden="true"></span><span class="visually-hidden">Code </span>{escape(p.sku)}</p>
          <h3>{escape(p.name)}</h3>
          <p class="spec">{escape(p.size)}<br>{escape(p.material)}</p>
          <p class="copy">{escape(copy)}</p>
          <dl class="terms">
            <div><dt>MRP</dt><dd>&#8377;{money(p.mrp)}</dd></div>
            <div><dt>Minimum order</dt><dd>{p.moq} units</dd></div>
          </dl>
          <div class="acts">
            <a class="enquire" href="{escape(url)}" target="_blank" rel="noopener">Enquire on WhatsApp</a>
            <button type="button" class="add" data-add="{escape(p.sku)}" aria-pressed="false" hidden>Add to enquiry list</button>
          </div>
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
        "business": cfg.business_name,
        "whatsapp": re.sub(r"\D", "", cfg.whatsapp_number),
        "categories": [c for c, _ in groups],
        "products": [{"sku": p.sku, "name": p.name, "category": p.category, "size": p.size, "moq": p.moq,
                      "image": f"images/{p.photo}",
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
    digits = re.sub(r"\D", "", cfg.whatsapp_number)
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(cfg.business_name)} product catalogue</title>
<meta name="description" content="{escape(cfg.business_name)} dealer catalogue: {len(products)} products with photos, sizes, materials and MRP. Search, filter by category and enquire on WhatsApp.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Gloock&family=Schibsted+Grotesk:wght@400;500;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="styles.css">
</head>
<body>
<a class="skip" href="#products">Skip to the products</a>
<header class="masthead">
  <div class="wrap">
    <h1>{escape(cfg.business_name)}</h1>
    <p class="lede">Dealer catalogue, {date.today().year}. {len(products)} products. Search or pick a category, then enquire on WhatsApp for dealer prices.</p>
  </div>
</header>
<div class="bar">
  <div class="wrap controls">
    <label class="search"><span class="visually-hidden">Search products</span>
      <input id="q" type="search" placeholder="Search by name, SKU, size or material" autocomplete="off">
    </label>
    <div class="tabs" role="group" aria-label="Filter by category">{''.join(tabs)}</div>
    <button type="button" id="enq" class="enqb" hidden>Enquiry list (0)</button>
  </div>
</div>
<main class="wrap" id="products">
  <p id="status" class="status" role="status" aria-live="polite">Showing all {len(products)} products</p>
  {sections}
  <div id="empty" class="empty" hidden>
    <p>No products match your search.</p>
    <button type="button" id="reset" class="reset">Clear search and filters</button>
  </div>
  <p id="toast" class="toast" aria-live="polite"></p>
</main>
<footer class="foot">
  <div class="wrap">
    <p>WhatsApp <a href="https://wa.me/{digits}">{escape(cfg.whatsapp_number)}</a>. Email <a href="mailto:{escape(cfg.contact_email)}">{escape(cfg.contact_email)}</a>. Prices are MRP in Indian rupees; dealer prices are shared on enquiry.</p>
  </div>
</footer>
<dialog id="drawer" aria-labelledby="enq-title">
  <form class="enq" id="enq-form">
    <h2 id="enq-title">Your enquiry</h2>
    <button type="button" class="btn dx" data-close>Close</button>
    <div id="lines"></div>
    <div class="fld"><label for="fname">Your name or shop</label><input id="fname" autocomplete="organization"></div>
    <div class="fld"><label for="fmsg">Message</label><textarea id="fmsg" rows="3" placeholder="Delivery city, dates, anything else"></textarea></div>
    <button type="submit" class="btn pri">Prepare my WhatsApp message</button>
    <div class="out" id="out" hidden>
      <pre id="msg"></pre>
      <div class="rowa"><a class="btn pri" id="wa-link" href="https://wa.me/{digits}" target="_blank" rel="noopener">Open in WhatsApp</a><button type="button" class="btn" id="copy">Copy text</button></div>
      <p class="note" id="copied" aria-live="polite">Nothing is sent until you press send in WhatsApp.</p>
    </div>
  </form>
</dialog>
<script id="catalogue-data" type="application/json">{data_json}</script>
<script src="app.js"></script>
</body>
</html>
"""
    (out_dir / "index.html").write_text(html, encoding="utf-8")
    return out_dir / "index.html"
