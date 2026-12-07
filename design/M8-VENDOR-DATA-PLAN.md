# M8 设计：AI 厂商数据与外部数据源

> 状态：设计已获用户确认（2026-12-07），等用户审阅本文件后再写实现计划。
> 本文件是 M8 的设计权威；实现中如有偏离，先在 `PROGRESS.md` 记 Ruling，再改代码，最后同步本文件。

## 0. 目标与范围

在 AIID 快照之外，接入能补充"风险证据"的外部数据和主流 AI 厂商自己发布的数据，并把引用补完整。

| 编号 | 内容 |
|---|---|
| P0 | 补全引用（新增 /sources 页面）；展示快照里已有但没用上的数据：MIT 因果三维（Entity / Intent / Timing）、GMF 技术失败类型、CSETv1 危害等级；事故页加 OECD AIM 交叉链接 |
| P1 | 法院 AI 幻觉案例（不依赖媒体报道的趋势）；公司页加 FMTI、FLI AI Safety Index、Epoch AI 模型数据；MITRE ATLAS 攻击技术和缓解措施；MIT AI Incident Tracker 的最高严重度 |
| P2 | 5 家主流厂商（OpenAI、Anthropic、Google、Microsoft、Meta）的五类数据：使用 / 经济数据、滥用 / 威胁报告、厂商自报的模型事故、模型安全评测目录、透明度统计 |

**不做**：Meta 社区准则执法 CSV（不是 AI 专项，用户已排除）；OECD AIM 整库导入（没有官方批量渠道）；AIAAIC（和 AIID 重复度高）；AVID、DAIL（只作引用）；从 AIID 网站抓取任何数据（使用条款禁止大批量抓取）。

## 1. 用户决定（2026-12-07）

| 问题 | 决定 |
|---|---|
| 纳入哪些类别 | 使用 / 经济、威胁报告、自报事故、安全评测目录、透明度统计；不含 Meta 执法 CSV |
| 威胁报告和自报事故的粒度 | 逐个案例 |
| MIT Tracker 严重度 | 请求一次它网页背后的公开接口，存成本地快照并记 sha256，注明 CC BY 4.0 |
| 界面位置 | 新页面 + 结果页 + 公司页（见 §6） |
| 导航 | 只加一项"AI labs"，下面两个标签页 |
| 交付 | 全部做完一次上线 |
| 架构 | **方案 C：混合**（见 §2） |

## 2. 架构：方案 C 的分工

原则：**凡是要和事故、评估、检索、聊天、公司实体关联的数据，都走后端**（MySQL 是唯一数据源，需要语义检索的另写一份到 Qdrant）；**只用来展示的汇总数据，在构建时生成静态 JSON**，随前端一起发布。

| 数据 | 路径 | 原因 |
|---|---|---|
| MIT 因果三维、GMF、CSETv1（已在库里） | 后端 | 事故详情和评估都要用 |
| OECD 交叉链接、MIT Tracker 严重度 | 后端 | 按 `incident_id` 关联事故；相似事故列表要带严重度 |
| O\*NET 参考表 + 活动级的厂商指标子集 | 后端 | 评估时要把描述匹配到工作活动（embedding） |
| 厂商披露（威胁案例 + 自报事故） | 后端 | 进相似检索、结果页、聊天；披露页的列表和统计也从这里取 |
| MITRE ATLAS | 后端 | 评估和聊天时做语义匹配 |
| FMTI、FLI、Epoch（公司评级） | 后端 | 要按公司 slug 关联，聊天工具也要用 |
| 引用登记表 | 后端 + 静态 | 同一个 YAML 生成两份，见 §5.3 |
| /labs/usage 的图表、各国表、职业表 | 静态 JSON | 只展示，数据量大，不和其他数据关联 |
| 法院幻觉案例趋势 | 静态 JSON | 只在趋势页展示 |
| 安全评测目录、透明度统计 | 静态 JSON | 只在披露页和公司页展示 |

```mermaid
flowchart LR
  subgraph IN[输入]
    PF[固定 sha256 的下载文件]
    YM[knowledge/ 人工整理的 YAML]
    REG[knowledge/sources.yaml 引用登记表]
  end
  PF --> RD[external/ 各数据源 reader，用 pandas 清洗]
  YM --> CV[pydantic 严格校验]
  RD & CV --> ST[导入阶段 ExternalTableStage] --> MY[(MySQL)]
  MY --> IX[索引阶段：onet / atlas / disclosures] --> QD[(Qdrant)]
  MY & QD --> SV[services] --> API[/api/v1/] & ASM[RiskAssessmentService] & CHAT[聊天工具]
  RD & CV & REG --> SB[tools/build_vendor_static.py] --> JS[frontend/public/data/labs/*.json]
  REG --> SRC[SourceCatalog] --> API
  JS --> FE[前端静态页面区块]
  API --> FE
```

两条路径共用 `external/` 里的 reader，所以清洗规则只有一份。

## 3. 数据源清单

sha256 和版本在 S8.1 下载后固定进配置（`ExternalSourcesSettings`）。下面的行数都是 2026-12-07 实际下载后数出来的。

