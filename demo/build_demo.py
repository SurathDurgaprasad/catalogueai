"""Build the demo landing page from a fresh sample build.

    python demo/build_demo.py [DEST]        (DEST defaults to demo/)

Needs the package installed (pip install -e .) and `pdftoppm` (poppler-utils) for the PDF
page pictures. Writes DEST/index.html, DEST/catalogue/ (the sample web catalogue) and
DEST/assets/ (PDF pages and WhatsApp cards), and copies demo/config.js to DEST unless one is
already there. All sample data is invented.

The page is static (GitHub Pages ready, relative paths only). "Write with Claude" calls the
CatalogueAI server named by apiBase in config.js; with no server set, it stays in template mode.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from html import escape
from importlib import resources
from pathlib import Path
from urllib.parse import unquote

from PIL import Image

from catalogueai.config import Config
from catalogueai.copywriter import TemplateCopyWriter
from catalogueai.factcheck import vocabulary
from catalogueai.loader import load_rows, to_products
from catalogueai.outputs.common import by_category, money
from catalogueai.outputs.sharecards import whatsapp_url
from catalogueai.publishing import create_build
from catalogueai.sample import generate_sample

HERE = Path(__file__).resolve().parent
CARD_SKUS = ("KW-KAD-001", "KW-TAW-002", "KW-STO-008", "KW-SRV-011")
TRY_SKUS = ("KW-KAD-001", "KW-TAW-002", "KW-STO-008", "KW-SRV-011")
CARD_NOTES = ("WhatsApp card with an enquiry QR code", "MRP and minimum order come from the sheet",
              "One 1080 x 1350 card per product", "The QR code opens a prefilled WhatsApp enquiry")
PHONE_SKUS = ("KW-KAD-001", "KW-STO-008", "KW-PRC-004", "KW-SRV-011")
HERO_ROWS = 8
REPO_URL = "https://github.com/SurathDurgaprasad/catalogueai"


def _page_captions(pdf: Path, n_pages: int, categories: list[str]) -> list[str]:
    """A short caption per PDF page: the cover, then the category that starts or continues on it."""
    caps = ["Cover with the business name and contact"]
    try:
        from pypdf import PdfReader
        texts = [pg.extract_text() or "" for pg in PdfReader(str(pdf)).pages]
    except Exception:  # noqa: BLE001 - pypdf missing or unreadable: plain captions
        texts = []
    last = ""
    for i in range(1, n_pages):
        lines = [ln.strip() for ln in texts[i].splitlines()[:4]] if i < len(texts) else []
        head = next((c for c in categories if c in lines), "")  # section heading near the top
        if head:
            caps.append(head if last else f"{head}, photo cards with size, material and MRP")
            last = head
        else:
            caps.append(f"{last} continued" if last else "Product pages")
    return caps


def _sheet_rows(products, tier: str) -> str:
    """The hero's spreadsheet: the real header names and the first rows of the sample sheet."""
    rows = [f'<tr class="h" style="--i:0"><th>1</th><td>sku</td><td>name</td><td class="n">mrp</td>'
            f'<td class="n">dealer_price_{escape(tier.lower())}</td><td class="n">moq</td></tr>']
    for i, p in enumerate(products[:HERO_ROWS], start=1):
        rows.append(f'<tr style="--i:{i}"><th>{p.row}</th><td>{escape(p.sku)}</td><td>{escape(p.name)}</td>'
                    f'<td class="n">{p.mrp:g}</td><td class="n">{p.tiers.get(tier, 0):g}</td>'
                    f'<td class="n">{p.moq}</td></tr>')
    return "\n".join(rows)


def _phone_grid(products) -> str:
    by_sku = {p.sku: p for p in products}
    return "".join(f'<div><img src="catalogue/images/{escape(by_sku[s].photo)}" alt=""><b>{escape(by_sku[s].name)}</b>'
                   f'<span>\u20b9{money(by_sku[s].mrp)}</span></div>' for s in PHONE_SKUS if s in by_sku)


def _js(data) -> str:
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


