#!/usr/bin/env python3
"""画设计稿、导出标注表、写出票种表，并从 CSV 生成 03-reference/src/poster-data.js。

用法（在 task/ 下）：python tools/gen_design.py

产物（全部 UTF-8 + LF，重跑逐字节一致，脚本不读时钟、不取随机数）：
  02-inputs/ticket_tiers.csv     2 场次 × 3 票种
  02-inputs/设计稿-海报.svg       自绘分层稿，<g id> 分出七个图层
  02-inputs/海报标注.json         包围盒、字号、色值、层叠顺序
  03-reference/src/poster-data.js 页面数据（票种由上面的 CSV 读出）

海报内容全部自拟：音乐节、场地、日期与票务数字均为虚构，不含真实演出与真实票务数据。
"""
import csv
import hashlib
import io
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INPUTS = ROOT / "02-inputs"
REFERENCE_SRC = ROOT / "03-reference" / "src"

FONT_FAMILY = '"Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", sans-serif'

ARTBOARD = {
    "width": 1200,
    "height": 720,
    "unit": "px",
    "scale": "1:1",
    "note": "设计稿用户单位 1:1 CSS px，不缩放，不写响应式",
}

# 七个图层：order 即层叠顺序（1 在最底，7 在最顶），bbox 为画板坐标
LAYERS = [
    {"id": "bg", "name": "背景底色", "order": 1,
     "bbox": {"x": 0, "y": 0, "w": 1200, "h": 720},
     "fill": "#123B4A"},
    {"id": "slash", "name": "斜切色块", "order": 2,
     "bbox": {"x": 520, "y": 0, "w": 680, "h": 720},
     "fill": "#F2B441",
     "points": [[700, 0], [1200, 0], [1200, 720], [520, 720]]},
    {"id": "title", "name": "主标题", "order": 3,
     "bbox": {"x": 72, "y": 132, "w": 560, "h": 208},
     "fontSize": 96, "color": "#FFF4DC"},
    {"id": "subtitle", "name": "副标题", "order": 4,
     "bbox": {"x": 72, "y": 364, "w": 560, "h": 48},
     "fontSize": 26, "color": "#F2B441"},
    {"id": "infobar", "name": "日期地点条", "order": 5,
     "bbox": {"x": 72, "y": 448, "w": 600, "h": 76},
     "fontSize": 22, "fill": "#E4572E", "color": "#FFF4DC"},
    {"id": "tiers", "name": "三行票种表", "order": 6,
     "bbox": {"x": 668, "y": 132, "w": 460, "h": 404},
     "fontSize": 22, "fill": "#0C2B37", "color": "#FFF4DC", "soldOutColor": "#8A9299"},
    {"id": "organizer", "name": "主办方条", "order": 7,
     "bbox": {"x": 0, "y": 648, "w": 1200, "h": 72},
     "fontSize": 20, "fill": "#0C2B37", "color": "#9CC3CF"},
]

TEXTS = {
    "title": "栎夏音乐节",
    "subtitle": "两天两场 · 河滩现场 · 日落开唱",
    "organizerLeft": "主办：栎夏音乐节组委会（虚构）",
    "organizerRight": "本页票务数字为自拟演示数据",
}

SESSIONS = [
    {"id": "day1", "label": "首日场", "titleTag": "首日场 · DAY ONE",
     "dateVenue": "2027年7月17日 16:00 开场 · 栎夏河滩公园北岸草坪"},
    {"id": "day2", "label": "次日场", "titleTag": "次日场 · DAY TWO",
     "dateVenue": "2027年7月18日 15:30 开场 · 栎夏河滩公园南岸栈桥"},
]

# session, tier, price_yuan, quota, sold —— 自拟演示数字
TIER_ROWS = [
    ("day1", "早鸟票", 280, 200, 200),
    ("day1", "预售票", 380, 500, 431),
    ("day1", "现场票", 480, 300, 187),
    ("day2", "早鸟票", 280, 200, 164),
    ("day2", "预售票", 380, 500, 500),
    ("day2", "现场票", 480, 300, 96),
]

CSV_FIELDS = ["session", "tier", "price_yuan", "quota", "sold"]

# 票种表卡片内的排版（与 assets/poster.css 一致，设计稿按同一套数画）
TIERS_PAD_X = 24
TIERS_PAD_TOP = 24
TIERS_ROW_H = 92
TIERS_ROW_GAP = 12
TIERS_FOOTER_GAP = 16
TIERS_FOOTER_H = 44
TIERS_PAD_BOTTOM = 20
TIERS_ROW_PAD_X = 20
TIERS_NAME_EM = 1.2
TITLE_TAG_PX = 36


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_csv() -> str:
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(CSV_FIELDS)
    writer.writerows(TIER_ROWS)
    return buf.getvalue()


def read_tiers(csv_text: str) -> list:
    """从 CSV 文本读出票种行，数字转 int。"""
    rows = []
    for raw in csv.DictReader(io.StringIO(csv_text)):
        rows.append({
            "session": raw["session"],
            "tier": raw["tier"],
            "priceYuan": int(raw["price_yuan"]),
            "quota": int(raw["quota"]),
            "sold": int(raw["sold"]),
        })
    return rows


