import pytest
from fastapi.testclient import TestClient

from app.google_sync import COLUMNS
from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def sample_row():
    row = {col: "" for col in COLUMNS}
    row.update({
        "expense_id": "EXP-test123",
        "line_user_id": "Utestuser",
        "employee_name": "ทดสอบ ระบบ",
        "doc_type": "RECEIPT",
        "doc_date": "2026-07-09",
        "vendor_name": "ร้านทดสอบ",
        "vendor_address": "กรุงเทพฯ",
        "vendor_tax_id": "0107565000395",
        "category": "MEAL",
        "amount_before_vat": "100",
        "vat": "7",
        "total": "107",
        "status": "PAID",
        "receipt_url": "https://drive.google.com/file/d/fake_file_id_123/view",
        "item_description": "อาหารกลางวัน",
    })
    return row
