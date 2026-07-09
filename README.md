# LINE Expense Bot

Send a photo of a receipt in LINE and get it read, verified, filed, and summarized automatically — no manual data entry.

```
LINE (photo) → webhook → Typhoon OCR → Gemini (structuring) → DBD vendor check
                                              ↓
                              Google Drive (file) + Google Sheets (row)
                                              ↓
                                    Flex Message card back to user
```

## Features

- **Receipt capture** — send a photo in LINE, get OCR + structured extraction (vendor, date, amounts, category, tax ID) back as a rich Flex Message card.
- **Vendor verification** — cross-checks the vendor's tax ID against Thailand's DBD open-data registry (all "newly registered juristic person" snapshots, Jan 2022–present) and flags name mismatches. A "not found" result is treated as inconclusive, never as a fraud signal, since the registry only covers 2022+.
- **Edit page** — tapping "แก้ไข" opens a signed-token web page (no LIFF registration needed) to edit fields, attach extra evidence photos, toggle payment status, and generate a formal "ใบแทนใบเสร็จ" (receipt-substitute) PDF with the amount spelled out in Thai baht-text.
- **Dashboard** — `/dashboard` shows this month's total spend and recent transactions, computed live from the Sheet.
- **Rich Menu** — a 6-tile menu (send receipt, monthly summary, full list, receipt folder, help, recent bills) with custom mascot icons.
- **API docs** — interactive Scalar docs at `/scalar`.

## Tech stack

| Layer | Choice |
|---|---|
| API server | FastAPI + Uvicorn |
| OCR | Typhoon OCR (`api.opentyphoon.ai`) |
| Structuring / LLM | Gemini (`google-genai`) |
| Storage | Google Sheets (source of truth) + Google Drive (files) |
| PDF generation | WeasyPrint + Jinja2 |
| Rich Menu art | Pollinations.ai (free, no key) |
| Tests | pytest |
| API docs | Scalar |

## Project structure

```
app/
  main.py           FastAPI app: /webhook, /health, /scalar
  web.py            /edit, /edit/save, /edit/upload, /edit/pdf, /dashboard
  pipeline.py       orchestrates: download → OCR → structure → verify → save → reply
  ocr.py            Typhoon OCR client
  llm.py            Gemini extraction (image → structured JSON)
  vendor_verify.py  DBD tax-ID lookup + fuzzy name match
  google_sync.py    Drive upload/download + Sheet read/write (by expense_id, never by row index)
  line_client.py    LINE Messaging API client (signature verify, reply/push, Flex, profile)
  liff_auth.py      HMAC-signed short-lived edit-page tokens
  bahttext.py       Thai number-to-words for the PDF ("331.00" → "สามร้อยสามสิบเอ็ดบาทถ้วน")
  labels.py         Thai label mappings + Buddhist-era date formatting
  config.py         pydantic-settings, reads .env
  templates/        Jinja2 templates (edit page, dashboard, receipt PDF, rich menu art)
scripts/
  google_oauth.py       one-time OAuth flow → token.json
  create_rich_menu.py   renders + uploads + sets the LINE Rich Menu
  icons/                 generated mascot icons for the Rich Menu
tests/              pytest suite (unit + endpoint tests, external APIs mocked)
skills/             domain reference docs (LINE integration, tax compliance, fraud detection, ...)
TODO_PLAN.md        full multi-phase roadmap (this repo implements Phase 0-1 + parts of 2-3)
```

## Setup

### 1. Credentials

Copy `.env.example` to `.env` and fill in:

| Variable | Where to get it |
|---|---|
| `LINE_CHANNEL_SECRET` / `LINE_CHANNEL_ACCESS_TOKEN` | LINE Developers Console → your Messaging API channel |
| `TYPHOON_API_KEY` | opentyphoon.ai |
| `GEMINI_API_KEY` | Google AI Studio |
| `SHEET_ID` / `DRIVE_FOLDER_ID` | create an empty Sheet + Drive folder, copy IDs from the URLs |
| `PUBLIC_BASE_URL` | your current ngrok URL (changes every restart on the free tier) |

### 2. Google auth

```bash
python scripts/google_oauth.py   # opens a browser, writes token.json
```

Requires `client_secret.json` (OAuth **Desktop app** credentials) from Google Cloud Console, with Drive API + Sheets API enabled on that project.

### 3. Install & run

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# macOS only: WeasyPrint needs these system libs for Thai text shaping (Pango)
brew install pango cairo gdk-pixbuf libffi

export DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib   # macOS only, every time you start the server
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Expose it publicly (LINE requires HTTPS) and point the Messaging API's Webhook URL at `<public-url>/webhook`:

```bash
ngrok http 8000
```

### 4. Rich Menu (optional)

```bash
DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib .venv/bin/python -c "
from scripts.create_rich_menu import render_image, create_and_upload
render_image()
create_and_upload()
"
```

## API docs

Interactive docs (Scalar): `<public-url>/scalar`
Raw OpenAPI schema: `<public-url>/openapi.json`

## Testing

```bash
DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib .venv/bin/python -m pytest tests/ -v
```

42 tests: pure unit tests (baht-text conversion, tax-ID checksum, token signing, LINE signature verification, Thai date formatting) plus endpoint tests with Google Sheets/Drive mocked out — no live API calls or quota usage during test runs, except `/edit/pdf` which renders a real PDF via WeasyPrint.

## Known limitations

- DBD vendor verification only covers companies registered from January 2022 onward (that's all Thailand's DBD publishes as open data) — a "not found" result is informational, not proof a vendor is fake.
- `/dashboard` has no auth — fine for a personal/demo deployment, not for production multi-tenant use.
- No duplicate-receipt detection, WHT calculation, or approval workflow yet (see `TODO_PLAN.md` Phase 2-3).
- ngrok's free tier issues a new URL on every restart — `PUBLIC_BASE_URL` and the LINE webhook URL need updating each time.
