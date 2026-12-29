"""Web UI on the build -> approve -> publish engine: local and hosted checks.

Connections go to a server on 127.0.0.1 only; every other address is still blocked.
"""
import base64
import io
import socket
import threading
import urllib.error
import urllib.request
import zipfile

import pytest

from catalogueai.publishing import approve, create_build, list_builds, publish
from catalogueai.webapp import App, Security, _safe_extract, make_handler, make_server
from http.server import ThreadingHTTPServer

_REAL_CREATE = socket.create_connection
_REAL_CONNECT = socket.socket.connect
AUTH = {"Authorization": "Basic " + base64.b64encode(b"admin:s3cret-pass").decode()}


@pytest.fixture
def loopback_only(no_network, monkeypatch):
    def create(addr, *a, **k):
        if addr[0] not in ("127.0.0.1", "localhost"):
            raise RuntimeError("Network access attempted during tests")
        return _REAL_CREATE(addr, *a, **k)

    def connect(self, addr):
        if isinstance(addr, tuple) and addr[0] not in ("127.0.0.1", "localhost"):
            raise RuntimeError("Network access attempted during tests")
        return _REAL_CONNECT(self, addr)

    monkeypatch.setattr(socket, "create_connection", create)
    monkeypatch.setattr(socket.socket, "connect", connect)


def _start(ws, sec):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(App(ws), sec))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def req(url, headers=None, data=None):
    try:
        r = _opener.open(urllib.request.Request(url, data=data, headers=headers or {}), timeout=30)
        return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def multipart(files):
    """files: list of (field, filename, bytes) -> (content_type, body)."""
    b = "----catalogueai-test"
    out = io.BytesIO()
    for field, name, data in files:
        out.write(f"--{b}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{name}\"\r\n"
                  f"Content-Type: application/octet-stream\r\n\r\n".encode())
        out.write(data + b"\r\n")
    out.write(f"--{b}--\r\n".encode())
    return f"multipart/form-data; boundary={b}", out.getvalue()


@pytest.fixture
def local(tmp_path, loopback_only):
    ws = tmp_path / "ws"
    srv, base = _start(ws, Security())
    yield base, ws
    srv.shutdown()


@pytest.fixture
def hosted(tmp_path, loopback_only, sample):
    ws = tmp_path / "data"
    xlsx, photos = sample
    srv, base = _start(ws, Security("admin", "s3cret-pass", ("https://shop.example",)))
    yield base, ws, xlsx, photos
    srv.shutdown()


def test_local_upload_build_approve_publish(local, sample):
    base, ws = local
    xlsx, photos = sample
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as zf:
        for p in sorted(photos.iterdir()):
            zf.write(p, f"photos/{p.name}")
    ctype, body = multipart([("xlsx", "products.xlsx", xlsx.read_bytes()), ("photos", "photos.zip", zbuf.getvalue())])
    assert req(base + "/upload", {"Content-Type": ctype}, body)[0] == 303
    code, page = req(base + "/")
    assert code == 200 and b"No problems found" in page and b"12 photo(s) saved" in page

    assert req(base + "/build", data=b"")[0] == 303
    builds = list_builds(ws)
    assert len(builds) == 1 and builds[0]["status"] == "draft"
    bid = builds[0]["build_id"]
    assert req(base + f"/drafts/{bid}/web/index.html")[0] == 200
    assert req(base + "/c/")[0] == 404  # nothing published yet

    assert req(base + "/publish", data=f"build_id={bid}".encode())[0] == 303
    assert b"not approved" in req(base + "/")[1]
    assert req(base + "/approve", data=f"build_id={bid}&by=".encode())[0] == 303
    assert b"approver name is required" in req(base + "/")[1]
    assert req(base + "/approve", data=f"build_id={bid}&by=Meera+Test".encode())[0] == 303
    assert list_builds(ws)[0]["approved_by"] == "Meera Test"
    assert req(base + "/publish", data=f"build_id={bid}".encode())[0] == 303
    assert list_builds(ws)[0]["status"] == "published"

    code, html = req(base + "/c/")
    assert code == 200 and b"Sahara Kitchenware" in html
    assert req(base + "/c/styles.css")[0] == 200
    assert req(base + "/c/catalogue.pdf")[1][:4] == b"%PDF"


