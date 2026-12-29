"""The demo landing page builds from the current engine and references files that exist."""
import importlib.util
import re
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which("pdftoppm") is None, reason="pdftoppm (poppler-utils) is not installed")
def test_demo_page_builds(tmp_path):
    spec = importlib.util.spec_from_file_location("build_demo", ROOT / "demo" / "build_demo.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    page = mod.build(tmp_path).read_text(encoding="utf-8")
    assert "{{" not in page and "CatalogueFactCheck" in page and "Sahara Kitchenware" in page
    assert "\u20b92,999" in page  # plans and prices section
    for ref in set(re.findall(r'src="((?:assets|catalogue)/[^"]+)"', page)):
        assert (tmp_path / ref).is_file(), ref
    assert (tmp_path / "catalogue" / "index.html").is_file()
