# AI Risk Radar：项目总体规划（PLAN）

> **给所有 AI 和组员**：开始任何工作前，先读本文件和 [`PROGRESS.md`](PROGRESS.md)，然后读 [`CLAUDE.md`](CLAUDE.md) 里的编码约定。
> 规划和汇报用中文；代码、注释、docstring、包文档（`README.md`）一律用英文。
> 本文件是**设计的权威来源**。如果实现时需要偏离设计，先把决定（Ruling）写进 `PROGRESS.md` 的决策记录，再改代码，最后同步更新本文件。

---

## 1. 产品定位

| 项 | 内容 |
|---|---|
| 用户 | 准备上线 AI 功能的产品经理或开发者；做 AI 供应商采购或合规审查的人 |
| 要解决的问题 | 他们不知道"同类系统过去出过什么事"。AIID 自带的搜索只支持关键词，用户得先知道该搜什么 |
| 输入 | 一段英文的系统描述，或一个公司名，或一个自然语言问题（交给聊天助手） |
| 输出 | 最相似的历史事故（附原文链接）、风险领域的概率、风险子领域分布、检查清单、可导出的报告、有引用的对话回答 |
| 数据 | AI Incident Database 快照，固定为 `backup-20261123100712`。共 1,834 个事故、8,191 篇报道，其中 1,498 个事故有 MIT 风险标签。M5.5 接入 MIT 缓解措施库；M8 接入外部数据源和 5 家 AI 厂商的公开数据（见 `design/M8-VENDOR-DATA-PLAN.md`） |
| 本阶段范围 | **后端 + 数据库**（M0 到 M5）。前端在 M6 单独做；M7 上线；M8 扩充数据源 |

## 2. 技术选型与决策

| 领域 | 选型 | 理由 / 说明 |
|---|---|---|
| 语言 | Python 3.12 | 课程要求用 Python；本机已装 3.12.10，运行方式为 `py -3` / `.venv` |
| Web API | FastAPI + Uvicorn，端点用同步函数 | 业务依赖（SQLAlchemy、neo4j、qdrant、openai）都用同步客户端，FastAPI 会把同步端点放进线程池执行，所以线程安全必须保证 |
| 关系库 | MySQL 8.4 LTS（SQLAlchemy 2.1 + PyMySQL） | 单元测试改用 SQLite，方言差异集中在 `db/dialect.py` 一处处理 |
| 向量库 | Qdrant v1.20.3 | 单元测试用 `QdrantClient(":memory:")`，行为和服务端一致 |
| 图数据库 | Neo4j 2026.10 Community | 存知识图谱，给 agent 用来找关联事故和关联公司 |
| 缓存 | **theine**（替代 Caffeine） | Caffeine 是 Java 库，Python 里不能用。theine 是参照 Caffeine 实现的 Python 库：同样用 W-TinyLFU 淘汰策略，Rust 核心，线程安全，自带防缓存击穿 |
| LLM | OpenAI `gpt-6.2-sol`（Responses API + Structured Outputs，strict json_schema） | 模型固定不可切换；reasoning effort 设为 `low` 以控制成本（API 不接受 `none`）；key 只从环境变量 `OPENAI_API_KEY` 读取 |
| Embedding | fastembed `BAAI/bge-small-en-v1.5`（384 维，本地 CPU） | 免费，没有网络或没有 key 时也能做相似检索，结果是确定的；通过 `Embedder` 接口可以替换 |
| ML | scikit-learn | 用 TF-IDF 加三种分类器做对比，标签是 MIT 风险领域 |
| 数据处理 | pandas 3 | 课程要求；导入、清洗、分析都用 pandas。注意 pandas 3 默认开启 Copy-on-Write，字符串默认是 `str` dtype |
| 重试 / 超时 | tenacity + 各客户端自带的超时 + 线程池超时 + 自写的轻量熔断器 | 见 §5.3 |
| 部署 | `docker compose` 启动 3 个数据库；后端在本机运行 | 不需要部署到服务器；所有端口只绑定 127.0.0.1 |

## 3. 架构

```mermaid
flowchart TB
  subgraph API["api/ (FastAPI routers, DTOs, middleware)"]
  end
  subgraph SVC["services/ + agent/ (use cases)"]
    S1[IncidentService]
    S2[SimilarIncidentSearch]
    S3[RiskAssessmentService]
    S4[OrganizationService]
    S5[AnalyticsService]
    S6[ChatService → ChatAgent]
  end
  subgraph INFRA["infrastructure adapters"]
    DB[(db/ MySQL<br/>UnitOfWork + Repositories)]
    VEC[(vector/ Qdrant<br/>VectorStore + Embedder)]
    GR[(graph/ Neo4j<br/>GraphStore)]
    LLM[llm/ OpenAI<br/>StructuredOutputRunner]
    ML[ml/ RiskClassifier]
    AN[analytics/ pandas]
  end
  subgraph CORE["core/ + cache/ (config, logging, errors, resilience, theine cache)"]
  end
  PIPE[pipeline/ IngestionPipeline] --> ING[ingestion/ snapshot → pandas clean]
  PIPE --> DB & VEC & GR & ML
  API --> SVC --> INFRA
  INFRA --> CORE
  SVC --> CORE
  CONT[container.py composition root] -.wires.-> API & SVC & INFRA
```

