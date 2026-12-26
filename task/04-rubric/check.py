#!/usr/bin/env python3
"""验收判定：在 task/ 下执行 python 04-rubric/check.py。

结构断言 S1–S7（目录与文件、R1–R8 与 rubric 互相覆盖、rubric 三组条数、授权登记、选题一致、
生成脚本重跑逐字节一致、设计稿图层与标注表一致）先打印，
再用无头 Chromium 在四种环境里各开一次页面：
  file:// 1200x720、file:// 1440x900、本地服务 1200x720、本地服务 1440x900
每条判据（V1–V3、F1–F4、Q1–Q3）在每个适用环境各断言一次，逐条打印 pass/fail 与实测值；
全部通过时退出码 0。V1 只在 1440x900 的两种打开方式下判定。
Q1 与 Q3 还会把页面与设计稿 SVG（同一个浏览器里 1:1 打开）逐项比对：票价列右缘、
文字框（x、y、宽、高）、票种表分隔线条数、合计余票数字字号。
需要 Python 3 与 Playwright（Chromium）。本地服务由本脚本在进程内起一个静态服务，等价于
python -m http.server 4173 --directory 03-reference，端口不写进输出。
"""
import csv
import functools
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import xml.etree.ElementTree as ET
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

# 重定向或管道输出时固定 UTF-8 + LF：证据文件就是原始字节，换控制台编码也一样。
try:
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
except Exception:
    pass

TASK = Path(__file__).resolve().parent.parent
REPO = TASK.parent
INPUTS = TASK / "02-inputs"
REFERENCE = TASK / "03-reference"

VIEWPORTS = [(1200, 720), (1440, 900)]
MODES = ["file", "http"]
EPS = 0.5
GRAY_SPREAD = 20
# 设计稿文字的墨迹框按 Microsoft YaHei 的 ascent / descent 估算（与 tools/gen_design.py 的 baseline() 同一套数）
FONT_ASCENT = 1.0586
FONT_DESCENT = 0.2617
# 标注表给的是图层基准字号；票种名与票价是 1.2em，主标题第二行是 0.375em
DERIVED_EM = (1.2, 0.375)

CRITERIA = [
    ("V1", "工具条与画板同屏可见"),
    ("V2", "文字图层完全落在画板内"),
    ("V3", "售罄行置灰并标「售罄」"),
    ("F1", "场次联动"),
    ("F2", "辅助线开关"),
    ("F3", "票种表由数据文件渲染"),
    ("F4", "两种打开方式都跑通"),
    ("Q1", "画板与图层包围盒对齐"),
    ("Q2", "余票与合计余票"),
    ("Q3", "层叠顺序、字号与色值"),
]

STRUCTURAL = [
    ("S1", "四个目录与文件清单齐全"),
    ("S2", "R1–R8 与 rubric 条目互相覆盖"),
    ("S3", "rubric 三组条数与字段齐全"),
    ("S4", "来源与授权逐文件登记"),
    ("S5", "需求原文选题段与页面标题一致"),
    ("S6", "生成脚本重跑产物逐字节一致"),
    ("S7", "设计稿七个图层与标注表一致"),
]

REQUIRED_FILES = [
    "01-brief/需求原文.md",
    "02-inputs/设计稿-海报.svg",
    "02-inputs/海报标注.json",
    "02-inputs/ticket_tiers.csv",
    "03-reference/index.html",
    "03-reference/src/poster-data.js",
    "03-reference/assets/poster.css",
    "03-reference/assets/poster.js",
    "03-reference/README.md",
    "04-rubric/rubric.md",
    "04-rubric/check.py",
    "05-licenses/来源与授权.md",
    "tools/gen_design.py",
]

# tools/gen_design.py 的四个产物：S6 在临时副本里重跑脚本，逐字节比对
GENERATED = [
    "02-inputs/ticket_tiers.csv",
    "02-inputs/设计稿-海报.svg",
    "02-inputs/海报标注.json",
    "03-reference/src/poster-data.js",
]

