"""รันเพื่อสร้าง + อัปโหลด + ตั้งเป็น default rich menu ให้บอท
ต้องรันตอน server มี app.config โหลดได้ (มี .env ครบ) และตั้ง
DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib (สำหรับ WeasyPrint บน mac)
"""
import base64
import io

import fitz
import requests
from jinja2 import Environment, FileSystemLoader
from weasyprint import HTML

from app.config import settings

TEMPLATE_DIR = "app/templates"
IMAGE_PATH = "scripts/richmenu.png"
ICON_DIR = "scripts/icons"

TILES = [
    {"icon_file": "0.jpg", "label": "ส่งบิล", "action": {"type": "message", "label": "ส่งบิล", "text": "ส่งบิล"}},
    {"icon_file": "1.jpg", "label": "สรุปยอดเดือนนี้", "action": {"type": "uri", "label": "สรุปยอดเดือนนี้", "uri": f"{settings.public_base_url}/dashboard"}},
    {"icon_file": "2.jpg", "label": "ดูทุกรายการ", "action": {"type": "uri", "label": "ดูทุกรายการ", "uri": f"https://docs.google.com/spreadsheets/d/{settings.sheet_id}/edit"}},
    {"icon_file": "3.jpg", "label": "โฟลเดอร์ใบเสร็จ", "action": {"type": "uri", "label": "โฟลเดอร์ใบเสร็จ", "uri": f"https://drive.google.com/drive/folders/{settings.drive_folder_id}"}},
    {"icon_file": "4.jpg", "label": "วิธีใช้งาน", "action": {"type": "message", "label": "วิธีใช้งาน", "text": "วิธีใช้งาน"}},
    {"icon_file": "5.jpg", "label": "บิลล่าสุดของฉัน", "action": {"type": "postback", "label": "บิลล่าสุดของฉัน", "data": "action=recent_bills"}},
]

WIDTH, HEIGHT = 2500, 1686
TILE_W, TILE_H = WIDTH // 3, HEIGHT // 2


def _icon_data_uri(filename: str) -> str:
    with open(f"{ICON_DIR}/{filename}", "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    return f"data:image/jpeg;base64,{b64}"


def render_image():
    tiles = [{**t, "icon_uri": _icon_data_uri(t["icon_file"])} for t in TILES]
    env = Environment(loader=FileSystemLoader(TEMPLATE_DIR))
    html = env.get_template("richmenu.html").render(tiles=tiles)
    pdf_bytes = HTML(string=html).write_pdf()

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page = doc[0]
    zoom = WIDTH / page.rect.width
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
    pix.save(IMAGE_PATH)
    print(f"saved {IMAGE_PATH} ({pix.width}x{pix.height})")


def create_and_upload():
    headers_json = {"Authorization": f"Bearer {settings.line_channel_access_token}", "Content-Type": "application/json"}

    areas = []
    for i, tile in enumerate(TILES):
        row, col = divmod(i, 3)
        areas.append({
            "bounds": {"x": col * TILE_W, "y": row * TILE_H, "width": TILE_W, "height": TILE_H},
            "action": tile["action"],
        })

    body = {
        "size": {"width": WIDTH, "height": HEIGHT},
        "selected": True,
        "name": "main-menu",
        "chatBarText": "เมนู",
        "areas": areas,
    }

    resp = requests.post("https://api.line.me/v2/bot/richmenu", headers=headers_json, json=body)
    resp.raise_for_status()
    rich_menu_id = resp.json()["richMenuId"]
    print("created richMenuId:", rich_menu_id)

    with open(IMAGE_PATH, "rb") as f:
        img_bytes = f.read()
    resp = requests.post(
        f"https://api-data.line.me/v2/bot/richmenu/{rich_menu_id}/content",
        headers={"Authorization": f"Bearer {settings.line_channel_access_token}", "Content-Type": "image/png"},
        data=img_bytes,
    )
    resp.raise_for_status()
    print("uploaded image")

    resp = requests.post(
        f"https://api.line.me/v2/bot/user/all/richmenu/{rich_menu_id}",
        headers={"Authorization": f"Bearer {settings.line_channel_access_token}"},
    )
    resp.raise_for_status()
    print("set as default for all users")
    return rich_menu_id


if __name__ == "__main__":
    render_image()
    create_and_upload()
