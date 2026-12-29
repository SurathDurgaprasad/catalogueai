"""FACTS ONLY checker.

Rejects copy that contains numbers, materials, claims or superlatives that are
not present in the product's own sheet row. Deliberately strict: a false
rejection only costs a fallback to template copy; a false acceptance puts an
invented claim in front of customers.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .models import Product

MATERIALS = [
    "stainless steel", "carbon steel", "surgical steel", "steel", "cast iron", "iron",
    "hard anodised", "hard anodized", "anodised", "anodized", "aluminium", "aluminum",
    "copper", "brass", "bronze", "titanium", "tin", "silver", "gold plated", "chrome",
    "glass", "borosilicate", "tempered glass", "ceramic", "porcelain", "stoneware",
    "clay", "terracotta", "granite", "marble", "stone", "enamel", "melamine",
    "plastic", "polypropylene", "acrylic", "silicone", "rubber", "nylon",
    "wood", "wooden", "bamboo", "teak", "acacia", "bakelite",
    "non stick", "teflon", "ptfe", "pfoa",
]

SUPERLATIVES = [
    "best", "finest", "greatest", "cheapest", "lowest", "highest", "strongest",
    "toughest", "lightest", "safest", "healthiest", "fastest", "longest", "smartest",
    "ultimate", "unbeatable", "unmatched", "unrivalled", "unrivaled", "unparalleled",
    "world class", "perfect", "number one", "no 1", "#1", "top quality", "top notch",
    "premium", "luxury", "luxurious", "revolutionary", "leading", "superior",
    "incredible", "amazing", "exceptional", "flawless", "must have", "ever",
]
MOST_PATTERN = re.compile(r"\b(?:most|least)\s+[a-z]+")

CLAIMS = [
    "dishwasher safe", "microwave safe", "oven safe", "freezer safe", "fridge safe",
    "induction compatible", "induction friendly", "induction ready", "induction base",
    "gas stove", "rust proof", "rustproof", "stain proof", "scratch proof",
    "scratch resistant", "heat resistant", "unbreakable", "shatterproof", "leak proof",
    "leakproof", "airtight", "non toxic", "toxin free", "chemical free", "food grade",
    "bpa free", "lead free", "pfoa free", "iso", "isi", "fda", "bis", "certified",
    "certification", "approved", "guarantee", "guaranteed", "warranty", "lifetime",
    "eco friendly", "sustainable", "organic", "biodegradable", "recyclable",
    "handmade", "hand made", "handcrafted", "made in india", "imported", "patented",
    "award", "award winning", "bestseller", "best seller", "clinically", "doctor",
    "healthy", "hygienic", "antibacterial", "energy saving", "saves gas",
]

NUMBER_WORDS = ["two", "three", "four", "five", "six", "seven", "eight", "nine",
                "ten", "eleven", "twelve", "dozen", "hundred", "thousand", "lakh",
                "crore", "double", "triple", "half"]

NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")


@dataclass
class Violation:
    kind: str  # number | material | superlative | claim
    text: str
    message: str


@dataclass
class FactCheck:
    ok: bool
    violations: list[Violation] = field(default_factory=list)


def normalise(text: str) -> str:
    t = text.lower().replace("’", "'")
    t = re.sub(r"[-_/]", " ", t)
    t = t.replace("no.", "no ")
    t = re.sub(r"[^\w#.%, ']+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _numbers(text: str) -> set[str]:
    out = set()
    for m in NUMBER_RE.findall(text):
        n = m.replace(",", "")
        n = n.rstrip(".")
        if "." in n:
            n = n.rstrip("0").rstrip(".")
        out.add(n.lstrip("0") or "0")
    return out


def _find_terms(norm_copy: str, terms: list[str]) -> list[tuple[str, int, int]]:
    """Longest-first, non-overlapping whole-word matches."""
    found, taken = [], []
    for term in sorted(terms, key=len, reverse=True):
        pat = re.compile(r"(?<![\w#])" + re.escape(term) + r"(?!\w)")
        for m in pat.finditer(norm_copy):
            if any(m.start() < e and s < m.end() for s, e in taken):
                continue
            taken.append((m.start(), m.end()))
            found.append((term, m.start(), m.end()))
    return found


def _in_source(term: str, norm_source: str) -> bool:
    return re.search(r"(?<![\w#])" + re.escape(term) + r"(?!\w)", norm_source) is not None


def check_copy(text: str, product: Product) -> FactCheck:
    source = " | ".join(product.source_fields())
    norm_source = normalise(source)
    # SKUs contain digits that are identifiers, not claims; strip before number checks.
    copy_wo_sku = re.sub(re.escape(product.sku), " ", text, flags=re.I) if product.sku else text
    norm_copy = normalise(copy_wo_sku)
    violations: list[Violation] = []

    source_numbers = _numbers(source)
    for n in sorted(_numbers(copy_wo_sku) - source_numbers):
        violations.append(Violation("number", n, f"Number '{n}' is not in the sheet row"))
    for term, *_ in _find_terms(norm_copy, NUMBER_WORDS):
        if not _in_source(term, norm_source):
            violations.append(Violation("number", term, f"Quantity word '{term}' is not in the sheet row"))

    for kind, terms in (("material", MATERIALS), ("claim", CLAIMS), ("superlative", SUPERLATIVES)):
        for term, *_ in _find_terms(norm_copy, terms):
            if not _in_source(term, norm_source):
                violations.append(Violation(kind, term, f"{kind.title()} '{term}' is not in the sheet row"))
    for m in MOST_PATTERN.finditer(norm_copy):
        if not _in_source(m.group(0), norm_source):
            violations.append(Violation("superlative", m.group(0), f"Superlative '{m.group(0)}' is not in the sheet row"))

    # de-duplicate (same kind + text)
    uniq = list({(v.kind, v.text): v for v in violations}.values())
    return FactCheck(ok=not uniq, violations=uniq)


def vocabulary() -> dict[str, list[str]]:
    """The checker's word lists, for the browser preview in web_assets/factcheck.js."""
    return {"materials": list(MATERIALS), "claims": list(CLAIMS),
            "superlatives": list(SUPERLATIVES), "number_words": list(NUMBER_WORDS)}