def build_sessions(tier_rows: list) -> list:
    sessions = []
    for meta in SESSIONS:
        tiers = []
        for row in tier_rows:
            if row["session"] != meta["id"]:
                continue
            tiers.append({
                "tier": row["tier"],
                "priceYuan": row["priceYuan"],
                "quota": row["quota"],
                "sold": row["sold"],
                "remaining": row["quota"] - row["sold"],
            })
        sessions.append({
            "id": meta["id"],
            "label": meta["label"],
            "titleTag": meta["titleTag"],
            "dateVenue": meta["dateVenue"],
            "tiers": tiers,
            "totalRemaining": sum(t["remaining"] for t in tiers),
        })
    return sessions


def layer_by_id(layer_id: str) -> dict:
    for layer in LAYERS:
        if layer["id"] == layer_id:
            return layer
    raise KeyError(layer_id)


def baseline(top: float, font_size: float, line_height: float) -> float:
    """行框顶边 → 基线，按 Microsoft YaHei 的 ascent 1.0586em / descent 0.2617em 估算。"""
    return round(top + (line_height - 1.32 * font_size) / 2 + 1.0586 * font_size, 2)


def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build_svg(sessions: list) -> str:
    first = sessions[0]
    title = layer_by_id("title")["bbox"]
    subtitle = layer_by_id("subtitle")["bbox"]
    infobar = layer_by_id("infobar")["bbox"]
    tiers = layer_by_id("tiers")["bbox"]
    organizer = layer_by_id("organizer")["bbox"]

    title_fs = layer_by_id("title")["fontSize"]
    title_main_lh = 1.15 * title_fs
    title_tag_fs = float(TITLE_TAG_PX)
    title_tag_lh = 1.4 * title_tag_fs
    title_top = title["y"] + (title["h"] - title_main_lh - title_tag_lh) / 2

    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="720" viewBox="0 0 1200 720">',
        '  <title>栎夏音乐节海报设计稿（虚构，自绘分层稿）</title>',
        '  <desc>由 tools/gen_design.py 生成；七个图层按 data-order 由底到顶叠放；内容自拟，不含真实演出与真实票务数据。</desc>',
    ]

    # 1 背景底色
    out.append('  <g id="bg" data-name="背景底色" data-order="1">')
    out.append('    <rect x="0" y="0" width="1200" height="720" fill="#123B4A"/>')
    out.append('  </g>')

    # 2 斜切色块
    points = " ".join(f"{x},{y}" for x, y in layer_by_id("slash")["points"])
    out.append('  <g id="slash" data-name="斜切色块" data-order="2">')
    out.append(f'    <polygon points="{points}" fill="#F2B441"/>')
    out.append('  </g>')

    # 3 主标题（两行，第二行随场次变）
    out.append(f'  <g id="title" data-name="主标题" data-order="3" font-family=\'{FONT_FAMILY}\' fill="#FFF4DC">')
    out.append(f'    <text x="{title["x"]}" y="{baseline(title_top, title_fs, title_main_lh)}" font-size="{title_fs}" font-weight="700">{esc(TEXTS["title"])}</text>')
    out.append(f'    <text x="{title["x"]}" y="{baseline(title_top + title_main_lh, title_tag_fs, title_tag_lh)}" font-size="{title_tag_fs}">{esc(first["titleTag"])}</text>')
    out.append('  </g>')

    # 4 副标题
    subtitle_fs = layer_by_id("subtitle")["fontSize"]
    out.append(f'  <g id="subtitle" data-name="副标题" data-order="4" font-family=\'{FONT_FAMILY}\' fill="#F2B441">')
    out.append(f'    <text x="{subtitle["x"]}" y="{baseline(subtitle["y"], subtitle_fs, subtitle["h"])}" font-size="{subtitle_fs}">{esc(TEXTS["subtitle"])}</text>')
    out.append('  </g>')

    # 5 日期地点条
    infobar_fs = layer_by_id("infobar")["fontSize"]
    out.append('  <g id="infobar" data-name="日期地点条" data-order="5">')
    out.append(f'    <rect x="{infobar["x"]}" y="{infobar["y"]}" width="{infobar["w"]}" height="{infobar["h"]}" fill="#E4572E"/>')
    out.append(f'    <text x="{infobar["x"] + 24}" y="{baseline(infobar["y"], infobar_fs, infobar["h"])}" font-family=\'{FONT_FAMILY}\' font-size="{infobar_fs}" font-weight="700" fill="#FFF4DC">{esc(first["dateVenue"])}</text>')
    out.append('  </g>')

    # 6 三行票种表
    tiers_fs = layer_by_id("tiers")["fontSize"]
    name_fs = round(tiers_fs * TIERS_NAME_EM, 2)
    left = tiers["x"] + TIERS_PAD_X
    right = tiers["x"] + tiers["w"] - TIERS_PAD_X
    row_top = tiers["y"] + TIERS_PAD_TOP
    out.append('  <g id="tiers" data-name="三行票种表" data-order="6">')
    out.append(f'    <rect x="{tiers["x"]}" y="{tiers["y"]}" width="{tiers["w"]}" height="{tiers["h"]}" fill="#0C2B37"/>')
    for row in first["tiers"]:
        sold_out = row["remaining"] == 0
        color = layer_by_id("tiers")["soldOutColor"] if sold_out else layer_by_id("tiers")["color"]
        name_y = baseline(row_top, name_fs, TIERS_ROW_H)
        small_y = baseline(row_top, tiers_fs, TIERS_ROW_H)
        left_text = "售罄" if sold_out else f"余票 {row['remaining']} 张"
        out.append(f'    <g class="tier-row" data-tier="{esc(row["tier"])}" data-remaining="{row["remaining"]}" fill="{color}" font-family=\'{FONT_FAMILY}\'>')
        out.append(f'      <text x="{left + TIERS_ROW_PAD_X}" y="{name_y}" font-size="{name_fs}" font-weight="700">{esc(row["tier"])}</text>')
        out.append(f'      <text x="{right - TIERS_ROW_PAD_X - 132}" y="{name_y}" font-size="{name_fs}" font-weight="700" text-anchor="end">¥{row["priceYuan"]}</text>')
        out.append(f'      <text x="{right - TIERS_ROW_PAD_X}" y="{small_y}" font-size="{tiers_fs}" text-anchor="end">{esc(left_text)}</text>')
        out.append('    </g>')
        row_top += TIERS_ROW_H + TIERS_ROW_GAP
    footer_top = row_top - TIERS_ROW_GAP + TIERS_FOOTER_GAP
    footer_y = baseline(footer_top, tiers_fs, TIERS_FOOTER_H)
    out.append(f'    <text x="{left + TIERS_ROW_PAD_X}" y="{footer_y}" font-family=\'{FONT_FAMILY}\' font-size="{tiers_fs}" fill="#FFF4DC">合计余票</text>')
    out.append(f'    <text x="{right - TIERS_ROW_PAD_X}" y="{footer_y}" font-family=\'{FONT_FAMILY}\' font-size="{tiers_fs}" font-weight="700" fill="#FFF4DC" text-anchor="end">{first["totalRemaining"]} 张</text>')
    out.append('  </g>')

    # 7 主办方条
    organizer_fs = layer_by_id("organizer")["fontSize"]
    organizer_y = baseline(organizer["y"], organizer_fs, organizer["h"])
    out.append('  <g id="organizer" data-name="主办方条" data-order="7">')
    out.append(f'    <rect x="{organizer["x"]}" y="{organizer["y"]}" width="{organizer["w"]}" height="{organizer["h"]}" fill="#0C2B37"/>')
    out.append(f'    <text x="72" y="{organizer_y}" font-family=\'{FONT_FAMILY}\' font-size="{organizer_fs}" fill="#9CC3CF">{esc(TEXTS["organizerLeft"])}</text>')
    out.append(f'    <text x="1128" y="{organizer_y}" font-family=\'{FONT_FAMILY}\' font-size="{organizer_fs}" fill="#9CC3CF" text-anchor="end">{esc(TEXTS["organizerRight"])}</text>')
    out.append('  </g>')

    out.append('</svg>')
    return "\n".join(out) + "\n"


