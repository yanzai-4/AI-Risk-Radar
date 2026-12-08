# M9 实施计划：M8 新界面的可视化升级与质感提升

> **给执行的 agent：** 必须使用 superpowers:subagent-driven-development 逐个分片执行。步骤用复选框（`- [ ]`）记录进度。

**目标：** 按 `design/M9-UI-POLISH-DESIGN.md` 把 M8 新加的界面升级成"浅色页面 + 深色舞台 + 统一质感"。

**架构：**
- 新的舞台特效写在 `frontend/src/fx`，沿用 `core.ts` 的运行时，页面通过 `useEffectFx` 挂载。
- ECharts 图表通过 `features/labs/chart.ts` 里的共用辅助函数统一质感。
- 两份新的静态 JSON 由现有的 `tools/build_vendor_static.py` 生成。

**技术栈：** React 19 + Vite 8 + TypeScript strict，ECharts 6，NumberFlow，canvas 2D，Python 3.12（构建脚本），pytest，vitest。不加新依赖。

**设计文档：** `design/M9-UI-POLISH-DESIGN.md`。执行时两份都要读：设计文档说"做成什么样"，本文件说"怎么分、接口是什么、怎么验收"。

## 全局约束

- **语言**：代码、注释、包 README、提交信息用英文；计划、进度和给用户的报告用中文。
- **注释**：每个类、函数和组件都有一行英文注释（TS 用 `/** … */`，Python 用 docstring）。
- **颜色**：只用现有的颜色角色（`--c-*`、`--v-*`、`--c-stage-*`）和 `features/labs/vendors.ts` 的厂商色；不写死颜色值。红色（`--c-critical` / `--c-stage-critical`）只表示高风险、出错和删除，不能用在数据系列或装饰上。
- **动效**：
  - 时长取自动效库：`--m-base` 180 ms、`--m-move` 360 ms、`--m-reveal` 600 ms、`--m-count` 900 ms；
  - 每页最多一次"揭示"动画，其余动效都是对操作的回应；
  - 打开"减少动态效果"（系统设置或祖先元素上的 `data-motion="reduced"`）时只画静态画面。特效里用 `kit.reduced()` 判断，CSS 里用 `@media (prefers-reduced-motion: reduce)` 加 `[data-motion="reduced"]`。
- **手机（390 px）**：标注留在绘图区内并被夹住，最后一个标注右对齐，标注不重叠，不完整的月份标 "(so far)"，页头上不放半透明条，`document.documentElement.scrollWidth === 390`。
- **文字**：界面文字都放进 i18n（`t("…")`），不写死。用户能看到的文字用简单的英文、句首大写，不用全大写标签。
- **可访问性**：
  - 每个舞台有 `role="group"` 和一句概括它显示什么的 `aria-label`，可以获得键盘焦点；
  - 每个舞台下面都有同一份数据的表格形式；
  - 交互元素有可见的焦点框。
- **数据**：只读真实数据，就是已提交的 labs JSON 和本地 API 返回的数据；不造数据。数值的取法和署名规则沿用 M8（例如每个数据集取最新一期，先列使用占比；厂商之间不画在同一把尺子上）。
- **署名**：每个显示第三方数据的图表或区块都要显示来源（`SourceNote` 或 `AttributionNote`），不多列也不少列。
- **测试**：确定性、不联网；纯函数用 vitest 或 pytest 先写失败的测试再实现；不写只测连线、回显或"不报错"的测试。
- **分工**：
  - 子代理不提交、不派子代理，只改分配给自己的文件；
  - `fx/index.ts` 每个分片只加自己那一行加载器，改之前先重新读文件；
  - 主线负责提交、版本号、`PROGRESS.md` 和各 README 的 `Last updated`。
- **检查**：
  - 前端在 `frontend/` 下运行 `npm run typecheck`、`npm run lint`、`npm test`、`npm run build`；
  - 后端运行 `.venv/Scripts/python.exe -m pytest <相关测试>`、`ruff check src tests`、`ruff format --check src tests`。
- **浏览器**：本地已经在运行 API（`http://127.0.0.1:8000`）和 Vite（`http://127.0.0.1:5173`，热更新），不要重启它们。分片完成时要在 1440 截图看自己改过的页面；新页面另外在 390 截图，并确认页面宽度等于 390。

## 文件归属

