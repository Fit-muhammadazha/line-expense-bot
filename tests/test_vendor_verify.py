from app.vendor_verify import valid_tax_id


def test_valid_tax_id_accepts_known_good_id():
    # Real registered juristic ID, verified against DBD open data during development
    assert valid_tax_id("0107565000395") is True


def test_valid_tax_id_rejects_bad_checksum():
    assert valid_tax_id("1234567890123") is False


def test_valid_tax_id_rejects_wrong_length():
    assert valid_tax_id("123456789") is False
    assert valid_tax_id("12345678901234") is False


def test_valid_tax_id_rejects_none_or_empty():
    assert valid_tax_id(None) is False
    assert valid_tax_id("") is False


def test_valid_tax_id_strips_non_digits():
    # same digits as the known-good ID, with formatting characters mixed in
    assert valid_tax_id("0-1075-65000-395") is True
