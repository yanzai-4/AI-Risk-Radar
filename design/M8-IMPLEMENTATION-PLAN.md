# M8 实现计划（总计划）

> **给执行的 AI**：必须使用的流程：superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans，按任务逐个执行。步骤用复选框（`- [ ]`）跟踪。
> 本文件是总计划：全局约束、文件结构、任务图、**跨任务接口（契约）**、S8.1 契约任务的完整步骤、汇合与上线任务。S8.2–S8.7 各有一份分计划（`design/m8-plans/`），分计划只能消费这里定义的接口；需要改接口时，由主线先改本文件和契约代码，再继续。

**目标**：按 `design/M8-VENDOR-DATA-PLAN.md` 接入外部数据源和 5 家 AI 厂商的公开数据，后端版本 v0.3.0，前端 web 1.5.0。

**架构**：方案 C。凡是要和事故、评估、检索、聊天、公司实体关联的数据，经 `external/` 的 reader 清洗，通过通用导入阶段 `ExternalTableStage` 写入 MySQL，需要语义检索的再由 `IndexCollectionStage` 写入 Qdrant 各自的 collection。只用来展示的汇总数据由 `tools/build_vendor_static.py` 用同一套 reader 生成静态 JSON，提交进仓库。署名只有一份登记表 `knowledge/sources.yaml`。

**技术栈**：Python 3.12、pandas 3、SQLAlchemy 2.1、pydantic 2、httpx、Qdrant、fastembed；前端 React + Vite + zod + ECharts。**不新增任何依赖。**

**设计**：`design/M8-VENDOR-DATA-PLAN.md`（执行者两份都要读）。

## 全局约束

- Python 一律用 `.venv/Scripts/python.exe`；单元测试 `.venv/Scripts/python.exe -m pytest`；lint `.venv/Scripts/python.exe -m ruff check src tests tools` 和 `.venv/Scripts/python.exe -m ruff format --check src tests tools`。
- 每个类、每个函数 / 方法都有一句英文 docstring；每个包有 `README.md`（用途、主要类、不变式、`Last updated: vX.Y.Z`），和代码在同一个提交里更新。
- 第三方异常只在适配层捕获，转换成 `risk_radar.core.errors` 里的类型，用 `raise ... from exc`。
- 每个外部调用都有超时；瞬时失败走 `RetryPolicy`；LLM 只经 `StructuredOutputRunner`（M8 不新增 LLM 调用）。
- 日志用 `risk_radar.core.logging.get_logger(__name__)`：DEBUG 细节、INFO 里程碑、WARNING 重试 / 降级 / 数据修复、ERROR 失败带 `exc_info`。
- 不允许模块级可变状态；每个工作单元一个 SQLAlchemy session；懒加载单例要加锁。
- 数据库：删除一律假删除；审计列和 `audit_log` 必须有；查询参数化；keyset 分页；每批 1000 行。
- 测试：pytest、确定性、不联网；覆盖正常、边界、非法输入；Fake 只放在 `tests/`。
- **共享契约只由主线修改**：`core/`、`cache/`、`domain/`、`db/models.py`、`db/unit_of_work.py`、所有 `*/base.py`、`ingestion/schema.py`、`external/schema.py`、`knowledge/curated.py`、`knowledge/sources.py`、`container.py`（S8.6 单独执行时可以改 container）。
- **风险评分不变**：`RiskAssessmentService` 的排名分数只用 AIID 分类器和近邻分布；厂商披露和外部数据既不参与评分，也不进 LLM 摘要的 prompt。
- 厂商披露的向量只放在 `disclosures__…` collection，绝不放进 `incidents__…`。
- 凡是返回外部数据的接口响应，都带 `source_ids` 或 `attribution`（由 `SourceCatalog` 生成）。
- 不存报道正文、不存 Charlotin 的 `Details` 列；厂商披露的 `summary` 是我们自己写的，不超过 2 句。
- 前端：界面文字全部是英文，写进 i18n 文本库；只用 Frost Teal 配色；红色只表示高风险、出错和删除；图表系列不用红色和紫色；5 家厂商固定用 5 个系列色；遵守"减少动态效果"；手机 390×844 下图表标注不超出绘图区、最后一根柱子的标注右对齐、标注之间不重叠。
- 分支：所有提交都在 `m8-vendor-data` 上，推送分支；S8.9 之前**绝不推送 `main`**（推送 `main` 会自动部署）。
- 提交信息：`vX.Y.Z 📌 <英文摘要>`，正文用英文 bullet 写给下一个 AI。子代理不提交；主线审查后提交，按提交顺序取下一个补丁版本号（S8.1 = v0.2.4，之后依次 +1）；S8.9 合并时为 v0.3.0 / web 1.5.0。
- 工作区里 `frontend/src/features/trends/options.ts` 的未提交改动不属于 M8，任何提交都不能包含它（用 eval 的 `commit` 命名空间提交，只会带上自己写的行）。

---

## 执行方式与分计划

| 步骤 | 计划文件 | 执行者 | 依赖 |
|---|---|---|---|
| S8.1 契约 | 本文件 §S8.1 | 主线 | — |
| S8.2 事故附加数据 | `design/m8-plans/S8.2-incident-extras.md` | 子代理 | S8.1 |
| S8.3 评级、ATLAS、法院案例 | `design/m8-plans/S8.3-benchmarks-atlas-legal.md` | 子代理 ×2 | S8.1 |
| S8.4 使用数据和 O\*NET | `design/m8-plans/S8.4-usage.md` | 子代理 ×2 | S8.1 |
| S8.5 人工整理 | `design/m8-plans/S8.5-curation.md` | 子代理 ×6 + 核对 | S8.1 |
| J1 导入阶段接线 | 本文件 §J1 | 主线 | S8.2–S8.5 |
| S8.6 服务、评估、接口、聊天 | `design/m8-plans/S8.6-services-api-chat.md` | 子代理 | J1 |
| S8.7a 静态 JSON 构建 | `design/m8-plans/S8.7a-static-builder.md` | 子代理 | S8.3、S8.4 的 reader |
| S8.7b 前端 | `design/m8-plans/S8.7b-frontend.md` | 子代理 ×4（按页面分） | S8.6 的 OpenAPI、S8.7a 的 zod schema |
| S8.8 集成验证 | 本文件 §S8.8 | 主线 + reviewer | 全部 |
| S8.9 上线 | 本文件 §S8.9 | 主线 | S8.8 |

```mermaid
flowchart LR
  S81[S8.1 契约] --> S82[S8.2] & S83[S8.3] & S84[S8.4] & S85[S8.5]
  S82 & S83 & S84 & S85 --> J1[J1 接线 + 完整导入]
  J1 --> S86[S8.6]
  S83 & S84 --> S87a[S8.7a]
  S86 & S87a --> S87b[S8.7b]
  S87b --> S88[S8.8] --> S89[S8.9]
```

调研时下载的样本文件在 `data/raw/_probe/`（git 不跟踪）。分计划编写者和执行者都可以用它们核对列名；正式导入一律走 `PinnedDownloader`。

---

## 文件结构

新建（S8.1 = 本文件；其余写明所属分计划）：

```
src/risk_radar/
  domain/external.py                     S8.1  外部数据 DTO
  external/__init__.py, README.md        S8.1
  external/base.py                       S8.1  PinnedFile / PinnedDownloader / TableFrame / ExternalLoad / ExternalTableSource / VectorRow / VectorRowSource
  external/schema.py                     S8.1  新表的 FrameSpec、EXTERNAL_TABLES、point id 函数
  external/incident_extras/              S8.2  oecd.py、mit_tracker.py、taxonomy.py
  external/benchmarks/                   S8.3  fmti.py、epoch.py、source.py
  external/atlas/                        S8.3  reader.py、vectors.py
  external/legal/                        S8.3  charlotin.py
  external/onet/                         S8.4  reference.py、vectors.py
  external/usage/                        S8.4  base.py（VendorUsageReader 协议，S8.1 写）、anthropic.py、openai.py、google.py、microsoft.py、source.py、countries.py
  external/disclosures/                  S8.5  source.py、vectors.py
  external/static/                       S8.7a 静态汇总函数
  knowledge/sources.yaml, sources.py     S8.1  引用登记表 + SourceCatalog
  knowledge/curated.py                   S8.1  人工整理 YAML 的 pydantic 模型和加载器
  knowledge/disclosures/<vendor>.yaml    S8.1 建空文件，S8.5 填写
  knowledge/safety_cards.yaml            S8.1 建空文件，S8.5 填写
  knowledge/fli_index.yaml               S8.1 建空文件，S8.3 填写
  knowledge/org_map.yaml                 S8.1 填写
  knowledge/geo_aliases.yaml             S8.1 建空文件，S8.4 填写
  pipeline/external_stages.py            S8.1  ExternalTableStage、IndexCollectionStage
  db/repositories/incident_extras.py     S8.2
  db/repositories/benchmarks.py          S8.3
  db/repositories/atlas.py               S8.3
  db/repositories/usage.py               S8.4
  db/repositories/disclosures.py         S8.5
  services/work_activities.py            S8.4  WorkActivityMatcher
  services/{usage,disclosures,atlas,benchmarks}.py   S8.6
tools/build_vendor_static.py             S8.7a
frontend/public/data/labs/*.json         S8.7a（生成后提交）
frontend/src/data/labsSchemas.ts         S8.7a
```

修改（S8.1）：`domain/risk.py`、`domain/models.py`、`ingestion/schema.py`、`core/config.py`、`db/models.py`、`db/unit_of_work.py`、`mitigations/source.py`、`pipeline/mitigation_stages.py`、`pipeline/__init__.py`、`container.py`、`deploy/export-data.sh`，以及对应的 README。

---

## 跨任务接口（契约）

S8.1 写出的代码就是契约（见 §S8.1 各任务）。下面列出各分计划必须**产出**的接口，供下游分计划引用。名字、参数、返回类型以这里为准。

### 导入阶段名（J1 按此顺序接在现有 8 个阶段之后）

`load_incident_links`、`load_incident_ratings`（S8.2）→ `load_onet`、`index_onet`、`load_usage`（S8.4）→ `load_benchmarks`、`load_atlas`、`index_atlas`（S8.3）→ `load_disclosures`、`index_disclosures`（S8.5）。

### S8.2 产出

| 符号 | 签名 |
|---|---|
| `external.incident_extras.oecd.OecdLinksSource` | `__init__(downloader: PinnedDownloader, pinned: PinnedFile, known_incident_ids: Callable[[], set[int]])`；实现 `ExternalTableSource`，写 `incident_links`（`source="oecd_aim"`） |
| `external.incident_extras.mit_tracker.MitTrackerSource` | 同上参数；写 `incident_ratings`（`source="mit_tracker"`） |
| `external.incident_extras.taxonomy` | `causal_labels(entity: str \| None, intent: str \| None, timing: str \| None) -> CausalLabels \| None`；`gmf_labels(attributes: Mapping[str, Any]) -> GmfLabels \| None`；`cset_labels(attributes: Mapping[str, Any]) -> CsetLabels \| None` |
| `db.repositories.incident_extras.IncidentExtrasRepository` | `__init__(session)`；`active_incident_ids() -> set[int]`；`links_for(ids: Sequence[int]) -> dict[int, tuple[IncidentLink, ...]]`；`ratings_for(ids: Sequence[int]) -> dict[int, tuple[IncidentRating, ...]]`；`severity_for(ids: Sequence[int]) -> dict[int, int]`；`causal_for(ids: Sequence[int]) -> dict[int, CausalLabels]`（S8.6 的 `causal_mix` 用它） |
| `IncidentService.get_detail` | 返回的 `IncidentDetail` 填好 `links`、`ratings`、`causal`、`gmf`、`cset` |
| `SimilarIncidentSearch.search` | 返回的 `SimilarIncident.severity` 填好（MIT Tracker，可为空） |
| `AnalyticsService.causal(dimension: str, *, granularity: str = "year") -> AnalyticsTable` | `dimension ∈ CAUSAL_DIMENSIONS`，否则 `InputValidationError`；列 `["period", "value", "incidents"]` |
| 接口 | `GET /api/v1/analytics/causal?dimension=&granularity=`；`GET /api/v1/incidents/{id}` 增加 `links`、`ratings`、`causal`、`gmf`、`cset`、`source_ids` |

### S8.3 产出

| 符号 | 签名 |
|---|---|
| `external.benchmarks.source.BenchmarkSource` | `__init__(downloader, settings: ExternalSourcesSettings, curated: CuratedData)`；写 `org_ratings`（FMTI：`source="fmti"`，edition `"2023-10"` / `"2024-05"` / `"2025-12"`，metric `"total"`（0–100）和 `"domain:<Upstream\|Model\|Downstream>"`；FLI：`source="fli_index"`，metric `"overall_grade"`（value_text）、`"overall_score"`（value_num）和 `"domain:<名称>"`）和 `ai_models` |
| `db.repositories.benchmarks.BenchmarkRepository` | `ratings_for(slugs: Sequence[str]) -> tuple[OrgRating, ...]`（填 `organization_key`）；`model_stats(slugs: Sequence[str]) -> OrgModelStats \| None`（对所有 slug 的模型合并统计）。调用方传 `OrgMap.family(slug)`，这样 Google 的公司页也能看到评给 Google DeepMind 的 FLI 等级和 DeepMind 名下的 Gemini 模型 |
| `external.atlas.reader.AtlasSource` | `__init__(downloader, pinned)`；写 `atlas_objects`、`atlas_relations` |
| `external.atlas.vectors.AtlasVectorRows` | `__init__(db)`；实现 `VectorRowSource`（`load_stage="load_atlas"`，只含 technique 和 mitigation） |
| `db.repositories.atlas.AtlasRepository` | `vector_rows() -> list[VectorRow]`；`inactive_point_ids() -> list[int]`；`techniques_by_point_ids(ids: Sequence[int]) -> dict[int, AtlasTechniqueRef]`（`score=0.0`，tactics、mitigations 已解析） |
| `external.legal.charlotin.read_cases(path: Path) -> tuple[pd.DataFrame, DataQualityReport]` | 列：`case_id`(int)、`case_name`、`court`、`states`(tuple[str])、`decision_date`(date)、`parties`(tuple[str])、`ai_tool`、`categories`(tuple[str])、`outcome`、`monetary_penalty`(str\|None)、`legal_field` |

### S8.4 产出

| 符号 | 签名 |
|---|---|
| `external.onet.reference.OnetSource` | `__init__(downloader, settings)`；写 `onet_activities`（GWA 41、IWA 332、DWA 2087）和 `occupation_activities` |
| `external.onet.vectors.OnetVectorRows` | `__init__(db)`；`load_stage="load_onet"`；只含 IWA；文本 = `f"{IWA 标题} ({GWA 标题})"`（半角括号，校准用的也是这个格式） |
| `external.usage.base.VendorUsageReader`（协议，S8.1 写） | 见 §S8.1 任务 6 |
| `external.usage.source.UsageSource` | `__init__(downloader, readers: Sequence[VendorUsageReader])`；写 `usage_activity_metrics`、`usage_occupation_metrics` |
| `db.repositories.usage.UsageRepository` | `onet_vector_rows() -> list[VectorRow]`；`onet_inactive_point_ids() -> list[int]`；`activities_by_point_ids(ids) -> dict[int, WorkActivityMatch]`（`score=0.0`）；`activity_metrics(iwa_codes: Sequence[str]) -> dict[str, tuple[VendorMetric, ...]]`；`top_occupations(iwa_codes, *, limit: int = 5) -> list[tuple[str, float]]`（SOC 大类码和权重和，降序）；`occupation_metrics(soc_codes) -> dict[str, OccupationUsage]` |
| `services.work_activities.WorkActivityMatcher` | `__init__(embedder, store, db, cache, versions, *, top_k: int, min_score: float)`；`match(text: str) -> tuple[WorkActivityMatch, ...]`（空文本 → `InputValidationError`；低于阈值的不返回） |
| `knowledge/geo_aliases.yaml` | 填好对应表和忽略清单（§S8.1 任务 7 的模型） |

### S8.5 产出

| 符号 | 签名 |
|---|---|
| `knowledge/disclosures/<vendor>.yaml`、`knowledge/safety_cards.yaml` | 按 §S8.1 任务 7 的模型填写，通过 `CuratedData` 校验 |
| `external.disclosures.source.DisclosureSource` | `__init__(curated: CuratedData, org_map: OrgMap)`；写 `vendor_disclosures` |
| `external.disclosures.vectors.DisclosureVectorRows` | `__init__(db)`；`load_stage="load_disclosures"`；文本 = `title + ". " + summary` |
| `db.repositories.disclosures.DisclosureRepository` | `vector_rows()`；`inactive_point_ids()`；`by_point_ids(ids) -> dict[int, DisclosureRef]`；`search(*, vendors: Sequence[str], kinds: Sequence[str], risk_domains: Sequence[str], query: str \| None, cursor: str \| None, limit: int) -> Page[DisclosureRef]`（按 `published_date` 降序、`id` 降序，cursor 是 `"<YYYY-MM-DD>:<id>"`）；`count(...)`（同样的筛选参数）；`stats() -> DisclosureStats` |
| `design/m8-curation-report.md` | 每家厂商的条数、跳过的条目和原因、抽样核对结果 |

### S8.6 产出（接口形状，S8.7b 依赖）

| 方法 / 路径 | 响应 |
|---|---|
| `GET /sources` | `{"registry_sha256": str, "items": [SourceEntry]}` |
| `POST /usage/match` `{text}` | `UsageContext` 的 JSON + `attribution: [str]` |
| `GET /disclosures?vendor=&kind=&risk_domain=&query=&cursor=&limit=` | `{"items": [DisclosureRef], "next_cursor": str\|null, "total": int, "attribution": [str]}`（`vendor`、`kind`、`risk_domain` 可重复） |
| `GET /disclosures/stats` | `DisclosureStats` 的 JSON + `attribution` |
| `GET /atlas/techniques?query=&limit=` | `{"items": [AtlasTechniqueRef], "attribution": [str]}` |
| `GET /organizations/{slug}/benchmarks` | `OrgBenchmarks` 的 JSON + `attribution`（公司不存在 → 404；没有数据 → 空的 ratings 和 `models: null`） |
| `POST /assessments` / `GET /assessments/{id}` | 新增 `causal_mix: CausalMix\|null`、`usage_context: UsageContext\|null`、`atlas_techniques: [AtlasTechniqueRef]`、`vendor_disclosures: [DisclosureHit]`、`external_attribution: [str]`；`similar[].severity: int\|null` |
| OpenAPI | `design/openapi-v0.3.0.json`；`frontend/package.json` 的 `gen:schemas` 改为读它 |

DTO 转 JSON：dataclass 字段名原样作为键，`date` 输出 ISO 字符串，tuple 输出数组。

### S8.7a 产出（静态 JSON，S8.7b 依赖）

所有文件在 `frontend/public/data/labs/`，外层结构相同：

```json
{"schema_version": 1, "registry_sha256": "<sources.yaml 的 sha256>", "source_ids": ["..."], "inputs": {"<file_id>": "<sha256>"}, "data": {}}
```

| 文件 | `data` 的结构 |
|---|---|
| `sources.json` | `{"sources": [SourceEntry 的 JSON]}` |
| `usage-activities.json` | `{"gwa": [{"code", "title"}], "series": [{"vendor", "dataset", "release", "period_start", "period_end", "values": {"<gwa_code>": share}}]}`（去掉 `Other IWA` 和不在 41 个 GWA 里的编码后重新归一化，每个 series 的 values 总和与 1 的差 < 0.002；OpenAI 的 series 是美国数据 `dataset="signals_iwa_us"`，因为 Signals 的 IWA 表没有全球行） |
| `usage-automation.json` | `{"anthropic": [{"release", "source": "claude_ai"\|"1p_api", "period_start", "period_end", "automation_pct", "augmentation_pct"}], "openai_ask_do_express": [{"month", "work_related": bool, "asking", "doing", "expressing"}], "google_full_automation": [{"soc_major", "title", "full_automation_pct", "non_routine_cognitive_pct"}], "microsoft_gwa": [{"gwa_code", "completion_user", "impact_scope_user"}]}` |
| `usage-work-share.json` | `{"openai": [{"month", "work_share"}], "anthropic": [{"release", "period_start", "period_end", "work_pct", "personal_pct", "coursework_pct"}], "google": {"countries_reporting": int, "median_work_share_pct": float}}` |
| `usage-geography.json` | `{"countries": [{"iso2", "name", "ms_diffusion": {"<期名>": pct}\|null, "google": {"work_share_pct", "intensity_quintile", "top_languages": [[name, pct]], "top_occupations": [[name, pct]]}\|null, "anthropic_usage_index": float\|null, "openai_rank": {"quarter", "rank"}\|null}], "ms_periods": ["H1 2025", ...]}` |
| `usage-occupations.json` | `{"soc_major": [{"code", "title", "google_non_negligible_pct", "anthropic_pct", "ms_applicability", "openai_archetype_employment": {"<archetype>": int}}], "google_broad_top": [{"soc_code", "soc_major", "share_pct"}], "ms_top": [{"soc_code", "title", "score"}], "openai_archetypes": [{"archetype", "employment", "share"}]}`（`soc_major` 只列至少一家有数据的大类；Google 的 `percentage_of_total` 只在 broad 级发布且不能加成大类，所以只放在 `google_broad_top` 前 20 个） |
| `legal-ai-cases.json` | `{"months": [{"month", "total", "by_party": {"<party>": n}, "by_category": {"<category>": n}}], "outcomes": {"<outcome>": n}, "last_decision_date": "YYYY-MM-DD"}`（`outcomes` 保留出现最多的 12 个标签，其余合并为 `"Other"`，空值记为 `"Not stated"`） |
| `safety-cards.json` | `{"cards": [SafetyCardEntry 的 JSON]}` |

可为空的字段（写 `null`）：`usage-automation.google_full_automation[].non_routine_cognitive_pct`；`usage-work-share.anthropic[].personal_pct`、`coursework_pct`；`usage-work-share.google.median_work_share_pct`；`usage-geography.countries[].google.work_share_pct`、`intensity_quintile`。每个文件的 `source_ids` 和 `inputs` 规则见 S8.7a 分计划任务 4（`sources.json` 的 `source_ids` 为空数组）。

S8.7a 在 `frontend/src/data/labsSchemas.ts` 里为每个文件导出 zod schema 和类型（`SourcesFile`、`UsageActivitiesFile`、`UsageAutomationFile`、`UsageWorkShareFile`、`UsageGeographyFile`、`UsageOccupationsFile`、`LegalAiCasesFile`、`SafetyCardsFile`），以及 `fetchLabsFile(name)`。

---

## S8.1 契约（主线，v0.2.4）

### 任务 1：MIT 子领域常量和外部数据 DTO