def test_upload_rejects_bad_rows_and_blocks_build(local, tmp_path):
    from catalogueai.sample import generate_sample
    base, ws = local
    xlsx, photos = generate_sample(tmp_path / "bad", with_errors=True)
    files = [("xlsx", "products.xlsx", xlsx.read_bytes())]
    files += [("photos", p.name, p.read_bytes()) for p in sorted(photos.iterdir())]
    ctype, body = multipart(files)
    req(base + "/upload", {"Content-Type": ctype}, body)
    page = req(base + "/")[1]
    assert b"Row 5" in page and b"duplicate_sku" in page and b"Build drafts" not in page
    req(base + "/build", data=b"")
    assert b"Build stopped" in req(base + "/")[1]
    assert list_builds(ws) == []


def test_template_download(local):
    base, _ = local
    code, data = req(base + "/template")
    assert code == 200 and data[:2] == b"PK"


def test_zip_upload_is_flattened(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../../escape.png", b"x")
        zf.writestr("nested/dir/ok.jpg", b"y")
        zf.writestr("notes.txt", b"z")
        zf.writestr(".hidden.png", b"h")
    dest = tmp_path / "photos"
    dest.mkdir()
    with zipfile.ZipFile(buf) as zf:
        assert _safe_extract(zf, dest) == 2
    assert sorted(p.name for p in dest.iterdir()) == ["escape.png", "ok.jpg"]
    assert not (tmp_path / "escape.png").exists()


def test_hosted_needs_login(hosted):
    base, *_ = hosted
    assert req(base + "/healthz") == (200, b"ok")
    assert req(base + "/")[0] == 401
    bad = {"Authorization": "Basic " + base64.b64encode(b"admin:wrong").decode()}
    assert req(base + "/", bad)[0] == 401
    assert req(base + "/", AUTH)[0] == 200
    assert req(base + "/template")[0] == 401
    assert req(base + "/build", data=b"")[0] == 401


def test_hosted_blocks_cross_site_posts(hosted):
    base, *_ = hosted
    host = base.split("//")[1]
    assert req(base + "/build", {**AUTH, "Origin": "https://evil.example"}, b"")[0] == 403
    assert req(base + "/build", AUTH, b"")[0] == 403  # hosted: a POST without Origin is refused
    assert req(base + "/build", {**AUTH, "Origin": f"http://{host}"}, b"")[0] == 303
    assert req(base + "/build", {**AUTH, "Origin": "https://shop.example"}, b"")[0] == 303


def test_hosted_public_catalogue_but_private_drafts_and_price_lists(hosted):
    base, ws, xlsx, photos = hosted
    assert req(base + "/c/")[0] == 404
    b = create_build(xlsx, photos, ws)
    assert req(base + f"/drafts/{b.build_id}/web/index.html")[0] == 401
    approve(ws, b.build_id, "Owner")
    publish(ws, b.build_id)
    code, html = req(base + "/c/")
    assert code == 200 and b"Sahara Kitchenware" in html
    assert req(base + "/c/catalogue.pdf")[0] == 200
    assert req(base + "/c/../price-lists/gold.pdf")[0] in (401, 404)
    assert req(base + "/c/%2e%2e/price-lists/gold.pdf")[0] == 404
    assert req(base + "/c/%2e%2e/manifest.json")[0] == 404
    assert req(base + f"/drafts/{b.build_id}/manifest.json", AUTH)[0] == 200


def test_refuses_public_bind_without_password(tmp_path):
    with pytest.raises(SystemExit):
        make_server(tmp_path / "ws", 0, "0.0.0.0", Security())
