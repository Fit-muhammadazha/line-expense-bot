import logging
from datetime import datetime, timezone

from app.config import settings
from app.google_sync import COLUMNS, append_row, get_rows_by_user, upload_receipt
from app.labels import CATEGORY_TH, DOC_TYPE_TH, format_thai_date
from app.liff_auth import make_edit_token
from app.line_client import download_content, get_display_name, push, push_flex, reply
from app.llm import structure_receipt
from app.ocr import ocr_image
from app.vendor_verify import verify_vendor

logger = logging.getLogger("line-expense-bot")

HELP_TEXT = (
    "วิธีใช้งาน:\n"
    "1. ส่งรูปบิล/ใบเสร็จ/สลิปโอนเงินเข้ามาในแชทนี้ได้เลย\n"
    "2. ระบบจะอ่านข้อมูลอัตโนมัติ แล้วส่งการ์ดสรุปกลับมา\n"
    "3. กด \"แก้ไข\" บนการ์ดเพื่อแก้ไขข้อมูลหรือดูใบแทนใบเสร็จ\n"
    "4. กด \"บิลล่าสุดของฉัน\" ใน เมนูด้านล่างเพื่อดูประวัติ"
)
SEND_BILL_TEXT = "📸 ส่งรูปบิลเข้ามาได้เลยครับ ถ่ายให้เห็นยอดเงิน วันที่ และชื่อร้านชัดๆ"

TEXT_TRIGGERS = {
    "วิธีใช้งาน": HELP_TEXT,
    "ส่งบิล": SEND_BILL_TEXT,
}


def _field_row(label: str, value) -> dict:
    return {
        "type": "box",
        "layout": "baseline",
        "spacing": "sm",
        "contents": [
            {"type": "text", "text": label, "size": "sm", "color": "#999999", "flex": 2},
            {"type": "text", "text": str(value) if value not in (None, "") else "-", "size": "sm", "flex": 3, "wrap": True},
        ],
    }


def _build_flex_summary(expense_id: str, data: dict, drive_link: str, vendor: dict, requester_name: str) -> dict:
    warnings = []
    if data.get("confidence", 1.0) < 0.7:
        warnings.append("⚠️ ข้อมูลไม่ชัดเจน กรุณาตรวจสอบ")
    # DBD dataset only covers companies registered 2022+ — mismatch is worth a
    # flag, but "not found" is inconclusive (older vendors won't be in it) so stay silent.
    if vendor.get("vendor_verified") is False:
        warnings.append(f"⚠️ ชื่อร้านไม่ตรงกับข้อมูลจดทะเบียน DBD (เจอ: {vendor.get('dbd_registered_name')})")

    body_contents = []
    for w in warnings:
        body_contents.append({"type": "text", "text": w, "size": "xs", "color": "#D32F2F", "wrap": True})

    total = data.get("total_amount")
    body_contents.append({
        "type": "text",
        "text": f"{total} THB" if total is not None else "-",
        "weight": "bold",
        "size": "xxl",
    })
    body_contents.append({"type": "separator", "margin": "md"})
    body_contents.extend([
        _field_row("ประเภทเอกสาร", DOC_TYPE_TH.get(data.get("doc_type"), data.get("doc_type"))),
        _field_row("ประเภทค่าใช้จ่าย", data.get("expense_type_broad")),
        _field_row("วันที่", format_thai_date(data.get("doc_date"))),
        _field_row("หมวดหมู่", CATEGORY_TH.get(data.get("expense_category"), data.get("expense_category"))),
        _field_row("หมวดหมู่ย่อย", data.get("sub_category")),
        _field_row("ธุรกิจ", "-"),
        _field_row("ผู้ขออนุญาตเบิก...", requester_name),
    ])

    if data.get("item_description"):
        body_contents.append({"type": "separator", "margin": "md"})
        body_contents.append({"type": "text", "text": "รายละเอียด", "size": "sm", "color": "#999999", "margin": "md"})
        body_contents.append({"type": "text", "text": data["item_description"], "size": "sm", "wrap": True})

    body_contents.append({"type": "separator", "margin": "md"})
    body_contents.extend([
        _field_row("ผู้ขาย/ร้านค้า", data.get("vendor_name")),
        _field_row("ที่อยู่ผู้ขาย", data.get("vendor_address")),
        _field_row("เลขผู้เสียภาษี", data.get("vendor_tax_id")),
    ])

    return {
        "type": "bubble",
        "header": {
            "type": "box",
            "layout": "vertical",
            "contents": [
                {"type": "text", "text": "✅ บันทึกค่าใช้จ่ายสำเร็จ", "weight": "bold", "color": "#06C755", "size": "md"}
            ],
        },
        "body": {"type": "box", "layout": "vertical", "spacing": "md", "contents": body_contents},
        "footer": {
            "type": "box",
            "layout": "horizontal",
            "spacing": "sm",
            "contents": [
                {
                    "type": "button",
                    "style": "link",
                    "height": "sm",
                    "action": {"type": "uri", "label": "ดูใบเสร็จ", "uri": drive_link},
                },
                {
                    "type": "button",
                    "style": "link",
                    "height": "sm",
                    "action": {
                        "type": "uri",
                        "label": "แก้ไข",
                        "uri": f"{settings.public_base_url}/edit?expense_id={expense_id}&token={make_edit_token(expense_id)}",
                    },
                },
            ],
        },
    }


