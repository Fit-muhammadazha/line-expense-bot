---
name: line-integration
description: ใช้เมื่อต้องรับ webhook จาก LINE ดึงไฟล์รูป/เสียงที่ผู้ใช้ส่ง ตอบกลับด้วย Flex Message ทำปุ่ม Approve/Reject หรือส่ง push notification สรุปยอด
---

# LINE Messaging API Integration

## Setup
1. LINE Developers Console → สร้าง Provider → สร้าง **Messaging API channel**
2. เก็บ `CHANNEL_SECRET` + `CHANNEL_ACCESS_TOKEN` (long-lived หรือ stateless v2.1)
3. ปิด Auto-reply / Greeting message ใน LINE Official Account Manager
4. เปิด **Use webhook** + **Webhook redelivery**

## Webhook — non-negotiables
<cite index="3-1">ต้องตรวจสอบ signature ก่อนประมวลผล webhook event object ทุกครั้ง</cite> เพราะเซิร์ฟเวอร์อาจได้รับ POST จากแหล่งอื่นที่เป็นอันตราย

```python
import base64, hashlib, hmac
def verify(body: bytes, x_line_signature: str, secret: str) -> bool:
    mac = hmac.new(secret.encode(), body, hashlib.sha256).digest()
    return hmac.compare_digest(base64.b64encode(mac).decode(), x_line_signature)
```

**ตอบ 200 ภายใน ~1 วินาที แล้วค่อยประมวลผล async** (push job เข้า queue) <cite index="3-1">LINE Platform อาจระงับการส่ง webhook ถ้าเซิร์ฟเวอร์รับไม่ได้เป็นเวลานาน</cite>

Idempotency: <cite index="3-1">ใช้ `webhookEventId` เพื่อตรวจจับ event ซ้ำ และเช็ค `deliveryContext.isRedelivery`</cite>

## ดึงไฟล์ที่ผู้ใช้ส่ง
<cite index="3-1">ดึงรูป วิดีโอ เสียง และไฟล์ ด้วย message ID จาก webhook</cite>:

```
GET https://api-data.line.me/v2/bot/message/{messageId}/content
Authorization: Bearer {CHANNEL_ACCESS_TOKEN}
```

- <cite index="3-1">Content ที่ผู้ใช้ส่งจะถูกลบอัตโนมัติหลังผ่านไประยะเวลาหนึ่ง</cite> → **ต้องดึงและเก็บลง object storage ทันที** อย่ารอ
- Endpoint คนละโดเมนกับ API ปกติ: `api-data.line.me` ไม่ใช่ `api.line.me`
- <cite index="5-1">ถ้า `contentProvider.type` เป็น `external` จะดึง binary ผ่าน endpoint นี้ไม่ได้</cite>
- ส่งหลายรูปพร้อมกัน → <cite index="5-1">จะมี `imageSet.id` และ `imageSet.index` มาด้วย ใช้จับกลุ่มบิลที่ส่งเป็นชุด</cite> **ลำดับ webhook ที่ได้รับไม่รับประกันว่าเรียงตาม index**

## Voice → Expense memo
- `message.type == "audio"` → GET content เดียวกัน ได้ไฟล์ m4a
- ส่งเข้า ASR (Whisper / Typhoon-ASR สำหรับภาษาไทย)
- จับคู่กับรูปที่ผู้ใช้ส่งภายในหน้าต่าง ±60 วินาที → ใส่เป็น `memo`

## Reply vs Push
| | ใช้เมื่อ | ต้นทุน |
|---|---|---|
| Reply (`replyToken`) | ตอบทันทีหลังผู้ใช้ส่ง (token ใช้ได้ครั้งเดียว, หมดอายุเร็ว) | ฟรี |
| Push | แจ้งผลหลังประมวลผลเสร็จ, สรุปยอดรายสัปดาห์ | นับโควตาตามแพ็กเกจ |

**Pattern**: reply ทันทีว่า "กำลังอ่านบิล…" แล้ว push ผลลัพธ์ตามมา (หรือใช้ Loading Animation API)

## Approval flow
Flex Message bubble + `postback` action:

```json
{
  "type": "postback",
  "label": "✅ อนุมัติ",
  "data": "action=approve&expense_id=EXP-2026-0042",
  "displayText": "อนุมัติ EXP-2026-0042"
}
```

- Postback event มาถึงพร้อม `source.userId` → **ตรวจสิทธิ์ผู้อนุมัติจาก userId ทุกครั้ง** อย่าเชื่อ payload
- ใส่ nonce ใน `data` และ mark ว่า consumed แล้ว กันกดซ้ำ
- ใน group chat: `source.type == "group"` → ต้องเรียก Get profile ต่างหาก ไม่มี displayName มาใน event

## Missing-info prompt
เมื่อ `confidence < 0.7` → reply Quick Reply ให้เลือกหมวดค่าใช้จ่าย แทนการให้พิมพ์เอง (ลด friction บนมือถือ)

## Rate limits & ข้อควรระวัง
- Push message ฟรี tier ในไทยจำกัดต่อเดือน — เตือนสรุปควร batch เป็นข้อความเดียว
- LINE strip EXIF ของรูป → ดู `fraud-detection` Layer 2
- Webhook URL ต้องเป็น HTTPS ที่มี valid cert
