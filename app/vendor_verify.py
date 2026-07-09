import concurrent.futures
import logging

import requests
from rapidfuzz import fuzz

CKAN_BASE = "https://opendata.dbd.go.th/th/api/3/action"
# Package: "นิติบุคคลจดทะเบียนตั้งใหม่" — one resource per month, Jan 2022 onward.
DBD_PACKAGE_ID = "7948eb08-ad66-4ff0-8c57-fcf6dd3aa494"

TAX_ID_FIELD = "เลขทะเบียน"
NAME_FIELD = "ชื่อนิติบุคคล"

logger = logging.getLogger("line-expense-bot")

_resource_ids_cache: list | None = None


def _list_monthly_resource_ids() -> list:
    global _resource_ids_cache
    if _resource_ids_cache is not None:
        return _resource_ids_cache
    try:
        resp = requests.get(f"{CKAN_BASE}/package_show", params={"id": DBD_PACKAGE_ID}, timeout=10)
        resp.raise_for_status()
        resources = resp.json()["result"]["resources"]
        _resource_ids_cache = [r["id"] for r in resources]
    except Exception:
        logger.exception("failed to list DBD monthly resources")
        _resource_ids_cache = []
    return _resource_ids_cache


def valid_tax_id(tax_id: str) -> bool:
    tax_id = "".join(c for c in (tax_id or "") if c.isdigit())
    if len(tax_id) != 13:
        return False
    checksum = sum(int(tax_id[i]) * (13 - i) for i in range(12))
    return (11 - checksum % 11) % 10 == int(tax_id[12])


def _normalize_name(name: str) -> str:
    name = name or ""
    for junk in ["บริษัท", "จำกัด", "(มหาชน)", "หจก.", "Co., Ltd.", "Co.,Ltd."]:
        name = name.replace(junk, "")
    return " ".join(name.split())


def _query_resource(resource_id: str, tax_id: str):
    try:
        resp = requests.get(
            f"{CKAN_BASE}/datastore_search",
            params={"resource_id": resource_id, "filters": f'{{"{TAX_ID_FIELD}":"{tax_id}"}}'},
            timeout=8,
        )
        resp.raise_for_status()
        records = resp.json()["result"]["records"]
        return records[0] if records else None
    except Exception:
        return None


def check_dbd(tax_id: str) -> dict:
    """Searches every monthly "newly registered juristic person" snapshot
    (Jan 2022 onward — that's all DBD publishes as open data).

    IMPORTANT: "not_found_in_dataset" is a weak/inconclusive signal, NOT proof
    the vendor doesn't exist. Any company registered before Jan 2022 (the
    large majority of real vendors — 7-11, gas stations, established firms)
    will never appear here. Treat this as informational only, never as a
    fraud verdict on its own.
    """
    if not valid_tax_id(tax_id):
        return {"status": "invalid_tax_id"}

    resource_ids = _list_monthly_resource_ids()
    if not resource_ids:
        return {"status": "lookup_failed"}

    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
        futures = [pool.submit(_query_resource, rid, tax_id) for rid in resource_ids]
        for future in concurrent.futures.as_completed(futures):
            record = future.result()
            if record:
                return {"status": "found", "registered_name": record.get(NAME_FIELD)}

    return {"status": "not_found_in_dataset"}


def verify_vendor(tax_id: str, ocr_vendor_name: str) -> dict:
    dbd = check_dbd(tax_id)

    if dbd["status"] != "found":
        # unknown, not "unverified" — dataset coverage gap, not a red flag
        return {"vendor_verified": None, "vendor_match_score": None, "dbd_status": dbd["status"]}

    score = fuzz.ratio(_normalize_name(ocr_vendor_name), _normalize_name(dbd["registered_name"]))
    return {
        "vendor_verified": score >= 85,
        "vendor_match_score": score,
        "dbd_status": "found",
        "dbd_registered_name": dbd["registered_name"],
    }
