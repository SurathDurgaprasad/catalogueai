import json

from catalogueai.cli import main


def test_cli_end_to_end(tmp_path, capsys):
    inp = tmp_path / "input"
    ws = tmp_path / "ws"
    assert main(["sample", str(inp)]) == 0
    xlsx, photos = inp / "products.xlsx", inp / "photos"
    assert xlsx.exists() and photos.is_dir()

    assert main(["validate", str(xlsx), "--photos", str(photos)]) == 0
    assert "No problems found" in capsys.readouterr().out

    assert main(["build", str(xlsx), "--photos", str(photos), "--workspace", str(ws)]) == 0
    out = capsys.readouterr().out
    build_id = json.loads((next((ws / "drafts").iterdir()) / "manifest.json").read_text(encoding="utf-8"))["build_id"]
    assert build_id in out

    assert main(["publish", "--workspace", str(ws)]) == 2
    assert "not approved" in capsys.readouterr().err

    assert main(["approve", build_id, "--by", "Meera Test", "--workspace", str(ws)]) == 0
    assert main(["list", "--workspace", str(ws)]) == 0
    assert "approved" in capsys.readouterr().out

    assert main(["publish", build_id, "--workspace", str(ws)]) == 0
    assert (ws / "published" / build_id / "catalogue.pdf").exists()


def test_cli_validate_reports_rows_and_fails(tmp_path, capsys):
    inp = tmp_path / "bad"
    assert main(["sample", str(inp), "--with-errors"]) == 0
    capsys.readouterr()
    rc = main(["validate", str(inp / "products.xlsx"), "--photos", str(inp / "photos")])
    assert rc == 1
    out = capsys.readouterr().out
    assert "Row " in out and "duplicate" in out.lower()


def test_cli_build_refuses_invalid_sheet(tmp_path, capsys):
    inp = tmp_path / "bad"
    main(["sample", str(inp), "--with-errors"])
    rc = main(["build", str(inp / "products.xlsx"), "--photos", str(inp / "photos"), "--workspace", str(tmp_path / "ws")])
    assert rc == 1
    assert "Row " in capsys.readouterr().out


def test_cli_approve_unknown_build(tmp_path, capsys):
    assert main(["approve", "missing", "--by", "A", "--workspace", str(tmp_path)]) == 2
    assert "not found" in capsys.readouterr().err


def test_cli_template_writes_blank_workbook(tmp_path, capsys):
    from openpyxl import load_workbook
    out = tmp_path / "blank.xlsx"
    assert main(["template", str(out)]) == 0
    wb = load_workbook(out)
    assert wb.sheetnames == ["Products", "How to fill"]
    assert wb["Products"].max_row == 1 and wb["Products"]["A1"].value == "sku"
