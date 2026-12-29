"""Bring your own Claude key: the visitor's key comes in the X-Anthropic-Key header, is used for
that request only, and never shows up in responses, files or logs. No header means template copy.
The server's own ANTHROPIC_API_KEY is ignored by the web app unless USE_SERVER_KEY=1 (or a
local-only server). Also covers /api/copy, CORS, rate limiting and the public demo sessions.

Every AI call goes to a fake client; there is no network.
"""
import base64
import json
import os
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import catalogueai.copywriter as cw
from catalogueai.copywriter import (AnthropicCopyWriter, TemplateCopyWriter, clean_header_key, describe_error,
                                    generate_copy, server_key_allowed, writer_for_request)
from catalogueai.publishing import list_builds
from catalogueai.webapp import App, DemoSessions, Security, make_handler, make_server

KEY = "sk-ant-fake-visitor-key-for-tests-only"
SERVER_KEY = "sk-ant-fake-server-key-for-tests-only"
AUTH = {"Authorization": "Basic " + base64.b64encode(b"admin:s3cret-pass").decode()}
PAGES = "https://surathdurgaprasad.github.io"


# ---- fakes ---------------------------------------------------------------------------------

class FakeClient:
    """Stands in for anthropic.Anthropic. Records which key built it."""

    made: list = []

    def __init__(self, api_key, reply=None, error=None):
        FakeClient.made.append(api_key)
        self.api_key, self.reply, self.error = api_key, reply, error
        self.beta = self
        self.messages = self

    def create(self, **kwargs):
        if self.error:
            raise self.error

        class Block:
            type = "text"
            text = self.reply

        class Resp:
            stop_reason = "end_turn"
            content = [Block()]

        return Resp()


def faithful(p):
    return f"{p.name}: {p.material}, {p.size}. Minimum order {p.moq} units."


@pytest.fixture
def fake_anthropic(monkeypatch):
    """Patch the real client factory. Replies with faithful copy unless told to fail."""
    FakeClient.made = []
    state = {"error": None}

    def factory(api_key):
        return _Echo(api_key, state)

    monkeypatch.setattr(cw, "_default_client_factory", factory)
    return state


class _Echo(FakeClient):
    def __init__(self, api_key, state):
        super().__init__(api_key, error=state["error"])

    def create(self, **kwargs):
        if self.error:
            raise self.error
        prompt = kwargs["messages"][0]["content"]
        lines = dict(ln.split(": ", 1) for ln in prompt.splitlines() if ": " in ln)
        self.reply = f"{lines['Name']}: {lines['Material']}, {lines['Size']}."
        return super().create(**kwargs)


# ---- unit: choosing the key -------------------------------------------------------------------

def test_header_key_is_used(products):
    FakeClient.made = []
    w = writer_for_request(KEY, env={}, client_factory=lambda k: FakeClient(k, reply="x"))
    assert isinstance(w, AnthropicCopyWriter) and FakeClient.made == [KEY]


def test_no_header_gives_template_even_with_server_key():
    w = writer_for_request(None, env={"ANTHROPIC_API_KEY": SERVER_KEY},
                           client_factory=lambda k: FakeClient(k))
    assert isinstance(w, TemplateCopyWriter)


def test_server_key_only_when_allowed():
    FakeClient.made = []
    w = writer_for_request("", env={"ANTHROPIC_API_KEY": SERVER_KEY}, allow_server_key=True,
                           client_factory=lambda k: FakeClient(k))
    assert isinstance(w, AnthropicCopyWriter) and FakeClient.made == [SERVER_KEY]
    assert server_key_allowed({"USE_SERVER_KEY": "1"}) and not server_key_allowed({})
    assert server_key_allowed({}, local_only=True)


def test_header_key_wins_over_server_key():
    FakeClient.made = []
    writer_for_request(KEY, env={"ANTHROPIC_API_KEY": SERVER_KEY}, allow_server_key=True,
                       client_factory=lambda k: FakeClient(k))
    assert FakeClient.made == [KEY]


