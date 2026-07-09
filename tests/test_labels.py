from app.labels import format_thai_date


def test_format_thai_date_converts_to_buddhist_era():
    assert format_thai_date("2026-07-09") == "09 กรกฎาคม 2569"


def test_format_thai_date_handles_none():
    assert format_thai_date(None) is None


def test_format_thai_date_handles_empty_string():
    assert format_thai_date("") is None


def test_format_thai_date_passes_through_unparseable_input():
    assert format_thai_date("not-a-date") == "not-a-date"
