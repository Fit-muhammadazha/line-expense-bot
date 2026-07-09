from datetime import datetime, timezone

from app.google_sync import COLUMNS
from app.liff_auth import make_edit_token


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_edit_page_rejects_invalid_token(client):
    resp = client.get("/edit", params={"expense_id": "EXP-test123", "token": "bogus"})
    assert resp.status_code == 403


def test_edit_page_404_when_expense_not_found(client, monkeypatch):
    monkeypatch.setattr("app.web.find_row_by_expense_id", lambda eid: None)
    token = make_edit_token("EXP-missing")
    resp = client.get("/edit", params={"expense_id": "EXP-missing", "token": token})
    assert resp.status_code == 404


def test_edit_page_renders_row_data(client, monkeypatch, sample_row):
    monkeypatch.setattr("app.web.find_row_by_expense_id", lambda eid: (2, sample_row))
    token = make_edit_token("EXP-test123")
    resp = client.get("/edit", params={"expense_id": "EXP-test123", "token": token})
    assert resp.status_code == 200
    assert "ร้านทดสอบ" in resp.text
    assert "แก้ไขรายจ่าย" in resp.text


def test_edit_image_proxies_drive_bytes(client, monkeypatch, sample_row):
    monkeypatch.setattr("app.web.find_row_by_expense_id", lambda eid: (2, sample_row))
    monkeypatch.setattr("app.web.download_file", lambda file_id: (b"fake-jpeg-bytes", "image/jpeg"))
    token = make_edit_token("EXP-test123")
    resp = client.get("/edit/image", params={"expense_id": "EXP-test123", "token": token})
    assert resp.status_code == 200
    assert resp.content == b"fake-jpeg-bytes"
    assert resp.headers["content-type"] == "image/jpeg"


def test_edit_image_404_without_receipt_url(client, monkeypatch, sample_row):
    row = {**sample_row, "receipt_url": ""}
    monkeypatch.setattr("app.web.find_row_by_expense_id", lambda eid: (2, row))
    token = make_edit_token("EXP-test123")
    resp = client.get("/edit/image", params={"expense_id": "EXP-test123", "token": token})
    assert resp.status_code == 404


def test_edit_save_updates_row_and_redirects(client, monkeypatch):
    captured = {}

    def fake_update_row(expense_id, updates):
        captured["expense_id"] = expense_id
        captured["updates"] = updates
        return True

    monkeypatch.setattr("app.web.update_row", fake_update_row)
    token = make_edit_token("EXP-test123")

    resp = client.post(
        "/edit/save",
        data={
            "expense_id": "EXP-test123",
            "token": token,
            "vendor_name": "ร้านใหม่",
            "total": "250",
            "status": "PAID",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert "saved=1" in resp.headers["location"]
    assert captured["expense_id"] == "EXP-test123"
    assert captured["updates"]["vendor_name"] == "ร้านใหม่"
    assert captured["updates"]["total"] == "250"


def test_edit_save_404_when_row_missing(client, monkeypatch):
    monkeypatch.setattr("app.web.update_row", lambda expense_id, updates: False)
    token = make_edit_token("EXP-missing")
    resp = client.post("/edit/save", data={"expense_id": "EXP-missing", "token": token})
    assert resp.status_code == 404


def test_edit_save_rejects_invalid_token(client):
    resp = client.post("/edit/save", data={"expense_id": "EXP-test123", "token": "bogus"})
    assert resp.status_code == 403


def test_edit_upload_appends_attachment(client, monkeypatch):
    captured = {}

    monkeypatch.setattr("app.web.upload_receipt", lambda content, filename, mimetype: "https://drive.google.com/file/d/new_file/view")
    monkeypatch.setattr("app.web.append_attachment", lambda expense_id, url: captured.update(expense_id=expense_id, url=url))

    token = make_edit_token("EXP-test123")
    resp = client.post(
        "/edit/upload",
        data={"expense_id": "EXP-test123", "token": token},
        files={"attachment": ("photo.jpg", b"fake-image-bytes", "image/jpeg")},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert captured["expense_id"] == "EXP-test123"
    assert captured["url"] == "https://drive.google.com/file/d/new_file/view"


def test_edit_pdf_generates_real_pdf(client, monkeypatch, sample_row):
    monkeypatch.setattr("app.web.find_row_by_expense_id", lambda eid: (2, sample_row))
    token = make_edit_token("EXP-test123")
    resp = client.get("/edit/pdf", params={"expense_id": "EXP-test123", "token": token})
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content.startswith(b"%PDF")


class _FakeSheetsChain:
    def __init__(self, rows):
        self._rows = rows

    def spreadsheets(self):
        return self

    def values(self):
        return self

    def get(self, spreadsheetId, range):
        return self

    def execute(self):
        return {"values": self._rows}


def test_dashboard_aggregates_current_month_totals(client, monkeypatch):
    this_month = datetime.now(timezone.utc).strftime("%Y-%m")
    header = list(COLUMNS)
    row_this_month = [""] * len(COLUMNS)
    row_this_month[COLUMNS.index("expense_id")] = "EXP-a"
    row_this_month[COLUMNS.index("doc_date")] = f"{this_month}-05"
    row_this_month[COLUMNS.index("vendor_name")] = "ร้าน A"
    row_this_month[COLUMNS.index("total")] = "150"

    row_old = [""] * len(COLUMNS)
    row_old[COLUMNS.index("expense_id")] = "EXP-b"
    row_old[COLUMNS.index("doc_date")] = "2020-01-01"
    row_old[COLUMNS.index("total")] = "9999"

    fake_sheets = _FakeSheetsChain([header, row_this_month, row_old])
    monkeypatch.setattr("app.web._sheets", fake_sheets)

    resp = client.get("/dashboard")
    assert resp.status_code == 200
    assert "150.00" in resp.text
    assert "9,999.00" not in resp.text  # old row excluded from this-month total
    assert "ร้าน A" in resp.text