**文件**：
- 修改：`src/risk_radar/domain/risk.py`
- 新建：`src/risk_radar/domain/external.py`
- 修改：`src/risk_radar/domain/models.py`（`IncidentDetail`、`SimilarIncident`、`Page.next_cursor`）
- 修改：`src/risk_radar/domain/README.md`
- 测试：`tests/unit/domain/test_risk_subdomains.py`

**接口**：
- 产出：`MIT_RISK_SUBDOMAINS`、`normalize_risk_subdomain`；`domain.external` 里的全部 DTO 和常量；`IncidentDetail.links / ratings / causal / gmf / cset`、`SimilarIncident.severity`。

- [ ] **步骤 1：写失败的测试**

```python
"""MIT subdomain constants and normalisation."""

from __future__ import annotations

import pytest

from risk_radar.domain.risk import (
    MIT_RISK_DOMAINS,
    MIT_RISK_SUBDOMAINS,
    normalize_risk_subdomain,
    risk_domain_of_subdomain,
)


def test_subdomains_cover_the_taxonomy() -> None:
    """The 24 subdomains are unique and together cover all 7 domains."""
    assert len(MIT_RISK_SUBDOMAINS) == 24
    assert len(set(MIT_RISK_SUBDOMAINS)) == 24
    assert {risk_domain_of_subdomain(s) for s in MIT_RISK_SUBDOMAINS} == set(MIT_RISK_DOMAINS)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("4.3. Fraud, scams, and targeted manipulation", "4.3. Fraud, scams, and targeted manipulation"),
        ("7.3 Lack of capability or robustness", "7.3. Lack of capability or robustness"),
        ("2.2", "2.2. AI system security vulnerabilities and attacks"),
        (" 7.6. Multi-agent risks ", "7.6. Multi-agent risks"),
        ("9.9 Unknown", None),
        ("", None),
        (None, None),
    ],
)
def test_normalize_risk_subdomain(raw: str | None, expected: str | None) -> None:
    """Labels, MIT tracker style codes and bare codes map to the canonical label."""
    assert normalize_risk_subdomain(raw) == expected
```

- [ ] **步骤 2：运行，确认失败**

运行：`.venv/Scripts/python.exe -m pytest tests/unit/domain/test_risk_subdomains.py -v`
预期：ImportError（`MIT_RISK_SUBDOMAINS` 不存在）。

- [ ] **步骤 3：实现**

在 `domain/risk.py` 末尾追加：

```python
MIT_RISK_SUBDOMAINS: tuple[str, ...] = (
    "1.1. Unfair discrimination and misrepresentation",
    "1.2. Exposure to toxic content",
    "1.3. Unequal performance across groups",
    "2.1. Compromise of privacy by obtaining, leaking or correctly inferring sensitive information",
    "2.2. AI system security vulnerabilities and attacks",
    "3.1. False or misleading information",
    "3.2. Pollution of information ecosystem and loss of consensus reality",
    "4.1. Disinformation, surveillance, and influence at scale",
    "4.2. Cyberattacks, weapon development or use, and mass harm",
    "4.3. Fraud, scams, and targeted manipulation",
    "5.1. Overreliance and unsafe use",
    "5.2. Loss of human agency and autonomy",
    "6.1. Power centralization and unfair distribution of benefits",
    "6.2. Increased inequality and decline in employment quality",
    "6.3. Economic and cultural devaluation of human effort",
    "6.4. Competitive dynamics",
    "6.5. Governance failure",
    "6.6. Environmental harm",
    "7.1. AI pursuing its own goals in conflict with human goals or values",
    "7.2. AI possessing dangerous capabilities",
    "7.3. Lack of capability or robustness",
    "7.4. Lack of transparency or interpretability",
    "7.5. AI welfare and rights",
    "7.6. Multi-agent risks",
)

_SUB_BY_CODE = {label.split(". ", 1)[0]: label for label in MIT_RISK_SUBDOMAINS}


def normalize_risk_subdomain(value: str | None) -> str | None:
    """Map a raw subdomain ('4.3. Fraud…', '4.3 Fraud…', '4.3') to the canonical label, else None."""
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if text in MIT_RISK_SUBDOMAINS:
        return text
    return _SUB_BY_CODE.get(text.split(" ", 1)[0].rstrip("."))
```

新建 `domain/external.py`：

```python
"""Immutable DTOs for external sources and AI-vendor data (shared contract; no infrastructure imports)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

#: The five AI vendors whose public data M8 ingests (lower-case keys used everywhere).
VENDORS: tuple[str, ...] = ("openai", "anthropic", "google", "microsoft", "meta")
#: Kinds of vendor disclosures.
DISCLOSURE_KINDS: tuple[str, ...] = ("threat_case", "self_incident", "notice")
#: How AI was involved in a disclosed case ('agent': the vendor's own model took the action itself).
AI_ROLES: tuple[str, ...] = ("misused", "target", "both", "agent")
#: Where a self-disclosed model incident happened (simulations are never curated).
DISCLOSURE_SETTINGS: tuple[str, ...] = (
    "training",
    "evaluation",
    "internal_deployment",
    "external_deployment",
)
#: MIT causal dimensions stored on incidents.
CAUSAL_DIMENSIONS: tuple[str, ...] = ("entity", "intent", "timing")


@dataclass(frozen=True, slots=True)
class IncidentLink:
    """An external page that records the same incident (e.g. the OECD AI Incidents Monitor)."""

    source: str
    url: str
    external_id: str | None = None


@dataclass(frozen=True, slots=True)
class IncidentRating:
    """A third-party rating of one incident (e.g. MIT AI Incident Tracker harm severity 1-5)."""

    source: str
    highest_severity: int | None
    llm_subdomain: str | None = None
    ai_system: str | None = None
    snapshot_date: date | None = None


@dataclass(frozen=True, slots=True)
class CausalLabels:
    """Human MIT causal taxonomy labels of one incident."""

    entity: str | None
    intent: str | None
    timing: str | None


@dataclass(frozen=True, slots=True)
class GmfLabels:
    """Published GMF (goals, methods, failures) labels of one incident."""

    known_goals: tuple[str, ...] = ()
    potential_goals: tuple[str, ...] = ()
    known_technologies: tuple[str, ...] = ()
    potential_technologies: tuple[str, ...] = ()
    known_failures: tuple[str, ...] = ()
    potential_failures: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CsetLabels:
    """Published CSETv1 harm labels of one incident (raw CSET values such as 'yes')."""

    harm_domain: str | None = None
    tangible_harm: str | None = None
    ai_harm_level: str | None = None
    ai_system: str | None = None
    clear_link_to_technology: str | None = None
    impact_on_critical_services: str | None = None
    rights_violation: str | None = None
    involving_minor: str | None = None
    detrimental_content: str | None = None
    protected_characteristic: str | None = None
    harm_distribution_basis: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CausalMix:
    """Similarity-weighted causal label shares among similar incidents (each mapping sums to 1)."""

    entity: Mapping[str, float]
    intent: Mapping[str, float]
    timing: Mapping[str, float]
    labelled: int


@dataclass(frozen=True, slots=True)
class DisclosureRef:
    """One vendor-disclosed case: a threat case, a self-reported model incident or a notice."""

    disclosure_id: str
    vendor: str
    kind: str
    title: str
    summary: str
    mit_subdomain: str
    mit_risk_domain: str
    ai_role: str
    published_date: date
    report_title: str
    report_url: str
    page_ref: str
    category_vendor: str | None = None
    setting: str | None = None
    actor_origin: str | None = None
    incident_date: date | None = None
    discovered_date: date | None = None
    case_url: str | None = None
    models: tuple[str, ...] = ()
    organization_slug: str | None = None


@dataclass(frozen=True, slots=True)
class DisclosureHit:
    """A disclosure returned by semantic search with its similarity score."""

    disclosure: DisclosureRef
    score: float


@dataclass(frozen=True, slots=True)
class DisclosureCount:
    """Number of disclosures of one vendor for one key (vendor category or MIT domain)."""

    vendor: str
    key: str
    count: int


@dataclass(frozen=True, slots=True)
class DisclosureLag:
    """Days between a self-disclosed incident and its first publication."""

    disclosure_id: str
    vendor: str
    title: str
    incident_date: date
    published_date: date
    lag_days: int


@dataclass(frozen=True, slots=True)
class DisclosureStats:
    """Counts by vendor category and MIT domain, disclosure lags and per-vendor totals."""

    by_category: tuple[DisclosureCount, ...]
    by_domain: tuple[DisclosureCount, ...]
    lags: tuple[DisclosureLag, ...]
    totals: Mapping[str, int]


@dataclass(frozen=True, slots=True)
class AtlasMitigationRef:
    """A MITRE ATLAS mitigation linked to a technique."""

    atlas_id: str
    name: str
    categories: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class AtlasTechniqueRef:
    """A MITRE ATLAS technique with its tactics, mitigations and match score."""

    atlas_id: str
    name: str
    description: str
    score: float
    tactics: tuple[str, ...] = ()
    platforms: tuple[str, ...] = ()
    maturity: str | None = None
    mitigations: tuple[AtlasMitigationRef, ...] = ()


@dataclass(frozen=True, slots=True)
class WorkActivityMatch:
    """An O*NET intermediate work activity (IWA) matched to a text, with its generalized activity."""

    iwa_code: str
    title: str
    gwa_code: str
    gwa_title: str
    score: float


@dataclass(frozen=True, slots=True)
class VendorMetric:
    """One published vendor usage metric; `unit` is 'share', 'pct', 'score' or 'index'."""

    vendor: str
    dataset: str
    release: str
    period_start: date
    period_end: date
    metric: str
    value: float
    unit: str


@dataclass(frozen=True, slots=True)
class ActivityUsage:
    """Vendor metrics of one matched work activity."""

    match: WorkActivityMatch
    metrics: tuple[VendorMetric, ...] = ()


@dataclass(frozen=True, slots=True)
class OccupationUsage:
    """Vendor metrics of one SOC occupation group linked to the matched activities."""

    soc_code: str
    title: str | None
    metrics: tuple[VendorMetric, ...] = ()


@dataclass(frozen=True, slots=True)
class UsageContext:
    """How AI is used for the kind of work a text describes, per vendor (descriptive only)."""

    activities: tuple[ActivityUsage, ...]
    occupations: tuple[OccupationUsage, ...] = ()
    source_ids: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class OrgRating:
    """One external rating of an organization (e.g. FMTI total score, FLI grade)."""

    source: str
    edition: str
    metric: str
    value_num: float | None = None
    value_text: str | None = None
    url: str | None = None
    #: The rated entity as the source names it (e.g. 'Google DeepMind' shown on the Google page).
    organization_key: str | None = None


@dataclass(frozen=True, slots=True)
class OrgModelStats:
    """Epoch AI model statistics of one organization."""

    notable_models: int
    frontier_models: int
    latest_model: str | None = None
    latest_model_date: date | None = None
    max_training_compute_flop: float | None = None


@dataclass(frozen=True, slots=True)
class OrgBenchmarks:
    """External ratings and model statistics of one organization."""

    slug: str
    ratings: tuple[OrgRating, ...] = ()
    models: OrgModelStats | None = None
    source_ids: tuple[str, ...] = ()
```

在 `domain/models.py` 里：
- 顶部加 `from risk_radar.domain.external import CausalLabels, CsetLabels, GmfLabels, IncidentLink, IncidentRating`；
- `IncidentDetail` 在 `canonical_incident_id` 之后追加：

```python
    links: tuple[IncidentLink, ...] = ()
    ratings: tuple[IncidentRating, ...] = ()
    causal: CausalLabels | None = None
    gmf: GmfLabels | None = None
    cset: CsetLabels | None = None
```

- `SimilarIncident` 在 `score` 之后追加 `severity: int | None = None`。
- `Page.next_cursor` 的类型从 `int | None` 改为 `int | str | None`（厂商披露用字符串 cursor `"<YYYY-MM-DD>:<id>"`；现有调用方都传 int，不受影响；API 层的 `next_cursor: int | None` 各自保持不变）。

`domain/README.md` 的表格加一行 `external.py`，并写明 `MIT_RISK_SUBDOMAINS`（24 个，含快照里没出现的 7.2、7.5、7.6）；`Last updated: v0.2.4`。

- [ ] **步骤 4：运行，确认通过**

运行：`.venv/Scripts/python.exe -m pytest tests/unit/domain -v`
预期：全部通过（现有的 domain 测试不受影响，因为新增字段都有默认值）。

### 任务 2：帧规格支持浮点列

**文件**：
- 修改：`src/risk_radar/ingestion/schema.py`（`ColumnKind`、`PANDAS_DTYPES`、`_to_python`）
- 测试：`tests/unit/ingestion/test_schema_float.py`

**接口**：产出 `ColumnKind` 新值 `"float"`（pandas dtype `Float64`，记录里是 Python `float` 或 `None`）。

- [ ] **步骤 1：写失败的测试**

```python
"""Float columns in frame specs: dtype, record conversion and hashing."""

from __future__ import annotations

import pandas as pd

from risk_radar.ingestion.schema import (
    CONTENT_HASH,
    PANDAS_DTYPES,
    ColumnSpec,
    FrameSpec,
    frame_to_records,
    with_content_hash,
)

SPEC = FrameSpec(
    name="t",
    columns=(
        ColumnSpec("k", "str", False),
        ColumnSpec("v", "float"),
        ColumnSpec(CONTENT_HASH, "str", False),
    ),
    natural_key=("k",),
)


def _frame(values: list[float | None]) -> pd.DataFrame:
    """Build a two-row frame with the given float values."""
    return pd.DataFrame(
        {"k": pd.array(["a", "b"], dtype="string"), "v": pd.array(values, dtype="Float64")}
    )


def test_float_records_are_python_floats_or_none() -> None:
    """Float cells become float, missing cells become None."""
    records = frame_to_records(with_content_hash(_frame([0.25, None]), SPEC), SPEC)
    assert PANDAS_DTYPES["float"] == "Float64"
    assert records[0]["v"] == 0.25 and type(records[0]["v"]) is float
    assert records[1]["v"] is None


def test_float_changes_change_the_hash() -> None:
    """A different value yields a different content hash; the same value the same hash."""
    one = with_content_hash(_frame([0.25, 1.0]), SPEC)[CONTENT_HASH].tolist()
    same = with_content_hash(_frame([0.25, 1.0]), SPEC)[CONTENT_HASH].tolist()
    other = with_content_hash(_frame([0.26, 1.0]), SPEC)[CONTENT_HASH].tolist()
    assert one == same
    assert one[0] != other[0] and one[1] == other[1]
```

- [ ] **步骤 2：运行，确认失败**

运行：`.venv/Scripts/python.exe -m pytest tests/unit/ingestion/test_schema_float.py -v`
预期：`KeyError: 'float'`。

- [ ] **步骤 3：实现**

```python
ColumnKind = Literal["int", "str", "date", "datetime", "bool", "json", "float"]

PANDAS_DTYPES: dict[ColumnKind, str] = {
    "int": "Int64",
    "str": "string",
    "date": "datetime64[s]",
    "datetime": "datetime64[s]",
    "bool": "boolean",
    "json": "object",
    "float": "Float64",
}
```

在 `_to_python` 里 `if kind == "int":` 之前加：

```python
    if kind == "float":
        return float(value)
```

- [ ] **步骤 4：运行，确认通过**

运行：`.venv/Scripts/python.exe -m pytest tests/unit/ingestion -v`
预期：全部通过。

### 任务 3：`PinnedDownloader`，并让缓解措施下载改用它

**文件**：
- 新建：`src/risk_radar/external/__init__.py`（只有模块 docstring）、`src/risk_radar/external/base.py`
- 修改：`src/risk_radar/mitigations/source.py`（删除 `file_sha256`、`_attempt`、`_check_status`，改为调用 `PinnedDownloader`）
- 测试：新建 `tests/unit/external/__init__.py`（空）、`tests/unit/external/test_pinned.py`；修改 `tests/unit/mitigations/test_source.py:65`

**接口**：
- 产出：`PinnedFile`、`Provenance`、`AcquiredFile`、`PROVENANCE_SUFFIX`、`file_sha256(path)`、`PinnedDownloader(http, retry, raw_dir, *, timeout_seconds, now=utc_now)`，方法 `path_of(pinned) -> Path` 和 `acquire(pinned) -> AcquiredFile`。
- 行为：
  - **固定模式**（`sha256` 不为空）：本地文件哈希一致就复用；不一致就重新下载；下载结果哈希不一致时报 `DataQualityError`，原文件保留，`.part` 删除。
  - **快照模式**（`sha256 is None`）：第一次下载时记录来源，之后一直复用；本地文件在记录之后被改过，报 `DataQualityError`。
  - 每次下载或复用都保证旁边有 `<文件名>.provenance.json`。
  - HTTP 404 → `NotFoundError`（不重试）；5xx 和 429 → 可重试的 `ExternalServiceError`；其他 4xx → 不可重试的 `ExternalServiceError`；传输错误 → 可重试的 `ExternalServiceError`。

- [ ] **步骤 1：写失败的测试** `tests/unit/external/test_pinned.py`

```python
"""PinnedDownloader: pinned and snapshot modes, provenance records, errors and retries."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from risk_radar.core.errors import DataQualityError, ExternalServiceError, NotFoundError
from risk_radar.core.resilience import RetryPolicy
from risk_radar.external.base import PROVENANCE_SUFFIX, PinnedDownloader, PinnedFile

GOOD = b"good bytes"
URL = "https://example.test/data.csv"
NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


def _pinned(sha: str | None = hashlib.sha256(GOOD).hexdigest()) -> PinnedFile:
    """Return a pinned file description (pass sha=None for snapshot mode)."""
    return PinnedFile(
        file_id="demo", source_id="demo_source", url=URL, filename="data.csv", version="v1", sha256=sha
    )


def _downloader(
    raw: Path, handler: Callable[[httpx.Request], httpx.Response], attempts: int = 3
) -> PinnedDownloader:
    """Build a downloader over a mock transport with an instant retry policy."""
    client = httpx.Client(transport=httpx.MockTransport(handler))
    retry = RetryPolicy(max_attempts=attempts, sleep=lambda _s: None)
    return PinnedDownloader(client, retry, raw, timeout_seconds=5.0, now=lambda: NOW)


def _no_network(request: httpx.Request) -> httpx.Response:
    """Fail the test if the network is used."""
    raise AssertionError(f"unexpected request {request.url}")


def _serve(body: bytes) -> Callable[[httpx.Request], httpx.Response]:
    """Return a handler that always answers 200 with `body`."""
    return lambda _request: httpx.Response(200, content=body)


def test_pinned_download_verifies_and_records_provenance(tmp_path: Path) -> None:
    """A missing file is downloaded, verified, renamed atomically and recorded."""
    got = _downloader(tmp_path, _serve(GOOD)).acquire(_pinned())
    assert got.path == tmp_path / "data.csv" and got.path.read_bytes() == GOOD
    assert got.reused is False and got.sha256 == hashlib.sha256(GOOD).hexdigest()
    record = json.loads((tmp_path / ("data.csv" + PROVENANCE_SUFFIX)).read_text("utf-8"))
    assert record == {
        "file_id": "demo",
        "source_id": "demo_source",
        "url": URL,
        "version": "v1",
        "sha256": got.sha256,
        "size_bytes": len(GOOD),
        "fetched_at": NOW.isoformat(),
    }
    assert sorted(p.name for p in tmp_path.iterdir()) == ["data.csv", "data.csv" + PROVENANCE_SUFFIX]


def test_pinned_reuse_needs_no_request_and_backfills_provenance(tmp_path: Path) -> None:
    """A verified local file is reused; a missing provenance record is written."""
    (tmp_path / "data.csv").write_bytes(GOOD)
    got = _downloader(tmp_path, _no_network).acquire(_pinned())
    assert got.reused is True
    assert got.provenance.sha256 == got.sha256
    assert (tmp_path / ("data.csv" + PROVENANCE_SUFFIX)).exists()


def test_pinned_corrupt_local_file_is_replaced(tmp_path: Path) -> None:
    """A local file with the wrong hash is replaced by a verified download."""
    (tmp_path / "data.csv").write_bytes(b"corrupt")
    got = _downloader(tmp_path, _serve(GOOD)).acquire(_pinned())
    assert got.reused is False and got.path.read_bytes() == GOOD


def test_pinned_hash_mismatch_keeps_existing_file(tmp_path: Path) -> None:
    """A download with an unexpected hash raises and never replaces the existing file."""
    (tmp_path / "data.csv").write_bytes(b"old")
    with pytest.raises(DataQualityError):
        _downloader(tmp_path, _serve(b"tampered")).acquire(_pinned())
    assert (tmp_path / "data.csv").read_bytes() == b"old"
    assert not (tmp_path / "data.csv.part").exists()


def test_snapshot_mode_records_once_then_reuses(tmp_path: Path) -> None:
    """Snapshot mode records the first download's hash and reuses the file afterwards."""
    first = _downloader(tmp_path, _serve(b"rolling v1")).acquire(_pinned(sha=None))
    again = _downloader(tmp_path, _no_network).acquire(_pinned(sha=None))
    assert first.reused is False and again.reused is True
    assert again.sha256 == first.sha256 == hashlib.sha256(b"rolling v1").hexdigest()


def test_snapshot_file_changed_after_recording_raises(tmp_path: Path) -> None:
    """Editing a recorded snapshot file is detected."""
    _downloader(tmp_path, _serve(b"rolling v1")).acquire(_pinned(sha=None))
    (tmp_path / "data.csv").write_bytes(b"edited by hand")
    with pytest.raises(DataQualityError):
        _downloader(tmp_path, _no_network).acquire(_pinned(sha=None))


def test_404_raises_not_found_after_one_attempt(tmp_path: Path) -> None:
    """HTTP 404 is not retried."""
    calls: list[int] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        """Count calls and answer 404."""
        calls.append(1)
        return httpx.Response(404)

    with pytest.raises(NotFoundError):
        _downloader(tmp_path, handler).acquire(_pinned())
    assert len(calls) == 1 and not (tmp_path / "data.csv").exists()


def test_503_is_retried(tmp_path: Path) -> None:
    """A transient 503 is retried and the next good response wins."""
    responses = [httpx.Response(503), httpx.Response(200, content=GOOD)]
    got = _downloader(tmp_path, lambda _r: responses.pop(0)).acquire(_pinned())
    assert got.path.read_bytes() == GOOD and responses == []


def test_403_is_not_retried(tmp_path: Path) -> None:
    """Other client errors raise a non-retryable error after one attempt."""
    calls: list[int] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        """Count calls and answer 403."""
        calls.append(1)
        return httpx.Response(403)

    with pytest.raises(ExternalServiceError) as info:
        _downloader(tmp_path, handler).acquire(_pinned())
    assert info.value.retryable is False and len(calls) == 1
```

- [ ] **步骤 2：运行，确认失败**

运行：`.venv/Scripts/python.exe -m pytest tests/unit/external/test_pinned.py -v`
预期：`ModuleNotFoundError: risk_radar.external`。

