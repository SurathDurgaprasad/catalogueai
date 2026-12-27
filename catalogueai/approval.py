"""Draft and approval state. Nothing is published until a person approves it.

State lives in approvals.json next to the output, keyed by SKU:
  {"fact_hash": ..., "status": "draft|approved|rejected", "copy": {...},
   "problems": [...], "updated": iso-time, "approved_by": name}
If a product's supplied facts change, its fact hash changes and the item goes back
to draft, so an approval can never cover facts the approver did not see.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .copywriter import check_against_facts
from .model import Business, Product, ProductCopy

DRAFT, APPROVED, REJECTED = "draft", "approved", "rejected"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ApprovalStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.data: dict = json.loads(self.path.read_text("utf-8")) if self.path.exists() else {}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), "utf-8")
        tmp.replace(self.path)

    def sync(self, products: list[Product], business: Business, writer) -> dict[str, str]:
        """Creates drafts for new or changed products. Returns sku -> what happened."""
        events = {}
        live = {p.sku for p in products}
        for sku in list(self.data):
            if sku not in live:
                del self.data[sku]
                events[sku] = "removed"
        for p in products:
            entry = self.data.get(p.sku)
            h = p.fact_hash()
            if entry and entry["fact_hash"] == h:
                continue
            copy = writer.write(p, business)
            problems = list(getattr(writer, "last_problems", []))
            self.data[p.sku] = {"fact_hash": h, "status": DRAFT, "copy": asdict(copy),
                                "problems": problems, "updated": _now(), "approved_by": ""}
            events[p.sku] = "facts changed, back to draft" if entry else "new draft"
        return events

    def copy_for(self, sku: str) -> ProductCopy:
        c = dict(self.data[sku]["copy"])
        c["specs"] = [tuple(s) for s in c["specs"]]
        return ProductCopy(**c)

    def status(self, sku: str) -> str:
        return self.data.get(sku, {}).get("status", DRAFT)

    def edit(self, sku: str, product: Product, business: Business, *, summary: str | None = None,
             highlights: list[str] | None = None) -> list[str]:
        """Applies a person's edit, re-runs the guard and returns its warnings."""
        c = self.copy_for(sku)
        if summary is not None:
            c.summary = summary.strip()
        if highlights is not None:
            c.highlights = [h.strip() for h in highlights if h.strip()][:3]
        c.source = "edited"
        guard = check_against_facts(c, product, business)
        self.data[sku].update(copy=asdict(c), status=DRAFT, problems=guard.problems, updated=_now())
        return guard.problems

    def approve(self, sku: str, by: str = "owner", *, accept_warnings: bool = False) -> None:
        entry = self.data[sku]
        if entry["problems"] and not accept_warnings:
            raise ValueError(f"{sku} has guard warnings; review them or approve with accept_warnings")
        entry.update(status=APPROVED, approved_by=by, updated=_now())

    def reject(self, sku: str) -> None:
        self.data[sku].update(status=REJECTED, updated=_now())

    def approved(self, products: list[Product]) -> list[Product]:
        return [p for p in products if self.status(p.sku) == APPROVED
                and self.data[p.sku]["fact_hash"] == p.fact_hash()]
