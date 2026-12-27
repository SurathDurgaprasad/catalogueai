"""Small local web UI: upload, review drafts, edit, approve, publish, download.

Standard library only. Locally it binds to 127.0.0.1 with no login. Hosted, it needs
CATALOGUEAI_PASSWORD (HTTP Basic login over HTTPS) and refuses to start without it.
The published catalogue page is public at /c/; everything else needs the login.
"""
from __future__ import annotations

import base64
import email
import email.policy
import hmac
import html
import os
import threading
import mimetypes
import shutil
import zipfile
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from urllib.parse import parse_qs, quote, unquote, urlparse

from .approval import APPROVED, ApprovalStore
from .pipeline import Project, draft, publish

MAX_UPLOAD = 60 * 1024 * 1024
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}
E = html.escape

CSS = """
:root{--b:#2b2d7c;--ink:#1b1b22;--mut:#666;--line:#e3e3ea}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,sans-serif;color:var(--ink)}
header{background:var(--b);color:#fff;padding:18px 5vw}header h1{margin:0;font-size:24px}
main{padding:20px 5vw;max-width:1200px}section{margin-bottom:28px}
.card{border:1px solid var(--line);border-radius:12px;padding:14px;margin:10px 0;display:grid;grid-template-columns:120px 1fr;gap:14px}
.card img{width:120px;height:120px;object-fit:cover;border-radius:8px}
.st{font-size:12px;padding:2px 8px;border-radius:99px;background:#eee}.st.approved{background:#d8f0dc}.st.rejected{background:#f6d6d6}
.warn{color:#9a3412}button,input[type=submit]{min-height:40px;padding:0 14px;border-radius:8px;border:1px solid var(--b);background:#fff;color:var(--b);cursor:pointer;font:inherit}
.pri{background:var(--b);color:#fff}textarea,input[type=text]{width:100%;font:inherit;padding:8px;border:1px solid var(--line);border-radius:8px}
form.inline{display:inline}.msg{background:#f3f4ff;border-radius:10px;padding:10px 14px}
"""


def _page(title: str, body: str) -> bytes:
    return (f"<!DOCTYPE html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
            f"<title>{E(title)}</title><style>{CSS}</style></head><body><header><h1>CatalogueAI</h1></header>"
            f"<main>{body}</main></body></html>").encode()


def _safe_extract(zf: zipfile.ZipFile, dest: Path) -> int:
    n = 0
    for info in zf.infolist():
        name = PurePosixPath(info.filename).name  # flatten, drops any ../ parts
        if info.is_dir() or not name or name.startswith(".") or Path(name).suffix.lower() not in IMAGE_EXT:
            continue
        if info.file_size > 20 * 1024 * 1024:
            continue
        with zf.open(info) as src, open(dest / name, "wb") as out:
            shutil.copyfileobj(src, out)
        n += 1
    return n