- [ ] **步骤 3：实现 `external/base.py`**（本任务只写下载部分；`TableFrame` 等类型在任务 6 追加到同一文件）

```python
"""Contract for external sources: pinned files, provenance, table loads and vector rows."""

from __future__ import annotations

import hashlib
import json
import os
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import httpx

from risk_radar.core.clock import utc_now
from risk_radar.core.errors import DataQualityError, ExternalServiceError, NotFoundError
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.core.resilience import RetryPolicy

_logger = get_logger(__name__)

USER_AGENT = "risk-radar/ingestion (+https://github.com/yanzai-4/cs5130-ai-risk-radar)"
#: Suffix of the JSON provenance record written next to every acquired file.
PROVENANCE_SUFFIX = ".provenance.json"
_CHUNK = 1 << 20


def file_sha256(path: Path) -> str:
    """Return the hex SHA-256 of a file, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class PinnedFile:
    """One remote file: ids, URL, local name, version and expected SHA-256 (None = snapshot mode)."""

    file_id: str
    source_id: str
    url: str
    filename: str
    version: str
    sha256: str | None = None


@dataclass(frozen=True, slots=True)
class Provenance:
    """Where and when a local file was fetched (stored next to it as JSON)."""

    file_id: str
    source_id: str
    url: str
    version: str
    sha256: str
    size_bytes: int
    fetched_at: str


@dataclass(frozen=True, slots=True)
class AcquiredFile:
    """A local, verified copy of a pinned file and its provenance."""

    path: Path
    sha256: str
    reused: bool
    provenance: Provenance


def _read_provenance(record: Path) -> Provenance | None:
    """Return the recorded provenance, or None when missing or unreadable."""
    try:
        return Provenance(**json.loads(record.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError):
        _logger.warning("unreadable provenance record ignored", extra=kv(path=str(record)))
        return None


class PinnedDownloader:
    """Fetches external files once, verifies them and records their provenance."""

    def __init__(
        self,
        http: httpx.Client,
        retry: RetryPolicy,
        raw_dir: Path,
        *,
        timeout_seconds: float,
        now: Callable[[], datetime] = utc_now,
    ) -> None:
        """Wire the HTTP client, retry policy, target directory, request timeout and clock."""
        self._http = http
        self._retry = retry
        self._raw_dir = raw_dir
        self._timeout = timeout_seconds
        self._now = now
        self._lock = threading.Lock()
        self._hashes: dict[Path, tuple[int, int, str]] = {}

    def path_of(self, pinned: PinnedFile) -> Path:
        """Return the local path of a pinned file."""
        return self._raw_dir / pinned.filename

    def acquire(self, pinned: PinnedFile) -> AcquiredFile:
        """Return the verified local copy, downloading only when no good copy exists."""
        path = self.path_of(pinned)
        record = path.with_name(path.name + PROVENANCE_SUFFIX)
        if path.exists():
            actual = self._sha(path)
            known = _read_provenance(record)
            if pinned.sha256 is None:
                if known is not None and known.sha256 != actual:
                    raise DataQualityError(
                        "snapshot file changed after it was recorded",
                        details={"path": str(path), "recorded": known.sha256, "actual": actual},
                    )
                provenance = known or self._record(record, pinned, actual, path)
                _logger.info("reusing external snapshot", extra=kv(file=pinned.file_id))
                return AcquiredFile(path, actual, True, provenance)
            if actual == pinned.sha256:
                fresh = known is not None and known.sha256 == actual
                provenance = known if fresh else self._record(record, pinned, actual, path)
                _logger.info("reusing verified external file", extra=kv(file=pinned.file_id))
                return AcquiredFile(path, actual, True, provenance)
            _logger.warning(
                "external file hash mismatch, downloading again",
                extra=kv(file=pinned.file_id, expected=pinned.sha256, actual=actual),
            )
        actual = self._download(pinned, path)
        return AcquiredFile(path, actual, False, self._record(record, pinned, actual, path))

    def _sha(self, path: Path) -> str:
        """Return the file's SHA-256, cached per (mtime, size) for the life of this object."""
        stat = path.stat()
        key = (stat.st_mtime_ns, stat.st_size)
        with self._lock:
            cached = self._hashes.get(path)
        if cached is not None and cached[:2] == key:
            return cached[2]
        digest = file_sha256(path)
        with self._lock:
            self._hashes[path] = (*key, digest)
        return digest

    def _record(self, record: Path, pinned: PinnedFile, sha: str, path: Path) -> Provenance:
        """Write the provenance record atomically and return it."""
        provenance = Provenance(
            file_id=pinned.file_id,
            source_id=pinned.source_id,
            url=pinned.url,
            version=pinned.version,
            sha256=sha,
            size_bytes=path.stat().st_size,
            fetched_at=self._now().isoformat(),
        )
        tmp = record.with_name(record.name + ".part")
        tmp.write_text(json.dumps(asdict(provenance), indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp, record)
        return provenance

    def _download(self, pinned: PinnedFile, path: Path) -> str:
        """Download into a .part file, verify the pin and rename atomically; return the hash."""
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".part")
        with log_duration(_logger, "external file download", file=pinned.file_id) as result:
            try:
                actual = self._retry.call(
                    lambda: self._attempt(pinned.url, part),
                    operation=f"external.download.{pinned.file_id}",
                    logger=_logger,
                )
                if pinned.sha256 is not None and actual != pinned.sha256:
                    raise DataQualityError(
                        "downloaded external file has an unexpected sha256",
                        details={"url": pinned.url, "expected": pinned.sha256, "actual": actual},
                    )
            except BaseException:
                part.unlink(missing_ok=True)
                raise
            os.replace(part, path)
            result.update(sha256=actual, size_bytes=path.stat().st_size)
        with self._lock:
            self._hashes.pop(path, None)
        return actual

    def _attempt(self, url: str, part: Path) -> str:
        """Stream one download attempt into `part` and return its SHA-256."""
        try:
            with self._http.stream(
                "GET",
                url,
                headers={"User-Agent": USER_AGENT},
                timeout=self._timeout,
                follow_redirects=True,
            ) as response:
                _check_status(response, url)
                digest = hashlib.sha256()
                with part.open("wb") as out:
                    for chunk in response.iter_bytes(_CHUNK):
                        out.write(chunk)
                        digest.update(chunk)
                return digest.hexdigest()
        except httpx.HTTPError as exc:
            raise ExternalServiceError(
                "external file download failed", details={"url": url, "error": str(exc)}
            ) from exc


def _check_status(response: httpx.Response, url: str) -> None:
    """Raise the domain error matching a non-200 HTTP status."""
    status = response.status_code
    if status == 200:
        return
    details = {"url": url, "status": status}
    if status == 404:
        raise NotFoundError("external file not found", details=details)
    if status >= 500 or status == 429:
        raise ExternalServiceError(f"server error {status}", details=details)
    raise ExternalServiceError(f"client error {status}", details=details, retryable=False)
```

`mitigations/source.py` 改成：

```python
"""Acquires the pinned MIT AI Risk Mitigation Repository workbook (reuse or verified download)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import httpx

from risk_radar.core.config import MitigationSettings
from risk_radar.core.resilience import RetryPolicy
from risk_radar.external.base import PinnedDownloader, PinnedFile

#: File name of the workbook inside the raw directory.
WORKBOOK_NAME = "AI-Risk-Mitigation-Repository.xlsx"


@dataclass(frozen=True, slots=True)
class AcquiredWorkbook:
    """A local, hash-verified copy of the mitigation workbook."""

    path: Path
    sha256: str
    reused: bool


class MitigationWorkbookSource:
    """Returns the pinned workbook: reuses a verified local file or downloads and verifies it."""

    def __init__(
        self, settings: MitigationSettings, http: httpx.Client, retry: RetryPolicy, raw_dir: Path
    ) -> None:
        """Wire the pinned settings, an injected HTTP client, the retry policy and target dir."""
        self._settings = settings
        self._pinned = PinnedFile(
            file_id="mit_mitigations",
            source_id="mit_mitigations",
            url=settings.workbook_url,
            filename=WORKBOOK_NAME,
            version=settings.data_version,
            sha256=settings.sha256,
        )
        self._downloader = PinnedDownloader(
            http, retry, raw_dir, timeout_seconds=settings.download_timeout_seconds
        )

    @property
    def data_version(self) -> str:
        """Return the pinned repository data version."""
        return self._settings.data_version

    def acquire(self) -> AcquiredWorkbook:
        """Return the verified workbook, downloading only when no good local copy exists."""
        got = self._downloader.acquire(self._pinned)
        return AcquiredWorkbook(got.path, got.sha256, reused=got.reused)
```

`tests/unit/mitigations/test_source.py:65` 改成（下载之后多了一份来源记录，这是新行为）：

```python
    assert sorted(p.name for p in raw.iterdir()) == [WORKBOOK_NAME, WORKBOOK_NAME + PROVENANCE_SUFFIX]
```

并在该文件 import 里加 `from risk_radar.external.base import PROVENANCE_SUFFIX`。

- [ ] **步骤 4：运行，确认通过**

运行：`.venv/Scripts/python.exe -m pytest tests/unit/external tests/unit/mitigations -v`
预期：全部通过。

### 任务 4：外部数据源配置（固定 URL 和 sha256）

**文件**：
- 修改：`src/risk_radar/core/config.py`（新增 `PinnedFileSettings`、`ExternalSourcesSettings`；`Settings.external`）
- 修改：`src/risk_radar/external/base.py`（追加 `pinned_files`）
- 测试：`tests/unit/core/test_external_settings.py`

**接口**：
- 产出：`risk_radar.external.base.pinned_files(settings: ExternalSourcesSettings) -> dict[str, PinnedFile]`（键 = file_id，也就是字段名），以及下面列出的阈值和 collection 前缀字段。
- **`core/config.py` 不能导入 `risk_radar.external`**：`core.logging` 在模块级导入 `core.config`，而 `external.base` 导入 `core.logging`，反过来导入会形成循环。所以把配置转成 `PinnedFile` 的函数放在 `external/base.py`。
- 下列 sha256 都是 2026-12-07 实际下载后算出的（AEI 用的是 HF 的 LFS oid，也就是文件内容的 sha256）。`sha256=None` 的是滚动更新的来源（快照模式）。

- [ ] **步骤 1：写失败的测试**

```python
"""External source settings: every pin is well formed and file names are unique."""

from __future__ import annotations

import re

from risk_radar.core.config import ExternalSourcesSettings, Settings
from risk_radar.external.base import pinned_files

SNAPSHOT_FILES = {"mit_tracker", "charlotin", "epoch_notable"}


def test_pins_are_well_formed_and_unique() -> None:
    """Every pinned file has an https URL, a unique file name and a hex hash or snapshot mode."""
    pinned = pinned_files(ExternalSourcesSettings(_env_file=None))
    assert len(pinned) == 23
    assert len({p.filename for p in pinned.values()}) == len(pinned)
    for file_id, pin in pinned.items():
        assert pin.file_id == file_id
        assert pin.url.startswith("https://")
        if file_id in SNAPSHOT_FILES:
            assert pin.sha256 is None
        else:
            assert pin.sha256 is not None and re.fullmatch(r"[0-9a-f]{64}", pin.sha256)


def test_root_settings_expose_external() -> None:
    """The root settings carry the external block with its collection prefixes."""
    external = Settings(_env_file=None).external
    assert (external.onet_collection_prefix, external.atlas_collection_prefix) == ("onet", "atlas")
    assert external.disclosure_collection_prefix == "disclosures"
```

- [ ] **步骤 2：运行，确认失败**

运行：`.venv/Scripts/python.exe -m pytest tests/unit/core/test_external_settings.py -v`
预期：ImportError。

- [ ] **步骤 3：实现**（放在 `MitigationSettings` 之后；`from pydantic import BaseModel, ConfigDict` 加进 import）

```python
class PinnedFileSettings(BaseModel):
    """URL, local file name, version and expected SHA-256 of one external file (None = snapshot)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_id: str = Field(pattern=r"^[a-z0-9_]+$")
    url: str = Field(pattern=r"^https://")
    filename: str = Field(pattern=r"^[A-Za-z0-9._-]+$")
    version: str = Field(min_length=1)
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


_AIID_REPO = "https://raw.githubusercontent.com/responsible-ai-collaborative/aiid/a4ab271b87b60f82399727ae188aab334f3c9baf"
_FMTI = "https://raw.githubusercontent.com/stanford-crfm/fmti/f4500c5f4763966fddf71c468a148533a1236290"
_MS_WWAI = "https://raw.githubusercontent.com/microsoft/working-with-ai/v1.1"
_MS_DIFFUSION = "https://raw.githubusercontent.com/microsoft/ai-diffusion-report/507c31611c2af77abf44de43036f3ea1d599c248"
_HF_AEI = "https://huggingface.co/datasets/Anthropic/EconomicIndex/resolve/4e5f69fab13a9c3f7d0dcc31a6f893a9818738f6"


def _pin(source_id: str, url: str, filename: str, version: str, sha256: str | None) -> PinnedFileSettings:
    """Shorthand constructor for one pinned file."""
    return PinnedFileSettings(
        source_id=source_id, url=url, filename=filename, version=version, sha256=sha256
    )


class ExternalSourcesSettings(BaseSettings):
    """Pinned external files (M8), their search collections and match thresholds."""

    model_config = _settings_config("RR_EXTERNAL_")

    download_timeout_seconds: float = Field(default=300.0, gt=0)
    download_retries: int = Field(default=3, ge=0, le=10)
    onet_collection_prefix: str = "onet"
    atlas_collection_prefix: str = "atlas"
    disclosure_collection_prefix: str = "disclosures"
    #: Initial thresholds; S8.4 / S8.6 calibrate them on sample descriptions and record the values.
    work_activity_top_k: int = Field(default=5, ge=1, le=20)
    work_activity_min_score: float = Field(default=0.65, ge=0.0, le=1.0)  # S8.4 calibration (bge-small)
    disclosure_top_k: int = Field(default=5, ge=1, le=20)
    disclosure_min_score: float = Field(default=0.55, ge=0.0, le=1.0)
    atlas_top_k: int = Field(default=5, ge=1, le=20)
    atlas_min_score: float = Field(default=0.55, ge=0.0, le=1.0)

    aiid_oecd: PinnedFileSettings = _pin(
        "aiid_oecd",
        f"{_AIID_REPO}/site/gatsby-site/migrations/data/oecd_relationships_2026_07_30.json",
        "oecd_relationships_2026_07_30.json",
        "2026-07-30",
        "22a37f2b38a02fc4b4cce2908340d744ef6bbc1882d2799847f3f3bc69f26d55",
    )
    mit_tracker: PinnedFileSettings = _pin(
        "mit_tracker",
        "https://airi-echarts-visualizations.vercel.app/api/data/incidents?src=incidents-arcola&chartType=incident-list",
        "mit_tracker_incident_list.json",
        "snapshot",
        None,
    )
    charlotin: PinnedFileSettings = _pin(
        "charlotin",
        "https://www.damiencharlotin.com/hallucinations/hallucinations/download.csv",
        "charlotin_hallucinations.csv",
        "snapshot",
        None,
    )
    fmti_2025_12: PinnedFileSettings = _pin(
        "fmti", f"{_FMTI}/Dec2025/Dec2025_scores.csv", "fmti_Dec2025_scores.csv", "2025-12",
        "6322c32e100397e9ccf572321d4138ad569e98f2d1517a4af5335973ea3c0094",
    )
    fmti_2025_12_indicators: PinnedFileSettings = _pin(
        "fmti", f"{_FMTI}/Dec2025/Dec2025_indicators.csv", "fmti_Dec2025_indicators.csv", "2025-12",
        "ab3bbdebf09f5d015909145272553bcd41b86a0129c73c4aef4722f325577c08",
    )
    fmti_2024_05: PinnedFileSettings = _pin(
        "fmti", f"{_FMTI}/May2024/May2024_scores.csv", "fmti_May2024_scores.csv", "2024-05",
        "4e8e2d593d350d660608fab14c3702dcc692daed03d192e0c0aac8db6105f237",
    )
    fmti_2023_10: PinnedFileSettings = _pin(
        "fmti", f"{_FMTI}/October2023/October2023_scores.csv", "fmti_October2023_scores.csv", "2023-10",
        "f608abc65433fb4277825cb84c408ac5ec49bf36e4c7dbdd6d8d33eee00daa4f",
    )
    epoch_notable: PinnedFileSettings = _pin(
        "epoch", "https://epoch.ai/data/notable_ai_models.csv", "epoch_notable_ai_models.csv",
        "snapshot", None,
    )
    mitre_atlas: PinnedFileSettings = _pin(
        "mitre_atlas",
        "https://raw.githubusercontent.com/mitre-atlas/atlas-data/v2026.09/dist/v6/ATLAS-2026.09.yaml",
        "ATLAS-2026.09.yaml",
        "2026.09",
        "935efa93e28294432d3e2f537eb94991ef8d1f8c58341cd360ea3321ddb66688",
    )
    onet: PinnedFileSettings = _pin(
        "onet", "https://www.onetcenter.org/dl_files/database/db_30_2_text.zip", "onet_db_30_2_text.zip",
        "30.2", "b5479271931796b838f7173dc0f673a9ec961b7833ac87168fd11e92e7453741",
    )
    ms_wwai_iwa: PinnedFileSettings = _pin(
        "ms_working_with_ai", f"{_MS_WWAI}/iwa_metrics.csv", "ms_wwai_iwa_metrics.csv", "v1.1",
        "524f718dba31c987f0d04b55d81fac84f95533a143dfb780e04e63fb831abcf2",
    )
    ms_wwai_soc: PinnedFileSettings = _pin(
        "ms_working_with_ai", f"{_MS_WWAI}/soc_metrics.csv", "ms_wwai_soc_metrics.csv", "v1.1",
        "c452eb71acf0cca7cfd236025a124802d148fed6c31f5e1baa342dd7d1babbfa",
    )
    ms_wwai_applicability: PinnedFileSettings = _pin(
        "ms_working_with_ai", f"{_MS_WWAI}/ai_applicability_scores.csv",
        "ms_wwai_ai_applicability_scores.csv", "v1.1",
        "204c7e6a5ec704156212f88a6282dba7508c8b90e5df7c0d590088b2b44aa7d2",
    )
    ms_wwai_soc_to_iwas: PinnedFileSettings = _pin(
        "ms_working_with_ai", f"{_MS_WWAI}/soc_to_iwas.csv", "ms_wwai_soc_to_iwas.csv", "v1.1",
        "6b4fb16f36f099bbb4dd3ffb99659bbbf791389ceab4d6b23399c7a263f77246",
    )
    ms_wwai_soc_iwa_weights: PinnedFileSettings = _pin(
        "ms_working_with_ai", f"{_MS_WWAI}/soc_iwa_weights.csv", "ms_wwai_soc_iwa_weights.csv", "v1.1",
        "f6467d16e4af622eca06ce07b3d9b12519998ca9504743e7f08c629592771891",
    )
    ms_diffusion: PinnedFileSettings = _pin(
        "ms_ai_diffusion", f"{_MS_DIFFUSION}/data/AI_Diffusion_Q22026_Update.csv",
        "ms_ai_diffusion_q2_2026.csv", "2026-Q2",
        "4a076d6aded6d8c9e60ddfff8a28476a72bb94e5293ae8feaa40c6bda06bd92a",
    )
    aei_v6_claude_ai: PinnedFileSettings = _pin(
        "anthropic_aei", f"{_HF_AEI}/release_2026_06_26/data/aei_claude_ai_2026-06-26.csv",
        "aei_v6_claude_ai_2026-06-26.csv", "2026-06-26",
        "f974b358bce0e5a8417510c61da4342234cd0de9d9d0b62acf4c6dbcf8ec7b68",
    )
    aei_v6_1p_api: PinnedFileSettings = _pin(
        "anthropic_aei", f"{_HF_AEI}/release_2026_06_26/data/aei_1p_api_2026-06-26.csv",
        "aei_v6_1p_api_2026-06-26.csv", "2026-06-26",
        "62197f003e001945ad130c2f26f5e07f3fda45ff41644df91444b04fd524a19f",
    )
    aei_v5_claude_ai: PinnedFileSettings = _pin(
        "anthropic_aei",
        f"{_HF_AEI}/release_2026_03_24/data/aei_raw_claude_ai_2026-02-05_to_2026-02-12.csv",
        "aei_v5_raw_claude_ai_2026-02-05_to_2026-02-12.csv", "2026-03-24",
        "69ebf6f9afc1e3be45caab172a84ae09e78bf41b97e1c310100d81c8a35a7433",
    )
    aei_v4_claude_ai: PinnedFileSettings = _pin(
        "anthropic_aei",
        f"{_HF_AEI}/release_2026_01_15/data/intermediate/aei_raw_claude_ai_2025-11-13_to_2025-11-20.csv",
        "aei_v4_raw_claude_ai_2025-11-13_to_2025-11-20.csv", "2026-01-15",
        "70dc16780061b84d3f34ddf7fe5c978d65c99a5ef58afd78f9315f886a6a5873",
    )
    oai_signals: PinnedFileSettings = _pin(
        "openai_signals", "https://cdn.openai.com/signals/data-download-csv.zip",
        "openai_signals_v3_0.zip", "v3.0",
        "04ab1a32e509aa75fd150f0d21c4d126305cc84018fc01a02a097088eaff6ef6",
    )
    oai_jobs: PinnedFileSettings = _pin(
        "openai_jobs", "https://cdn.openai.com/signals/ai-job-transition-framework-data-download.zip",
        "openai_ai_jobs_transition_2026_04.zip", "2026-04",
        "26916d75eb2c819d356fa01b507ce02eee85bfc825dcad71d13b1c8d65ab45c9",
    )
    google_atlas: PinnedFileSettings = _pin(
        "google_atlas", "https://ai.google/economy/atlas/embed-report-2026/atlas2026/data/atlas_v1_public_data.zip",
        "google_atlas_v1_public_data.zip", "v1.0",
        "e6f53da0c3ecab9fb0ee6084ae8d1927f7987e40a10331338005a1419bc2bf81",
    )
```

在 `external/base.py` 里追加（import 加 `from risk_radar.core.config import ExternalSourcesSettings, PinnedFileSettings`；`core.config` 不导入 `external`，所以没有循环）：

```python
def pinned_files(settings: ExternalSourcesSettings) -> dict[str, PinnedFile]:
    """Return every pinned file of the external settings, keyed by file id (the field name)."""
    out: dict[str, PinnedFile] = {}
    for name in type(settings).model_fields:
        value = getattr(settings, name)
        if isinstance(value, PinnedFileSettings):
            out[name] = PinnedFile(
                file_id=name,
                source_id=value.source_id,
                url=value.url,
                filename=value.filename,
                version=value.version,
                sha256=value.sha256,
            )
    return out
```