SNAP_JS = r"""() => {
  const ab = document.getElementById('artboard');
  const tb = document.getElementById('toolbar');
  const ar = ab.getBoundingClientRect();
  const box = (r) => ({x: r.left - ar.left, y: r.top - ar.top, w: r.width, h: r.height});
  const view = (r) => ({x: r.left, y: r.top, w: r.width, h: r.height});
  const shown = (el) => {
    const cs = getComputedStyle(el);
    return {display: cs.display, visibility: cs.visibility, opacity: cs.opacity};
  };
  const hit = (x, y) => {
    const e = document.elementFromPoint(x, y);
    return !e ? 'none' : tb.contains(e) ? 'toolbar' : ab.contains(e) ? 'artboard' : 'other';
  };
  const layers = [...ab.querySelectorAll('.layer')].map((el) => {
    const cs = getComputedStyle(el);
    const poly = el.querySelector('polygon');
    return {
      id: el.dataset.layerId, name: el.dataset.layerName, rect: box(el.getBoundingClientRect()),
      zIndex: cs.zIndex, fontSize: cs.fontSize, color: cs.color,
      fill: poly ? getComputedStyle(poly).fill : cs.backgroundColor,
      background: cs.backgroundColor,
      polyRect: poly ? box(poly.getBoundingClientRect()) : null,
      pointerEvents: cs.pointerEvents, transform: cs.transform,
    };
  });
  const texts = [];
  const walk = document.createTreeWalker(ab, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    if (!n.nodeValue.trim()) continue;
    const layer = n.parentElement.closest('.layer');
    if (!layer) continue;
    const row = n.parentElement.closest('.tier-row');
    const range = document.createRange();
    range.selectNodeContents(n);
    const cs = getComputedStyle(n.parentElement);
    texts.push({
      layer: layer.dataset.layerId, text: n.nodeValue.trim(),
      norm: n.nodeValue.replace(/\s+/g, ''), cls: n.parentElement.className,
      tier: row ? row.dataset.tier : null,
      rects: [...range.getClientRects()].map(box), layerRect: box(layer.getBoundingClientRect()),
      fontSize: cs.fontSize, letterSpacing: cs.letterSpacing,
    });
  }
  const rows = [...ab.querySelectorAll('.tier-row')].map((el) => ({
    tier: el.dataset.tier, remaining: Number(el.dataset.remaining), className: el.className,
    color: getComputedStyle(el).color,
    price: el.querySelector('.tier-row__price').textContent,
    left: el.querySelector('.tier-row__left').textContent,
    priceRect: box(el.querySelector('.tier-row__price').getBoundingClientRect()),
  }));
  const tiers = ab.querySelector('.layer--tiers');
  const separators = tiers ? [...tiers.querySelectorAll('*')].filter((el) => {
    const cs = getComputedStyle(el);
    return parseFloat(cs.borderTopWidth) > 0 || parseFloat(cs.borderBottomWidth) > 0 || el.tagName === 'HR';
  }).length : -1;
  const guides = ab.querySelector('#guides');
  const de = document.documentElement;
  return {
    title: document.title,
    viewport: {w: innerWidth, h: innerHeight},
    artboard: Object.assign(view(ar), shown(ab), {
      transform: getComputedStyle(ab).transform, fontFamily: getComputedStyle(ab).fontFamily,
    }),
    toolbar: Object.assign(view(tb.getBoundingClientRect()), shown(tb), {
      hit: hit(tb.getBoundingClientRect().left + tb.getBoundingClientRect().width / 2,
               tb.getBoundingClientRect().top + tb.getBoundingClientRect().height / 2),
    }),
    artboardHit: hit(ar.left + ar.width / 2, ar.top + ar.height / 2),
    scroll: {sw: de.scrollWidth, cw: de.clientWidth, sh: de.scrollHeight, ch: de.clientHeight},
    bitmaps: document.querySelectorAll('img, image, canvas, video, picture').length,
    bgImages: [...document.querySelectorAll('*')].filter((el) => getComputedStyle(el).backgroundImage !== 'none').length,
    layers, texts, rows, separators,
    titleTag: document.getElementById('title-tag').textContent,
    dateVenue: document.getElementById('date-venue').textContent,
    total: document.getElementById('total-remaining').textContent,
    totalFontSize: getComputedStyle(document.getElementById('total-remaining')).fontSize,
    guides: {
      display: getComputedStyle(guides).display,
      boxes: [...ab.querySelectorAll('.guide-box')].map((el) => ({
        id: el.dataset.layerId, name: el.querySelector('.guide-box__name').textContent,
        rect: box(el.getBoundingClientRect()), rendered: el.getClientRects().length > 0,
      })),
    },
    data: window.POSTER_DATA,
    scripts: [...document.scripts].map((s) => s.getAttribute('src')),
    icon: (() => { const l = document.querySelector('link[rel="icon"]'); return l ? l.getAttribute('href') : null; })(),
  };
}"""

# 重叠图层对的实测遮挡顺序：临时打开图层容器的 pointer-events，在交集中心读出叠放次序，随后原样恢复。
PROBE_JS = r"""() => {
  const ab = document.getElementById('artboard');
  const layers = [...ab.querySelectorAll('.layer')];
  const touched = [...ab.querySelectorAll('.layer, .layer *')];
  const saved = touched.map((n) => n.style.pointerEvents);
  touched.forEach((n) => { n.style.pointerEvents = 'auto'; });
  window.scrollTo(0, document.documentElement.scrollHeight);
  const rects = layers.map((l) => l.getBoundingClientRect());
  const pairs = [];
  let missed = 0;
  try {
    for (let i = 0; i < layers.length; i++) {
      for (let j = i + 1; j < layers.length; j++) {
        const a = rects[i], b = rects[j];
        const x0 = Math.max(a.left, b.left), x1 = Math.min(a.right, b.right);
        const y0 = Math.max(a.top, b.top), y1 = Math.min(a.bottom, b.bottom);
        if (x1 - x0 <= 0 || y1 - y0 <= 0) continue;
        const stack = document.elementsFromPoint((x0 + x1) / 2, (y0 + y1) / 2)
          .map((e) => e.closest('.layer')).filter(Boolean).map((l) => l.dataset.layerId);
        const first = stack.indexOf(layers[i].dataset.layerId);
        const second = stack.indexOf(layers[j].dataset.layerId);
        if (first < 0 || second < 0) { missed += 1; continue; }
        pairs.push({
          a: layers[i].dataset.layerId, b: layers[j].dataset.layerId,
          top: first < second ? layers[i].dataset.layerId : layers[j].dataset.layerId,
        });
      }
    }
  } finally {
    touched.forEach((n, k) => { n.style.pointerEvents = saved[k]; });
  }
  return {pairs, missed};
}"""

# 设计稿 SVG 在同一个浏览器里 1:1 打开后读出的文字实测值：图层、票种行、锚点、字号、字距、
# 文字宽度（getComputedTextLength）与墨迹框上沿（getBBox），外加 <line> 条数与三行票价的右缘 x。
DESIGN_JS = r"""() => {
  const texts = [...document.querySelectorAll('text')].map((t) => {
    const group = t.closest('g[id]');
    const row = t.closest('g.tier-row');
    const box = t.getBBox();
    const cs = getComputedStyle(t);
    return {
      layer: group ? group.id : null,
      tier: row ? row.getAttribute('data-tier') : null,
      text: t.textContent.replace(/\s+/g, ''),
      anchor: t.getAttribute('text-anchor') === 'end' ? 'end' : 'start',
      x: parseFloat(t.getAttribute('x') || '0'),
      fontSize: cs.fontSize, letterSpacing: cs.letterSpacing,
      width: t.getComputedTextLength(), top: box.y, height: box.height,
    };
  });
  const priceX = [...new Set(texts.filter((t) => t.text.startsWith('¥')).map((t) => t.x))];
  return {texts, lines: document.querySelectorAll('line').length, priceX};
}"""


