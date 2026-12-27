"""Hosted-mode checks: login, cross-site form blocking, public catalogue, health check."""
import base64
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from catalogueai.approval import ApprovalStore  # noqa: E402
from catalogueai.pipeline import Project, draft, publish  # noqa: E402
from catalogueai.webapp import App, Security, make_handler, serve  # noqa: E402

AUTH = "Basic " + base64.b64encode(b"admin:s3cret-pass").decode()


@pytest.fixture
def server(tmp_path):
    d = tmp_path / "sample"
    subprocess.run([sys.executable, str(ROOT / "sample" / "make_sample.py"), str(d)], check=True, capture_output=True)
    proj = Project(tmp_path / "data" / "input.xlsx", tmp_path / "data" / "images", tmp_path / "data" / "out")
    proj.xlsx.parent.mkdir(parents=True)
    shutil.copy(d / "sample-products.xlsx", proj.xlsx)
    shutil.copytree(d / "images", proj.images)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(
        App(proj), Security("admin", "s3cret-pass", ("https://shop.example",))))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", proj
    srv.shutdown()


def get(url, headers=None, data=None):
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers or {}))
        return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_health_is_public(server):
    base, _ = server
    assert get(base + "/healthz") == (200, b"ok")


def test_dashboard_needs_login(server):
    base, _ = server
    assert get(base + "/")[0] == 401
    assert get(base + "/", {"Authorization": "Basic " + base64.b64encode(b"admin:wrong").decode()})[0] == 401
    assert get(base + "/", {"Authorization": AUTH})[0] == 200
    assert get(base + "/out/manifest.json")[0] == 401


def test_cross_site_post_is_blocked(server):
    base, _ = server
    host = base.split("//")[1]
    assert get(base + "/approve-clean", {"Authorization": AUTH, "Origin": "https://evil.example"}, b"")[0] == 403
    assert get(base + "/approve-clean", {"Authorization": AUTH}, b"")[0] == 403  # no Origin when hosted
    assert get(base + "/approve-clean", {"Authorization": AUTH, "Origin": f"http://{host}"}, b"")[0] == 200
    assert get(base + "/approve-clean", {"Authorization": AUTH, "Origin": "https://shop.example"}, b"")[0] == 200


def test_public_catalogue_without_login_but_not_private_files(server):
    base, proj = server
    assert get(base + "/c/")[0] == 404  # nothing published yet
    draft(proj)
    s = ApprovalStore(proj.store_path)
    s.approve("KD-101")
    s.save()
    publish(proj)
    code, body = get(base + "/c/")
    assert code == 200 and b"Stoneware mug pair" in body
    assert get(base + "/c/maruvam-home-goods-catalogue.pdf")[0] == 200
    assert get(base + "/c/img/KD-101.jpg")[0] == 200
    assert get(base + "/c/../manifest.json")[0] in (401, 404)
    assert get(base + "/c/%2e%2e/dealers/sample-decor-mart-price-list.pdf")[0] == 404


def test_refuses_public_bind_without_password(tmp_path):
    with pytest.raises(SystemExit):
        serve(Project(tmp_path / "x.xlsx", tmp_path / "i", tmp_path / "o"), 0, "0.0.0.0", Security())
