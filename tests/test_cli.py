import json
from pathlib import Path

import pytest
from pdfgen import vector_pdf

from twinvoice.cli import main

VECTORS = Path(__file__).parent / "vectors"


@pytest.fixture
def pdfs(tmp_path):
    good = tmp_path / "good.pdf"
    bad = tmp_path / "bad.pdf"
    good.write_bytes(vector_pdf("identical_de.txt"))
    bad.write_bytes(vector_pdf("iban_swapped.txt"))
    return good, bad


def test_help(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["check", "--help"])
    assert exc.value.code == 0
    assert "§14c UStG" in capsys.readouterr().out


def test_exit_codes(pdfs, capsys):
    good, bad = pdfs
    assert main(["check", str(good)]) == 0
    assert main(["check", str(bad)]) == 1
    assert main(["check", str(bad), "--fail-on", "never"]) == 0
    assert main(["check", str(good.parent)]) == 1  # directory expands to both files
    assert "IDENTICAL" in capsys.readouterr().out


def test_json_output(pdfs, capsys):
    main(["check", str(pdfs[1]), "--format", "json"])
    data = json.loads(capsys.readouterr().out)
    assert data["verdict"] == "deviating"
    assert data["summary"]["conflicts"] == 1
    assert data["conflicts"][0]["kind"] == "iban-not-in-xml"


def test_sarif_output(pdfs, tmp_path):
    out = tmp_path / "r.sarif"
    main(["check", str(pdfs[1]), "--format", "sarif", "-o", str(out)])
    sarif = json.loads(out.read_text(encoding="utf-8"))
    assert sarif["version"] == "2.1.0"
    rules = {r["ruleId"] for r in sarif["runs"][0]["results"]}
    assert rules == {"missing-value", "value-not-in-xml"}


def test_compare_command(capsys):
    rc = main(
        [
            "compare",
            "--xml",
            str(VECTORS / "base_en16931.xml"),
            "--text",
            str(VECTORS / "rounding.txt"),
            "--fail-on",
            "tolerated",
        ]
    )
    assert rc == 1
    assert "TOLERATED" in capsys.readouterr().out


def test_extract_command(pdfs, tmp_path, capsys):
    xml_out, text_out = tmp_path / "x.xml", tmp_path / "x.txt"
    assert (
        main(["extract", str(pdfs[0]), "--xml-out", str(xml_out), "--text-out", str(text_out)]) == 0
    )
    assert b"CrossIndustryInvoice" in xml_out.read_bytes()
    assert "RE-2026-0042" in text_out.read_text(encoding="utf-8")


def test_unverifiable_exit_2(tmp_path):
    f = tmp_path / "x.pdf"
    f.write_bytes(b"not a pdf")
    assert main(["check", str(f)]) == 2


def test_bad_tolerance():
    with pytest.raises(SystemExit) as exc:
        main(["check", "x.pdf", "--tolerance", "abc"])
    assert exc.value.code == 2


def test_control_chars_escaped(tmp_path, capsys):
    text = tmp_path / "t.txt"
    text.write_text("Rechnung\x1b[2J RE-1\n", encoding="utf-8")
    main(["compare", "--xml", str(VECTORS / "base_en16931.xml"), "--text", str(text)])
    assert "\x1b" not in capsys.readouterr().out
