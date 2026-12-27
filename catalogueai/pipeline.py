"""End-to-end steps: load -> draft -> (approve) -> publish."""
from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from .approval import ApprovalStore
from .assets import qr_image, whatsapp_link
from .cards import enquiry_text, render_card
from .copywriter import get_writer
from .excel_io import LoadResult, load_catalogue
from .model import Catalogue
from .pdf_catalogue import render_catalogue, render_dealer_price_list
from .site import render_site


@dataclass
class Project:
    """One seller's workspace: input workbook, images folder and output folder."""
    xlsx: Path
    images: Path
    out: Path

    @property
    def store_path(self) -> Path:
        return self.out / "approvals.json"

    def load(self) -> LoadResult:
        return load_catalogue(self.xlsx, self.images)


@dataclass
class PublishReport:
    published: list[str] = field(default_factory=list)
    held_back: list[str] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    pages: int = 0


def draft(project: Project, use_llm: bool = False) -> tuple[LoadResult, dict[str, str]]:
    res = project.load()
    if not res.catalogue:
        return res, {}
    store = ApprovalStore(project.store_path)
    events = store.sync(res.catalogue.products, res.catalogue.business, get_writer(use_llm))
    store.save()
    return res, events


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "dealer"


def publish(project: Project, *, embed_site: bool = False) -> PublishReport:
    """Builds every output from approved products only."""
    res = project.load()
    if not res.catalogue:
        raise ValueError("Fix the workbook first: " + "; ".join(res.errors))
    cat: Catalogue = res.catalogue
    store = ApprovalStore(project.store_path)
    ok = store.approved(cat.products)
    rep = PublishReport(published=[p.sku for p in ok],
                        held_back=[p.sku for p in cat.products if p not in ok])
    if not ok:
        raise ValueError("No approved products yet. Approve at least one draft before publishing.")
    copies = {p.sku: store.copy_for(p.sku) for p in ok}
    pub = Catalogue(cat.business, ok, [d for d in cat.dealer_prices if d.sku in copies])
    dist = project.out / "publish"
    if dist.exists():
        shutil.rmtree(dist)
    (dist / "cards").mkdir(parents=True)
    b = cat.business

    pdf = dist / f"{_slug(b.name)}-catalogue.pdf"
    rep.pages = render_catalogue(pdf, pub, copies, project.images)
    rep.files.append(pdf.name)

    for p in ok:
        render_card(dist / "cards" / f"{p.sku}.png", b, p, copies[p.sku], project.images)
    rep.files.append(f"cards/ ({len(ok)} PNG)")

    for dealer in sorted({d.dealer for d in pub.dealer_prices}):
        f = dist / "dealers" / f"{_slug(dealer)}-price-list.pdf"
        f.parent.mkdir(exist_ok=True)
        render_dealer_price_list(f, pub, dealer, ok)
        rep.files.append(f"dealers/{f.name}")

    site = render_site(dist / "site", pub, copies, project.images, pdf_name=pdf.name, embed=embed_site)
    shutil.copy(pdf, site.parent / pdf.name)  # the public page links the PDF next to it
    rep.files.append("site/index.html")

    if b.catalogue_url:
        qr_image(b.catalogue_url, 12).save(dist / "catalogue-qr.png")
        rep.files.append("catalogue-qr.png")

    with open(dist / "whatsapp-messages.txt", "w", encoding="utf-8") as fh:
        for p in ok:
            fh.write(copies[p.sku].whatsapp_text + "\n")
            link = whatsapp_link(b.whatsapp, enquiry_text(b, p))
            if link:
                fh.write(f"Enquire: {link}\n")
            fh.write("\n")
    rep.files.append("whatsapp-messages.txt")

    (dist / "manifest.json").write_text(json.dumps({
        "business": b.name, "published": rep.published, "held_back": rep.held_back,
        "pdf_pages": rep.pages, "files": rep.files,
        "approvals": {s: {k: store.data[s][k] for k in ("status", "approved_by", "updated")} for s in rep.published},
    }, indent=2, ensure_ascii=False), "utf-8")
    return rep