**分层规则**：依赖只能从上往下。`core/` 不依赖任何业务包。`services/` 只依赖抽象接口（Protocol / ABC），具体实现统一在 `container.py` 里注入。

| SOLID 原则 | 落地方式 |
|---|---|
| S 单一职责 | 读 CSV（reader）、清洗（cleaner）、校验（validator）、持久化（repository）、编排（pipeline stage）分别放在不同的类里 |
| O 开闭原则 | 新增 agent 工具、分类器候选、pipeline 阶段、taxonomy 时，只要注册一个新类，不改已有代码 |
| L 里氏替换 | `Embedder`、`VectorStore`、`GraphStore`、`LLMClient`、`CacheBackend` 的每个实现（包括测试用的 Fake）都能互相替换 |
| I 接口隔离 | 用小而专的 Protocol，不做大而全的"万能服务" |
| D 依赖倒置 | 服务层在构造函数里接收接口；`container.py` 是唯一知道具体实现的地方 |

### 3.1 目录结构

```
src/risk_radar/
  core/        config, logging, errors, context, resilience, hashing, clock
  cache/       CacheBackend protocol, TheineCacheBackend, CacheService (single-flight, namespaces)
  domain/      pure dataclasses/enums shared by all layers (no infrastructure imports)
  ingestion/   snapshot catalog/download/extract, pandas readers, cleaners, validators, CleanSnapshot
  db/          engine/session/UnitOfWork, mixins, models, audit, dialect helpers, bulk sync, repositories
  vector/      Embedder protocol + FastEmbed/Hashing embedders, QdrantVectorStore
  graph/       GraphStore protocol, Neo4jGraphStore, Cypher queries
  llm/         LLMClient protocol, OpenAIResponsesClient, strict schema builder, StructuredOutputRunner, call store
  ml/          classifier candidates, trainer/evaluator, model registry
  analytics/   pandas trend / top-N / distribution computations
  services/    use-case services consumed by the API
  agent/       tool registry, tools, planner, answer composer, ChatAgent (+ offline fallbacks)
  pipeline/    Stage protocol, IngestionPipeline, concrete stages, run tracking
  api/         FastAPI app factory, routers, schemas, middleware, error handlers
  knowledge/   checklists.yaml (MIT-domain mitigation checklists) + loader
  container.py composition root (thread-safe lazy singletons)
  cli.py       `risk-radar` CLI: init-db / ingest / serve / doctor
tests/
  fixtures/aiid_mini/   small real-schema CSVs incl. known data quirks
  unit/<package>/       no external services (SQLite, Qdrant :memory:, fakes)
  integration/          marker `integration`; needs `docker compose up -d`
```

## 4. 数据设计

### 4.1 MySQL 通用字段（mixins）

| Mixin | 字段 | 用途 |
|---|---|---|
| `AuditMixin` | `created_at`, `updated_at`（DATETIME(6)，存 UTC）, `created_by`, `updated_by`, `version`（乐观锁，同时等于修改次数） | 记录创建、修改的时间和操作者，防止并发覆盖 |
| `SoftDeleteMixin` | `is_deleted`（加索引）, `deleted_at`, `deleted_by` | **所有删除都是假删除**；session 层禁止物理删除；默认查询会过滤掉已删除的行 |
| `IngestedMixin` | `content_hash` CHAR(64), `source_snapshot_id`, `last_ingest_run_id` | 判断数据有没有变化（保证幂等），并能追溯每行来自哪个快照 |
| `audit_log` 表 | `entity_table`, `entity_pk`, `action`（INSERT/UPDATE/SOFT_DELETE/RESTORE）, `changes`（JSON：字段 → [旧值, 新值]）, `actor`, `request_id`, `run_id`, `created_at` | 保存每一次修改的完整记录；"最近几次修改"直接查这张表 |

### 4.2 MySQL 表