def _process_image_message(event: dict) -> None:
    message_id = event["message"]["id"]
    user_id = event["source"].get("userId", "unknown")
    reply_token = event.get("replyToken")

    if reply_token:
        try:
            reply(reply_token, "📥 กำลังอ่านบิล…")
        except Exception:
            logger.exception("reply failed")

    try:
        requester_name = get_display_name(user_id) or user_id

        img_bytes = download_content(message_id)

        filename = f"{user_id}_{message_id}.jpg"
        drive_link = upload_receipt(img_bytes, filename)

        ocr_text = ocr_image(img_bytes, filename)
        data = structure_receipt(ocr_text)
        vendor = verify_vendor(data.get("vendor_tax_id"), data.get("vendor_name"))

        expense_id = f"EXP-{message_id}"
        row_dict = {
            "expense_id": expense_id,
            "submitted_at": datetime.now(timezone.utc).isoformat(),
            "line_user_id": user_id,
            "employee_name": requester_name,
            "doc_type": data.get("doc_type"),
            "doc_date": data.get("doc_date"),
            "doc_number": data.get("doc_number"),
            "vendor_name": data.get("vendor_name"),
            "vendor_tax_id": data.get("vendor_tax_id"),
            "category": data.get("expense_category"),
            "amount_before_vat": data.get("amount_before_vat"),
            "vat": data.get("vat_amount"),
            "total": data.get("total_amount"),
            "wht_amount": None,  # คำนวณเฟสถัดไป
            # ทุก doc_type ที่รองรับตอนนี้ (สลิป/ใบเสร็จ/บิลเงินสด/ใบกำกับภาษี) คือหลักฐาน
            # ว่าจ่ายเงินไปแล้ว — ยังไม่มี doc_type แบบ "บิลค้างจ่าย" ในระบบตอนนี้
            "status": "PAID",
            "receipt_url": drive_link,
            "dbd_status": vendor.get("dbd_status"),
            "vendor_match_score": vendor.get("vendor_match_score"),
            "sub_category": data.get("sub_category"),
            "vendor_address": data.get("vendor_address"),
            "item_description": data.get("item_description"),
            "expense_type_broad": data.get("expense_type_broad"),
            "attachments": "",
        }
        row = [row_dict.get(col) for col in COLUMNS]
        append_row(row)

        flex = _build_flex_summary(expense_id, data, drive_link, vendor, requester_name)
        alt_text = f"บันทึกบิล {data.get('vendor_name') or ''} {data.get('total_amount') or ''} บาท"
        push_flex(user_id, alt_text, flex)
    except Exception:
        logger.exception("failed to process receipt message_id=%s", message_id)
        try:
            push(user_id, "❌ อ่านบิลไม่สำเร็จ (ระบบขัดข้องชั่วคราว) กรุณาลองส่งรูปใหม่อีกครั้ง")
        except Exception:
            logger.exception("failed to push error notice")


def _build_recent_bills_carousel(rows: list) -> dict:
    bubbles = []
    for row in rows:
        expense_id = row.get("expense_id")
        bubbles.append({
            "type": "bubble",
            "size": "micro",
            "body": {
                "type": "box",
                "layout": "vertical",
                "spacing": "sm",
                "contents": [
                    {"type": "text", "text": row.get("vendor_name") or "-", "weight": "bold", "size": "sm", "wrap": True},
                    {"type": "text", "text": f"{row.get('total') or '-'} THB", "size": "lg", "weight": "bold"},
                    {"type": "text", "text": format_thai_date(row.get("doc_date")) or "-", "size": "xs", "color": "#999999"},
                    {"type": "text", "text": "✅ จ่ายแล้ว" if row.get("status") == "PAID" else "⏳ ยังไม่จ่าย", "size": "xs", "color": "#06C755" if row.get("status") == "PAID" else "#D32F2F"},
                ],
            },
            "footer": {
                "type": "box",
                "layout": "vertical",
                "contents": [{
                    "type": "button",
                    "style": "link",
                    "height": "sm",
                    "action": {
                        "type": "uri",
                        "label": "แก้ไข",
                        "uri": f"{settings.public_base_url}/edit?expense_id={expense_id}&token={make_edit_token(expense_id)}",
                    },
                }],
            },
        })
    return {"type": "carousel", "contents": bubbles}


def _process_recent_bills(event: dict) -> None:
    user_id = event["source"].get("userId", "unknown")
    rows = get_rows_by_user(user_id, limit=5)

    if not rows:
        push(user_id, "ยังไม่มีบิลที่บันทึกไว้ครับ ลองส่งรูปบิลเข้ามาได้เลย 📸")
        return

    carousel = _build_recent_bills_carousel(rows)
    push_flex(user_id, "บิลล่าสุดของคุณ", carousel)


def _process_postback(event: dict) -> None:
    data = event.get("postback", {}).get("data", "")
    if data == "action=recent_bills":
        _process_recent_bills(event)


def _process_text_message(event: dict) -> None:
    text = event["message"].get("text", "").strip()
    reply_token = event.get("replyToken")
    canned = TEXT_TRIGGERS.get(text)
    if canned and reply_token:
        reply(reply_token, canned)


def handle_events(events: list) -> None:
    for event in events:
        try:
            if event.get("type") == "message" and event["message"].get("type") == "image":
                _process_image_message(event)
            elif event.get("type") == "message" and event["message"].get("type") == "text":
                _process_text_message(event)
            elif event.get("type") == "postback":
                _process_postback(event)
        except Exception:
            logger.exception("failed to process event: %s", event)
