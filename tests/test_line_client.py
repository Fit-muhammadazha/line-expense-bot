import base64
import hashlib
import hmac

from app.config import settings
from app.line_client import verify_signature


def _sign(body: bytes) -> str:
    mac = hmac.new(settings.line_channel_secret.encode(), body, hashlib.sha256).digest()
    return base64.b64encode(mac).decode()


def test_verify_signature_accepts_correctly_signed_body():
    body = b'{"events": []}'
    assert verify_signature(body, _sign(body)) is True


def test_verify_signature_rejects_tampered_body():
    body = b'{"events": []}'
    signature = _sign(body)
    tampered_body = b'{"events": ["injected"]}'
    assert verify_signature(tampered_body, signature) is False


def test_verify_signature_rejects_wrong_signature():
    body = b'{"events": []}'
    assert verify_signature(body, "not-a-real-signature") is False
