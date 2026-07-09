_NUMBER_TH = ["ศูนย์", "หนึ่ง", "สอง", "สาม", "สี่", "ห้า", "หก", "เจ็ด", "แปด", "เก้า"]
_POSITION_TH = ["", "สิบ", "ร้อย", "พัน", "หมื่น", "แสน", ""]  # index 6 unused (ล้าน handled per-group)


def _read_group(digits: str) -> str:
    result = ""
    length = len(digits)
    for i, ch in enumerate(digits):
        digit = int(ch)
        pos = length - i - 1
        if digit == 0:
            continue
        if pos == 0 and digit == 1 and length > 1:
            result += "เอ็ด"
        elif pos == 1 and digit == 2:
            result += "ยี่" + _POSITION_TH[1]
        elif pos == 1 and digit == 1:
            result += _POSITION_TH[1]
        else:
            result += _NUMBER_TH[digit] + _POSITION_TH[pos]
    return result


def bahttext(amount: float) -> str:
    amount = round(float(amount or 0), 2)
    baht = int(amount)
    satang = int(round((amount - baht) * 100))

    if baht == 0:
        baht_text = "ศูนย์บาท"
    else:
        s = str(baht)
        groups = []
        while s:
            groups.insert(0, s[-6:])
            s = s[:-6]
        parts = []
        for idx, g in enumerate(groups):
            g_int = int(g)
            if g_int == 0:
                continue
            text = _read_group(str(g_int))
            if idx < len(groups) - 1:
                text += "ล้าน"
            parts.append(text)
        baht_text = "".join(parts) + "บาท"

    satang_text = "ถ้วน" if satang == 0 else _read_group(str(satang)) + "สตางค์"
    return baht_text + satang_text
