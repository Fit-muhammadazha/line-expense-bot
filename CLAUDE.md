# CLAUDE.md

Guidance for Claude Code when working in this repo. Keep this file high-signal — it loads into every session.

## What this is

LINE bot that turns a photo of a receipt into a structured, filed, verified expense record.
Flow: LINE photo → `/webhook` → Typhoon OCR → Gemini (structuring) → DBD vendor check → Google Drive (file) + Google Sheets (row) → Flex Message reply. Plus a signed-token web edit page, PDF generation, dashboard, and a Rich Menu.

Full multi-phase roadmap is in `TODO_PLAN.md`; a session-by-session dev log with the gotchas we hit is in `DEVLOG.md`.

## Running it (read this first)

```bash
# macOS ONLY: WeasyPrint needs Pango/Cairo/GLib on the dyld search path.
export DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```

- **`DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib` is mandatory** for anything that imports WeasyPrint (`app.web`, the rich-menu script, the pdf tests). Without it, import fails with `cannot load library 'libgobject-2.0-0'`.
- **Do NOT launch the server with `nohup`** — on macOS `nohup` strips `DYLD_*` env vars, so WeasyPrint breaks even when you exported the var. Use a plain `... &` + `disown`.
- The server needs a public HTTPS tunnel for LINE (`ngrok http 8000`). ngrok's free tier mints a NEW url each restart — update `PUBLIC_BASE_URL` in `.env` AND the Webhook URL in the LINE console each time.

## Tests

```bash
DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib .venv/bin/python -m pytest tests/ -v
```

External APIs (Sheets/Drive/LINE/OCR/LLM) are mocked via `monkeypatch`; `/edit/pdf` renders a real PDF. Tests should stay offline and quota-free — keep it that way when adding tests.

## Layout

- `app/main.py` — FastAPI entrypoint: `/webhook`, `/health`, `/scalar` (API docs).
- `app/pipeline.py` — orchestrates the receipt flow; `handle_events()` dispatches image / text / postback events. All work runs in `BackgroundTasks` so `/webhook` returns 200 in <1s (LINE requirement).
- `app/web.py` — `/edit*`, `/dashboard` (HTML/PDF/binary, not JSON).
- `app/google_sync.py` — the ONLY module that talks to Google. `ocr.py`, `llm.py`, `vendor_verify.py`, `line_client.py` are the other integration seams.
- `app/liff_auth.py` — HMAC-signed edit tokens (we deliberately did NOT register a real LIFF app).
- `app/templates/` — Jinja2 (edit page, dashboard, receipt PDF, rich-menu art).
- `scripts/create_rich_menu.py` — renders + uploads + sets the Rich Menu. `scripts/google_oauth.py` — one-time OAuth → `token.json`.

## Conventions that matter

- **Sheet rows: always look up by `expense_id`, never by row index** — rows shift. `google_sync.find_row_by_expense_id()` / `update_row()` enforce this. `COLUMNS` (in `google_sync.py`) is the single source of truth for column order; build rows as a dict then map through `COLUMNS`.
- **Fail-soft on every external call** — the user must never be left with "กำลังอ่านบิล…" and silence. `_process_image_message` wraps everything and pushes an error message on failure. Gemini 503s get retried (`llm._generate_with_retry`, 3× backoff).
- **`status` defaults to `PAID`** — every doc type we support (slip/receipt/tax invoice) is proof payment already happened. Don't default new expenses to UNPAID.
- **DBD "not found" is inconclusive, not fraud** — the open-data set only covers companies registered 2022+. Never treat a miss as a red flag.
- No RDBMS. Google Sheets is the source of truth; Drive holds files.

## Secrets

All secrets come from `.env` via `app/config.py` (pydantic-settings). `.env`, `token.json`, `client_secret.json`, `*credentials*.json` are gitignored — keep it that way, never hardcode a key. Don't paste real keys into chat either; put them in `.env`.

## Known dead ends (don't re-try these)

- **Gemini image generation (Nano Banana) does NOT work on the free tier** — returns `limit: 0` (a hard billing gate, not a rate limit). This is true via the SDK directly, the `banana-claude` skill, and `Nano-Banana-MCP` alike — they all call the same billing-gated API. For free image gen we use **Pollinations.ai** (no key, but rate-limits concurrent requests — fetch sequentially with retry).