| id | 来源 | 获取方式 | 版本 | 许可 | 规模 | 去向 |
|---|---|---|---|---|---|---|
| `aiid_oecd` | AIID 仓库 `site/gatsby-site/migrations/data/oecd_relationships_2026_07_30.json` | 按 commit SHA 固定的 raw URL | 2026-07-30 | AIID（事实映射） | 1,166 条，覆盖我们 725 个事故（39.5%） | `incident_links` |
| `mit_tracker` | `airi-echarts-visualizations.vercel.app/api/data/incidents?src=incidents-arcola&chartType=incident-list` | 只请求一次，存快照并记 sha256；另写一份来源记录 `<快照>.provenance.json`（接口 URL、请求时间、sha256、条数）；**不请求单个事故的明细接口**，运行时也从不访问它 | 快照日期 | CC BY 4.0（airisk.mit.edu 页脚） | 1,857 个事故；严重度 1:353、2:1039、3:348、4:113、5:4 | `incident_ratings` |
| `charlotin` | damiencharlotin.com/hallucinations/hallucinations/download.csv | 固定 sha256 | 下载日期 | CC BY 4.0 | 2,451 条判决 | 静态 JSON（不存 `Details` 长文本） |
| `fmti` | github.com/stanford-crfm/fmti：`Dec2025_scores.csv`，以及 May2024、Oct2023 两版 | 按 commit 固定 | 3 版 | CC BY 4.0 | 100 项指标 × 13 家公司 | `org_ratings` |
| `fli_index` | futureoflife.org AI Safety Index（Summer 2026 及之前各版） | 人工整理 YAML，只记分数和链接 | 各版 | 没有声明许可，只引用事实 | 9 家公司 | `org_ratings` |
| `epoch` | epoch.ai/data/notable_ai_models.csv | 固定 sha256 | 下载日期 | CC BY 4.0 | 约 8,600 行 | `ai_models` |
| `atlas` | github.com/mitre-atlas/atlas-data `dist/v6/ATLAS-2026.09.yaml` | 按 tag 固定 | 2026.09 | Apache 2.0（已读 LICENSE 文件） | 16 战术、120 技术、88 子技术、40 缓解措施、73 案例 | `atlas_*` + Qdrant |
| `onet` | onetcenter.org `db_30_2_text.zip`（只读 IWA、DWA、Content Model 三张参考表） | 固定 sha256 | 30.2 | CC BY 4.0 | 41 个 GWA、332 个 IWA | `onet_activities` + Qdrant |
| `ms_wwai` | github.com/microsoft/working-with-ai v1.1 | 按 tag 固定 | v1.1 | CC BY 4.0 | IWA 指标 + 785 个 SOC 职业 | 活动级 → 后端；职业 → 静态 |
| `ms_diffusion` | github.com/microsoft/ai-diffusion-report `data/` | 按 commit 固定 | 2026 Q2 | MIT | 各国 4 期 + 美国州、MSA、县 | 静态 |
| `aei` | HF `Anthropic/EconomicIndex` `release_2026_06_26/`（v6）；v4、v5 只取头条指标 | 按 HF revision 固定 | v6（2026-04、05 两个月） | CC BY（数据文档写 CC-BY，HF 卡片标 MIT，按署名处理） | claude_ai 219 MB、1p_api 77 MB | 活动级 → 后端；其余 → 静态 |
| `oai_signals` | cdn.openai.com/signals/data-download-csv.zip | 固定 sha256 | v3.0（2024-07 到 2026-09） | CC BY 4.0 | 24 个 CSV，共约 35 万行 | 活动级（IWA × 季度）→ 后端；其余 → 静态 |
| `oai_jobs` | cdn.openai.com/signals/ai-job-transition-framework-data-download.zip | 固定 sha256 | 2026-04 | CC BY 4.0（Signals 下载页对所有 Signals 数据的声明） | 923 个职业 | 静态 |
| `google_atlas` | ai.google/economy/atlas/embed-report-2026/atlas2026/data/atlas_v1_public_data.zip | 固定 sha256 | v1.0（2026-04 两周的样本） | CC BY 4.0（包内 README） | 754 行职业、269 个地区、2,697 行家庭活动 | 职业 → 后端（SOC 关联）+ 静态；其余 → 静态 |
| `disclosures` | 5 家厂商的威胁报告和自报事故（§7） | 人工整理 YAML | — | 只存事实、厂商的标题、我们自己写的摘要和链接 | 预计 150–250 条 | `vendor_disclosures` + Qdrant |
| `safety_cards` | OpenAI Deployment Safety Hub、Anthropic 系统卡、Google 模型卡和 FSF 报告 | 人工整理 YAML | — | 同上 | 2024–2026 | 静态 |
| `transparency` | OpenAI Trust & Transparency PDF、Anthropic Transparency Hub | 人工整理 YAML，每个数字都带出处 | 半年一期 | 事实 | OpenAI 2023H1–2026H1 | 静态 |

## 4. 后端设计

### 4.1 包结构

