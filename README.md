# 平面海报复刻 · Visual Coding 参考设计复刻 · 困难｜栎夏音乐节海报（虚构）

一道「平面海报复刻」题：把 1200×720 的夏季音乐节横版海报设计稿复刻成可交互网页。原始需求、输入素材、参考成品、验收 rubric 四部分都在 `task/` 下。

| 路径 | 内容 |
|---|---|
| `task/01-brief/需求原文.md` | 原始需求：图层清单、R1–R8 |
| `task/02-inputs/` | 输入素材：自绘分层设计稿 `设计稿-海报.svg`、标注表 `海报标注.json`、票种表 `ticket_tiers.csv` |
| `task/03-reference/` | 参考成品：零构建静态页面（`index.html`、`src/poster-data.js`、`assets/poster.css`、`assets/poster.js`、`README.md`） |
| `task/04-rubric/` | 验收 rubric（视觉 3 条、功能 4 条、定量 3 条）与自动判定脚本 `check.py` |
| `task/05-licenses/来源与授权.md` | 素材与代码的来源与许可 |
| `task/tools/gen_design.py` | 生成脚本：画设计稿、导出标注、写出票种表并生成页面数据 |

## 启动

- 双击 `task/03-reference/index.html`；或
- 在 `task/` 下执行 `python -m http.server 4173 --directory 03-reference`，浏览器打开 `http://127.0.0.1:4173/`。

## 判定

在 `task/` 下执行 `python 04-rubric/check.py`（需要 Python 3 与 Playwright 的 Chromium）。逐条打印 pass/fail 与实测值，全部通过时退出码 0。

## 重新生成输入素材

在 `task/` 下执行 `python tools/gen_design.py`，重跑产物逐字节一致。

## 说明

音乐节、场地、日期与票务数字均为虚构自拟，不含真实演出与真实票务数据。许可见 `task/05-licenses/来源与授权.md`。
