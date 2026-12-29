import json
from datetime import datetime, timezone

import pytest

from catalogueai.copywriter import TemplateCopyWriter
from catalogueai.publishing import (
    ApprovalError,
    PublishRefused,
    ValidationFailed,
    approve,
    compute_content_hash,
    create_build,
    list_builds,
    publish,
)

NOW = datetime(2026, 12, 27, 10, 30, tzinfo=timezone.utc)


@pytest.fixture
def build(sample, tmp_path):
    xlsx, photos = sample
    return create_build(xlsx, photos, tmp_path / "ws", writer=TemplateCopyWriter(), now=NOW)


def test_build_goes_to_drafts_with_manifest(build, tmp_path):
    ws = tmp_path / "ws"
    assert build.path.parent == ws / "drafts"
    manifest = json.loads((build.path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["build_id"] == build.build_id
    assert manifest["status"] == "draft"
    assert manifest["content_hash"] == compute_content_hash(build.path)
    files = set(manifest["files"])
    assert "catalogue.pdf" in files
    assert "web/index.html" in files
    assert any(f.startswith("share-cards/") for f in files)
    assert any(f.startswith("price-lists/") for f in files)
    assert "copy-report.json" in files
    assert not (ws / "published").exists()


def test_build_id_contains_date(build):
    assert build.build_id.startswith("20261227-103000-")


def test_build_refuses_invalid_sheet(tmp_path):
    from catalogueai.sample import generate_sample

    xlsx, photos = generate_sample(tmp_path / "bad", with_errors=True)
    with pytest.raises(ValidationFailed) as exc:
        create_build(xlsx, photos, tmp_path / "ws", writer=TemplateCopyWriter(), now=NOW)
    assert exc.value.issues
    assert not (tmp_path / "ws" / "drafts").exists()


def test_publish_refuses_unapproved_build(build, tmp_path):
    with pytest.raises(PublishRefused, match="not approved"):
        publish(tmp_path / "ws", build.build_id)
    assert not (tmp_path / "ws" / "published").exists()


def test_approve_records_approver_and_time(build, tmp_path):
    rec = approve(tmp_path / "ws", build.build_id, approver="Meera Test", now=NOW)
    assert rec["approved_by"] == "Meera Test"
    assert rec["approved_at"] == "2026-12-27T10:30:00+00:00"
    stored = json.loads((build.path / "approval.json").read_text(encoding="utf-8"))
    assert stored["content_hash"] == compute_content_hash(build.path)


def test_approve_requires_approver_name(build, tmp_path):
    with pytest.raises(ApprovalError):
        approve(tmp_path / "ws", build.build_id, approver="  ", now=NOW)


def test_approve_unknown_build(tmp_path):
    with pytest.raises(ApprovalError, match="not found"):
        approve(tmp_path / "ws", "nope", approver="A", now=NOW)


def test_approve_refuses_build_edited_since_creation(build, tmp_path):
    (build.path / "web" / "index.html").write_text("tampered", encoding="utf-8")
    with pytest.raises(ApprovalError, match="changed"):
        approve(tmp_path / "ws", build.build_id, approver="A", now=NOW)


def test_publish_after_approval_copies_to_published(build, tmp_path):
    ws = tmp_path / "ws"
    approve(ws, build.build_id, approver="Meera Test", now=NOW)
    dest = publish(ws, build.build_id)
    assert dest == ws / "published" / build.build_id
    assert (dest / "catalogue.pdf").exists()
    assert (dest / "web" / "index.html").exists()
    assert compute_content_hash(dest) == compute_content_hash(build.path)
    assert (build.path / "catalogue.pdf").exists()  # drafts left intact


def test_publish_defaults_to_latest_build(build, tmp_path):
    ws = tmp_path / "ws"
    approve(ws, build.build_id, approver="A", now=NOW)
    assert publish(ws).name == build.build_id


@pytest.mark.parametrize("edit", ["modify", "add", "delete"])
def test_edit_after_approval_invalidates_it(build, tmp_path, edit):
    ws = tmp_path / "ws"
    approve(ws, build.build_id, approver="A", now=NOW)
    target = build.path / "web" / "index.html"
    if edit == "modify":
        target.write_text(target.read_text(encoding="utf-8") + "<!-- edit -->", encoding="utf-8")
    elif edit == "add":
        (build.path / "extra.txt").write_text("sneaky", encoding="utf-8")
    else:
        target.unlink()
    with pytest.raises(PublishRefused, match="hash"):
        publish(ws, build.build_id)
    assert not (ws / "published" / build.build_id).exists()


def test_tampering_with_approval_record_is_detected(build, tmp_path):
    ws = tmp_path / "ws"
    approve(ws, build.build_id, approver="A", now=NOW)
    target = build.path / "catalogue.pdf"
    target.write_bytes(target.read_bytes() + b"%edit")
    # someone also rewrites approval.json's hash to match the edited files
    rec = json.loads((build.path / "approval.json").read_text(encoding="utf-8"))
    rec["content_hash"] = compute_content_hash(build.path)
    (build.path / "approval.json").write_text(json.dumps(rec), encoding="utf-8")
    with pytest.raises(PublishRefused, match="hash"):
        publish(ws, build.build_id)


def test_list_builds_shows_status(build, tmp_path):
    ws = tmp_path / "ws"
    assert [(b["build_id"], b["status"]) for b in list_builds(ws)] == [(build.build_id, "draft")]
    approve(ws, build.build_id, approver="A", now=NOW)
    assert list_builds(ws)[0]["status"] == "approved"