```
src/risk_radar/
  external/                 新包：外部数据源（每个子包都有 README）
    base.py                 契约：PinnedSource(url, sha256, version, filename)、PinnedDownloader（从
                            MitigationWorkbookSource 抽出来的通用下载器：已有文件就复用，否则流式下载到 .part，
                            校验哈希后原子改名）、FrameReader 协议 read(path) -> (frame, DataQualityReport)
    schema.py               契约：各张新表对应的帧规格（FrameSpec），沿用 ingestion/schema.py 的写法
    incident_extras/        oecd.py、mit_tracker.py
    onet/                   reference.py（IWA、DWA、GWA 层级）
    usage/                  anthropic.py、openai.py、google.py、microsoft.py：
                            每个文件同时提供 activity_frame()（给后端）和 display_frames()（给静态构建）
    benchmarks/             fmti.py、epoch.py（FLI 走 knowledge 的 YAML）
    atlas/                  reader.py（YAML → 技术、缓解措施、案例、关系）
    legal/                  charlotin.py（只给静态构建用）
  knowledge/
    sources.yaml            引用登记表（§8）
    disclosures/<vendor>.yaml、safety_cards.yaml、transparency.yaml、fli_index.yaml、org_map.yaml
    curated.py              对应的 pydantic 模型和加载器（读取一次，加锁懒加载，和 checklists.py 一样）
tools/build_vendor_static.py  静态 JSON 构建脚本（§5）
```

`mitigations/source.py` 改为调用 `PinnedDownloader`，对外行为不变，现有测试继续通过。这次一并完成，不留两套下载代码。

### 4.2 新表

所有表都带 `AuditMixin`、`SoftDeleteMixin`、`IngestedMixin`，用 `BulkSynchronizer` 按批写入（每批 1000 行），不再出现的行做假删除。

| 表 | 自然键 | 主要列 | 索引 |
|---|---|---|---|
| `incident_links` | (`incident_id`, `source`, `url`) | `external_id` | `incident_id` |
| `incident_ratings` | (`incident_id`, `source`) | `highest_severity`（1–5）、`llm_subdomain`、`ai_system`、`source_snapshot_date` | `incident_id` |
| `onet_activities` | `code` | `level`（GWA / IWA / DWA）、`title`、`parent_code`、`point_id` | `level`、`parent_code` |
| `occupation_activities` | (`soc_code`, `iwa_code`) | `weight`（来自 Microsoft 的 `soc_iwa_weights`） | `iwa_code` |
| `usage_activity_metrics` | (`vendor`, `dataset`, `release`, `period_start`, `iwa_code`, `metric`) | `period_end`、`value`、`unit` | (`iwa_code`, `vendor`) |
| `usage_occupation_metrics` | (`vendor`, `dataset`, `release`, `soc_code`, `metric`) | `soc_level`、`value` | `soc_code` |
| `org_ratings` | (`source`, `edition`, `organization_key`, `metric`) | `organization_slug`（可为空）、`value_num`、`value_text`、`url` | `organization_slug` |
| `ai_models` | `model_key` | `name`、`organization_raw`、`organization_slug`、`publication_date`、`domain`、`training_compute_flop`、`parameters`、`frontier`、`notability` | `organization_slug` |
| `atlas_objects` | `atlas_id` | `kind`（tactic / technique / mitigation / case_study）、`name`、`description`、`platforms`、`maturity`、`point_id` | `kind` |
| `atlas_relations` | (`source_id`, `relation`, `target_id`) | — | `target_id` |
| `vendor_disclosures` | `disclosure_id` | `vendor`、`kind`（threat_case / self_incident / notice）、`title`、`summary`、`category_vendor`、`mit_subdomain`、`mit_risk_domain`、`ai_role`、`setting`、`actor_origin`、`incident_date`、`discovered_date`、`published_date`、`report_title`、`report_url`、`case_url`、`page_ref`、`models`、`organization_slug`、`point_id` | (`vendor`, `published_date`)、`mit_risk_domain`、FULLTEXT(`title`, `summary`) |

- `usage_*_metrics` 只放评估时要用的活动级和职业级子集。按 GLOBAL 统计，规模约几千行；其余汇总走静态 JSON。
- **跨厂商的对齐轴**：SOC 职业大类（2 位码）是四家共同的轴（Google ATLAS 只有 SOC 大类和 broad 码，没有 IWA）；IWA / GWA 是更细的一层，只有 OpenAI、Microsoft、Anthropic 三家有。Google 的 `percentage_of_total` 在不同层级之间不能相加（broad 级不含 "All Other"），任何地方都不对它跨层级求和。
- 厂商披露的向量放在**自己的** collection `disclosures__<model>__<dim>` 里，point id 用 `disclosure_point_id(disclosure_id)`（稳定的 63 位哈希，和 `mitigation_point_id` 同样做法），绝不放进 `incidents__…`（那里的 point id 就是 AIID 事故编号，会冲突）。和 AIID 事故的合并只在服务层进行，每条结果带 `source` 字段；AIID 仍是事故的唯一数据源，分类器的训练数据不受影响。
- 厂商名、外部机构名 → AIID 公司 slug 的对应关系写在 `knowledge/org_map.yaml`，只收确定的对应（和现有别名规则一样，例如不把 alphabet 和 google 合并）。对不上的保留原名，`organization_slug` 为空。

