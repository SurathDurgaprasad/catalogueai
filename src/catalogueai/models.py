from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RawRow:
    """One sheet row as read from Excel. `row` is the 1-based Excel row number."""

    row: int
    values: dict


@dataclass
class Product:
    sku: str
    name: str
    category: str
    size: str
    material: str
    mrp: float
    tiers: dict[str, float]
    moq: int
    photo: str
    facts: list[str] = field(default_factory=list)
    row: int = 0

    def source_fields(self) -> list[str]:
        """Every fact in the sheet row, as text. The fact checker's ground truth."""
        parts = [self.sku, self.name, self.category, self.size, self.material,
                 _num(self.mrp), str(self.moq)]
        parts += [f"{k} {_num(v)}" for k, v in self.tiers.items()]
        parts += self.facts
        return [p for p in parts if p]


def _num(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else str(v)
