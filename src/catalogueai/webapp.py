"""Small web UI on top of the build -> approve -> publish workflow.

Standard library only. It drives the same functions as the CLI (validate, create_build,
approve, publish), so there is one engine. Locally it binds to 127.0.0.1 with no login.
Hosted (``serve-cloud``), it needs CATALOGUEAI_PASSWORD (HTTP Basic login over HTTPS) and
refuses to listen on a public address without it.

Public, no login: ``/c/`` (the latest published build's web catalogue and its PDF) and
``/healthz``. Everything else, including drafts and dealer price lists, needs the login.

Workspace layout (the same folder the CLI's ``--workspace`` uses)::

    input/products.xlsx   input/photos/   drafts/<build-id>/   published/<build-id>/
"""
from __future__ import annotations

import base64
import email
import email.policy
import hmac
import html
import json
import mimetypes
import os
import shutil
import threading
import zipfile
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from urllib.parse import parse_qs, quote, unquote, urlparse

from .copywriter import get_copy_writer
from .loader import load_rows
from .publishing import (ApprovalError, PublishRefused, ValidationFailed, approve, create_build,
                         list_builds, publish)
from .sample import write_template
from .validate import format_report, validate

MAX_UPLOAD = 60 * 1024 * 1024
MAX_IMAGE = 20 * 1024 * 1024
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}
PUBLIC_PREFIX = "/c/"   # the published catalogue, open to buyers without a login
E = html.escape

CSS = """
:root{--b:#2f3b33;--ink:#1b1b22;--mut:#666;--line:#e3e3ea}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,sans-serif;color:var(--ink)}
header{background:var(--b);color:#fff;padding:18px 5vw}header h1{margin:0;font-size:24px}
main{padding:20px 5vw;max-width:1200px}section{margin-bottom:28px}
table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid var(--line);padding:8px;text-align:left;vertical-align:top}
.st{font-size:12px;padding:2px 8px;border-radius:99px;background:#eee}.st.approved,.st.published{background:#d8f0dc}
.st.invalid{background:#f6d6d6}pre{background:#fff7ed;border-radius:10px;padding:10px 14px;white-space:pre-wrap}
button,input[type=submit]{min-height:40px;padding:0 14px;border-radius:8px;border:1px solid var(--b);background:#fff;color:var(--b);cursor:pointer;font:inherit}
.pri{background:var(--b);color:#fff}input[type=text]{font:inherit;padding:8px;border:1px solid var(--line);border-radius:8px}
form.inline{display:inline}.msg{background:#eef6f0;border-radius:10px;padding:10px 14px}
"""


def _page(title: str, body: str) -> bytes:
    return (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
            f"<meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>{E(title)}</title><style>{CSS}</style></head><body><header><h1>catalogueai</h1></header>"
            f"<main>{body}</main></body></html>").encode()


def _safe_extract(zf: zipfile.ZipFile, dest: Path) -> int:
    """Copy image files out of a zip, flattened to their base names (drops any ../ parts)."""
    n = 0
    for info in zf.infolist():
        name = PurePosixPath(info.filename.replace("\\", "/")).name
        if info.is_dir() or not name or name.startswith(".") or Path(name).suffix.lower() not in IMAGE_EXT:
            continue
        if info.file_size > MAX_IMAGE:
            continue
        with zf.open(info) as src, open(dest / name, "wb") as out:
            shutil.copyfileobj(src, out)
        n += 1
    return n


def _within(base: Path, rel: str) -> Path | None:
    """The file at base/rel, or None if it is missing or outside base."""
    base = base.resolve()
    target = (base / unquote(rel)).resolve()
    return target if target.is_file() and base in target.parents else None