| 分片 | 负责的文件（只改这些） |
|---|---|
| U0 主线 | `src/risk_radar/core/config.py`、`src/risk_radar/knowledge/sources.yaml`；前端的 `features/labs/{chart.ts, chart.test.ts, LabsStage.tsx, labs-stage.css, Gauges.tsx, gauges.ts, gauges.test.ts, glyphs.ts, glyphs.test.ts}`、`data/labsSchemas.ts`、`i18n/areas/company.ts`（新）、`i18n/areas/disclosures.ts` 里 `company.*` 键的迁出、`i18n/index.ts`、`i18n/areas/labs.ts` 里的 `labs.stage.*` 键、`public/data/labs/*` |
| U0b 子代理（构建脚本） | `src/risk_radar/external/static/{world_dots.py, atlas_tactics.py, build.py, README.md}`、`tools/build_vendor_static.py`、`tests/unit/external/static/*`、`tests/fixtures/external/static/*`（新夹具） |
| U1 | `fx/worlddots.js`、`fx/geo.ts`、`fx/geo.test.ts`、`fx/index.ts` 的一行、`features/usage/*`（含新的 `usage.css`、`worldmap.ts`、`worldmap.test.ts`）、`features/labs/SectionRail.tsx`、`pages/labs/UsagePage.tsx`、`i18n/areas/usage.ts` |
| U2 | `fx/swarm.js`、`fx/index.ts` 的一行、`features/disclosures/{data.ts, data.test.ts, options.ts, swarm.ts, swarm.test.ts, disclosures.css}`、`pages/labs/DisclosuresPage.tsx`、`i18n/areas/disclosures.ts` |
| U3 | `fx/lineage.js`、`fx/index.ts` 的一行、`features/labs/{sourceAreas.ts, sourceAreas.test.ts, LicenseBadge.tsx}`、`pages/sources/*`、`i18n/areas/labs.ts`（`labs.stage.*` 以外的键） |
| U4 | `features/extras/*`（`ResultsExtras.tsx`、`IncidentExtras.tsx`、`TrendsExtras.tsx`、`results.ts`、`incident.ts`、`trends.ts` 及其测试、`extras.css`，新的 `atlasChain.ts` 和 `atlasChain.test.ts`）、`i18n/areas/extras.ts` |
| U5 | `features/disclosures/{CompanyBlocks.tsx, benchmarks.ts, benchmarks.test.ts, company.css}`、`pages/companies/companies.css`、`i18n/areas/company.ts` |

执行顺序：U0 和 U0b 并行；两者都提交以后，U1–U5 并行；最后是 M9.9（整体审查、浏览器检查、上线）。

---

## 共用接口（U0 / U0b 产出，U1–U5 使用）

### I1. `world-dots.json`（U0b）

外层格式和其他 labs 文件一样：`{ schema_version, registry_sha256, source_ids: ["natural_earth"], inputs: { natural_earth: "<sha256>" }, data }`。

```jsonc
{
  "grid": { "step": 1.5, "lon0": -180, "lat0": 90, "cols": 240, "rows": 100 },
  // cell = row * cols + col; center lon = lon0 + (col + 0.5) * step, lat = lat0 - (row + 0.5) * step
  "countries": { "DE": [4321, 4322], "FR": [/* … */] },   // ISO alpha-2 -> sorted cell ids (land cells only)
  "unassigned": [/* land cells of units without an ISO code (Somaliland, N. Cyprus, Siachen) */],
  "points": { "GI": [-5.35, 36.14] }                     // units with no cell: [lon, lat] label point
}
```

- **来源**：Natural Earth 1:50m Admin 0 Map Units v5.1.1。地址 `https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.1/geojson/ne_50m_admin_0_map_units.geojson`，sha256 `b8d421aca6e9e08e8cdf09cc26af111cc3e0deba4fe915611d58ade71e8a4db0`。
- **国家代码**：按 `ISO_A2_EH` 分组，多个单元合并到同一代码（例如 GB 的 4 个单元）。`ISO_A2_EH` 为 `-99` 的单元归入 `unassigned`。
- **格子**：纬度范围是北纬 90° 到南纬 60°（不画南极）。按行扫描：每一行用格子中心的纬度，算出各多边形的边和这条纬线的交点，按奇偶规则填满交点之间的格子；外环和洞一起参与奇偶计算，所以洞会被扣掉。一个格子只归一个国家：取第一个落进来的单元，单元按 `ISO_A2_EH` 排序后处理，所以结果确定。
- **小单元**：没有得到任何格子的单元，用 `LABEL_X` / `LABEL_Y` 放进 `points`。
- **补点**：Gibraltar（GI）不在 1:50m 的数据里，写在一张明确的表 `EXTRA_POINTS = {"GI": (-5.35, 36.14)}` 里，并在 README 里说明原因。
- **核对**：构建时，`usage-geography.json` 里每个 `iso2` 都必须出现在 `countries` 或 `points` 里；找不到的报 `DataQualityError` 并停止构建（真实数据上应该一个都没有）。
- 不在 `world-dots.json` 和 `usage-geography.json` 之间复制国家名，前端只按 `iso2` 关联。

### I2. `atlas-tactics.json`（U0b）

外层格式同上，`source_ids: ["mitre_atlas"]`，`inputs: { mitre_atlas: "<sha256>" }`。

```json
{ "release": "2026.09", "tactics": [ { "id": "AML.TA0002", "name": "Reconnaissance" } ] }
```

- 顺序来自 ATLAS YAML 的 `relationships["ATLAS-matrix"]["sequences"]`，按 `position` 从小到大排；名称取 `tactics[<id>]["name"]`。共 16 个。

### I3. 前端 schema（U0，`data/labsSchemas.ts`）

```ts
export const WorldDotsFileSchema = labsFile(z.object({
  grid: z.object({ step: z.number().positive(), lon0: z.number(), lat0: z.number(), cols: z.number().int().positive(), rows: z.number().int().positive() }),
  countries: z.record(z.string().regex(/^[A-Z]{2}$/), z.array(z.number().int().nonnegative())),
  unassigned: z.array(z.number().int().nonnegative()),
  points: z.record(z.string().regex(/^[A-Z]{2}$/), z.tuple([z.number(), z.number()])),
}));
export type WorldDotsFile = z.infer<typeof WorldDotsFileSchema>;

export const AtlasTacticsFileSchema = labsFile(z.object({
  release: z.string(),
  tactics: z.array(z.object({ id: z.string().regex(/^AML\.TA\d{4}$/), name: z.string() })).length(16),
}));
export type AtlasTacticsFile = z.infer<typeof AtlasTacticsFileSchema>;
```