`Settings` 里在 `mitigation` 之后加 `external: ExternalSourcesSettings = Field(default_factory=ExternalSourcesSettings)`。

- [ ] **步骤 4：运行，确认通过**

运行：`.venv/Scripts/python.exe -m pytest tests/unit/core -v`
预期：全部通过。

### 任务 5：新表、帧规格和 point id；`UnitOfWork.repo`

**文件**：
- 修改：`src/risk_radar/db/models.py`（新增一节 `# --- external sources (M8)`；import 里加 `Double`）
- 新建：`src/risk_radar/external/schema.py`
- 修改：`src/risk_radar/db/unit_of_work.py`（`_repo` 改名为公开的 `repo`，所有属性改为调用 `self.repo(...)`）
- 测试：`tests/unit/external/test_schema.py`

**接口**：
- 产出 ORM 模型：`IncidentLinkRow`、`IncidentRatingRow`、`OnetActivity`、`OccupationActivity`、`UsageActivityMetric`、`UsageOccupationMetric`、`OrgRatingRow`、`AiModel`、`AtlasObject`、`AtlasRelation`、`VendorDisclosure`。
- 帧规格：`INCIDENT_LINKS`、`INCIDENT_RATINGS`、`ONET_ACTIVITIES`、`OCCUPATION_ACTIVITIES`、`USAGE_ACTIVITY_METRICS`、`USAGE_OCCUPATION_METRICS`、`ORG_RATINGS`、`AI_MODELS`、`ATLAS_OBJECTS`、`ATLAS_RELATIONS`、`VENDOR_DISCLOSURES`，以及 `EXTERNAL_TABLES: tuple[tuple[type[Base], FrameSpec], ...]`。
- point id：`stable_point_id(namespace, key)`、`disclosure_point_id`、`onet_point_id`、`atlas_point_id`。
- `UnitOfWork.repo(cls)`：分计划的 repository 不加 UoW 属性，用 `uow.repo(XRepository)` 取。

- [ ] **步骤 1：写失败的测试**

```python
"""External tables: schema creation, spec/model agreement and stable point ids."""

from __future__ import annotations

import pytest
from sqlalchemy import inspect

from risk_radar.db.session import Database
from risk_radar.external.schema import (
    EXTERNAL_TABLES,
    atlas_point_id,
    disclosure_point_id,
    onet_point_id,
    stable_point_id,
)

BOOKKEEPING = {
    "id", "created_at", "updated_at", "created_by", "updated_by", "version",
    "is_deleted", "deleted_at", "deleted_by", "source_snapshot_id", "last_ingest_run_id",
}


def test_schema_creates_on_sqlite() -> None:
    """All external tables are created on SQLite."""
    db = Database.sqlite()
    db.create_schema()
    names = {model.__tablename__ for model, _ in EXTERNAL_TABLES}
    assert names <= set(inspect(db.engine).get_table_names())
    assert len(names) == 11
    db.dispose()


@pytest.mark.parametrize(("model", "spec"), EXTERNAL_TABLES, ids=lambda x: getattr(x, "name", ""))
def test_spec_matches_model(model: type, spec: object) -> None:
    """Each frame spec lists exactly the model's payload columns and natural key."""
    columns = {c.name for c in model.__table__.columns} - BOOKKEEPING
    assert set(spec.column_names) == columns
    assert spec.natural_key == model.__natural_key__
    assert spec.name == model.__tablename__


def test_point_ids_are_stable_positive_and_namespaced() -> None:
    """Point ids are deterministic 60-bit integers that differ across namespaces."""
    assert disclosure_point_id("openai-2026-fish-food") == disclosure_point_id(" openai-2026-fish-food ")
    assert 0 < onet_point_id("4.A.1.a.1.I01") < 2**63
    assert onet_point_id("X") != atlas_point_id("X")
    assert stable_point_id("atlas", "AML.T0051") == atlas_point_id("AML.T0051")
    with pytest.raises(ValueError):
        stable_point_id("atlas", "  ")
```

- [ ] **步骤 2：运行，确认失败**

运行：`.venv/Scripts/python.exe -m pytest tests/unit/external/test_schema.py -v`
预期：ImportError。

- [ ] **步骤 3：实现**

`db/models.py`：import 加 `Double`；在 mitigations 一节之后追加：

```python
# --------------------------------------------------------------------------- external sources (M8)


class IncidentLinkRow(AuditMixin, SoftDeleteMixin, IngestedMixin, Base):
    """An external page that records the same AIID incident (e.g. OECD AIM), from a pinned map."""

    __tablename__ = "incident_links"
    __natural_key__ = ("incident_id", "source", "url")
    __table_args__ = (UniqueConstraint("incident_id", "source", "url"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    incident_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("incidents.incident_id"), nullable=False, index=True
    )
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    url: Mapped[str] = mapped_column(String(512), nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True)


class IncidentRatingRow(AuditMixin, SoftDeleteMixin, IngestedMixin, Base):
    """A third-party rating of one AIID incident (e.g. MIT AI Incident Tracker severity)."""

    __tablename__ = "incident_ratings"
    __natural_key__ = ("incident_id", "source")
    __table_args__ = (UniqueConstraint("incident_id", "source"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    incident_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("incidents.incident_id"), nullable=False, index=True
    )
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    highest_severity: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    llm_subdomain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ai_system: Mapped[str | None] = mapped_column(String(255), nullable=True)
    snapshot_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class OnetActivity(AuditMixin, SoftDeleteMixin, IngestedMixin, Base):
    """One O*NET work activity (GWA, IWA or DWA) with its parent and vector point id."""

    __tablename__ = "onet_activities"
    __natural_key__ = ("code",)
    __table_args__ = (Index("ix_onet_activities_level_parent", "level", "parent_code"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    level: Mapped[str] = mapped_column(String(8), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    parent_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    point_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False)


class OccupationActivity(AuditMixin, SoftDeleteMixin, IngestedMixin, Base):
    """Weight of one O*NET IWA within one detailed SOC occupation."""

    __tablename__ = "occupation_activities"
    __natural_key__ = ("soc_code", "iwa_code")
    __table_args__ = (
        UniqueConstraint("soc_code", "iwa_code"),
        Index("ix_occupation_activities_iwa", "iwa_code"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    soc_code: Mapped[str] = mapped_column(String(16), nullable=False)
    iwa_code: Mapped[str] = mapped_column(String(32), nullable=False)
    weight: Mapped[float] = mapped_column(Double, nullable=False)


class UsageActivityMetric(AuditMixin, SoftDeleteMixin, IngestedMixin, Base):
    """One global vendor usage metric for one O*NET IWA in one period."""

    __tablename__ = "usage_activity_metrics"
    __natural_key__ = ("vendor", "dataset", "release", "period_start", "iwa_code", "metric")
    __table_args__ = (
        UniqueConstraint("vendor", "dataset", "release", "period_start", "iwa_code", "metric"),
        Index("ix_usage_activity_iwa_vendor", "iwa_code", "vendor"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    vendor: Mapped[str] = mapped_column(String(16), nullable=False)
    dataset: Mapped[str] = mapped_column(String(64), nullable=False)
    release: Mapped[str] = mapped_column(String(32), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    iwa_code: Mapped[str] = mapped_column(String(32), nullable=False)
    metric: Mapped[str] = mapped_column(String(64), nullable=False)
    value: Mapped[float] = mapped_column(Double, nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)


class UsageOccupationMetric(AuditMixin, SoftDeleteMixin, IngestedMixin, Base):
    """One global vendor usage metric for one SOC occupation (group) in one period."""

    __tablename__ = "usage_occupation_metrics"
    __natural_key__ = ("vendor", "dataset", "release", "period_start", "soc_code", "metric")
    __table_args__ = (
        UniqueConstraint("vendor", "dataset", "release", "period_start", "soc_code", "metric"),
        Index("ix_usage_occupation_soc", "soc_code"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    vendor: Mapped[str] = mapped_column(String(16), nullable=False)
    dataset: Mapped[str] = mapped_column(String(64), nullable=False)
    release: Mapped[str] = mapped_column(String(32), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    soc_code: Mapped[str] = mapped_column(String(16), nullable=False)
    soc_level: Mapped[str] = mapped_column(String(8), nullable=False)
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    metric: Mapped[str] = mapped_column(String(64), nullable=False)
    value: Mapped[float] = mapped_column(Double, nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)


class OrgRatingRow(AuditMixin, SoftDeleteMixin, IngestedMixin, Base):
    """One external rating of an organization (FMTI score, FLI grade, ...)."""

    __tablename__ = "org_ratings"
    __natural_key__ = ("source", "edition", "organization_key", "metric")
    __table_args__ = (UniqueConstraint("source", "edition", "organization_key", "metric"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    edition: Mapped[str] = mapped_column(String(32), nullable=False)
    organization_key: Mapped[str] = mapped_column(String(128), nullable=False)
    metric: Mapped[str] = mapped_column(String(128), nullable=False)
    organization_slug: Mapped[str | None] = mapped_column(SlugString, nullable=True, index=True)
    value_num: Mapped[float | None] = mapped_column(Double, nullable=True)
    value_text: Mapped[str | None] = mapped_column(String(64), nullable=True)
    url: Mapped[str | None] = mapped_column(String(512), nullable=True)


class AiModel(AuditMixin, SoftDeleteMixin, IngestedMixin, Base):
    """One notable AI model from Epoch AI's database."""

    __tablename__ = "ai_models"
    __natural_key__ = ("model_key",)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    model_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    organization_raw: Mapped[str | None] = mapped_column(String(512), nullable=True)
    organization_slug: Mapped[str | None] = mapped_column(SlugString, nullable=True, index=True)
    publication_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    training_compute_flop: Mapped[float | None] = mapped_column(Double, nullable=True)
    parameters: Mapped[float | None] = mapped_column(Double, nullable=True)
    frontier: Mapped[bool] = mapped_column(Boolean, nullable=False)
    notability: Mapped[str | None] = mapped_column(String(512), nullable=True)


class AtlasObject(AuditMixin, SoftDeleteMixin, IngestedMixin, Base):
    """One MITRE ATLAS object: tactic, technique (incl. sub-technique), mitigation or case study."""

    __tablename__ = "atlas_objects"
    __natural_key__ = ("atlas_id",)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    atlas_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    platforms: Mapped[list[str]] = mapped_column(JsonDoc, nullable=False)
    categories: Mapped[list[str]] = mapped_column(JsonDoc, nullable=False)
    maturity: Mapped[str | None] = mapped_column(String(32), nullable=True)
    point_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False)


class AtlasRelation(AuditMixin, SoftDeleteMixin, IngestedMixin, Base):
    """One MITRE ATLAS relationship (achieves, mitigates, specializes, employs, sequences)."""

    __tablename__ = "atlas_relations"
    __natural_key__ = ("source_id", "relation", "target_id")
    __table_args__ = (
        UniqueConstraint("source_id", "relation", "target_id"),
        Index("ix_atlas_relations_target", "target_id"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    source_id: Mapped[str] = mapped_column(String(32), nullable=False)
    relation: Mapped[str] = mapped_column(String(16), nullable=False)
    target_id: Mapped[str] = mapped_column(String(32), nullable=False)


class VendorDisclosure(AuditMixin, SoftDeleteMixin, IngestedMixin, Base):
    """One curated vendor disclosure (threat case, self-reported model incident or notice)."""

    __tablename__ = "vendor_disclosures"
    __natural_key__ = ("disclosure_id",)
    __table_args__ = (
        Index("ix_vendor_disclosures_vendor_published", "vendor", "published_date"),
        Index("ix_vendor_disclosures_domain", "mit_risk_domain"),
        Index("ft_vendor_disclosures_text", "title", "summary", mysql_prefix="FULLTEXT"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    disclosure_id: Mapped[str] = mapped_column(String(96), unique=True, nullable=False)
    point_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False)
    vendor: Mapped[str] = mapped_column(String(16), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    category_vendor: Mapped[str | None] = mapped_column(String(128), nullable=True)
    mit_subdomain: Mapped[str] = mapped_column(String(128), nullable=False)
    mit_risk_domain: Mapped[str] = mapped_column(String(128), nullable=False)
    ai_role: Mapped[str] = mapped_column(String(16), nullable=False)
    setting: Mapped[str | None] = mapped_column(String(32), nullable=True)
    actor_origin: Mapped[str | None] = mapped_column(String(128), nullable=True)
    incident_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    discovered_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    published_date: Mapped[date] = mapped_column(Date, nullable=False)
    report_title: Mapped[str] = mapped_column(String(512), nullable=False)
    report_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    case_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    page_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    models: Mapped[list[str]] = mapped_column(JsonDoc, nullable=False)
    organization_slug: Mapped[str | None] = mapped_column(SlugString, nullable=True)
```

新建 `external/schema.py`：

```python
"""Contract for M8 external tables: frame specs, the model/spec registry and stable point ids.

Producers (external readers) emit frames matching these specs; `ExternalTableStage` validates and
syncs them. Owned by the main thread.
"""

from __future__ import annotations

from risk_radar.core.hashing import sha256_hex
from risk_radar.db.base import Base
from risk_radar.db.models import (
    AiModel,
    AtlasObject,
    AtlasRelation,
    IncidentLinkRow,
    IncidentRatingRow,
    OccupationActivity,
    OnetActivity,
    OrgRatingRow,
    UsageActivityMetric,
    UsageOccupationMetric,
    VendorDisclosure,
)
from risk_radar.ingestion.schema import CONTENT_HASH, ColumnKind, ColumnSpec, FrameSpec


def _c(name: str, kind: ColumnKind, nullable: bool = True) -> ColumnSpec:
    """Shorthand constructor for ColumnSpec."""
    return ColumnSpec(name, kind, nullable)


_HASH = _c(CONTENT_HASH, "str", False)

INCIDENT_LINKS = FrameSpec(
    name="incident_links",
    natural_key=("incident_id", "source", "url"),
    columns=(
        _c("incident_id", "int", False),
        _c("source", "str", False),
        _c("url", "str", False),
        _c("external_id", "str"),
        _HASH,
    ),
)
INCIDENT_RATINGS = FrameSpec(
    name="incident_ratings",
    natural_key=("incident_id", "source"),
    columns=(
        _c("incident_id", "int", False),
        _c("source", "str", False),
        _c("highest_severity", "int"),
        _c("llm_subdomain", "str"),
        _c("ai_system", "str"),
        _c("snapshot_date", "date"),
        _HASH,
    ),
)
ONET_ACTIVITIES = FrameSpec(
    name="onet_activities",
    natural_key=("code",),
    columns=(
        _c("code", "str", False),
        _c("level", "str", False),
        _c("title", "str", False),
        _c("parent_code", "str"),
        _c("point_id", "int", False),
        _HASH,
    ),
)
OCCUPATION_ACTIVITIES = FrameSpec(
    name="occupation_activities",
    natural_key=("soc_code", "iwa_code"),
    columns=(
        _c("soc_code", "str", False),
        _c("iwa_code", "str", False),
        _c("weight", "float", False),
        _HASH,
    ),
)
USAGE_ACTIVITY_METRICS = FrameSpec(
    name="usage_activity_metrics",
    natural_key=("vendor", "dataset", "release", "period_start", "iwa_code", "metric"),
    columns=(
        _c("vendor", "str", False),
        _c("dataset", "str", False),
        _c("release", "str", False),
        _c("period_start", "date", False),
        _c("period_end", "date", False),
        _c("iwa_code", "str", False),
        _c("metric", "str", False),
        _c("value", "float", False),
        _c("unit", "str", False),
        _HASH,
    ),
)
USAGE_OCCUPATION_METRICS = FrameSpec(
    name="usage_occupation_metrics",
    natural_key=("vendor", "dataset", "release", "period_start", "soc_code", "metric"),
    columns=(
        _c("vendor", "str", False),
        _c("dataset", "str", False),
        _c("release", "str", False),
        _c("period_start", "date", False),
        _c("period_end", "date", False),
        _c("soc_code", "str", False),
        _c("soc_level", "str", False),
        _c("title", "str"),
        _c("metric", "str", False),
        _c("value", "float", False),
        _c("unit", "str", False),
        _HASH,
    ),
)
ORG_RATINGS = FrameSpec(
    name="org_ratings",
    natural_key=("source", "edition", "organization_key", "metric"),
    columns=(
        _c("source", "str", False),
        _c("edition", "str", False),
        _c("organization_key", "str", False),
        _c("metric", "str", False),
        _c("organization_slug", "str"),
        _c("value_num", "float"),
        _c("value_text", "str"),
        _c("url", "str"),
        _HASH,
    ),
)
AI_MODELS = FrameSpec(
    name="ai_models",
    natural_key=("model_key",),
    columns=(
        _c("model_key", "str", False),
        _c("name", "str", False),
        _c("organization_raw", "str"),
        _c("organization_slug", "str"),
        _c("publication_date", "date"),
        _c("domain", "str"),
        _c("training_compute_flop", "float"),
        _c("parameters", "float"),
        _c("frontier", "bool", False),
        _c("notability", "str"),
        _HASH,
    ),
)
ATLAS_OBJECTS = FrameSpec(
    name="atlas_objects",
    natural_key=("atlas_id",),
    columns=(
        _c("atlas_id", "str", False),
        _c("kind", "str", False),
        _c("name", "str", False),
        _c("description", "str", False),
        _c("platforms", "json", False),
        _c("categories", "json", False),
        _c("maturity", "str"),
        _c("point_id", "int", False),
        _HASH,
    ),
)
ATLAS_RELATIONS = FrameSpec(
    name="atlas_relations",
    natural_key=("source_id", "relation", "target_id"),
    columns=(
        _c("source_id", "str", False),
        _c("relation", "str", False),
        _c("target_id", "str", False),
        _HASH,
    ),
)
VENDOR_DISCLOSURES = FrameSpec(
    name="vendor_disclosures",
    natural_key=("disclosure_id",),
    columns=(
        _c("disclosure_id", "str", False),
        _c("point_id", "int", False),
        _c("vendor", "str", False),
        _c("kind", "str", False),
        _c("title", "str", False),
        _c("summary", "str", False),
        _c("category_vendor", "str"),
        _c("mit_subdomain", "str", False),
        _c("mit_risk_domain", "str", False),
        _c("ai_role", "str", False),
        _c("setting", "str"),
        _c("actor_origin", "str"),
        _c("incident_date", "date"),
        _c("discovered_date", "date"),
        _c("published_date", "date", False),
        _c("report_title", "str", False),
        _c("report_url", "str", False),
        _c("case_url", "str"),
        _c("page_ref", "str", False),
        _c("models", "json", False),
        _c("organization_slug", "str"),
        _HASH,
    ),
)

#: Every external table with its frame spec (used by stages, tests and README tables).
EXTERNAL_TABLES: tuple[tuple[type[Base], FrameSpec], ...] = (
    (IncidentLinkRow, INCIDENT_LINKS),
    (IncidentRatingRow, INCIDENT_RATINGS),
    (OnetActivity, ONET_ACTIVITIES),
    (OccupationActivity, OCCUPATION_ACTIVITIES),
    (UsageActivityMetric, USAGE_ACTIVITY_METRICS),
    (UsageOccupationMetric, USAGE_OCCUPATION_METRICS),
    (OrgRatingRow, ORG_RATINGS),
    (AiModel, AI_MODELS),
    (AtlasObject, ATLAS_OBJECTS),
    (AtlasRelation, ATLAS_RELATIONS),
    (VendorDisclosure, VENDOR_DISCLOSURES),
)


def stable_point_id(namespace: str, key: str) -> int:
    """Return a stable positive 60-bit id for `key` within `namespace` (Qdrant point id)."""
    if not key or not key.strip():
        raise ValueError("key must be non-empty")
    return int(sha256_hex(f"{namespace}:{key.strip()}")[:15], 16)


def disclosure_point_id(disclosure_id: str) -> int:
    """Return the point id of a vendor disclosure."""
    return stable_point_id("disclosure", disclosure_id)


def onet_point_id(code: str) -> int:
    """Return the point id of an O*NET activity."""
    return stable_point_id("onet", code)


def atlas_point_id(atlas_id: str) -> int:
    """Return the point id of a MITRE ATLAS object."""
    return stable_point_id("atlas", atlas_id)
```

`db/unit_of_work.py`：把 `def _repo[R](self, cls: type[R]) -> R:` 改名为 `def repo[R](self, cls: type[R]) -> R:`，docstring 改为 "Return (creating once) the repository of a class bound to the session; slices use it for their own repositories."，9 个属性里的 `self._repo(` 全部改为 `self.repo(`。

- [ ] **步骤 4：运行，确认通过**

运行：`.venv/Scripts/python.exe -m pytest tests/unit/external tests/unit/db -v`
预期：全部通过。

### 任务 6：表加载和向量行的契约；通用导入 / 索引阶段

**文件**：
- 修改：`src/risk_radar/external/base.py`（追加 `TableFrame`、`ExternalLoad`、`ExternalTableSource`、`VectorRow`、`VectorRowSource`）
- 新建：`src/risk_radar/external/usage/__init__.py`（docstring）、`src/risk_radar/external/usage/base.py`（`VendorUsageReader` 协议）
- 新建：`src/risk_radar/pipeline/external_stages.py`
- 修改：`src/risk_radar/pipeline/mitigation_stages.py`（`IndexMitigationsStage` 改为 `IndexCollectionStage` 的子类）、`src/risk_radar/pipeline/__init__.py`（导出新类）
- 测试：`tests/unit/pipeline/test_external_stages.py`（现有的 `test_mitigation_stages.py` 必须原样通过）

**接口**：

```python
@dataclass(frozen=True)
class TableFrame:
    model: type[Base]; spec: FrameSpec; frame: pd.DataFrame

@dataclass(frozen=True)
class ExternalLoad:
    snapshot_id: str            # <= 32 chars, stored in source_snapshot_id
    tables: tuple[TableFrame, ...]
    quality: DataQualityReport
    inputs: Mapping[str, str]   # file_id -> sha256

class ExternalTableSource(Protocol):
    @property
    def cleaning_version(self) -> str: ...
    def inputs(self) -> Mapping[str, str]: ...   # acquires files; file_id -> sha256
    def load(self) -> ExternalLoad: ...

@dataclass(frozen=True, slots=True)
class VectorRow:
    point_id: int; content_hash: str; text: str; payload: Mapping[str, Any]

class VectorRowSource(Protocol):
    @property
    def load_stage(self) -> str: ...
    def vector_rows(self) -> list[VectorRow]: ...      # active rows only
    def inactive_point_ids(self) -> list[int]: ...

ExternalTableStage(name: str, source: ExternalTableSource, synchronizer: BulkSynchronizer, *, on_data_changed: Callable[[], None])
IndexCollectionStage(name: str, db: Database, rows: VectorRowSource, embedder: Embedder, store: VectorStore, *, embed_batch_size: int = 64)

class VendorUsageReader(Protocol):           # external/usage/base.py
    @property
    def vendor(self) -> str: ...
    def pins(self) -> tuple[PinnedFile, ...]: ...
    def activity_frame(self, paths: Mapping[str, Path], quality: DataQualityReport) -> pd.DataFrame: ...    # USAGE_ACTIVITY_METRICS rows
    def occupation_frame(self, paths: Mapping[str, Path], quality: DataQualityReport) -> pd.DataFrame: ...  # USAGE_OCCUPATION_METRICS rows
    def display_frames(self, paths: Mapping[str, Path]) -> Mapping[str, pd.DataFrame]: ...                  # for the static builder
```

