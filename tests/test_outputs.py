import json
import re
from urllib.parse import parse_qs, urlparse

import openpyxl
from PIL import Image
from pypdf import PdfReader

from catalogueai.config import Config
from catalogueai.copywriter import TemplateCopyWriter, generate_copy
from catalogueai.outputs.pdf_catalogue import build_pdf_catalogue
from catalogueai.outputs.pricelists import build_price_lists
from catalogueai.outputs.sharecards import build_share_cards, whatsapp_url
from catalogueai.outputs.web import build_web_catalogue

CFG = Config(business_name="Sahara Kitchenware (Sample)", whatsapp_number="+91 90000 00001")


def _copies(products):
    return generate_copy(products, TemplateCopyWriter())


def _pdf_text(path):
    return "\n".join(page.extract_text() for page in PdfReader(path).pages)


def test_config_reads_number_from_env():
    cfg = Config.from_env({"CATALOGUEAI_WHATSAPP_NUMBER": "+91 90000 00042"})
    assert cfg.whatsapp_number == "+91 90000 00042"
    assert Config.from_env({}).whatsapp_number == "+91 90000 00001"


def test_pdf_catalogue_has_cover_sections_and_cards(products, sample, tmp_path):
    _, photos = sample
    out = tmp_path / "catalogue.pdf"
    build_pdf_catalogue(products, _copies(products), photos, out, CFG)
    reader = PdfReader(out)
    assert len(reader.pages) >= 1 + len({p.category for p in products})
    cover = reader.pages[0].extract_text()
    assert "Sahara Kitchenware" in cover and "Product Catalogue" in cover
    text = _pdf_text(out)
    for p in products:
        assert p.sku in text
    for cat in {p.category for p in products}:
        assert cat in text
    # product photos are embedded as images
    assert sum(len(pg.images) for pg in reader.pages[1:]) >= len(products)


def test_whatsapp_url_has_digits_and_prefilled_enquiry(products):
    p = products[0]
    url = whatsapp_url("+91 90000 00001", p)
    parsed = urlparse(url)
    assert parsed.scheme == "https" and parsed.netloc == "wa.me"
    assert parsed.path == "/919000000001"
    text = parse_qs(parsed.query)["text"][0]
    assert p.sku in text and p.name in text


def test_share_cards_one_png_per_product_with_qr_url(products, sample, tmp_path):
    _, photos = sample
    paths = build_share_cards(products, photos, tmp_path / "cards", CFG)
    assert len(paths) == len(products)
    for p, path in zip(products, paths):
        img = Image.open(path)
        assert img.format == "PNG"
        assert img.size == (1080, 1350)
        assert img.text["wa_url"] == whatsapp_url(CFG.whatsapp_number, p)
        assert img.text["sku"] == p.sku


def test_web_catalogue_is_searchable_and_filterable(products, sample, tmp_path):
    _, photos = sample
    out = tmp_path / "web"
    build_web_catalogue(products, _copies(products), photos, out, CFG)
    html = (out / "index.html").read_text(encoding="utf-8")
    assert 'type="search"' in html
    assert "data-category" in html
    assert (out / "styles.css").exists() and (out / "app.js").exists()
    data = json.loads(re.search(r'<script id="catalogue-data" type="application/json">(.*?)</script>', html, re.S).group(1))
    assert {d["sku"] for d in data["products"]} == {p.sku for p in products}
    assert set(data["categories"]) == {p.category for p in products}
    for d in data["products"]:
        assert (out / d["image"]).exists()
        assert d["whatsapp"].startswith("https://wa.me/919000000001?text=")
    # static fallback: every product card is also rendered server-side
    for p in products:
        assert p.sku in html
    assert "fetch(" not in (out / "app.js").read_text(encoding="utf-8")


def test_web_catalogue_escapes_html(products, sample, tmp_path):
    _, photos = sample
    products[0].name = "<script>alert(1)</script> Pan"
    out = tmp_path / "web"
    build_web_catalogue(products, _copies(products), photos, out, CFG)
    html = (out / "index.html").read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in html


def test_price_lists_per_tier_xlsx_and_pdf(products, tmp_path):
    paths = build_price_lists(products, tmp_path / "pl", CFG)
    tiers = sorted(products[0].tiers)
    assert sorted(p.name for p in paths) == sorted(
        [f"price-list-{t.lower()}.xlsx" for t in tiers] + [f"price-list-{t.lower()}.pdf" for t in tiers]
    )
    wb = openpyxl.load_workbook(tmp_path / "pl" / "price-list-gold.xlsx")
    ws = wb.active
    header_row = next(r for r in range(1, 10) if ws.cell(r, 1).value == "SKU")
    headers = [c.value for c in ws[header_row]]
    assert headers[:7] == ["SKU", "Product", "Category", "Size", "MOQ", "MRP (Rs.)", "Gold price (Rs.)"]
    first = header_row + 1
    by_sku = {ws.cell(r, 1).value: r for r in range(first, first + len(products))}
    for p in products:
        r = by_sku[p.sku]
        assert ws.cell(r, 7).value == p.tiers["Gold"]
        assert ws.cell(r, 8).value == f"=IF(F{r}=0,0,1-G{r}/F{r})"
    assert ws.cell(first, 1).font.name == "Arial"
    text = _pdf_text(tmp_path / "pl" / "price-list-silver.pdf")
    assert "Silver" in text
    for p in products:
        assert p.sku in text


def test_web_catalogue_supports_shareable_filter_links(products, sample, tmp_path):
    _, photos = sample
    out = tmp_path / "web"
    build_web_catalogue(products, _copies(products), photos, out, CFG)
    js = (out / "app.js").read_text(encoding="utf-8")
    assert 'params.get("q")' in js and 'params.get("category")' in js
    html = (out / "index.html").read_text(encoding="utf-8")
    assert 'role="status"' in html and 'id="empty"' in html