### 4.3 导入阶段

新增一个通用类 `ExternalTableStage(name, source, reader, synchronizer, *, on_data_changed)`：

- 指纹 = 文件 sha256（人工整理的数据用 YAML 内容的 sha256）+ 清洗规则版本；
- 输入不变时跳过；
- 写入数据时触发 `on_data_changed`。

每个数据源只需注册一个实例，不改已有阶段。索引阶段沿用 `IndexMitigationsStage` 的写法，抽成 `IndexCollectionStage`。

| 阶段 | 输入 | 写入 |
|---|---|---|
| `load_incident_links` | `aiid_oecd` | `incident_links` |
| `load_incident_ratings` | `mit_tracker` | `incident_ratings` |
| `load_onet` | `onet` + `ms_wwai` 的 `soc_to_iwas`、`soc_iwa_weights` | `onet_activities`、`occupation_activities` |
| `index_onet` | `onet_activities` 中的 IWA | Qdrant `onet__<model>__<dim>` |
| `load_usage` | `aei`、`oai_signals`、`ms_wwai`、`google_atlas`（各自的活动级 / 职业级子集） | `usage_activity_metrics`、`usage_occupation_metrics` |
| `load_benchmarks` | `fmti`、`epoch`、`fli_index.yaml`、`org_map.yaml` | `org_ratings`、`ai_models` |
| `load_atlas` / `index_atlas` | `atlas` | `atlas_objects`、`atlas_relations`；Qdrant `atlas__…`（技术和缓解措施） |
| `load_disclosures` / `index_disclosures` | `knowledge/disclosures/*.yaml` | `vendor_disclosures`；Qdrant `disclosures__…` |

新阶段都排在现有 8 个阶段之后。`load_incident_*` 依赖 `incidents` 表；快照里没有的 `incident_id` 丢弃，并记入质量报告。

### 4.4 服务

| 服务 | 作用 |
|---|---|
| `SourceCatalog` | 读取 `sources.yaml`，`all()`、`get(id)`、`attribution(ids)` |
| `IncidentService`（扩展） | 详情增加 `links`、`ratings`、`causal`（entity / intent / timing）、`gmf`（known / potential 的 goal、technology、technical failure）、`cset`（harm domain、tangible harm、AI harm level 等），只取已发布的分类 |
| `AnalyticsService`（扩展） | `causal(dimension, granularity)`：只用人工标签，按年统计 |
| `WorkActivityMatcher` | 描述 embedding 后在 IWA collection 里取前 k 个（默认 5）；低于相似度阈值的不算匹配（阈值在 S8.4 用样例校准，写进配置） |
| `UsageService` | `context(text)`：匹配到的 IWA，以及每家厂商在这些 IWA 上的指标；关联职业的 Google 完全自动化比例（SOC 大类）。只描述数字，不合成分数 |
| `DisclosureService` | `search(filters, cursor)` 按时间倒序分页；`similar(text, k)`；`stats()`：厂商 × 类别计数，以及自报事故的披露延迟（发布日期 − 事故日期） |
| `AtlasService` | `techniques_for(text, k)`：返回技术、所属战术、对应缓解措施 |
| `BenchmarkService` | `for_organization(slug)`：FMTI 各版得分、FLI 各版等级、Epoch 统计（模型数、前沿模型数、最新模型、最大训练算力） |

所有结果都是 frozen 类型，缓存键带数据版本（沿用现有约定），相关命名空间加入 `DATA_NAMESPACES`。

### 4.5 和风险评估的结合

`RiskAssessmentService` 通过构造函数可选注入 `UsageService`、`AtlasService`、`DisclosureService`，做法和 `MitigationService` 一样。`AssessmentResult` 新增以下字段，默认都为空，所以以前存下的结果照样能读出来：

- `causal_mix`：相似事故的因果三维构成，按相似度加权，只用人工标签；
- `usage_context`：匹配到的工作活动和各厂商指标；没有足够接近的活动时为空并给出警告；
- `atlas_techniques`：只在前 3 个风险领域包含 "2. Privacy & Security" 时计算；
- `vendor_disclosures`：语义最接近的厂商披露，最多 5 条，有相似度门槛；
- 相似事故的每一条带上 `severity`（MIT Tracker，可为空）。

**风险评分不变**：评分仍然只用 AIID 的分类器和近邻分布，厂商披露不参与评分，也不进 LLM 摘要的 prompt（摘要的引用枚举只包含 AIID 事故编号）。任何一个新服务失败都只产生警告，不会让评估失败。Markdown 报告新增"这类工作的 AI 使用情况""厂商披露的相似案例""ATLAS 攻击技术"三节，各附署名。

### 4.6 接口（`/api/v1`，都是同步端点）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/sources` | 引用登记表 |
| GET | `/incidents/{id}` | 扩展：`links`、`ratings`、`causal`、`gmf`、`cset` |
| GET | `/analytics/causal?dimension=&granularity=` | 因果三维趋势 |
| POST | `/usage/match` | 文本 → 工作活动和厂商指标（受文本长度上限约束） |
| GET | `/disclosures?vendor=&kind=&risk_domain=&query=&cursor=&limit=` | 按时间倒序分页 + `attribution` |
| GET | `/disclosures/stats` | 厂商 × 类别计数、披露延迟 |
| GET | `/atlas/techniques?query=&limit=` | 语义匹配 |
| GET | `/organizations/{slug}/benchmarks` | 公司评级和模型统计 |

