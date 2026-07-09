# TODO Plan — LINE Expense Bot

> Positioning: ไม่ใช่แค่ **Document Automation** (แบบ Paypers) แต่เป็น **Smart AI Controller** — กันบิลมั่ว, อนุมัติ+จ่ายจบในแชท, เตือนงบ real-time

---

## Architecture (target)

```
LINE app
   │ webhook (HTTPS, signature-verified)
   ▼
FastAPI /webhook ──200 OK ทันที──┐
   │ enqueue                     │
   ▼                             │
Redis / SQS                      │
   ▼                             │
Worker ──► GET api-data.line.me/content  ──► S3/GCS (raw)
   │
   ├─► VLM extraction (Gemini 2.x Flash / GPT-4.1-mini / Typhoon-OCR)
   ├─► skills/receipt-classification
   ├─► skills/tax-compliance   ──► RD OpenAPI / Creden (cached)
   ├─► skills/fraud-detection
   ├─► skills/document-generation ──► PDF + PromptPay QR
   │
   ├─► Postgres (source of truth)
   ├─► Google Drive (files)  ─┐
   └─► Google Sheets (mirror) ┘  skills/google-workspace-sync
   │
   └─► push Flex Message → ผู้อนุมัติ
```

**หลักการ**: Postgres คือ source of truth, Sheets เป็น mirror สำหรับให้บัญชีดู — ไม่ใช่ database

---

## Phase 0 — Setup (2–3 วัน)

- [ ] LINE Developers: สร้าง Messaging API channel, เก็บ `CHANNEL_SECRET` / `CHANNEL_ACCESS_TOKEN`
- [ ] ปิด auto-reply + greeting ใน LINE OA Manager, เปิด webhook + redelivery
- [ ] GCP project: enable Drive API + Sheets API, สร้าง Service Account
- [ ] สร้าง **Shared Drive** `/Expenses` แล้วเพิ่ม SA เป็น Content manager
- [ ] ลงทะเบียน RD Open API (openapi.rd.go.th) ขอ API key
- [ ] สมัคร trial Creden Data API (fallback ตอน RD ล่ม)
- [ ] ngrok / Cloudflare Tunnel สำหรับ dev webhook
- [ ] Postgres + Redis (docker-compose)

## Phase 1 — Happy path MVP (1–2 สัปดาห์)

- [ ] `POST /webhook` + signature verify + 200-within-1s + enqueue
- [ ] Idempotency ด้วย `webhookEventId` (Redis SETNX, TTL 24h)
- [ ] Worker: GET content → upload raw ลง object storage **ทันที** (LINE ลบทิ้งเร็ว)
- [ ] VLM extraction → JSON ตาม contract ใน `receipt-classification`
- [ ] Tax ID checksum validation (local, ก่อนยิง API)
- [ ] Append row ลง Google Sheets + upload ไฟล์เข้า Drive (`supportsAllDrives=True`)
- [ ] Reply "กำลังอ่านบิล…" → push ผลลัพธ์เป็น Flex Message
- [ ] ทดสอบกับบิลจริง ≥ 50 ใบ (7-11, Grab, ปั๊มน้ำมัน, ใบกำกับเต็มรูป, บิลเขียนมือ) → วัด field-level accuracy

**Exit criteria**: field accuracy ≥ 90% บน `total_amount`, `doc_date`, `vendor_tax_id`

## Phase 2 — Trust layer 🕵️ (จุดต่างจาก Paypers)

- [ ] `receipt_fingerprints` table + exact duplicate check
- [ ] pHash image duplicate (imagehash lib), Hamming ≤ 5
- [ ] EXIF extraction (piexif) — เตือนบิลถ่ายย้อนหลัง (weak signal, LINE strip EXIF บ่อย)
- [ ] Vendor verification: RD OpenAPI → check VAT registration
- [ ] Fuzzy name matching (rapidfuzz) OCR vendor vs API vendor → flag `POSSIBLE_FRAUD`
- [ ] Vendor cache table, TTL 30 วัน
- [ ] Policy engine (YAML per-org) + `verdict: PASS/WARN/BLOCK`
- [ ] ภาษีซื้อต้องห้าม flag + WHT detection (ค่าบริการ ≥ 1,000)

## Phase 3 — Approve & Pay in chat 💸

- [ ] Flex Message: bubble แสดงข้อมูลบิล + ธงแดง WARN + ปุ่ม Approve / Reject / Ask
- [ ] Postback handler + authz check จาก `source.userId` + nonce กันกดซ้ำ
- [ ] Generate PV PDF (Jinja2 + WeasyPrint + Sarabun)
- [ ] Generate 50 ทวิ PDF เมื่อ `wht_required`
- [ ] **PromptPay dynamic QR** แนบใน Flex → เจ้านายสแกนจ่ายคืนได้เลย
- [ ] Status transition: `PENDING → APPROVED → PAID` + AuditLog + SHA-256 ของ PDF
- [ ] Quick Reply เลือกหมวดค่าใช้จ่ายเมื่อ `confidence < 0.7`