class App:
    def __init__(self, project: Project):
        self.p = project
        self.flash = ""
        self.lock = threading.Lock()  # one change at a time; run a single instance

    def dashboard(self) -> bytes:
        res = self.p.load() if self.p.xlsx.exists() else None
        store = ApprovalStore(self.p.store_path)
        parts = []
        if self.flash:
            parts.append(f"<p class='msg'>{self.flash}</p>")
            self.flash = ""
        parts.append("""<section><h2>1. Upload</h2>
<form method=post action=/upload enctype=multipart/form-data>
<p>Price list (.xlsx) <input type=file name=xlsx accept=.xlsx></p>
<p>Product photos (several files or one .zip) <input type=file name=images multiple accept=".png,.jpg,.jpeg,.webp,.zip"></p>
<input class=pri type=submit value="Upload and write drafts"></form>
<p><a href=/template>Download a blank template</a></p></section>""")
        if res:
            for e in res.errors:
                parts.append(f"<p class=warn>Error: {E(e)}</p>")
            for w in res.warnings:
                parts.append(f"<p class=warn>Note: {E(w)}</p>")
        if res and res.catalogue and store.data:
            approved = sum(1 for p in res.catalogue.products if store.status(p.sku) == APPROVED)
            parts.append(f"<section><h2>2. Review and approve ({approved} of {len(res.catalogue.products)} approved)</h2>"
                         "<p>Copy is written only from your spreadsheet. Nothing is published until you approve it.</p>"
                         "<form class=inline method=post action=/approve-clean><button>Approve all without warnings</button></form>")
            for p in res.catalogue.products:
                e = store.data.get(p.sku)
                if not e:
                    continue
                c = e["copy"]
                st = e["status"]
                img = f"/img/{quote(p.image_file)}" if p.image_file else ""
                warns = "".join(f"<li class=warn>{E(x)}</li>" for x in e["problems"])
                parts.append(f"""<div class=card><div>{f"<img src='{img}' alt=''>" if img else ""}</div><div>
<b>{E(p.name)}</b> <span class='st {E(st)}'>{E(st)}</span> <small>{E(p.sku)} · {E(p.category)}</small>
<form method=post action=/edit><input type=hidden name=sku value='{E(p.sku)}'>
<p><textarea name=summary rows=2>{E(c['summary'])}</textarea></p>
<p><textarea name=highlights rows=3>{E(chr(10).join(c['highlights']))}</textarea></p>
<ul>{warns}</ul><button>Save edit</button></form>
<form class=inline method=post action=/approve><input type=hidden name=sku value='{E(p.sku)}'>{"<input type=hidden name=force value=1>" if e["problems"] else ""}<button class=pri>{"Approve anyway" if e["problems"] else "Approve"}</button></form>
<form class=inline method=post action=/reject><input type=hidden name=sku value='{E(p.sku)}'><button>Hold back</button></form>
</div></div>""")
            parts.append("</section><section><h2>3. Publish</h2><form method=post action=/publish>"
                         "<button class=pri>Build catalogue from approved products</button></form>")
            manifest = self.p.out / "publish" / "manifest.json"
            if manifest.exists():
                parts.append("<p>Public catalogue page for buyers: <a href='/c/'>/c/</a></p>")
                links = [("PDF catalogue", next((f.name for f in (self.p.out / "publish").glob("*.pdf")), "")),
                         ("Catalogue page", "site/index.html"), ("WhatsApp texts", "whatsapp-messages.txt")]
                parts.append("<p>" + " · ".join(f"<a href='/out/{quote(h)}'>{E(t)}</a>" for t, h in links if h) + "</p>")
                cards = sorted((self.p.out / "publish" / "cards").glob("*.png"))
                parts.append("<p>" + " ".join(f"<a href='/out/cards/{quote(c.name)}'>{E(c.stem)}</a>" for c in cards) + "</p>")
            parts.append("</section>")
        return _page("CatalogueAI", "".join(parts))

    def upload(self, ctype: str, body: bytes) -> None:
        msg = email.message_from_bytes(b"Content-Type: " + ctype.encode() + b"\r\n\r\n" + body,
                                       policy=email.policy.HTTP)
        self.p.images.mkdir(parents=True, exist_ok=True)
        n_img = 0
        got_xlsx = False
        for part in msg.iter_parts():
            field = part.get_param("name", header="content-disposition")
            fname = part.get_filename() or ""
            data = part.get_payload(decode=True) or b""
            if not data:
                continue
            if field == "xlsx" and fname.lower().endswith(".xlsx"):
                self.p.xlsx.parent.mkdir(parents=True, exist_ok=True)
                self.p.xlsx.write_bytes(data)
                got_xlsx = True
            elif field == "images":
                safe = PurePosixPath(fname.replace("\\", "/")).name
                if safe.lower().endswith(".zip"):
                    tmp = self.p.images / ".upload.zip"
                    tmp.write_bytes(data)
                    try:
                        with zipfile.ZipFile(tmp) as zf:
                            n_img += _safe_extract(zf, self.p.images)
                    except zipfile.BadZipFile:
                        self.flash += "That .zip could not be opened. "
                    tmp.unlink(missing_ok=True)
                elif Path(safe).suffix.lower() in IMAGE_EXT and not safe.startswith("."):
                    (self.p.images / safe).write_bytes(data)
                    n_img += 1
        if not self.p.xlsx.exists():
            self.flash += "Upload a price list (.xlsx) to start."
            return
        res, events = draft(self.p)
        self.flash += (f"{'New price list saved. ' if got_xlsx else ''}{n_img} photos saved. "
                       f"{len(events)} drafts written or updated." if res.catalogue else "Fix the errors below and upload again.")

    def action(self, path: str, form: dict) -> None:
        res = self.p.load()
        if not res.catalogue:
            self.flash = "Fix the workbook errors first."
            return
        store = ApprovalStore(self.p.store_path)
        by_sku = {p.sku: p for p in res.catalogue.products}
        sku = form.get("sku", [""])[0]
        if path == "/edit" and sku in store.data:
            probs = store.edit(sku, by_sku[sku], res.catalogue.business,
                               summary=form.get("summary", [""])[0],
                               highlights=form.get("highlights", [""])[0].splitlines())
            self.flash = f"Saved {E(sku)}." + (f" Check {len(probs)} warning(s) before approving." if probs else "")
        elif path == "/approve" and sku in store.data:
            store.approve(sku, "owner", accept_warnings=bool(form.get("force")))
            self.flash = f"Approved {E(sku)}."
        elif path == "/reject" and sku in store.data:
            store.reject(sku)
            self.flash = f"{E(sku)} is held back."
        elif path == "/approve-clean":
            n = 0
            for s, e in store.data.items():
                if not e["problems"] and e["status"] != APPROVED:
                    store.approve(s, "owner")
                    n += 1
            self.flash = f"Approved {n} drafts."
        elif path == "/publish":
            store.save()
            try:
                rep = publish(self.p)
                self.flash = (f"Published {len(rep.published)} products ({rep.pages} PDF pages). "
                              f"Held back: {E(', '.join(rep.held_back)) or 'none'}.")
            except ValueError as exc:
                self.flash = E(str(exc))
            return
        store.save()