凡是返回外部数据的响应都带 `attribution`。参数上限沿用 `max_page_size`、`max_k`、`max_text_chars`。OpenAPI 导出到 `design/openapi-v0.3.0.json`，前端由它重新生成 schema。

### 4.7 聊天工具

新增 4 个工具，在 `ToolRegistry` 里注册，不改 schema 代码（`tool` 的 Literal 在运行时生成）：

- `ai_usage`：文本 → 工作活动和厂商指标
- `vendor_disclosures`：语义检索 + 过滤
- `atlas_techniques`
- `company_benchmarks`

离线规划器的触发关键词：usage / adoption / automate、disclosed / threat report / misuse / misalignment、attack technique / ATLAS、rating / transparency index / safety index。回答里写厂商披露时用标题和出处，不写内部 id（和缓解措施的规则一致）。

## 5. 静态 JSON 路径

### 5.1 构建脚本

`tools/build_vendor_static.py`：

- 用 `PinnedDownloader` 取文件（已有就复用），调用各 reader 的 `display_frames()` 和 `knowledge/curated.py`，用 pandas 聚合后写入 `frontend/public/data/labs/`；
- `--check` 模式只比较、不写文件：输出和已提交的文件不一致时以非零状态退出。

确定性：键排序、浮点数统一保留 4 位有效数字、不写生成时间（只写输入 sha256 列表），所以输入不变时重新生成不会产生 diff。

### 5.2 输出文件（预算：合计不超过 1.5 MB）

| 文件 | 内容 |
|---|---|
| `sources.json` | 引用清单（§5.3） |
| `usage-activities.json` | GWA 级的使用占比：OpenAI（IWA 汇总到 GWA，GLOBAL，按季度）、Microsoft（`share_user` 汇总到 GWA）、Anthropic（O\*NET 第 3 层 GWA 的 pct，v6） |
| `usage-automation.json` | Anthropic 自动化 / 辅助比例（v4–v6，能取到几版就取几版）；Google 各职业大类的完全自动化比例；OpenAI Ask / Do / Express 的月度变化；Microsoft 各 GWA 的完成率和影响范围 |
| `usage-work-share.json` | OpenAI 每月工作相关消息的占比；Anthropic `use_case_work_pct`；Google 的工作占比 |
| `usage-geography.json` | 按 ISO 3166-1 alpha-2 汇总：Microsoft 4 期使用率、Google 工作占比 / 强度五分位 / 前 3 语言 / 前 3 职业、Anthropic 人均使用指数、OpenAI 季度排名 |
| `usage-occupations.json` | 以 SOC 大类为共同轴，四家并排：Google `percentage_of_total`（只用 broad 级，不跨层级相加）和任务覆盖率分层、Anthropic `soc_occupation` 大类占比、Microsoft 适用分（大类汇总 + 前 20 个职业）、OpenAI 转型原型（按就业人数加权的占比） |
| `legal-ai-cases.json` | 每月判决数，按当事方、幻觉类别、处理结果拆分 |
| `safety-cards.json` | 安全评测目录 |
| `transparency.json` | 半年一期的透明度数字 |

国家代码统一用 alpha-2。Microsoft 用的是经济体名称，AEI 用的是 alpha-3。对应关系写成一份显式的小表 `knowledge/geo_aliases.yaml`（经济体名称和 alpha-3 → alpha-2，约一两百行，不新增依赖）；另有一份显式的忽略清单，只放 "World"、地区合计这类汇总行。构建时遇到既不在对应表也不在忽略清单里的名称，直接报 `DataQualityError` 并停止，不会让对不上的国家悄悄从图表里消失。

前端用手写的 zod schema（`frontend/src/data/labsSchemas.ts`）校验。vitest 会用这些 schema 解析已提交的 JSON，所以构建脚本的输出和前端 schema 不一致时测试会失败。数据用 react-query 按页面懒加载，URL 带 `?v=<sources.json 里的 registry_sha256>`，内容变了就不会命中旧缓存。

### 5.3 署名只有一套

- 唯一的登记表是 `knowledge/sources.yaml`，每条有：`id`、`name`、`provider`、`version`、`retrieved`、`license`、`license_url`、`url`、`citation`、`bibtex`（可选）、`attribution`（一行署名）、`used_for`。
- 后端 `SourceCatalog` 读取它，供 `GET /sources`、各接口的 `attribution` 字段和 Markdown 报告使用。
- 构建脚本把它原样写成 `sources.json`，另加 `registry_sha256`（YAML 文件的 sha256）；其他静态 JSON 只写 `source_ids`，不各自重复写署名。
- /sources 页面读 `sources.json`，所以后端断开时也能显示；静态区块按 `source_ids` 从同一份清单里取署名。
- 单元测试校验：已提交的 `sources.json` 里的 `registry_sha256` 必须等于当前 YAML 的 sha256，`source_ids` 都必须在登记表里。改了登记表却没重新生成，测试就会失败。

