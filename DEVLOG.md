# Dev Log — LINE Expense Bot

บันทึกกระบวนการทำงานร่วมกับ AI ตลอดเซสชันนี้ ตั้งแต่โจทย์ตั้งต้น ("3 ชั่วโมง, webhook ใส่อะไร") ไปจนถึง repo ที่ขึ้น GitHub — เก็บไว้เผื่อทำโปรเจกต์ถัดไปจะได้ไม่ต้องเจอปัญหาเดิมซ้ำ

---

## ไทม์ไลน์คร่าวๆ

1. **MVP ใน scope 3 ชม.** — LINE webhook → Typhoon OCR → Gemini structuring → Google Sheets/Drive → ตอบกลับข้อความ
2. **DBD vendor verification** — เช็คเลขผู้เสียภาษีกับฐานข้อมูลรัฐ
3. **Flex Message card** — ยกระดับจากข้อความธรรมดาเป็นการ์ดสไตล์ Paypers
4. **Bug fixes รอบแรก** — Gemini 503 ไม่มี retry, สถานะจ่ายเงินตั้งผิด
5. **หน้าแก้ไข (edit page) + PDF ใบแทนใบเสร็จ + dashboard** — ขยายเป็นเว็บแอปเต็มรูปแบบ
6. **Rich Menu** — ลองสามสไตล์ (emoji → CSS พาสเทล → มาสคอต AI)
7. **API docs (Scalar) + pytest suite**
8. **README + git init + push ขึ้น GitHub**

---

## เทคนิค/ปัญหาที่เจอ และวิธีแก้

### 1. `nohup` ตัด environment variable บน macOS
**ปัญหา:** รัน `nohup uvicorn ... &` แล้ว WeasyPrint (ต้องการ `DYLD_FALLBACK_LIBRARY_PATH`) หา library ไม่เจอ ทั้งที่ตั้ง env var ไว้ถูกต้อง
**สาเหตุ:** `nohup` บน macOS (น่าจะเกี่ยวกับ SIP) sanitize ตัวแปร `DYLD_*` ทิ้งเมื่อ exec process ใหม่
**วิธีแก้:** ใช้ `export VAR=... && command &` ธรรมดา (ไม่ผ่าน `nohup`) แล้ว `disown` แทน

### 2. WeasyPrint ต้องมี system libraries เพิ่ม (ไม่ใช่แค่ `pip install`)
**ปัญหา:** `pip install weasyprint` ผ่าน แต่ import แล้ว error `cannot load library 'libgobject-2.0-0'`
**วิธีแก้:** `brew install pango cairo gdk-pixbuf libffi` แล้วต้องตั้ง `DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib` ทุกครั้งที่รัน (จุดที่ 1 ทำให้พลาดได้ง่าย)

### 3. Pillow render ข้อความไทยผิด (สระ/วรรณยุกต์ลอย)
**ปัญหา:** ใช้ PIL วาดข้อความไทยตรงๆ → สระบนล่างกลายเป็นวงกลมจุดๆ ลอยผิดตำแหน่ง
**สาเหตุ:** Pillow ที่ติดตั้งมาไม่มี `raqm` (text shaping engine สำหรับภาษาที่มี combining marks) — เช็คด้วย `PIL.features.check('raqm')` ได้ผล `False`
**วิธีแก้:** ไม่สู้กับ PIL — ใช้ WeasyPrint (มี Pango ซึ่ง shape ข้อความไทยถูกต้องอยู่แล้ว, พิสูจน์แล้วจากใบเสร็จ PDF) render เป็น PDF แล้วแปลงเป็น PNG ด้วย **PyMuPDF (`fitz`)** แทน — ได้ภาพ rich menu ที่ข้อความไทยถูกต้อง 100%