def build(dest: Path) -> Path:
    dest = Path(dest)
    assets = dest / "assets"
    with tempfile.TemporaryDirectory() as tmp:
        xlsx, photos = generate_sample(Path(tmp) / "input")
        result = create_build(xlsx, photos, Path(tmp) / "ws", writer=TemplateCopyWriter())
        b = result.path
        shutil.rmtree(dest / "catalogue", ignore_errors=True)
        shutil.copytree(b / "web", dest / "catalogue")
        shutil.rmtree(assets, ignore_errors=True)
        assets.mkdir(parents=True)
        subprocess.run(["pdftoppm", "-r", "60", "-jpeg", "-jpegopt", "quality=82",
                        str(b / "catalogue.pdf"), str(assets / "pdf")], check=True)
        for f in assets.glob("pdf-*.jpg"):  # pdftoppm pads page numbers when there are 10+ pages
            f.rename(assets / f"pdf-{int(f.stem.split('-')[1])}.jpg")
        for sku in CARD_SKUS:
            Image.open(b / "share-cards" / f"{sku.lower()}.png").convert("RGB") \
                .resize((576, 720), Image.LANCZOS).save(assets / f"card-{sku.lower()}.jpg", quality=84, optimize=True)
        copies = json.loads((b / "copy-report.json").read_text(encoding="utf-8"))["products"]
        products = {p.sku: p for p in to_products(load_rows(xlsx))}
        ordered = [p for _, items in by_category(list(products.values())) for p in items]
        categories = [c for c, _ in by_category(ordered)]
        n_pages = len(list(assets.glob("pdf-*.jpg")))
        captions = _page_captions(b / "catalogue.pdf", n_pages, categories)

    data = []
    for sku in TRY_SKUS:
        p = products[sku]
        facts = [("Name", p.name), ("Category", p.category), ("Size", p.size), ("Material", p.material),
                 ("MRP", f"\u20b9{int(p.mrp):,}"), ("Minimum order", f"{p.moq} units")]
        facts += [("Facts", "; ".join(p.facts))] if p.facts else []
        data.append({"sku": p.sku, "name": p.name, "img": f"catalogue/images/{p.photo}",
                     "size": p.size, "material": p.material, "mrp": f"\u20b9{money(p.mrp)}", "moq": p.moq,
                     "source": p.source_fields(), "facts": facts, "draft": copies[sku]["text"],
                     # the sheet row as /api/copy expects it, for "Write with Claude"
                     "row": {"sku": p.sku, "name": p.name, "category": p.category, "size": p.size,
                             "material": p.material, "mrp": p.mrp, "moq": p.moq, "facts": p.facts,
                             "tiers": p.tiers}})

    cfg = Config.from_env()
    cards = []
    for sku, note in zip(CARD_SKUS, CARD_NOTES):
        p = products[sku]
        url = whatsapp_url(cfg.whatsapp_number, p)
        cards.append({"sku": sku, "name": p.name, "img": f"catalogue/images/{p.photo}",
                      "card": f"assets/card-{sku.lower()}.jpg", "url": url,
                      "text": unquote(url.split("?text=", 1)[1]), "note": note})

    tiers = list(ordered[0].tiers) if ordered else []
    prices = {"tiers": tiers, "rows": [[p.sku, p.name, p.moq, p.mrp, [p.tiers.get(t, 0) for t in tiers]]
                                       for p in ordered]}
    pages = [[f"assets/pdf-{i + 1}.jpg", cap] for i, cap in enumerate(captions[:n_pages])]

    assets_dir = resources.files("catalogueai") / "web_assets"
    js = (assets_dir / "factcheck.js").read_text(encoding="utf-8")
    byok = (assets_dir / "byok.js").read_text(encoding="utf-8")
    page = (HERE / "landing_template.html").read_text(encoding="utf-8")
    values = {
        "{{FACTCHECK_JS}}": js.replace("</", "<\\/"), "{{BYOK_JS}}": byok.replace("</", "<\\/"),
        "{{REPO_URL}}": REPO_URL,
        "{{DATA}}": _js(data), "{{VOCAB}}": _js(vocabulary()), "{{CARDS}}": _js(cards),
        "{{PAGES}}": _js(pages), "{{PRICES}}": _js(prices),
        "{{SHEET_ROWS}}": _sheet_rows(list(products.values()), tiers[0] if tiers else "gold"), "{{PHONE_GRID}}": _phone_grid(ordered),
        "{{BUSINESS}}": escape(cfg.business_name), "{{N_PRODUCTS}}": str(len(ordered)),
        "{{N_CATEGORIES}}": str(len(categories)), "{{N_TIERS}}": str(len(tiers)), "{{N_PAGES}}": str(n_pages),
        "{{TIER_NAMES}}": escape(", ".join(tiers)),
    }
    for k, v in values.items():
        page = page.replace(k, v)
    out = dest / "index.html"
    out.write_text(page, encoding="utf-8")
    if not (dest / "config.js").exists():
        shutil.copy2(HERE / "config.js", dest / "config.js")
    return out


if __name__ == "__main__":
    print("demo built:", build(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE))