def read_text(path):
    return path.read_text(encoding="utf-8")


def hex_color(css):
    """'rgb(18, 59, 74)' -> '#123B4A'"""
    return "#" + "".join(f"{int(round(float(n))):02X}" for n in re.findall(r"[\d.]+", css)[:3])


def spread(hex_value):
    channels = [int(hex_value[i:i + 2], 16) for i in (1, 3, 5)]
    return max(channels) - min(channels)


def load_expectations():
    annotation = json.loads(read_text(INPUTS / "海报标注.json"))
    with open(INPUTS / "ticket_tiers.csv", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames or [])
        rows = list(reader)
    sessions = {}
    for row in rows:
        left = int(row["quota"]) - int(row["sold"])
        entry = sessions.setdefault(row["session"], {"rows": [], "total": 0})
        # 每行：(票种, 票价, 余票, 余票文字)
        entry["rows"].append((row["tier"], row["price_yuan"], left, "售罄" if left == 0 else f"余票 {left} 张"))
        entry["total"] += left
    return {
        "annotation": annotation,
        "csv_fields": fields,
        "csv_rows": rows,
        "csv_sessions": sessions,
        "html": read_text(REFERENCE / "index.html"),
        "js": read_text(REFERENCE / "assets" / "poster.js"),
        "css": read_text(REFERENCE / "assets" / "poster.css"),
        "readme": read_text(REFERENCE / "README.md"),
        "brief": read_text(TASK / "01-brief" / "需求原文.md"),
        "rubric": read_text(TASK / "04-rubric" / "rubric.md"),
        "licenses": read_text(TASK / "05-licenses" / "来源与授权.md"),
    }


def parse_rubric(text):
    items, group, current = {}, None, None
    for line in text.splitlines():
        if line.startswith("## "):
            group = line[3:].strip()
        elif line.startswith("### "):
            cid, _, title = line[4:].strip().partition(" ")
            current = {"id": cid, "title": title, "group": group, "needs": [], "method": False, "line": False}
            items[cid] = current
        elif current and line.startswith("- 对应需求："):
            current["needs"] = re.findall(r"R\d", line)
        elif current and line.startswith("- 判定方法："):
            current["method"] = True
        elif current and line.startswith("- 达标线："):
            current["line"] = True
    return items


def check_generator():
    """S6：在临时副本里重跑 tools/gen_design.py，四个产物与仓库逐字节一致（不写仓库）。"""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "task"
        try:
            shutil.copytree(TASK, work)
            with open(Path(tmp) / "gen.log", "wb") as sink:
                code = subprocess.run([sys.executable, "tools/gen_design.py"], cwd=str(work),
                                      stdout=sink, stderr=sink).returncode
        except OSError:
            return False, "临时副本里没能运行 tools/gen_design.py"
        if code != 0:
            return False, f"临时副本里 tools/gen_design.py 退出码 {code}"
        changed = [rel for rel in GENERATED
                   if not (TASK / rel).is_file() or (work / rel).read_bytes() != (TASK / rel).read_bytes()]
    detail = (f"临时副本重跑 tools/gen_design.py，{len(GENERATED)} 个产物里 "
              f"{len(GENERATED) - len(changed)} 个与仓库逐字节一致")
    return not changed, detail + (f"，不一致 {changed}" if changed else "")


