from pathlib import Path

from pdfgen import make_pdf, vector_pdf

from twinvoice import check_pdf, extract

VECTORS = Path(__file__).parent / "vectors"


def test_extract_roundtrip():
    parts = extract(vector_pdf("identical_de.txt"))
    assert parts.xml_name == "factur-x.xml"
    assert b"RE-2026-0042" in parts.xml
    assert "Müller Bürotechnik GmbH" in parts.text
    assert parts.pages == 1


def test_check_pdf_identical_and_manipulated():
    assert check_pdf(vector_pdf("identical_de.txt")).verdict == "identical"
    bad = check_pdf(vector_pdf("vat_manipulated.txt"))
    assert bad.verdict == "deviating"
    assert bad.attachment == "factur-x.xml"


def test_legacy_attachment_names():
    xml = (VECTORS / "base_en16931.xml").read_bytes()
    lines = (VECTORS / "identical_de.txt").read_text(encoding="utf-8").splitlines()
    for name in ("zugferd-invoice.xml", "ZUGFeRD-invoice.xml", "xrechnung.xml", "other.xml"):
        assert check_pdf(make_pdf(lines, xml, name)).verdict == "identical", name


def test_no_attachment_is_unverifiable():
    r = check_pdf(make_pdf(["Rechnung 1"], None))
    assert r.verdict == "unverifiable"
    assert "no embedded CII" in r.reasons[0]


def test_non_cii_attachment_is_unverifiable():
    r = check_pdf(make_pdf(["Rechnung 1"], b"<Invoice/>", "invoice.xml"))
    assert r.verdict == "unverifiable"
    assert "invoice.xml" in r.reasons[0]


def test_not_a_pdf():
    r = check_pdf(b"%PDF-garbage")
    assert r.verdict == "unverifiable"


def test_empty_text_layer():
    r = check_pdf(make_pdf([], (VECTORS / "base_en16931.xml").read_bytes()))
    assert r.verdict == "unverifiable"
    assert "text layer" in r.reasons[0]


def test_example_files_match_vectors():
    examples = Path(__file__).parent.parent / "examples"
    assert check_pdf(examples / "hybrid-identical.pdf").verdict == "identical"
    assert check_pdf(examples / "hybrid-iban-swapped.pdf").verdict == "deviating"