`LABS_FILES` 增加 `"world-dots": WorldDotsFileSchema` 和 `"atlas-tactics": AtlasTacticsFileSchema`。页面里用 `useLabsFile("world-dots")` 和 `useLabsFile("atlas-tactics")` 读取。

### I4. 图表质感辅助函数（U0，`features/labs/chart.ts`）

在已有的 `isNarrow`、`LABS_GRID`、`pct1`、`lastLabel`、`simpleTip` 之外再加下面这些。`alpha`、`vGradient`、`stagger` 从 `lib/viz/theme.ts` 导入。

```ts
/** Gradient bar fill + rounded data end for light cards and stages (top/right = full color, base = 40% alpha). */
export function labsBar(color: string, horizontal = false): { color: object; borderRadius: number[] };
/** Emphasis glow for bars/points: series focus plus a soft colored shadow. */
export function labsGlow(color: string): { focus: "series"; itemStyle: { shadowBlur: number; shadowColor: string } };
/** Area under a line: 18% alpha at the line fading to 0. */
export function labsArea(color: string): { color: object };
/** Line series props that draw only the last point, as a glowing dot. */
export function endDot(n: number, color: string): Record<string, unknown>;
/** Dark translucent tooltip matching the stage .fx-tip (reads --c-stage-* on the document root). */
export function darkTip(k: VizTokens): Record<string, unknown>;
/** One-time entrance: 600 ms cubicOut, series i starts 30·i ms later, items 8 ms apart (off under reduced motion). */
export function reveal(i?: number): Record<string, unknown>;
```

`labsBar` 竖柱的 `borderRadius` 是 `[3, 3, 0, 0]`，横柱是 `[0, 3, 3, 0]`。渐变方向：竖柱从上到下，横柱从右到左，系列色从 100% 渐到 40% 透明度。`darkTip` 返回 ECharts 的 `tooltip` 片段：`backgroundColor` 用 `--c-stage-2` 的 92% 透明度，`borderColor` 用 `--c-stage-line`，文字用 `--c-stage-text`，`extraCssText` 里加 `backdrop-filter:blur(8px);border-radius:8px`。`reveal` 在减少动态效果时返回 `{ animation: false }`。

### I5. 舞台外框（U0，`features/labs/LabsStage.tsx` + `labs-stage.css`）

```tsx
/** Full-bleed dark stage hero for labs pages: heading + lead top-left, effect host, optional side panel, chip row, stat strip. */
export function LabsStage(props: {
  title: string;                 // h1 (labs pages) or h2 inside the stage
  level?: 1 | 2;                 // heading level, default 2
  lead?: ReactNode;
  label: string;                 // aria-label of the effect group
  host: RefObject<HTMLDivElement | null>;   // the page mounts its effect here with useEffectFx
  height?: { desktop: number; phone: number };   // default { desktop: 560, phone: 440 }
  panel?: ReactNode;             // right side panel (moves under the effect below 900 px)
  chips?: ReactNode;             // chip row under the heading
  stats?: ReactNode;             // bottom strip (StageStats)
  footnote?: ReactNode;          // small muted line at the bottom-left inside the stage
  overlay?: ReactNode;           // loading / empty / error overlay over the effect host
}): JSX.Element;

/** Dark side panel matching the results-page stage panel (.at-sp look). */
export function StagePanel(props: { title: string; children: ReactNode }): JSX.Element;
/** Toggle chip on a stage: glowing dot + label, aria-pressed when active. */
export function StageChip(props: { label: string; dot?: string; pressed?: boolean; onClick?: () => void; onHover?: (on: boolean) => void }): JSX.Element;
/** Bottom strip of stage stats; each value rolls in with NumberFlow (static under reduced motion). */
export function StageStats(props: { items: { label: string; value: number | undefined; format?: Intl.NumberFormatOptions }[] }): JSX.Element;
```

- 外观沿用 Atlas 现有的类：`.fx-stage`（深色舞台和网格）、`.at-trends-head` 的标题排版、`.at-lchip` 和 `.at-ldot` 胶囊、`.at-sp` 面板；新的布局类以 `labs-stage-` 开头，写在 `labs-stage.css` 里。
- 舞台是整屏宽（和趋势页一样突破 `.at-wrap`），内部内容最大宽度 1200 px。
- 宽度小于 900 px 时，面板移到特效下面；小于 640 px 时，胶囊横向滚动且不换行。

### I6. 小型仪表组件（U0，`features/labs/Gauges.tsx` + 纯函数 `gauges.ts`）

```ts
// gauges.ts (pure, tested)
/** SVG arc path from angle a0 to a1 (radians, 0 = 12 o'clock, clockwise) on a circle (cx, cy, r). */
export function arcPath(cx: number, cy: number, r: number, a0: number, a1: number): string;
/** Clamp v into [0, 1] (NaN -> 0). */
export function unit(v: number): number;
```