def build_annotation() -> str:
    doc = {
        "artboard": ARTBOARD,
        "fontFamily": FONT_FAMILY,
        "layers": LAYERS,
    }
    return json.dumps(doc, ensure_ascii=False, indent=2) + "\n"


def build_poster_data(sessions: list) -> str:
    data = {
        "artboard": ARTBOARD,
        "fontFamily": FONT_FAMILY,
        "layers": LAYERS,
        "texts": TEXTS,
        "sessions": sessions,
    }
    body = json.dumps(data, ensure_ascii=False, indent=2)
    header = (
        "/* 栎夏音乐节海报数据（虚构）。由 tools/gen_design.py 生成，请勿手改。\n"
        "   票种读自 02-inputs/ticket_tiers.csv；图层标注与 02-inputs/海报标注.json 同源。 */\n"
    )
    return header + "window.POSTER_DATA = " + body + ";\n"


def main() -> None:
    csv_text = build_csv()
    csv_path = INPUTS / "ticket_tiers.csv"
    write_text(csv_path, csv_text)

    sessions = build_sessions(read_tiers(csv_path.read_text(encoding="utf-8")))

    products = [
        (INPUTS / "设计稿-海报.svg", build_svg(sessions)),
        (INPUTS / "海报标注.json", build_annotation()),
        (REFERENCE_SRC / "poster-data.js", build_poster_data(sessions)),
    ]
    for path, text in products:
        write_text(path, text)

    for path in [csv_path] + [p for p, _ in products]:
        print(f"{path.relative_to(ROOT).as_posix()}  {path.stat().st_size} bytes  sha256={sha256_of(path)}")


if __name__ == "__main__":
    main()
