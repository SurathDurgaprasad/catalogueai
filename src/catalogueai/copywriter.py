"""Copy writers. Default is a deterministic template; an optional LLM writer
(Anthropic API, key from ANTHROPIC_API_KEY) sits behind the same interface.
All copy passes through the FACTS ONLY checker before use."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Callable, Mapping, Protocol

from .factcheck import Violation, check_copy
from .models import Product

DEFAULT_MODEL = "claude-opus-5-5"


class CopyWriter(Protocol):
    name: str

    def write(self, product: Product) -> str: ...


class TemplateCopyWriter:
    """Deterministic: only rearranges strings that already exist in the row."""

    name = "template"

    def write(self, product: Product) -> str:
        parts = [f"{product.name}: {product.material}, {product.size}."]
        parts += [f if f.endswith(".") else f + "." for f in product.facts]
        parts.append(f"Minimum order {product.moq} units.")
        return " ".join(parts)


SYSTEM_PROMPT = (
    "You write short product catalogue copy for a kitchenware distributor's dealers. "
    "Use ONLY the facts provided. Do not add any number, material, certification, "
    "safety or usage claim, comparison or superlative that is not in the facts. "
    "If unsure, leave it out. Reply with the copy only: 1-2 plain sentences, no markdown."
)


class AnthropicCopyWriter:
    name = "llm"

    def __init__(self, client, model: str = DEFAULT_MODEL):
        self.client = client
        self.model = model

    def _prompt(self, p: Product) -> str:
        facts = "\n".join(f"- {f}" for f in p.facts) or "- (none)"
        return (
            "Write copy using only these facts from the product sheet.\n"
            f"SKU: {p.sku}\nName: {p.name}\nCategory: {p.category}\nSize: {p.size}\n"
            f"Material: {p.material}\nMinimum order quantity: {p.moq} units\nFacts:\n{facts}"
        )

    def write(self, product: Product) -> str:
        resp = self.client.beta.messages.create(
            model=self.model,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": self._prompt(product)}],
        )
        if getattr(resp, "stop_reason", None) == "refusal":
            raise RuntimeError("model declined the request")
        text = "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", "") == "text")
        if not text.strip():
            raise RuntimeError("empty response")
        return text.strip()


def _default_client_factory(api_key: str):
    import anthropic  # optional dependency

    return anthropic.Anthropic(api_key=api_key)


def get_copy_writer(env: Mapping[str, str] | None = None,
                    client_factory: Callable[[str], object] | None = None) -> CopyWriter:
    env = os.environ if env is None else env
    mode = (env.get("CATALOGUEAI_COPY_MODE") or "auto").lower()
    key = env.get("ANTHROPIC_API_KEY")
    if mode == "template" or not key:
        return TemplateCopyWriter()
    factory = client_factory or _default_client_factory
    return AnthropicCopyWriter(factory(key), model=env.get("CATALOGUEAI_MODEL") or DEFAULT_MODEL)


@dataclass
class CopyResult:
    text: str
    source: str  # "template" | "llm" | "template-fallback"
    violations: list[Violation] = field(default_factory=list)
    rejected_text: str = ""
    error: str = ""


def generate_copy(products: list[Product], writer: CopyWriter) -> dict[str, CopyResult]:
    template = TemplateCopyWriter()
    results: dict[str, CopyResult] = {}
    for p in products:
        try:
            text = writer.write(p)
        except Exception as exc:  # LLM unavailable -> deterministic fallback
            results[p.sku] = CopyResult(template.write(p), "template-fallback", error=str(exc))
            continue
        check = check_copy(text, p)
        if check.ok:
            results[p.sku] = CopyResult(text, writer.name)
        else:
            results[p.sku] = CopyResult(template.write(p), "template-fallback",
                                        violations=check.violations, rejected_text=text)
    return results
