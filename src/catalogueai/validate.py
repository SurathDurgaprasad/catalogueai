"""Sheet validation: every problem is reported with its Excel row number."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .loader import REQUIRED_FIELDS, is_blank, tier_columns, to_number
from .models import RawRow


@dataclass
class Issue:
    row: int
    sku: str
    code: str
    field: str
    message: str


def validate(rows: list[RawRow], photos_dir: str | Path) -> list[Issue]:
    photos_dir = Path(photos_dir)
    issues: list[Issue] = []
    seen: dict[str, int] = {}
    for r in rows:
        v = r.values
        sku = "" if is_blank(v.get("sku")) else str(v.get("sku")).strip()

        def add(code, field, msg):
            issues.append(Issue(r.row, sku, code, field, msg))

        tiers = tier_columns(r)
        for f in list(REQUIRED_FIELDS) + tiers:
            if is_blank(v.get(f)):
                add("blank_required", f, f"Required field '{f}' is blank")

        numbers = {}
        for f in ["mrp", "moq"] + tiers:
            if is_blank(v.get(f)):
                continue
            n = to_number(v.get(f))
            if n is None or n < 0:
                add("not_a_number", f, f"'{f}' must be a non-negative number, got {v.get(f)!r}")
            else:
                numbers[f] = n
        if "moq" in numbers and (not float(numbers["moq"]).is_integer() or numbers["moq"] < 1):
            add("not_a_number", "moq", f"'moq' must be a whole number of at least 1, got {v.get('moq')!r}")

        mrp = numbers.get("mrp")
        if mrp is not None:
            for t in tiers:
                if t in numbers and numbers[t] > mrp:
                    add("price_above_mrp", t,
                        f"Dealer price {numbers[t]:g} in '{t}' is above MRP {mrp:g}")

        if sku:
            key = sku.lower()
            if key in seen:
                add("duplicate_sku", "sku", f"SKU '{sku}' duplicates row {seen[key]}")
            else:
                seen[key] = r.row

        photo = v.get("photo")
        if not is_blank(photo) and not (photos_dir / str(photo).strip()).is_file():
            add("missing_photo", "photo", f"Photo '{str(photo).strip()}' not found in {photos_dir.name}/")
    issues.sort(key=lambda i: i.row)
    return issues


def format_report(issues: list[Issue]) -> str:
    if not issues:
        return "Validation report: No problems found."
    lines = [f"Validation report: {len(issues)} problem(s) found", ""]
    for i in issues:
        sku = f" [{i.sku}]" if i.sku else ""
        lines.append(f"Row {i.row}{sku}  {i.code}  {i.field}: {i.message}")
    return "\n".join(lines)
