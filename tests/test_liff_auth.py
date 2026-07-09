import time

from app.liff_auth import make_edit_token, verify_edit_token


def test_valid_token_verifies():
    token = make_edit_token("EXP-123")
    assert verify_edit_token("EXP-123", token) is True


def test_token_rejected_for_wrong_expense_id():
    token = make_edit_token("EXP-123")
    assert verify_edit_token("EXP-456", token) is False


def test_tampered_signature_rejected():
    token = make_edit_token("EXP-123")
    exp, sig = token.split(".", 1)
    tampered = f"{exp}.{sig[:-1]}x"
    assert verify_edit_token("EXP-123", tampered) is False


def test_expired_token_rejected():
    past_exp = int(time.time()) - 10
    from app.liff_auth import _sign

    sig = _sign("EXP-123", past_exp)
    expired_token = f"{past_exp}.{sig}"
    assert verify_edit_token("EXP-123", expired_token) is False


def test_malformed_token_rejected():
    assert verify_edit_token("EXP-123", "not-a-valid-token") is False
    assert verify_edit_token("EXP-123", "") is False
    assert verify_edit_token("EXP-123", "abc.def") is False