## 6. 前端

### 6.1 路由和导航

- `NAV` 新增一项 `AI labs`，链接到 `/labs/usage`，并且在 `/labs` 下的页面都保持选中。两个标签页 `/labs/usage` 和 `/labs/disclosures` 用的组件和 Library 的标签页相同（抽一个通用的 `RouteTabs`）。手机底栏从 5 项变成 6 项。
- `/sources` 不进导航，从模型页的"数据来源"区和页脚进入。
- 界面文字全部是英文，都写进 i18n 文本库。

### 6.2 新页面

**/labs/usage**（数据来自静态 JSON），共六部分：

1. 开头说明和关键数字：几家厂商、各自的时间范围、样本口径。
2. "AI 被用来做什么"：按 GWA 大类并排比较 3 家有 IWA 数据的厂商（OpenAI、Microsoft、Anthropic）的占比，可切换用占比还是排名；Google 没有 IWA，出现在第 6 部分的职业对比里。
3. 自动化和辅助：Anthropic 分版本对比、OpenAI 的 Do 占比月度变化、Google 各职业大类的完全自动化比例。
4. 工作与非工作用途的占比随时间的变化。
5. 各国：可搜索的排行表 + 前 20 个国家的柱状图。不画地图，免得新增地图库。
6. 职业：以 SOC 大类为共同轴，四家厂商并排比较；另列 OpenAI 转型原型的就业占比、Microsoft 适用分最高的职业。

每个图下面注明口径、局限和来源。

**/labs/disclosures**（列表和统计来自后端，安全评测和透明度来自静态 JSON），共六部分：

1. 时间线：横轴是发布日期，颜色区分厂商，形状区分类型（威胁案例、自报事故）。
2. 厂商 × 类别热力图。
3. 自报事故的披露延迟：每条一个点，纵轴是天数。
4. 透明度统计：半年一期的折线（政府数据请求、NCMEC 举报、封号、申诉）。
5. 安全评测目录：按厂商、日期排列，写明达到的安全等级。
6. 可筛选的案例表：厂商、类型、MIT 领域、关键词，链接到原文。

### 6.3 现有页面

| 页面 | 改动 |
|---|---|
| 事故页 | 严重度徽章（MIT Tracker，注明是 LLM 分类）；"OECD AIM 也收录了"链接；GMF 失败类型；CSET 危害等级；因果三维 |
| 结果页 | 相似事故带严重度；新增"相似事故的成因"（AI 还是人、故意还是无意、部署前还是部署后）；新增"这类工作的 AI 使用情况"；新增"ATLAS 攻击技术"（条件见 §4.5）；新增"厂商披露的相似案例"（标注"厂商自报"，并说明不参与评分） |
| 趋势页 | 因果三维按年份的变化；法院 AI 幻觉判决按月的数量，和 AIID 第 3 领域（错误信息）的事故数并排，作为不依赖媒体的对照 |
| 公司页 | 有数据就显示"评级"区：FMTI、FLI、Epoch。5 家厂商另有"厂商披露"区：使用数据的要点（链接到 /labs/usage）、披露数量（链接到 /labs/disclosures 并带上厂商筛选）、最近的安全评测、透明度数字 |
| 模型页 | "数据来源"区改为从登记表生成，链接到 /sources |
| /sources | 按类别列出所有来源：名称、提供方、版本、许可、用途、引用；可以复制 BibTeX |

### 6.4 设计约束（沿用现有规则）

- 只用 Frost Teal 一套配色。红色只表示高风险、出错和删除；图表的数据系列里不用红色和紫色。
- 厂商用固定的 5 个系列色，所有图表中同一厂商颜色相同。
- 动效遵守"减少动态效果"设置。
- 手机（390×844）：
  - 图表的标注不能超出绘图区，并且要限制在边界内；
  - 最后一根柱子的标注右对齐，标注之间不能重叠；
  - 表格可以横向滚动；
  - 页头上面不能盖半透明条。

## 7. 人工整理的数据

### 7.1 资料范围（2024-01 到 2026-12）

| 厂商 | 威胁案例 | 自报事故 | 安全评测目录 | 透明度 |
|---|---|---|---|---|
| OpenAI | "Disrupting malicious uses of AI" 共 8 份（2024-02、2024-05、2024-10、2025-02、2025-06、2025-10、2026-02、2026-06），以及之后单独发布的案例页 | Misalignment reports（26 份报告 + 3 条通告） | Deployment Safety Hub | 政府数据请求、NCMEC 举报（2023H1–2026H1） |
| Anthropic | 威胁情报报告（截至 2026-09 版） | 对齐评估：越权访问第三方系统的 4 起事故（2026-09）、意外行为调查（2026-10）、UK AISI 测试事件（2026-08） | 系统卡 / 模型报告 | Transparency Hub |
| Google | GTIG：2025-01 的 Adversarial Misuse 报告，以及 AI Threat Tracker 各期 | — | 模型卡 + FSF 报告 | — |
| Microsoft | 2024-02 "Staying ahead of threat actors in the age of AI"，以及 Digital Defense Report 里的 AI 章节（由整理子代理核实是否有可用内容；没有就在 PROGRESS 里记一笔） | — | — | — |
| Meta | Adversarial Threat Report 里明确写到用了 AI 的部分和网络；每个网络的索引用 `meta/threat-research` 仓库 README 的表格（日期、来源国、目标）和对应的 `indicators/*.md` 页面。仓库里的 `index.json` 只有 11 条 IOC 文件记录，没有 AI 标记，不使用。Meta 和其他厂商一样人工整理，不是自动导入 | — | — | — |