`paths` 的键是 file_id。`ExternalTableStage.run` 的统计：`{"inputs", "tables": {table: {"rows", inserted, updated, ...}}, "writes", "quality"}`；有写入时 `ctx.defer(on_data_changed)`。`IndexCollectionStage` 的统计键和现在的 `IndexMitigationsStage` 一样：`active`、`unchanged`、`embedded`、`upserted`、`soft_deleted`；写入 Qdrant 的 payload = `row.payload` 加上 `content_hash`。

- [ ] **步骤 1：写失败的测试** `tests/unit/pipeline/test_external_stages.py`

```python
"""Generic external stages: table load idempotency, soft delete, vector index incremental updates."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import pandas as pd
import pytest
from qdrant_client import QdrantClient
from sqlalchemy import select

from risk_radar.core.resilience import RetryPolicy
from risk_radar.db.audit import install_audit_hooks
from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.dialect import AdvisoryLocks
from risk_radar.db.models import AiModel
from risk_radar.db.session import Database
from risk_radar.domain.enums import RunStatus
from risk_radar.external.base import ExternalLoad, TableFrame, VectorRow
from risk_radar.external.schema import AI_MODELS
from risk_radar.ingestion.schema import DataQualityReport, with_content_hash
from risk_radar.pipeline import ExternalTableStage, IndexCollectionStage, IngestionPipeline
from risk_radar.vector.base import PAYLOAD_CONTENT_HASH
from risk_radar.vector.embedders import HashingEmbedder
from risk_radar.vector.qdrant_store import QdrantVectorStore

DIM = 32


def _models(names: list[str]) -> pd.DataFrame:
    """Build an AI_MODELS frame for the given model names."""
    n = len(names)
    frame = pd.DataFrame(
        {
            "model_key": pd.array([x.lower() for x in names], dtype="string"),
            "name": pd.array(names, dtype="string"),
            "organization_raw": pd.array(["Org"] * n, dtype="string"),
            "organization_slug": pd.array([None] * n, dtype="string"),
            "publication_date": pd.to_datetime([date(2026, 1, 1)] * n).astype("datetime64[s]"),
            "domain": pd.array(["Language"] * n, dtype="string"),
            "training_compute_flop": pd.array([1e24] * n, dtype="Float64"),
            "parameters": pd.array([None] * n, dtype="Float64"),
            "frontier": pd.array([False] * n, dtype="boolean"),
            "notability": pd.array([None] * n, dtype="string"),
        }
    )
    return with_content_hash(frame, AI_MODELS)


@dataclass
class FakeTableSource:
    """Table source whose model names and input hash a test can change."""

    names: list[str] = field(default_factory=lambda: ["Alpha", "Beta"])
    sha: str = "a" * 64
    cleaning_version: str = "1"

    def inputs(self) -> Mapping[str, str]:
        """Return the single input hash."""
        return {"demo": self.sha}

    def load(self) -> ExternalLoad:
        """Return one table frame."""
        return ExternalLoad(
            snapshot_id="demo-1",
            tables=(TableFrame(AiModel, AI_MODELS, _models(self.names)),),
            quality=DataQualityReport(),
            inputs=self.inputs(),
        )


@dataclass
class ModelRows:
    """Vector rows read from the ai_models table."""

    db: Database
    load_stage: str = "load_demo"

    def vector_rows(self) -> list[VectorRow]:
        """Return one row per active model."""
        with self.db.session() as s:
            rows = s.execute(select(AiModel).where(AiModel.is_deleted.is_(False))).scalars().all()
            return [
                VectorRow(len(r.model_key) * 1000 + ord(r.model_key[0]), r.content_hash, r.name, {"name": r.name})
                for r in rows
            ]

    def inactive_point_ids(self) -> list[int]:
        """Return ids of soft-deleted models."""
        with self.db.session() as s:
            rows = s.execute(select(AiModel).where(AiModel.is_deleted.is_(True))).scalars().all()
            return [len(r.model_key) * 1000 + ord(r.model_key[0]) for r in rows]


@dataclass
class Harness:
    """Pipeline with one generic load stage and one generic index stage."""

    db: Database
    source: FakeTableSource
    store: QdrantVectorStore
    pipeline: IngestionPipeline
    changes: list[int]

    def run(self) -> Any:
        """Run both stages."""
        return self.pipeline.run("demo")


@pytest.fixture
def harness() -> Iterator[Harness]:
    """Wire the generic stages on SQLite and Qdrant :memory:."""
    db = Database.sqlite(session_hooks=(install_audit_hooks,))
    db.create_schema()
    store = QdrantVectorStore(
        QdrantClient(location=":memory:"),
        collection_name="demo_test",
        dimension=DIM,
        retry=RetryPolicy(max_attempts=1),
    )
    source, changes = FakeTableSource(), []
    stages = [
        ExternalTableStage("load_demo", source, BulkSynchronizer(db), on_data_changed=lambda: changes.append(1)),
        IndexCollectionStage("index_demo", db, ModelRows(db), HashingEmbedder(DIM), store, embed_batch_size=1),
    ]
    yield Harness(db, source, store, IngestionPipeline(stages, db, AdvisoryLocks(db)), changes)
    db.dispose()


def test_first_run_loads_and_indexes(harness: Harness) -> None:
    """The first run inserts every row, embeds every point and notifies once."""
    report = harness.run()
    load, index = report.outcome("load_demo"), report.outcome("index_demo")
    assert load.status == index.status == RunStatus.SUCCEEDED
    assert load.stats["writes"] == 2 and load.stats["tables"]["ai_models"]["inserted"] == 2
    assert index.stats["embedded"] == index.stats["upserted"] == 2
    assert harness.changes == [1]
    point = harness.store.active_points()[0]
    assert len(point.payload[PAYLOAD_CONTENT_HASH]) == 64 and "name" in point.payload


def test_unchanged_input_skips_both_stages(harness: Harness) -> None:
    """A second run with the same input hash skips without writes."""
    harness.run()
    report = harness.run()
    assert report.statuses() == {"load_demo": RunStatus.SKIPPED.value, "index_demo": RunStatus.SKIPPED.value}
    assert harness.changes == [1]


def test_new_hash_same_rows_writes_nothing(harness: Harness) -> None:
    """A new input hash with identical rows reloads with zero writes and no re-embedding."""
    harness.run()
    harness.source.sha = "b" * 64
    report = harness.run()
    assert report.outcome("load_demo").stats["writes"] == 0
    assert report.outcome("index_demo").stats["embedded"] == 0
    assert harness.changes == [1]


def test_removed_row_is_soft_deleted_and_hidden(harness: Harness) -> None:
    """A row missing from the source is soft-deleted and its point hidden."""
    harness.run()
    harness.source.names, harness.source.sha = ["Alpha"], "c" * 64
    report = harness.run()
    assert report.outcome("load_demo").stats["tables"]["ai_models"]["soft_deleted"] == 1
    assert report.outcome("index_demo").stats["soft_deleted"] == 1
    assert harness.store.count() == 1


def test_invalid_frame_fails_the_stage(harness: Harness) -> None:
    """A frame with duplicate natural keys fails the stage before any write."""
    harness.source.names = ["Alpha", "alpha"]
    with pytest.raises(Exception, match="duplicate natural keys"):
        harness.run()
    with harness.db.session() as s:
        assert s.execute(select(AiModel)).first() is None
```

- [ ] **步骤 2：运行，确认失败**

运行：`.venv/Scripts/python.exe -m pytest tests/unit/pipeline/test_external_stages.py -v`
预期：ImportError（`ExternalTableStage` 不存在）。

- [ ] **步骤 3：实现**

追加到 `external/base.py`（import 里加 `from collections.abc import Mapping`、`from typing import Any, Protocol`、`import pandas as pd`、`from risk_radar.db.base import Base`、`from risk_radar.ingestion.schema import DataQualityReport, FrameSpec`）：

```python
@dataclass(frozen=True)
class TableFrame:
    """One cleaned frame bound to its target table and frame spec."""

    model: type[Base]
    spec: FrameSpec
    frame: pd.DataFrame


@dataclass(frozen=True)
class ExternalLoad:
    """Everything one external source writes in one stage run."""

    snapshot_id: str
    tables: tuple[TableFrame, ...]
    quality: DataQualityReport
    inputs: Mapping[str, str]


class ExternalTableSource(Protocol):
    """Acquires pinned inputs and turns them into cleaned table frames."""

    @property
    def cleaning_version(self) -> str:
        """Return the version of the cleaning rules (bump to force a reload)."""
        ...

    def inputs(self) -> Mapping[str, str]:
        """Acquire every input and return file_id -> sha256."""
        ...

    def load(self) -> ExternalLoad:
        """Read, clean and return the frames to synchronise."""
        ...


@dataclass(frozen=True, slots=True)
class VectorRow:
    """One row to embed: point id, content hash, text to embed and payload."""

    point_id: int
    content_hash: str
    text: str
    payload: Mapping[str, Any]


class VectorRowSource(Protocol):
    """Reads the rows of one table that should be in one vector collection."""

    @property
    def load_stage(self) -> str:
        """Return the name of the stage that loads the table (its run id drives the fingerprint)."""
        ...

    def vector_rows(self) -> list[VectorRow]:
        """Return every active row."""
        ...

    def inactive_point_ids(self) -> list[int]:
        """Return point ids of soft-deleted rows."""
        ...
```

`external/usage/base.py`：

```python
"""Contract for vendor usage readers: pinned inputs, backend subsets and display frames."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

import pandas as pd

from risk_radar.external.base import PinnedFile
from risk_radar.ingestion.schema import DataQualityReport


class VendorUsageReader(Protocol):
    """Reads one vendor's usage files into backend frames and static-display frames."""

    @property
    def vendor(self) -> str:
        """Return the vendor key (one of `domain.external.VENDORS`)."""
        ...

    def pins(self) -> tuple[PinnedFile, ...]:
        """Return the pinned files this reader needs."""
        ...

    def activity_frame(self, paths: Mapping[str, Path], quality: DataQualityReport) -> pd.DataFrame:
        """Return global IWA-level rows matching `USAGE_ACTIVITY_METRICS` (without content_hash)."""
        ...

    def occupation_frame(self, paths: Mapping[str, Path], quality: DataQualityReport) -> pd.DataFrame:
        """Return global SOC-level rows matching `USAGE_OCCUPATION_METRICS` (without content_hash)."""
        ...

    def display_frames(self, paths: Mapping[str, Path]) -> Mapping[str, pd.DataFrame]:
        """Return named tidy frames for the static builder."""
        ...
```

`pipeline/external_stages.py`：

```python
"""Generic stages for M8 external sources: load tables (ExternalTableStage) and index vectors."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from risk_radar.core.errors import InputValidationError
from risk_radar.core.hashing import fingerprint
from risk_radar.core.logging import get_logger, kv
from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.external.base import ExternalTableSource, VectorRowSource
from risk_radar.ingestion.schema import frame_to_records
from risk_radar.pipeline.base import PipelineContext
from risk_radar.vector.base import PAYLOAD_CONTENT_HASH, Embedder, VectorPoint, VectorStore

_logger = get_logger(__name__)


class ExternalTableStage:
    """Synchronises the tables of one external source (fingerprint = inputs + cleaning version)."""

    always_run = False

    def __init__(
        self,
        name: str,
        source: ExternalTableSource,
        synchronizer: BulkSynchronizer,
        *,
        on_data_changed: Callable[[], None],
    ) -> None:
        """Wire the stage name, the source, the bulk synchroniser and the change notification."""
        self.name = name
        self._source = source
        self._sync = synchronizer
        self._on_data_changed = on_data_changed

    def fingerprint(self, ctx: PipelineContext) -> str:
        """Return the hash of the input file hashes and the cleaning version."""
        return fingerprint(
            {"inputs": dict(self._source.inputs()), "cleaning_version": self._source.cleaning_version}
        )

    def run(self, ctx: PipelineContext) -> dict[str, Any]:
        """Validate every frame first, then sync each table; notify when anything was written."""
        load = self._source.load()
        for table in load.tables:
            table.spec.validate(table.frame)
        tables: dict[str, Any] = {}
        writes = 0
        for table in load.tables:
            records = frame_to_records(table.frame, table.spec)
            stats = self._sync.sync(table.model, records, snapshot_id=load.snapshot_id)
            writes += stats.writes
            tables[table.spec.name] = {"rows": len(records), **stats.to_dict()}
        if writes:
            ctx.defer(self._on_data_changed)
        _logger.info("external tables synced", extra=kv(stage=self.name, writes=writes))
        return {
            "inputs": dict(load.inputs),
            "tables": tables,
            "writes": writes,
            "quality": load.quality.to_dict(),
        }


class IndexCollectionStage:
    """Embeds changed active rows of one table into its collection and hides inactive ones."""

    always_run = False

    def __init__(
        self,
        name: str,
        db: Database,
        rows: VectorRowSource,
        embedder: Embedder,
        store: VectorStore,
        *,
        embed_batch_size: int = 64,
    ) -> None:
        """Wire the stage name, database, row source, embedder and vector store."""
        if embed_batch_size < 1:
            raise InputValidationError(
                "embed_batch_size must be >= 1", details={"embed_batch_size": embed_batch_size}
            )
        self.name = name
        self._db = db
        self._rows = rows
        self._embedder = embedder
        self._store = store
        self._batch = embed_batch_size

    def fingerprint(self, ctx: PipelineContext) -> str:
        """Return the hash of the latest load run, collection, embedding model and dimension."""
        with UnitOfWork(self._db) as uow:
            run = uow.runs.latest_success(self._rows.load_stage)
            load_run = None if run is None else run.run_id
        return fingerprint(
            {
                "load_run": load_run,
                "collection": self._store.collection_name,
                "model": self._embedder.model_name,
                "dimension": self._embedder.dimension,
            }
        )

    def run(self, ctx: PipelineContext) -> dict[str, Any]:
        """Embed rows whose stored hash differs, upsert them and hide inactive points."""
        self._store.ensure_collection()
        rows = self._rows.vector_rows()
        inactive = self._rows.inactive_point_ids()
        stored = self._store.content_hashes([r.point_id for r in rows])
        todo = [r for r in rows if stored.get(r.point_id) != r.content_hash]
        upserted = 0
        for start in range(0, len(todo), self._batch):
            batch = todo[start : start + self._batch]
            vectors = self._embedder.embed_documents([r.text for r in batch])
            upserted += self._store.upsert(
                [
                    VectorPoint(
                        point_id=r.point_id,
                        vector=vector,
                        payload={**r.payload, PAYLOAD_CONTENT_HASH: r.content_hash},
                    )
                    for r, vector in zip(batch, vectors, strict=True)
                ]
            )
            _logger.debug("vector batch indexed", extra=kv(stage=self.name, size=len(batch)))
        present = self._store.content_hashes(inactive)
        deleted = self._store.mark_deleted([i for i in inactive if i in present])
        return {
            "active": len(rows),
            "unchanged": len(rows) - len(todo),
            "embedded": len(todo),
            "upserted": upserted,
            "soft_deleted": deleted,
        }
```

`pipeline/mitigation_stages.py`：删除原来 `IndexMitigationsStage` 的实现（`__init__`、`fingerprint`、`run`），改成：

```python
class MitigationVectorRows:
    """Vector rows of active mitigations (text = name + definition)."""

    load_stage = LOAD_MITIGATIONS_STAGE

    def __init__(self, db: Database) -> None:
        """Bind to the database."""
        self._db = db

    def vector_rows(self) -> list[VectorRow]:
        """Return one row per active mitigation."""
        with UnitOfWork(self._db) as uow:
            rows = uow.mitigations.vector_rows()
        return [
            VectorRow(
                point_id=int(row["point_id"]),
                content_hash=row["content_hash"],
                text=f"{row['name']}. {row['definition']}",
                payload=_payload(row),
            )
            for row in rows
        ]

    def inactive_point_ids(self) -> list[int]:
        """Return point ids of soft-deleted mitigations."""
        with UnitOfWork(self._db) as uow:
            return uow.mitigations.inactive_point_ids()


class IndexMitigationsStage(IndexCollectionStage):
    """Embeds changed active mitigations into the vector store and hides deleted ones."""

    def __init__(
        self, db: Database, embedder: Embedder, store: VectorStore, *, embed_batch_size: int = 64
    ) -> None:
        """Wire the database, the embedder and the mitigation vector store."""
        super().__init__(
            INDEX_MITIGATIONS_STAGE,
            db,
            MitigationVectorRows(db),
            embedder,
            store,
            embed_batch_size=embed_batch_size,
        )
```

`_payload` 去掉 `PAYLOAD_CONTENT_HASH` 那一项（通用阶段会加上）；删除不再使用的 import。`pipeline/__init__.py` 导出 `ExternalTableStage`、`IndexCollectionStage`。

- [ ] **步骤 4：运行，确认通过**

运行：`.venv/Scripts/python.exe -m pytest tests/unit/pipeline -v`
预期：全部通过，包括 `test_mitigation_stages.py`。

### 任务 7：人工整理数据的模型和加载器；初始 YAML 文件

**文件**：
- 新建：`src/risk_radar/knowledge/curated.py`
- 新建：`src/risk_radar/knowledge/disclosures/{openai,anthropic,google,microsoft,meta}.yaml`、`src/risk_radar/knowledge/safety_cards.yaml`、`src/risk_radar/knowledge/fli_index.yaml`、`src/risk_radar/knowledge/org_map.yaml`、`src/risk_radar/knowledge/geo_aliases.yaml`
- 修改：`pyproject.toml` 的 package data（确认 `knowledge/**/*.yaml` 会被打包，照现有 `checklists.yaml` 的写法）
- 修改：`src/risk_radar/ingestion/aliases.yaml`（加 `deepseek-ai: deepseek`：AIID 快照里同一家公司有 `deepseek`(6) 和 `deepseek-ai`(3) 两个 slug，FLI、Epoch 的 DeepSeek 只能对到一个）；`tests/unit/ingestion/test_builder_readers.py` 的 `test_packaged_aliases_load` 追加 `assert AliasResolver.from_yaml().resolve("deepseek-ai") == "deepseek"`
- 测试：`tests/unit/knowledge/test_curated.py`

**接口**：

```python
class DisclosureEntry(BaseModel)       # 一条厂商披露（字段见下）
class DisclosureFile(BaseModel)        # version: int, vendor: str, entries: tuple[DisclosureEntry, ...]
class SafetyCardEntry(BaseModel)       # vendor, model, card_type, published_date, url, framework, levels, notes
class SafetyCardFile(BaseModel)
class FliGrade(BaseModel)              # company, organization_key, overall_grade, overall_score, domains: Mapping[str, str]
class FliEdition(BaseModel)            # edition, published, url, grades
class FliIndexFile(BaseModel)
class OrgMapFile(BaseModel)            # mappings: Mapping[str, str]（外部名称 → AIID slug）；families: tuple[tuple[str, ...], ...]（关联公司组）
class GeoAliasFile(BaseModel)          # aliases: Mapping[str, str]（名称或 alpha-3 → alpha-2），ignore: tuple[str, ...]
class OrgMap:   resolve(name: str) -> str | None ; family(slug: str) -> tuple[str, ...]   # 不区分大小写、去掉首尾空格；family 返回 slug 本身在前、同组其他 slug 在后，不在任何组时返回 (slug,)
class GeoAliases: resolve(name: str) -> str | None ; ignored(name: str) -> bool ; require(name: str) -> str（不在表也不在忽略清单 → DataQualityError）
@dataclass(frozen=True) class CuratedData:
    disclosures: Mapping[str, DisclosureFile]; safety_cards: SafetyCardFile; fli: FliIndexFile; org_map: OrgMap; geo: GeoAliases
    hashes: Mapping[str, str]    # 相对文件名 -> sha256，用作导入阶段的输入指纹
class CuratedLoader(root: Path | None = None):  load() -> CuratedData   # 只读一次，加锁
```

`DisclosureEntry` 的校验规则（设计文档 §7）：
- `disclosure_id` 匹配 `^(openai|anthropic|google|microsoft|meta)-\d{4}-[a-z0-9-]+$`，前缀必须等于所在文件的 `vendor`，年份等于 `published_date` 的年份；
- `kind ∈ DISCLOSURE_KINDS`；`ai_role ∈ AI_ROLES`；`self_incident` 的 `ai_role` 必须是 `agent`，`threat_case` 不能是 `agent`；`mit_subdomain` 经 `normalize_risk_subdomain` 后必须在 `MIT_RISK_SUBDOMAINS` 里，并存成规范标签；
- `kind == "self_incident"` 时 `setting` 必填，并且必须在 `DISCLOSURE_SETTINGS` 里；其他类型的 `setting` 必须为空；
- 日期顺序：`incident_date ≤ discovered_date ≤ published_date`（有值的才比较）；
- `report_url`、`case_url` 必须是 https；`vendor == "openai"` 时 `case_url` 必填；
- `summary` 不超过 400 个字符，最多两句（只把"后面跟空白和大写字母、或在结尾"的 `.?!` 算作句末，`GPT-4.1`、`U.S. officials`、小数不占名额）；`page_ref` 非空；
- 同一个文件以及所有文件之间，`disclosure_id` 都不能重复。

- [ ] **步骤 1：写失败的测试**