```tsx
/** Ring gauge: track + arc filled to `value` (0..1) in `color`, `children` centered (e.g. a grade or a percent). */
export function Ring(props: { value: number; color: string; size?: number; stroke?: number; label: string; children?: ReactNode }): JSX.Element;
/** Half-circle gauge from 0 to `max` with the value written in the middle. */
export function HalfGauge(props: { value: number; max: number; color: string; size?: number; label: string; format?: (v: number) => string }): JSX.Element;
/** Row of `max` dots, the first round(value) filled (e.g. autonomy 1–5). */
export function DotScale(props: { value: number; max?: number; color: string; label: string }): JSX.Element;
/** Horizontal split bar of parts (values are shares that sum to <= 100); each part titled for hover. */
export function SplitBar(props: { parts: { value: number; color: string; label: string }[]; label: string }): JSX.Element;
```

- 所有组件都是 SVG，带 `role="img"` 和 `aria-label`。
- 进入视口时画一次填充动画（`stroke-dashoffset`，600 ms），减少动态效果时不画。

### I7. 披露类型图形（U0，`features/labs/glyphs.ts`）

```ts
/** Disclosure kind -> glyph shape (same in swarm, result cards and company timelines). */
export const KIND_GLYPH: Readonly<Record<"threat_case" | "self_incident" | "notice", "circle" | "diamond" | "triangle">>;
/** SVG path `d` of a glyph of radius r centered at (x, y). */
export function glyphPath(shape: "circle" | "diamond" | "triangle", x: number, y: number, r: number): string;
/** Draw a glyph on a 2D canvas context (fill with the current fillStyle). */
export function drawGlyph(ctx: CanvasRenderingContext2D, shape: "circle" | "diamond" | "triangle", x: number, y: number, r: number): void;
```

`features/disclosures/options.ts` 里已有的 `KIND_SYMBOL` 由 U2 改成引用 `KIND_GLYPH`。

### I8. 舞台特效的通用约定（U1–U3）

- **定义方式**：`export const <name> = { mount(el, opts, kit) { … return instance } }`，在 `fx/index.ts` 的 `loaders` 里加一行 `<name>: () => import("./<name>.js").then((m) => m.<name> as FxDef),`。
- **实例方法**：
  - `update(opts)`：换数据或换指标。颜色在 360 ms 内渐变过去，减少动态效果时直接换；
  - 联动高亮的方法，每个特效的名称不同，在各自的任务里列出（`worlddots.highlight(iso2)`、`swarm.highlightDomain(domain)`、`lineage.highlightSource(id)` 和 `highlightArea(id)`），参数为 null 时清除；
  - `destroy()`：移除 canvas、提示框和监听器。
- **绘制**：用 `kit.canvas()` 和 `kit.loop(draw)`。光点用预渲染的光点贴图逐个贴，写法和 `stream.js` 一样，不要实时模糊。颜色只通过 `kit.color("--c-stage-…")` 读取。
- **提示框**：用 `.fx-tip` 元素（参照 `stream.js`），内容用 `esc()` 转义。
- **键盘**：`el.tabIndex = 0`；←/→ 切换焦点项，Enter 触发 `opts.onPick`，Esc 清除高亮。
- **揭示**：只在第一次挂载时播放一次；`update` 时不重播。

---

## 任务

### U0：共用部分（主线）

**文件：** 见"文件归属"表的 U0 一行。

- [ ] **步骤 1：登记表和下载地址**
  - `core/config.py` 的 `ExternalSourcesSettings` 加一项：
    ```python
    natural_earth: PinnedFileSettings = _pin("natural_earth", "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.1/geojson/ne_50m_admin_0_map_units.geojson", "ne_50m_admin_0_map_units.geojson", "5.1.1", "b8d421aca6e9e08e8cdf09cc26af111cc3e0deba4fe915611d58ade71e8a4db0")
    ```
  - `sources.yaml` 在 `methods` 类加 `natural_earth`：
    - 名称 "Natural Earth (1:50m Admin 0 map units)"，提供方 "Natural Earth"，版本 "5.1.1"；
    - 许可 "Public domain"，`license_url` 为 `https://www.naturalearthdata.com/about/terms-of-use/`，`url` 为 `https://www.naturalearthdata.com/`；
    - 引用 "Made with Natural Earth. Free vector and raster map data @ naturalearthdata.com."，署名 "Made with Natural Earth."；
    - 用途 `[world map on the AI usage page]`。
  - 跑 `tests/unit/knowledge` 和 `tests/unit/core`。
- [ ] **步骤 2：把 `company.*` 的界面文字移到单独的文件**：把 `i18n/areas/disclosures.ts` 里所有 `company.*` 键原样移到新的 `i18n/areas/company.ts`（`export const company = {…}`），并在 `i18n/index.ts` 里合并进去。只移动、不改文字。跑 `npm run typecheck` 和 `npm test`。
- [ ] **步骤 3：图表辅助函数，先写测试**（`features/labs/chart.test.ts`）：
  - `labsBar("#0d7480")` 的 `borderRadius` 是 `[3,3,0,0]`，渐变 `y2 === 1`，第一个色标是 `#0d7480`，最后一个是 `rgba(13, 116, 128, 0.4)`；`labsBar(c, true)` 的 `borderRadius` 是 `[0,3,3,0]`，渐变是水平方向（`x === 1`、`x2 === 0`）；
  - `endDot(3, c).symbolSize(0, { dataIndex: 2 }) === 8`，`dataIndex` 为 0 时为 0；
  - `reveal(2).animationDelay(0) === 60`。

  然后实现 I4，再跑测试。
