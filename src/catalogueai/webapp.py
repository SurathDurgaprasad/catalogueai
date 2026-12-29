"""Small web UI on top of the build -> approve -> publish workflow.

Standard library only. It drives the same functions as the CLI (validate, create_build,
approve, publish), so there is one engine. Locally it binds to 127.0.0.1 with no login.
Hosted (``serve-cloud``), it needs CATALOGUEAI_PASSWORD (HTTP Basic login over HTTPS) and
refuses to listen on a public address without it.

Public, no login: ``/c/`` (the latest published build's web catalogue and its PDF),
``/healthz``, ``/assets/byok.js`` and ``POST /api/copy`` (writes one product description,
with the caller's own Claude key or the template). Everything else, including drafts and
dealer price lists, needs the login.

Bring your own key: AI copy uses the visitor's own Anthropic key, sent per request in the
``X-Anthropic-Key`` header. The key is used for that request only. It is never stored,
logged or returned. Without it the template writer is used.

Public demo mode (``CATALOGUEAI_PUBLIC_DEMO=1``, used on Hugging Face Spaces): no login,
and every visitor gets a private, temporary workspace tied to a browser cookie, deleted
after ``CATALOGUEAI_DEMO_TTL_HOURS`` (default 2).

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
import re
import secrets
import shutil
import threading
import time
import zipfile
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from urllib.parse import parse_qs, quote, unquote, urlparse

from importlib import resources

from .copywriter import KEY_HEADER, TemplateCopyWriter, generate_copy, server_key_allowed, writer_for_request
from .loader import load_rows
from .models import Product
from .publishing import (ApprovalError, PublishRefused, ValidationFailed, approve, create_build,
                         list_builds, publish)
from .sample import generate_sample, write_template
from .validate import format_report, validate

MAX_UPLOAD = 60 * 1024 * 1024
MAX_IMAGE = 20 * 1024 * 1024
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}
PUBLIC_PREFIX = "/c/"   # the published catalogue, open to buyers without a login
E = html.escape
REPO_URL = "https://github.com/SurathDurgaprasad/catalogueai"
KEYS_URL = "https://platform.claude.com/settings/keys"
# Browser origins allowed to call /api/copy (the GitHub Pages demo and local development).
# CATALOGUEAI_CORS_ORIGINS adds more, comma-separated.
CORS_ORIGINS = ("https://surathdurgaprasad.github.io",)
CORS_LOCAL = re.compile(r"^http://(localhost|127\.0\.0\.1)(:\d{1,5})?$")
MAX_API_BODY = 32 * 1024

CSS = """
:root{color-scheme:light dark;--ground:#f5f5f1;--paper:#fff;--sunk:#ecebe5;--ink:#251a12;--muted:#5f5348;--line:#dcd9d0;
--act:#2c3e8f;--on-act:#fff;--brass:#b98b2f;--terra:#b3502f;--ok:#dcece9;--ok-bar:#1f8a7f;--flag:#f6e3da;--flag-bar:#b3502f;
--disp:Gloock,Georgia,"Times New Roman",serif;--body:"Schibsted Grotesk","Segoe UI",system-ui,sans-serif}
@media(prefers-color-scheme:dark){:root:not([data-theme=light]){--ground:#1b1511;--paper:#251d17;--sunk:#2c231c;--ink:#f1ebe3;
--muted:#c2b6a8;--line:#3d3229;--act:#a9b6f5;--on-act:#141a3a;--ok:#173431;--flag:#3f2419}}
:root[data-theme=light]{color-scheme:light}
:root[data-theme=dark]{color-scheme:dark;--ground:#1b1511;--paper:#251d17;--sunk:#2c231c;--ink:#f1ebe3;--muted:#c2b6a8;
--line:#3d3229;--act:#a9b6f5;--on-act:#141a3a;--ok:#173431;--flag:#3f2419}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--ground);color:var(--ink);font:16px/1.55 var(--body);-webkit-font-smoothing:antialiased}
h1,h2,h3{font-family:var(--disp);font-weight:400;line-height:1.08;margin:0}
p{margin:0}a{color:var(--act);text-underline-offset:3px}
:focus-visible{outline:3px solid var(--act);outline-offset:3px;border-radius:4px}
.top{padding:14px max(5vw,16px);border-bottom:1px solid var(--line);background:var(--paper)}
.top .in,main{max-width:1100px;margin:0 auto}
.mark{display:inline-flex;align-items:center;gap:10px;font-family:var(--disp);font-size:24px;color:var(--ink);text-decoration:none}
.mark svg{width:30px;height:30px}
main{padding:28px max(5vw,16px) 56px;display:grid;gap:22px}
.intro h1{font-size:clamp(30px,4vw,42px)}.intro p{color:var(--muted);margin-top:8px;max-width:62ch}
section.step{background:var(--paper);border:1px solid var(--line);border-radius:16px;padding:clamp(18px,3vw,26px);display:grid;gap:14px}
section.step>h2{display:flex;gap:12px;align-items:center;font-size:clamp(24px,3vw,30px)}
section.step>h2 i{font-style:normal;flex:0 0 36px;height:36px;border-radius:50%;display:grid;place-items:center;
font:700 16px/1 var(--body);border:1.5px solid var(--ink)}
section.step.done>h2 i{background:var(--ink);color:var(--ground)}
.hint{color:var(--muted);font-size:15px;max-width:68ch}
.files{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(280px,100%),1fr));gap:12px}
.drop{display:grid;gap:6px;padding:16px;border:1.5px dashed var(--line);border-radius:12px;background:var(--ground);cursor:pointer}
.drop:hover{border-color:var(--act)}.drop b{font-weight:500}.drop small{color:var(--muted);font-size:14px}
.drop input{font:inherit;font-size:16px;max-width:100%}
.row{display:flex;flex-wrap:wrap;gap:10px 16px;align-items:center}
button,input[type=submit]{min-height:44px;padding:0 18px;border-radius:999px;border:1.5px solid var(--act);background:transparent;
color:var(--act);cursor:pointer;font:500 16px/1 var(--body)}
.pri{background:var(--act);color:var(--on-act)}
input[type=text]{font:inherit;font-size:16px;min-height:44px;padding:8px 12px;border:1.5px solid var(--line);border-radius:10px;
background:var(--ground);color:var(--ink);width:14em;max-width:100%}
input[type=text]:focus{border-color:var(--act)}
pre{margin:0;background:var(--sunk);border-left:4px solid var(--brass);border-radius:4px 10px 10px 4px;padding:12px 14px;
white-space:pre-wrap;word-break:break-word;font:14px/1.6 ui-monospace,Consolas,monospace}
pre.good{background:var(--ok);border-color:var(--ok-bar)}pre.bad{background:var(--flag);border-color:var(--flag-bar)}
.tw{overflow-x:auto}
table{border-collapse:collapse;width:100%;min-width:560px}
td,th{border-bottom:1px solid var(--line);padding:12px 10px 12px 0;text-align:left;vertical-align:top}
th{color:var(--muted);font-weight:500;font-size:14px}
td small{color:var(--muted)}
.st{display:inline-block;font-size:14px;padding:2px 10px;border-radius:99px;background:var(--sunk)}
.st.approved,.st.published{background:var(--ok)}.st.invalid{background:var(--flag)}
.acts{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center}
.acts>a{display:inline-flex;align-items:center;min-height:44px}
form.inline{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.msg{background:var(--ok);border-left:4px solid var(--ok-bar);border-radius:4px 12px 12px 4px;padding:12px 16px}
.msg pre{margin-top:8px}
.live{background:var(--ink);color:var(--ground);border-color:var(--ink)}.live a{color:inherit}
.live :focus-visible{outline-color:var(--ground)}
.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.keybox{border-style:dashed}
.keybox>h2{font-size:clamp(22px,2.6vw,26px)}
.kst{display:inline-flex;gap:8px;align-items:center;justify-self:start;font-weight:500;font-size:15px;padding:6px 14px;border-radius:999px;background:var(--sunk)}
.kst::before{content:"";flex:0 0 9px;height:9px;border-radius:50%;background:var(--brass)}
.kst.on{background:var(--ok)}.kst.on::before{background:var(--ok-bar)}
.kf{display:grid;gap:10px;max-width:600px}
.kf .l{font-weight:500}
input[type=password]{font:inherit;font-size:16px;min-height:44px;padding:8px 12px;border:1.5px solid var(--line);border-radius:10px;
background:var(--ground);color:var(--ink);width:100%}
input[type=password]:focus{border-color:var(--act)}input[aria-invalid=true]{border-color:var(--flag-bar)}
.kf small{color:var(--muted);font-size:14px}
.kmsg{font-size:15px;padding:8px 12px;border-radius:4px 10px 10px 4px;background:var(--ok);border-left:4px solid var(--ok-bar)}
.kmsg.bad{background:var(--flag);border-color:var(--flag-bar)}
.chk{display:flex;gap:10px;align-items:center;min-height:44px;cursor:pointer}
.chk input{width:20px;height:20px;accent-color:var(--act)}
[hidden]{display:none!important}
@media(prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
"""

MARK = ('<svg viewBox="0 0 30 30" aria-hidden="true"><rect x="4" y="6" width="12" height="20" rx="2" fill="#2c3e8f" '
        'transform="rotate(-14 10 26)"/><rect x="9" y="5" width="12" height="20" rx="2" fill="#b3502f" '
        'transform="rotate(-2 15 25)"/><rect x="14" y="5" width="12" height="20" rx="2" fill="#b98b2f" '
        'transform="rotate(12 20 25)"/></svg>')
FONTS = ("<link rel='preconnect' href='https://fonts.googleapis.com'>"
         "<link rel='preconnect' href='https://fonts.gstatic.com' crossorigin>"
         "<link rel='stylesheet' href='https://fonts.googleapis.com/css2?family=Gloock&"
         "family=Schibsted+Grotesk:wght@400;500;700&display=swap'>")


def _page(title: str, body: str) -> bytes:
    return (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
            f"<meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>{E(title)}</title>{FONTS}<style>{CSS}</style>"
            f"<script src='/assets/byok.js' defer></script></head><body>"
            f"<header class=top><div class=in><a class=mark href='/'>{MARK}CatalogueAI</a></div></header>"
            f"<main>{body}</main></body></html>").encode()


TEMPLATE_MODE = "Template mode: add your Claude key for AI-written results"

KEY_PANEL = f"""
<section class='step keybox' aria-labelledby=key-h data-byok>
<h2 id=key-h>AI-written descriptions (optional)</h2>
<p class=kst data-byok-state>{TEMPLATE_MODE}</p>
<form class=kf data-byok-form novalidate>
<label class=l for=byok-key>Your Claude API key</label>
<input id=byok-key type=password name=claude-key autocomplete=off autocapitalize=off spellcheck=false
 aria-describedby="byok-help byok-msg" data-byok-input>
<small id=byok-help>Your key stays in this browser. It is sent only with your own AI requests and is never stored on our
server. Get a key at <a href='{KEYS_URL}' target=_blank rel=noopener>{KEYS_URL}</a>. Usage is billed to your own
Anthropic account.</small>
<p id=byok-msg class=kmsg role=status aria-live=polite hidden data-byok-msg></p>
<label class=chk><input type=checkbox data-byok-remember> Remember on this device</label>
<div class=row><button class=pri type=submit>Save key</button><button type=button data-byok-forget>Remove key</button></div>
</form>
<noscript><p class=hint>Turn on JavaScript to use your own key. Without it, builds use template copy.</p></noscript>
</section>"""


def _step(n: int, title: str, done: bool, body: str) -> str:
    state = " done" if done else ""
    label = f"Step {n}{', done' if done else ''}: "
    return (f"<section class='step{state}'><h2><i aria-hidden=true>{n}</i><span class=vh>{label}</span>{title}</h2>"
            f"{body}</section>")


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
    def dashboard(self, approver_default: str = "", notice: str = "") -> bytes:
        builds = list_builds(self.ws)
        published = self.latest_published()
        parts = ["<div class=intro><h1>Your catalogue builds</h1><p>Upload the product sheet and photos, read the "
                 "row-by-row check, build drafts, then approve and publish. Nothing reaches buyers until a person "
                 "approves it.</p></div>"]
        if notice:
            parts.append(f"<div class=msg>{notice}</div>")
        if self.flash:
            parts.append(f"<div class=msg role=status>{self.flash}</div>")
            self.flash = ""
        parts.append(KEY_PANEL)
        parts.append(_step(1, "Upload", self.xlsx.is_file(), """
<form method=post action=/upload enctype=multipart/form-data>
<div class=files>
<label class=drop><b>Product sheet (.xlsx, "Products" sheet)</b><small>One row per product. Uploading a new sheet replaces the old one.</small>
<input type=file name=xlsx accept=.xlsx></label>
<label class=drop><b>Product photos (several files or one .zip)</b><small>PNG, JPG or WebP. File names must match the photo column.</small>
<input type=file name=photos multiple accept=".png,.jpg,.jpeg,.webp,.zip"></label>
</div>
<p class=row style="margin-top:14px"><input class=pri type=submit value="Upload and check">
<a href=/template>Download a blank template</a></p></form>
<form method=post action=/sample class=row><button type=submit>Load the sample sheet and photos</button>
<span class=hint>12 made-up kitchenware products, to see every output before you upload your own.</span></form>"""))
        if self.xlsx.is_file():
            try:
                issues = validate(load_rows(self.xlsx), self.photos)
                report = format_report(issues)
            except Exception as exc:  # noqa: BLE001 - an unreadable workbook is shown, not raised
                issues, report = [None], f"The workbook could not be read: {exc}"
            n_photos = len([p for p in self.photos.glob("*") if p.is_file()]) if self.photos.is_dir() else 0
            body = (f"<p>Sheet uploaded, {n_photos} photo(s) on file.</p>"
                    f"<pre class={'bad' if issues else 'good'}>{E(report)}</pre>")
            if not issues:
                body += ("<form method=post action=/build class=row data-ai-post data-busy='Building the drafts'>"
                         "<button class=pri>Build drafts</button>"
                         "<span class=hint>Makes the PDF, web catalogue, WhatsApp cards and price lists as a draft. "
                         "Descriptions come from Claude with your key, or from the template without one.</span>"
                         f"<span class=kst data-byok-state>{TEMPLATE_MODE}</span></form>")
            else:
                body += "<p>Fix these rows in the sheet and upload it again.</p>"
            parts.append(_step(2, "Check and build", bool(builds), body))
        if builds:
            rows = []
            for b in reversed(builds):
                bid = E(b["build_id"])
                st = b["status"]
                cls = "invalid" if "invalid" in st else st
                acts = [f"<a href='/drafts/{quote(b['build_id'])}/web/index.html'>Preview the web catalogue</a>",
                        f"<a href='/drafts/{quote(b['build_id'])}/catalogue.pdf'>Open the PDF</a>"]
                if st in ("draft", "approval invalid (edited after approval)"):
                    acts.append(f"<form class=inline method=post action=/approve><input type=hidden name=build_id value='{bid}'>"
                                f"<label>Approved by <input type=text name=by required autocomplete=name value='{E(approver_default)}'></label> "
                                f"<button class=pri>Approve</button></form>")
                if st == "approved":
                    acts.append(f"<form class=inline method=post action=/publish><input type=hidden name=build_id value='{bid}'>"
                                f"<button class=pri>Publish</button></form>")
                by = f" by {E(b['approved_by'])}" if b["approved_by"] else ""
                rows.append(f"<tr><td><code>{bid}</code><br><small>{E(b['created_at'])}</small></td>"
                            f"<td><span class='st {E(cls)}'>{E(st)}</span>{by}</td><td>{b['products']}</td>"
                            f"<td><div class=acts>{''.join(acts)}</div></td></tr>")
            parts.append(_step(3, "Approve and publish", published is not None,
                               "<p class=hint>Nothing is published until a person approves the build. Any change to a "
                               "build's files after approval cancels the approval.</p>"
                               "<div class=tw><table><tr><th>Build</th><th>Status</th><th>Products</th><th>Actions</th></tr>"
                               + "".join(rows) + "</table></div>"))
        if published:
            parts.append("<section class='step live'><h2>Published</h2><p>Public catalogue for buyers: <a href='/c/'>/c/</a> "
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

    def load_sample(self) -> None:
        generate_sample(self.ws / "input")
        self.flash = "Loaded the sample sheet and 12 photos. Read the check, then build the drafts."

    def action(self, path: str, form: dict, writer=None) -> None:
        val = lambda k: form.get(k, [""])[0]  # noqa: E731
        try:
            if path == "/build":
                writer = writer or TemplateCopyWriter()
                result = create_build(self.xlsx, self.photos, self.ws, writer=writer)
                self.flash = f"Built {E(result.build_id)}. {_copy_summary(result.path)} Preview it, then approve it."
            elif path == "/sample":
                self.load_sample()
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


def _copy_summary(build_dir: Path) -> str:
    """One sentence on who wrote the descriptions, from the build's copy-report.json."""
    try:
        report = json.loads((build_dir / "copy-report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    items = list(report.get("products", {}).values())
    if report.get("writer") != "llm":
        return "Descriptions: template copy (add your Claude key for AI-written results)."
    by_ai = sum(1 for r in items if r.get("source") == "llm")
    errors = [r.get("error") for r in items if r.get("error")]
    text = f"Claude wrote {by_ai} of {len(items)} descriptions with your key."
    if by_ai < len(items):
        text += f" {len(items) - by_ai} used the template instead (the facts check or an error, see copy-report.json)."
    if errors and by_ai == 0:
        text += f" Reason: {E(errors[0])}"
    return text


@dataclass
class Security:
    """Login and request checks. Password None means no login (local use, or the public demo)."""
    user: str = "admin"
    password: str | None = None
    allowed_origins: tuple[str, ...] = ()
    demo: bool = False

    @classmethod
    def from_env(cls) -> "Security":
        origins = tuple(o.strip().rstrip("/").lower()
                        for o in os.environ.get("CATALOGUEAI_ALLOWED_ORIGINS", "").split(",") if o.strip())
        return cls(os.environ.get("CATALOGUEAI_USER", "admin"), os.environ.get("CATALOGUEAI_PASSWORD") or None, origins,
                   os.environ.get("CATALOGUEAI_PUBLIC_DEMO", "") == "1")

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
            # local tool: allow; hosted or public demo: browsers send Origin on POST
            return self.password is None and not self.demo
        u = urlparse(src)
        origin = f"{u.scheme}://{u.netloc}".lower()
        hosts = {h.lower() for h in (headers.get("Host"), headers.get("X-Forwarded-Host")) if h}
        return u.netloc.lower() in hosts or origin in self.allowed_origins


class RateLimiter:
    """At most ``limit`` calls per ``window`` seconds for each caller (in memory, one process)."""

    def __init__(self, limit: int, window: float = 60.0):
        self.limit, self.window = limit, window
        self.hits: dict[str, list[float]] = {}
        self.lock = threading.Lock()

    def allow(self, who: str) -> bool:
        now = time.monotonic()
        with self.lock:
            if len(self.hits) > 10_000:
                self.hits.clear()
            recent = [t for t in self.hits.get(who, []) if now - t < self.window]
            ok = len(recent) < self.limit
            if ok:
                recent.append(now)
            self.hits[who] = recent
            return ok


SESSION_COOKIE = "catalogueai_demo"
_TOKEN = re.compile(r"^[A-Za-z0-9_-]{32}$")


def _cookie_token(header: str | None) -> str:
    for part in (header or "").split(";"):
        name, _, value = part.strip().partition("=")
        if name == SESSION_COOKIE and _TOKEN.match(value):
            return value
    return ""


class DemoSessions:
    """Public demo: one private, temporary workspace per browser, found by a random cookie.

    Nothing is created until a visitor's first form post. Workspaces untouched for
    ``ttl_hours`` are deleted. At most ``max_sessions`` exist at once.
    """

    def __init__(self, root, ttl_hours: float = 2.0, max_sessions: int = 200):
        self.root = Path(root) / "demo-sessions"
        self.ttl = ttl_hours * 3600
        self.max = max_sessions
        self.apps: dict[str, App] = {}
        self.lock = threading.Lock()
        self._swept = 0.0
        self.empty = App(self.root / "_none")  # read-only stand-in for visitors with no workspace yet

    @classmethod
    def from_env(cls, root) -> "DemoSessions":
        return cls(root, float(os.environ.get("CATALOGUEAI_DEMO_TTL_HOURS") or 2),
                   int(os.environ.get("CATALOGUEAI_DEMO_MAX_SESSIONS") or 200))

    def sweep(self, force: bool = False) -> None:
        now = time.time()
        if not force and now - self._swept < 300:
            return
        self._swept = now
        if not self.root.is_dir():
            return
        for d in self.root.iterdir():
            if d.is_dir() and _TOKEN.match(d.name) and now - d.stat().st_mtime > self.ttl:
                shutil.rmtree(d, ignore_errors=True)
                self.apps.pop(d.name, None)

    def get(self, cookie_header: str | None, create: bool) -> tuple[App | None, str]:
        """(app, new_token). new_token is non-empty when a workspace was just started.

        app is None when a new workspace is needed but the demo is full.
        """
        token = _cookie_token(cookie_header)
        with self.lock:
            self.sweep()
            d = self.root / token if token else None
            if d is not None and (token in self.apps or d.is_dir()):
                d.mkdir(parents=True, exist_ok=True)
                os.utime(d)
                return self.apps.setdefault(token, App(d)), ""
            if not create:
                return self.empty, ""
            existing = [x for x in self.root.iterdir() if _TOKEN.match(x.name)] if self.root.is_dir() else []
            if len(existing) >= self.max:
                return None, ""
            token = secrets.token_urlsafe(24)
            (self.root / token).mkdir(parents=True)
            self.apps[token] = App(self.root / token)
            return self.apps[token], token


def _product_from_json(d) -> Product:
    """A Product from the /api/copy body, with every field bounded. Raises ValueError."""
    if not isinstance(d, dict):
        raise ValueError('Send JSON like {"product": {"sku": ..., "name": ..., "facts": [...]}}.')

    def text(k: str) -> str:
        v = d.get(k, "")
        if not isinstance(v, (str, int, float)) or isinstance(v, bool):
            raise ValueError(f"'{k}' must be text.")
        return str(v).strip()[:200]

    def number(v, k: str) -> float:
        try:
            return float(v or 0)
        except (TypeError, ValueError):
            raise ValueError(f"'{k}' must be a number.") from None

    facts = d.get("facts", [])
    if isinstance(facts, str):
        facts = [f for f in facts.split(";")]
    if not isinstance(facts, list) or len(facts) > 20:
        raise ValueError("'facts' must be a list of at most 20 short texts.")
    tiers = d.get("tiers", {})
    if not isinstance(tiers, dict) or len(tiers) > 10:
        raise ValueError("'tiers' must be an object with at most 10 dealer tiers.")
    p = Product(sku=text("sku"), name=text("name"), category=text("category"), size=text("size"),
                material=text("material"), mrp=number(d.get("mrp"), "mrp"),
                tiers={str(k)[:40]: number(v, "tiers") for k, v in tiers.items()},
                moq=int(number(d.get("moq"), "moq")), photo="",
                facts=[str(f).strip()[:200] for f in facts if str(f).strip()])
    if not p.sku or not p.name:
        raise ValueError("'sku' and 'name' are required.")
    return p


def _byok_js() -> bytes:
    return (resources.files("catalogueai") / "web_assets" / "byok.js").read_bytes()


def make_handler(app: App, sec: Security | None = None, demo: DemoSessions | None = None,
                 local_only: bool = False):
    """``app`` serves every request, unless ``demo`` is given: then each browser gets its own."""
    sec = sec or Security()
    api_limit = RateLimiter(int(os.environ.get("CATALOGUEAI_API_PER_MINUTE") or 30))
    post_limit = RateLimiter(20)
    max_upload = MAX_UPLOAD if demo is None else int(os.environ.get("CATALOGUEAI_DEMO_MAX_UPLOAD_MB") or 20) * 1024 * 1024

    class Handler(BaseHTTPRequestHandler):
        server_version = "catalogueai"
        sys_version = ""
        new_cookie = ""
        cors = ""

        # ---- helpers ------------------------------------------------------
        def _common_headers(self):
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "same-origin")
            if self.new_cookie:
                https = self.headers.get("X-Forwarded-Proto", "").lower() == "https"
                attrs = "SameSite=None; Secure; Partitioned" if https else "SameSite=Lax"
                self.send_header("Set-Cookie", f"{SESSION_COOKIE}={self.new_cookie}; Path=/; "
                                 f"Max-Age={int(demo.ttl)}; HttpOnly; {attrs}")
            if self.cors:
                self.send_header("Access-Control-Allow-Origin", self.cors)
                self.send_header("Vary", "Origin")

        def _send(self, code, body: bytes, ctype="text/html; charset=utf-8", extra=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self._common_headers()
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, data: dict):
            self._send(code, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8",
                       {"Cache-Control": "no-store"})

        def _file(self, f: Path, cache: str):
            self._send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream",
                       {"Cache-Control": cache})

        def _login_ok(self) -> bool:
            if sec.authorised(self.headers.get("Authorization")):
                return True
            self._send(401, b"Login required", "text/plain",
                       {"WWW-Authenticate": 'Basic realm="catalogueai", charset="UTF-8"'})
            return False

        def _client(self) -> str:
            fwd = self.headers.get("X-Forwarded-For", "")
            return fwd.split(",")[0].strip() or self.client_address[0]

        def _app(self, create: bool) -> App | None:
            if demo is None:
                return app
            a, token = demo.get(self.headers.get("Cookie"), create)
            self.new_cookie = token
            return a

        def _server_key_ok(self) -> bool:
            """The operator's own ANTHROPIC_API_KEY: never in the public demo, else only on opt-in."""
            return not sec.demo and server_key_allowed(local_only=local_only)

        def _cors_origin(self) -> str | None:
            """The Origin to echo for /api/copy, "" for no Origin header, None if not allowed."""
            origin = (self.headers.get("Origin") or "").rstrip("/")
            if not origin:
                return ""
            low = origin.lower()
            extra = {o.strip().rstrip("/").lower() for o in os.environ.get("CATALOGUEAI_CORS_ORIGINS", "").split(",")
                     if o.strip()}
            host = (self.headers.get("X-Forwarded-Host") or self.headers.get("Host") or "").lower()
            if low in CORS_ORIGINS or low in extra or CORS_LOCAL.match(low) or urlparse(low).netloc == host:
                return origin
            return None

        def _frame_headers(self) -> dict:
            if sec.demo:  # the Hugging Face Space page shows the app in a frame
                return {"Content-Security-Policy": "frame-ancestors 'self' https://huggingface.co"}
            return {"X-Frame-Options": "DENY"}

        # ---- API -----------------------------------------------------------
        def do_OPTIONS(self):
            if urlparse(self.path).path != "/api/copy":
                return self._send(404, b"Not found", "text/plain")
            origin = self._cors_origin()
            if origin is None:
                return self._send(403, b"Origin not allowed", "text/plain")
            self.cors = origin
            self._send(204, b"", "text/plain", {"Access-Control-Allow-Methods": "POST, OPTIONS",
                                                "Access-Control-Allow-Headers": f"Content-Type, {KEY_HEADER}",
                                                "Access-Control-Max-Age": "600"})

        def api_copy(self):
            origin = self._cors_origin()
            if origin is None:
                return self._send(403, b"Origin not allowed", "text/plain")
            self.cors = origin
            if not api_limit.allow(self._client()):
                return self._json(429, {"error": "Too many requests. Wait a minute and try again."})
            if not self.headers.get("Content-Type", "").lower().startswith("application/json"):
                return self._json(415, {"error": "Send the product as JSON (Content-Type: application/json)."})
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_API_BODY:
                return self._json(413, {"error": "That product is too large."})
            raw = self.rfile.read(n) if n else b""
            try:
                data = json.loads(raw or b"null")
                product = _product_from_json(data.get("product") if isinstance(data, dict) else None)
            except json.JSONDecodeError:
                return self._json(400, {"error": 'Send JSON like {"product": {"sku": ..., "name": ...}}.'})
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})
            allow = self._server_key_ok() and (sec.password is None or sec.authorised(self.headers.get("Authorization")))
            writer = writer_for_request(self.headers.get(KEY_HEADER), allow_server_key=allow)
            r = generate_copy([product], writer)[product.sku]
            self._json(200, {"text": r.text, "source": r.source, "mode": "ai" if writer.name == "llm" else "template",
                             "violations": [{"kind": v.kind, "text": v.text, "message": v.message} for v in r.violations],
                             "rejected_text": r.rejected_text, "error": r.error})

        # ---- pages ---------------------------------------------------------
        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/healthz":
                return self._send(200, b"ok", "text/plain")
            if path == "/assets/byok.js":
                return self._send(200, _byok_js(), "text/javascript; charset=utf-8", {"Cache-Control": "public, max-age=300"})
            if path == "/c" or path.startswith(PUBLIC_PREFIX):
                f = self._app(False).public_file(path[len(PUBLIC_PREFIX):] if path.startswith(PUBLIC_PREFIX) else "")
                if f:
                    return self._file(f, "no-cache" if f.suffix == ".html" else "public, max-age=3600")
                return self._send(404, b"No catalogue has been published yet.", "text/plain")
            if not self._login_ok():
                return
            a = self._app(False)
            if path == "/":
                notice = ""
                if sec.demo:
                    hours = f"{demo.ttl / 3600:g}" if demo else "2"
                    notice = (f"Public demo. Your files are kept only for this browser and deleted after {hours} hours. "
                              f"To keep your catalogue, <a href='{REPO_URL}'>run CatalogueAI yourself</a>.")
                return self._send(200, a.dashboard(os.environ.get("CATALOGUEAI_APPROVER", ""), notice),
                                  extra={**self._frame_headers(), "Cache-Control": "no-store"})
            if path == "/template":
                import tempfile
                with tempfile.TemporaryDirectory() as tmp:
                    data = write_template(Path(tmp) / "template.xlsx").read_bytes()
                return self._send(200, data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                  {"Content-Disposition": "attachment; filename=catalogueai-template.xlsx"})
            if path.startswith("/drafts/"):
                f = _within(a.ws / "drafts", path[len("/drafts/"):])
                if f:
                    return self._file(f, "no-store")
            self._send(404, b"Not found", "text/plain")

        def do_POST(self):
            path = urlparse(self.path).path
            if path == "/api/copy":
                return self.api_copy()
            if not self._login_ok():
                return
            if not sec.same_origin(self.headers):
                return self._send(403, b"This form must be sent from the catalogueai page itself.", "text/plain")
            if demo is not None and not post_limit.allow(self._client()):
                return self._send(429, b"Too many requests. Wait a minute and try again.", "text/plain")
            n = int(self.headers.get("Content-Length") or 0)
            if n > max_upload:
                return self._send(413, b"Upload too large", "text/plain")
            body = self.rfile.read(n)
            a = self._app(True)
            if a is None:
                return self._send(503, b"The public demo is full right now. Try again in a few minutes, "
                                       b"or run CatalogueAI yourself.", "text/plain")
            # The visitor's own key, for this build only. It is not stored or logged anywhere.
            writer = writer_for_request(self.headers.get(KEY_HEADER), allow_server_key=self._server_key_ok()) \
                if path == "/build" else None
            with a.lock:
                if path == "/upload":
                    a.upload(self.headers.get("Content-Type", ""), body)
                else:
                    a.action(path, parse_qs(body.decode("utf-8", "replace")), writer=writer)
            self.send_response(303)
            self.send_header("Location", "/")
            self.send_header("Content-Length", "0")
            self._common_headers()
            self.end_headers()

        def log_message(self, fmt, *args):
            # Request lines only (method and path); headers, and so the API key, are never logged.
            if os.environ.get("CATALOGUEAI_ACCESS_LOG"):
                super().log_message(fmt, *args)

    return Handler


LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")


def make_server(workspace, port: int = 8765, host: str = "127.0.0.1",
                sec: Security | None = None) -> ThreadingHTTPServer:
    sec = sec or Security.from_env()
    if host not in LOCAL_HOSTS and sec.password is None and not sec.demo:
        raise SystemExit("Refusing to listen on a public address without CATALOGUEAI_PASSWORD set "
                         "(or CATALOGUEAI_PUBLIC_DEMO=1 for a public demo with a private workspace per visitor).")
    Path(workspace).mkdir(parents=True, exist_ok=True)
    demo = DemoSessions.from_env(workspace) if sec.demo else None
    handler = make_handler(App(Path(workspace)), sec, demo, local_only=host in LOCAL_HOSTS)
    return ThreadingHTTPServer((host, port), handler)


def serve(workspace, port: int = 8765, host: str = "127.0.0.1", sec: Security | None = None) -> None:
    srv = make_server(workspace, port, host, sec)
    print(f"catalogueai running at http://{host}:{srv.server_address[1]}  (Ctrl+C to stop)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


def serve_from_env() -> None:
    """Container entry point: data folder, port and login all come from the environment."""
    serve(Path(os.environ.get("CATALOGUEAI_DATA", "/data")), int(os.environ.get("PORT") or "7860"),
          os.environ.get("CATALOGUEAI_HOST", "0.0.0.0"))