## Phase 4 — Voice & context 🎙️

- [ ] รับ `message.type == "audio"` → GET content → ASR (Whisper / Typhoon-ASR)
- [ ] จับคู่ voice memo กับรูปที่ส่งในหน้าต่าง ±60s → เขียนลง `memo`
- [ ] `imageSet.id` handling — บิลหลายใบส่งพร้อมกัน (⚠️ ลำดับ webhook ไม่รับประกัน)
- [ ] Split bill / cost center allocation หลายแผนก

## Phase 5 — Proactive advisor 📊

- [ ] Cron: สรุปรายสัปดาห์ push ไป user (batch เป็นข้อความเดียว, ประหยัดโควตา push)
- [ ] Budget burn-rate alert: "แผนกการตลาดใช้งบไปแล้ว 80%"
- [ ] Tax alert: "เดือนนี้มีบิลที่ยังไม่ได้ขอใบกำกับเต็มรูป X รายการ"
- [ ] Behavioral anomaly (mean + 3σ, round-number bias)
- [ ] LIFF dashboard (กราฟ + export)

## Phase 6 — Deeper integration 🚀 (moat จริง)

- [ ] **e-Tax Invoice validator**: สแกน QR / อ่าน XML → verify กับระบบ ETDA/RD → กันบิลปลอม 100%
- [ ] **Direct sync**: FlowAccount API / PEAK API / Xero / QuickBooks — บัญชีไม่ต้องคีย์ใหม่
- [ ] WHT register export → ภ.ง.ด.3 / ภ.ง.ด.53 ready file
- [ ] Multi-org / white-label

---

## Cross-cutting

| ด้าน | สิ่งที่ต้องทำ |
|---|---|
| **PDPA** | ใบเสร็จมีชื่อ-ที่อยู่ = personal data → encrypt at rest, retention policy, consent flow ตอน add friend, DPA กับผู้ให้บริการ VLM |
| **ข้อมูลรั่วไปหา LLM** | ถ้าลูกค้าเป็น enterprise → พิจารณา on-prem VLM (Typhoon-OCR / Qwen2.5-VL) แทน cloud API |
| **Cost** | VLM ต่อบิล ~฿0.05–0.30 · route บิลง่าย (7-11) ไป OCR ถูกๆ, บิลยากไป VLM ตัวใหญ่ |
| **Observability** | log ทุก extraction พร้อม confidence → dataset สำหรับ fine-tune / eval regression |
| **Eval suite** | สร้าง golden set 200 บิล + วัด field-level accuracy ทุกครั้งที่เปลี่ยน prompt/model |

---

## Build vs No-code

| | เลือกเมื่อ |
|---|---|
| **n8n / Make** | ต้องการ MVP ใน 1 สัปดาห์, ทีมไม่มี backend dev, ≤ 500 บิล/เดือน |
| **Python (FastAPI)** ✅ | ต้องการ policy engine, duplicate detection, PDF gen, multi-tenant, scale |

แนะนำ: prototype flow ด้วย **n8n** เพื่อ validate ความแม่นของ VLM ก่อน แล้วค่อย rewrite เป็น FastAPI ตอนขึ้น Phase 2

---

## Reference

| ต้องการ | Endpoint / Source |
|---|---|
| รับ event | webhook ของคุณ, verify `X-Line-Signature` |
| ดึงไฟล์บิล | `GET https://api-data.line.me/v2/bot/message/{messageId}/content` |
| ตอบทันที | `POST https://api.line.me/v2/bot/message/reply` (ใช้ `replyToken`) |
| แจ้งผลทีหลัง | `POST https://api.line.me/v2/bot/message/push` |
| Docs | developers.line.biz/en/reference/messaging-api/ |
| SDK | `line-bot-sdk` (Python), `@line/bot-sdk` (Node) |
| Drive upload | `drive.files().create(..., supportsAllDrives=True)` |
| Sheets append | `spreadsheets().values().append(valueInputOption="USER_ENTERED")` |
| Scopes | `drive.file`, `spreadsheets` |
| VAT check | `openapi.rd.go.th` (ฟรี, ต้องขอ key) |
| นิติบุคคล | DBD Open Data / Creden Data API (เสียเงิน, ง่ายกว่า) |
| ⚠️ | อย่า scrape เว็บ RD/DBD ใน production — CAPTCHA + Cloudflare |