### 7.2 收录规则

- 只收原文**明确写了用到 AI**（滥用 AI、借 AI 实施，或者 AI 本身就是攻击目标）的案例。`ai_role` 取 `misused`、`target`、`both` 之一。
- 自报事故按 `setting` 分类：`training`、`evaluation`、`internal_deployment`、`external_deployment`。**实验性模拟（例如 agentic misalignment 的模拟场景）不收**。
- 每条必须有 `report_url`、`page_ref`（页码或小节名）、`published_date`。自报事故还要尽量写 `incident_date` 和 `discovered_date`。
- **优先用每个案例单独的页面**：OpenAI 的滥用案例页和 misalignment 报告都是一个案例一个 URL，填进 `case_url`（必填），核对时直接对照这个页面。只有厂商没有单独案例页时（例如 Anthropic、Google、Meta 的部分报告）才从 PDF 整理，这时 `page_ref` 必须写到页码。
- `title` 用厂商原来的案例名（短标题）；`summary` 是我们自己写的，不超过 2 句，不照抄、不改写原文句子。
- `mit_subdomain` 只能从 MIT 的 24 个子领域里选；`category_vendor` 保留厂商自己的分类标签。
- 拿不准的条目不收，记进 PROGRESS 待办。

### 7.3 流程和质量控制

1. 每家厂商的资料交给一个整理子代理，每个子代理只写 `knowledge/disclosures/<vendor>.yaml`，先整理有单独案例页的，再整理 PDF。安全评测和透明度另交一个子代理。
2. 另派一个核对子代理，逐条检查链接能否打开，并按 10% 抽样回原文核对日期、类别和摘要是否属实；不合格率超过 5% 的厂商整份返工。
3. 导入时用 pydantic 严格校验：枚举值、日期顺序（发现日期不早于事故日期，发布日期不早于发现日期）、URL 格式，`disclosure_id` 不能重复（格式 `<vendor>-<yyyy>-<slug>`）。不合格时整个阶段失败，不会部分写入。

## 8. 许可与署名

- CC BY 和 CC BY-SA 的来源：凡是出现数据的地方都要有署名。接口用 `attribution` 字段；页面在数据区块下方写署名；报告每节末尾写署名。
- Apache 2.0（ATLAS）和 MIT（Microsoft Diffusion）：/sources 页面注明许可和版权方。
- FLI：没有声明许可，只引用分数和等级（事实）并注明出处，不转载报告内容。
- 厂商报告：只存事实、厂商的短标题、我们自己写的摘要和链接，不存原文段落。
- Charlotin：不存 `Details` 长文本。
- 公司页同时出现事故数和外部评级时，必须写明"事故数主要反映部署规模和媒体关注度，不代表安全水平"，不能并排放置来暗示二者相关。

## 9. 交付

### 9.1 分支和上线

- 用户选择全部做完一次上线，而推送到 `main` 会自动部署后端（GitHub Actions）并构建前端（Amplify）。所以 M8 的每一步都在分支 `m8-vendor-data` 上提交并推送（推送分支不触发部署），全部验收后再合并到 `main`，一次上线。这一条记为 Ruling。
- 线上数据：在本地完整导入后，用 `deploy/export-data.sh` 导出，再用管理员 SSH 在 apps-1 上运行 `import-data.sh`。已核对脚本：MySQL 用 `mysqldump --databases risk_radar` 整库导出，新表会自动带上；Qdrant 只导出 `PREFIXES` 里列出的 collection（现在是 `incidents__`、`mitigations__`），所以 **S8.1 定义新 collection 前缀时，同一步就把 `onet__`、`atlas__`、`disclosures__` 加进 `PREFIXES`**；`import-data.sh` 会恢复归档里的所有快照，不用改。
- 工作区里 `frontend/src/features/trends/options.ts` 有一处不是 M8 的未提交改动。M8 的提交不包含它，也不覆盖它。

### 9.2 步骤（在分支上，每步提交时升补丁版本号；合并时为 v0.3.0 / web 1.5.0）