| 表 | 自然键 / 唯一约束 | 主要索引 | 说明 |
|---|---|---|---|
| `snapshots` | `snapshot_id` | — | 快照下载记录：url、sha256、大小、状态 |
| `ingestion_runs` | `run_id`（UUID） | (`stage`, `status`, `finished_at`) | 每个 pipeline 阶段的运行记录：输入指纹、统计、错误；用来实现幂等跳过 |
| `incidents` | `incident_id` | (`is_deleted`,`year`), (`is_deleted`,`incident_date`), `mit_risk_domain`, FULLTEXT(`title`,`description`) | 把 MIT 标签反范式化存进本表，过滤时不用 join |
| `organizations` | `slug` | `canonical_slug` | 部署方、开发方、受害方统一存成实体；通过别名映射合并重复（如 facebook → meta） |
| `incident_entities` | (`incident_id`,`organization_id`,`role`) | (`organization_id`,`role`,`incident_id`) 覆盖索引 | 查公司相关事故时只走索引 |
| `reports` | `report_number` | `source_domain`, `date_published` | **不存报道正文**（版权原因），只存标题、链接、来源、日期、语言 |
| `incident_reports` | (`incident_id`,`report_number`) | `report_number` | 事故和报道的关联 |
| `incident_duplicates` | `duplicate_incident_id` | `canonical_incident_id` | 已经解析好链式重复（342 → 88 → 1057） |
| `classifications` | (`namespace`,`incident_id`) | `incident_id` | MIT、GMF、CSETv1 的原始属性存成 JSON，便于以后扩展 |
| `ml_models` | `model_version` | `is_active` | 训练指标、混淆矩阵、模型文件路径 |
| `risk_predictions` | (`incident_id`,`model_version`) | `predicted_domain` | 给缺少标签的事故补上预测结果，和人工标签分开存 |
| `llm_cache` | `cache_key` | — | LLM 的二级持久缓存：已校验的 JSON、命中次数、最后命中时间 |
| `llm_call_log` | `id` | (`cache_key`), (`purpose`,`created_at`), `request_id` | 每次调用尝试都记一行：状态、耗时、token 数、错误，用于复盘 |
| `risk_assessments` | `assessment_id`（UUID） | `input_hash` | 评估的输入和结果快照，可以复现 |
| `chat_sessions` / `chat_messages` | UUID | (`session_id`,`created_at`) | 对话记录：引用、执行计划、工具证据、关联的 LLM 调用 ID |

**SQL 性能规则**
- 全部使用参数化查询（防注入）。
- 分页用 keyset（`WHERE incident_id > :cursor`），不用 OFFSET。
- 批量写入时每 1000 行一批，使用 SQLAlchemy 的 insertmanyvalues。
- 按 ID 批量查询时用 `IN`，每批不超过 1000 个。
- 大文件（reports.csv，45 MB）用 `chunksize` 分片读，并用 `usecols` 跳过正文列。
- 统计分析用的 DataFrame 只用一次 SQL 取出，再按 `data_version` 缓存。

### 4.3 Qdrant
- Collection 名称：`incidents__bge-small-en-v1.5__384`。名称里带模型和维度，更换模型时不会和旧向量冲突。
- 距离用 cosine。point id 直接用 `incident_id`，所以 upsert 天然幂等。
- Payload 字段：`incident_id, title, year, incident_date, mit_risk_domain, deployers, content_hash, snapshot_id, is_deleted`。
- 给 `year`、`mit_risk_domain`、`deployers`、`is_deleted` 建 payload 索引。
- 增量更新：如果 `content_hash` 没变，就不重新计算 embedding。删除采用假删除，即把 payload 里的 `is_deleted` 设为 true，检索时过滤掉。

### 4.4 Neo4j 知识图谱

```mermaid
flowchart LR
  E1[Entity] -- DEPLOYED --> I[Incident]
  E2[Entity] -- DEVELOPED --> I
  I -- HARMED --> E3[Entity]
  I -- IN_SUBDOMAIN --> RS[RiskSubdomain] -- PART_OF --> RD[RiskDomain]
  R[Report] -- ABOUT --> I
  I -- DUPLICATE_OF --> I2[Incident]
```
- 每类节点的主键都加唯一约束。写入用 `UNWIND $rows … MERGE`，每批 1000 行，天然幂等。
- 删除采用假删除，即设置属性 `is_deleted=true`，所有查询都会过滤掉。
- 典型查询有两个：
  1. 关联事故：找共享同一部署方、开发方或风险子领域的事故，按共享程度加权排序。
  2. 公司画像：公司涉及的事故按角色和风险领域统计，以及经常一起出现的公司。

### 4.5 幂等策略
- Pipeline 每个阶段都先计算"输入指纹"。如果已经有同样指纹的成功运行记录，就直接跳过；传 `--force` 可以强制重跑。
- 关系表的同步按 `content_hash` 把数据分成四类：新增、变化、未变、消失。消失的行做假删除；已经假删除的行如果重新出现，就恢复它。所以同一份快照导入两次，第二次是 0 写入。
- Qdrant 和 Neo4j 的数据都从 MySQL 派生（MySQL 是唯一的数据源），point id 和 MERGE 都按主键进行。
- LLM 调用：同样的输入得到同样的缓存 key，命中后直接返回已经校验过的结果。
- 模型训练：模型版本号 = hash（训练数据 + 参数 + sklearn 版本）。版本已经存在时不会重新训练。

## 5. 横切关注点

### 5.1 日志（多级）
| 级别 | 用在什么地方 |
|---|---|
| DEBUG | 缓存命中或未命中、SQL 批次大小、外部调用的参数摘要 |
| INFO | 阶段开始和结束（附带数量和耗时）、请求的访问日志、模型训练结果 |
| WARNING | 重试、降级（离线模式）、数据质量问题（坏行被修复或丢弃）、熔断器打开 |
| ERROR | 失败的阶段或请求（带 `exc_info`）、格式重试全部用尽 |
| CRITICAL | 启动时配置无效，导致服务无法运行 |