def check_design(annotation):
    """S7：设计稿 SVG 的七个 <g> 图层与标注表逐项一致（画板、id、名称、层叠顺序、几何、填充色、字号、基线、字段齐全）。"""
    path = INPUTS / "设计稿-海报.svg"
    if not path.is_file():
        return False, "设计稿文件不存在"
    try:
        root = ET.fromstring(path.read_bytes())
    except ET.ParseError:
        return False, "设计稿不是合法的 XML"
    ns = "{http://www.w3.org/2000/svg}"
    board = annotation["artboard"]
    layers = annotation["layers"]
    groups = [node for node in root if node.tag == ns + "g"]
    parents = {child: parent for parent in root.iter() for child in parent}
    bad = []
    if (root.get("width"), root.get("height"), root.get("viewBox")) != (
            str(board["width"]), str(board["height"]), f"0 0 {board['width']} {board['height']}"):
        bad.append("画板尺寸或 viewBox 与标注表不符")
    if len(groups) != len(layers):
        bad.append(f"图层组 {len(groups)} 个，标注表 {len(layers)} 个")

    def num(node, key):
        return float(node.get(key) or 0)

    def fill_of(node):
        """图形或文字的填充色：自身没有就往上找最近的祖先（<g> 或票种行 <g>）。"""
        while node is not None:
            value = node.get("fill")
            if value:
                return value.strip().upper()
            node = parents.get(node)
        return ""

    def row_of(node):
        while node is not None:
            if node.get("class") == "tier-row":
                return node
            node = parents.get(node)
        return None

    for group, layer in zip(groups, layers):
        lid = layer["id"]
        if (group.get("id"), group.get("data-name"), group.get("data-order")) != (
                lid, layer["name"], str(layer["order"])):
            bad.append(f"{lid} 的 id、名称或层叠顺序与标注表不符")
            continue
        bbox = layer["bbox"]
        rects = list(group.iter(ns + "rect"))
        polys = list(group.iter(ns + "polygon"))
        texts = list(group.iter(ns + "text"))
        if not (rects or polys or texts):
            bad.append(f"{lid} 图层组为空")
        for rect in rects:
            got = [num(rect, key) for key in ("x", "y", "width", "height")]
            want = [bbox["x"], bbox["y"], bbox["w"], bbox["h"]]
            if max(abs(a - b) for a, b in zip(got, want)) > 1:
                bad.append(f"{lid} 的矩形与包围盒不符")
            if "fill" in layer and fill_of(rect) != layer["fill"].upper():
                bad.append(f"{lid} 的矩形填充色 {fill_of(rect) or '无'} 与标注表 {layer['fill']} 不符")
        for poly in polys:
            got = [tuple(float(v) for v in point.split(",")) for point in (poly.get("points") or "").split()]
            want = [tuple(float(v) for v in point) for point in layer.get("points", [])]
            if got != want:
                bad.append(f"{lid} 的多边形顶点与标注表不符")
            if "fill" in layer and fill_of(poly) != layer["fill"].upper():
                bad.append(f"{lid} 的多边形填充色 {fill_of(poly) or '无'} 与标注表 {layer['fill']} 不符")
        sizes = set()
        for text in texts:
            x, y = num(text, "x"), num(text, "y")
            if not (bbox["x"] - 1 <= x <= bbox["x"] + bbox["w"] + 1
                    and bbox["y"] - 1 <= y <= bbox["y"] + bbox["h"] + 1):
                bad.append(f"{lid} 的文字起点超出包围盒")
            size = num(text, "font-size")
            sizes.add(size)
            top, bottom = y - FONT_ASCENT * size, y + FONT_DESCENT * size
            if top < bbox["y"] - 1 or bottom > bbox["y"] + bbox["h"] + 1:
                bad.append(f"{lid} 的文字墨迹框 {top:.2f}–{bottom:.2f} 超出标注表包围盒 "
                           f"{bbox['y']}–{bbox['y'] + bbox['h']}")
            if "color" in layer:
                row = row_of(text)
                want = layer.get("soldOutColor") if (row is not None and row.get("data-remaining") == "0") \
                    else layer["color"]
                if fill_of(text) != want.upper():
                    bad.append(f"{lid} 的文字「{text.text}」填充色 {fill_of(text) or '无'} 与标注表 {want} 不符")
        if texts and not ("fontSize" in layer and "color" in layer):
            bad.append(f"{lid} 有文字但标注表缺 fontSize 或 color")
        elif texts:
            fs = float(layer["fontSize"])
            allowed = {fs} | {round(fs * k, 2) for k in DERIVED_EM}
            if fs not in sizes:
                bad.append(f"{lid} 的文字字号 {sorted(sizes)} 里没有标注表字号 {fs}")
            extra = sorted(sizes - allowed)
            if extra:
                bad.append(f"{lid} 的文字字号 {extra} 不是标注表字号 {fs} 或其派生字号（1.2em／0.375em）")
            if sizes == {fs}:
                want_y = round(bbox["y"] + (bbox["h"] - 1.32 * fs) / 2 + FONT_ASCENT * fs, 2)
                for text in texts:
                    if abs(num(text, "y") - want_y) > 0.5:
                        bad.append(f"{lid} 的文字基线 {num(text, 'y')} 与标注表居中基线 {want_y} 不符")
        if (rects or polys) and "fill" not in layer:
            bad.append(f"{lid} 有图形但标注表缺 fill")
        if polys and "points" not in layer:
            bad.append(f"{lid} 有多边形但标注表缺 points")
    head = (f"设计稿 {len(groups)} 个 <g> 图层、标注表 {len(layers)} 个图层，"
            f"画板 {root.get('width')}×{root.get('height')}")
    if bad:
        return False, head + f"；异常 {bad}"
    return True, head + "；id、名称、层叠顺序、矩形、多边形、填充色、字号、文字起点、基线与字段逐项一致"


def check_structure(expect, page_title):
    """S1–S5：核对交付物本身。返回 [(id, ok, detail)]。"""
    out = []

    missing = [rel for rel in REQUIRED_FILES if not (TASK / rel).is_file()]
    missing += [rel for rel in ("README.md", ".gitattributes") if not (REPO / rel).is_file()]
    total = len(REQUIRED_FILES) + 2
    out.append(("S1", not missing, f"{total - len(missing)}/{total} 个文件存在" + (f"，缺 {missing}" if missing else "")))

    items = parse_rubric(expect["rubric"])
    want = {f"R{i}" for i in range(1, 9)}
    brief_needs = set(re.findall(r"^-\s+(R\d)\s", expect["brief"], re.M))
    covered = {need for item in items.values() for need in item["needs"]}
    ok = brief_needs == want and covered == want and all(item["needs"] for item in items.values())
    with_needs = sum(1 for item in items.values() if item["needs"])
    out.append(("S2", ok, f"需求原文 {len(brief_needs)} 条（应 R1–R8），rubric {len(items)} 条判据里 "
                          f"{with_needs} 条有对应需求，覆盖 {'、'.join(sorted(covered, key=lambda r: int(r[1:])))}"))

    counts = {name: sum(1 for item in items.values() if item["group"] == name) for name in ("视觉", "功能", "定量")}
    ok = (counts == {"视觉": 3, "功能": 4, "定量": 3}
          and all(item["method"] and item["line"] for item in items.values())
          and set(items) == {cid for cid, _ in CRITERIA})
    with_method = sum(1 for item in items.values() if item["method"])
    with_line = sum(1 for item in items.values() if item["line"])
    out.append(("S3", ok, f"视觉 {counts['视觉']} / 功能 {counts['功能']} / 定量 {counts['定量']}，"
                          f"共 {len(items)} 条，有判定方法 {with_method} 条、有达标线 {with_line} 条，"
                          f"check.py 断言 {len(CRITERIA)} 条"))

    files = sorted(p for name in ("02-inputs", "03-reference") for p in (TASK / name).rglob("*") if p.is_file())
    unregistered = [p.relative_to(TASK).as_posix() for p in files
                    if p.relative_to(TASK).as_posix() not in expect["licenses"]]
    words = [word for word in ("训练", "评测", "改写") if word not in expect["licenses"]]
    out.append(("S4", not unregistered and not words,
                f"02-inputs 与 03-reference 共 {len(files)} 个文件，{len(files) - len(unregistered)} 个有登记条目"
                + (f"，缺 {unregistered}" if unregistered else "")
                + f"；许可口径关键词（训练／评测／改写）缺 {words or '无'}"))

    match = re.search(r"场景：(.+?)\s+题型：(.+?)\s+难度：(.+?)\s*$", expect["brief"], re.M)
    brief_tokens = [match.group(i).strip() for i in (1, 2, 3)] if match else None
    title_tokens = [part.strip() for part in page_title.split("｜")[0].split(" · ")] if page_title else []
    ok = brief_tokens is not None and len(title_tokens) == 3 and brief_tokens == title_tokens
    self_made = "自拟委托" in expect["brief"]
    shown = " / ".join(brief_tokens) if brief_tokens else "未找到选题段"
    out.append(("S5", ok and self_made,
                f"场景={shown}；页面标题={' / '.join(title_tokens) if title_tokens else '未取得'}；"
                f"需求原文写明自拟委托={'是' if self_made else '否'}"))

    out.append(("S6", *check_generator()))
    out.append(("S7", *check_design(expect["annotation"])))

    return out