| 步骤 | 内容 | 负责 | 验收 |
|---|---|---|---|
| S8.0 | 本设计文档、PLAN / PROGRESS 更新 | 主线 | 用户审阅通过 |
| S8.1 | 契约：`ExternalSourcesSettings`（固定 url / sha256 / 版本）、新表、domain DTO、`external/base.py` 和 `schema.py`、`PinnedDownloader`（mitigations 改用它）、`knowledge/sources.yaml` 和 `curated.py` 的模型、`ExternalTableStage` 和 `IndexCollectionStage` 骨架；`deploy/export-data.sh` 的 `PREFIXES` 加上新 collection 前缀 | 主线 | `create_all` 在 SQLite 上成功；mitigations 的现有测试通过；ruff 通过 |
| S8.2 | 事故附加数据：OECD、MIT Tracker 的 reader 和导入阶段（含来源记录）；详情接口扩展（因果、GMF、CSET）；`/analytics/causal`；起草一封发给 airisk@mit.edu 的邮件（说明用途、署名方式，询问有没有正式导出），由用户发送，以后有正式导出就换过去 | 子代理 | 重复导入 0 写入；未知 `incident_id` 计入质量报告；接口测试 |
| S8.3 | P1：FMTI、Epoch、FLI YAML、`org_map`；ATLAS 的 reader、导入和索引；Charlotin 的 reader | 子代理 ×2 | 同上；ATLAS 的数量和 2026.09 版本一致 |
| S8.4 | 使用数据：O\*NET 参考表和索引；四家厂商的 reader（活动级和展示两种输出）；`WorkActivityMatcher` 阈值校准 | 子代理 ×2 | 每个 reader 都有真实格式的小样本测试；阈值用 20 条样例描述校准，结果记进 PROGRESS |
| S8.5 | 人工整理：5 份 disclosures YAML、安全评测、透明度；核对子代理抽样 | 子代理 ×6 + 核对 | §7.3 的质量门槛 |
| S8.6 | 服务、评估集成、接口、报告、聊天工具；OpenAPI 导出 | 子代理 | 各服务的正常、边界、错误三类测试；以前存下的评估结果仍能读出；评分结果不变（回归测试） |
| S8.7 | 静态构建脚本 + 生成的 JSON；前端各页面和区块（按页面分给多个子代理） | 子代理 ×4 | `--check` 通过；zod 测试通过；前端类型检查、代码检查、测试、构建全部通过 |
| S8.8 | 集成验证：本地完整导入；`pytest -m integration`；浏览器检查（新页面看 1440 和 390，改过的旧页面看 1440）；独立审查子代理审查，修复问题；导出、导入脚本适配 | 主线 + reviewer | 重复导入除 acquire 外全部跳过；审查发现的问题都已修复 |
| S8.9 | 合并 `main`、自动部署、线上数据导入、冒烟检查（`/ready`、新接口、新页面） | 主线 | 线上新页面和接口正常；README、各包 README、PROGRESS 已更新 |

S8.2–S8.5 可以在 S8.1 完成后并行；S8.6 依赖 S8.2–S8.5；S8.7 的静态构建部分只依赖 S8.3、S8.4 的 reader，前端部分依赖 S8.6 导出的 OpenAPI。

## 10. 测试

- reader：每个数据源都有真实格式的小样本（放在 `tests/fixtures/external/`），覆盖正常数据、缺列（`DataQualityError`）、坏行（修复或丢弃并计数）。
- 导入阶段：同样的输入重复导入为 0 写入；改一行得到 1 次更新；不再出现的行做假删除。
- 人工整理的 YAML：校验规则的单元测试（非法枚举、日期顺序、重复 id）；另有一个测试直接加载仓库里真实的 YAML，确保随仓库发布的数据始终合法。
- 服务：匹配阈值的边界；任何新服务失败时评估照常完成并给出警告；评分回归（相同输入在 M8 前后的 `ranked_risks` 完全一致）。
- 接口：正常、参数越界、404 三类；`attribution` 字段存在。
- 静态路径：`build_vendor_static.py --check`；zod 解析已提交的 JSON；`registry_sha256` 一致性。
- 前端：纯逻辑部分（数据整形、国家搜索、筛选和 URL 同步）写 vitest；页面用浏览器人工验收。

## 11. 风险与局限

| 风险 / 局限 | 对策 |
|---|---|
| 使用数据只覆盖各厂商自己的平台，口径不同（消费版、API、企业版各不相同） | 只并排展示，不合成指标，也不和事故数算相关性；每个图注明口径 |
| AEI v4/v5 的原始格式和 v6 不同 | 跨版本只做能对齐的头条指标；S8.4 核对后把实际做到的范围记进 PROGRESS |
| MIT Tracker 的接口没有官方文档，可能失效 | 只请求一次，之后一直用本地快照（固定 sha256）；页面注明严重度是 LLM 分类结果 |
| 威胁报告和自报事故都是厂商自己选择披露的 | 页面写明"只说明厂商披露了什么，不代表真实发生了多少"；不参与风险评分 |
| 人工整理可能出错 | 每条都有出处和页码；抽样核对；校验规则 |
| 机构名对应错误（例如 Google 和 Google DeepMind） | `org_map.yaml` 只收确定的对应，拿不准的不合并 |
| 合并时改动量很大 | 分支上每步都跑测试并提交；合并前做独立审查 |
| 线上内存（8 GB 机器，Qdrant 限制 512 MB） | 新增的 collection 很小（IWA 332 条、ATLAS 约 250 条、披露不超过 300 条）；导入后检查 Qdrant 内存 |
