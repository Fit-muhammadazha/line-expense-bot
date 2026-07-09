import logging

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse
from scalar_fastapi import get_scalar_api_reference

from app.line_client import verify_signature
from app.pipeline import handle_events
from app.web import router as web_router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("line-expense-bot")

app = FastAPI(title="LINE Expense Bot API")
app.include_router(web_router)


@app.get("/scalar", include_in_schema=False)
def scalar_docs() -> HTMLResponse:
    return get_scalar_api_reference(openapi_url=app.openapi_url, title=app.title)


@app.get("/health", tags=["System"], summary="Liveness check")
def health():
    return {"status": "ok"}


@app.post(
    "/webhook",
    tags=["LINE"],
    summary="LINE Messaging API webhook",
    description="Verifies the `X-Line-Signature` header (HMAC-SHA256 over the raw body with "
    "LINE_CHANNEL_SECRET), then processes events (image message, text message, postback) in a "
    "background task and returns 200 immediately, per LINE's <1s response requirement.",
)
async def webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_line_signature: str = Header(None, description="HMAC-SHA256 signature of the raw request body"),
):
    body = await request.body()

    if not x_line_signature or not verify_signature(body, x_line_signature):
        raise HTTPException(status_code=400, detail="invalid signature")

    payload = await request.json()
    events = payload.get("events", [])

    background_tasks.add_task(handle_events, events)

    return "OK"
