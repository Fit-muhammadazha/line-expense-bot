---
name: google-workspace-sync
description: ใช้เมื่อต้องอัปโหลดไฟล์ใบเสร็จเข้า Google Drive เขียนข้อมูลลง Google Sheets แยกตามผู้ใช้ หรือจัดการ OAuth/Service Account สำหรับ Google API
---

# Google Drive + Sheets Sync

## เลือกวิธี auth ให้ถูก

| วิธี | เหมาะกับ | ข้อจำกัด |
|---|---|---|
| **Service Account + Shared Drive** ✅ แนะนำ | บริษัทที่มี Google Workspace | ต้องเพิ่ม SA เป็นสมาชิก Shared Drive |
| Service Account + My Drive | — | **SA ไม่มี storage quota ของตัวเอง อัปโหลดเข้า My Drive จะ fail** |
| Domain-wide delegation | ต้อง impersonate user จริง | ต้องให้ Workspace admin อนุมัติ |
| OAuth per-user (3-legged) | ผู้ใช้ทั่วไป/ฟรีแลนซ์ ที่อยากเก็บใน Drive ตัวเอง | ต้องเก็บ refresh token, ผู้ใช้ต้องกดยินยอม |

**สถาปัตยกรรมที่แนะนำ**: ระบบเก็บไฟล์จริงใน **Shared Drive** ของบริษัท (โฟลเดอร์ต่อ user ต่อเดือน) แล้ว share link กลับไป ไม่ต้อง OAuth รายคน

### Scopes ขั้นต่ำ
```
https://www.googleapis.com/auth/drive.file      # เห็นเฉพาะไฟล์ที่แอปสร้าง — ปลอดภัยสุด
https://www.googleapis.com/auth/spreadsheets
```
อย่าขอ `drive` เต็ม ถ้าไม่จำเป็น (จะโดน CASA security assessment ตอนขอ verify)

## โครงสร้างโฟลเดอร์ Drive
```
/Expenses (Shared Drive)
  /2026
    /07-July
      /U4af4980629...  ← LINE userId (map เป็นชื่อคนใน Sheet)
        EXP-2026-0042__2026-07-05__CentralGroup__1250.00.jpg
        PV-2026-0042.pdf
        WHT-50TAWI-2026-0042.pdf
```
ตั้งชื่อไฟล์ให้ค้นเจอจาก Drive search โดยไม่ต้องเปิด

## Upload (resumable, Python)
```python
from googleapiclient.http import MediaIoBaseUpload
media = MediaIoBaseUpload(io.BytesIO(img_bytes), mimetype="image/jpeg", resumable=True)
file = drive.files().create(
    body={"name": fname, "parents": [folder_id]},
    media_body=media,
    fields="id,webViewLink",
    supportsAllDrives=True,      # ⚠️ ขาดตัวนี้ = 404 บน Shared Drive
).execute()
```

หา/สร้างโฟลเดอร์แบบ idempotent:
```python
q = f"name='{name}' and '{parent}' in parents and mimeType='application/vnd.google-apps.folder' and trashed=false"
drive.files().list(q=q, supportsAllDrives=True, includeItemsFromAllDrives=True, corpora="drive", driveId=DRIVE_ID)
```

## Sheets schema
Sheet `Expenses` — หนึ่ง row ต่อบิล:

| A | B | C | D | E | F | G | H | I | J | K | L | M | N | O | P |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| expense_id | submitted_at | line_user_id | employee_name | doc_type | doc_date | doc_number | vendor_name | vendor_tax_id | category | amount_before_vat | vat | total | wht_amount | status | receipt_url |

Sheet เพิ่มเติม: `Vendors` (master cache), `Policies`, `AuditLog`, `WHT_Register`

### Append
```python
sheets.spreadsheets().values().append(
    spreadsheetId=SHEET_ID,
    range="Expenses!A:P",
    valueInputOption="USER_ENTERED",   # RAW ถ้าไม่อยากให้ Sheets ตีความวันที่
    insertDataOption="INSERT_ROWS",
    body={"values": [row]},
).execute()
```

### Update status (ตอน approve)
อย่าใช้ row index — มันเลื่อน หาแถวจาก `expense_id` ก่อนเสมอ หรือใช้ `batchUpdate` กับ `DeveloperMetadata`
ทางที่ทนทานกว่า: **เก็บ source of truth ใน Postgres แล้ว Sheets เป็นแค่ mirror ที่ sync ทุก N นาที**

### รูปในเซลล์
```
=IMAGE("https://drive.google.com/thumbnail?id=" & <FILE_ID>)
```
ต้องตั้ง permission ไฟล์เป็น anyone-with-link (ระวัง privacy) — หรือใช้ hyperlink แทน

## Quota (ค่าเริ่มต้น)
- Sheets API: **300 read + 300 write / นาที / project**, 60 / นาที / user
- Drive API: 12,000 / นาที / project
- **Batch เสมอ**: `values.batchUpdate` แทนการเรียก `append` ทีละแถวเมื่อมีหลายบิล
- 429 → exponential backoff + jitter
- Sheets เพดาน 10M cells / spreadsheet → แตกไฟล์รายปี

## ทางเลือกที่เร็วกว่า (No-code)
n8n / Make: `LINE Webhook → HTTP GET content → OpenAI Vision → Google Drive → Google Sheets`
เหมาะกับ MVP แต่จะเจอกำแพงเมื่อต้องทำ policy engine + duplicate detection ที่ซับซ้อน