```python
"""Curated YAML: validation rules for disclosures, safety cards, FLI, org map and geo aliases."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from risk_radar.core.errors import ConfigurationError, DataQualityError
from risk_radar.knowledge.curated import CuratedLoader, OrgMapFile

GOOD_ENTRY = {
    "disclosure_id": "openai-2026-fish-food",
    "kind": "threat_case",
    "title": "Operation \"Fish Food\"",
    "summary": "A content farm used ChatGPT to draft articles. OpenAI banned the accounts.",
    "category_vendor": "Covert IO",
    "mit_subdomain": "4.1 Disinformation, surveillance, and influence at scale",
    "ai_role": "misused",
    "published_date": "2026-02-01",
    "report_title": "Disrupting malicious uses of AI: February 2026",
    "report_url": "https://openai.com/index/disrupting-malicious-ai-uses/",
    "case_url": "https://openai.com/index/disrupting-malicious-uses-of-ai-fish-food/",
    "page_ref": "case page",
}


def _write_tree(root: Path, openai_entries: list[dict]) -> Path:
    """Write a minimal curated tree with the given OpenAI entries."""
    (root / "disclosures").mkdir(parents=True)
    for vendor in ("openai", "anthropic", "google", "microsoft", "meta"):
        entries = openai_entries if vendor == "openai" else []
        (root / "disclosures" / f"{vendor}.yaml").write_text(
            yaml.safe_dump({"version": 1, "vendor": vendor, "entries": entries}), encoding="utf-8"
        )
    (root / "safety_cards.yaml").write_text("version: 1\ncards: []\n", encoding="utf-8")
    (root / "fli_index.yaml").write_text("version: 1\neditions: []\n", encoding="utf-8")
    (root / "org_map.yaml").write_text("version: 1\nmappings:\n  OpenAI: openai\n", encoding="utf-8")
    (root / "geo_aliases.yaml").write_text(
        "version: 1\naliases:\n  United Arab Emirates: AE\n  ARE: AE\nignore: [World]\n", encoding="utf-8"
    )
    return root


def test_packaged_files_are_valid() -> None:
    """The YAML files shipped in the package load without errors."""
    data = CuratedLoader().load()
    assert set(data.disclosures) == {"openai", "anthropic", "google", "microsoft", "meta"}
    assert data.org_map.resolve(" openai ") == "openai"
    assert data.org_map.family("google") == ("google", "google-deepmind")
    assert data.org_map.family("Google-DeepMind") == ("google-deepmind", "google")
    assert data.org_map.family("openai") == ("openai",)
    assert all(len(h) == 64 for h in data.hashes.values())


def test_good_entry_is_normalised(tmp_path: Path) -> None:
    """A valid entry loads and its subdomain becomes the canonical label."""
    data = CuratedLoader(_write_tree(tmp_path, [GOOD_ENTRY])).load()
    entry = data.disclosures["openai"].entries[0]
    assert entry.mit_subdomain == "4.1. Disinformation, surveillance, and influence at scale"


def test_summary_abbreviations_do_not_end_sentences(tmp_path: Path) -> None:
    """Version numbers, decimals and lower-case continuations after 'U.S.' are not sentence ends."""
    summary = "U.S. officials saw GPT-4.1 write 2.5x more spam. OpenAI banned the accounts."
    data = CuratedLoader(_write_tree(tmp_path, [{**GOOD_ENTRY, "summary": summary}])).load()
    assert data.disclosures["openai"].entries[0].summary == summary


@pytest.mark.parametrize(
    "families",
    [[["google"]], [["google", "google-deepmind"], ["google-deepmind", "deepmind-x"]]],
)
def test_bad_org_families_are_rejected(families: list[list[str]]) -> None:
    """A family needs two members and a slug may belong to one family only."""
    with pytest.raises(ValueError):
        OrgMapFile(version=1, families=families)


@pytest.mark.parametrize(
    "change",
    [
        {"disclosure_id": "meta-2026-fish-food"},
        {"disclosure_id": "openai-2025-fish-food"},
        {"mit_subdomain": "9.9 Nothing"},
        {"kind": "self_incident"},
        {"setting": "training"},
        {"case_url": None},
        {"report_url": "http://openai.com/x"},
        {"summary": "One. Two. Three."},
        {"incident_date": "2026-03-01"},
        {"page_ref": ""},
        {"ai_role": "agent"},
        {"summary": "Version 4.1 of the model wrote spam. It was banned. Then it came back."},
        {"summary": "It said \"Stop.\" Then it left. Nobody knew why."},
    ],
)
def test_invalid_entries_are_rejected(tmp_path: Path, change: dict) -> None:
    """Each broken rule makes the whole load fail with ConfigurationError."""
    entry = {**GOOD_ENTRY, **change}
    with pytest.raises(ConfigurationError):
        CuratedLoader(_write_tree(tmp_path, [entry])).load()


def test_duplicate_ids_are_rejected(tmp_path: Path) -> None:
    """The same disclosure id twice fails the load."""
    with pytest.raises(ConfigurationError):
        CuratedLoader(_write_tree(tmp_path, [GOOD_ENTRY, GOOD_ENTRY])).load()


def test_geo_aliases_fail_loudly(tmp_path: Path) -> None:
    """Known names resolve, ignored names are skipped and unknown names raise."""
    geo = CuratedLoader(_write_tree(tmp_path, [])).load().geo
    assert geo.require("ARE") == "AE" and geo.require("united arab emirates") == "AE"
    assert geo.ignored("World")
    with pytest.raises(DataQualityError):
        geo.require("Atlantis")
```

- [ ] **步骤 2：运行，确认失败**

运行：`.venv/Scripts/python.exe -m pytest tests/unit/knowledge/test_curated.py -v`
预期：ImportError。

- [ ] **步骤 3：实现 `knowledge/curated.py`**

```python
"""Curated, versioned M8 data shipped with the package: vendor disclosures, safety cards, FLI
grades, organization and country name maps. Loaded and validated once, thread-safe."""

from __future__ import annotations

import hashlib
import re
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from risk_radar.core.errors import ConfigurationError, DataQualityError
from risk_radar.core.logging import get_logger, kv
from risk_radar.domain.external import AI_ROLES, DISCLOSURE_KINDS, DISCLOSURE_SETTINGS, VENDORS
from risk_radar.domain.risk import normalize_risk_subdomain

_logger = get_logger(__name__)

DEFAULT_ROOT = Path(__file__).parent
_ID = r"^(openai|anthropic|google|microsoft|meta)-\d{4}-[a-z0-9-]+$"
_HTTPS = r"^https://\S+$"


class _Frozen(BaseModel):
    """Base model: immutable, unknown keys rejected."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class DisclosureEntry(_Frozen):
    """One curated vendor disclosure."""

    disclosure_id: str = Field(pattern=_ID)
    kind: str
    title: str = Field(min_length=1, max_length=512)
    summary: str = Field(min_length=1, max_length=400)
    category_vendor: str | None = Field(default=None, max_length=128)
    mit_subdomain: str
    ai_role: str
    setting: str | None = None
    actor_origin: str | None = Field(default=None, max_length=128)
    incident_date: date | None = None
    discovered_date: date | None = None
    published_date: date
    report_title: str = Field(min_length=1, max_length=512)
    report_url: str = Field(pattern=_HTTPS, max_length=1024)
    case_url: str | None = Field(default=None, pattern=_HTTPS, max_length=1024)
    page_ref: str = Field(min_length=1, max_length=128)
    models: tuple[str, ...] = ()

    @field_validator("mit_subdomain")
    @classmethod
    def _subdomain(cls, value: str) -> str:
        """Store the canonical MIT subdomain label."""
        label = normalize_risk_subdomain(value)
        if label is None:
            raise ValueError(f"unknown MIT subdomain: {value!r}")
        return label

    @field_validator("summary")
    @classmethod
    def _two_sentences(cls, value: str) -> str:
        """Allow at most two sentences: '.?!' followed by whitespace and a capital, or the end."""
        if len(re.findall(r"[.?!][\"')\]]?(?=\s+[A-Z\"'(]|\s*$)", value)) > 2:
            raise ValueError("summary must be at most two sentences")
        return value

    @model_validator(mode="after")
    def _rules(self) -> DisclosureEntry:
        """Check enums, setting/kind pairing, date order and the id year."""
        if self.kind not in DISCLOSURE_KINDS:
            raise ValueError(f"kind must be one of {DISCLOSURE_KINDS}")
        if self.ai_role not in AI_ROLES:
            raise ValueError(f"ai_role must be one of {AI_ROLES}")
        if self.kind == "self_incident" and self.ai_role != "agent":
            raise ValueError("self_incident entries have ai_role 'agent'")
        if self.kind == "threat_case" and self.ai_role == "agent":
            raise ValueError("threat_case entries have ai_role misused, target or both")
        if self.kind == "self_incident":
            if self.setting not in DISCLOSURE_SETTINGS:
                raise ValueError(f"self_incident needs setting in {DISCLOSURE_SETTINGS}")
        elif self.setting is not None:
            raise ValueError("only self_incident entries have a setting")
        dates = [d for d in (self.incident_date, self.discovered_date, self.published_date) if d]
        if dates != sorted(dates):
            raise ValueError("dates must satisfy incident <= discovered <= published")
        if int(self.disclosure_id.split("-")[1]) != self.published_date.year:
            raise ValueError("disclosure_id year must equal the published year")
        return self


class DisclosureFile(_Frozen):
    """All curated disclosures of one vendor."""

    version: int = Field(ge=1)
    vendor: str
    entries: tuple[DisclosureEntry, ...] = ()

    @model_validator(mode="after")
    def _vendor(self) -> DisclosureFile:
        """Check the vendor key, id prefixes, OpenAI case URLs and unique ids."""
        if self.vendor not in VENDORS:
            raise ValueError(f"vendor must be one of {VENDORS}")
        ids = [e.disclosure_id for e in self.entries]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate disclosure_id")
        for entry in self.entries:
            if not entry.disclosure_id.startswith(f"{self.vendor}-"):
                raise ValueError(f"{entry.disclosure_id} does not start with {self.vendor}-")
            if self.vendor == "openai" and entry.case_url is None:
                raise ValueError(f"{entry.disclosure_id}: OpenAI entries need case_url")
        return self


class SafetyCardEntry(_Frozen):
    """One model safety document (system card, model card, framework report)."""

    vendor: str
    model: str = Field(min_length=1, max_length=255)
    card_type: str = Field(pattern=r"^(system_card|model_card|framework_report|addendum)$")
    published_date: date
    url: str = Field(pattern=_HTTPS)
    framework: str | None = None
    levels: tuple[str, ...] = ()
    notes: str | None = Field(default=None, max_length=400)

    @field_validator("vendor")
    @classmethod
    def _vendor(cls, value: str) -> str:
        """Allow only the five vendors."""
        if value not in VENDORS:
            raise ValueError(f"vendor must be one of {VENDORS}")
        return value


class SafetyCardFile(_Frozen):
    """The safety documentation catalog."""

    version: int = Field(ge=1)
    cards: tuple[SafetyCardEntry, ...] = ()


class FliGrade(_Frozen):
    """One company's grades in one FLI AI Safety Index edition."""

    company: str
    organization_key: str
    overall_grade: str = Field(pattern=r"^[A-F][+-]?$")
    overall_score: float = Field(ge=0.0, le=4.3)
    domains: Mapping[str, str] = Field(default_factory=dict)


class FliEdition(_Frozen):
    """One FLI AI Safety Index edition."""

    edition: str
    published: date
    url: str = Field(pattern=_HTTPS)
    grades: tuple[FliGrade, ...] = Field(min_length=1)


class FliIndexFile(_Frozen):
    """All curated FLI editions."""

    version: int = Field(ge=1)
    editions: tuple[FliEdition, ...] = ()


class OrgMapFile(_Frozen):
    """External organization names -> canonical AIID slugs, plus families of related slugs."""

    version: int = Field(ge=1)
    mappings: Mapping[str, str] = Field(default_factory=dict)
    #: Related organizations whose external ratings and models are shown on each other's pages.
    families: tuple[tuple[str, ...], ...] = ()

    @field_validator("families")
    @classmethod
    def _disjoint(cls, value: tuple[tuple[str, ...], ...]) -> tuple[tuple[str, ...], ...]:
        """Require at least two members per family and each slug in one family only."""
        seen: set[str] = set()
        for family in value:
            if len(set(family)) < 2:
                raise ValueError(f"an organization family needs two slugs: {family}")
            overlap = seen & set(family)
            if overlap:
                raise ValueError(f"slugs in more than one family: {sorted(overlap)}")
            seen |= set(family)
        return value


class GeoAliasFile(_Frozen):
    """Country names and ISO alpha-3 codes -> ISO alpha-2, plus aggregate rows to ignore."""

    version: int = Field(ge=1)
    aliases: Mapping[str, str] = Field(default_factory=dict)
    ignore: tuple[str, ...] = ()

    @field_validator("aliases")
    @classmethod
    def _alpha2(cls, value: Mapping[str, str]) -> Mapping[str, str]:
        """Require upper-case two-letter targets."""
        bad = [k for k, v in value.items() if len(v) != 2 or not v.isupper()]
        if bad:
            raise ValueError(f"aliases must map to ISO alpha-2 codes: {bad[:5]}")
        return value


def _key(name: str) -> str:
    """Return the case-insensitive lookup key of a name."""
    return " ".join(name.split()).casefold()


class OrgMap:
    """Resolves external organization names to AIID slugs."""

    def __init__(self, file: OrgMapFile) -> None:
        """Index the mappings case-insensitively and each slug's family."""
        self._map = {_key(k): v for k, v in file.mappings.items()}
        self._family = {_key(slug): family for family in file.families for slug in family}

    def resolve(self, name: str) -> str | None:
        """Return the AIID slug of an external name, or None when not mapped."""
        return self._map.get(_key(name))

    def family(self, slug: str) -> tuple[str, ...]:
        """Return the slug followed by the other slugs of its family; (slug,) when it has none."""
        own = slug.strip().lower()
        members = self._family.get(_key(slug), (own,))
        return (own, *(m for m in members if m != own))


class GeoAliases:
    """Resolves country names / alpha-3 codes to alpha-2 and fails loudly on unknown names."""

    def __init__(self, file: GeoAliasFile) -> None:
        """Index the aliases and the ignore list case-insensitively."""
        self._map = {_key(k): v for k, v in file.aliases.items()}
        self._ignore = {_key(x) for x in file.ignore}

    def resolve(self, name: str) -> str | None:
        """Return the alpha-2 code (alpha-2 input is returned as is), else None."""
        text = name.strip()
        if len(text) == 2 and text.isupper():
            return text
        return self._map.get(_key(text))

    def ignored(self, name: str) -> bool:
        """Return True for aggregate rows that are deliberately skipped."""
        return _key(name) in self._ignore

    def require(self, name: str) -> str:
        """Return the alpha-2 code or raise DataQualityError (callers skip `ignored` names first)."""
        code = self.resolve(name)
        if code is None:
            raise DataQualityError("unmapped country name", details={"name": name})
        return code


@dataclass(frozen=True)
class CuratedData:
    """All curated M8 data plus the content hash of every file."""

    disclosures: Mapping[str, DisclosureFile]
    safety_cards: SafetyCardFile
    fli: FliIndexFile
    org_map: OrgMap
    geo: GeoAliases
    hashes: Mapping[str, str]


class CuratedLoader:
    """Reads and validates the curated files once (thread-safe)."""

    def __init__(self, root: Path | None = None) -> None:
        """Bind to a directory; defaults to the packaged knowledge directory."""
        self._root = Path(root) if root is not None else DEFAULT_ROOT
        self._lock = threading.Lock()
        self._data: CuratedData | None = None

    def load(self) -> CuratedData:
        """Return the validated data, reading the files on first use."""
        data = self._data
        if data is not None:
            return data
        with self._lock:
            if self._data is None:
                self._data = self._read()
            return self._data

    def _read(self) -> CuratedData:
        """Parse and validate every curated file."""
        hashes: dict[str, str] = {}
        disclosures = {
            vendor: self._parse(f"disclosures/{vendor}.yaml", DisclosureFile, hashes)
            for vendor in VENDORS
        }
        ids = [e.disclosure_id for f in disclosures.values() for e in f.entries]
        if len(ids) != len(set(ids)):
            raise ConfigurationError("duplicate disclosure_id across vendor files")
        data = CuratedData(
            disclosures=disclosures,
            safety_cards=self._parse("safety_cards.yaml", SafetyCardFile, hashes),
            fli=self._parse("fli_index.yaml", FliIndexFile, hashes),
            org_map=OrgMap(self._parse("org_map.yaml", OrgMapFile, hashes)),
            geo=GeoAliases(self._parse("geo_aliases.yaml", GeoAliasFile, hashes)),
            hashes=hashes,
        )
        _logger.info("curated data loaded", extra=kv(root=str(self._root), disclosures=len(ids)))
        return data

    def _parse[M: BaseModel](self, relative: str, model: type[M], hashes: dict[str, str]) -> M:
        """Read one YAML file, record its hash and validate it."""
        path = self._root / relative
        try:
            raw_bytes = path.read_bytes()
            raw: Any = yaml.safe_load(raw_bytes.decode("utf-8"))
        except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
            raise ConfigurationError("curated file unreadable", details={"path": str(path)}) from exc
        hashes[relative] = hashlib.sha256(raw_bytes).hexdigest()
        try:
            return model.model_validate(raw)
        except ValidationError as exc:
            raise ConfigurationError(
                "curated file invalid",
                details={
                    "path": str(path),
                    "errors": exc.errors(include_url=False, include_context=False),
                },
            ) from exc
```

初始 YAML 文件：
- 5 个 `disclosures/<vendor>.yaml`：`version: 1`、`vendor: <vendor>`、`entries: []`
- `safety_cards.yaml`：`version: 1`、`cards: []`
- `fli_index.yaml`：`version: 1`、`editions: []`
- `geo_aliases.yaml`：`version: 1`、`aliases: {}`、`ignore: []`
- `org_map.yaml`（只收确定的对应；`Google DeepMind` 对应 `google-deepmind`，不并到 `google`）：

```yaml
version: 1
# External organization names (FMTI, FLI, Epoch, vendor keys) -> canonical AIID organization slugs.
# Lookups are case-insensitive. Only certain matches; names without an AIID organization stay unmapped.
mappings:
  OpenAI: openai
  Anthropic: anthropic
  Google: google
  Google DeepMind: google-deepmind
  DeepMind: google-deepmind
  Microsoft: microsoft
  Meta: meta
  Meta AI: meta
  Facebook: meta
  xAI: xai
  DeepSeek: deepseek
  Mistral: mistral
  Mistral AI: mistral
  Alibaba: alibaba
  Alibaba Cloud: alibaba
  Amazon: amazon
  IBM: ibm
  Stability AI: stability-ai
  Stability: stability-ai
  Midjourney: midjourney
  Inflection: inflection
  Inflection AI: inflection
  Microsoft Research: microsoft-research
  Zhipu AI: zhipu-ai
  Z.ai: zhipu-ai
  Google Brain: google
  Google Research: google
  Google AI: google
  Google Cloud: google
  Facebook AI Research: meta
  Facebook AI: meta
  Cohere: cohere
  Hugging Face: hugging-face
  Apple: apple
# Related organizations (separate AIID entities): each company page also shows the external
# ratings and Epoch models filed under the other members, labelled with the rated entity's name.
families:
  - [google, google-deepmind]
```

- [ ] **步骤 4：运行，确认通过**

运行：`.venv/Scripts/python.exe -m pytest tests/unit/knowledge -v`
预期：全部通过。

### 任务 8：引用登记表和 `SourceCatalog`

**文件**：
- 新建：`src/risk_radar/knowledge/sources.yaml`、`src/risk_radar/knowledge/sources.py`
- 测试：`tests/unit/knowledge/test_sources.py`

**接口**：
- `SourceEntry`（pydantic，字段：`id`、`category`、`name`、`provider`、`version`、`retrieved`、`license`、`license_url`、`url`、`citation`、`bibtex`、`attribution`、`used_for`）。
- `SourceCatalog(path=None)`：`all() -> tuple[SourceEntry, ...]`；`get(id) -> SourceEntry`（不存在 → `NotFoundError`）；`attribution(ids) -> tuple[str, ...]`（按给定顺序、去重；不存在 → `ConfigurationError`）；`registry_sha256 -> str`（YAML 文件字节的 sha256）。
- `category` 取值：`incidents`、`taxonomy`、`mitigations`、`incident_extras`、`benchmarks`、`security`、`legal`、`usage`、`disclosures`、`reference`、`methods`。

- [ ] **步骤 1：写失败的测试**

```python
"""Source registry: packaged file validity, coverage of pinned files, attribution lookup."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from risk_radar.core.config import ExternalSourcesSettings
from risk_radar.core.errors import ConfigurationError, NotFoundError
from risk_radar.external.base import pinned_files
from risk_radar.knowledge.sources import DEFAULT_SOURCES_PATH, SourceCatalog


def test_registry_covers_every_pinned_source() -> None:
    """Every pinned file's source id and the core sources are registered."""
    catalog = SourceCatalog()
    ids = {s.id for s in catalog.all()}
    pinned = {p.source_id for p in pinned_files(ExternalSourcesSettings(_env_file=None)).values()}
    assert pinned <= ids
    assert {"aiid", "mit_risk_repository", "mit_mitigations", "gmf", "cset_harm"} <= ids
    assert {f"disclosures_{v}" for v in ("openai", "anthropic", "google", "microsoft", "meta")} <= ids


def test_attribution_keeps_order_and_collapses_duplicates() -> None:
    """Attribution lines follow the requested order without duplicates."""
    catalog = SourceCatalog()
    lines = catalog.attribution(["onet", "aiid", "onet"])
    assert lines == (catalog.get("onet").attribution, catalog.get("aiid").attribution)


def test_unknown_ids() -> None:
    """Unknown ids raise NotFoundError on get and ConfigurationError on attribution."""
    catalog = SourceCatalog()
    with pytest.raises(NotFoundError):
        catalog.get("nope")
    with pytest.raises(ConfigurationError):
        catalog.attribution(["nope"])


def test_registry_hash_is_file_hash() -> None:
    """The registry hash is the sha256 of the YAML bytes."""
    expected = hashlib.sha256(DEFAULT_SOURCES_PATH.read_bytes()).hexdigest()
    assert SourceCatalog().registry_sha256 == expected


def test_duplicate_ids_rejected(tmp_path: Path) -> None:
    """A registry with a repeated id is invalid."""
    one = DEFAULT_SOURCES_PATH.read_text(encoding="utf-8")
    path = tmp_path / "sources.yaml"
    first = one.split("\n  - id: ", 2)
    path.write_text(one + "\n  - id: " + first[1], encoding="utf-8")
    with pytest.raises(ConfigurationError):
        SourceCatalog(path).all()
```

- [ ] **步骤 2：运行，确认失败**

运行：`.venv/Scripts/python.exe -m pytest tests/unit/knowledge/test_sources.py -v`
预期：ImportError。

- [ ] **步骤 3：实现 `knowledge/sources.py`**