def _within(base: Path, rel: str) -> Path | None:
    target = (base / unquote(rel)).resolve()
    return target if target.is_file() and base.resolve() in target.parents else None


@dataclass
class Security:
    """Login and request checks. Password None means local-only use with no login."""
    user: str = "admin"
    password: str | None = None
    allowed_origins: tuple[str, ...] = ()

    @classmethod
    def from_env(cls) -> "Security":
        origins = tuple(o.strip().rstrip("/").lower() for o in os.environ.get("CATALOGUEAI_ALLOWED_ORIGINS", "").split(",") if o.strip())
        return cls(os.environ.get("CATALOGUEAI_USER", "admin"), os.environ.get("CATALOGUEAI_PASSWORD") or None, origins)

    def authorised(self, header: str | None) -> bool:
        if self.password is None:
            return True
        if not header or not header.startswith("Basic "):
            return False
        try:
            user, _, pw = base64.b64decode(header[6:]).decode("utf-8").partition(":")
        except Exception:  # noqa: BLE001 - malformed header is simply unauthorised
            return False
        return hmac.compare_digest(user.encode(), self.user.encode()) & hmac.compare_digest(pw.encode(), self.password.encode())

    def same_origin(self, headers) -> bool:
        """Blocks cross-site form posts (CSRF): Origin or Referer must be this site."""
        src = headers.get("Origin") or headers.get("Referer")
        if not src:
            return self.password is None  # local tool: allow; hosted: browsers always send Origin on POST
        u = urlparse(src)
        origin = f"{u.scheme}://{u.netloc}".lower()
        hosts = {h.lower() for h in (headers.get("Host"), headers.get("X-Forwarded-Host")) if h}
        return u.netloc.lower() in hosts or origin in self.allowed_origins


