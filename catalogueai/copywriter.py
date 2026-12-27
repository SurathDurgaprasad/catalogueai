"""Writes product copy from the supplied facts and nothing else.

Two writers share one guard:

* ``TemplateWriter`` (default) assembles copy from the seller's own words. It can
  only repeat facts, so it always passes the guard.
* ``ClaudeWriter`` (optional) asks the Claude API to polish the wording. Its output
  is checked by ``check_against_facts``; anything that adds a number or an unknown
  product term is rejected and the template copy is used instead.

Copy rules applied (from the product-copy playbook): lead with at most three claims,
best first as the seller ranked them; keep everything else in a spec table; plain
words; the seller's own colour name; quantities as pieces ("set of 2").
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from dataclasses import dataclass

from .model import Business, Product, ProductCopy

MAX_CLAIMS = 3

# Words the writers may add around the seller's facts. Anything else in LLM output
# that is not in the facts is flagged as a possible invented claim.
GLUE_WORDS = set("""
a an and the in of for with to by from on at as is are it its this that these your you
our we made make makes crafted finished sold set sets piece pieces each per size sized
colour color material materials care features feature price mrp save offer available
order orders minimum stock ships ship size enquire enquiry whatsapp call now today new
one two three four five six seven eight nine ten code also
""".split())

SPEC_FIELDS = [
    ("Material", "material"), ("Colour", "colour"), ("Dimensions", "dimensions"),
    ("Weight", "weight"), ("Sold as", "pack"), ("Care", "care"),
    ("Minimum order", "moq"), ("Availability", "stock"),
]


def money(value: float, currency: str = "INR") -> str:
    """Indian digit grouping for INR (1,24,999), standard grouping otherwise."""
    whole = int(round(value))
    if currency.upper() == "INR":
        s = str(whole)
        if len(s) > 3:
            head, tail = s[:-3], s[-3:]
            head = re.sub(r"(\d)(?=(\d{2})+$)", r"\1,", head)
            s = f"{head},{tail}"
        return f"₹{s}"
    return f"{currency} {whole:,}"


def _sentence(s: str) -> str:
    s = s.strip().rstrip(".")
    return s[:1].upper() + s[1:] + "." if s else ""


@dataclass
class GuardResult:
    ok: bool
    problems: list[str]


def _fact_text(product: Product, business: Business) -> str:
    parts = [json.dumps(product.facts(), ensure_ascii=False), business.name, business.tagline]
    parts.append(money(product.price, business.currency))
    if product.mrp:
        parts.append(money(product.mrp, business.currency))
        parts.append(str(int(round(product.mrp - product.price))))
        parts.append(money(product.mrp - product.price, business.currency))
    return " ".join(parts).lower()


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def check_against_facts(copy: ProductCopy, product: Product, business: Business) -> GuardResult:
    """Flags numbers or product terms that are not in the supplied facts."""
    facts = _fact_text(product, business)
    fact_numbers = _numbers(facts)
    fact_words = set(re.findall(r"[a-z][a-z'-]+", facts))
    text = " ".join([copy.headline, copy.summary, *copy.highlights, copy.whatsapp_text,
                     *(v for _k, v in copy.specs)])
    problems = []
    for n in sorted(_numbers(text) - fact_numbers):
        problems.append(f"number '{n}' is not in the supplied facts")
    for w in sorted(set(re.findall(r"[a-z][a-z'-]+", text.lower())) - fact_words - GLUE_WORDS):
        if len(w) > 3:
            problems.append(f"word '{w}' is not in the supplied facts")
    return GuardResult(not problems, problems)


class TemplateWriter:
    name = "template"

    def write(self, p: Product, business: Business) -> ProductCopy:
        claims = [_sentence(f) for f in p.features[:MAX_CLAIMS]]
        parts = []
        if p.material and p.colour:
            parts.append(_sentence(f"{p.material}, in {p.colour[:1].lower()}{p.colour[1:]}"))
        elif p.material or p.colour:
            parts.append(_sentence(p.material or p.colour))
        if p.pack:
            parts.append(_sentence(f"Sold as a {p.pack}" if not p.pack[0].isdigit() else f"Sold as {p.pack}"))
        if p.dimensions:
            parts.append(_sentence(f"Size: {p.dimensions}"))
        summary = " ".join(parts) or _sentence(p.name)
        specs = [(label, getattr(p, attr)) for label, attr in SPEC_FIELDS if getattr(p, attr)]
        extra = p.features[MAX_CLAIMS:]
        if extra:
            specs.append(("Also", "; ".join(extra)))
        price = money(p.price, business.currency) + (f" {p.unit}" if p.unit else "")
        wa = [f"*{p.name}*", price]
        if p.mrp:
            wa[-1] += f" (MRP {money(p.mrp, business.currency)})"
        wa += [f"- {c}" for c in claims]
        wa.append(f"Code: {p.sku}")
        return ProductCopy(headline=p.name, summary=summary, highlights=claims, specs=specs,
                           whatsapp_text="\n".join(wa), source=self.name)


class ClaudeWriter:
    """Optional polish through the Claude Messages API.

    Needs ANTHROPIC_API_KEY and CATALOGUEAI_MODEL in the environment. Network or
    guard failures fall back to the template copy, so a run never fails because of it.
    """
    name = "llm"
    endpoint = "https://api.anthropic.com/v1/messages"

    def __init__(self, api_key: str | None = None, model: str | None = None):
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        self.model = model or os.environ.get("CATALOGUEAI_MODEL", "")
        self.fallback = TemplateWriter()
        self.last_problems: list[str] = []

    @property
    def available(self) -> bool:
        return bool(self.api_key and self.model)

    def _ask(self, prompt: str) -> str:
        body = json.dumps({
            "model": self.model, "max_tokens": 600,
            "system": ("You rewrite product copy for a catalogue. Use ONLY the facts given. "
                       "Never add numbers, materials, certifications, origins, benefits or "
                       "comparisons that are not in the facts. Reply with JSON only."),
            "messages": [{"role": "user", "content": prompt}],
        }).encode()
        req = urllib.request.Request(self.endpoint, data=body, headers={
            "x-api-key": self.api_key, "anthropic-version": "2023-06-01",
            "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
        return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")

    def write(self, p: Product, business: Business) -> ProductCopy:
        base = self.fallback.write(p, business)
        self.last_problems = []
        if not self.available:
            return base
        prompt = (
            "Facts (JSON):\n" + json.dumps(p.facts(), ensure_ascii=False) +
            "\n\nReturn {\"summary\": one or two plain sentences, \"highlights\": up to 3 short "
            "lines taken from the features in the order given}.")
        try:
            raw = self._ask(prompt)
            data = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
            cand = ProductCopy(headline=p.name, summary=str(data["summary"]).strip(),
                               highlights=[str(h).strip() for h in data["highlights"]][:MAX_CLAIMS],
                               specs=base.specs, whatsapp_text=base.whatsapp_text, source=self.name)
        except Exception as exc:  # noqa: BLE001 - any failure means "use the safe copy"
            self.last_problems = [f"AI polish skipped: {exc}"]
            return base
        guard = check_against_facts(cand, p, business)
        if not guard.ok:
            self.last_problems = ["AI copy rejected: " + "; ".join(guard.problems)]
            return base
        return cand


def get_writer(prefer_llm: bool = False):
    if prefer_llm:
        w = ClaudeWriter()
        if w.available:
            return w
    return TemplateWriter()
