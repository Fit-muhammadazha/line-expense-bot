import base64
import hashlib
import hmac

import httpx

from app.config import settings

REPLY_URL = "https://api.line.me/v2/bot/message/reply"
PUSH_URL = "https://api.line.me/v2/bot/message/push"
CONTENT_URL = "https://api-data.line.me/v2/bot/message/{message_id}/content"
PROFILE_URL = "https://api.line.me/v2/bot/profile/{user_id}"


def verify_signature(body: bytes, x_line_signature: str) -> bool:
    mac = hmac.new(settings.line_channel_secret.encode(), body, hashlib.sha256).digest()
    expected = base64.b64encode(mac).decode()
    return hmac.compare_digest(expected, x_line_signature)


def _headers() -> dict:
    return {"Authorization": f"Bearer {settings.line_channel_access_token}"}


def download_content(message_id: str) -> bytes:
    url = CONTENT_URL.format(message_id=message_id)
    with httpx.Client(timeout=30) as client:
        resp = client.get(url, headers=_headers())
        resp.raise_for_status()
        return resp.content


def reply(reply_token: str, text: str) -> None:
    body = {"replyToken": reply_token, "messages": [{"type": "text", "text": text}]}
    with httpx.Client(timeout=10) as client:
        resp = client.post(REPLY_URL, headers={**_headers(), "Content-Type": "application/json"}, json=body)
        resp.raise_for_status()


def push(user_id: str, text: str) -> None:
    body = {"to": user_id, "messages": [{"type": "text", "text": text}]}
    with httpx.Client(timeout=10) as client:
        resp = client.post(PUSH_URL, headers={**_headers(), "Content-Type": "application/json"}, json=body)
        resp.raise_for_status()


def get_display_name(user_id: str) -> str | None:
    url = PROFILE_URL.format(user_id=user_id)
    try:
        with httpx.Client(timeout=10) as client:
            resp = client.get(url, headers=_headers())
            resp.raise_for_status()
            return resp.json().get("displayName")
    except Exception:
        return None


def push_flex(user_id: str, alt_text: str, contents: dict) -> None:
    body = {"to": user_id, "messages": [{"type": "flex", "altText": alt_text, "contents": contents}]}
    with httpx.Client(timeout=10) as client:
        resp = client.post(PUSH_URL, headers={**_headers(), "Content-Type": "application/json"}, json=body)
        resp.raise_for_status()