@pytest.mark.parametrize("bad", ["", "   ", "has space inside", "x" * 400, "tab\there", "nonascii\u00e9"])
def test_malformed_header_is_ignored(bad):
    assert clean_header_key(bad) == ""
    assert isinstance(writer_for_request(bad, env={}), TemplateCopyWriter)


def test_errors_never_carry_the_key(products):
    p = products[0]
    boom = RuntimeError(f"request failed for key {KEY} at host")
    w = AnthropicCopyWriter(FakeClient(KEY, error=boom), secret=KEY)
    r = generate_copy([p], w)[p.sku]
    assert r.source == "template-fallback" and KEY not in r.error and "[key removed]" in r.error
    assert "sk-ant-" not in describe_error(RuntimeError("sk-ant-abcdefghijklmnop leaked")).replace("[key removed]", "")


def test_rejected_key_stops_after_first_product(products):
    class AuthenticationError(Exception):
        pass

    calls = []

    class C(FakeClient):
        def create(self, **kw):
            calls.append(1)
            raise AuthenticationError("invalid x-api-key")

    out = generate_copy(products, AnthropicCopyWriter(C(KEY), secret=KEY))
    assert len(calls) == 1
    assert all(r.source == "template-fallback" and "did not accept" in r.error for r in out.values())


def test_missing_sdk_falls_back_to_template(products, monkeypatch):
    def factory(k):
        raise ModuleNotFoundError("No module named 'anthropic'")

    monkeypatch.setattr(cw, "_default_client_factory", factory)
    out = generate_copy(products[:2], writer_for_request(KEY, env={}))
    assert all(r.source == "template-fallback" and "not installed" in r.error for r in out.values())


# ---- web app ---------------------------------------------------------------------------------

def _start(ws, sec, demo=None, local_only=False):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(App(ws), sec, demo, local_only=local_only))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def call(url, headers=None, data=None, method=None):
    """(status, headers, body)."""
    try:
        r = _opener.open(urllib.request.Request(url, data=data, headers=headers or {}, method=method), timeout=30)
        return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def api(base, product, headers=None):
    h = {"Content-Type": "application/json", **(headers or {})}
    code, hdrs, body = call(base + "/api/copy", h, json.dumps({"product": product}).encode())
    return code, hdrs, json.loads(body) if body[:1] == b"{" else body


def row(p):
    return {"sku": p.sku, "name": p.name, "category": p.category, "size": p.size, "material": p.material,
            "mrp": p.mrp, "moq": p.moq, "facts": p.facts, "tiers": p.tiers}


@pytest.fixture
def server(tmp_path, loopback_only, monkeypatch):
    monkeypatch.setenv("CATALOGUEAI_ACCESS_LOG", "1")
    started = []

    def start(sec=None, demo=None, local_only=False):
        srv, base = _start(tmp_path / "ws", sec or Security(), demo, local_only)
        started.append(srv)
        return base, tmp_path / "ws"

    yield start
    for s in started:
        s.shutdown()


def test_api_copy_without_key_is_template(server, products):
    base, _ = server()
    code, _, out = api(base, row(products[0]))
    assert code == 200 and out["mode"] == "template" and out["source"] == "template"
    assert products[0].name in out["text"]


def test_api_copy_uses_header_key_and_never_returns_or_logs_it(server, products, fake_anthropic, capfd):
    base, _ = server()
    code, hdrs, out = api(base, row(products[0]), {"X-Anthropic-Key": KEY})
    assert code == 200 and out["mode"] == "ai" and out["source"] == "llm"
    assert FakeClient.made == [KEY]
    assert KEY not in json.dumps(out) and KEY not in str(dict(hdrs))
    logs = capfd.readouterr()
    assert "POST /api/copy" in logs.err  # access log is on, and still has no key
    assert KEY not in logs.out + logs.err


def test_api_copy_error_does_not_echo_key(server, products, fake_anthropic, capfd):
    fake_anthropic["error"] = RuntimeError(f"bad request, key={KEY}")
    base, _ = server()
    code, _, out = api(base, row(products[0]), {"X-Anthropic-Key": KEY})
    assert code == 200 and out["source"] == "template-fallback" and out["error"]
    assert KEY not in json.dumps(out)
    logs = capfd.readouterr()
    assert KEY not in logs.out + logs.err


