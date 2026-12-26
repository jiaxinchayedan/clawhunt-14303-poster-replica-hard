# 参考成品 · 栎夏音乐节海报复刻

零构建、零外链的静态页面：把 1200×720 的海报设计稿按 `02-inputs/海报标注.json` 复刻成网页。
海报内容全部自拟（虚构音乐节、虚构场地、自拟票务数字），不含真实演出与真实票务数据。

## 启动

- 双击 `index.html`（file:// 直接打开）；或
- 在 `task/` 下执行 `python -m http.server 4173 --directory 03-reference`，浏览器打开 `http://127.0.0.1:4173/`。

不需要构建、不需要联网、不需要安装任何依赖；字体走系统字体，图形是页面里的 SVG 与文字节点，没有位图。

## 文件

| 文件 | 作用 |
|---|---|
| `index.html` | 页面骨架：工具条（场次按钮、辅助线开关）与空画板 |
| `src/poster-data.js` | 页面数据（图层标注、文案、票种）；由 `tools/gen_design.py` 从 `02-inputs/ticket_tiers.csv` 生成，不要手改 |
| `assets/poster.css` | 样式：画板 1:1 CSS px，不缩放，不写响应式 |
| `assets/poster.js` | 按标注表定位七个图层并按层叠顺序叠放，渲染票种表，处理场次切换与辅助线 |

## 操作

- 场次按钮：切场次时主标题第二行、日期地点条、票种表三行与合计余票一起换成该场次的数据。
- 辅助线：勾选后叠出七个图层的包围盒与图层名，取消后消失。

## 判定

在 `task/` 下执行 `python 04-rubric/check.py`（需要 Python 3 与 Playwright 的 Chromium）。