- 每条日志都自动带上 `request_id`、`run_id`、`actor`（通过 contextvars 传递）。
- 控制台输出人类可读格式；文件输出 JSON Lines：`logs/<进程名>.jsonl` 记 DEBUG 及以上，`logs/<进程名>-error.jsonl` 记 WARNING 及以上，按大小轮转。API 和 CLI 用不同的进程名，避免在 Windows 上两个进程轮转同一个文件时失败。
- 用 `log_duration()` 上下文管理器统一记录耗时和失败。

### 5.2 错误体系
基类是 `RiskRadarError(code, message, details, retryable, http_status)`，子类按领域划分：`InputValidationError`、`NotFoundError`、`ConflictError`、`ConfigurationError`、`DataQualityError`、`ExternalServiceError`（及其下的 `LLMUnavailableError`、`LLMFormatError`、`LLMRefusalError`、`VectorStoreError`、`GraphStoreError`、`DatabaseError`、`CircuitOpenError`）、`OperationTimeoutError`、`IngestionLockedError`。
- 第三方库的异常只在适配层捕获，转换成上面的类型后用 `raise … from exc` 抛出，保留原始调用栈。
- API 统一返回 `{"error": {"code", "message", "details", "request_id"}}`。

### 5.3 超时、重试、熔断、限流
| 调用 | 超时 | 重试 | 其他 |
|---|---|---|---|
| OpenAI | 60s | 网络或 5xx 错误最多重试 3 次（指数退避加抖动）；**格式错误另外重试 3 次** | 熔断器：连续 5 次失败后打开 30s；`BoundedSemaphore(4)` 限制并发 |
| Qdrant | 10s | 3 次 | 失败时抛 `VectorStoreError` |
| Neo4j | 连接 5s，事务 15s | 驱动对瞬时错误自动重试 | 每次操作单独开 session |
| MySQL | 连接 5s，读写 30s | 只对连接错误重试 | 开启 `pool_pre_ping`；连接池大小和 API 线程池匹配 |
| 快照下载 | 120s | 3 次，支持 Range 断点续传 | 校验 sha256 |
| Agent 工具 | 每个工具 15s | — | 用线程池并行执行；单个工具超时只会让这个工具的结果缺失，不会让整个请求失败 |

### 5.4 缓存
- **一级缓存**：进程内的 theine `CacheService`，提供：
  - 命名空间
  - 缓存 key = `namespace:generation:data_version:sha256(参数)`
  - `get_or_compute`：先检查，再按 key 加锁，再检查一次（single-flight），保证同一个 key 同时只计算一次
  - 可按命名空间整体失效（把 generation 加一）
- **二级缓存**：只给 LLM 用，存在 MySQL 的 `llm_cache` 表，进程重启后仍然有效，也便于追溯。
- 缓存的值一律当作只读，调用方不能修改；DataFrame 依赖 pandas CoW 防止被误改。

### 5.5 LLM 结构化输出流程
1. 把 pydantic 模型转成 strict JSON Schema（`additionalProperties: false`，所有字段 required），以 `text.format = json_schema` 的方式发给 API。
2. 依次查一级缓存、二级缓存。命中后重新用 schema 校验一次，不通过就当作未命中。
3. 未命中时，在熔断器、并发限制和网络重试的保护下调用 API。
4. **格式检查**：
   - `status` 必须是 `completed`，并检查有没有被拒绝回答（refusal）。
   - 用 `json.loads` 解析，再用 `schema.model_validate` 校验。
   - 最后运行业务校验器，例如"引用的事故编号必须在上下文里"。
5. 格式不合格时，把错误信息作为纠正提示追加到输入里再请求，**最多重试 3 次**（所以一共最多 4 次尝试）。全部失败就抛 `LLMFormatError`。
6. 每次尝试都写入 `llm_call_log`；成功的结果写入二级缓存和一级缓存。
7. Agent 采用"**先规划、后执行、再回答**"三步：
   - 第一步：LLM 输出结构化的 `QueryPlan`，决定调用哪些工具、参数是什么。
   - 第二步：工具按计划确定性地执行，可以并行。
   - 第三步：LLM 输出结构化的 `ChatAnswer`，并校验其中的引用。

   两次 LLM 调用都是单轮请求，所以可以缓存、可以重试、可以测试。没有 key 或熔断器打开时，降级为启发式规划加模板回答。

### 5.6 线程安全清单
- SQLAlchemy：engine 全局共享；每个请求或工作单元单独创建 Session（UnitOfWork），不跨线程共享。
- 容器里的单例：用带锁的懒加载（Python 3.12 的 `cached_property` 已经不再加锁，所以不能用它）。
- theine 本身线程安全；single-flight 用按 key 的可重入锁（`KeyedLock`）。不用分段锁，因为不同 key 共用同一把锁时，嵌套加载可能死锁。
- 分类器模型：只读的 `predict`；换模型时在锁内原子替换引用。
- Neo4j、Qdrant、OpenAI 的客户端：全局共享（它们本身线程安全）；Neo4j 的 session 每次操作单独创建。
- 导入：进程内用 `threading.Lock`，数据库层用 MySQL `GET_LOCK`，双重加锁，防止两个导入同时运行。
- 禁止在模块级别存放可变状态。