def test_api_copy_ignores_server_key_unless_opted_in(server, products, fake_anthropic, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", SERVER_KEY)
    base, _ = server(Security("admin", "s3cret-pass"))
    assert api(base, row(products[0]), AUTH)[2]["mode"] == "template"
    monkeypatch.setenv("USE_SERVER_KEY", "1")
    assert api(base, row(products[0]))[2]["mode"] == "template"  # public caller: never the server's key
    assert api(base, row(products[0]), AUTH)[2]["mode"] == "ai"  # logged-in owner who opted in
    assert FakeClient.made == [SERVER_KEY]


def test_public_demo_never_uses_server_key(server, products, fake_anthropic, monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", SERVER_KEY)
    monkeypatch.setenv("USE_SERVER_KEY", "1")
    base, _ = server(Security(demo=True), DemoSessions(tmp_path / "ws"))
    assert api(base, row(products[0]))[2]["mode"] == "template"
    assert FakeClient.made == []


def test_api_copy_rejects_bad_input(server):
    base, _ = server()
    assert api(base, {"name": "no sku"})[0] == 400
    assert api(base, {"sku": "A", "name": "B", "facts": ["x"] * 50})[0] == 400
    code, _, body = call(base + "/api/copy", {"Content-Type": "text/plain"}, b"{}")
    assert code == 415
    code, _, body = call(base + "/api/copy", {"Content-Type": "application/json"}, b"{nope")
    assert code == 400


def test_cors_for_pages_origin_and_key_header(server):
    base, _ = server()
    code, hdrs, _ = call(base + "/api/copy", {"Origin": PAGES, "Access-Control-Request-Method": "POST",
                                              "Access-Control-Request-Headers": "content-type,x-anthropic-key"},
                         method="OPTIONS")
    assert code == 204 and hdrs["Access-Control-Allow-Origin"] == PAGES
    assert "X-Anthropic-Key" in hdrs["Access-Control-Allow-Headers"]
    assert call(base + "/api/copy", {"Origin": "http://localhost:5173"}, method="OPTIONS")[0] == 204
    assert call(base + "/api/copy", {"Origin": "https://evil.example"}, method="OPTIONS")[0] == 403
    code, *_ = api(base, {"sku": "A", "name": "B"}, {"Origin": "https://evil.example"})
    assert code == 403


def test_api_copy_rate_limit(server, monkeypatch):
    monkeypatch.setenv("CATALOGUEAI_API_PER_MINUTE", "2")
    base, _ = server()
    codes = [api(base, {"sku": "A", "name": "B"})[0] for _ in range(3)]
    assert codes == [200, 200, 429]


def test_build_with_header_key_leaves_no_trace(server, fake_anthropic, capfd):
    base, ws = server()
    assert call(base + "/sample", data=b"")[0] == 303
    code, _, _ = call(base + "/build", {"X-Anthropic-Key": KEY}, b"")
    assert code == 303
    b = list_builds(ws)[0]
    report = json.loads((ws / "drafts" / b["build_id"] / "copy-report.json").read_text(encoding="utf-8"))
    assert report["writer"] == "llm" and {r["source"] for r in report["products"].values()} == {"llm"}
    assert b"Claude wrote 12 of 12" in call(base + "/")[2]
    for f in ws.rglob("*"):
        if f.is_file():
            assert KEY.encode() not in f.read_bytes(), f
    logs = capfd.readouterr()
    assert KEY not in logs.out + logs.err


def test_build_without_key_is_template_even_with_server_key(server, fake_anthropic, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", SERVER_KEY)
    base, ws = server()  # not local_only, no USE_SERVER_KEY
    call(base + "/sample", data=b"")
    call(base + "/build", data=b"")
    m = json.loads(next((ws / "drafts").glob("*/manifest.json")).read_text(encoding="utf-8"))
    assert m["copy_writer"] == "template" and FakeClient.made == []
    assert b"Template mode" in call(base + "/")[2]


def test_local_only_server_may_use_server_key(server, fake_anthropic, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", SERVER_KEY)
    base, ws = server(local_only=True)
    call(base + "/sample", data=b"")
    call(base + "/build", data=b"")
    m = json.loads(next((ws / "drafts").glob("*/manifest.json")).read_text(encoding="utf-8"))
    assert m["copy_writer"] == "llm" and FakeClient.made == [SERVER_KEY]


def test_dashboard_has_key_panel_and_script(server):
    base, _ = server()
    page = call(base + "/")[2].decode()
    assert 'type=password' in page and "Remember on this device" in page and "Remove key" in page
    assert "never stored on our" in page and "https://platform.claude.com/settings/keys" in page
    assert "/assets/byok.js" in page and "Template mode: add your Claude key" in page
    assert "value=" not in page.split("data-byok-input")[0].rsplit("<input", 1)[1]  # never prefilled
    code, hdrs, js = call(base + "/assets/byok.js")
    assert code == 200 and b"X-Anthropic-Key" in js and "javascript" in hdrs["Content-Type"]


# ---- public demo -----------------------------------------------------------------------------

def _cookie(hdrs):
    c = hdrs.get("Set-Cookie", "")
    return c.split(";")[0] if c else ""


def test_demo_gives_each_browser_its_own_workspace(server, tmp_path):
    demo = DemoSessions(tmp_path / "ws")
    base, ws = server(Security(demo=True), demo)
    origin = {"Origin": base}
    assert call(base + "/")[0] == 200 and not (ws / "demo-sessions").exists()  # a visit creates nothing
    assert call(base + "/sample", data=b"")[0] == 403  # no Origin: refused in the public demo
    code, hdrs, _ = call(base + "/sample", origin, b"")
    a = _cookie(hdrs)
    assert code == 303 and a.startswith("catalogueai_demo=") and "HttpOnly" in hdrs["Set-Cookie"]
    _, hdrs_b, _ = call(base + "/sample", origin, b"")
    b = _cookie(hdrs_b)
    assert a != b
    call(base + "/build", {**origin, "Cookie": a}, b"")
    da, db = (ws / "demo-sessions" / c.split("=", 1)[1] for c in (a, b))
    assert len(list_builds(da)) == 1 and list_builds(db) == []
    assert b"Your catalogue builds" in call(base + "/", {"Cookie": b})[2]
    assert b"Public demo" in call(base + "/", {"Cookie": a})[2]
    bid = list_builds(da)[0]["build_id"]
    assert call(base + f"/drafts/{bid}/catalogue.pdf", {"Cookie": a})[0] == 200
    assert call(base + f"/drafts/{bid}/catalogue.pdf", {"Cookie": b})[0] == 404
    assert call(base + f"/drafts/{bid}/catalogue.pdf")[0] == 404


def test_demo_sessions_expire_and_cap(tmp_path):
    demo = DemoSessions(tmp_path, ttl_hours=1, max_sessions=2)
    a, ta = demo.get(None, create=True)
    b, tb = demo.get(None, create=True)
    assert ta and tb and demo.get(None, create=True) == (None, "")  # full
    assert demo.get(f"catalogueai_demo={ta}", create=False)[0] is a
    old = time.time() - 7200
    os.utime(demo.root / ta, (old, old))
    demo.sweep(force=True)
    assert not (demo.root / ta).exists() and (demo.root / tb).exists()
    assert demo.get(f"catalogueai_demo={ta}", create=False)[0] is demo.empty
    assert demo.get("catalogueai_demo=../../etc", create=False)[0] is demo.empty


def test_demo_may_bind_public_address_without_password(tmp_path, monkeypatch):
    srv = make_server(tmp_path / "ws", 0, "0.0.0.0", Security(demo=True))
    srv.server_close()
    with pytest.raises(SystemExit):
        make_server(tmp_path / "ws2", 0, "0.0.0.0", Security())
