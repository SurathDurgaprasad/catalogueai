"""Build the demo landing page from a fresh sample build.

    python demo/build_demo.py [DEST]        (DEST defaults to demo/)

Needs the package installed (pip install -e .) and `pdftoppm` (poppler-utils) for the PDF
page pictures. Writes DEST/index.html, DEST/catalogue/ (the sample web catalogue) and
DEST/assets/ (PDF pages and WhatsApp cards). All sample data is invented.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from importlib import resources
from pathlib import Path

from PIL import Image

from catalogueai.copywriter import TemplateCopyWriter
from catalogueai.factcheck import vocabulary
from catalogueai.loader import load_rows, to_products
from catalogueai.publishing import create_build
from catalogueai.sample import generate_sample

HERE = Path(__file__).resolve().parent
CARD_SKUS = ("KW-KAD-001", "KW-TAW-002", "KW-STO-008", "KW-SRV-011")
TRY_SKUS = ("KW-KAD-001", "KW-TAW-002", "KW-STO-008", "KW-SRV-011")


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

    data = []
    for sku in TRY_SKUS:
        p = products[sku]
        facts = [("Name", p.name), ("Category", p.category), ("Size", p.size), ("Material", p.material),
                 ("MRP", f"\u20b9{int(p.mrp):,}"), ("Minimum order", f"{p.moq} units")]
        facts += [("Facts", "; ".join(p.facts))] if p.facts else []
        data.append({"sku": p.sku, "name": p.name, "img": f"catalogue/images/{p.photo}",
                     "source": p.source_fields(), "facts": facts, "draft": copies[sku]["text"]})

    js = (resources.files("catalogueai") / "web_assets" / "factcheck.js").read_text(encoding="utf-8")
    page = (HERE / "landing_template.html").read_text(encoding="utf-8")
    page = (page.replace("{{FACTCHECK_JS}}", js.replace("</", "<\\/"))
                .replace("{{DATA}}", _js(data)).replace("{{VOCAB}}", _js(vocabulary())))
    out = dest / "index.html"
    out.write_text(page, encoding="utf-8")
    return out


if __name__ == "__main__":
    print("demo built:", build(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE))
