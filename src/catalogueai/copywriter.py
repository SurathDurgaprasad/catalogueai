"""Copy writers. Default is a deterministic template; an optional LLM writer
(Anthropic API) sits behind the same interface. All copy passes through the FACTS ONLY
checker before use.

Where the key comes from:
- CLI: ``ANTHROPIC_API_KEY`` from the environment (your own machine, your own key).
- Web app: the visitor's own key, sent per request in the ``X-Anthropic-Key`` header
  (see :func:`writer_for_request`). The key lives only in that request's writer object;
  it is never written to disk, logged or returned. The server's ``ANTHROPIC_API_KEY`` is
  used by the web app only when the operator opts in (``USE_SERVER_KEY=1``) or for a
  local-only server on 127.0.0.1.
"""
from __future__ import annotations

import os
import re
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

    def __init__(self, client, model: str = DEFAULT_MODEL, secret: str = ""):
        self.client = client
        self.model = model
        self._secret = secret  # only used to scrub error text; never written anywhere

    def redact(self, text: str) -> str:
        """Error text with the API key (and anything that looks like one) removed."""
        return redact(text, self._secret)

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

    return anthropic.Anthropic(api_key=api_key, timeout=60.0, max_retries=1)


class _UnavailableWriter:
    """Stands in when the anthropic package is missing, so the build falls back per product."""

    name = "llm"

    def __init__(self, exc: Exception):
        self.exc = exc

    def write(self, product: Product) -> str:
        raise self.exc


KEY_HEADER = "X-Anthropic-Key"
MAX_KEY_LENGTH = 300
_KEY_LIKE = re.compile(r"sk-ant-[A-Za-z0-9_\-]{8,}")


def redact(text: str, secret: str = "") -> str:
    text = str(text)
    if secret:
        text = text.replace(secret, "[key removed]")
    return _KEY_LIKE.sub("[key removed]", text)


def clean_header_key(value: str | None) -> str:
    """The key from an X-Anthropic-Key header, or "" if absent or malformed."""
    key = (value or "").strip()
    if not key or len(key) > MAX_KEY_LENGTH or not all(33 <= ord(c) < 127 for c in key):
        return ""
    return key


def server_key_allowed(env: Mapping[str, str] | None = None, local_only: bool = False) -> bool:
    """May the web app fall back to the server's own ANTHROPIC_API_KEY?

    Only when the operator opts in with USE_SERVER_KEY=1, or for a server bound to
    127.0.0.1 (local self-hosting). A public demo never spends the operator's key.
    """
    env = os.environ if env is None else env
    return local_only or env.get("USE_SERVER_KEY", "") == "1"


def get_copy_writer(env: Mapping[str, str] | None = None,
                    client_factory: Callable[[str], object] | None = None,
                    api_key: str | None = None) -> CopyWriter:
    """CLI and library entry point. ``api_key`` overrides ANTHROPIC_API_KEY when given."""
    env = os.environ if env is None else env
    mode = (env.get("CATALOGUEAI_COPY_MODE") or "auto").lower()
    key = api_key if api_key is not None else env.get("ANTHROPIC_API_KEY")
    if mode == "template" or not key:
        return TemplateCopyWriter()
    factory = client_factory or _default_client_factory
    try:
        client = factory(key)
    except ImportError as exc:
        return _UnavailableWriter(exc)
    return AnthropicCopyWriter(client, model=env.get("CATALOGUEAI_MODEL") or DEFAULT_MODEL, secret=key)


def writer_for_request(header_value: str | None, env: Mapping[str, str] | None = None,
                       allow_server_key: bool = False,
                       client_factory: Callable[[str], object] | None = None) -> CopyWriter:
    """Web app entry point: the visitor's key from the header, else template copy.

    The server's ANTHROPIC_API_KEY is used only when ``allow_server_key`` is true
    (see :func:`server_key_allowed`). The returned writer is meant for one request only.
    """
    env = os.environ if env is None else env
    key = clean_header_key(header_value)
    if not key and allow_server_key:
        key = env.get("ANTHROPIC_API_KEY") or ""
    return get_copy_writer(env, client_factory, api_key=key)


def describe_error(exc: Exception, writer: object = None) -> str:
    """A short, key-free reason for a failed AI call, safe to show and to store."""
    kind = type(exc).__name__
    if "Authentication" in kind or "PermissionDenied" in kind:
        return "Anthropic did not accept the API key."
    if "RateLimit" in kind:
        return "Anthropic rate limit reached for this key. Try again in a minute."
    if isinstance(exc, ModuleNotFoundError):
        return "The anthropic package is not installed on this server (pip install '.[llm]')."
    scrub = getattr(writer, "redact", None) or redact
    return scrub(f"{kind}: {exc}")[:300]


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
    stop = ""  # a rejected key or missing package: no point calling again for every product
    for p in products:
        if stop:
            results[p.sku] = CopyResult(template.write(p), "template-fallback", error=stop)
            continue
        try:
            text = writer.write(p)
        except Exception as exc:  # LLM unavailable -> deterministic fallback
            reason = describe_error(exc, writer)
            if "Authentication" in type(exc).__name__ or isinstance(exc, ImportError):
                stop = reason
            results[p.sku] = CopyResult(template.write(p), "template-fallback", error=reason)
            continue
        check = check_copy(text, p)
        if check.ok:
            results[p.sku] = CopyResult(text, writer.name)
        else:
            results[p.sku] = CopyResult(template.write(p), "template-fallback",
                                        violations=check.violations, rejected_text=text)
    return results
