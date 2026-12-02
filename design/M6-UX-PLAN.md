# M6 前端：用户场景、交互与设计库规划

最后更新：v0.1.6（风格实验阶段）。产品事实见 `PRODUCT.md`；视觉风格在 `design/style-lab/` 里挑选，选定前不写 React 代码。

## 1. 用户场景（use case）

| 编号 | 谁 | 想做什么 | 最短路径（操作次数） | 成功标准 |
|---|---|---|---|---|
| UC1 | 准备上线 AI 功能的产品经理或开发者 | 粘贴一段系统描述，看主要风险和该做什么 | 粘贴 → 点"Check risks"（2 步） | 约 9 秒内首屏看到排名第一的风险、它的依据（事故编号）和第一条措施 |
| UC2 | 同上 | 把结果带走 | 结果页点"Export report"或"Copy link"（1 步） | 下载 Markdown 报告；链接能在别的电脑打开同一份结果 |
| UC3 | 做采购或合规审查的人 | 查一家公司出过哪些事 | Ctrl K → 输入公司名 → 回车（3 步） | 看到公司的事故时间线、风险构成和事故列表，每条都能打开原文 |
| UC4 | 所有人 | 追问一个具体问题 | 任意页面点"Ask"，输入问题（2 步） | 回答里的每个事故编号都能点开；结果页的"Ask about this"会带上当前这次检查 |
| UC5 | 课程老师 / 助教、公众 | 看整体趋势 | 顶部点"Trends"（1 步） | 4 个以上能交互的图表；悬停看数值；数据局限写在图旁边 |
| UC6 | 审查者、开发者 | 查事故库或措施库 | "Library" → 筛选风险类型 / 年份 / 实施方 | 列表能排序、筛选；详情在侧栏打开，不离开列表 |
| UC7 | 老师 / 助教 | 了解模型靠不靠谱 | "Model"（1 步） | 看到指标、各类别表现和数据局限 |
| UC8 | 所有人 | 出错时知道怎么办 | — | 出错信息出现在固定的提示区；说清楚哪里错了、下一步怎么做，并带上请求编号 |

## 2. 页面和路由

```mermaid
flowchart LR
  A["/ Assess"] -->|Check risks| R["/checks/:id Results"]
  R -->|incident| I["事故详情（弹窗或侧栏）"]
  R -->|Ask about this| C["聊天侧栏（任意页面都能打开）"]
  R -->|Export / Copy link| T["提示区：Report exported / Link copied"]
  S["Ctrl K 搜索"] --> O["/companies/:slug 公司"]
  S --> I
  S --> A
  N["顶部导航"] --> TR["/trends"]
  N --> L["/library 事故库 / 措施库"]
  N --> M["/model"]
  X["任何未知地址"] --> E404["404 页面"]
```

- 一级导航只有 5 项：Assess（首页）、Trends、Companies、Library、Model。"Ask" 和搜索在每一页都能用。
- 结果页的地址就是分享链接（`/checks/<assessment_id>`）；"最近的评估"存在浏览器本地（最多 20 条，可以清空），不需要登录。
- 错误页：404（未知地址）、500（页面出错，由 React 的 ErrorBoundary 接住）、503（后端 `/ready` 不可用）、离线（浏览器断网时显示顶部横幅，恢复后自动消失）。

## 3. 交互原则

- **重要信息先看到**：结果页首屏只放三样东西：一句话结论、排好序的风险、对应的证据编号；相似事故和缓解措施紧跟其后；检查清单默认折叠。
- **少用文字**：用图标加悬停提示代替说明文字（分数怎么算、风险类型是什么意思、标签是不是模型猜的）；长内容折叠起来，点开或悬停才显示。
- **每个操作都有反馈**：按钮按下 90 ms 内有反应；复制、导出、保存这类看不见结果的操作用提示框告诉用户；超过 300 ms 的加载显示骨架屏；一次评估大约 9 秒，期间显示进行到哪一步。
- **固定提示区**（位置在风格实验页里可以切换，默认右上角）：
  - 成功：绿色，4.5 秒后消失
  - 信息：主色，4.5 秒
  - 注意：琥珀色，6 秒
  - 错误：预留的警告红，不会自动消失，带请求编号和"Try again"
  - 表单错误除了弹提示，输入框下方也会显示同样的错误。
