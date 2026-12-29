import pytest

from catalogueai.copywriter import (
    AnthropicCopyWriter,
    TemplateCopyWriter,
    generate_copy,
    get_copy_writer,
)
from catalogueai.factcheck import check_copy


def _kadai(products):
    return next(p for p in products if p.sku == "KW-KAD-001")


def test_template_copy_passes_fact_check_for_every_product(products):
    writer = TemplateCopyWriter()
    for p in products:
        text = writer.write(p)
        result = check_copy(text, p)
        assert result.ok, (p.sku, text, result.violations)


def test_template_copy_restates_sheet_facts(products):
    p = _kadai(products)
    text = TemplateCopyWriter().write(p)
    assert p.name in text
    assert p.material.lower() in text.lower()
    assert p.size in text


def test_restating_facts_is_allowed(products):
    p = _kadai(products)
    text = f"{p.name} in {p.material}, {p.size}. MOQ {p.moq} units. MRP Rs. {p.mrp:,.0f}."
    assert check_copy(text, p).ok


@pytest.mark.parametrize(
    "hallucination, kind",
    [
        ("Comes with a 5-year warranty.", "number"),
        ("Holds 12 litres.", "number"),
        ("Made from pure copper.", "material"),
        ("Crafted in solid cast iron.", "material"),
        ("The best kadai in India.", "superlative"),
        ("Our most durable pan ever.", "superlative"),
        ("Unbeatable quality.", "superlative"),
        ("Dishwasher safe and microwave safe.", "claim"),
        ("ISO certified and BPA-free.", "claim"),
    ],
)
def test_hallucinated_claims_are_caught(products, hallucination, kind):
    p = _kadai(products)
    base = TemplateCopyWriter().write(p)
    result = check_copy(base + " " + hallucination, p)
    assert not result.ok
    assert any(v.kind == kind for v in result.violations), result.violations


def test_claim_allowed_when_present_in_source(products):
    # The sample tawa lists "Induction compatible" as a fact.
    p = next(p for p in products if "Induction compatible" in p.facts)
    assert check_copy(f"{p.name}. Induction compatible.", p).ok


def test_violation_message_names_offending_text(products):
    p = _kadai(products)
    result = check_copy("Lifetime warranty on the best copper kadai.", p)
    joined = " | ".join(v.text.lower() for v in result.violations)
    assert "copper" in joined and "best" in joined and "lifetime" in joined


class FakeMessages:
    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)

        class Block:
            type = "text"
            text = self.reply

        class Resp:
            stop_reason = "end_turn"
            content = [Block()]

        return Resp()


class FakeClient:
    def __init__(self, reply):
        self.messages = FakeMessages(reply)
        self.beta = self


def test_llm_writer_sends_only_sheet_facts(products):
    p = _kadai(products)
    client = FakeClient("ok")
    AnthropicCopyWriter(client=client).write(p)
    call = client.messages.calls[0]
    prompt = str(call["messages"]) + str(call.get("system", ""))
    assert p.sku in prompt and p.material in prompt
    assert "only" in prompt.lower()


def test_hallucinating_llm_copy_is_rejected_and_replaced(products):
    p = _kadai(products)
    client = FakeClient(f"The best {p.name} ever, now with a lifetime warranty!")
    results = generate_copy([p], AnthropicCopyWriter(client=client))
    r = results[p.sku]
    assert r.source == "template-fallback"
    assert r.rejected_text.startswith("The best")
    assert r.violations
    assert check_copy(r.text, p).ok


def test_faithful_llm_copy_is_kept(products):
    p = _kadai(products)
    faithful = f"{p.name}: {p.material}, {p.size}. Minimum order {p.moq} units."
    results = generate_copy([p], AnthropicCopyWriter(client=FakeClient(faithful)))
    assert results[p.sku].source == "llm"
    assert results[p.sku].text == faithful


def test_llm_errors_fall_back_to_template(products):
    p = _kadai(products)

    client = FakeClient("unused")

    def boom(**kw):
        raise ConnectionError("offline")

    client.messages.create = boom
    results = generate_copy([p], AnthropicCopyWriter(client=client))
    assert results[p.sku].source == "template-fallback"


def test_default_writer_is_template_without_api_key():
    assert isinstance(get_copy_writer(env={}), TemplateCopyWriter)


def test_api_key_selects_llm_writer_with_injected_client():
    made = {}

    def factory(api_key):
        made["key"] = api_key
        return FakeClient("x")

    w = get_copy_writer(env={"ANTHROPIC_API_KEY": "test-placeholder"}, client_factory=factory)
    assert isinstance(w, AnthropicCopyWriter)
    assert made["key"] == "test-placeholder"


def test_template_mode_can_be_forced_even_with_key():
    w = get_copy_writer(env={"ANTHROPIC_API_KEY": "x", "CATALOGUEAI_COPY_MODE": "template"})
    assert isinstance(w, TemplateCopyWriter)