class App:
    def __init__(self, workspace: Path):
        self.ws = Path(workspace)
        self.xlsx = self.ws / "input" / "products.xlsx"
        self.photos = self.ws / "input" / "photos"
        self.flash = ""
        self.lock = threading.Lock()  # one change at a time; run a single instance

    # ---- public catalogue -------------------------------------------------
    def latest_published(self) -> Path | None:
        log = self.ws / "published" / "publish-log.json"
        if not log.is_file():
            return None
        entries = json.loads(log.read_text(encoding="utf-8"))
        for entry in reversed(entries):
            d = self.ws / "published" / str(entry.get("build_id", ""))
            if entry.get("build_id") and (d / "web" / "index.html").is_file():
                return d
        return None

    def public_file(self, rel: str) -> Path | None:
        d = self.latest_published()
        if d is None:
            return None
        if rel == "catalogue.pdf":
            return _within(d, "catalogue.pdf")
        return _within(d / "web", rel or "index.html")

    # ---- dashboard --------------------------------------------------------
    def dashboard(self, approver_default: str = "") -> bytes:
        parts = []
        if self.flash:
            parts.append(f"<p class=msg role=status>{self.flash}</p>")
            self.flash = ""
        parts.append("""<section><h2>1. Upload</h2>
<form method=post action=/upload enctype=multipart/form-data>
<p><label>Product sheet (.xlsx, "Products" sheet) <input type=file name=xlsx accept=.xlsx></label></p>
<p><label>Product photos (several files or one .zip) <input type=file name=photos multiple accept=".png,.jpg,.jpeg,.webp,.zip"></label></p>
<input class=pri type=submit value="Upload and check"></form>
<p><a href=/template>Download a blank template</a></p></section>""")
        if self.xlsx.is_file():
            try:
                issues = validate(load_rows(self.xlsx), self.photos)
                report = format_report(issues)
            except Exception as exc:  # noqa: BLE001 - an unreadable workbook is shown, not raised
                issues, report = [None], f"The workbook could not be read: {exc}"
            n_photos = len([p for p in self.photos.glob("*") if p.is_file()]) if self.photos.is_dir() else 0
            parts.append(f"<section><h2>2. Check and build</h2><p>Sheet uploaded, {n_photos} photo(s) on file.</p>"
                         f"<pre>{E(report)}</pre>")
            if not issues:
                parts.append("<form method=post action=/build><button class=pri>Build drafts</button></form>")
            else:
                parts.append("<p>Fix these rows in the sheet and upload it again.</p>")
            parts.append("</section>")
        builds = list_builds(self.ws)
        if builds:
            rows = []
            for b in reversed(builds):
                bid = E(b["build_id"])
                st = b["status"]
                cls = "invalid" if "invalid" in st else st
                acts = [f"<a href='/drafts/{quote(b['build_id'])}/web/index.html'>preview</a>",
                        f"<a href='/drafts/{quote(b['build_id'])}/catalogue.pdf'>PDF</a>"]
                if st in ("draft", "approval invalid (edited after approval)"):
                    acts.append(f"<form class=inline method=post action=/approve><input type=hidden name=build_id value='{bid}'>"
                                f"<label>Approved by <input type=text name=by required value='{E(approver_default)}'></label> "
                                f"<button class=pri>Approve</button></form>")
                if st == "approved":
                    acts.append(f"<form class=inline method=post action=/publish><input type=hidden name=build_id value='{bid}'>"
                                f"<button class=pri>Publish</button></form>")
                by = f" by {E(b['approved_by'])}" if b["approved_by"] else ""
                rows.append(f"<tr><td><code>{bid}</code><br><small>{E(b['created_at'])}</small></td>"
                            f"<td><span class='st {E(cls)}'>{E(st)}</span>{by}</td><td>{b['products']}</td>"
                            f"<td>{' · '.join(acts)}</td></tr>")
            parts.append("<section><h2>3. Approve and publish</h2><p>Nothing is published until a person approves "
                         "the build. Any change to a build's files after approval cancels the approval.</p>"
                         "<table><tr><th>Build</th><th>Status</th><th>Products</th><th></th></tr>"
                         + "".join(rows) + "</table></section>")
        if self.latest_published():
            parts.append("<section><h2>Published</h2><p>Public catalogue for buyers: <a href='/c/'>/c/</a> "
                         "(PDF: <a href='/c/catalogue.pdf'>/c/catalogue.pdf</a>). Dealer price lists stay private.</p></section>")
        return _page("catalogueai", "".join(parts))

    # ---- actions ------------------------------------------------------------
    def upload(self, ctype: str, body: bytes) -> None:
        msg = email.message_from_bytes(b"Content-Type: " + ctype.encode() + b"\r\n\r\n" + body,
                                       policy=email.policy.HTTP)
        self.photos.mkdir(parents=True, exist_ok=True)
        n_img, got_xlsx = 0, False
        for part in msg.iter_parts():
            field = part.get_param("name", header="content-disposition")
            fname = part.get_filename() or ""
            data = part.get_payload(decode=True) or b""
            if not data:
                continue
            safe = PurePosixPath(fname.replace("\\", "/")).name
            if field == "xlsx" and safe.lower().endswith(".xlsx"):
                self.xlsx.parent.mkdir(parents=True, exist_ok=True)
                self.xlsx.write_bytes(data)
                got_xlsx = True
            elif field == "photos":
                if safe.lower().endswith(".zip"):
                    tmp = self.photos / ".upload.zip"
                    tmp.write_bytes(data)
                    try:
                        with zipfile.ZipFile(tmp) as zf:
                            n_img += _safe_extract(zf, self.photos)
                    except zipfile.BadZipFile:
                        self.flash += "That .zip could not be opened. "
                    finally:
                        tmp.unlink(missing_ok=True)
                elif Path(safe).suffix.lower() in IMAGE_EXT and not safe.startswith(".") and len(data) <= MAX_IMAGE:
                    (self.photos / safe).write_bytes(data)
                    n_img += 1
        if not self.xlsx.is_file():
            self.flash += "Upload a product sheet (.xlsx) to start."
            return
        self.flash += f"{'Sheet saved. ' if got_xlsx else ''}{n_img} photo(s) saved."

    def action(self, path: str, form: dict) -> None:
        val = lambda k: form.get(k, [""])[0]  # noqa: E731
        try:
            if path == "/build":
                result = create_build(self.xlsx, self.photos, self.ws, writer=get_copy_writer())
                self.flash = f"Built {E(result.build_id)}. Preview it, then approve it."
            elif path == "/approve":
                rec = approve(self.ws, val("build_id"), val("by"))
                self.flash = f"Approved {E(rec['build_id'])} by {E(rec['approved_by'])}."
            elif path == "/publish":
                publish(self.ws, val("build_id") or None)
                self.flash = f"Published {E(val('build_id'))}. Buyers can open /c/."
            else:
                self.flash = "Unknown action."
        except ValidationFailed as exc:
            self.flash = "Build stopped. Fix these rows: <pre>" + E(str(exc)) + "</pre>"
        except FileNotFoundError:
            self.flash = "Upload a product sheet (.xlsx) first."
        except (ApprovalError, PublishRefused) as exc:
            self.flash = "Refused: " + E(str(exc))


