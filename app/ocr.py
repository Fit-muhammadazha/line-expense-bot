import json
import logging

import requests

from app.config import settings

OCR_URL = "https://api.opentyphoon.ai/v1/ocr"

logger = logging.getLogger("line-expense-bot")


def ocr_image(img_bytes: bytes, filename: str = "receipt.jpg") -> str:
    files = {"file": (filename, img_bytes)}
    data = {
        "model": "typhoon-ocr",
        "task_type": "default",
        "max_tokens": "16384",
        "temperature": "0.1",
        "top_p": "0.6",
        "repetition_penalty": "1.2",
    }
    headers = {"Authorization": f"Bearer {settings.typhoon_api_key}"}

    resp = requests.post(OCR_URL, files=files, data=data, headers=headers, timeout=60)
    resp.raise_for_status()
    result = resp.json()

    texts = []
    for page in result.get("results", []):
        if not page.get("success"):
            logger.warning("Typhoon OCR page failed: %s", page.get("error"))
            continue
        content = page["message"]["choices"][0]["message"]["content"]
        try:
            parsed = json.loads(content)
            texts.append(parsed.get("natural_text", content))
        except json.JSONDecodeError:
            texts.append(content)

    return "\n".join(texts)