### 5.7 可追溯性
- 每一行数据都能查到来自哪个快照、哪次 run。
- 每一次修改都写进 `audit_log`。
- 每次 LLM 调用都写进 `llm_call_log`。
- 每次评估和对话都保存了输入、结果和引用。
- 每个模型都登记了版本和指标。

## 6. 里程碑与步骤（每一步都有小目标和验收标准）

> 状态见 `PROGRESS.md`。版本号规则：小步骤加第三位，里程碑完成时加第二位。每一步完成后立即 commit，提交信息格式为 `vX.Y.Z 📌 <summary>`，正文写清楚改了什么，方便下一个 AI 理解。

### M0 仓库与规划 → v0.0.0
- **S0.1 仓库骨架**：git init，建立 `.gitignore`（密钥、数据、模型、日志）、`.env.example`、`pyproject.toml`、`requirements.txt`、`docker-compose.yml`。
  - 验收：`git status` 里看不到 `.env`、`data/`、`.venv/`。
- **S0.2 规划文档**：`PLAN.md`、`PROGRESS.md`、`CLAUDE.md`、`README.md`。
  - 验收：一个新的 AI 只读这几个文件，就能知道下一步做什么、怎么做。

### M1 基础设施与共享契约 → v0.0.1（主线完成，不交给子代理）
- **S1.1 core**：
  - `Settings`（pydantic-settings，每组配置用独立的环境变量前缀，不可变）
  - `configure_logging` 和 `log_duration`
  - 错误体系
  - contextvars 上下文
  - `RetryPolicy`、`CircuitBreaker`、`run_with_timeout`、`KeyedLock`
  - `stable_json` 和 `sha256_hex`
  - `Clock`
  - 验收：单元测试覆盖重试次数、熔断器的状态切换、超时、多线程下的按 key 加锁。
- **S1.2 cache**：`CacheBackend` 协议、`TheineCacheBackend`、`CacheService`。
  - 验收：16 个线程同时请求同一个 key 时，loader 只执行 1 次；命名空间失效生效；TTL 到期生效。
- **S1.3 共享契约**：
  - `domain/`：枚举、DTO、MIT 风险领域常量
  - `ingestion/schema.py`：CleanSnapshot 每个 DataFrame 的列名常量
  - `db/base.py`、`db/types.py`、`db/models.py`：全部表结构
  - `db/session.py`：`Database` 和 `UnitOfWork` 的骨架
  - `vector/base.py`、`graph/base.py`、`llm/base.py`：Protocol 定义
  - 验收：`Base.metadata.create_all` 在 SQLite 上成功；ruff 检查通过。

### M2 并行模块（M1 完成后，5 个子代理各负责一个目录）→ v0.0.3 – v0.0.7
> v0.0.2 插入了一步：测试隔离环境（MySQL 测试库、neo4j-test 容器）和 analytics/ml 帧契约，所以后续版本号整体后移一位。
- **S2.1 ingestion**（v0.0.3）：
  - 把组员的脚本改写成 `SnapshotCatalog`、`SnapshotDownloader`、`SnapshotExtractor` 三个类：
    - 默认使用固定的快照；
    - 支持 Range 续传；
    - 下载后校验 sha256；
    - 解压时防止路径穿越。
  - 用 pandas 写各个 reader（reports 分片读取）、cleaner 和 validator，生成 `CleanSnapshot` 和 `DataQualityReport`。
  - 清洗规则包括：
    - JSON 列表列解析失败时修复或丢弃，并计数；
    - 解析链式重复；
    - 规范化 slug 并按别名合并；
    - URL 缺少域名时从 url 推导 `source_domain`；
    - 日期解析失败时计数；
    - 计算每行的 content_hash。
  - 测试用的 fixtures 从真实数据抽样，并加入已知的坏数据。
  - 验收：
    - 正常数据、边界情况、非法输入都有测试；
    - 缺少必需列时抛 `DataQualityError`；
    - 对 mini fixture 的统计结果正确；
    - 对真实快照生成的 CleanSnapshot 行数和上面 §1 的数字一致。
- **S2.2 db**（v0.0.4）：
  - `Database`：连接池参数、超时、SQLite 的测试模式。
  - `UnitOfWork`：创建各个 repository。
  - 审计监听器：自动写 `audit_log`，并禁止物理删除。
  - `dialect.py`：MySQL 和 SQLite 两种 upsert 写法、advisory lock。
  - `BulkSynchronizer`：四类分组、按批写入、批量写审计。
  - 各个 repository：采用 keyset 分页；按 ID 批量查询；FULLTEXT 查询（SQLite 上退化为 LIKE）；统计分析用的 DataFrame；查询修改历史。
  - 验收：
    - 同一数据导入两次，第二次是 0 写入；
    - 改动一行，得到 1 次更新和 1 条审计记录；
    - 删除一行，结果是假删除，默认查询看不到；
    - 恢复一行，得到 RESTORE 审计记录；
    - 乐观锁冲突时抛 `ConflictError`；
    - 物理删除会被拒绝。