@dataclass
class Security:
    """Login and request checks. Password None means local-only use with no login."""
    user: str = "admin"
    password: str | None = None
    allowed_origins: tuple[str, ...] = ()

    @classmethod
    def from_env(cls) -> "Security":
        origins = tuple(o.strip().rstrip("/").lower()
                        for o in os.environ.get("CATALOGUEAI_ALLOWED_ORIGINS", "").split(",") if o.strip())
        return cls(os.environ.get("CATALOGUEAI_USER", "admin"), os.environ.get("CATALOGUEAI_PASSWORD") or None, origins)

    def authorised(self, header: str | None) -> bool:
        if self.password is None:
            return True
        if not header or not header.startswith("Basic "):
            return False
        try:
            user, _, pw = base64.b64decode(header[6:]).decode("utf-8").partition(":")
        except Exception:  # noqa: BLE001 - a malformed header is simply unauthorised
            return False
        return hmac.compare_digest(user.encode(), self.user.encode()) & hmac.compare_digest(pw.encode(), self.password.encode())

    def same_origin(self, headers) -> bool:
        """Blocks cross-site form posts (CSRF): Origin or Referer must be this site."""
        src = headers.get("Origin") or headers.get("Referer")
        if not src:
            return self.password is None  # local tool: allow; hosted: browsers send Origin on POST
        u = urlparse(src)
        origin = f"{u.scheme}://{u.netloc}".lower()
        hosts = {h.lower() for h in (headers.get("Host"), headers.get("X-Forwarded-Host")) if h}
        return u.netloc.lower() in hosts or origin in self.allowed_origins


