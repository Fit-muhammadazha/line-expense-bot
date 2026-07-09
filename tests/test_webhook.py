import base64
import hashlib
import hmac

from app.config import settings


def _sign(body: bytes) -> str:
    mac = hmac.new(settings.line_channel_secret.encode(), body, hashlib.sha256).digest()
    return base64.b64encode(mac).decode()


def test_webhook_rejects_missing_signature(client):
    resp = client.post("/webhook", content=b'{"events": []}')
    assert resp.status_code == 400


def test_webhook_rejects_invalid_signature(client):
    resp = client.post(
        "/webhook",
        content=b'{"events": []}',
        headers={"X-Line-Signature": "not-a-real-signature"},
    )
    assert resp.status_code == 400


def test_webhook_accepts_correctly_signed_empty_events(client):
    body = b'{"events": []}'
    resp = client.post("/webhook", content=body, headers={"X-Line-Signature": _sign(body)})
    assert resp.status_code == 200


def test_webhook_rejects_body_tampered_after_signing(client):
    body = b'{"events": []}'
    signature = _sign(body)
    tampered = b'{"events": [{"injected": true}]}'
    resp = client.post("/webhook", content=tampered, headers={"X-Line-Signature": signature})
    assert resp.status_code == 400