- **预留警告色**：红色只用来表示"高风险""出错""删除"这三种意思，而且总是和图标、文字一起出现。图表、链接、品牌标识、装饰都不能用红色。
- **键盘**：Ctrl K 打开搜索；Ctrl Enter 提交描述；Esc 关闭弹窗或侧栏；所有能操作的元素都有清晰的焦点框。
- **动效**：
  - 每个页面最多一个"揭示"动画（结果出来时）；其余动效都是对用户操作的回应。
  - 时长统一取自动效库：按压 90 ms、悬停 160 ms、侧栏 240 ms、重新排序 360 ms、揭示 600 ms。
  - 系统开启"减少动态效果"时只保留短暂的淡入淡出。

## 4. 五个设计库（先在实验页里落地，之后原样搬进 React）

| 库 | 实验页里的文件 | React 里的形态 | 一键切换方式 |
|---|---|---|---|
| 颜色库 | `lib/colors.css` | `src/design/tokens/colors.css` 加上类型化的角色名 | 根元素的 `data-palette` 属性 |
| 文本库 | `lib/strings.en-US.js` | react-i18next，`src/i18n/en-US.json`；用 ESLint 规则禁止直接写死的文字 | 切换语言（实验页用伪语言 en-XA 演示） |
| 文字样式库 | `lib/type.css`（`.ts-*`） | 同一份 CSS，加一个 `<Text variant>` 组件 | 每种风格对应一组字体变量 |
| 组件库 | `lib/components.css` + `lib/core.js` 里的 `ui.*` | `src/components/ui/*`：基于 Radix 原语、shadcn/ui 的写法（代码复制进项目，归我们自己维护） | 只读 token，不写死任何值 |
| 动效库 | `lib/motion.css` | 同一份 token，加上 `src/design/motion.ts`（Motion 的预设、`useReducedMotion`） | 修改 `--m-*` / `--e-*` 就能全局生效 |

## 5. 技术栈（优先用现成的开源库，不重复造轮子）

| 需求 | 选择 | 许可证 |
|---|---|---|
| 构建 | Vite + React + TypeScript | MIT |
| 路由 | React Router v7 | MIT |
| 请求与缓存 | TanStack Query，并用 `openapi-typescript` 从后端 OpenAPI 生成类型 | MIT |
| 基础组件（提示、弹窗、侧栏、标签页、下拉） | Radix UI Primitives，用 shadcn/ui 的方式组织 | MIT |
| 提示框 | sonner | MIT |
| 搜索面板 | cmdk | MIT |
| 图表 | Apache ECharts + echarts-for-react | Apache-2.0 / MIT |
| 表格 | TanStack Table + TanStack Virtual | MIT |
| 图标 | lucide-react | ISC |
| 动效 | Motion（`motion/react`），数字滚动用 NumberFlow | MIT |
| Markdown（摘要、聊天） | react-markdown + remark-gfm | MIT |
| 测试 | Vitest + Testing Library；Playwright 做冒烟测试 | MIT / Apache-2.0 |

## 6. 需要后端配合的改动（选定风格后和前端一起做）

1. `GET /api/v1/stats/overview`：返回事故数、报道数、人工标注数、措施数、快照日期、模型版本。现在没有返回总数的接口，看板上的数字没有数据来源。
2. 公司显示名：现在是把 slug 转成首字母大写（"Openai"），应该改用 AIID 原始的实体名（"OpenAI"）。
3. 风险等级 `level` 由后端给出：实验页暂时按分数 ≥ 0.25 记为 High、≥ 0.12 记为 Elevated；阈值放在后端，报告、LLM 摘要和前端才能保持一致。
4. 聊天会话可以带上 `assessment_id`，让"Ask about this"直接基于当前这次检查回答。
5. 事故库列表：需要支持关键词搜索、风险类型和年份筛选，并返回总数。现在只有游标分页和语义搜索。
6. CORS：在配置里加上 Vite 开发地址。

## 7. 风格实验页

`design/style-lab/index.html`：同一份真实数据，配上 5 种风格 × 8 套配色（5 浅 3 深），可以切换 Assess / Results / Trends / Chat / 错误页 / System（五个库的展示）这几页，以及提示框位置、伪语言和减少动态效果。风格来源和取舍见各风格的"About"弹窗；所有引用见"Credits"和 `design/style-lab/CREDITS.md`。