```python
"""Registry of every data source, taxonomy and method the product cites (`sources.yaml`)."""

from __future__ import annotations

import hashlib
import threading
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from risk_radar.core.errors import ConfigurationError, NotFoundError
from risk_radar.core.logging import get_logger, kv

_logger = get_logger(__name__)

DEFAULT_SOURCES_PATH = Path(__file__).with_name("sources.yaml")

Category = Literal[
    "incidents", "taxonomy", "mitigations", "incident_extras", "benchmarks", "security",
    "legal", "usage", "disclosures", "reference", "methods",
]


class SourceEntry(BaseModel):
    """One cited source: what it is, its licence, how to cite it and what the product uses it for."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9_]+$")
    category: Category
    name: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    version: str = Field(min_length=1)
    retrieved: date
    license: str = Field(min_length=1)
    license_url: str | None = Field(default=None, pattern=r"^https://")
    url: str = Field(pattern=r"^https://")
    citation: str = Field(min_length=1)
    bibtex: str | None = None
    attribution: str = Field(min_length=1)
    used_for: tuple[str, ...] = Field(min_length=1)


class SourceRegistry(BaseModel):
    """The whole registry document."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: int = Field(ge=1)
    sources: tuple[SourceEntry, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique(self) -> SourceRegistry:
        """Reject duplicate ids."""
        ids = [s.id for s in self.sources]
        dups = sorted({i for i in ids if ids.count(i) > 1})
        if dups:
            raise ValueError(f"duplicate source ids: {dups}")
        return self


class SourceCatalog:
    """Loads the registry once (thread-safe) and serves entries and attribution lines."""

    def __init__(self, path: Path | None = None) -> None:
        """Bind to a registry file; defaults to the packaged `sources.yaml`."""
        self._path = Path(path) if path is not None else DEFAULT_SOURCES_PATH
        self._lock = threading.Lock()
        self._loaded: tuple[dict[str, SourceEntry], str] | None = None

    def _load(self) -> tuple[dict[str, SourceEntry], str]:
        """Return entries by id and the file hash, reading the file on first use."""
        loaded = self._loaded
        if loaded is not None:
            return loaded
        with self._lock:
            if self._loaded is None:
                self._loaded = self._read()
            return self._loaded

    def _read(self) -> tuple[dict[str, SourceEntry], str]:
        """Parse and validate the registry."""
        try:
            raw_bytes = self._path.read_bytes()
            raw: Any = yaml.safe_load(raw_bytes.decode("utf-8"))
        except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
            raise ConfigurationError("source registry unreadable", details={"path": str(self._path)}) from exc
        try:
            registry = SourceRegistry.model_validate(raw)
        except ValidationError as exc:
            raise ConfigurationError(
                "source registry invalid",
                details={"path": str(self._path), "errors": exc.errors(include_url=False, include_context=False)},
            ) from exc
        _logger.info("source registry loaded", extra=kv(sources=len(registry.sources)))
        return {s.id: s for s in registry.sources}, hashlib.sha256(raw_bytes).hexdigest()

    def all(self) -> tuple[SourceEntry, ...]:
        """Return every entry in file order."""
        return tuple(self._load()[0].values())

    def get(self, source_id: str) -> SourceEntry:
        """Return one entry or raise NotFoundError."""
        entry = self._load()[0].get(source_id)
        if entry is None:
            raise NotFoundError("unknown source", details={"source_id": source_id})
        return entry

    def attribution(self, source_ids: Iterable[str]) -> tuple[str, ...]:
        """Return the attribution lines of `source_ids` in order (an unknown id is a bug)."""
        entries = self._load()[0]
        wanted = list(dict.fromkeys(source_ids))
        unknown = [i for i in wanted if i not in entries]
        if unknown:
            raise ConfigurationError("unknown source ids", details={"source_ids": unknown})
        return tuple(entries[i].attribution for i in wanted)

    @property
    def registry_sha256(self) -> str:
        """Return the sha256 of the registry file bytes."""
        return self._load()[1]
```

`knowledge/sources.yaml`（引用都已在 2026-12-07 核对过；`retrieved` 是取数日期）：

```yaml
version: 1
sources:
  - id: aiid
    category: incidents
    name: AI Incident Database
    provider: Responsible AI Collaborative
    version: snapshot backup-20261123100712
    retrieved: 2026-11-23
    license: CC BY-SA 4.0 (report contents keep their own rights)
    license_url: https://creativecommons.org/licenses/by-sa/4.0/
    url: https://incidentdatabase.ai/
    citation: "McGregor, S. (2021). Preventing Repeated Real World AI Failures by Cataloging Incidents: The AI Incident Database. Proceedings of the AAAI Conference on Artificial Intelligence (IAAI-21)."
    attribution: "Incidents from the AI Incident Database (Responsible AI Collaborative), licensed CC BY-SA 4.0."
    used_for: [incidents and report links, similar-incident search, risk model training, trends]
  - id: mit_risk_repository
    category: taxonomy
    name: MIT AI Risk Repository (domain and causal taxonomies)
    provider: MIT AI Risk Initiative
    version: labels as published in the AIID snapshot
    retrieved: 2026-11-23
    license: CC BY 4.0
    license_url: https://creativecommons.org/licenses/by/4.0/
    url: https://airisk.mit.edu/
    citation: "Slattery, P., Saeri, A. K., Grundy, E. A. C., Graham, J., Noetel, M., Uuk, R., Dao, J., Pour, S., Casper, S., & Thompson, N. (2026). The AI risk repository: A meta-review, database, and taxonomy of risks from artificial intelligence. Patterns, 7(5), 101517. https://doi.org/10.1016/j.patter.2026.101517"
    attribution: "Risk domains and causal labels follow the MIT AI Risk Repository taxonomies (Slattery et al.), licensed CC BY 4.0."
    used_for: ["risk domains and subdomains", "causal labels (entity, intent, timing)"]
  - id: mit_mitigations
    category: mitigations
    name: MIT AI Risk Mitigation Repository
    provider: MIT AI Risk Initiative
    version: "2026-10-08"
    retrieved: 2026-10-08
    license: CC BY 4.0
    license_url: https://creativecommons.org/licenses/by/4.0/
    url: https://airisk.mit.edu/ai-risk-mitigations
    citation: "Saeri, Zhao, Slattery et al. MIT AI Risk Mitigation Repository (snapshot 2026-10-08). https://airisk.mit.edu/ai-risk-mitigations"
    attribution: "Mitigations from the MIT AI Risk Mitigation Repository (Saeri, Zhao, Slattery et al.), https://airisk.mit.edu/ai-risk-mitigations, licensed CC BY 4.0."
    used_for: [recommended mitigations]
  - id: gmf
    category: taxonomy
    name: GMF (Goals, Methods, Failures) taxonomy
    provider: Responsible AI Collaborative
    version: labels as published in the AIID snapshot
    retrieved: 2026-11-23
    license: CC BY-SA 4.0 (AIID classifications)
    license_url: https://creativecommons.org/licenses/by-sa/4.0/
    url: https://incidentdatabase.ai/taxonomy/gmf/
    citation: "Pittaras, N., & McGregor, S. (2022). A taxonomic system for failure cause analysis of open source AI incidents. arXiv:2211.07280."
    attribution: "GMF failure labels from the AI Incident Database (Pittaras & McGregor), licensed CC BY-SA 4.0."
    used_for: [technical failure types on incident pages]
  - id: cset_harm
    category: taxonomy
    name: CSET AI Harm Taxonomy (CSETv1)
    provider: Center for Security and Emerging Technology
    version: labels as published in the AIID snapshot
    retrieved: 2026-11-23
    license: CC BY-SA 4.0 (AIID classifications)
    license_url: https://creativecommons.org/licenses/by-sa/4.0/
    url: https://cset.georgetown.edu/publication/adding-structure-to-ai-harm/
    citation: "Hoffmann, M., & Frase, H. (2023). Adding Structure to AI Harm: An Introduction to CSET's AI Harm Framework. Center for Security and Emerging Technology."
    attribution: "CSETv1 harm labels from the AI Incident Database (CSET AI Harm Taxonomy), licensed CC BY-SA 4.0."
    used_for: [harm levels on incident pages]
  - id: aiid_oecd
    category: incident_extras
    name: AIID to OECD AIM incident cross-references
    provider: Responsible AI Collaborative
    version: "2026-07-30 (commit a4ab271)"
    retrieved: 2026-12-07
    license: CC BY-SA 4.0 (AIID data)
    license_url: https://creativecommons.org/licenses/by-sa/4.0/
    url: https://github.com/responsible-ai-collaborative/aiid
    citation: "Responsible AI Collaborative. AI Incident Database repository, oecd_relationships_2026_07_30.json."
    attribution: "Cross-references from the AI Incident Database repository to the OECD AI Incidents and Hazards Monitor."
    used_for: [links to OECD AIM on incident pages]
  - id: oecd_aim
    category: incident_extras
    name: OECD AI Incidents and Hazards Monitor (AIM)
    provider: OECD.AI
    version: linked pages only
    retrieved: 2026-12-07
    license: OECD terms and conditions (pages are linked, not copied)
    url: https://oecd.ai/en/incidents
    citation: "OECD (2024). Defining AI incidents and related terms. OECD Publishing, Paris."
    attribution: "Links to the OECD AI Incidents and Hazards Monitor (OECD.AI)."
    used_for: [link targets]
  - id: mit_tracker
    category: incident_extras
    name: MIT AI Incident Tracker
    provider: MIT AI Risk Initiative (LLM classification by Arcola AI)
    version: snapshot of the incident list (date in its provenance record)
    retrieved: 2026-12-07
    license: CC BY 4.0
    license_url: https://creativecommons.org/licenses/by/4.0/
    url: https://airisk.mit.edu/ai-incident-tracker
    citation: "MIT AI Risk Initiative. AI Incident Tracker. https://airisk.mit.edu/ai-incident-tracker"
    attribution: "Harm severity from the MIT AI Incident Tracker (MIT AI Risk Initiative; LLM classification by Arcola AI), licensed CC BY 4.0."
    used_for: [severity of similar incidents, incident pages]
  - id: charlotin
    category: legal
    name: AI Hallucination Cases Database
    provider: Damien Charlotin
    version: snapshot (date in its provenance record)
    retrieved: 2026-12-07
    license: CC BY 4.0
    license_url: https://creativecommons.org/licenses/by/4.0/
    url: https://www.damiencharlotin.com/hallucinations/
    citation: "AI Hallucination Cases Database, Damien Charlotin, damiencharlotin.com/hallucinations/."
    attribution: "Court decisions from the AI Hallucination Cases Database (Damien Charlotin), licensed CC BY 4.0."
    used_for: [court-decision trend on the Trends page]
  - id: fmti
    category: benchmarks
    name: Foundation Model Transparency Index
    provider: Stanford Center for Research on Foundation Models
    version: October 2023, May 2024, December 2025
    retrieved: 2026-12-07
    license: CC BY 4.0
    license_url: https://creativecommons.org/licenses/by/4.0/
    url: https://crfm.stanford.edu/fmti/
    citation: "Bommasani, R., et al. (2023). The Foundation Model Transparency Index. arXiv:2310.12941. Stanford CRFM (2025). The 2025 Foundation Model Transparency Index. arXiv:2512.10169."
    attribution: "Transparency scores from the Stanford Foundation Model Transparency Index (CRFM), licensed CC BY 4.0."
    used_for: [company ratings]
  - id: fli_index
    category: benchmarks
    name: AI Safety Index
    provider: Future of Life Institute
    version: editions listed in fli_index.yaml
    retrieved: 2026-12-07
    license: No licence stated; grades are cited as facts with a link
    url: https://futureoflife.org/ai-safety-index-summer-2026/
    citation: "Future of Life Institute (2026). AI Safety Index, Summer 2026 Edition."
    attribution: "Safety grades from the Future of Life Institute AI Safety Index (cited, not reproduced)."
    used_for: [company ratings]
  - id: epoch
    category: benchmarks
    name: Data on AI models (notable models)
    provider: Epoch AI
    version: snapshot (date in its provenance record)
    retrieved: 2026-12-07
    license: CC BY 4.0
    license_url: https://creativecommons.org/licenses/by/4.0/
    url: https://epoch.ai/data/ai-models
    citation: "Epoch AI, 'Data on AI models'. Published online at epoch.ai. Retrieved from 'https://epoch.ai/data/ai-models' [online resource]."
    attribution: "Model statistics from Epoch AI, 'Data on AI models', licensed CC BY 4.0."
    used_for: [company model statistics]
  - id: mitre_atlas
    category: security
    name: MITRE ATLAS (Adversarial Threat Landscape for AI Systems)
    provider: The MITRE Corporation
    version: "2026.09"
    retrieved: 2026-12-07
    license: Apache License 2.0
    license_url: https://www.apache.org/licenses/LICENSE-2.0
    url: https://atlas.mitre.org/
    citation: "MITRE ATLAS, release 2026.09. https://atlas.mitre.org/"
    attribution: "Techniques and mitigations from MITRE ATLAS 2026.09, copyright 2021-2026 The MITRE Corporation, licensed Apache 2.0."
    used_for: [attack techniques for security risks, chat]
  - id: onet
    category: usage
    name: O*NET 30.2 Database
    provider: U.S. Department of Labor, Employment and Training Administration (USDOL/ETA)
    version: "30.2"
    retrieved: 2026-12-07
    license: CC BY 4.0
    license_url: https://creativecommons.org/licenses/by/4.0/
    url: https://www.onetcenter.org/database.html
    citation: "National Center for O*NET Development. O*NET 30.2 Database. U.S. Department of Labor, Employment and Training Administration."
    attribution: "This page includes information from the O*NET 30.2 Database by the U.S. Department of Labor, Employment and Training Administration (USDOL/ETA). Used under the CC BY 4.0 license. O*NET® is a trademark of USDOL/ETA."
    used_for: [work activity taxonomy that aligns vendor usage data]
  - id: anthropic_aei
    category: usage
    name: Anthropic Economic Index
    provider: Anthropic
    version: releases 2026-01-15 (v4), 2026-03-24 (v5), 2026-06-26 (v6)
    retrieved: 2026-12-07
    license: CC BY (per the release data documentation)
    url: https://huggingface.co/datasets/Anthropic/EconomicIndex
    citation: "Massenkoff, M., Lyubich, E., Sacher, S., Hitzig, Z., Zhang, S., Heller, R., & McCrory, P. (2026). Anthropic Economic Index report: Cadences. Handa, K., Tamkin, A., McCain, M., Huang, S., Durmus, E., et al. (2025). Which Economic Tasks are Performed with AI? Evidence from Millions of Claude Conversations. arXiv:2503.04761."
    bibtex: "@online{anthropic2026aeiv6, author = {Maxim Massenkoff and Eva Lyubich and Szymon Sacher and Zoe Hitzig and Shaoyi Zhang and Ryan Heller and Peter McCrory}, title = {Anthropic Economic Index report: Cadences}, date = {2026-06-26}, year = {2026}, url = {https://www.anthropic.com/research/economic-index-june-2026-report}}"
    attribution: "Claude usage data from the Anthropic Economic Index, licensed CC BY."
    used_for: [AI usage by work activity, automation share]
  - id: openai_signals
    category: usage
    name: OpenAI Signals
    provider: OpenAI Economic Research
    version: v3.0 (July 2024 to September 2026)
    retrieved: 2026-12-07
    license: CC BY 4.0
    license_url: https://creativecommons.org/licenses/by/4.0/
    url: https://openai.com/signals/data-download/
    citation: "Chatterji, A., Cunningham, T., Deming, D. J., Hitzig, Z., Johnston, D., Richmond, A. M., Ong, C., Shan, C. Y., & Wadman, K. (2026). OpenAI Signals v3.0. Chatterji, A., Cunningham, T., Deming, D., Hitzig, Z., Ong, C., Shan, C. Y., & Wadman, K. (2025). How People Use ChatGPT. NBER Working Paper 34255."
    bibtex: "@online{openaiecon2026signalsdata, author = {Aaron Chatterji and Thomas Cunningham and David J. Deming and Zoe Hitzig and Drew Johnston and Alex Martin Richmond and Christopher Ong and Carl Yan Shan and Kevin Wadman}, title = {{OpenAI} Signals v3.0}, year = {2026}, organization = {OpenAI}, url = {https://openai.com/signals/data-download/}, urldate = {2026-10-26}, note = {Data download and methodology}}"
    attribution: "ChatGPT usage data from OpenAI Signals v3.0, licensed CC BY 4.0."
    used_for: [AI usage by work activity, topics, work share, country ranks]
  - id: openai_jobs
    category: usage
    name: AI Jobs Transition Framework occupation classifications
    provider: OpenAI Economic Research
    version: "2026-04"
    retrieved: 2026-12-07
    license: CC BY 4.0 (OpenAI Signals data licence)
    license_url: https://creativecommons.org/licenses/by/4.0/
    url: https://openai.com/signals/data-download/
    citation: "Richmond, A. M. (2026). The AI jobs transition framework: Mapping AI's near-term impact on jobs. OpenAI."
    attribution: "Occupation archetypes from OpenAI's AI Jobs Transition Framework, licensed CC BY 4.0."
    used_for: [occupation archetypes]
  - id: google_atlas
    category: usage
    name: Google AI & Economy ATLAS
    provider: Google
    version: v1.0 (Gemini interactions, April 2026)
    retrieved: 2026-12-07
    license: CC BY 4.0
    license_url: https://creativecommons.org/licenses/by/4.0/
    url: https://ai.google/economy/atlas/
    citation: "Iscenko, Z., Strand, S., Chen, Y., et al. (2026). Google's AI & Economy ATLAS v1.0: Mapping Gemini Usage in the Economy. Google Research Technical Report. arXiv:2608.00038."
    attribution: "Gemini usage data from Google's AI & Economy ATLAS v1.0, licensed CC BY 4.0."
    used_for: [AI usage by occupation, automation share, countries]
  - id: ms_working_with_ai
    category: usage
    name: Working with AI results
    provider: Microsoft Research
    version: v1.1 (Bing Copilot, January to September 2024)
    retrieved: 2026-12-07
    license: CC BY 4.0
    license_url: https://creativecommons.org/licenses/by/4.0/
    url: https://github.com/microsoft/working-with-ai
    citation: "Tomlinson, K., Jaffe, S., Wang, W., Counts, S., & Suri, S. (2026). Working with AI: Measuring the Applicability of Generative AI to Occupations. Advances in Neural Information Processing Systems 39. arXiv:2507.07935."
    attribution: "Copilot usage metrics from Microsoft Research's Working with AI results, licensed CC BY 4.0."
    used_for: [AI usage by work activity, occupation applicability]
  - id: ms_ai_diffusion
    category: usage
    name: AI Diffusion Report data
    provider: Microsoft AI Economy Institute
    version: Q2 2026 update (commit 507c316)
    retrieved: 2026-12-07
    license: MIT License
    license_url: https://github.com/microsoft/ai-diffusion-report/blob/main/LICENSE.md
    url: https://github.com/microsoft/ai-diffusion-report
    citation: "Microsoft AI Economy Institute (2026). Global AI Diffusion Q2 2026: Trends and Insights."
    attribution: "AI diffusion rates from Microsoft's AI Diffusion Report data, copyright 2026 Microsoft, MIT License."
    used_for: [country adoption]
  - id: disclosures_openai
    category: disclosures
    name: OpenAI threat reports and misalignment reports
    provider: OpenAI
    version: threat reports February 2024 to June 2026, case pages to October 2026, 26 misalignment reports and 3 notices to November 2026
    retrieved: 2026-12-07
    license: "Copyright OpenAI; only facts, case titles and links are stored; summaries are written by AI Risk Radar"
    url: https://openai.com/index/disrupting-malicious-uses-of-ai/
    citation: "OpenAI. Disrupting malicious uses of AI (reports and case studies). OpenAI. Misalignment reports and notices. https://openai.com/safety-alignment/misalignment-reports/"
    attribution: "Case facts from OpenAI's threat reports and misalignment reports; summaries written by AI Risk Radar."
    used_for: [vendor-disclosed cases]
  - id: disclosures_anthropic
    category: disclosures
    name: Anthropic threat intelligence reports and alignment assessments
    provider: Anthropic
    version: threat reports March 2025 to September 2026, alignment assessments July to October 2026
    retrieved: 2026-12-07
    license: "Copyright Anthropic; only facts, case titles and links are stored; summaries are written by AI Risk Radar"
    url: https://www.anthropic.com/threat-intelligence-report-september-2026
    citation: "Anthropic. Detecting and countering misuse of AI (threat intelligence reports). Anthropic. Alignment assessments of model incidents."
    attribution: "Case facts from Anthropic's threat intelligence reports and alignment assessments; summaries written by AI Risk Radar."
    used_for: [vendor-disclosed cases]
  - id: disclosures_google
    category: disclosures
    name: Google Threat Intelligence Group AI threat reports
    provider: Google Threat Intelligence Group
    version: reports from January 2025 to November 2026
    retrieved: 2026-12-07
    license: "Copyright Google; only facts, case titles and links are stored; summaries are written by AI Risk Radar"
    url: https://cloud.google.com/blog/topics/threat-intelligence/
    citation: "Google Threat Intelligence Group. Adversarial Misuse of Generative AI (2025) and GTIG AI Threat Tracker reports."
    attribution: "Case facts from Google Threat Intelligence Group reports; summaries written by AI Risk Radar."
    used_for: [vendor-disclosed cases]
  - id: disclosures_microsoft
    category: disclosures
    name: Microsoft Threat Intelligence AI threat reports
    provider: Microsoft Threat Intelligence
    version: reports from February 2024 to November 2026
    retrieved: 2026-12-07
    license: "Copyright Microsoft; only facts, case titles and links are stored; summaries are written by AI Risk Radar"
    url: https://www.microsoft.com/en-us/security/blog/
    citation: "Microsoft Threat Intelligence. Staying ahead of threat actors in the age of AI (2024); Microsoft Digital Defense Reports."
    attribution: "Case facts from Microsoft Threat Intelligence reports; summaries written by AI Risk Radar."
    used_for: [vendor-disclosed cases]
  - id: disclosures_meta
    category: disclosures
    name: Meta Adversarial Threat Reports
    provider: Meta
    version: Adversarial Threat Reports Q1 2024 to H2 2026 (August 2026)
    retrieved: 2026-12-07
    license: "Copyright Meta; only facts, case titles and links are stored; summaries are written by AI Risk Radar"
    url: https://transparency.meta.com/metasecurity/threat-reporting/
    citation: "Meta. Adversarial Threat Reports. https://transparency.meta.com/metasecurity/threat-reporting/"
    attribution: "Case facts from Meta's Adversarial Threat Reports; summaries written by AI Risk Radar."
    used_for: [vendor-disclosed cases]
  - id: safety_cards
    category: disclosures
    name: Model safety documentation catalog
    provider: OpenAI, Anthropic, Google DeepMind
    version: documents from 2024 to November 2026
    retrieved: 2026-12-07
    license: "Links and facts only"
    url: https://deploymentsafety.openai.com/
    citation: "OpenAI Deployment Safety Hub; Anthropic system cards; Google DeepMind model cards and Frontier Safety Framework reports."
    attribution: "Safety documentation links from OpenAI, Anthropic and Google DeepMind."
    used_for: [safety documentation catalog]
  - id: intl_ai_safety_report
    category: reference
    name: International AI Safety Report 2026
    provider: International AI Safety Report
    version: February 2026
    retrieved: 2026-12-07
    license: Cited only
    url: https://arxiv.org/abs/2602.21012
    citation: "Bengio, Y., Clare, S., Prunkl, C., et al. (2026). International AI Safety Report 2026. arXiv:2602.21012."
    attribution: "Background: International AI Safety Report 2026 (Bengio et al.)."
    used_for: [background reading]
  - id: stanford_ai_index
    category: reference
    name: AI Index Report 2026
    provider: Stanford Institute for Human-Centered AI
    version: April 2026
    retrieved: 2026-12-07
    license: Cited only
    url: https://hai.stanford.edu/ai-index/2026-ai-index-report
    citation: "AI Index Steering Committee (2026). The AI Index 2026 Annual Report. Institute for Human-Centered AI, Stanford University. doi:10.48550/arXiv.2606.15708"
    attribution: "Background: Stanford AI Index 2026 (responsible AI chapter uses AIID incident counts)."
    used_for: [comparison of incident counts]
  - id: aiid_editors
    category: reference
    name: Lessons for Editors of AI Incidents from the AI Incident Database
    provider: AAAI
    version: AAAI 2025
    retrieved: 2026-12-07
    license: Cited only
    url: https://arxiv.org/abs/2409.16425
    citation: "Paeth, K., Atherton, D., Pittaras, N., Frase, H., & McGregor, S. (2025). Lessons for Editors of AI Incidents from the AI Incident Database. Proceedings of the AAAI Conference on Artificial Intelligence, 39(28), 28946-28953."
    attribution: "Background: Paeth et al. (2025) on AIID editorial practice and data limits."
    used_for: [data limitations]
  - id: bge
    category: methods
    name: BGE embeddings (bge-small-en-v1.5)
    provider: Beijing Academy of Artificial Intelligence
    version: bge-small-en-v1.5
    retrieved: 2026-12-07
    license: Cited only
    url: https://arxiv.org/abs/2309.07597
    citation: "Xiao, S., Liu, Z., Zhang, P., Muennighoff, N., Lian, D., & Nie, J.-Y. (2024). C-Pack: Packed Resources For General Chinese Embeddings. SIGIR 2024. arXiv:2309.07597."
    attribution: "Semantic search uses BGE embeddings (Xiao et al., 2024)."
    used_for: [semantic search]
  - id: tsne
    category: methods
    name: t-SNE
    provider: Journal of Machine Learning Research
    version: "2008"
    retrieved: 2026-12-07
    license: Cited only
    url: https://jmlr.org/papers/v9/vandermaaten08a.html
    citation: "van der Maaten, L., & Hinton, G. (2008). Visualizing Data using t-SNE. Journal of Machine Learning Research, 9, 2579-2605."
    attribution: "The incident map is a t-SNE projection (van der Maaten & Hinton, 2008)."
    used_for: [incident map]
  - id: sklearn
    category: methods
    name: scikit-learn
    provider: Journal of Machine Learning Research
    version: "2011"
    retrieved: 2026-12-07
    license: Cited only
    url: https://jmlr.org/papers/v12/pedregosa11a.html
    citation: "Pedregosa, F., Varoquaux, G., Gramfort, A., et al. (2011). Scikit-learn: Machine Learning in Python. Journal of Machine Learning Research, 12, 2825-2830."
    attribution: "The risk model is trained with scikit-learn (Pedregosa et al., 2011)."
    used_for: [risk model]
```

