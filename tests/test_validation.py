import openpyxl

from catalogueai.loader import load_rows, to_products, REQUIRED_FIELDS
from catalogueai.validate import validate, format_report


def _edit(xlsx, edits):
    """edits: list of (excel_row, header, value)."""
    wb = openpyxl.load_workbook(xlsx)
    ws = wb["Products"]
    headers = [c.value for c in ws[1]]
    for row, header, value in edits:
        ws.cell(row=row, column=headers.index(header) + 1).value = value
    wb.save(xlsx)


def test_clean_sample_has_no_issues(sample):
    xlsx, photos = sample
    rows = load_rows(xlsx)
    assert len(rows) >= 10
    assert validate(rows, photos) == []


def test_rows_carry_excel_row_numbers(sample):
    xlsx, _ = sample
    rows = load_rows(xlsx)
    assert rows[0].row == 2  # header is row 1


def test_missing_photo_reported_with_row(sample):
    xlsx, photos = sample
    _edit(xlsx, [(4, "photo", "does-not-exist.png")])
    issues = validate(load_rows(xlsx), photos)
    assert [(i.row, i.code) for i in issues] == [(4, "missing_photo")]


def test_duplicate_sku_reported_with_row(sample):
    xlsx, photos = sample
    rows = load_rows(xlsx)
    first_sku = rows[0].values["sku"]
    _edit(xlsx, [(5, "sku", first_sku)])
    issues = validate(load_rows(xlsx), photos)
    dup = [i for i in issues if i.code == "duplicate_sku"]
    assert len(dup) == 1
    assert dup[0].row == 5
    assert "row 2" in dup[0].message


def test_dealer_price_above_mrp_reported(sample):
    xlsx, photos = sample
    rows = load_rows(xlsx)
    mrp = rows[2].values["mrp"]
    _edit(xlsx, [(4, "dealer_price_silver", mrp + 50)])
    issues = validate(load_rows(xlsx), photos)
    assert [(i.row, i.code, i.field) for i in issues] == [
        (4, "price_above_mrp", "dealer_price_silver")
    ]


def test_blank_required_fields_reported(sample):
    xlsx, photos = sample
    _edit(xlsx, [(3, "name", None), (6, "mrp", "  ")])
    issues = validate(load_rows(xlsx), photos)
    got = {(i.row, i.code, i.field) for i in issues}
    assert (3, "blank_required", "name") in got
    assert (6, "blank_required", "mrp") in got


def test_non_numeric_price_reported(sample):
    xlsx, photos = sample
    _edit(xlsx, [(3, "dealer_price_gold", "cheap")])
    issues = validate(load_rows(xlsx), photos)
    assert [(i.row, i.code) for i in issues] == [(3, "not_a_number")]


def test_required_fields_cover_spec():
    for f in ["sku", "name", "category", "mrp", "moq", "photo"]:
        assert f in REQUIRED_FIELDS


def test_report_lists_each_problem_with_row_number(tmp_path):
    from catalogueai.sample import generate_sample

    xlsx, photos = generate_sample(tmp_path / "bad", with_errors=True)
    issues = validate(load_rows(xlsx), photos)
    codes = {i.code for i in issues}
    assert {"missing_photo", "duplicate_sku", "price_above_mrp", "blank_required"} <= codes
    report = format_report(issues)
    for issue in issues:
        assert f"Row {issue.row}" in report
    assert f"{len(issues)} problem" in report


def test_report_for_clean_sheet():
    assert "No problems found" in format_report([])


def test_to_products_parses_types(products):
    p = products[0]
    assert isinstance(p.mrp, float)
    assert isinstance(p.moq, int)
    assert set(p.tiers) == {"Gold", "Silver", "Bronze"}
    assert all(price <= p.mrp for price in p.tiers.values())
    assert p.facts and all(isinstance(f, str) for f in p.facts)