### 4. Nano Banana (Gemini image generation) ใช้ฟรีไม่ได้
**ปัญหา:** อยากสร้างมาสคอตด้วย Gemini image model แต่โดน `429 RESOURCE_EXHAUSTED`
**การสืบ:** ลอง 3 ทางแยกกัน — เรียก SDK ตรง, ใช้ skill `banana-claude`, ใช้ `Nano-Banana-MCP` — **ทั้งหมดชี้ไปที่ Gemini API ตัวเดียวกัน** และทุกทางเจอ `limit: 0` เหมือนกันหมด (ไม่ใช่แค่ rate limit ที่รอได้ แต่ quota = 0 จริงๆ)
**บทเรียน:** free tier ของ Gemini image models ต้องเปิด billing เท่านั้น ไม่มี wrapper/MCP ไหนหลบได้ เพราะทุกตัวเรียก endpoint เดียวกัน — ก่อนลองเครื่องมือใหม่ควรเช็คก่อนว่ามัน "ห่อ" API ตัวเดิมหรือเปล่า
**ทางออกฟรี:** **Pollinations.ai** (`image.pollinations.ai/prompt/...`) — ไม่ต้อง API key, ไม่ต้องบัตร, ใช้โมเดล Flux คุณภาพดีพอใช้ได้จริง (แต่ concurrent request สูงจะโดน 429 ต้องยิงทีละรูป + retry)

### 5. DBD Open Data (ฐานข้อมูลนิติบุคคลไทย) มีข้อจำกัดที่ไม่เห็นจากหน้าเว็บ
**ปัญหา:** ตอนแรกคิดว่า resource_id เดียวคือฐานข้อมูลรวม แต่จริงๆ แต่ละ resource คือ **snapshot รายเดือน** (นิติบุคคลจดทะเบียนใหม่เดือนนั้นๆ) ย้อนหลังได้ถึงแค่ ม.ค. 2022 เท่านั้น
**วิธีเช็ค:** เรียก `resource_show` ดู metadata ของ resource แล้วเรียก `package_show` ดู resource พี่น้องทั้งหมดใน package เดียวกัน (เจอ 54 resources = 54 เดือน)
**วิธีแก้:** query ขนานทั้ง 54 resource ด้วย `ThreadPoolExecutor` (เร็วกว่า sequential มาก, ~1.5 วิ) และออกแบบผลลัพธ์ให้ "หาไม่เจอ" เป็นสัญญาณอ่อน (inconclusive) ไม่ใช่ "บิลปลอม" เพราะบริษัทเก่าก่อน 2022 ไม่มีทางเจอในฐานนี้
**อีกจุด:** ใช้ `filters={"field":"value"}` (exact match) แทน `q=` (full-text search) เพราะ full-text อาจได้หลายผลลัพธ์ผิดตัว

### 6. Rich Menu ต้อง pixel-perfect และมี action type หลายแบบ
- `message` action = ส่งข้อความนั้นจากฝั่งผู้ใช้เข้า webhook เหมือนพิมพ์เอง (ไม่ใช่แค่ trigger ในแอป)
- `uri` action = เปิดเบราว์เซอร์ตรงๆ **ไม่ผ่าน webhook เลย** (ดังนั้น log จะไม่มี event ให้เห็น)
- `postback` action = ส่ง data string เข้า webhook แบบไม่โชว์ข้อความในแชท
- ต้องคำนวณ `bounds` (x, y, width, height) ให้ตรงกับ grid ที่วาดในรูปเป๊ะ ไม่งั้นกดแล้วโดนช่องข้างๆ

### 7. LIFF ไม่จำเป็นเสมอไป
แทนที่จะสมัคร LIFF app จริง (ต้องมีขั้นตอนใน LINE Console เพิ่ม) ใช้ **หน้าเว็บธรรมดา + HMAC-signed token** (`expense_id` + เวลาหมดอายุ เซ็นด้วย LINE channel secret) แทน — เปิดผ่านปุ่ม `uri` ธรรมดาได้เหมือนกัน ปลอดภัยพอสำหรับ scope นี้ (ตรวจสอบ token ทุกครั้งที่เข้าถึงข้อมูล)

### 8. Google Sheets: ต้อง lookup ด้วย `expense_id` เสมอ ห้ามใช้ row index
แถวใน Sheet เลื่อนได้ทุกครั้งที่มีคนแทรก/ลบ — ฟังก์ชัน `update_row()` เลย search หา row number จาก `expense_id` ใหม่ทุกครั้งก่อนเขียนทับ (ไม่ cache row number ไว้)

