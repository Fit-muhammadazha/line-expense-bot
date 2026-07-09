import pytest

from app.bahttext import bahttext


@pytest.mark.parametrize(
    "amount,expected",
    [
        (331, "สามร้อยสามสิบเอ็ดบาทถ้วน"),
        (19, "สิบเก้าบาทถ้วน"),
        (1, "หนึ่งบาทถ้วน"),
        (100, "หนึ่งร้อยบาทถ้วน"),
        (21, "ยี่สิบเอ็ดบาทถ้วน"),
        (1250.50, "หนึ่งพันสองร้อยห้าสิบบาทห้าสิบสตางค์"),
        (0, "ศูนย์บาทถ้วน"),
        (39.96, "สามสิบเก้าบาทเก้าสิบหกสตางค์"),
    ],
)
def test_bahttext(amount, expected):
    assert bahttext(amount) == expected


def test_bahttext_none_defaults_to_zero():
    assert bahttext(None) == "ศูนย์บาทถ้วน"