- [ ] **步骤 4：仪表和图形，先写测试**：
  - `gauges.test.ts`：`arcPath(50, 50, 40, 0, Math.PI)` 是 `"M 50 10 A 40 40 0 0 1 50 90"`；角度跨度大于 π 时 large-arc 标志为 1；`unit(NaN) === 0`，`unit(1.7) === 1`；
  - `glyphs.test.ts`：`glyphPath("diamond", 10, 10, 4)` 是 `"M10 6L14 10L10 14L6 10Z"`；三角形的三个顶点都在以 (x, y) 为圆心、半径 r 的圆上（误差小于 1e-9）；`KIND_GLYPH.notice === "triangle"`。

  然后实现 I6 和 I7。
- [ ] **步骤 5：舞台外框**：实现 I5 和 `labs-stage.css`，在 `i18n/areas/labs.ts` 里加 `labs.stage.*` 键（统计栏、面板标题的通用文字）。把 `LabsStage` 临时挂到 `/lab/viz`（只在开发环境存在）看效果，确认后撤掉。
- [ ] **步骤 6：schema**：实现 I3。等 U0b 生成文件后，用 vitest 解析已提交的 `world-dots.json` 和 `atlas-tactics.json`（已有的 labs schema 测试里加两个用例）。
- [ ] **步骤 7：合并 U0b，重新生成全部 labs 文件**：运行 `tools/build_vendor_static.py`，然后 `--check`。跑后端 `tests/unit/external/static`、`tests/unit/knowledge`，前端 typecheck、lint、test、build。提交（下一个补丁版本）。

### U0b：两份新静态文件的生成（子代理）

**文件：** 见"文件归属"表。
**接口：** 产出 I1、I2；`build.py` 的 `FILE_SOURCES` 加 `"world-dots": ("natural_earth",)` 和 `"atlas-tactics": ("mitre_atlas",)`。`StaticInputs` 加 `world_dots: Mapping[str, Any]` 和 `atlas_tactics: Mapping[str, Any]` 两个已算好的数据块，由 `tools/build_vendor_static.py` 的 `collect()` 读文件并调用新模块生成。

- [ ] **步骤 1：夹具**：在 `tests/fixtures/external/static/` 放一份手写的小 GeoJSON（不超过 30 行），里面有：
  - 一个方形国家 "AA"，经度 0–6°、纬度 40–46°，中间挖一个 1.5° 见方的洞；
  - 一个很小的岛国 "BB"，小于一个格子，带 `LABEL_X` / `LABEL_Y`；
  - 一个 `ISO_A2_EH` 为 `-99` 的单元；
  - 一个由两个多边形组成的国家 "CC"。

  再放一份只含 `tactics` 和 `relationships["ATLAS-matrix"]["sequences"]` 的小 ATLAS YAML，其中 3 个战术的 position 故意乱序。
- [ ] **步骤 2：先写失败的测试**（`tests/unit/external/static/test_world_dots.py`、`test_atlas_tactics.py`）：
  - AA 方块里的格子都属于 AA，洞那一格不属于；
  - 格子编号满足 `row * cols + col`，用经纬度换算回来的中心点落在方块里；
  - BB 出现在 `points`，坐标就是它的标注点；
  - `-99` 单元的格子出现在 `unassigned`；
  - CC 的两个多边形的格子都归 CC；
  - 结果确定：跑两次字节相同；
  - 和国家列表核对时，缺国家会报 `DataQualityError`，`EXTRA_POINTS` 里的 GI 会被补上；
  - 战术按 position 排序，名称正确，数量不等于预期时报 `DataQualityError`。
- [ ] **步骤 3：实现** `world_dots.py`（`rasterize(geojson: Mapping, *, step=1.5, lat_min=-60.0) -> dict`，`check_coverage(dots: dict, iso2s: Iterable[str]) -> None`）和 `atlas_tactics.py`（`tactic_order(atlas_yaml: Mapping, *, expected=16) -> dict`）。只用标准库加已有的依赖（`json`、`yaml`）。
- [ ] **步骤 4：接进构建**：
  - `build.py` 把两份文件加进 `build_files`（外层格式和预算检查照旧）；`tools/build_vendor_static.py` 的 `collect()` 取 `natural_earth` 和 `mitre_atlas` 两个固定文件，读取后调用上面两个函数；核对用的国家列表取自 `usage-geography` 的数据。
  - 在真实数据上运行 `tools/build_vendor_static.py`，报告两份文件的大小、国家数、`unassigned` 的格子数和 `points` 列表。
  - 再加一个读已提交文件的测试（和 `test_committed_files.py` 放在一起）：
    - 柏林（13.4, 52.5）所在的格子属于 DE；
    - 悉尼（151.2, -33.9）所在的格子属于 AU；
    - 大西洋中部（-30, 30）的格子不属于任何国家；
    - SG 和 GI 出现在格子或 `points` 里。
- [ ] **步骤 5：README**：更新 `external/static/README.md`（两份新文件的规则、GI 的补点和原因）。跑 `tests/unit/external/static`、ruff，然后汇报。