- **S2.3 vector + graph**（v0.0.5）：
  - vector：
    - `FastEmbedEmbedder`：懒加载，加载时加锁，批量计算；
    - `HashingEmbedder`：确定性实现，测试和离线兜底时用；
    - `CachedEmbedder`：装饰器，缓存查询的 embedding；
    - `QdrantVectorStore`：建 collection 和 payload 索引、增量 upsert、假删除、带过滤的检索。
  - graph：
    - `Neo4jGraphStore`：建约束、按批 MERGE、假删除、关联事故查询、公司画像查询。
  - 验收：
    - Qdrant 在 `:memory:` 模式下通过检索、过滤、幂等性测试；
    - Neo4j 的集成测试在 docker 环境下通过（标记为 integration）。
- **S2.4 llm**（v0.0.6）：
  - strict schema 构建；
  - `OpenAIResponsesClient`：把 openai 的异常转换成自己的错误类型；
  - `StructuredOutputRunner`：两级缓存、single-flight、熔断器、并发限制、网络重试、3 次格式重试并追加纠正提示、每次尝试都写日志；
  - `SqlLLMCallStore`。
  - 验收（全部用 `ScriptedLLMClient`，不联网）：
    - 连续 2 次格式错误后成功：共 3 次尝试，记录 3 条日志；
    - 连续 4 次格式错误：抛 `LLMFormatError`；
    - 被拒绝回答：抛 `LLMRefusalError`；
    - 网络错误时会重试；
    - 熔断器打开后快速失败；
    - 二级缓存命中时不调用 client；
    - 8 个线程并发请求同一个 key，client 只被调用 1 次。
- **S2.5 ml + analytics**（v0.0.7）：
  - 三个候选分类器：LogReg、校准过的 LinearSVC、ComplementNB。
  - `ModelTrainer`：分层 5 折交叉验证，计算 macro-F1 和混淆矩阵。
  - `ModelRegistry`：用 joblib 保存模型，在 `ml_models` 表登记，线程安全地切换当前模型。
  - `IncidentAnalytics`（pandas）：
    - 按年或月统计趋势；
    - 输出 `partial_period_end`，标出 2026 年数据不完整；
    - Top-N 公司；
    - 风险分布；
    - 各年标签覆盖率。
  - 验收：
    - 固定随机种子后结果可复现；
    - 训练数据没变时不重新训练；
    - 输入为空时返回空结果，不抛异常；
    - 参数非法（年份范围起止颠倒、N≤0）时抛 `InputValidationError`。

### M3 业务层 → v0.0.8 – v0.0.10
- **S3.1 services**（v0.0.8）：
  - `DataVersionProvider`；
  - `IncidentService`（详情、搜索、修改历史）；
  - `SimilarIncidentSearch`；
  - `RiskAssessmentService`：组合相似检索、分类器、子领域分布、检查清单、可选的 LLM 摘要（校验引用），保存评估结果，并带缓存；
  - `OrganizationService`；
  - `AnalyticsService`；
  - `knowledge/checklists.yaml`：7 个 MIT 风险领域，每个领域 3 到 5 条检查项，注明参考了 MIT AI Risk Repository。
  - 验收：
    - 评估结果可以复现；
    - 没有 key 时摘要使用确定性模板；
    - 输入的描述为空、太长或不是英文时，返回明确的错误或警告。
- **S3.2 agent + chat**（v0.0.9）：
  - `Tool` 抽象基类和 `ToolRegistry`；
  - 5 个工具：语义检索、事故详情、图谱中的关联事故、公司画像、风险统计；
  - `LLMQueryPlanner` 和 `HeuristicPlanner`；
  - `LLMAnswerComposer` 和 `TemplateAnswerComposer`；
  - `ChatAgent`：并行执行工具，单个工具有超时；
  - `ChatService`：保存会话，删除会话时做假删除。
  - 验收：
    - 计划里出现未知工具或非法参数时，降级处理并记录日志；
    - 回答引用了不存在的编号时触发格式重试；
    - 单个工具超时时，其他证据照常返回；
    - 离线模式能完整回答。
- **S3.3 pipeline**（v0.0.10）：
  - `Stage` 协议；
  - 6 个阶段：acquire、load_relational、index_vectors、sync_graph、train_model、predict_risks；
  - `IngestionPipeline`：加导入锁，按输入指纹跳过已完成的阶段，记录 run，失败后可以续跑。
  - 验收：
    - 连续跑两次，第二次所有阶段都跳过；
    - 中途失败后再跑，从失败的阶段继续；
    - 两个线程同时跑，其中一个得到 `IngestionLockedError`。

### M4 API 与组装 → v0.0.13（实际版本）
- **S4.1 container**：
  - 带锁的懒加载单例；
  - 测试时可以替换组件；
  - `close()` 按依赖的反向顺序释放资源。
- **S4.2 API**：
  - 中间件：request id、访问日志、耗时；
  - 统一的异常处理；
  - 8 组路由：health/ready、incidents、search、assessments、organizations、analytics、models、chat；
  - 参数上限：`limit≤100`、`k≤50`、文本长度≤4000；
  - OpenAPI 文档。
- **S4.3 CLI**：`risk-radar init-db | ingest [--stages] [--force] | serve | doctor`。
- 验收：
  - 用 TestClient 加 SQLite、Qdrant `:memory:` 和各种 Fake，所有路由的正常、边界、错误三类情况都有测试；
  - `/ready` 能反映每个依赖的状态。

