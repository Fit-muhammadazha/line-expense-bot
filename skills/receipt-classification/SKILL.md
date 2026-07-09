---
name: receipt-classification
description: ใช้เมื่อมีรูปภาพ/PDF ใบเสร็จ ใบกำกับภาษี สลิปโอนเงิน ส่งเข้ามาในระบบ แล้วต้องแยกประเภทเอกสาร ดึงข้อมูล (OCR/VLM extraction) และจัดหมวดค่าใช้จ่ายตามผังบัญชีไทย ห้ามใช้กับเอกสารสัญญา ใบเสนอราคา หรือ PO
---

# Receipt Classification (TH)

## Output contract
ตอบกลับเป็น JSON เท่านั้น ไม่มี markdown fence:

```json
{
  "doc_type": "FULL_TAX_INVOICE | ABBREVIATED_TAX_INVOICE | RECEIPT | CASH_BILL | BANK_SLIP | UNKNOWN",
  "vendor_name": "string|null",
  "vendor_tax_id": "13 digits|null",
  "buyer_tax_id": "13 digits|null",
  "doc_number": "string|null",
  "doc_date": "YYYY-MM-DD|null",
  "amount_before_vat": 0.0,
  "vat_amount": 0.0,
  "total_amount": 0.0,
  "currency": "THB",
  "expense_category": "TRAVEL | ENTERTAIN | OFFICE_SUPPLY | SHIPPING | MARKETING | UTILITY | SOFTWARE | FUEL | ACCOMMODATION | MEAL | OTHER",
  "wht_required": true,
  "wht_type": "1|2|3|5|null",
  "wht_rate": 3.0,
  "input_vat_claimable": true,
  "non_claimable_reason": "string|null",
  "confidence": 0.0,
  "missing_fields": ["..."],
  "raw_text": "string"
}
```

## Decision rules

### doc_type
| เงื่อนไขที่พบบนเอกสาร | ผลลัพธ์ |
|---|---|
| คำว่า "ใบกำกับภาษี" + เลขผู้เสียภาษีผู้ขาย + ชื่อ/ที่อยู่ผู้ซื้อ + แยกยอด VAT | `FULL_TAX_INVOICE` |
| คำว่า "ใบกำกับภาษีอย่างย่อ" หรือบิลค้าปลีก (7-11, Lotus's) ที่ไม่มีชื่อผู้ซื้อ | `ABBREVIATED_TAX_INVOICE` |
| "ใบเสร็จรับเงิน" ไม่มี VAT แยก | `RECEIPT` |
| เขียนมือ / บิลเงินสด | `CASH_BILL` |
| หน้าจอแอปธนาคาร มี ref no. / QR verify | `BANK_SLIP` |

### input_vat_claimable
- `true` เฉพาะเมื่อ `doc_type == FULL_TAX_INVOICE` **และ** `buyer_tax_id` ตรงกับบริษัท **และ** `vat_amount > 0`
- `false` + ระบุ `non_claimable_reason` เมื่อ:
  - `ABBREVIATED_TAX_INVOICE` → "ใบกำกับอย่างย่อเคลมภาษีซื้อไม่ได้"
  - `expense_category == ENTERTAIN` → "ภาษีซื้อต้องห้าม (ค่ารับรอง)"
  - เอกสารเกิน 6 เดือนนับจากเดือนภาษี → "พ้นกำหนดเครดิตภาษีซื้อ"

### wht_required (หัก ณ ที่จ่าย)
Trigger เมื่อเป็น **ค่าบริการ** ไม่ใช่ค่าซื้อสินค้า และยอดก่อน VAT ≥ 1,000 บาท

| ลักษณะ | ประเภทเงินได้ | อัตรา |
|---|---|---|
| ค่าโฆษณา | 40(8) | 2% |
| ค่าจ้างทำของ / รับเหมา | 40(8) | 3% |
| ค่าบริการ / วิชาชีพอิสระ | 40(2), 40(6) | 3% |
| ค่าเช่าทรัพย์สิน | 40(5) | 5% |
| ค่าขนส่ง | 40(8) | 1% |

ถ้า `wht_required == true` → downstream ต้องออก **หนังสือรับรองหัก ณ ที่จ่าย (50 ทวิ)**

### ห้ามเดา
ถ้าอ่านค่าไหนไม่ออกให้ใส่ `null` และเพิ่มชื่อ field ลง `missing_fields` **ห้าม hallucinate เลขภาษี 13 หลัก**

## Validation ก่อนส่งต่อ
1. `amount_before_vat + vat_amount == total_amount` (±0.05)
2. `vat_amount / amount_before_vat ≈ 0.07` ถ้าไม่ใช่ → ตั้ง `confidence < 0.6`
3. `vendor_tax_id` ต้องผ่าน checksum 13 หลัก (ดู `tax-compliance` skill)
4. `confidence < 0.7` หรือมี `missing_fields` → ส่งเข้า `human-in-the-loop` flow