### U1：`/labs/usage`（子代理）

**用到：** I1、I3、I4、I5、I8，`useLabsFile("world-dots")`、`useLabsFile("usage-geography")`。
**产出：** `worlddots` 特效；`SectionRail` 组件（只在本页用）。

- [ ] **步骤 1：投影，先写测试**（`fx/geo.test.ts`）：`equalEarth(lon, lat)` 返回投影平面上的 [x, y]。断言：
  - `equalEarth(0, 0)` 是 [0, 0]；
  - 关于本初子午线对称：`x(-lon) = -x(lon)`；
  - 关于赤道对称：`y(-lat) = -y(lat)`；
  - `equalEarth(180, 0)[0]` 约等于 2.7066（误差小于 1e-3）；
  - 纬度绝对值越大，|y| 越大。

  另外实现 `fitBox(width, height, pad)`，返回把 [-180, 180] × [-60, 90] 的投影范围装进画布的缩放和平移，并测试 4 个角都落在画布内。
- [ ] **步骤 2：数值到颜色，先写测试**（`features/usage/worldmap.ts` + `worldmap.test.ts`）：
  - `measureValues(countries, measure, period?)` 返回 `Map<iso2, number | null>`。4 个指标：
    - `ms_diffusion`（选定的时期）；
    - `anthropic_usage_index`；
    - `google.work_share_pct`；
    - `openai_rank`：只取最新季度，排名转成"越前越大"的分数 `1 - (rank - 1) / (n - 1)`，旧季度的排名记为 null。
  - `quantileBins(values, 6)` 返回每个国家落在 0–5 的哪一级。断言：空值仍为 null；全部同值时都在第 5 级；只有一个值时在第 5 级；最大值在第 5 级；前 10% 标为 `top: true`。
  - `topCountries(values, 10)` 按值从大到小排序，值相同时按 iso2 排。
- [ ] **步骤 3：特效 `fx/worlddots.js`**：
  - **opts**：`{ dots, values: { iso2: { bin: 0..5 | null, top: boolean } }, color: "--c-stage-series-N", names: { iso2: name }, format: { iso2: text }, onPick(iso2), onHover(iso2 | null) }`；
  - **实例**：`update(opts)`（颜色在 360 ms 内渐变）、`highlight(iso2 | null)`（其余国家变暗到 35%）、`destroy()`；
  - **绘制**：没有数据的国家和 `unassigned` 用 `--c-stage-unlabeled`；有数据的按 6 级渐变从暗色混到厂商色；`top` 的国家加一圈光晕；`points` 里的国家画成半径大一倍的单点；
  - **揭示**：从西向东扫亮，900 ms；
  - **悬停**：命中检测用投影后的格子网格，查表是 O(1)。悬停显示国家名和 `format[iso2]`。
- [ ] **步骤 4：页面**：
  - 页首换成 `LabsStage`：标题和说明，指标胶囊（4 个），Microsoft 的时期选择和"播放"按钮，右侧 `StagePanel` 列前 10 名（每国一条小条，指向时调用 `highlight`），底部 `StageStats`（厂商数、国家数、OpenAI 月数），底部说明 "Boundaries from Natural Earth; dots are approximate"；
  - 播放：每期 900 ms；用户按"暂停"或切换指标就停；减少动态效果时直接跳到最后一期；
  - 点击国家：滚到国家表里的这一行并高亮 2 秒。
- [ ] **步骤 5：章节轨道**：`SectionRail`（6 个章节）。样式和结果页的流程轨道一致（参考 `.at-rail`、`.at-rnode`）；用 `IntersectionObserver` 让当前章节亮起；放在舞台下面，滚动时贴在页头下面。手机上横向滚动。
- [ ] **步骤 6：图表提质感**：页面上所有 ECharts 选项套用 I4（`labsBar`、`labsGlow`、`labsArea`、`endDot`、`darkTip`、`reveal`），重要的图（"What AI is used for"）通栏。原有的标注、手机规则和测试都要保留。
- [ ] **步骤 7：检查**：跑 `fx/geo.test.ts`、`features/usage` 的测试、typecheck、lint；浏览器在 1440 和 390 截图（包括舞台、轨道和 3 张图），确认页面宽度等于 390，再用 `data-motion="reduced"` 截一张静态画面。然后汇报。

### U2：`/labs/disclosures`（子代理）

**用到：** I4、I5、I7、I8。
**产出：** `swarm` 特效。

- [ ] **步骤 1：蜂群排布，先写测试**（`features/disclosures/swarm.ts` + `swarm.test.ts`）：`layoutSwarm(items: { id: string; t: number; lane: number }[], { width, laneHeight, r, gap, from, to })` 返回 `{ id, x, y }[]`。断言：
  - 任意两点的距离不小于 `2r + gap`；
  - 每个点的 y 都在自己轨道的 ±laneHeight/2 以内；
  - x 随时间单调；
  - 同样的输入得到同样的输出；
  - 轨道满了时多出来的点不再往外挤，而是压在一起，并在结果里标 `overflow: true`；
  - 285 个点的排布在 50 ms 内算完（用 `performance.now` 断言小于 200 ms，留出余量）。