### M5 集成验证 → v0.1.0（后端里程碑）
- **S5.1** 用 `docker compose up -d` 启动服务，三个依赖都健康；然后执行 `risk-radar ingest`，导入真实快照。
  - 验收：MySQL、Qdrant、Neo4j 里的数量和快照一致；再跑一次是 0 写入。
- **S5.2** 集成测试：`pytest -m integration` 全部通过。
- **S5.3** 端到端冒烟测试：评估、对话、统计分析接口返回有意义的结果。离线模式要验证；有 `OPENAI_API_KEY` 时还要验证 LLM 模式，以及缓存命中时不产生费用。
- **S5.4** 文档：README 写清楚安装和运行步骤；每个包的 README 是最新的；整体审查一遍（交给 reviewer 子代理）。
- **完成情况（v0.1.0）**：S5.1、S5.2、S5.4 已完成，S5.3 的离线模式已完成。S5.3 中 LLM 模式的真实调用验证还没做，要等 `.env` 里配置了 `OPENAI_API_KEY` 再补测，结果记在 `PROGRESS.md` 的待办里。

### M5.5 接入 MIT 风险缓解措施库 → v0.1.3 – v0.1.5
- **数据**：MIT AI Risk Mitigation Repository，固定快照 2026-10-08，sha256 已在配置里固定，许可 CC BY 4.0。共 2,206 条缓解措施，来自 47 篇文献。每条都标注了 MIT 风险领域（领域编码 1–7 和我们的 7 个领域一一对应，另有 27 条未编码）、实施方（Developer 894、Deployer 723、Governance Actor 403 等）、生命周期阶段、NIST AI RMF 职能和来源文献。
- **S5.5a 契约（v0.1.3，主线）**：`MitigationSettings`、`mitigations` 表（审计、假删除、来源追溯、FULLTEXT 索引）、`MitigationRef` DTO、`mitigations/schema.py`（`MITIGATIONS` 帧规格、`mitigation_point_id` 稳定 id、领域编码映射、署名文本）。
- **S5.5b 导入（v0.1.4，子代理）**：
  - 下载工作簿（固定 URL，校验 sha256，原子写入，已存在且哈希一致就复用）；
  - 用 pandas 读取 Mitigations 和 Documents 两个工作表并清洗；
  - 新增两个 pipeline 阶段：`load_mitigations`（BulkSynchronizer 写入，指纹 = 工作簿哈希 + 清洗版本）和 `index_mitigations`（写入 Qdrant 独立 collection，只重算内容变化的向量）。
  - 验收：重复导入 0 写入；真实工作簿 2,206 行；表头缺列时报 `DataQualityError`。
- **S5.5c 服务和接口（v0.1.5，子代理）**：
  - `MitigationService.recommend`：在排名靠前的风险领域里，按语义相似度挑选措施，默认只看部署方和开发方；
  - 风险评估结果加入有出处的措施，Markdown 报告附 CC BY 署名，LLM 摘要的上下文里带上这些措施；
  - 聊天新增 `mitigation_search` 工具；
  - 新增 `GET /api/v1/mitigations` 接口；
  - 原来手写的检查清单保留，作为每个领域的概要。

### M6 前端 → v0.1.6（设计）、v0.2.0（实现）
- 前端改用 **React**（用户指定，替代原来计划的 Gradio），调用后端 `/api/v1`：风险评估、公司查询、趋势看板（至少 4 个交互式图表）、事故库和措施库、模型说明、聊天侧栏，以及 404、500、503、离线错误页。
- **S6.1 设计（v0.1.6）**：
  - 按 impeccable 的 init 流程写 `PRODUCT.md`（受众、用途、约束）；
  - 写 `design/M6-UX-PLAN.md`：用户场景、路由、交互原则、五个设计库、技术栈、需要后端配合的改动；
  - 做风格实验页 `design/style-lab/`：5 种风格 × 8 套配色，全部使用真实数据；
  - 用户拍板后，再写实现计划。
- **S6.2 起（v0.2.0）**：实现阶段，按拍板的风格把五个库搬进 React，再搭页面；需要的后端改动（见 UX 计划第 6 节）一并完成。
- **S6.3 打磨和安全（v0.2.1，web 1.0.0）**：按顺序做 unslop、make-interfaces-feel-better、web-design-guidelines 三轮打磨；用 security-guidance 做安全审查，再做模拟攻击测试；在手机、iPad、笔记本、超宽屏四种宽度下检查所有页面。前端版本号单独维护，在 `frontend/package.json` 里，交付版本为 1.0.0。

### M8 AI 厂商数据与外部数据源 → v0.3.0 / web 1.5.0
- 设计权威：`design/M8-VENDOR-DATA-PLAN.md`（数据源清单、表结构、导入阶段、接口、页面、整理规则、步骤 S8.0–S8.9）。
- 范围：
  - P0：补全引用，新增 /sources 页面；展示 MIT 因果三维、GMF、CSETv1；加 OECD AIM 交叉链接。
  - P1：法院 AI 幻觉案例、FMTI、FLI、Epoch、MITRE ATLAS、MIT Tracker 严重度。
  - P2：OpenAI、Anthropic、Google、Microsoft、Meta 的四类公开数据：使用 / 经济、威胁报告、自报事故、安全评测目录（透明度统计在审阅时去掉）。
