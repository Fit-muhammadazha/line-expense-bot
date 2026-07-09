---
name: tax-compliance
description: ใช้เมื่อต้องตรวจสอบความถูกต้องของเลขประจำตัวผู้เสียภาษี 13 หลัก ยืนยันสถานะจด VAT กับกรมสรรพากร ตรวจสอบสถานะนิติบุคคลกับกรมพัฒนาธุรกิจการค้า หรือคำนวณ/ตัดสินภาระภาษีหัก ณ ที่จ่าย และภาษีซื้อต้องห้าม
---

# Tax Compliance (Thailand)

## 1. Checksum เลขผู้เสียภาษี 13 หลัก
```python
def valid_tax_id(tid: str) -> bool:
    tid = "".join(c for c in tid if c.isdigit())
    if len(tid) != 13:
        return False
    s = sum(int(tid[i]) * (13 - i) for i in range(12))
    return (11 - s % 11) % 10 == int(tid[12])
```
รันขั้นนี้ **ก่อน** ยิง API เสมอ ประหยัด quota และกันเลขมั่ว

## 2. Vendor verification — เลือกทางใดทางหนึ่ง

| ทาง | ใช้เมื่อ | ข้อควรระวัง |
|---|---|---|
| **RD Open API** (`openapi.rd.go.th`) | ต้องรู้ว่า vendor จด VAT จริงไหม | ต้องลงทะเบียนขอ API Key ฟรี, rate limit ต่ำ |
| **RD VAT SOAP** (`rdws.rd.go.th/serviceRD3/vatserviceRD3.asmx`) | ตรวจ VAT ด้วย username/password ที่สมัครกับ RD | เป็น SOAP/XML ต้องแปลง |
| **DBD Open Data / DataWarehouse+** | ตรวจสถานะนิติบุคคล (ดำเนินกิจการ/ร้าง) | API ตรงต้องทำเรื่องขอ ใช้เวลานาน |
| **Creden Data API** | ต้องการ JSON พร้อมใช้, ทำ MVP เร็ว | เสียเงินราย transaction |
| **BOL / Corpus** | ระดับองค์กร ต้องการข้อมูลงบการเงินด้วย | แพ็กเกจแพง |

**อย่า** ใช้ web scraping กับเว็บ RD/DBD ใน production — มี CAPTCHA + Cloudflare และเสี่ยงโดนบล็อก IP

### Caching policy
- Cache ผลลัพธ์ vendor ด้วย key = `tax_id` TTL 30 วัน
- Vendor ที่ถูกใช้ซ้ำเกิน 3 ครั้ง → pin ไว้ใน master table ถาวร
- ตรวจซ้ำเฉพาะเมื่อ status เคยเป็น `SUSPENDED`

## 3. Name matching (กันบิลปลอม)
เทียบชื่อจาก OCR กับชื่อจาก API ด้วย fuzzy ratio หลัง normalize:
- ตัด "บริษัท", "จำกัด", "(มหาชน)", "หจก.", "Co., Ltd.", ช่องว่างซ้ำ
- ratio ≥ 85 → PASS
- 70–84 → WARN (แสดงให้ผู้อนุมัติเห็น)
- < 70 → FAIL, flag `POSSIBLE_FRAUD`

## 4. ภาษีซื้อต้องห้าม (input VAT ห้ามเคลม)
ตั้ง flag เมื่อเข้าข่ายข้อใดข้อหนึ่ง:
- ค่ารับรอง / entertainment
- รถยนต์นั่งไม่เกิน 10 ที่นั่ง (ซื้อ เช่า ค่าน้ำมัน)
- ใบกำกับภาษีอย่างย่อ
- ใบกำกับภาษีที่ข้อความไม่ครบตามมาตรา 86/4
- ยื่นเกิน 6 เดือนนับจากเดือนที่ระบุในใบกำกับ

## 5. WHT — สิ่งที่ต้องผลิตต่อ
เมื่อ `wht_required == true`:
1. คำนวณ `wht_amount = amount_before_vat * wht_rate / 100`
2. `net_payable = total_amount - wht_amount`
3. Generate ใบ 50 ทวิ (ดู `document-generation` skill)
4. บันทึกลง WHT register สำหรับยื่น ภ.ง.ด.3 (บุคคลธรรมดา) / ภ.ง.ด.53 (นิติบุคคล) ภายในวันที่ 7 ของเดือนถัดไป

## Disclaimer
Skill นี้ช่วยจัดเตรียมข้อมูล ไม่ใช่คำแนะนำทางภาษี ให้ผู้ทำบัญชีตรวจก่อนยื่นเสมอ
