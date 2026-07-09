---
name: fraud-detection
description: ใช้ทุกครั้งก่อนอนุมัติรายการเบิกจ่าย เพื่อตรวจจับบิลซ้ำ รูปที่ถูกตัดต่อ บิลย้อนหลังผิดปกติ และรายการที่ผิดนโยบายบริษัท ห้ามใช้แทนการตรวจสอบโดยมนุษย์ในรายการมูลค่าสูง
---

# Fraud & Policy Detection

รันเป็น pipeline ตามลำดับ หยุดทันทีที่เจอ `BLOCK`

## Layer 1 — Duplicate detection
1. **Exact**: hash ของ `(vendor_tax_id, doc_number, doc_date, total_amount)` → ถ้าซ้ำ = `BLOCK`
2. **Perceptual image hash** (pHash/dHash, Hamming distance ≤ 5) → รูปเดียวกันถูกส่งซ้ำ = `BLOCK`
3. **Fuzzy**: vendor เดียวกัน + ยอดเท่ากัน + วันที่ห่างกัน ≤ 2 วัน = `WARN`

เก็บ hash ทั้งหมดใน table `receipt_fingerprints` แยกตาม org ไม่ใช่ตาม user (กันสองคนส่งบิลใบเดียวกัน)

## Layer 2 — Image forensics
- **EXIF**: เทียบ `DateTimeOriginal` กับ `doc_date` และวันที่ส่ง
  - รูปถ่ายก่อน `doc_date` = `BLOCK` (ไม่มีทางเป็นไปได้)
  - รูปถ่ายเก่ากว่าวันส่ง > 90 วัน = `WARN`
  - ไม่มี EXIF เลย (screenshot / รูปที่ส่งผ่าน LINE ถูก strip) = `INFO` ไม่ใช่สัญญาณทุจริต
- **Software tag**: `Software` field มี Photoshop/GIMP/Snapseed = `WARN`
- **ELA (Error Level Analysis)**: บริเวณตัวเลขยอดเงินมี compression artifact ต่างจากพื้นหลังชัดเจน = `WARN`
- **Screenshot of screenshot**: ตรวจ moiré/pixel grid = `WARN`

> Note: EXIF ถูกลบเกือบเสมอเมื่อส่งผ่าน LINE ให้ใช้เป็น weak signal เท่านั้น อย่าตั้งเป็น hard block

## Layer 3 — Policy engine
กฎเก็บเป็น YAML ต่อ org ไม่ hardcode:

```yaml
policies:
  - id: meal_cap
    when: expense_category == "MEAL"
    assert: total_amount <= 500
    severity: WARN
    message: "ค่าอาหารเกิน 500 บาท/มื้อ"

  - id: fuel_hours
    when: expense_category == "FUEL"
    assert: doc_time.hour < 22
    severity: WARN

  - id: no_receipt_over_1000
    when: total_amount > 1000
    assert: doc_type in ["FULL_TAX_INVOICE", "ABBREVIATED_TAX_INVOICE", "RECEIPT"]
    severity: BLOCK
    message: "ยอดเกิน 1,000 บาทต้องมีใบเสร็จ ไม่รับบิลเงินสด"

  - id: stale_claim
    assert: days_since(doc_date) <= 60
    severity: WARN
    message: "บิลเก่าเกิน 60 วัน"

  - id: weekend_entertain
    when: expense_category == "ENTERTAIN" and is_weekend(doc_date)
    severity: WARN
```

## Layer 4 — Behavioral anomaly (เฟสหลัง)
- ยอดเบิกของ user เดือนนี้ > mean + 3σ ของ 6 เดือนย้อนหลัง → `WARN`
- Round-number bias: บิลลงท้าย 00 เกิน 70% ของรายการ → `WARN`
- Vendor ใหม่ที่ไม่มีใครในบริษัทเคยใช้ + ยอดสูง → `WARN`
- Benford's Law บนหลักแรกของยอดเงิน (ต้องมี ≥ 300 รายการถึงมีความหมาย)

## Output
```json
{
  "verdict": "PASS | WARN | BLOCK",
  "flags": [{"layer": "policy", "id": "meal_cap", "severity": "WARN", "message": "..."}],
  "risk_score": 0.0
}
```

`BLOCK` → ไม่ส่งเข้า approval flow ตอบผู้ใช้ทันทีพร้อมเหตุผล
`WARN` → ส่งเข้า approval แต่ติดธงแดงใน Flex Message ให้ผู้อนุมัติเห็น
