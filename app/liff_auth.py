import base64
import hashlib
import hmac
import time

from app.config import settings

TOKEN_TTL_SECONDS = 7 * 24 * 3600  # 1 week — receipts get edited days after submission


def _sign(expense_id: str, exp: int) -> str:
    msg = f"{expense_id}:{exp}".encode()
    mac = hmac.new(settings.line_channel_secret.encode(), msg, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).decode().rstrip("=")


def make_edit_token(expense_id: str) -> str:
    exp = int(time.time()) + TOKEN_TTL_SECONDS
    sig = _sign(expense_id, exp)
    return f"{exp}.{sig}"


def verify_edit_token(expense_id: str, token: str) -> bool:
    try:
        exp_str, sig = token.split(".", 1)
        exp = int(exp_str)
    except (ValueError, AttributeError):
        return False

    if time.time() > exp:
        return False

    expected = _sign(expense_id, exp)
    return hmac.compare_digest(expected, sig)
