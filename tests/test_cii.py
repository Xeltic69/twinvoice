from pathlib import Path

import pytest

from twinvoice import CiiError, parse_cii

VECTORS = Path(__file__).parent / "vectors"


def test_parse_base_values():
    inv = parse_cii((VECTORS / "base_en16931.xml").read_bytes())
    vals = {v.key: v.value for v in inv.values}
    assert vals["invoice_number"] == "RE-2026-0042"
    assert vals["issue_date"] == "2026-03-15"
    assert vals["seller_vat_id"] == "DE123456789"
    assert vals["seller_tax_number"] == "143/123/45678"
    assert vals["seller_street"] == "Beispielweg 7"
    assert vals["vat_1_amount"] == "190.00"
    assert vals["grand_total"] == "1404.00"
    assert inv.ibans == {"DE89370400440532013000"}
    assert inv.profile == "urn:cen.eu:en16931:2017"


def test_parse_zugferd1():
    inv = parse_cii((VECTORS / "zugferd1_basic.xml").read_bytes())
    assert inv.syntax.startswith("ZUGFeRD 1.0")
    assert {v.key for v in inv.values} >= {"invoice_number", "vat_1_rate", "grand_total"}


def test_rejects_ubl():
    with pytest.raises(CiiError, match="unsupported root"):
        parse_cii(b'<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"/>')


def test_rejects_entities():
    bomb = b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]><r>&b;</r>'
    with pytest.raises(CiiError):
        parse_cii(bomb)


def test_rejects_garbage():
    with pytest.raises(CiiError):
        parse_cii(b"not xml")


def test_invalid_calendar_date_is_skipped():
    xml = (VECTORS / "base_en16931.xml").read_bytes().replace(b"20260315", b"20261341")
    inv = parse_cii(xml)
    assert "issue_date" not in {v.key for v in inv.values}


def test_accounting_currency_tax_total():
    xml = (
        (VECTORS / "base_en16931.xml")
        .read_bytes()
        .replace(
            b'<ram:TaxTotalAmount currencyID="EUR">204.00</ram:TaxTotalAmount>',
            b'<ram:TaxTotalAmount currencyID="EUR">204.00</ram:TaxTotalAmount>'
            b'<ram:TaxTotalAmount currencyID="CHF">190.00</ram:TaxTotalAmount>',
        )
    )
    keys = {v.key: v.value for v in parse_cii(xml).values}
    assert keys["tax_total"] == "204.00"
    assert keys["tax_total_accounting"] == "190.00"