- 架构（用户选定方案 C）：凡是要和事故、评估、检索、聊天、公司实体关联的数据走后端（MySQL + Qdrant）；只用来展示的汇总数据在构建时生成静态 JSON，随前端发布。两条路径共用 `external/` 的 reader；署名只有一份登记表 `knowledge/sources.yaml`。
- 风险评分不变：厂商披露和外部数据都不参与评分，也不进 LLM 摘要。
- 交付：在分支 `m8-vendor-data` 上逐步提交和推送，全部验收后合并 `main`，一次上线；线上数据由本地导出后导入 apps-1。
- 实际交付（分支 v0.2.4–v0.2.26，详见 `PROGRESS.md` 版本日志和 Ruling）：新增 11 张表（事故交叉链接 1,166、事故严重度 1,832、O*NET 活动 2,460 和职业-活动 13,538、厂商使用指标 5,390 + 职业指标 519、公司评级 388、模型 1,103、ATLAS 337 个对象 / 1,302 条关系、厂商披露 285），3 组新向量集合（O*NET、ATLAS 248、披露 285），8 个静态 labs JSON；7 个新接口（`/sources`、`/disclosures`、`/disclosures/stats`、`/atlas/techniques`、`/organizations/{slug}/benchmarks`、`/usage/match`、`/analytics/causal`）和 4 个聊天工具；3 个新页面（`/labs/usage`、`/labs/disclosures`、`/sources`），结果页、事故页、公司页、趋势页、模型页补充了对应区块。整理数据 285 条披露、113 份安全评测文档，抽查报告见 `design/m8-curation-report.md`。回归：银行客服示例 M8 前后 `ranked_risks` 完全一致。

### M9 M8 新界面的可视化升级与质感提升 → web 1.6.0
- 设计权威：`design/M9-UI-POLISH-DESIGN.md`（用户在聊天里确认了范围、方案 A 和每一节）。
- 范围：3 个新页面（`/labs/usage`、`/labs/disclosures`、`/sources`）和老页面里 M8 新加的区块（结果页、公司页、趋势页、事故页）。
- 做法（用户选定方案 A）：
  - 每个新页面开头放一个整屏宽的深色舞台，里面是用真实数据做的新特效：点阵世界地图、案例光点群、数据流向图；
  - 其余图表按同一套质感规则提质感；
  - 老页面的新区块改成小型可视化：ATLAS 攻击链、匹配度圆环、等级圆环、半圆仪表等。
- 新数据：Natural Earth 1:50m（公共领域）在构建时转成点阵 `world-dots.json`；ATLAS 战术顺序 `atlas-tactics.json`。不加新依赖；线上不需要重新导入数据。
- 交付：在分支 `m9-ui-polish` 上按 U0（主线：登记表、配置、静态文件、共用辅助函数）和 U1–U5（各页面，并行）分片，审查后合并 `main`。

## 7. 协作约定（摘要，细节见 `CLAUDE.md`）
- 每个类、每个函数都要有一句英文 docstring。每个包都要有英文的 `README.md`，写明用途、主要类和 `Last updated: vX.Y.Z`。改了代码就要同步更新这些说明。
- 每一步完成后：先运行这一步相关的测试和 ruff，再更新 `PROGRESS.md`，最后 commit，提交信息为 `vX.Y.Z 📌 …`。
- 并行的子代理各自只改分配给自己的目录；共享的契约（M1 的产出）只能由主线修改。
- 密钥只放在 `.env`（已被 git 忽略），代码里和测试里都不能出现真实的 key。

## 8. 风险与对策
| 风险 | 对策 |
|---|---|
| 评分者的环境比较复杂（3 个数据库加 key） | 用 `docker compose up -d` 一条命令启动；没有 key 时走离线模式；单元测试不依赖任何外部服务 |
| 答辩时被问到复杂架构的细节 | 每个包都有 README，配架构图和类图，两个人都要读一遍 |
| LLM 费用 | 两级缓存、reasoning 设为 low、并发上限、熔断器 |
| 报道内容的版权 | 不存、不展示报道正文，只给链接；数据集按 CC BY-SA 4.0 署名 |
| 报道偏差、2026 年数据不完整 | 在统计接口里返回 `partial_period_end` 和标签覆盖率，前端需要标注出来 |
| `openai.lib._pydantic.to_strict_json_schema` 是私有 API | 只在 `llm/schema.py` 一处调用，并有测试；升级 SDK 后如果它变了，测试会失败 |
| 外部数据的许可和署名（M8） | 唯一登记表 `knowledge/sources.yaml` 同时生成接口的 `attribution` 字段和静态的 `sources.json`，测试校验两边一致；厂商报告只存事实、短标题、自己写的摘要和链接 |
| 厂商使用数据口径不同（M8） | 只并排展示，不合成指标，也不和事故数算相关性；每个图注明口径和局限 |
