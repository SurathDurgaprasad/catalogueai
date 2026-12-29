"""The demo page's browser copy of the fact checker must flag exactly what the Python one flags."""
import json
import shutil
import subprocess
from importlib import resources

import pytest

from catalogueai.copywriter import TemplateCopyWriter
from catalogueai.factcheck import check_copy, vocabulary

NODE = shutil.which("node")

PHRASES = [
    "",
    "Riveted handles with a 5-year warranty.",
    "The best kadai, dishwasher safe and ISO certified.",
    "Most durable copper bottle ever, 12 litres.",
    "Hand-wash only. Screw cap. 1 L copper bottle.",
    "Two pieces in cast iron, award winning and BPA-free.",
    "No. 1 choice: premium, eco-friendly, made in India.",
    "Holds 1,500 ml; 3.50 L; 007 pieces; KW-STO-008 code.",
    "Induction compatible tawa with wooden handle, 4 mm base.",
    "Unbeatable price \u2019s top-notch glass lid; least expensive.",
]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_js_mirror_matches_python(products):
    js = resources.files("catalogueai") / "web_assets" / "factcheck.js"
    cases = []
    for p in products:
        for text in PHRASES + [TemplateCopyWriter().write(p)]:
            expected = sorted({(v.kind, v.text) for v in check_copy(text, p).violations})
            cases.append({"text": text, "sku": p.sku, "source": p.source_fields(), "expected": expected})
    script = (
        "const fc = require(process.argv[1]); const d = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
        "const out = d.cases.map(c => fc.checkCopy(c.text, c.sku, c.source, d.vocab)"
        ".map(v => [v.kind, v.text]).sort()); process.stdout.write(JSON.stringify(out));"
    )
    with resources.as_file(js) as path:
        res = subprocess.run([NODE, "-e", script, str(path)], input=json.dumps({"cases": cases, "vocab": vocabulary()}),
                             capture_output=True, text=True, check=True)
    got = json.loads(res.stdout)
    mismatches = [(c["sku"], c["text"], c["expected"], sorted(map(tuple, g)))
                  for c, g in zip(cases, got) if sorted(map(tuple, g)) != [tuple(x) for x in c["expected"]]]
    assert not mismatches, mismatches[:5]
    assert any(c["expected"] for c in cases)  # the phrases do trigger violations
