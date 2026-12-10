from twinvoice.compare import _valid_iban, find_ibans, find_vat_ids


def test_iban_checksum():
    assert _valid_iban("DE89370400440532013000")
    assert not _valid_iban("DE89370400440532013001")


def test_find_ibans_grouped_and_adjacent():
    text = (
        "IBAN: DE89 3704 0044 0532 0130 00 BIC COBADEFFXXX\n"
        "GB82 WEST 1234 5698 7654 32 oder DE02120300000000202051"
    )
    assert [i for i, _ in find_ibans(text)] == [
        "DE89370400440532013000",
        "GB82WEST12345698765432",
        "DE02120300000000202051",
    ]


def test_find_ibans_ignores_invalid():
    assert find_ibans("DE00 1234 5678 9012 3456 78") == []


def test_vat_ids_labelled_and_german_format():
    text = "USt-IdNr.: ATU12345678\nWEEE-Reg.-Nr. DE87654321\nBemerkungen\nTax DE 123 456 789"
    found = [v for v, _ in find_vat_ids(text)]
    assert "ATU12345678" in found
    assert "DE123456789" in found
    assert "DE87654321" not in found  # 8 digits: not a German VAT id
    assert not any(v.startswith("BEMERK") for v in found)


def test_vat_id_inside_iban_is_ignored():
    assert find_vat_ids("IBAN DE89370400440532013000") == []