def overflow(rect, outer):
    """rect 超出 outer 的最大边距（完全在内为 0）。"""
    return max(0.0, outer["x"] - rect["x"], outer["y"] - rect["y"],
               rect["x"] + rect["w"] - outer["x"] - outer["w"],
               rect["y"] + rect["h"] - outer["y"] - outer["h"])


def within(rect, outer, tolerance):
    return overflow(rect, outer) <= tolerance


def rendered(node):
    return node["display"] != "none" and node["visibility"] == "visible" and float(node["opacity"]) == 1.0


def union(a, b):
    left, top = min(a["x"], b["x"]), min(a["y"], b["y"])
    return {"x": left, "y": top,
            "w": max(a["x"] + a["w"], b["x"] + b["w"]) - left,
            "h": max(a["y"] + a["h"], b["y"] + b["h"]) - top}


def page_text_boxes(snap):
    """页面的文字节点整理成 {（图层, 票种行, 内容）: 文字框}；合计余票右端的「数字」+「 张」两段合并成一个框。"""
    boxes, pending = {}, None
    for text in snap["texts"]:
        for rect in text["rects"]:
            if text["cls"] == "tiers__total-num":
                pending = {"text": text["norm"], "rect": rect, "fontSize": text["fontSize"],
                           "letterSpacing": text["letterSpacing"]}
                continue
            if text["cls"] == "tiers__total-unit" and pending is not None:
                key = (text["layer"], text["tier"], pending["text"] + text["norm"])
                entry = {"rect": union(pending["rect"], rect), "fontSize": pending["fontSize"],
                         "letterSpacing": pending["letterSpacing"]}
                pending = None
            else:
                key = (text["layer"], text["tier"], text["norm"])
                entry = {"rect": rect, "fontSize": text["fontSize"], "letterSpacing": text["letterSpacing"]}
            if key in boxes:
                entry["rect"] = union(boxes[key]["rect"], entry["rect"])
            boxes[key] = entry
    return boxes


def compare_design(snaps, design):
    """页面 ↔ 设计稿：票价列右缘、文字框（x、y、宽、高、字号、字距）、票种表分隔线条数。

    设计稿只画了首日场，所以首个快照（首日场）要求设计稿的每个文字都能在页面里找到对应文字框；
    第二个快照只比对内容对得上的文字。返回 (是否一致, 摘要, 异常列表)。
    """
    if design is None:
        return False, "设计稿未能测量，比对未执行", ["设计稿未能测量"]
    bad = []
    price_x = design["priceX"]
    if len(price_x) == 1:
        worst = 0.0
        for snap in snaps:
            for row in snap["rows"]:
                right = row["priceRect"]["x"] + row["priceRect"]["w"]
                delta = abs(right - price_x[0])
                worst = max(worst, delta)
                if delta > 1:
                    bad.append(f"{row['tier']} 票价右缘 {right:.2f} 与设计稿 x={price_x[0]:g} 差 {delta:.2f}px")
        price_note = f"三行票价右缘与设计稿 x={price_x[0]:g} 最大偏差 {worst:.2f}px"
    else:
        bad.append(f"设计稿三行票价右缘 x 不唯一 {price_x}")
        price_note = "设计稿三行票价右缘 x 不唯一"
    worst = {"x": 0.0, "y": 0.0, "宽": 0.0, "高": 0.0}
    matched = 0
    for index, snap in enumerate(snaps):
        boxes = page_text_boxes(snap)
        for item in design["texts"]:
            got = boxes.get((item["layer"], item["tier"], item["text"]))
            if got is None:
                if index == 0:
                    bad.append(f"首场找不到设计稿文字「{item['text']}」（{item['layer']}）")
                continue
            matched += 1
            rect = got["rect"]
            want_x = item["x"] - item["width"] if item["anchor"] == "end" else item["x"]
            deltas = {"x": abs(rect["x"] - want_x), "y": abs(rect["y"] - item["top"]),
                      "宽": abs(rect["w"] - item["width"]), "高": abs(rect["h"] - item["height"])}
            for name, value in deltas.items():
                worst[name] = max(worst[name], value)
                if value > 1:
                    bad.append(f"「{item['text']}」（{item['layer']}）{name} 偏差 {value:.2f}px")
            if got["fontSize"] != item["fontSize"]:
                bad.append(f"「{item['text']}」字号 页面 {got['fontSize']}／设计稿 {item['fontSize']}")
            if got["letterSpacing"] != item["letterSpacing"]:
                bad.append(f"「{item['text']}」字距 页面 {got['letterSpacing']}／设计稿 {item['letterSpacing']}")
    seps = [snap["separators"] for snap in snaps]
    if any(count != design["lines"] for count in seps):
        bad.append(f"票种表分隔线 页面 {seps} 条／设计稿 {design['lines']} 条")
    note = (f"{price_note}；文字框 {matched} 处比对，x／y／宽／高最大偏差 "
            f"{worst['x']:.2f}／{worst['y']:.2f}／{worst['宽']:.2f}／{worst['高']:.2f}px；"
            f"票种表分隔线 页面 {seps[0]} 条／设计稿 {design['lines']} 条")
    return not bad, note, bad


