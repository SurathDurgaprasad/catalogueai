from __future__ import annotations

from itertools import groupby

from ..models import Product


def money(v: float) -> str:
    return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}"


def by_category(products: list[Product]) -> list[tuple[str, list[Product]]]:
    ordered = sorted(products, key=lambda p: (p.category.lower(), p.sku))
    return [(cat, list(items)) for cat, items in groupby(ordered, key=lambda p: p.category)]
