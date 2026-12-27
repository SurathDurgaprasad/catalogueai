"""Build -> drafts/, approve, publish (local copy only, no uploads).

A build's content hash covers every file in the build folder except the
manifest and approval records. Approval stores the hash it approved; publish
refuses unless the files still hash to both the manifest and the approval.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path

from .config import Config
from .copywriter import CopyWriter, generate_copy, get_copy_writer
from .loader import load_rows, to_products
from .outputs.pdf_catalogue import build_pdf_catalogue
from .outputs.pricelists import build_price_lists
from .outputs.sharecards import build_share_cards
from .outputs.web import build_web_catalogue
from .validate import Issue, format_report, validate

MANIFEST = "manifest.json"
APPROVAL = "approval.json"
RECORD_FILES = {MANIFEST, APPROVAL}


class ValidationFailed(Exception):
    def __init__(self, issues: list[Issue]):
        super().__init__(format_report(issues))
        self.issues = issues


class ApprovalError(Exception):
    pass


class PublishRefused(Exception):
    pass


@dataclass
class BuildResult:
    build_id: str
    path: Path
    content_hash: str


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def file_hashes(build_dir: Path) -> dict[str, str]:
    build_dir = Path(build_dir)
    out = {}
    for p in sorted(build_dir.rglob("*")):
        if p.is_file():
            rel = p.relative_to(build_dir).as_posix()
            if rel not in RECORD_FILES:
                out[rel] = _sha256(p)
    return out


def compute_content_hash(build_dir: Path) -> str:
    lines = "".join(f"{rel}\t{h}\n" for rel, h in sorted(file_hashes(build_dir).items()))
    return hashlib.sha256(lines.encode("utf-8")).hexdigest()


def _now(now: datetime | None) -> datetime:
    return (now or datetime.now(timezone.utc)).replace(microsecond=0)


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def create_build(xlsx, photos_dir, workspace, writer: CopyWriter | None = None,
                 cfg: Config | None = None, now: datetime | None = None) -> BuildResult:
    xlsx, photos_dir, workspace = Path(xlsx), Path(photos_dir), Path(workspace)
    rows = load_rows(xlsx)
    issues = validate(rows, photos_dir)
    if issues:
        raise ValidationFailed(issues)
    if not rows:
        raise ValidationFailed([Issue(1, "", "empty_sheet", "", "The sheet has no product rows")])
    products = to_products(rows)
    cfg = cfg or Config.from_env()
    writer = writer or get_copy_writer()
    stamp = _now(now)

    drafts = workspace / "drafts"
    tmp = drafts / f".tmp-{stamp.strftime('%Y%m%d%H%M%S%f')}"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    try:
        copies = generate_copy(products, writer)
        build_pdf_catalogue(products, copies, photos_dir, tmp / "catalogue.pdf", cfg)
        build_web_catalogue(products, copies, photos_dir, tmp / "web", cfg)
        build_share_cards(products, photos_dir, tmp / "share-cards", cfg)
        build_price_lists(products, tmp / "price-lists", cfg)
        (tmp / "source").mkdir()
        shutil.copy2(xlsx, tmp / "source" / xlsx.name)
        (tmp / "validation-report.txt").write_text(format_report(issues) + "\n", encoding="utf-8")
        _write_json(tmp / "copy-report.json", {
            "writer": writer.name,
            "products": {
                sku: {"text": r.text, "source": r.source, "rejected_text": r.rejected_text, "error": r.error,
                      "violations": [asdict(v) for v in r.violations]}
                for sku, r in copies.items()
            },
        })
        content_hash = compute_content_hash(tmp)
        build_id = f"{stamp.strftime('%Y%m%d-%H%M%S')}-{content_hash[:6]}"
        final = drafts / build_id
        n = 2
        while final.exists():
            final = drafts / f"{build_id}-{n}"
            n += 1
        _write_json(tmp / MANIFEST, {
            "build_id": final.name,
            "created_at": stamp.isoformat(),
            "status": "draft",
            "source_sheet": str(xlsx),
            "product_count": len(products),
            "copy_writer": writer.name,
            "content_hash": content_hash,
            "files": file_hashes(tmp),
        })
        tmp.rename(final)
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return BuildResult(final.name, final, content_hash)


def _build_dir(workspace: Path, build_id: str) -> Path:
    d = Path(workspace) / "drafts" / build_id
    if not build_id or build_id.startswith(".") or not (d / MANIFEST).is_file():
        raise ApprovalError(f"Build '{build_id}' not found in {Path(workspace) / 'drafts'}")
    return d


def approve(workspace, build_id: str, approver: str, now: datetime | None = None) -> dict:
    d = _build_dir(Path(workspace), build_id)
    if not approver or not approver.strip():
        raise ApprovalError("An approver name is required (use --by NAME)")
    manifest = _read_json(d / MANIFEST)
    current = compute_content_hash(d)
    if current != manifest["content_hash"]:
        raise ApprovalError(f"Build '{build_id}' has changed since it was created; rebuild before approving")
    record = {"build_id": build_id, "approved_by": approver.strip(),
              "approved_at": _now(now).isoformat(), "content_hash": current}
    _write_json(d / APPROVAL, record)
    return record


def list_builds(workspace) -> list[dict]:
    drafts = Path(workspace) / "drafts"
    if not drafts.is_dir():
        return []
    out = []
    for d in sorted(drafts.iterdir()):
        if not (d / MANIFEST).is_file():
            continue
        m = _read_json(d / MANIFEST)
        status, approved_by = "draft", ""
        if (d / APPROVAL).is_file():
            a = _read_json(d / APPROVAL)
            approved_by = a.get("approved_by", "")
            current = compute_content_hash(d)
            ok = current == m["content_hash"] == a.get("content_hash")
            status = "approved" if ok else "approval invalid (edited after approval)"
        if (Path(workspace) / "published" / d.name).is_dir():
            status = "published"
        out.append({"build_id": d.name, "created_at": m.get("created_at", ""), "status": status,
                    "approved_by": approved_by, "products": m.get("product_count", 0)})
    return out


def publish(workspace, build_id: str | None = None, now: datetime | None = None) -> Path:
    workspace = Path(workspace)
    if build_id is None:
        builds = list_builds(workspace)
        if not builds:
            raise PublishRefused("No builds found in drafts/. Run 'catalogueai build' first")
        build_id = max(builds, key=lambda b: (b["created_at"], b["build_id"]))["build_id"]
    try:
        d = _build_dir(workspace, build_id)
    except ApprovalError as e:
        raise PublishRefused(str(e)) from None
    if not (d / APPROVAL).is_file():
        raise PublishRefused(f"Build '{build_id}' is not approved. Run 'catalogueai approve {build_id} --by NAME'")
    manifest, approval = _read_json(d / MANIFEST), _read_json(d / APPROVAL)
    current = compute_content_hash(d)
    if not (current == manifest.get("content_hash") == approval.get("content_hash")):
        raise PublishRefused(
            f"Build '{build_id}' content hash no longer matches its approval: files were edited "
            f"after approval. Rebuild and approve again")
    dest = workspace / "published" / build_id
    if dest.exists():
        raise PublishRefused(f"Build '{build_id}' is already published at {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(d, dest)
    log = workspace / "published" / "publish-log.json"
    entries = _read_json(log) if log.is_file() else []
    entries.append({"build_id": build_id, "published_at": _now(now).isoformat(),
                    "approved_by": approval.get("approved_by"), "content_hash": current})
    _write_json(log, entries)
    return dest