def measure(s0, s1, s2, sg, s3, probe, fact, expect):
    """在一个环境里判定 10 条判据，返回 {cid: (ok, detail)}。"""
    layers = expect["annotation"]["layers"]
    by_id = {layer["id"]: layer for layer in layers}
    measured = {layer["id"]: layer for layer in s0["layers"]}
    board = expect["annotation"]["artboard"]
    viewport = s0["viewport"]
    sessions = s0["data"]["sessions"]
    first, second = sessions[0], sessions[1]
    csv_first = expect["csv_sessions"][first["id"]]
    csv_second = expect["csv_sessions"][second["id"]]
    out = {}

    if (viewport["w"], viewport["h"]) == (1440, 900):
        tb, ab = s0["toolbar"], s0["artboard"]
        view = {"x": 0, "y": 0, "w": viewport["w"], "h": viewport["h"]}
        ok = (within(tb, view, EPS) and within(ab, view, EPS) and rendered(tb) and rendered(ab)
              and tb["hit"] == "toolbar" and s0["artboardHit"] == "artboard")
        names = {"toolbar": "工具条", "artboard": "画板", "other": "其他", "none": "无"}
        out["V1"] = (ok, f"工具条 y={tb['y']:.0f}–{tb['y'] + tb['h']:.0f}，画板 y={ab['y']:.0f}–{ab['y'] + ab['h']:.0f}，"
                          f"视口 {viewport['w']}x{viewport['h']}，中心点命中={names[tb['hit']]}/{names[s0['artboardHit']]}")

    worst, count = 0.0, 0
    board_rect = {"x": 0, "y": 0, "w": board["width"], "h": board["height"]}
    for text in s0["texts"]:
        for rect in text["rects"]:
            count += 1
            worst = max(worst, overflow(rect, board_rect), overflow(rect, text["layerRect"]))
    out["V2"] = (count > 0 and worst <= EPS, f"{count} 个文字矩形，最大溢出 {worst:.2f}px（画板与所属图层）")

    sold, normal, bad = 0, 0, []
    sold_out_color = by_id["tiers"]["soldOutColor"]
    body_color = by_id["tiers"]["color"]
    for snap in (s0, s1):
        for row in snap["rows"]:
            color = hex_color(row["color"])
            if row["remaining"] == 0:
                sold += 1
                if not (color == sold_out_color and spread(color) <= GRAY_SPREAD
                        and row["left"] == "售罄" and "is-soldout" in row["className"]):
                    bad.append(row["tier"])
            else:
                normal += 1
                if not (color == body_color and "售罄" not in row["left"] and "is-soldout" not in row["className"]):
                    bad.append(row["tier"])
    out["V3"] = (not bad and sold > 0 and normal > 0,
                 f"售罄行 {sold} 条（{sold_out_color}，灰阶差 {spread(sold_out_color)}），未售罄行 {normal} 条（{body_color}）"
                 + (f"，异常 {bad}" if bad else ""))

    def digest(snap):
        return (snap["titleTag"], snap["dateVenue"],
                tuple((r["tier"], r["price"], r["left"]) for r in snap["rows"]), snap["total"])

    before, after, back = digest(s0), digest(s1), digest(s2)
    expected = (second["titleTag"], second["dateVenue"],
                tuple((r[0], f"¥{r[1]}", r[3]) for r in csv_second["rows"]), str(csv_second["total"]))
    changed = all(before[i] != after[i] for i in range(4))
    out["F1"] = (changed and after == expected and back == before,
                 f"主标题「{before[0]}」→「{after[0]}」，日期地点条「{before[1]}」→「{after[1]}」，"
                 f"合计余票 {before[3]}→{after[3]}，四项都变={changed}，"
                 f"切换后与 CSV 现算一致={after == expected}，切回后与初始一致={back == before}")

    boxes = sg["guides"]["boxes"]
    drift, named = 0.0, 0
    ok = len(boxes) == len(layers) and sg["guides"]["display"] != "none"
    for box in boxes:
        layer = by_id.get(box["id"])
        if layer is None:
            ok = False
            continue
        delta = max(abs(box["rect"][k] - layer["bbox"][k]) for k in ("x", "y", "w", "h"))
        drift = max(drift, delta)
        if box["name"] == layer["name"]:
            named += 1
        if delta > 1 or box["name"] != layer["name"] or not box["rendered"]:
            ok = False
    ok = ok and s0["guides"]["display"] == "none" and s3["guides"]["display"] == "none" and drift <= 1
    out["F2"] = (ok, f"初始 display={s0['guides']['display']}；打开后 {len(boxes)} 个包围盒"
                     f"（标注表 {len(layers)} 个），图层名相符 {named} 个，最大偏差 {drift:.2f}px；"
                     f"关闭后 display={s3['guides']['display']}")

    tier_names = [row["tier"] for row in expect["csv_rows"]]
    prices = sorted({f"¥{row['price_yuan']}" for row in expect["csv_rows"]})
    sources = {"index.html": expect["html"], "assets/poster.js": expect["js"], "assets/poster.css": expect["css"]}
    leaked = [f"{name}（{src}）" for src, text in sources.items()
              for name in tier_names + prices if name in text]
    csv_shape = (len(expect["csv_sessions"]) == 2 and all(len(s["rows"]) == 3 for s in expect["csv_sessions"].values())
                 and expect["csv_fields"] == ["session", "tier", "price_yuan", "quota", "sold"])
    data_shape = len(sessions) == 2 and all(len(s["tiers"]) == 3 for s in sessions)
    rows_ok = [(r["tier"], r["price"], r["left"]) for r in s0["rows"]] == [
        (r[0], f"¥{r[1]}", r[3]) for r in csv_first["rows"]]
    ok = (csv_shape and data_shape and not leaked and rows_ok and "src/poster-data.js" in s0["scripts"])
    out["F3"] = (ok, f"CSV 字段齐全、2 场次 × 3 票种；数据对象 {len(sessions)} 场次 × "
                      f"{[len(s['tiers']) for s in sessions]}；"
                      f"页面源码（index.html、poster.js、poster.css）内嵌票种数据 {len(leaked)} 处；"
                      f"首场三行与数据一致={rows_ok}")

    readme = expect["readme"]
    readme_ok = ("双击" in readme and "index.html" in readme
                 and "python -m http.server 4173 --directory 03-reference" in readme
                 and "python 04-rubric/check.py" in readme)
    icon_ok = bool(s0["icon"]) and s0["icon"].startswith("data:")
    scroll = s0["scroll"]
    ok = (fact["errors"] == 0 and fact["external"] == 0 and scroll["sw"] <= scroll["cw"]
          and s0["bitmaps"] == 0 and s0["bgImages"] == 0 and readme_ok and icon_ok)
    out["F4"] = (ok, f"console error {fact['errors']}，外部请求 {fact['external']}，"
                      f"scrollWidth {scroll['sw']}，clientWidth {scroll['cw']}，"
                      f"横向滚动条={'无' if scroll['sw'] <= scroll['cw'] else '有'}，"
                      f"位图元素 {s0['bitmaps']}，图标链接={'data:' if icon_ok else '缺'}，"
                      f"README 启动与判定说明={'有' if readme_ok else '缺'}")

    ab = s0["artboard"]
    drift = max(abs(ab["w"] - board["width"]), abs(ab["h"] - board["height"]))
    containers_ok = ab["transform"] == "none" and len(s0["layers"]) == len(layers)
    pointer_ok, transform_ok = True, ab["transform"] == "none"
    for layer in layers:
        node = measured.get(layer["id"])
        if node is None:
            containers_ok = False
            continue
        drift = max(drift, max(abs(node["rect"][k] - layer["bbox"][k]) for k in ("x", "y", "w", "h")))
        if node["pointerEvents"] != "none":
            pointer_ok = False
        if node["transform"] != "none":
            transform_ok = False
        if node["pointerEvents"] != "none" or node["transform"] != "none":
            containers_ok = False
    media = expect["css"].count("@media")
    design_ok, design_note, design_bad = compare_design((s0, s1), expect.get("design"))
    out["Q1"] = (containers_ok and drift <= 1 and media == 0 and design_ok,
                 f"画板 {ab['w']:.0f}×{ab['h']:.0f}，页面 {len(s0['layers'])} 个图层（标注表 {len(layers)} 个）"
                 f"最大偏差 {drift:.2f}px，图层容器 pointer-events={'none' if pointer_ok else '非 none'}，"
                 f"{'无缩放变换' if transform_ok else '有缩放变换'}，样式表 @media 规则 {media} 处；"
                 f"页面 ↔ 设计稿：{design_note}"
                 + (f"；异常 {design_bad}" if design_bad else ""))

    bad = []
    for sid, snap in (first["id"], s0), (second["id"], s1):
        want_rows = expect["csv_sessions"][sid]
        got = [(r["tier"], r["remaining"], r["left"]) for r in snap["rows"]]
        if got != [(r[0], r[2], r[3]) for r in want_rows["rows"]] or snap["total"] != str(want_rows["total"]):
            bad.append(sid)
    def shown(snap, csv_rows):
        page = "、".join(str(r["remaining"]) for r in snap["rows"])
        want = "、".join(str(r[2]) for r in csv_rows["rows"])
        return f"页面 {page}／合计 {snap['total']}，CSV 现算 {want}／合计 {csv_rows['total']}"

    out["Q2"] = (not bad,
                 f"{first['label']}：{shown(s0, csv_first)}；{second['label']}：{shown(s1, csv_second)}；"
                 f"不一致的场次 {bad or '无'}")

    bad, order = [], {layer["id"]: layer["order"] for layer in layers}
    for layer in layers:
        node = measured.get(layer["id"])
        if node is None:
            bad.append(layer["id"])
            continue
        if node["zIndex"] != str(layer["order"]):
            bad.append(layer["id"])
        if "fontSize" in layer and node["fontSize"] != f"{layer['fontSize']}px":
            bad.append(layer["id"])
        if "color" in layer and hex_color(node["color"]) != layer["color"]:
            bad.append(layer["id"])
        if "fill" in layer and hex_color(node["fill"]) != layer["fill"]:
            bad.append(layer["id"])
    bad = sorted(set(bad))
    font_ok = s0["artboard"]["fontFamily"].replace(" ", "") == expect["annotation"]["fontFamily"].replace(" ", "")
    pairs = probe["pairs"]
    wrong = [p for p in pairs if not order[p["top"]] > order[p["a"] if p["top"] == p["b"] else p["b"]]]
    pairs_ok = bool(pairs) and probe["missed"] == 0 and not wrong
    shape_notes, shape_bad = [], []
    for layer in layers:
        if "points" not in layer:
            continue
        node = measured.get(layer["id"])
        if node is None:
            shape_bad.append(f"{layer['id']} 缺图层")
            continue
        poly_rect, background = node["polyRect"], node["background"]
        if poly_rect is None:
            shape_bad.append(f"{layer['id']} 缺多边形")
            shape_notes.append(f"{layer['id']} 缺多边形")
            continue
        delta = max(abs(poly_rect[k] - layer["bbox"][k]) for k in ("x", "y", "w", "h"))
        if background not in ("rgba(0, 0, 0, 0)", "transparent"):
            shape_bad.append(f"{layer['id']} 图层底色 {background} 不透明")
        if delta > 1:
            shape_bad.append(f"{layer['id']} 多边形矩形偏差 {delta:.2f}px")
        shape_notes.append(f"{layer['id']} 底色 {background}、多边形矩形偏差 {delta:.2f}px")
    design = expect.get("design")
    total_bad = []
    if design is None:
        total_bad.append("设计稿未能测量")
        total_note = "合计余票数字字号：设计稿未能测量"
    else:
        footer = [item for item in design["texts"]
                  if item["layer"] == "tiers" and not item["tier"] and item["anchor"] == "end"]
        if len(footer) != 1:
            total_bad.append(f"设计稿合计余票右端文字 {len(footer)} 处")
            total_note = "合计余票数字字号：设计稿右端文字不是 1 处"
        else:
            for snap in (s0, s1):
                if snap["totalFontSize"] != footer[0]["fontSize"]:
                    total_bad.append(f"合计余票数字字号 页面 {snap['totalFontSize']}／设计稿 {footer[0]['fontSize']}")
            total_note = f"合计余票数字字号 {s0['totalFontSize']}（设计稿 {footer[0]['fontSize']}）"
    out["Q3"] = (not bad and font_ok and pairs_ok and not shape_bad and not total_bad,
                 f"z-index、字号或色值与标注表不符的图层 {bad or '无'}；字体一致={font_ok}；"
                 f"重叠 {len(pairs)} 对，遮挡顺序不符 {len(wrong)} 对，未命中 {probe['missed']} 对；"
                 f"带 points 的图层：{'；'.join(shape_notes) or '无'}；{total_note}"
                 + (f"；异常 {shape_bad + total_bad}" if shape_bad or total_bad else ""))
    return out


