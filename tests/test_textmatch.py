from decimal import Decimal as D

import pytest

from twinvoice.textmatch import VisualText, date_variants, number_values


@pytest.mark.parametrize(
    ("visual", "structured", "expected"),
    [
        ("Adresse: Gartenstraße 42, Berlin", "Gartenstraße 42", "match"),
        ("Gartenstraße\n42", "Gartenstraße   42", "match"),
        ("Gartenstr. 42", "Gartenstraße 42", "tolerated"),
        ("Gartenstraße 42", "Gartenstr. 42", "tolerated"),
        ("Gartenstrasse 42", "Gartenstraße 42", "match"),
        ("Garten Str. 42", "Garten Straße 42", "tolerated"),
        ("Gartenstraße 420", "Gartenstraße 42", "missing"),
        ("Gartenstraße 42a", "Gartenstraße 42", "missing"),
        ("Andere Straße 42", "Gartenstraße 42", "missing"),
        ("Gartenstraße 4 2", "Gartenstraße 42", "missing"),
        ("Gartenstraße 42", "", "missing"),
    ],
)
def test_find_street(visual, structured, expected):
    assert VisualText(visual).find_street(structured) == expected


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("1.234,50", {D("1234.50")}),
        ("1,234.50", {D("1234.50")}),
        ("1234,5", {D("1234.5")}),
        ("1.234", {D("1234"), D("1.234")}),
        ("12.345.678", {D("12345678")}),
        ("1'234.50", {D("1234.50")}),
        ("-19,00", {D("-19.00")}),
        ("100", {D("100")}),
        ("12.34.56", set()),
    ],
)
def test_number_values(token, expected):
    assert number_values(token) == expected


def test_date_variants_cover_common_styles():
    v = date_variants("2026-03-05")
    for want in (
        "05.03.2026",
        "5.3.2026",
        "2026-03-05",
        "05/03/2026",
        "5. März 2026",
        "March 5, 2026",
        "5 mars 2026",
        "05.03.26",
    ):
        assert want in v


def test_amount_search_ignores_percent_tokens():
    vt = VisualText("MwSt 19,00 %\nSumme 100,00")
    assert vt.find_amount("19.00", D("0.01"))[0] == "missing"
    assert vt.find_amount("100.00", D("0.01"))[0] == "match"


def test_amount_space_grouping_and_nbsp():
    vt = VisualText("Total TTC 12\u202f345,67 €")
    assert vt.find_amount("12345.67", D("0"))[0] == "match"


def test_amount_tolerance():
    vt = VisualText("Gesamt 99,99")
    assert vt.find_amount("100.00", D("0.01"))[0] == "tolerated"
    assert vt.find_amount("100.00", D("0"))[0] == "missing"


def test_id_word_boundaries():
    vt = VisualText("Rechnung R12345 vom")
    assert vt.find_id("R1234") == "missing"
    assert vt.find_id("R12345") == "match"


def test_letter_spaced_id():
    vt = VisualText("R E - 2 0 2 6 - 0 0 4 2")
    assert vt.find_id("RE-2026-0042") == "match"


def test_name_multiline_and_case():
    vt = VisualText("MUSTER\nVERSICHERUNG a.G.")
    assert vt.find_name("Muster Versicherung a.G.") == "match"
    assert vt.find_name("Muster-Versicherung aG") == "tolerated"


def test_compact_ids():
    vt = VisualText("IBAN DE89 3704 0044 0532 0130 00 USt-IdNr. DE 123.456.789")
    assert vt.find_compact_id("DE89370400440532013000") == "match"
    assert vt.find_compact_id("DE123456789") == "match"
    assert vt.find_compact_id("DE999999999") == "missing"