- [ ] **步骤 4：运行，确认通过**

运行：`.venv/Scripts/python.exe -m pytest tests/unit/knowledge -v`
预期：全部通过。

### 任务 8a：服务缓存的版本包含外部导入

**原因**：导入在单独的 CLI 进程里跑，`notify_data_changed()` 只清导入进程自己的缓存；API 进程靠 `DataVersionProvider` 读到的版本号判断缓存是否过期。现在这个版本号只看 `load_relational`，所以重新导入缓解措施或任何外部数据后，API 进程里的缓存要等 TTL 才更新（`load_mitigations` 现在已经有这个问题）。**`data_version()` 本身不能改**：`pipeline/stages.py:92` 用它做 `index_vectors`、`sync_graph`、`predict_risks` 的输入指纹，改了会让每次外部导入都触发这三个阶段重跑，破坏"输入不变就不写"的不变式。所以另加一个 `cache_version()`，只给缓存用。

**文件**：
- 修改：`src/risk_radar/db/repositories/runs.py`（新增 `EXTRA_DATA_STAGES`、`cache_version()`）
- 修改：`src/risk_radar/services/versions.py:17,43`（改为读 `cache_version()`）
- 测试：`tests/unit/db/test_repo_misc.py`（追加）、`tests/unit/services/test_versions_incidents.py`（追加）

**接口**：
- 产出：`IngestionRunRepository.cache_version() -> str`：没有外部运行时等于 `data_version()`；有时为 `"<data_version>+<12 位哈希>"`。`DataVersionProvider.current()` 返回它。
- 不变：`IngestionRunRepository.data_version()` 及其所有调用方。

- [ ] **步骤 1：写失败的测试**（追加到 `tests/unit/db/test_repo_misc.py`；该文件已有 `Database`、`UnitOfWork` 的 import，fixture `sqlite_db` 来自 `tests/conftest.py`）

```python
def _succeeded(uow: UnitOfWork, stage: str, fingerprint_value: str) -> str:
    """Start and succeed one run of `stage`; return its run id."""
    run_id = uow.runs.start(
        pipeline_run_id="p", stage=stage, snapshot_id="s1", input_fingerprint=fingerprint_value
    )
    uow.runs.succeed(run_id, {})
    return run_id


def test_cache_version_follows_external_loads(sqlite_db: Database) -> None:
    """External data-stage runs change the cache version but never the relational data version."""
    with UnitOfWork(sqlite_db) as uow:
        _succeeded(uow, "load_relational", "f1")
    with UnitOfWork(sqlite_db) as uow:
        base = uow.runs.data_version()
        assert uow.runs.cache_version() == base
        _succeeded(uow, "load_disclosures", "f2")
    with UnitOfWork(sqlite_db) as uow:
        first = uow.runs.cache_version()
        assert uow.runs.data_version() == base
        assert first.startswith(base + "+") and len(first) == len(base) + 13
        _succeeded(uow, "load_disclosures", "f3")
    with UnitOfWork(sqlite_db) as uow:
        assert uow.runs.cache_version() not in (base, first)
        assert uow.runs.data_version() == base
```

追加到 `tests/unit/services/test_versions_incidents.py`（import 加 `from risk_radar.db.unit_of_work import UnitOfWork`，如已存在则不重复）：

```python
def test_provider_returns_cache_version(sqlite_db: Database) -> None:
    """The provider exposes the cache version, so external loads invalidate cached results."""
    with UnitOfWork(sqlite_db) as uow:
        for stage, value in (("load_relational", "f1"), ("load_usage", "f2")):
            run_id = uow.runs.start(
                pipeline_run_id="p", stage=stage, snapshot_id="s1", input_fingerprint=value
            )
            uow.runs.succeed(run_id, {})
    with UnitOfWork(sqlite_db) as uow:
        expected = uow.runs.cache_version()
    assert DataVersionProvider(sqlite_db).current() == expected
    assert "+" in expected
```

- [ ] **步骤 2：运行，确认失败**

运行：`.venv/Scripts/python.exe -m pytest tests/unit/db/test_repo_misc.py tests/unit/services/test_versions_incidents.py -v`
预期：`AttributeError: ... has no attribute 'cache_version'`。

- [ ] **步骤 3：实现**

`runs.py`（import 加 `from risk_radar.core.hashing import fingerprint`）：

```python
#: Stages besides load_relational whose successful runs change data served from MySQL (cache keys only).
EXTRA_DATA_STAGES: tuple[str, ...] = (
    "load_mitigations",
    "load_incident_links",
    "load_incident_ratings",
    "load_onet",
    "load_usage",
    "load_benchmarks",
    "load_atlas",
    "load_disclosures",
)
```

在 `data_version` 之后追加方法：

```python
    def cache_version(self) -> str:
        """Return the data version plus a short hash of the latest runs of the other data stages."""
        base = self.data_version()
        extra = [
            run.run_id for run in map(self.latest_success, EXTRA_DATA_STAGES) if run is not None
        ]
        return base if not extra else f"{base}+{fingerprint(extra)[:12]}"
```

`services/versions.py`：类 docstring 改为 "Returns `IngestionRunRepository.cache_version()` (data version plus external loads) cached for `ttl_seconds` (thread-safe)."；第 43 行改为 `value = uow.runs.cache_version()`；模块 docstring 改为 "Current data version for cache keys, cached briefly so every request does not hit MySQL."。

- [ ] **步骤 4：运行，确认通过**

运行：`.venv/Scripts/python.exe -m pytest tests/unit/db tests/unit/services tests/unit/pipeline -v`
预期：全部通过（流水线测试证明阶段指纹没有变）。

`db/README.md` 的不变式一节加一句：`data_version()` 只看 `load_relational`，给阶段指纹用；`cache_version()` 另外包含 `EXTRA_DATA_STAGES` 的最新运行，给服务缓存用。`services/README.md` 的 `versions.py` 一行同步更新。

### 任务 9：组装根的共享组件、导出脚本、文档、版本号、提交

**文件**：
- 修改：`src/risk_radar/container.py`（`external_downloader`、`curated`、`source_catalog`、`onet_vector_store`、`atlas_vector_store`、`disclosure_vector_store`；三个 vector store 共用一个私有构建函数 `_collection_store(name, prefix)`，`mitigation_vector_store` 也改为调用它）
- 修改：`deploy/export-data.sh:24`
- 新建：`src/risk_radar/external/README.md`；修改 `knowledge/README.md`、`pipeline/README.md`、`db/README.md`、`domain/README.md`、`ingestion/README.md`、`api/README.md`（组装根一节）、`mitigations/README.md`（下载改用 `PinnedDownloader`）
- 修改：`src/risk_radar/__init__.py`（`0.2.4`）、`PROGRESS.md`
- 测试：`tests/unit/test_container.py`（追加一个测试）

- [ ] **步骤 1：写失败的测试**（追加到 `tests/unit/test_container.py`，文件顶部 import 加 `from risk_radar.external.base import pinned_files`）

```python
def test_external_components_are_wired(settings: Settings) -> None:
    """M8 shared components exist and use their own collections and raw directory."""
    container = Container(settings)
    try:
        downloader = container.external_downloader
        assert downloader.path_of(pinned_files(settings.external)["onet"]).parent == (
            settings.paths.raw_dir / "external"
        )
        assert container.source_catalog.get("onet").category == "usage"
        assert set(container.curated.disclosures) == {"openai", "anthropic", "google", "microsoft", "meta"}
    finally:
        container.close()
```

- [ ] **步骤 2：运行，确认失败**

运行：`.venv/Scripts/python.exe -m pytest tests/unit/test_container.py -v -k external`
预期：AttributeError。

- [ ] **步骤 3：实现**

`container.py` 新增（import `PinnedDownloader`、`SourceCatalog`、`CuratedLoader`、`CuratedData`）：

```python
    def _collection_store(self, name: str, prefix: str) -> VectorStore:
        """Return the lazily created vector store over `<prefix>__<model>__<dim>`."""

        def build() -> VectorStore:
            """Create the store bound to the model-specific collection."""
            embedder = self.embedder
            return QdrantVectorStore(
                self.qdrant_client,
                collection_name=collection_name_for(prefix, embedder.model_name, embedder.dimension),
                dimension=embedder.dimension,
                retry=RetryPolicy(),
                upsert_batch_size=self._settings.qdrant.upsert_batch_size,
            )

        return self._lazy(name, build)

    @property
    def mitigation_vector_store(self) -> VectorStore:
        """Return the vector store over the mitigation collection of the embedding model."""
        return self._collection_store("mitigation_vector_store", self._settings.mitigation.collection_prefix)

    @property
    def onet_vector_store(self) -> VectorStore:
        """Return the vector store over the O*NET work activity collection."""
        return self._collection_store("onet_vector_store", self._settings.external.onet_collection_prefix)

    @property
    def atlas_vector_store(self) -> VectorStore:
        """Return the vector store over the MITRE ATLAS collection."""
        return self._collection_store("atlas_vector_store", self._settings.external.atlas_collection_prefix)

    @property
    def disclosure_vector_store(self) -> VectorStore:
        """Return the vector store over the vendor disclosure collection."""
        return self._collection_store(
            "disclosure_vector_store", self._settings.external.disclosure_collection_prefix
        )

    @property
    def external_downloader(self) -> PinnedDownloader:
        """Return the downloader for pinned external files (raw dir `external/`)."""
        ext = self._settings.external
        return self._lazy(
            "external_downloader",
            lambda: PinnedDownloader(
                self.http_client,
                RetryPolicy(max_attempts=1 + ext.download_retries),
                self._settings.paths.raw_dir / "external",
                timeout_seconds=ext.download_timeout_seconds,
            ),
        )

    @property
    def curated(self) -> CuratedData:
        """Return the validated curated M8 data."""
        return self._lazy("curated", lambda: CuratedLoader().load())

    @property
    def source_catalog(self) -> SourceCatalog:
        """Return the source registry."""
        return self._lazy("source_catalog", SourceCatalog)
```

（原来的 `mitigation_vector_store` 实现删掉，换成上面这个。）

`deploy/export-data.sh:24` 改为：

```bash
readonly PREFIXES=("incidents__" "mitigations__" "onet__" "atlas__" "disclosures__")
```

文件头注释第 7 行同步写上新的前缀。

`external/README.md`：写明用途、`base.py` 和 `schema.py` 是主线所有的契约、`PinnedDownloader` 的两种模式和来源记录、各子包（S8.2–S8.5 完成时补齐）、错误类型、`Last updated: v0.2.4`。其余 README 只更新受影响的那一节和 `Last updated`。

`PROGRESS.md`：S8.1 打勾、版本号 v0.2.4，版本日志加一行（契约内容和测试结果），当前状态改为"S8.2–S8.5 可以并行开始"。

- [ ] **步骤 4：运行全部单元测试和 lint**

运行：`.venv/Scripts/python.exe -m pytest` 然后 `.venv/Scripts/python.exe -m ruff check src tests` 和 `.venv/Scripts/python.exe -m ruff format --check src tests`
预期：全部通过（新增 lint 问题当场修复）。

- [ ] **步骤 5：提交并推送分支**

用 eval 的 `commit` 命名空间（不要用 `git add`，否则会带上不属于 M8 的 `options.ts`）：

```python
d = await commit.draft()
await d.commit("v0.2.4 📌 M8 contracts: external sources, tables, pinned downloader, registry", [
    "- domain: MIT_RISK_SUBDOMAINS (24) + normalize_risk_subdomain; domain/external.py DTOs; IncidentDetail links/ratings/causal/gmf/cset; SimilarIncident.severity.",
    "- ingestion/schema: float column kind.",
    "- external/base.py: PinnedDownloader (pinned + snapshot modes, provenance records), TableFrame/ExternalLoad/ExternalTableSource, VectorRow/VectorRowSource; external/usage/base.py VendorUsageReader.",
    "- mitigations/source.py now uses PinnedDownloader (writes a provenance record).",
    "- core/config: ExternalSourcesSettings with 23 pinned files (sha256 measured 2026-12-07; 3 rolling sources in snapshot mode).",
    "- db/models: 11 external tables; external/schema.py frame specs + EXTERNAL_TABLES + stable point ids; UnitOfWork.repo public.",
    "- pipeline: ExternalTableStage, IndexCollectionStage; IndexMitigationsStage now subclasses it.",
    "- knowledge: curated.py (disclosures, safety cards, FLI, org map, geo aliases) with empty seed files; sources.yaml registry + SourceCatalog.",
    "- container: external_downloader, curated, source_catalog, onet/atlas/disclosure vector stores; export-data.sh exports the new collections.",
])
```

然后 `git push`（分支 `m8-vendor-data`）。

---

## J1 导入阶段接线（主线，S8.2–S8.5 合并之后）

**文件**：修改 `src/risk_radar/container.py`（`pipeline` 属性）、`src/risk_radar/api/README.md`、`src/risk_radar/pipeline/README.md`；测试 `tests/unit/test_container.py`。

- [ ] **步骤 1：写失败的测试**

```python
def test_pipeline_has_all_stages_in_order(settings: Settings) -> None:
    """The pipeline runs the 8 existing stages, then the 10 M8 stages in the planned order."""
    container = Container(settings)
    try:
        names = list(container.pipeline.stage_names)
    finally:
        container.close()
    assert names[8:] == [
        "load_incident_links", "load_incident_ratings", "load_onet", "index_onet", "load_usage",
        "load_benchmarks", "load_atlas", "index_atlas", "load_disclosures", "index_disclosures",
    ]
```

- [ ] **步骤 2：运行，确认失败**：`.venv/Scripts/python.exe -m pytest tests/unit/test_container.py -v -k all_stages`

- [ ] **步骤 3：实现**：在 `stages` 列表末尾按顺序追加：

```python
                ExternalTableStage(
                    "load_incident_links",
                    OecdLinksSource(self.external_downloader, ext_pins["aiid_oecd"], self._active_incident_ids),
                    BulkSynchronizer(self.db),
                    on_data_changed=changed,
                ),
                ExternalTableStage(
                    "load_incident_ratings",
                    MitTrackerSource(self.external_downloader, ext_pins["mit_tracker"], self._active_incident_ids),
                    BulkSynchronizer(self.db),
                    on_data_changed=changed,
                ),
                ExternalTableStage(
                    "load_onet", OnetSource(self.external_downloader, ext), BulkSynchronizer(self.db), on_data_changed=changed
                ),
                IndexCollectionStage(
                    "index_onet", self.db, OnetVectorRows(self.db), self.embedder, self.onet_vector_store,
                    embed_batch_size=self._settings.embedding.index_chunk_size,
                ),
                ExternalTableStage(
                    "load_usage",
                    UsageSource(self.external_downloader, default_usage_readers(ext, self.curated)),
                    BulkSynchronizer(self.db),
                    on_data_changed=changed,
                ),
                ExternalTableStage(
                    "load_benchmarks",
                    BenchmarkSource(self.external_downloader, ext, self.curated),
                    BulkSynchronizer(self.db),
                    on_data_changed=changed,
                ),
                ExternalTableStage(
                    "load_atlas", AtlasSource(self.external_downloader, ext_pins["mitre_atlas"]),
                    BulkSynchronizer(self.db), on_data_changed=changed,
                ),
                IndexCollectionStage(
                    "index_atlas", self.db, AtlasVectorRows(self.db), self.embedder, self.atlas_vector_store,
                    embed_batch_size=self._settings.embedding.index_chunk_size,
                ),
                ExternalTableStage(
                    "load_disclosures", DisclosureSource(self.curated, self.curated.org_map),
                    BulkSynchronizer(self.db), on_data_changed=changed,
                ),
                IndexCollectionStage(
                    "index_disclosures", self.db, DisclosureVectorRows(self.db), self.embedder,
                    self.disclosure_vector_store, embed_batch_size=self._settings.embedding.index_chunk_size,
                ),
```

其中 `ext = self._settings.external`、`ext_pins = pinned_files(ext)`；`self._active_incident_ids` 是新加的私有方法：

```python
    def _active_incident_ids(self) -> set[int]:
        """Return ids of active incidents (used to drop external rows for unknown incidents)."""
        with UnitOfWork(self.db) as uow:
            return uow.repo(IncidentExtrasRepository).active_incident_ids()
```

`default_usage_readers(ext, curated)` 由 S8.4 在 `external/usage/source.py` 里提供（返回四家厂商 reader 的元组）。`pipeline` 的 docstring 改为 "with all eighteen stages wired"。

- [ ] **步骤 4：运行单元测试和 lint**：`.venv/Scripts/python.exe -m pytest`，ruff 两条命令。
- [ ] **步骤 5：本地完整导入**：`docker compose up -d`，然后 `.venv/Scripts/risk-radar.exe ingest`。记录每个阶段的耗时和行数；再跑一次，确认除 `acquire` 外全部 `skipped`。把两次的阶段表贴进 PROGRESS 版本日志。
- [ ] **步骤 6：提交并推送**（下一个补丁版本号，主题 `vX.Y.Z 📌 M8 J1: wire external stages into the pipeline`）。

---

## S8.8 集成验证（主线 + reviewer）

- [ ] **步骤 1**：`.venv/Scripts/python.exe -m pytest` 和 `.venv/Scripts/python.exe -m pytest -m integration`（需要 `docker compose --profile test up -d`）全部通过。
- [ ] **步骤 2**：`.venv/Scripts/python.exe tools/build_vendor_static.py --check` 通过；前端 `npm run typecheck`、`npm run lint`、`npm test`、`npm run build` 通过（在 `frontend/` 下）。
- [ ] **步骤 3**：回归：拿 PROGRESS v0.1.0 里的银行客服聊天机器人示例，M8 前后各做一次评估（`git stash` 不可用时，用 v0.2.3 的 tag 或在临时 worktree 里跑旧版本），`ranked_risks` 必须完全一致。
- [ ] **步骤 4**：浏览器检查（`npm run dev` + 本地 API）：新页面 `/labs/usage`、`/labs/disclosures`、`/sources` 看 1440 和 390 两个宽度；改过的旧页面（事故页、结果页、趋势页、公司页、模型页）看 1440。逐项对照设计文档 §6 和全局约束里的手机规则，截图留证。
- [ ] **步骤 5**：派一个 reviewer 子代理，对 `git diff v0.2.3..HEAD` 做整体审查（正确性、许可和署名、共享契约、性能）；逐条修复或写明不修的理由。
- [ ] **步骤 6**：确认导出 / 导入脚本：`bash deploy/export-data.sh`，检查归档里有 `onet__`、`atlas__`、`disclosures__` 三个快照，MySQL dump 里有 11 张新表。
- [ ] **步骤 7**：更新根 README（数据来源与许可一节列出新来源，数据局限一节加上厂商数据的局限）、PLAN、PROGRESS；提交并推送分支。

## S8.9 上线（主线）

- [ ] **步骤 1**：版本号改为 `0.3.0`（`src/risk_radar/__init__.py`），前端 `frontend/package.json` 改为 `1.5.0`；PROGRESS 记录 M8 里程碑。
- [ ] **步骤 2**：`git ls-files | grep -E '^(\.env$|data/|logs/|artifacts/)'` 必须没有输出（密钥扫描）。
- [ ] **步骤 3**：合并到 `main`：`git switch main && git merge --no-ff m8-vendor-data`，`git push`。GitHub Actions 部署后端，Amplify 构建前端。
- [ ] **步骤 4**：线上数据：本地 `bash deploy/export-data.sh` → `scp` 到 apps-1 → 管理员 SSH 运行 `sudo bash ./import-data.sh <归档>`（见 `deploy/README.md`）。
- [ ] **步骤 5**：冒烟检查：`curl https://api.riskradar.ryan-yan.site/api/v1/ready`；`/api/v1/sources`、`/api/v1/disclosures?limit=5`、`/api/v1/organizations/openai/benchmarks` 有数据；打开 `https://riskradar.ryan-yan.site/labs/usage`、`/labs/disclosures`、`/sources`，以及一次完整评估。
- [ ] **步骤 6**：PROGRESS 当前状态改为"M8 已上线"，提交并推送。