def run_env(browser, mode, size, base_url, expect):
    """在一种打开方式 × 一种视口下跑一遍，返回 (页面标题, {cid: (ok, detail)})。"""
    vw, vh = size
    page = browser.new_page(viewport={"width": vw, "height": vh})
    errors, requests = [], []
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: requests.append(request.url))
    try:
        url = (REFERENCE / "index.html").as_uri() if mode == "file" else base_url + "index.html"
        page.goto(url)
        page.wait_for_function("window.__POSTER_READY__ === true")
        page.wait_for_timeout(300)
        s0 = page.evaluate(SNAP_JS)
        probe = page.evaluate(PROBE_JS)
        sessions = s0["data"]["sessions"]
        page.click(f'.session-btn[data-session="{sessions[1]["id"]}"]')
        s1 = page.evaluate(SNAP_JS)
        page.click(f'.session-btn[data-session="{sessions[0]["id"]}"]')
        s2 = page.evaluate(SNAP_JS)
        page.check("#guide-toggle")
        sg = page.evaluate(SNAP_JS)
        page.uncheck("#guide-toggle")
        s3 = page.evaluate(SNAP_JS)
        allowed = ("file:", "data:") if mode == "file" else (base_url, "data:")
        fact = {"errors": len(errors),
                "external": sum(1 for url in requests if not url.startswith(allowed))}
        return s0["title"], measure(s0, s1, s2, sg, s3, probe, fact, expect)
    except Exception as error:  # 页面没起来：全部判据记失败，不打印路径
        return None, {cid: (False, f"页面未就绪（{type(error).__name__}）") for cid, _ in CRITERIA}
    finally:
        page.close()


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def start_server():
    handler = functools.partial(QuietHandler, directory=str(REFERENCE))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/"