- [ ] **步骤 2：特效 `fx/swarm.js`**：
  - **opts**：`{ items, lanes: [{ vendor, label, color }], from, to, onPick(id), onHover(id | null) }`，每个 item 是 `{ id, t, lane, shape, title, date, kindLabel, domainLabel, domain }`；
  - **实例**：`highlightDomain(domain | null)`（其他点降到 20% 透明度）、`update`、`destroy`；
  - **绘制**：轨道名在左边，时间轴只标年份和季度，手机上只标年份；形状用 `drawGlyph`；
  - **揭示**：按发布顺序落进轨道，一共 1.2 秒。
- [ ] **步骤 3：页面**：
  - 页首换成 `LabsStage`（标题、说明、"Self-reported by the vendor"标签）；
  - 舞台下方是 7 个领域胶囊（`StageChip`），指向和点击都会联动高亮；
  - 点击案例：滚到案例表，打开这一条（复用已有的展开逻辑）；
  - 底部 `StageStats`：案例总数、厂商数、时间范围的月数。
- [ ] **步骤 4：气泡矩阵**：把"厂商 × 类别"热力图换成 ECharts 的散点矩阵：气泡面积正比于数量，`symbolSize = 6 + 26 * sqrt(count / max)`；颜色用厂商色，套用 `labsGlow`；数量写在气泡右边。两个视图的切换保留。纯函数 `bubbleSize(count, max)` 先写测试：0 时为 0（不画），等于 max 时为 32。
- [ ] **步骤 5：其余提质感**：
  - 披露间隔图：发光的菱形，中位数改成一条半透明的带（25%–75% 分位）；
  - 安全评测文档：卡片左侧加厂商色条，框架和等级用统一的小标签；
  - 案例表：形状图标用 `glyphPath` 画成 SVG。
- [ ] **步骤 6：检查**：同 U1 的步骤 7。

### U3：`/sources`（子代理）

**用到：** I5、I8，`useLabsSources()`（来源登记表）。
**产出：** `lineage` 特效；`sourceAreas.ts`；`LicenseBadge`。

- [ ] **步骤 1：对应表，先写测试**（`features/labs/sourceAreas.ts` + 测试）：
  - 定义 `AREAS = ["assess", "trends", "companies", "labs", "library", "chat"]` 和 `SOURCE_AREAS: Record<string, Area[]>`；
  - 测试：已提交的 `sources.json` 里每个来源 id 在表里都至少有 1 个功能区；表里没有登记表之外的 id；每个功能区至少有 1 个来源；
  - `lineageLinks(sources)` 返回 `[sourceId, area][]`，按来源在登记表里的顺序排。

  对应关系按各来源在 `used_for` 里写的用途和页面里实际显示的数据来定，在汇报里列出整张表。
- [ ] **步骤 2：许可证徽章，先写测试**：`licenseKind(license: string)` 把登记表的许可证文字归成 `"cc-by" | "cc-by-sa" | "apache" | "mit" | "public-domain" | "vendor" | "cited"` 之一。用登记表里的全部 33 条许可证文字测试，每条都要有确定的分类。`LicenseBadge` 显示短名，悬停显示全文。
- [ ] **步骤 3：特效 `fx/lineage.js`**：参照 `flow.js` 的写法（SVG 流带加画光点的 canvas）：
  - **opts**：`{ groups: [{ id, label, sources: [{ id, name }] }], areas: [{ id, label }], links, onPick(sourceId), onHover(sourceId | null) }`；
  - **实例**：`highlightSource(id | null)`、`highlightArea(id | null)`、`update`、`destroy`；
  - **布局**：宽度大于等于 640 px 时横向，小于 640 px 时纵向；
  - **揭示**：流带从左向右长出来，600 ms；
  - **光点**：每条流带的光点数和这个来源连到的功能区数成正比。
- [ ] **步骤 4：页面**：
  - 页首换成 `LabsStage`：标题、说明和"Third-party figures are selected…"那句话写在舞台里；右侧 `StagePanel` 显示悬停来源的名称、许可证和署名；底部 `StageStats` 显示来源数、类别数、许可证种类数；
  - 点击来源：跳到 `#<id>` 的卡片；
  - 卡片区：顶部加类别筛选胶囊（浅色样式）和搜索框（按名称、提供方、用途匹配，不区分大小写），宽屏 3 栏，卡片上用 `LicenseBadge`；
  - 筛选不改网址的 hash，好让 `#<id>` 的跳转仍然有效。
- [ ] **步骤 5：检查**：同 U1 的步骤 7。

### U4：结果页、事故页、趋势页的新区块（子代理）

**用到：** I3（`useLabsFile("atlas-tactics")`）、I4、I6、I7。

- [ ] **步骤 1：攻击链，先写测试**（`features/extras/atlasChain.ts` + 测试）：`atlasChain(tactics, techniques)` 返回 16 个 `{ id, name, count, techniques: string[] }`，顺序和 tactics 一致；每个技术按 `tactics` 字段的名称归到战术下（名称对不上的记进 `unmatched`，不丢）；`count` 是这个战术下的技术数。用真实的评估返回值（从本地 API 取一份存成测试夹具，比如 `e5f76a05…` 那次评估）测试：Persistence 下有 2 个技术，Collection 下有 1 个。
- [ ] **步骤 2：ATLAS 区块**：
  - 上面一条横向的攻击链：16 个节点用细线连起来，有技术的节点用主色发光，节点大小随 `count` 变大；
  - 指向节点时，高亮下面列表里属于它的技术；
  - 手机上攻击链横向滚动，或者改成 4 × 4 的网格，二者选一种，并在汇报里说明选了哪种；
  - 列表里每条技术加战术标签和缓解措施标签。
