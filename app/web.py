import logging
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from weasyprint import HTML as WeasyHTML

from app.bahttext import bahttext
from app.config import settings
from app.google_sync import (
    COLUMNS,
    SHEET_NAME,
    _sheets,
    append_attachment,
    download_file,
    extract_drive_file_id,
    find_row_by_expense_id,
    update_row,
    upload_receipt,
)
from app.labels import CATEGORY_TH, DOC_TYPE_TH, format_thai_date
from app.liff_auth import verify_edit_token

logger = logging.getLogger("line-expense-bot")

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


def _require_token(expense_id: str, token: str):
    if not verify_edit_token(expense_id, token):
        raise HTTPException(status_code=403, detail="invalid or expired link")


@router.get(
    "/edit",
    response_class=HTMLResponse,
    tags=["Expense editing"],
    summary="Render the expense edit page",
    description="Renders the multi-tab HTML edit form for one expense. `token` must be a valid "
    "HMAC-signed edit token for this `expense_id` (see app.liff_auth.make_edit_token). "
    "Returns 403 if the token is missing/expired/invalid, 404 if the expense_id doesn't exist.",
)
def edit_page(request: Request, expense_id: str, token: str, saved: int = 0):
    _require_token(expense_id, token)
    found = find_row_by_expense_id(expense_id)
    if not found:
        raise HTTPException(status_code=404, detail="expense not found")
    _, row = found

    attachment_urls = [u for u in (row.get("attachments") or "").split("\n") if u]

    return templates.TemplateResponse(
        request,
        "edit.html",
        {
            "expense_id": expense_id,
            "token": token,
            "row": row,
            "saved": bool(saved),
            "doc_types": list(DOC_TYPE_TH.items()),
            "categories": list(CATEGORY_TH.items()),
            "attachment_urls": attachment_urls,
        },
    )


@router.get(
    "/edit/image",
    tags=["Expense editing"],
    summary="Proxy the original receipt image from Drive",
    description="Streams the receipt image bytes from Google Drive through this server, so the "
    "LINE in-app browser (unauthenticated to our Drive account) can display it without the file "
    "needing to be public. Requires a valid edit token for the expense.",
)
def edit_image(expense_id: str, token: str):
    _require_token(expense_id, token)
    found = find_row_by_expense_id(expense_id)
    if not found:
        raise HTTPException(status_code=404, detail="expense not found")
    _, row = found

    file_id = extract_drive_file_id(row.get("receipt_url", ""))
    if not file_id:
        raise HTTPException(status_code=404, detail="no receipt file")

    content, mimetype = download_file(file_id)
    return Response(content=content, media_type=mimetype)


@router.post(
    "/edit/save",
    tags=["Expense editing"],
    summary="Save edited expense fields",
    description="Updates the Google Sheet row identified by `expense_id` with the submitted form "
    "fields. Looks the row up by `expense_id` (never by row index, since rows shift). Redirects "
    "back to the edit page with `saved=1` on success.",
)
def edit_save(
    expense_id: str = Form(...),
    token: str = Form(...),
    doc_type: str = Form(""),
    status: str = Form("UNPAID"),
    doc_date: str = Form(""),
    vendor_name: str = Form(""),
    vendor_address: str = Form(""),
    vendor_tax_id: str = Form(""),
    category: str = Form(""),
    sub_category: str = Form(""),
    expense_type_broad: str = Form(""),
    amount_before_vat: str = Form(""),
    vat: str = Form(""),
    total: str = Form(""),
    item_description: str = Form(""),
):
    _require_token(expense_id, token)

    updates = {
        "doc_type": doc_type,
        "status": status,
        "doc_date": doc_date,
        "vendor_name": vendor_name,
        "vendor_address": vendor_address,
        "vendor_tax_id": vendor_tax_id,
        "category": category,
        "sub_category": sub_category,
        "expense_type_broad": expense_type_broad,
        "amount_before_vat": amount_before_vat,
        "vat": vat,
        "total": total,
        "item_description": item_description,
    }
    if not update_row(expense_id, updates):
        raise HTTPException(status_code=404, detail="expense not found")

    return RedirectResponse(url=f"/edit?expense_id={expense_id}&token={token}&saved=1", status_code=303)


@router.post(
    "/edit/upload",
    tags=["Expense editing"],
    summary="Attach an extra receipt/evidence file",
    description="Uploads an additional file to the same Drive folder as the original receipt and "
    "appends its link to the expense's `attachments` column (newline-separated list of URLs).",
)
async def edit_upload(expense_id: str = Form(...), token: str = Form(...), attachment: UploadFile = None):
    _require_token(expense_id, token)

    if attachment is not None:
        content = await attachment.read()
        link = upload_receipt(content, attachment.filename or "attachment.jpg", attachment.content_type or "image/jpeg")
        append_attachment(expense_id, link)

    return RedirectResponse(url=f"/edit?expense_id={expense_id}&token={token}", status_code=303)


@router.get(
    "/edit/pdf",
    tags=["Expense editing"],
    summary="Generate the ใบแทนใบเสร็จ (receipt-substitute) PDF",
    description="Renders `receipt_pdf.html` via WeasyPrint and streams back a PDF, including the "
    "Thai baht-text amount (e.g. 39.96 → 'สามสิบเก้าบาทเก้าสิบหกสตางค์').",
)
def edit_pdf(expense_id: str, token: str):
    _require_token(expense_id, token)
    found = find_row_by_expense_id(expense_id)
    if not found:
        raise HTTPException(status_code=404, detail="expense not found")
    _, row = found

    total = float(row.get("total") or 0)
    html = templates.get_template("receipt_pdf.html").render(
        requester_name=row.get("employee_name") or row.get("line_user_id"),
        doc_date_th=format_thai_date(row.get("doc_date")) or "-",
        vendor_name=row.get("vendor_name"),
        item_description=row.get("item_description"),
        category_th=CATEGORY_TH.get(row.get("category"), row.get("category")),
        total=total,
        bahttext=bahttext(total),
    )

    pdf_bytes = WeasyHTML(string=html).write_pdf()

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{expense_id}.pdf"'},
    )


@router.get(
    "/dashboard",
    response_class=HTMLResponse,
    tags=["Reporting"],
    summary="Monthly expense summary",
    description="Reads the whole Sheet and aggregates this-month total baht, receipt count, and "
    "the 10 most recent rows. No auth — internal/demo use only (see project notes on scope).",
)
def dashboard(request: Request):
    result = _sheets.spreadsheets().values().get(
        spreadsheetId=settings.sheet_id, range=f"{SHEET_NAME}!A:{chr(ord('A') + len(COLUMNS) - 1)}"
    ).execute()
    rows = result.get("values", [])[1:]  # skip header

    now = datetime.now(timezone.utc)
    month_prefix = now.strftime("%Y-%m")

    total = 0.0
    count = 0
    recent = []
    for r in rows:
        r = r + [""] * (len(COLUMNS) - len(r))
        record = dict(zip(COLUMNS, r))
        if not (record.get("doc_date") or "").startswith(month_prefix):
            continue
        try:
            total += float(record.get("total") or 0)
        except ValueError:
            pass
        count += 1
        recent.append(record)

    recent = recent[-10:][::-1]

    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "month_label": now.strftime("%B %Y"),
            "count": count,
            "total": total,
            "recent": recent,
        },
    )