def measure_design(browser):
    """在同一个浏览器里 1:1 打开设计稿 SVG，读出文字实测值；读不到就返回 None（Q1、Q3 会记失败）。"""
    path = INPUTS / "设计稿-海报.svg"
    if not path.is_file():
        return None
    page = browser.new_page(viewport={"width": 1200, "height": 720})
    try:
        page.goto(path.as_uri())
        page.wait_for_timeout(200)
        return page.evaluate(DESIGN_JS)
    except Exception:
        return None
    finally:
        page.close()


def emit(cid, title, ok, detail):
    print(f"[{'PASS' if ok else 'FAIL'}] {cid} {title} | 实测：{detail}")


def main():
    expect = load_expectations()
    results = {cid: [] for cid, _ in CRITERIA}
    labels, page_title = [], None
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        server, base_url = start_server()
        try:
            expect["design"] = measure_design(browser)
            for mode in MODES:
                for size in VIEWPORTS:
                    label = f"{'file://' if mode == 'file' else '本地服务'} {size[0]}x{size[1]}"
                    labels.append(label)
                    title, measured = run_env(browser, mode, size, base_url, expect)
                    page_title = page_title or title
                    for cid, (ok, detail) in measured.items():
                        results[cid].append((label, ok, detail))
        finally:
            server.shutdown()
            server.server_close()
            browser.close()

    structural = check_structure(expect, page_title)

    print("== 结构断言 ==")
    for cid, ok, detail in structural:
        emit(cid, dict(STRUCTURAL)[cid], ok, detail)

    print(f"== 判据（环境：{'、'.join(labels)}；V1 只在 1440x900） ==")
    passed = 0
    for cid, title in CRITERIA:
        runs = results[cid]
        ok = bool(runs) and all(run[1] for run in runs)
        passed += ok
        details = {run[2] for run in runs}
        if len(details) == 1:
            detail = f"{runs[0][2]}（{len(runs)} 个环境一致）" if runs else "未执行"
        else:
            detail = "；".join(f"{run[0]}={run[2]}" for run in runs)
        emit(cid, title, ok, detail)

    assertions = sum(len(runs) for runs in results.values())
    fails = sum(1 for _, ok, _ in structural if not ok) + (len(CRITERIA) - passed)
    code = 0 if fails == 0 else 1
    print("== 合计 ==")
    print(f"结构断言 {sum(1 for _, ok, _ in structural if ok)}/{len(structural)}，判据 {passed}/{len(CRITERIA)}"
          f"（断言 {assertions} 次），FAIL {fails}，退出码 {code}")
    return code


if __name__ == "__main__":
    sys.exit(main())