PUBLIC_PREFIX = "/c/"   # the published catalogue page, open to buyers without a login


def make_handler(app: App, sec: Security | None = None):
    sec = sec or Security()

    class H(BaseHTTPRequestHandler):
        server_version = "CatalogueAI"
        sys_version = ""

        def _send(self, code, body: bytes, ctype="text/html; charset=utf-8", extra=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "same-origin")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _redirect(self):
            self.send_response(303)
            self.send_header("Location", "/")
            self.end_headers()

        def _login_ok(self) -> bool:
            if sec.authorised(self.headers.get("Authorization")):
                return True
            self._send(401, b"Login required", "text/plain", {"WWW-Authenticate": 'Basic realm="CatalogueAI", charset="UTF-8"'})
            return False

        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/healthz":
                return self._send(200, b"ok", "text/plain")
            if path in ("/c", PUBLIC_PREFIX) or path.startswith(PUBLIC_PREFIX):
                rel = path[len(PUBLIC_PREFIX):] if path.startswith(PUBLIC_PREFIX) else ""
                f = _within(app.p.out / "publish" / "site", rel or "index.html")
                if f:
                    cache = "no-cache" if f.suffix == ".html" else "public, max-age=3600"
                    return self._send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream",
                                      {"Cache-Control": cache})
                return self._send(404, b"No catalogue has been published yet.", "text/plain")
            if not self._login_ok():
                return
            frame = {"X-Frame-Options": "DENY", "Cache-Control": "no-store"}
            if path == "/":
                return self._send(200, app.dashboard(), extra=frame)
            if path == "/template":
                from .excel_io import write_template
                tmp = app.p.out / "blank-template.xlsx"
                tmp.parent.mkdir(parents=True, exist_ok=True)
                write_template(tmp)
                return self._send(200, tmp.read_bytes(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                  {"Content-Disposition": "attachment; filename=catalogueai-template.xlsx"})
            for prefix, base in (("/img/", app.p.images), ("/out/", app.p.out / "publish")):
                if path.startswith(prefix):
                    f = _within(base, path[len(prefix):])
                    if f:
                        return self._send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream",
                                          {"Cache-Control": "no-store"})
            self._send(404, b"Not found", "text/plain")

        def do_POST(self):
            if not self._login_ok():
                return
            if not sec.same_origin(self.headers):
                return self._send(403, b"This form must be sent from the CatalogueAI page itself.", "text/plain")
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_UPLOAD:
                return self._send(413, b"Upload too large", "text/plain")
            body = self.rfile.read(n)
            path = urlparse(self.path).path
            with app.lock:
                if path == "/upload":
                    app.upload(self.headers.get("Content-Type", ""), body)
                else:
                    app.action(path, parse_qs(body.decode("utf-8", "replace")))
            self._redirect()

        def log_message(self, fmt, *args):
            if os.environ.get("CATALOGUEAI_ACCESS_LOG"):
                super().log_message(fmt, *args)
    return H


def serve(project: Project, port: int = 8765, host: str = "127.0.0.1", sec: Security | None = None) -> None:
    sec = sec or Security.from_env()
    if host not in ("127.0.0.1", "localhost", "::1") and sec.password is None:
        raise SystemExit("Refusing to listen on a public address without CATALOGUEAI_PASSWORD set.")
    project.out.mkdir(parents=True, exist_ok=True)
    srv = ThreadingHTTPServer((host, port), make_handler(App(project), sec))
    print(f"CatalogueAI running at http://{host}:{port}  (Ctrl+C to stop)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


def serve_from_env() -> None:
    """Container entry point: data folder, port and login all come from the environment."""
    data = Path(os.environ.get("CATALOGUEAI_DATA", "/data"))
    project = Project(data / "input.xlsx", data / "images", data / "out")
    serve(project, int(os.environ.get("PORT", "8080")), os.environ.get("CATALOGUEAI_HOST", "0.0.0.0"))
