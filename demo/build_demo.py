"""Builds the private demo page from a published sample run.

Run after `python -m catalogueai publish ... --out OUT`:
  python demo/build_demo.py OUT/publish demo
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

pub, dest = Path(sys.argv[1]), Path(sys.argv[2])
assets = dest / "assets"
assets.mkdir(parents=True, exist_ok=True)
shutil.rmtree(dest / "catalogue", ignore_errors=True)
shutil.copytree(pub / "site", dest / "catalogue")
pdf = next(pub.glob("*.pdf"))
subprocess.run(["pdftoppm", "-r", "90", "-jpeg", "-jpegopt", "quality=82", str(pdf), str(assets / "pdf")], check=True)
for sku in ("KD-101", "LT-201", "TX-302", "GD-401"):
    Image.open(pub / "cards" / f"{sku}.png").convert("RGB").resize((720, 720), Image.LANCZOS) \
        .save(assets / f"card-{sku}.jpg", quality=84, optimize=True)

store = json.loads((pub.parent / "approvals.json").read_text("utf-8"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from catalogueai.excel_io import load_catalogue  # noqa: E402

cat = load_catalogue(Path(sys.argv[3]) if len(sys.argv) > 3 else Path("sample/sample-products.xlsx")).catalogue
facts = []
for p in cat.products:
    if p.sku in ("KD-101", "LT-201", "TX-301", "GD-401"):
        f = p.facts()
        facts.append({"sku": p.sku, "name": p.name, "facts": f, "img": f"catalogue/img/{p.sku}.jpg",
                      "summary": store[p.sku]["copy"]["summary"], "highlights": store[p.sku]["copy"]["highlights"]})
page = (dest / "landing_template.html").read_text("utf-8").replace("{{FACTS}}", json.dumps(facts, ensure_ascii=False).replace("</", "<\\/"))
(dest / "index.html").write_text(page, "utf-8")
print("demo built in", dest)