- [ ] **步骤 3：厂商披露卡片**：每个案例一张卡片：
  - 左边 `Ring`（value 为匹配度，颜色为厂商色，中间写百分数）；
  - 形状图标（`glyphPath`）、标题、厂商、日期、"Self-reported by the vendor"标签、报告链接；
  - 卡片两栏排列，手机上一栏。
- [ ] **步骤 4：AI 使用情况**：每个活动下面各厂商一行：
  - 厂商色点加使用占比；
  - Anthropic 的自动化 / 增强用 `SplitBar`；
  - Microsoft 的完成率和影响范围用两个小 `Ring`；
  - 自主程度用 `DotScale`（1–5）。

  数值的选取继续用已有的 `results.ts`（每个数据集最新一期，先列使用占比）。纯函数 `vendorVisuals(metrics)` 把指标归成 `{ share?, split?, arcs?, dots? }`，先写测试，覆盖 3 家厂商的真实单位（Microsoft 是 0–1 的 share，Anthropic 的 autonomy 是 score）。
- [ ] **步骤 5：原因比例条和趋势两张图**：比例条加渐变和入场动画；趋势页的"原因随时间"和"法院判决"套用 I4。"(so far)"、第二坐标轴和手机规则不变，已有的测试全部保留。
- [ ] **步骤 6：事故页**：
  - MIT 严重度改成 5 格的刻度条，仍标 "(AI-rated)"；纯函数 `severityCells(level)` 先写测试，范围外的值要夹到 1–5；
  - OECD 链接、GMF 和 CSET 标签改成统一样式的小标签。
- [ ] **步骤 7：检查**：跑测试、typecheck、lint；浏览器在 1440 截图：结果页（用本地已有的评估 `/checks/e5f76a05-db05-4346-b37d-41156f994997`）、事故页（`/library/incidents/1512` 和 `/library/incidents/23`）、趋势页；结果页的 3 个区块另外在 390 截图。然后汇报。

### U5：公司页（子代理）

**用到：** I4、I6、I7，`/disclosures?vendor=<v>&limit=100`（复用已有的 disclosures 查询钩子）。

- [ ] **步骤 1：纯函数，先写测试**（`features/disclosures/benchmarks.ts`）：
  - `gradePosition(grade)`：A+ 为 1，F 为 0，共 13 级等距（A+、A、A-、…、D-、F），无法识别时为 null；
  - `computeScale(flop)`：返回在 10²⁰ 到 10²⁷ 上的位置，0–1，超出范围的夹到两端，null 或 ≤ 0 时为 null；
  - `vendorTimeline(cases, now)`：返回按月分桶的 `{ month, items: { shape, title }[] }`，时间范围从第一条案例到最后一条。
- [ ] **步骤 2：FLI**：大号等级字母放在 `Ring` 里（value 为 `gradePosition`）；领域等级是一排小标签，用 `--v-ramp-*` 从中性渐到主色，不用红色；链接到报告。
- [ ] **步骤 3：FMTI**：最新一版的总分画成 `HalfGauge`（0–100）；旁边一条 SVG 小折线连起各版本，最后一个点发光；领域分用 `labsBar` 的渐变条。被评实体不止一个时，每个实体单独一组。
- [ ] **步骤 4：Epoch**：数字用 NumberFlow；最大训练算力画在一条 10²⁰–10²⁷ 的对数刻度上（SVG，刻度每 10 倍一格），标出这家公司的位置和数值。
- [ ] **步骤 5：厂商小时间线**：厂商区块里加一条 SVG 小时间线，用 `glyphPath` 画出这家公司的每个案例，悬停显示标题；只在这家公司是 5 家厂商之一时显示。
- [ ] **步骤 6：检查**：跑测试、typecheck、lint；浏览器在 1440 截图看 `/companies/openai`、`/companies/google`、`/companies/microsoft`、`/companies/stability-ai`。然后汇报。

### M9.9：整体审查和上线（主线 + reviewer）

- [ ] **步骤 1**：每个分片提交后，派 reviewer 子代理做两轮审查：先看是否符合设计，再看代码质量；修复后复审。
- [ ] **步骤 2**：在合并后的结果上跑前端 typecheck、lint、test、build，后端单元测试、ruff、`build_vendor_static.py --check`。
- [ ] **步骤 3**：浏览器检查：每个改过的页面在 1440 看一遍；3 个新页面在 390 看一遍（页面宽度等于 390，并对照手机规则）；打开"减少动态效果"看一次静态画面；用 Chrome 的性能面板看一次世界点阵的帧率。
- [ ] **步骤 4**：前端版本改为 1.6.0（`frontend/package.json`、lockfile 根、`frontend/README.md` 的 `Last updated`），后端补丁版本加 1；`PROGRESS.md` 记 M9 里程碑；密钥扫描；合并 `main` 并推送；看 Amplify 和 GitHub Actions 是否成功，再在线上冒烟检查 3 个新页面和一个结果页。