### 9. Baht-text (แปลงตัวเลขเป็นคำอ่านภาษาไทย) มีกฎเฉพาะ
- หลักหน่วยเป็น 1 (และมีตัวเลขอื่นนำหน้า) → อ่านว่า "เอ็ด" ไม่ใช่ "หนึ่ง" (เช่น 21 = "ยี่สิบเอ็ด")
- หลักสิบเป็น 2 → อ่านว่า "ยี่" ไม่ใช่ "สอง" (ไม่ใช่ "สองสิบ")
- ตรวจทานผลลัพธ์กับภาพตัวอย่างจริง (331 → "สามร้อยสามสิบเอ็ดบาทถ้วน") ตรงเป๊ะ ยืนยันว่า algorithm ถูก

### 10. Bug ที่เจอจากการทดสอบจริง ไม่ใช่จากการอ่านโค้ด
- เริ่มแรกตั้ง `status = "PENDING"` / `"UNPAID"` ตายตัวให้ทุกบิล — พอทดสอบจริงถึงเห็นว่า **สลิปโอนเงินคือหลักฐานว่าจ่ายไปแล้ว** ควร default เป็น `"PAID"` ไม่ใช่ยังไม่จ่าย (เจอจากที่ผู้ใช้ถามตรงๆ ว่า "ทำไมยังไม่จ่ายทั้งที่โอนไปแล้ว")
- Gemini คืน `503 UNAVAILABLE` เป็นครั้งคราว (โมเดลโหลดสูง) — ตอนแรกไม่มี retry ทำให้ผู้ใช้ได้แค่ "กำลังอ่านบิล…" แล้วเงียบหายเลย แก้ด้วย retry 3 ครั้ง (backoff 1s/3s/6s) + ถ้าพังจริงๆ ต้องส่งข้อความแจ้ง error กลับไปเสมอ ห้ามปล่อยให้ผู้ใช้ค้าง

### 11. เวิร์กโฟลว์ debug ที่ได้ผล
เจอปัญหา "กดปุ่มแล้วไม่มีอะไรเกิดขึ้น" (silent failure) — วิธีหาสาเหตุคือ **เพิ่ม debug log ชั่วคราว** (`logger.info("DEBUG raw event: %s", event)`) ที่จุดรับ event ดิบ แล้วให้ผู้ใช้กดปุ่มซ้ำพร้อมเฝ้า log แบบ real-time (ใช้ `Monitor` tool tail log file) — เจอทันทีว่า payload จริงหน้าตาเป็นยังไง ก่อนจะสรุปว่า bug อยู่ตรงไหน (สุดท้ายพบว่าเป็น glitch ชั่วคราว ไม่ใช่ bug ในโค้ด — โค้ดทำงานถูกตั้งแต่แรก)

---

## เครื่องมือ/วิธีทำงานที่ใช้บ่อยในเซสชันนี้

- **ngrok** — ต้อง verify email ก่อนถึงจะเปิด tunnel ได้จริง (ครั้งแรกได้ error `ERR_NGROK_382` ทั้งที่ token ถูกต้อง)
- **`Monitor` tool** — เฝ้า log แบบ background แทนการ poll เอง เห็น event ทันทีที่เกิดขึ้นจริงในแอป LINE
- **`AskUserQuestion`** — ใช้เมื่อเจอ trade-off ที่ผู้ใช้ควรตัดสินใจเอง (เช่น ขอบเขต vendor verification, public/private repo) แทนที่จะเดาเอง
- **ตรวจสอบผลจริงเสมอ** — หลัง pipeline รันเสร็จ ดึงข้อมูลจาก Google Sheets API ตรงๆ มาเช็ค ไม่เชื่อแค่ log ว่า "push สำเร็จ"

---

## สิ่งที่ยังไม่ได้ทำ (นอกขอบเขตของเซสชันนี้)

ดูรายละเอียดเต็มใน [TODO_PLAN.md](TODO_PLAN.md) — ที่ยังไม่ทำ: duplicate detection, WHT calculation, approval flow ในแชท, PromptPay QR, e-Tax invoice validation, multi-tenant/org support
