---
name: document-generation
description: ใช้เมื่อต้องออกเอกสารบัญชีไทยเป็น PDF ได้แก่ ใบสำคัญจ่าย (PV) ใบเบิกค่าใช้จ่าย และหนังสือรับรองหัก ณ ที่จ่าย (50 ทวิ) รวมถึงการสร้าง PromptPay QR สำหรับจ่ายคืนพนักงาน
---

# Accounting Document Generation

## เอกสารที่ต้องออก

### 1. ใบสำคัญจ่าย (Payment Voucher — PV)
Fields: `pv_no`, `pv_date`, `payee`, `payee_tax_id`, บรรทัดรายการ (คำอธิบาย, จำนวนเงิน, รหัสบัญชี), `total`, `wht_deduction`, `net_paid`, ช่องลงนาม 3 ช่อง (ผู้จัดทำ / ผู้อนุมัติ / ผู้รับเงิน)

Running number: `PV-{YYYY}{MM}-{seq:04d}` — **allocate จาก DB sequence ไม่ใช่จาก count()** ห้ามมีเลขซ้ำหรือข้าม

### 2. ใบเบิกค่าใช้จ่าย (Expense Claim)
รวมหลายบิลของ user ในรอบเดียว + แนบภาพใบเสร็จเป็นหน้าถัดไป (merge PDF)

### 3. หนังสือรับรองหัก ณ ที่จ่าย (50 ทวิ)
ต้องมี: เลขผู้เสียภาษีผู้จ่าย/ผู้ถูกหัก, ลำดับที่ในแบบยื่น, ประเภทเงินได้ตามมาตรา 40, จำนวนเงินที่จ่าย, ภาษีที่หัก, วันเดือนปีที่จ่าย, ช่องเลือก "ออกให้ตลอดไป / หักที่จ่าย"
- ออก **4 ฉบับ** (ผู้ถูกหัก 2, ผู้จ่าย 2) — ระบุ "ฉบับที่ 1 (สำหรับผู้ถูกหักภาษี ณ ที่จ่ายใช้แนบพร้อมแบบแสดงรายการภาษี)" ฯลฯ
- ยื่น ภ.ง.ด.3 / ภ.ง.ด.53 ภายในวันที่ 7 ของเดือนถัดไป

## Rendering
**อย่าใช้ ReportLab สร้าง layout มือ** — ช้าและแก้ยาก ใช้:

```
Jinja2 (HTML template) → WeasyPrint → PDF
```

Font ภาษาไทย: `Sarabun` (ราชการไทยใช้) หรือ `Noto Sans Thai` — embed ในไฟล์
```css
@font-face { font-family: 'Sarabun'; src: url('Sarabun-Regular.ttf'); }
body { font-family: 'Sarabun'; }
```
⚠️ WeasyPrint ตัดคำไทยไม่เป็น (ไม่มี word boundary) → ใส่ `word-break: break-word` และทดสอบ column width จริง

จำนวนเงินเป็นตัวหนังสือไทย: ใช้ไลบรารี `bahttext`

## PromptPay QR (จ่ายคืนพนักงาน)
สร้าง EMVCo payload แบบ dynamic (ระบุจำนวนเงิน) ด้วย `promptpay-qr` (JS) หรือ `promptpay-qr-py`

```python
payload = generate_payload(mobile_or_natid, amount=net_paid)
```
- CRC16-CCITT ต่อท้าย 4 หลัก
- ใส่ QR เป็น image ใน Flex Message hero → ผู้อนุมัติกด Approve แล้วสแกนจ่ายในแอปเดียวกัน
- **เก็บเลขบัญชี/พร้อมเพย์ของพนักงานเป็น encrypted at rest** ถือเป็นข้อมูลส่วนบุคคลตาม PDPA

## Numbering & audit
ทุกเอกสารต้อง immutable หลัง approve — แก้ไข = ออกใบใหม่ + อ้างอิงใบเดิม (`voids: PV-202607-0041`)
เก็บ SHA-256 ของ PDF ลง `AuditLog` เพื่อพิสูจน์ว่าไม่ถูกแก้ภายหลัง
