import io
import shutil
import subprocess
import sys
import threading
import urllib.request
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from catalogueai.approval import APPROVED, DRAFT, ApprovalStore  # noqa: E402
from catalogueai.copywriter import ClaudeWriter, TemplateWriter, check_against_facts, money  # noqa: E402
from catalogueai.excel_io import load_catalogue, write_template  # noqa: E402
from catalogueai.model import ProductCopy  # noqa: E402
from catalogueai.pipeline import Project, draft, publish  # noqa: E402


@pytest.fixture(scope="session")
def sample(tmp_path_factory):
    d = tmp_path_factory.mktemp("sample")
    subprocess.run([sys.executable, str(ROOT / "sample" / "make_sample.py"), str(d)], check=True, capture_output=True)
    return d


@pytest.fixture
def project(sample, tmp_path):
    xlsx = tmp_path / "in.xlsx"
    shutil.copy(sample / "sample-products.xlsx", xlsx)
    return Project(xlsx, sample / "images", tmp_path / "out")


def test_money_indian_grouping():
    assert money(124999) == "₹1,24,999"
    assert money(899) == "₹899"
    assert money(1650) == "₹1,650"


def test_sample_loads_cleanly(project):
    res = project.load()
    assert res.errors == []
    assert len(res.catalogue.products) == 12
    assert res.catalogue.business.whatsapp == "915550001234"
    assert len(res.catalogue.dealer_prices) > 0


def test_template_copy_passes_guard_for_every_product(project):
    cat = project.load().catalogue
    for p in cat.products:
        c = TemplateWriter().write(p, cat.business)
        g = check_against_facts(c, p, cat.business)
        assert g.ok, (p.sku, g.problems)
        assert len(c.highlights) <= 3


def test_guard_catches_invented_claims(project):
    cat = project.load().catalogue
    p = cat.products[0]
    c = TemplateWriter().write(p, cat.business)
    bad = ProductCopy(c.headline, c.summary + " Certified organic, lasts 10 years.", c.highlights, c.specs, c.whatsapp_text)
    g = check_against_facts(bad, p, cat.business)
    assert not g.ok
    assert any("10" in x for x in g.problems) and any("organic" in x for x in g.problems)


def test_llm_writer_falls_back_when_unconfigured(project, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    cat = project.load().catalogue
    w = ClaudeWriter()
    assert not w.available
    assert w.write(cat.products[0], cat.business).source == "template"


def test_llm_output_with_invented_fact_is_rejected(project):
    cat = project.load().catalogue
    w = ClaudeWriter(api_key="x", model="m")
    w._ask = lambda prompt: '{"summary": "Award-winning mugs, 50% off today.", "highlights": ["Lasts forever"]}'
    c = w.write(cat.products[0], cat.business)
    assert c.source == "template"
    assert w.last_problems and "rejected" in w.last_problems[0]


def test_publish_requires_approval_and_excludes_unapproved(project):
    draft(project)
    with pytest.raises(ValueError):
        publish(project)
    store = ApprovalStore(project.store_path)
    store.approve("KD-101")
    store.approve("LT-201")
    store.save()
    rep = publish(project)
    assert sorted(rep.published) == ["KD-101", "LT-201"]
    assert "GD-401" in rep.held_back
    pub = project.out / "publish"
    assert (pub / "cards" / "KD-101.png").exists() and not (pub / "cards" / "GD-401.png").exists()
    assert "GD-401" not in (pub / "site" / "index.html").read_text()
    assert rep.pages >= 4


def test_changed_facts_reset_approval(project):
    from openpyxl import load_workbook
    draft(project)
    store = ApprovalStore(project.store_path)
    store.approve("KD-101")
    store.save()
    wb = load_workbook(project.xlsx)
    ws = wb["Products"]
    ws["D2"] = 999  # KD-101 price changes
    wb.save(project.xlsx)
    _res, events = draft(project)
    assert events["KD-101"].startswith("facts changed")
    assert ApprovalStore(project.store_path).status("KD-101") == DRAFT


def test_human_edit_is_guarded(project):
    draft(project)
    cat = project.load().catalogue
    store = ApprovalStore(project.store_path)
    probs = store.edit("KD-101", cat.products[0], cat.business, summary="Best mugs in India, 5 year warranty.")
    assert probs
    with pytest.raises(ValueError):
        store.approve("KD-101")
    store.approve("KD-101", accept_warnings=True)
    assert store.status("KD-101") == APPROVED


def test_bad_workbook_reports_errors(tmp_path):
    x = tmp_path / "bad.xlsx"
    write_template(x, {"name": "X"}, [{"sku": "A1", "name": "Thing", "category": "C", "price": "abc"},
                                       {"sku": "A1", "name": "Dup", "category": "C", "price": 5}])
    res = load_catalogue(x)
    assert res.catalogue is None
    assert any("not a number" in e for e in res.errors)
    assert any("appears twice" in e for e in res.errors)


def test_webapp_upload_review_publish(sample, tmp_path):
    from http.server import ThreadingHTTPServer
    from catalogueai.webapp import App, make_handler
    proj = Project(tmp_path / "ws" / "input.xlsx", tmp_path / "ws" / "images", tmp_path / "ws" / "out")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(App(proj)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as zf:
        for f in (sample / "images").glob("*.png"):
            zf.write(f, f"photos/{f.name}")
        zf.writestr("../../evil.png", b"x")
    boundary = "----cai"
    parts = []
    for field, fname, data in (("xlsx", "list.xlsx", (sample / "sample-products.xlsx").read_bytes()),
                               ("images", "photos.zip", zbuf.getvalue())):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{fname}"\r\n'
                     f'Content-Type: application/octet-stream\r\n\r\n'.encode() + data + b"\r\n")
    body = b"".join(parts) + f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(base + "/upload", data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    page = urllib.request.urlopen(req).read().decode()
    assert "12 drafts written" in page
    assert not (tmp_path / "evil.png").exists() and not (tmp_path / "ws" / "evil.png").exists()
    urllib.request.urlopen(urllib.request.Request(base + "/approve-clean", data=b"")).read()
    page = urllib.request.urlopen(urllib.request.Request(base + "/publish", data=b"")).read().decode()
    assert "Published 12 products" in page
    assert urllib.request.urlopen(base + "/out/site/index.html").status == 200
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(base + "/out/..%2f..%2finput.xlsx")
    srv.shutdown()
