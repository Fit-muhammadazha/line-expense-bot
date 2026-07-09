from datetime import datetime

DOC_TYPE_TH = {
    "FULL_TAX_INVOICE": "ใบกำกับภาษีเต็มรูป",
    "ABBREVIATED_TAX_INVOICE": "ใบกำกับภาษีอย่างย่อ",
    "RECEIPT": "ใบเสร็จรับเงิน",
    "CASH_BILL": "บิลเงินสด",
    "BANK_SLIP": "สลิปโอนเงิน",
    "UNKNOWN": "ไม่ทราบประเภท",
}

CATEGORY_TH = {
    "TRAVEL": "เดินทาง",
    "ENTERTAIN": "รับรอง",
    "OFFICE_SUPPLY": "อุปกรณ์สำนักงาน",
    "SHIPPING": "ค่าขนส่ง",
    "MARKETING": "การตลาด",
    "UTILITY": "สาธารณูปโภค",
    "SOFTWARE": "ซอฟต์แวร์",
    "FUEL": "น้ำมันเชื้อเพลิง",
    "ACCOMMODATION": "ที่พัก",
    "MEAL": "อาหาร & รับรอง",
    "OTHER": "อื่นๆ",
}

THAI_MONTHS = [
    "", "มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน",
    "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม",
]


def format_thai_date(date_str):
    if not date_str:
        return None
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d")
        return f"{d.day:02d} {THAI_MONTHS[d.month]} {d.year + 543}"
    except (ValueError, TypeError):
        return date_str
