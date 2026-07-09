import io
import os
import re

from google.oauth2 import service_account
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload

from app.config import settings

SCOPES = [
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/spreadsheets",
]

SHEET_NAME = "Expenses"
COLUMNS = [
    "expense_id", "submitted_at", "line_user_id", "employee_name", "doc_type",
    "doc_date", "doc_number", "vendor_name", "vendor_tax_id", "category",
    "amount_before_vat", "vat", "total", "wht_amount", "status", "receipt_url",
    "dbd_status", "vendor_match_score", "sub_category", "vendor_address",
    "item_description", "expense_type_broad", "attachments",
]
LAST_COL = "W"  # must match len(COLUMNS) == 23 -> A..W


def _load_credentials():
    if settings.google_auth_mode == "sa":
        return service_account.Credentials.from_service_account_file(
            settings.google_sa_file, scopes=SCOPES
        )

    if not os.path.exists(settings.google_oauth_token):
        raise RuntimeError(
            f"{settings.google_oauth_token} not found — run: python scripts/google_oauth.py"
        )
    return Credentials.from_authorized_user_file(settings.google_oauth_token, SCOPES)


_creds = _load_credentials()
_drive = build("drive", "v3", credentials=_creds)
_sheets = build("sheets", "v4", credentials=_creds)


def upload_receipt(img_bytes: bytes, filename: str, mimetype: str = "image/jpeg") -> str:
    media = MediaIoBaseUpload(io.BytesIO(img_bytes), mimetype=mimetype, resumable=True)
    body = {"name": filename, "parents": [settings.drive_folder_id]}

    file = _drive.files().create(
        body=body,
        media_body=media,
        fields="id,webViewLink",
        supportsAllDrives=settings.drive_is_shared,
    ).execute()

    return file["webViewLink"]


def extract_drive_file_id(drive_link: str):
    match = re.search(r"/d/([a-zA-Z0-9_-]+)", drive_link or "")
    return match.group(1) if match else None


def download_file(file_id: str) -> tuple:
    meta = _drive.files().get(fileId=file_id, fields="mimeType", supportsAllDrives=settings.drive_is_shared).execute()
    request = _drive.files().get_media(fileId=file_id, supportsAllDrives=settings.drive_is_shared)
    buf = io.BytesIO()
    downloader = MediaIoBaseDownload(buf, request)
    done = False
    while not done:
        _, done = downloader.next_chunk()
    return buf.getvalue(), meta.get("mimeType", "application/octet-stream")


def append_row(row: list) -> None:
    _sheets.spreadsheets().values().append(
        spreadsheetId=settings.sheet_id,
        range=f"{SHEET_NAME}!A:{LAST_COL}",
        valueInputOption="USER_ENTERED",
        insertDataOption="INSERT_ROWS",
        body={"values": [row]},
    ).execute()


def find_row_by_expense_id(expense_id: str):
    """Returns (row_number_1indexed, row_dict) or None. Always look up by
    expense_id, never assume a fixed row index — rows shift as others are added."""
    result = _sheets.spreadsheets().values().get(
        spreadsheetId=settings.sheet_id,
        range=f"{SHEET_NAME}!A:{LAST_COL}",
    ).execute()
    rows = result.get("values", [])
    for i, row in enumerate(rows):
        if row and row[0] == expense_id:
            row = row + [""] * (len(COLUMNS) - len(row))
            return i + 1, dict(zip(COLUMNS, row))
    return None


def update_row(expense_id: str, updates: dict) -> bool:
    found = find_row_by_expense_id(expense_id)
    if not found:
        return False
    row_number, current = found
    current.update(updates)
    values = [current.get(col, "") for col in COLUMNS]

    _sheets.spreadsheets().values().update(
        spreadsheetId=settings.sheet_id,
        range=f"{SHEET_NAME}!A{row_number}:{LAST_COL}{row_number}",
        valueInputOption="USER_ENTERED",
        body={"values": [values]},
    ).execute()
    return True


def get_rows_by_user(user_id: str, limit: int = 5) -> list:
    result = _sheets.spreadsheets().values().get(
        spreadsheetId=settings.sheet_id,
        range=f"{SHEET_NAME}!A:{LAST_COL}",
    ).execute()
    rows = result.get("values", [])
    matches = []
    for row in rows:
        if row and row[0] != "expense_id" and len(row) > 2 and row[2] == user_id:
            row = row + [""] * (len(COLUMNS) - len(row))
            matches.append(dict(zip(COLUMNS, row)))
    matches.sort(key=lambda r: r.get("submitted_at") or "", reverse=True)
    return matches[:limit]


def append_attachment(expense_id: str, url: str) -> bool:
    found = find_row_by_expense_id(expense_id)
    if not found:
        return False
    _, current = found
    existing = current.get("attachments") or ""
    new_value = f"{existing}\n{url}" if existing else url
    return update_row(expense_id, {"attachments": new_value})
