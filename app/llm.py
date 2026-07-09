import json
import logging
import time

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.config import settings

logger = logging.getLogger("line-expense-bot")

_client = genai.Client(api_key=settings.gemini_api_key)

PROMPT_TEMPLATE = """คุณคือระบบดึงข้อมูลใบเสร็จ/ใบกำกับภาษีไทย จากข้อความ OCR ด้านล่าง
ให้ตอบกลับเป็น JSON เท่านั้น (ไม่มี markdown fence) ตาม schema นี้:

{{
  "doc_type": "FULL_TAX_INVOICE | ABBREVIATED_TAX_INVOICE | RECEIPT | CASH_BILL | BANK_SLIP | UNKNOWN",
  "vendor_name": "string|null",
  "vendor_address": "string|null",
  "vendor_tax_id": "13 digits|null",
  "buyer_tax_id": "13 digits|null",
  "doc_number": "string|null",
  "doc_date": "YYYY-MM-DD|null",
  "amount_before_vat": 0.0,
  "vat_amount": 0.0,
  "total_amount": 0.0,
  "currency": "THB",
  "expense_category": "TRAVEL | ENTERTAIN | OFFICE_SUPPLY | SHIPPING | MARKETING | UTILITY | SOFTWARE | FUEL | ACCOMMODATION | MEAL | OTHER",
  "expense_type_broad": "สินค้า | บริการ",
  "sub_category": "string|null (หมวดหมู่ย่อยแบบเจาะจง เช่น ค่าอาหารประชุม, ค่าน้ำมันรถ)",
  "item_description": "string|null (สรุปสิ่งที่ซื้อสั้นๆ 1 บรรทัด จากรายการในบิล)",
  "wht_required": true,
  "wht_type": "1|2|3|5|null",
  "wht_rate": 0.0,
  "input_vat_claimable": true,
  "non_claimable_reason": "string|null",
  "confidence": 0.0,
  "missing_fields": ["..."],
  "raw_text": "string"
}}

ห้ามเดาเลขผู้เสียภาษี 13 หลัก ถ้าอ่านไม่ออกให้ใส่ null และเพิ่มชื่อ field ลง missing_fields

ข้อความ OCR:
---
{ocr_text}
---
"""


def _strip_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text
        if text.endswith("```"):
            text = text.rsplit("```", 1)[0]
    return text.strip()


MAX_RETRIES = 3
RETRY_BACKOFF_SECONDS = [1, 3, 6]


def _generate_with_retry(prompt: str):
    last_error = None
    for attempt in range(MAX_RETRIES):
        try:
            return _client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.1,
                ),
            )
        except genai_errors.ServerError as e:
            last_error = e
            logger.warning("Gemini ServerError (attempt %d/%d): %s", attempt + 1, MAX_RETRIES, e)
            if attempt < MAX_RETRIES - 1:
                time.sleep(RETRY_BACKOFF_SECONDS[attempt])
    raise last_error


def structure_receipt(ocr_text: str) -> dict:
    prompt = PROMPT_TEMPLATE.format(ocr_text=ocr_text)
    response = _generate_with_retry(prompt)

    raw = _strip_fence(response.text)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        logger.error("Gemini returned non-JSON: %s", raw)
        return {
            "doc_type": "UNKNOWN",
            "confidence": 0.0,
            "missing_fields": ["parse_error"],
            "raw_text": ocr_text,
        }