def make_handler(app: App, sec: Security | None = None):
    sec = sec or Security()

    class Handler(BaseHTTPRequestHandler):
        server_version = "catalogueai"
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

        def _file(self, f: Path, cache: str):
            self._send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream",
                       {"Cache-Control": cache})

        def _login_ok(self) -> bool:
            if sec.authorised(self.headers.get("Authorization")):
                return True
            self._send(401, b"Login required", "text/plain",
                       {"WWW-Authenticate": 'Basic realm="catalogueai", charset="UTF-8"'})
            return False

        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/healthz":
                return self._send(200, b"ok", "text/plain")
            if path == "/c" or path.startswith(PUBLIC_PREFIX):
                f = app.public_file(path[len(PUBLIC_PREFIX):] if path.startswith(PUBLIC_PREFIX) else "")
                if f:
                    return self._file(f, "no-cache" if f.suffix == ".html" else "public, max-age=3600")
                return self._send(404, b"No catalogue has been published yet.", "text/plain")
            if not self._login_ok():
                return
            if path == "/":
                return self._send(200, app.dashboard(os.environ.get("CATALOGUEAI_APPROVER", "")),
                                  extra={"X-Frame-Options": "DENY", "Cache-Control": "no-store"})
            if path == "/template":
                tmp = app.ws / ".template.xlsx"
                app.ws.mkdir(parents=True, exist_ok=True)
                write_template(tmp)
                data = tmp.read_bytes()
                tmp.unlink(missing_ok=True)
                return self._send(200, data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                  {"Content-Disposition": "attachment; filename=catalogueai-template.xlsx"})
            if path.startswith("/drafts/"):
                f = _within(app.ws / "drafts", path[len("/drafts/"):])
                if f:
                    return self._file(f, "no-store")
            self._send(404, b"Not found", "text/plain")

        def do_POST(self):
            if not self._login_ok():
                return
            if not sec.same_origin(self.headers):
                return self._send(403, b"This form must be sent from the catalogueai page itself.", "text/plain")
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
            self.send_response(303)
            self.send_header("Location", "/")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, fmt, *args):
            if os.environ.get("CATALOGUEAI_ACCESS_LOG"):
                super().log_message(fmt, *args)

    return Handler


LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")


def make_server(workspace, port: int = 8765, host: str = "127.0.0.1",
                sec: Security | None = None) -> ThreadingHTTPServer:
    sec = sec or Security.from_env()
    if host not in LOCAL_HOSTS and sec.password is None:
        raise SystemExit("Refusing to listen on a public address without CATALOGUEAI_PASSWORD set.")
    Path(workspace).mkdir(parents=True, exist_ok=True)
    return ThreadingHTTPServer((host, port), make_handler(App(Path(workspace)), sec))


def serve(workspace, port: int = 8765, host: str = "127.0.0.1", sec: Security | None = None) -> None:
    srv = make_server(workspace, port, host, sec)
    print(f"catalogueai running at http://{host}:{srv.server_address[1]}  (Ctrl+C to stop)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


def serve_from_env() -> None:
    """Container entry point: data folder, port and login all come from the environment."""
    serve(Path(os.environ.get("CATALOGUEAI_DATA", "/data")), int(os.environ.get("PORT", "8080")),
          os.environ.get("CATALOGUEAI_HOST", "0.0.0.0"))
