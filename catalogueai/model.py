"""Plain data types shared by every stage of the pipeline."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Optional


@dataclass
class Business:
    name: str
    tagline: str = ""
    phone: str = ""
    whatsapp: str = ""          # digits with country code, e.g. 919876543210
    email: str = ""
    address: str = ""
    catalogue_url: str = ""     # where the published catalogue will live
    currency: str = "INR"
    brand_colour: str = "#a04a28"
    logo_file: str = ""


@dataclass
class Product:
    sku: str
    name: str
    category: str
    price: float
    mrp: Optional[float] = None
    unit: str = ""              # e.g. "per set", "per piece"
    pack: str = ""              # e.g. "set of 2"
    material: str = ""
    colour: str = ""
    dimensions: str = ""
    weight: str = ""
    features: list[str] = field(default_factory=list)   # seller lists best first
    care: str = ""
    moq: str = ""
    stock: str = ""
    image_file: str = ""
    row: int = 0                # spreadsheet row, for error messages

    def facts(self) -> dict:
        """Every supplied fact that copy may draw on. Nothing else is allowed."""
        d = asdict(self)
        d.pop("row")
        d.pop("image_file")
        return d

    def fact_hash(self) -> str:
        """Changes whenever any supplied fact changes, so approvals can be reset."""
        blob = json.dumps(self.facts(), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode()).hexdigest()[:16]


@dataclass
class DealerPrice:
    dealer: str
    sku: str
    price: float


@dataclass
class ProductCopy:
    headline: str
    summary: str
    highlights: list[str]
    specs: list[tuple[str, str]]
    whatsapp_text: str
    source: str = "template"    # "template", "llm" or "edited"


@dataclass
class Catalogue:
    business: Business
    products: list[Product]
    dealer_prices: list[DealerPrice] = field(default_factory=list)
