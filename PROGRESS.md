# 进度看板（PROGRESS）

> 每完成一步：勾选对应项，在「版本日志」追加一行，然后 commit。
> 恢复工作时以本文件 + `git log` 为准，不要凭记忆。

## 当前状态
- **当前版本**：后端 v0.3.28，前端 web 1.7.0，线上同版本（P 系列已于 2026-12-09 上线，合并提交 `main` 5990e4f）
- **当前阶段**：P 系列小改版（结果页 Summary、结果页 Causes、首页风险行情板）已上线
- **下一步**：等用户的新需求；旧服务器的快照和临时 AMI 照原计划一周后删除；上线前的线上库备份在 apps-1 `/var/backups/riskradar-pre-m8-20261208T032536Z.sql.gz`（仅 root 可读），确认无误后可删除；线上 `riskradar.service` 的 `NeedDaemonReload=yes` 早于 M9，未处理

## 步骤清单
| 步骤 | 内容 | 版本 | 状态 | 负责 |
|---|---|---|---|---|
| S0.1 | 仓库骨架 | v0.0.0 | ✅ | 主线 |
| S0.2 | 规划文档 | v0.0.0 | ✅ | 主线 |
| S1.1 | core | v0.0.1 | ✅ | 主线 |
| S1.2 | cache | v0.0.1 | ✅ | 主线 |
| S1.3 | 共享契约（domain / schema / models / protocols） | v0.0.1 | ✅ | 主线 |
| S1.4 | 测试隔离环境（MySQL 测试库、neo4j-test 容器）+ analytics/ml 帧契约 | v0.0.2 | ✅ | 主线 |
| S2.1 | ingestion | v0.0.3 | ✅ | 子代理 IngestionBuilder |
| S2.2 | db | v0.0.4 | ✅ | 子代理 DbBuilder |
| S2.3 | vector + graph | v0.0.5 | ✅ | 子代理 VectorGraphBuilder |
| S2.4 | llm | v0.0.6 | ✅ | 子代理 LlmBuilder |
| S2.5 | ml + analytics | v0.0.7 | ✅ | 子代理 MlAnalyticsBuilder |
| S3.1 | services + checklists | v0.0.8 | ✅ | 子代理 ServicesBuilder |
| S3.3 | pipeline | v0.0.9 | ✅ | 子代理 PipelineBuilder |
| S2.1b | acquire 快速路径（解压清单，跳过重复解压） | v0.0.10 | ✅ | 子代理 IngestionBuilder |
| S3.2 | agent + chat | v0.0.11 | ✅ | 子代理 AgentBuilder |
| R1 | 独立审查修复（12 项） | v0.0.12 | ✅ | 主线 + 7 个子代理 |
| S4.x | container + API + CLI | v0.0.13 | ✅ | 子代理 ApiBuilder |
| S5.x | 集成验证 + 文档 + 第二轮审查修复 | v0.1.0 | ✅ | 主线 + ApiBuilder / AgentBuilder |
| S5.5a | MIT 缓解措施库：契约 | v0.1.3 | ✅ | 主线 |
| S5.5b | MIT 缓解措施库：下载、清洗、导入和向量化 | v0.1.4 | ✅ | 子代理 MitigationIngestBuilder |
| S5.5c | MIT 缓解措施库：推荐服务、评估、聊天工具、API | v0.1.5 | ✅ | 子代理 MitigationServiceBuilder + 主线（性能和真实 LLM 验证） |
| S6.1 | 前端设计：PRODUCT.md、UX 计划、风格实验页（第一轮已否；第二轮选定 A Atlas 并加强；默认配色 Frost Teal） | v0.1.6–v0.1.9 | ✅ | 主线 + 子代理 |
| S6.2 | React 前端（`frontend/`，前端版本号单独维护）：所有页面、聊天侧栏、首次加载进度、健康检测（后端断开时跳到离线页，恢复后自动回到原页面）、错误页；后端 v0.2.0 补齐所需接口 | web 0.1.0 / v0.2.0 | ✅ | 主线 + 子代理 |
| S6.3 | 打磨（unslop、make-interfaces-feel-better、web-design-guidelines）、安全审查（security-guidance）、模拟攻击测试、四种屏幕宽度的整体检查 | web 0.2.0–1.0.0 / v0.2.1 | ✅ | 主线 + 子代理 |
| S7.1 | 上线：三个项目合并到一台新服务器 apps-1（m7i-flex.large，8 GB）；后端用 GitHub Actions 自动部署，前端用 Amplify 自动构建；域名放在 Cloudflare | v0.2.2 / web 1.0.2 | ✅ | 主线 + 子代理 |
| S8.0 | M8 设计（方案 C、数据源清单、表结构、导入阶段、接口、页面、整理规则）和实现计划（总计划 + S8.2–S8.7 分计划） | v0.2.3 | ✅ | 主线 + 7 个子代理 |
| S8.1 | 契约：外部数据源配置、新表、DTO、`PinnedDownloader`、引用登记表、通用导入 / 索引阶段 | v0.2.4 | ✅ | 主线 |
| S8.2 | 事故附加数据：OECD 链接、MIT Tracker 严重度、因果三维 / GMF / CSET 展示、`/analytics/causal` | v0.2.8 | ✅ | 子代理 |
| S8.3 | P1：FMTI、Epoch、FLI、机构对应表；MITRE ATLAS；Charlotin | v0.2.5 | ✅ | 子代理 ×2 |
| S8.4 | 使用数据：O\*NET 参考表和索引；四家厂商的 reader；工作活动匹配阈值校准 | v0.2.7 | ✅ | 子代理 |
| S8.5 | 人工整理：5 家厂商披露、安全评测目录；核对子代理抽样 | v0.2.6（代码）/ v0.2.16（整理） | ✅ | 子代理 ×6 + 核对子代理 |
| S8.6 | 服务、评估集成、接口、报告、聊天工具 | v0.2.15 / v0.2.18 | ✅ | 子代理 + 主线（容器） |
| S8.7 | 静态 JSON 构建 + 前端（/sources、/labs/usage、/labs/disclosures 和现有页面改动） | v0.2.14（S8.7a）/ v0.2.20（S8.7b） | ✅ | 子代理 ×5 |
| S8.8 | 集成验证、浏览器检查、独立审查（3 个 reviewer，复审都通过）、导出导入脚本适配 | v0.2.27 / v0.2.28 | ✅ | 主线 + reviewer ×3 |
| S8.9 | 合并 `main` 上线、线上数据导入、冒烟检查 | v0.3.0 / web 1.5.0 | ✅ | 主线 |
| J1 | 导入阶段接线：10 个 M8 阶段接到导入流程末尾，本地完整导入两次 | v0.2.9 | ✅ | 主线 |
| M9.0 | M9 设计：范围、方案 A（每页一个舞台 + 全面提质感）、3 个舞台、老页面区块、数据和上线方式 | v0.3.1 | ✅ | 主线 |
| M9.U0 | 共用：Natural Earth 登记和下载、`world-dots.json`、`atlas-tactics.json`、zod schema、图表质感辅助函数 | v0.3.3–v0.3.6 | ✅ | 主线 + 子代理 |
| M9.U1 | `/labs/usage`：点阵世界地图舞台、章节轨道、图表提质感 | v0.3.7 / v0.3.11 / v0.3.14 | ✅ | 子代理 |
| M9.U2 | `/labs/disclosures`：案例光点群舞台、气泡矩阵、其余提质感 | v0.3.8 / v0.3.13 / v0.3.15 | ✅ | 子代理 |
| M9.U3 | `/sources`：数据流向图舞台、筛选、搜索、许可证徽章 | v0.3.9 / v0.3.16 / v0.3.18 | ✅ | 子代理 |
| M9.U4 | 结果页、事故页、趋势页的新区块 | v0.3.12 / v0.3.19 / v0.3.20 | ✅ | 子代理 |
| M9.U5 | 公司页：等级圆环、半圆仪表、算力刻度、厂商小时间线 | v0.3.10 / v0.3.17 / v0.3.20 | ✅ | 子代理 |
| M9.9 | 整体审查（整支分支审查 + 一轮修复 + 复审通过）、浏览器检查（1440 / 390 / 减少动态效果 / 帧率）、合并 `main` 上线（web 1.6.0）、线上冒烟检查 | v0.3.21 / v0.3.22 / web 1.6.0 | ✅ | 主线 + reviewer |
| P1 | 结果页 Summary 改版：风险卡片（领域色竖条、事故数、正文里的事故编号原地变成可点标签、两栏或三栏不留孤卡）；"上线前要做的事"编号两栏，措施名作标题、编号缩成小标签 | v0.3.23 | ✅ | 子代理 + 主线 |
| P2 | 结果页 Causes 改版：三张卡片，分段圆环 + 答案列表 + 一句结论 | v0.3.24 | ✅ | 子代理 |
| P3 | 首页风险行情板：深色面板、指数行（滚动数字、走势小折线）、7 类风险热榜（过去 12 个月排名、涨跌、小折线、占比）、深色最新事故行情带；最近检查改成小卡片 | v0.3.25 | ✅ | 子代理 |

## 版本日志
| 版本 | 日期 | 内容 |
|---|---|---|
| v0.0.0 | 2026-12-01 | 初始化仓库：规划文档、gitignore、env 模板、docker compose、pyproject |
| v0.0.1 | 2026-12-01 | core（配置、日志、错误、上下文、重试/熔断/超时/KeyedLock、hashing、clock）、theine 缓存服务、全部共享契约（domain、CleanSnapshot schema、MySQL 模型、vector/graph/llm/ml 协议）；56 个单元测试和 2 个 MySQL 集成测试通过 |
| v0.0.2 | 2026-12-01 | MySQL 参数改为命令行传入（Windows 挂载的 cnf 会被忽略）；新增 `risk_radar_test` 测试库（init 脚本）和 `neo4j-test` 容器（profile test，端口 7688，tmpfs）；集成测试只连隔离资源；新增 analytics 输入帧和 ML 训练帧的列契约；`.env` 改为 LF 换行 |
| v0.0.3 | 2026-12-01 | ingestion：组员的下载脚本改写为 `SnapshotCatalog` / `SnapshotDownloader`（Range 续传、sha256 旁路文件）/ `SnapshotExtractor`（防路径穿越、幂等）/ `SnapshotSource`；`AiidCsvReader`（reports 分块读取、跳过正文）；清洗规则包括 JSON 列表、链式重复、别名、日期、孤儿链接；`CleanSnapshotBuilder`；aiid_mini 测试数据。78 个单元测试和真实快照集成测试通过。真实快照清洗后：incidents 1834、reports 7379、organizations 6035、incident_entities 15514、incident_reports 7057、classifications 2038、duplicates 13 |
| v0.0.4 | 2026-12-01 | db：审计钩子（INSERT/UPDATE 差异/SOFT_DELETE/RESTORE，禁止物理删除）、方言工具（upsert、GET_LOCK 咨询锁、FULLTEXT/LIKE）、`BulkSynchronizer`（按 content_hash 分成四类，每批 1000，批量写审计，重复导入 0 写入）、`SnapshotLoader`、`UnitOfWork`、8 个 repository（keyset 分页、IN 分块、人工标签优先于模型预测）。59 个单元测试和 5 个 MySQL 集成测试通过 |
| v0.0.5 | 2026-12-01 | vector：`HashingEmbedder`（确定性，作为离线兜底）、`FastEmbedEmbedder`（懒加载加锁，bge-small-en-v1.5，384 维）、`CachedEmbedder`、`QdrantVectorStore`（payload 索引、按批 upsert、假删除、带过滤检索）。graph：`Neo4jGraphStore`（唯一约束、`UNWIND … MERGE` 分批写入、按 run_id 做标记-清除式假删除、关联事故加权打分、公司画像）。29 个单元测试和 8 个集成测试（Qdrant 服务、neo4j-test、真实 fastembed）通过 |
| v0.0.6 | 2026-12-01 | llm：`strict_schema_for`（pydantic 转 strict JSON Schema）、`OpenAIResponsesClient`（Responses API、json_schema strict、`store=false`、异常映射）、`StructuredOutputRunner`（L1 theine + L2 MySQL 两级缓存、命中后重新校验、按 key single-flight、熔断、并发信号量、网络重试、格式错误重试 3 次并附纠正提示、每次尝试写 `llm_call_log`）、`SqlLLMCallStore`、`DisabledStructuredOutput`、`build_structured_output`。47 个单元测试通过（全部用 fake，不联网） |
| v0.0.7 | 2026-12-01 | ml：3 个候选分类器（TF-IDF + LogReg / 校准 LinearSVC / ComplementNB）、`ModelTrainer`（分层 5 折交叉验证，macro-F1，混淆矩阵，数据指纹决定版本号）、`SklearnRiskModel`、`ModelRegistry`（joblib 原子写入，`ml_models` 幂等登记，保证只有一个激活模型）、`ActiveModelHolder`（加锁原子替换）。analytics：`IncidentAnalytics`（年/月趋势加 `partial_period_end`、Top-N 公司、风险分布、标签覆盖率、公司时间线）。55 个单元测试通过；修复了一个多线程测试的忙等问题（单元测试总耗时从 200 秒降到 19 秒）。M2 汇合后共 314 个单元测试通过 |
| v0.0.8 | 2026-12-01 | services：`DataVersionProvider`、`IncidentService`、`SimilarIncidentSearch`（校验、缓存、丢弃向量索引里已失效的结果）、`RiskAssessmentService`（相似检索 + 分类器 + 近邻分布按 0.5/0.5 融合排序、检查清单、LLM 摘要并校验引用、失败时退回离线模板、持久化并可复现）、`ReportExporter`（Markdown）、`OrganizationService`（图谱不可用时降级）、`AnalyticsService`。knowledge：`ChecklistProvider` + 7 个 MIT 领域的检查清单。69 个单元测试通过，总计 395 个 |
| v0.0.9 | 2026-12-01 | pipeline：`Stage` 协议、`PipelineContext`（提交后执行的延迟回调）、`IngestionPipeline`（GET_LOCK 导入锁、按输入指纹跳过已完成阶段、记录每次 run、失败后续跑、`only` / `force`）和 6 个阶段（acquire、load_relational、index_vectors（只重算 hash 变化的向量）、sync_graph、train_model（数据指纹相同就不重新训练）、predict_risks）。12 个单元测试和真实快照集成测试通过。真实快照首次运行：load 12.3s、index 3.8s、graph 5.7s、train 7.4s、predict 1.0s；第二次运行除 acquire 外全部跳过 |
| v0.0.10 | 2026-12-01 | acquire 快速路径：解压后写 `.extract-manifest.json`（记录归档 sha256 和各文件大小），下次哈希和文件都匹配时不再解压 124 MB 归档（原来每次导入都要多花 30–40 秒）；`AcquiredSnapshot.archive_url`。96 个 ingestion/pipeline 单元测试通过 |
| v0.0.11 | 2026-12-01 | agent：`ToolRegistry` 和 5 个工具（语义检索、事故详情、图谱关联、公司画像、风险统计）；`LLMQueryPlanner`（运行时生成 `tool` 字段的 Literal，加工具不用改 schema）+ `HeuristicPlanner` 兜底；`LLMAnswerComposer`（校验引用）+ `TemplateAnswerComposer` 兜底；`ChatAgent` 在线程池并行执行工具，共享一个截止时间，超时的工具只产生警告；`ChatService` 持久化会话并支持假删除；`build_chat_service` 工厂。40 个单元测试通过 |
| v0.0.12 | 2026-12-01 | 独立审查修复（12 项，每项都有回归测试）：恢复的事故重新进入向量检索；导入跳过只看该阶段最新一次 run（A→B→A 回滚和半途失败都会重跑）；LLM 超时退回离线摘要；离线兜底结果不进缓存；评估只读一次当前模型；slug 列在 MySQL 用 `utf8mb4_bin` 排序规则；熔断器只统计可重试错误；LLM 并发名额等待有超时；别名文件变化会触发重新导入；训练指纹包含候选模型参数、交叉验证设置和库版本；数据库错误详情和日志不带 SQL 和参数（`hide_parameters=True`）；日志文件按进程分开（api / cli），避免 Windows 上轮转冲突；聊天的用户消息和助手回复在同一事务里写入。单元测试 516 个、集成测试 23 个（一起跑）全部通过 |
| v0.0.13 | 2026-12-01 | `container.py`：组装根，带锁的懒加载单例，`override()` 供测试替换组件，`close()` 按反向顺序释放；图谱或向量库不可用时应用照常启动。FastAPI：request-id 中间件、访问日志、统一错误格式（不泄露内部信息）、`/api/v1` 下 8 组路由（health/ready、incidents、search、assessments + Markdown 报告、organizations、analytics、models、chat）、参数上限。CLI：`risk-radar init-db / ingest / serve / doctor`。55 个单元测试和 API 集成冒烟测试通过 |
| v0.1.0 | 2026-12-01 | **后端里程碑**。真实快照导入应用库：首次约 106 秒（acquire 19s、load 9s、向量 58s（首次需下载 embedding 模型）、图谱 13s、训练 5.5s、预测 0.9s），再次导入除 acquire（0.2s）外全部跳过。分类器对比 macro-F1：LogReg 0.609、LinearSVC 0.584、ComplementNB 0.565（1496 条人工标签）；为 336 个没有标签的事故生成了预测。HTTP 端到端冒烟测试（离线模式）：评估（银行客服聊天机器人示例，返回 BMW 和 Chevrolet 经销商聊天机器人等相似事故）、Markdown 报告、重复请求走缓存约 4ms、趋势接口带 `partial_period_end=2026-11-23`、图谱关联、模型对比、聊天及假删除后返回 404。第二轮审查修复：API 进程定期检查并刷新被 `ingest` 换掉的模型；容器改为每个组件一把锁，Neo4j 连接失败后退避 15 秒；图谱配置错误时降级而不是返回 500；related 接口经 MySQL 过滤已删除事故；API 参数上限和服务层一致；`serve --reload` 的父进程不写日志文件；按命令区分日志文件；所有工具都失败时聊天回答"数据源暂不可用"，而不是"没有找到"。单元测试 525 个、集成测试 23 个全部通过，ruff 无问题 |
| v0.1.1 | 2026-12-01 | S5.3 LLM 模式真实验证（`gpt-6.2-sol`）：评估摘要、聊天规划、聊天回答三类调用都是第一次尝试就通过结构化校验，引用的事故编号都真实存在（例如银行语音诈骗问答引用了 #564、#147）；评估耗时约 13 秒，聊天约 23 秒。缓存：重复的评估请求走一级缓存（约 0.005 秒）；重复的聊天在新会话里走一级缓存（0.04 秒）；重启 API 后聊天走二级 LLM 缓存（0.42 秒，`llm_call_log` 没有新增，`chat_plan` / `chat_answer` 的 `hit_count` 加 1）。这次没有在重启后重测评估；按设计，评估会先复用 `risk_assessments` 里按 input_hash 存好的结果，根本不会调用 LLM，所以 `assessment_summary` 的二级缓存只有单元测试覆盖，没有做真实验证 |
| v0.1.2 | 2026-12-01 | 文档：根 README 新增"数据局限"一节：AIID 的日期多是公开报道的日期，所以趋势里有一部分反映的是媒体关注度；报道偏差和以英文为主；2026 年数据不完整、标签覆盖率低；评估结果不能证明系统安全。修正 v0.1.1 对二级缓存验证范围的描述 |
| v0.1.3 | 2026-12-01 | MIT 缓解措施库契约：`MitigationSettings`（固定 URL 和 sha256）、`mitigations` 表、`MitigationRef`、`mitigations/schema.py`；依赖新增 openpyxl |
| v0.1.4 | 2026-12-01 | MIT 缓解措施库导入：`MitigationWorkbookSource`（固定 sha256 校验，已有就复用，原子写入）、`MitigationReader`（pandas 清洗：402 条缺定义的用"补充信息"补上，82 条完全没有定义的丢弃，24 条未标注领域的保留，领域按编码对应 MIT 标签）、`MitigationRepository`（keyset 分页、FULLTEXT 检索）、`load_mitigations` 和 `index_mitigations` 两个 pipeline 阶段（重复导入 0 写入，只重算内容变化的向量）。真实工作簿 2,206 行，清洗后 2,124 行。`mitigations.name` 加宽到 1024 字符（最长的名称 987 字符）。34 个单元测试和真实数据集成测试通过 |
| v0.1.5 | 2026-12-01 | MIT 缓解措施库接入业务：`MitigationService`（在排名前 3 的风险领域里按语义相似度推荐措施，默认只取部署方、开发方等实施方；带缓存）；评估结果加入 `mitigations` 和 CC BY 署名，Markdown 报告新增"推荐缓解措施"一节，LLM 摘要会引用措施编号；聊天新增 `mitigation_search` 工具（离线规划器遇到 mitigate/prevent/safeguard 等关键词也会调用它，措施数据在 prompt 里单独留出字符预算）；新增 `GET /api/v1/mitigations`；pipeline 增加到 8 个阶段。**真实 LLM 验证中发现的问题**：模型凭自己的记忆引用了 prompt 里没有的事故编号（628、664），连续 3 次格式错误，第 4 次才通过（一次评估 47 秒）。已修复：评估摘要和聊天回答的 JSON Schema 按每次请求动态生成，引用编号和风险领域都限定为 prompt 里出现的枚举值，修复后真实调用都是第一次就通过，评估约 9 秒。**性能**：embedding 按文本长度排序后再分批（每批会补齐到最长文本的长度），512 条措施从 58.9 秒降到 27.3 秒；全部 2,124 条措施向量化从 246 秒降到约 93 秒。单元测试 600 个、集成测试 25 个全部通过 |
| v0.1.6 | 2026-12-01 | M6 前端设计：`PRODUCT.md`（按 impeccable init 的模板：用户、用途、定位、约束、证据、原则、无障碍）；`design/M6-UX-PLAN.md`（8 个用户场景、路由、交互原则、五个设计库、React 技术栈、6 项需要后端配合的改动）；`design/style-lab/`：本地风格实验页，包含颜色、文本、文字样式、组件、动效五个库，5 种风格（A Outlook 由 impeccable 随机指定，B Bulletin 是设计方首选，C Transit 和 D Gate 是随机抽到、评估后认为有竞争力的候选，E Console 是行业常规做法）× 8 套配色（5 浅 3 深），页面有评估、结果、趋势、聊天侧栏、错误页和 System 页；数据全部来自真实 API；图表、图标、提示框定位、二维码四个库放在本地 vendor 目录，可以离线打开；网页图标（7 段环形标志）；引用说明在 `CREDITS.md` |
| v0.1.7 | 2026-12-01 | 风格实验页第二轮。用户对第一轮的意见是：没有科技感，不够高级，看不出数据在流动，也看不出和 AI、风险的关系，要求用动画来体现 AI、风险和数据。改动：新增动画库 `lib/fx/`，包括星图、雷达、数据流、AI 推理过程、事故流、知识图谱、风险场、最新事故条，全部使用真实数据，系统开启"减少动态效果"时只显示静止的完整画面，持续播放的动画都有暂停按钮；新增 `tools/build-incident-map.py`，从 Qdrant 读出 1,832 个事故的真实向量，用 t-SNE 降成二维做星图；新增深色"舞台"颜色角色（`--c-stage*`）；第一轮的 5 种风格换成 3 种：A Atlas（星图）、B Radar（雷达）、C Pipeline（数据流）；参考了 Embedding Atlas、Kaspersky Cybermap、Cloudflare Radar、MIT AI Risk、Linear 和 Stripe；首页的事故数统一为 API 实际返回的 1,832 个（快照里列出 1,834 个），人工标注数为 1,496 |
| v0.1.8 | 2026-12-02 | 用户选定 A Atlas，放弃 B、C（代码留在 git 历史里）。从 C 合并进来流程轨道（每一页都有，评估时随 AI 推理逐步点亮，结果页上可以点击跳转，滚动时当前部分亮起），以及大尺寸知识图谱区（旁边列出最强的关联）；波纹等高线背景铺在星图和事故流下面，强度随最高风险分数变化。新增跨图联动：指向风险类型或事故时，星图、雷达、图谱、列表一起高亮。评估过程到结果页之间镜头连续（新增 galaxy 的 `landed` 选项）；新增 `fx-pause` 事件，叠在一起的动画可以共用一个暂停按钮；`lab.js` 支持每种风格自己设置评估过程持续多久（`workingMs`）。结果页实测每帧约 10 毫秒 |
| v0.1.9 | 2026-12-02 | 按用户要求改为星图自动巡游：用户不能拖动或缩放星图，只能通过左侧面板控制。镜头会依次停在 8 个最相似的事故（显示事故卡片）、你的系统、前 3 种风险的区域，循环播放；指向某一种风险就飞到对应区域，"Now showing"可以点选当前停的位置。星图上新增 7 种风险的区域名称；提示框改成深色舞台样式；标签重叠时用引线错开。新增数据可视化：风险分数拆成两段（模型给的分数、相似事故的比例），依次填满；相似事故改成"年份 × 相似度"散点图，和星图、图谱联动；趋势页新增流线图和"年份 × 风险类型"热力图。图表滚动到眼前才播放入场动画 |
| v0.2.0 | 2026-12-02 | 为前端补齐后端接口：新增 `GET /stats/overview`（事故数、报道数、已标注数、缓解措施数、快照和版本）；新增 `GET /analytics/incident-map`（用 Qdrant 里的事故向量做 t-SNE 星图，坐标 0 到 1，按数据版本缓存，多个请求同时来只算一次，实测第一次约 5 秒、之后约 4 毫秒；向量库不可用时返回 503 `map_unavailable` 并提示稍后重试）；风险排名带 `level`（分数 ≥ 0.25 为 high，≥ 0.12 为 elevated，其余 low，报告和 LLM 摘要也用同一套阈值）；`GET /incidents` 返回符合筛选条件的总数 `total`；公司显示名改用 AIID 原始实体名（从快照里的 `entities.bson` 读取，例如 OpenAI、IBM），已重新导入；聊天会话可以带 `assessment_id`，回答会参考这次检查的结论、主要风险和相似事故；CORS 默认允许 Vite 开发和预览地址，接口统一加 nosniff、no-referrer，JSON 不缓存。`init-db` 会自动补上新增的可空列。 |
| v0.2.1 | 2026-12-02 | 聊天回答里不再出现缓解措施的原始编号（比如 "A0056_Eisenberg2025"），只写措施名称和出处；提示词和模板回答都改了。前端同时交付 web 1.0.0：所有页面做完三轮打磨；安全审查修了 4 个问题（图表提示框里的标题没有转义、`/offline?from=` 的开放重定向、被篡改的会话 id 能拼进 API 路径、重复提交）；修了舞台左侧的黑边、换页后滚动位置不对、手机上版本标签挡住内容等问题。后端单元测试和 ruff 通过；前端类型检查、代码检查、70 个测试、构建通过 |
| v0.2.2 | 2026-12-02 | 上线。后端新增 AI 用量限制：每个 IP 每小时最多 10 次检查、30 条聊天，全站每天最多 500 次 AI 调用；超出后改用基础模板回答，并告诉用户"AI 现在很忙"。新增 `deploy/` 部署工具：服务器初始化、发布脚本（发布后检查健康，失败自动回滚）、数据导出和导入；新增 GitHub Actions 自动部署和 `amplify.yml`。三个项目（gamecut、misescene、Risk Radar）合并到新服务器 apps-1，旧的两台已关机并留了快照。修了一个只在 Linux 上失败的浮点数比较测试 |
| v0.2.3 | 2026-12-07 | M8 设计文档 `design/M8-VENDOR-DATA-PLAN.md`：调研并核实了外部数据源和 5 家 AI 厂商（OpenAI、Anthropic、Google、Microsoft、Meta）公开数据的格式和许可；用户选定方案 C（关联用的数据走后端，只展示的汇总数据用静态 JSON）、案例级整理、MIT Tracker 一次性快照、导航只加一项、一次上线；审阅时去掉了透明度统计。实现计划：总计划 `design/M8-IMPLEMENTATION-PLAN.md`（全局约束、任务图、跨任务契约、S8.1 契约任务的完整代码、J1 接线、S8.8 验证、S8.9 上线；23 个外部文件的 URL 和 sha256 都在 2026-12-07 实测）和 7 份分计划 `design/m8-plans/`（S8.2 事故附加数据 9 个任务、S8.3 评级 / ATLAS / 法院案例 9 个、S8.4 使用数据 12 个、S8.5 人工整理 10 个、S8.6 服务 / 接口 / 聊天 11 个、S8.7a 静态构建 6 个、S8.7b 前端 14 个）。分计划提出的契约修改已并入总计划：`cache_version()`、`Page.next_cursor` 支持字符串、`AI_ROLES` 加 `agent`、匹配阈值 0.65、职业 JSON 的形状、OpenAI 活动数据只有美国。PLAN 新增 M8 一节和两条风险对策。只改了文档，没有改代码 |
| v0.2.4 | 2026-12-07 | M8 契约（S8.1）：MIT 风险子领域 24 个和 `normalize_risk_subdomain`；`domain/external.py` 的 DTO（事故链接 / 评级、因果 / GMF / CSET 标签、厂商披露、ATLAS、使用数据、公司评级）；帧规格支持浮点列；`PinnedDownloader`（固定 sha256 和快照两种模式，每个文件旁写来源记录），缓解措施下载改用它；`ExternalSourcesSettings` 23 个固定文件；11 张新表、帧规格和稳定的向量 id，`UnitOfWork.repo` 公开；通用导入阶段 `ExternalTableStage` 和索引阶段 `IndexCollectionStage`（缓解措施的索引阶段改为它的子类）；人工整理数据的模型和加载器（披露、安全评测、FLI、公司对应表和公司分组、国家别名）及空的初始文件；引用登记表 `sources.yaml`（32 个来源）和 `SourceCatalog`；服务缓存改用 `cache_version()`；容器新增下载器、登记表和三个向量库；导出脚本加上新的 collection 前缀；ingestion 别名加 `deepseek-ai → deepseek`。单元测试全部通过，ruff 通过 |
| v0.2.5 | 2026-12-07 | S8.3 评级、ATLAS、法院案例：FMTI 三版的 reader（各版格式不同，May 2024 的领域归属先查 2023 版再查 2025 版）和评级记录；Epoch 重要模型 reader（多机构时取第一个能对上的公司，超长机构名截断并计数）；`fli_index.yaml` 填入 FLI 四个版本、30 个公司次的等级和分数；`BenchmarkSource`（导入阶段 `load_benchmarks` 用）；`BenchmarkRepository` 按公司家族查评级和模型统计；MITRE ATLAS v6 reader（337 个对象、1,302 条关系）、`AtlasRepository`、`AtlasVectorRows`；Charlotin 法院 AI 幻觉案例 reader（只给静态构建用，不读 Details 列）。用真实样本核对过 ATLAS 和 Charlotin 的数量。本步的单元测试和 ruff 通过 |
| v0.2.6 | 2026-12-07 | S8.5 代码部分：`DisclosureSource`（导入阶段 `load_disclosures` 用，从人工整理的 YAML 生成 `vendor_disclosures` 表，带向量 id 和 MIT 风险领域）、`DisclosureRepository`（按厂商 / 类型 / 风险领域 / 全文筛选，按发布日期加 id 的字符串 cursor 分页，统计各类别数量和自报事故的披露间隔）、`DisclosureVectorRows`（向量文本 = 标题 + 摘要）。测试用自带的整理数据样本，不读正式 YAML。本步单元测试和 ruff 通过；5 家厂商的人工整理还在进行 |
| v0.2.7 | 2026-12-07 | S8.4 使用数据：O\*NET 参考表（GWA / IWA / DWA）和每个职业归一化的 IWA 权重（`OnetSource`，导入阶段 `load_onet`）、IWA 向量（`OnetVectorRows`，`index_onet`）；四家厂商的使用数据 reader（OpenAI Signals 和职业转型表、Microsoft 工作活动和 AI Diffusion、Anthropic Economic Index v4–v6、Google 职业和地区表）和 `UsageSource`（`load_usage`）；`UsageRepository`；`WorkActivityMatcher`（任务文本匹配 IWA，阈值 0.65）；`geo_aliases.yaml` 补全国家别名；校准脚本 `tools/calibrate_work_activities.py`（用本地 bge-small 实测：无关文本零命中的最小阈值 0.64，加 0.01 得 0.65，和默认值一致）。用真实 O\*NET 和 Microsoft 文件核对：GWA 41、IWA 332、DWA 2,087，职业-活动 13,538 行，丢弃权重为 0 的 160 对。本步单元测试和 ruff 通过 |
| v0.2.8 | 2026-12-07 | S8.2 事故附加数据：`OecdLinksSource`（导入阶段 `load_incident_links`，AIID 官方的 OECD 对应表，只存链接）、`MitTrackerSource`（`load_incident_ratings`，MIT AI Incident Tracker 列表快照里的最高严重度、LLM 子领域、AI 系统名）；因果三维 / GMF / CSET 标签的整理（只用已发布的分类）；`IncidentExtrasRepository`；事故详情带上链接、评级和标签，相似事故带严重度（只作参考，不进评分）；新接口 `/analytics/causal`（因果三维的交叉统计）；给 MIT 的说明邮件草稿 `design/m8-mit-tracker-email.md`。用真实文件核对：OECD 链接 1,166 条、MIT 评级 1,857 条，无质量问题。本步单元测试和 ruff 通过 |
| v0.2.9 | 2026-12-07 | J1 导入阶段接线：`Container.pipeline` 在原有 8 个阶段后按顺序接上 10 个 M8 阶段（`load_incident_links`、`load_incident_ratings`、`load_onet`、`index_onet`、`load_usage`、`load_benchmarks`、`load_atlas`、`index_atlas`、`load_disclosures`、`index_disclosures`）；事故附加数据只保留现存事故（新私有方法 `_active_incident_ids`）。本地完整导入（Docker 卡死后重启了 Docker Desktop）：第一次 87 秒，新阶段写入 OECD 链接 1,166、MIT 评级 1,832（重复和不存在的事故已丢弃）、O\*NET 活动 2,460、职业-活动 13,538、使用指标 5,390（Anthropic 3,250、OpenAI 1,148、Microsoft 992）、职业大类指标 519、评级 388（FLI 240、FMTI 148）、Epoch 模型 1,103、ATLAS 对象 337 / 关系 1,302、披露 251；向量 ATLAS 248、披露 251。耗时最长的是 `load_usage` 26.9 秒、`index_atlas` 17.4 秒、`index_disclosures` 13.7 秒。第二次 23 秒：除 `acquire` 外全部跳过，只有 `load_disclosures` / `index_disclosures` 因为两次之间 Meta 的整理文件写入了 34 条而重跑（只写了这 34 条）。全部单元测试和 ruff 通过 |
| v0.2.10 | 2026-12-07 | S8.5 代码审查后补测试：披露列表在同一发布日期内部翻页（去掉 cursor 的同日比较条件时这个测试会失败）；空表时的统计结果。本步测试和 ruff 通过 |
| v0.2.11 | 2026-12-07 | S8.3 审查后修复：ATLAS 子技术的向量哈希加上显示名（"父技术: 子技术"），父技术改名或换父级时子技术会重新嵌入；FMTI / FLI / Epoch、ATLAS、Charlotin 的数据修复和丢弃都在 WARNING 级别记一条日志（ATLAS 有意不存的 `sequences` 除外）；补上 FMTI / Epoch / ATLAS 几条质量规则和 `model_stats` 空白 slug 的测试；`external/README.md` 补齐 benchmarks、atlas、legal、disclosures 四个子包。本步测试和 ruff 通过 |
| v0.2.12 | 2026-12-07 | S8.4 审查后加固：OpenAI 季度起始日不是 1/4/7/10 月 1 日的行丢弃并计数（原来 11、12 月会直接让 `load_usage` 报错）；Anthropic 职业大类指标缺结束日期的行丢弃并计数；补 Google 缺列、使用指标软删除两组测试；`external/usage/README.md` 写入真实行数（活动 5,390、职业大类 519）。另补 S8.3 复审的两处文档（`db/README.md` 的 ATLAS 向量哈希、ATLAS 版本不符时的日志）。本步测试和 ruff 通过 |
| v0.2.13 | 2026-12-07 | S8.2 审查后修复：OECD 链接和 MIT 评级两个导入阶段的指纹加上现存事故 id 的哈希（原来 AIID 快照更新、事故集合变了也不会重跑，新事故拿不到链接和严重度）；`POST /search/similar` 结果里有 MIT 严重度时返回 `source_ids: ["mit_tracker"]`；`/analytics/causal` 返回 `source_ids: ["aiid", "mit_risk_repository"]`（两处都是新增的带默认值字段，旧前端不受影响）；去掉重复的常量和测试里没用的常量。本步测试和 ruff 通过 |
| v0.2.14 | 2026-12-07 | S8.7a 静态 JSON：`external/static/`（确定性格式、5 个使用数据文件、法院案例、来源登记表、安全评测目录的汇总）和 `tools/build_vendor_static.py`（`--check` 比较已提交的文件），生成 `frontend/public/data/labs/` 下 8 个文件，共 189 KB（地区 75 KB 最大）；前端 `src/data/labsSchemas.ts`（zod schema、类型、`fetchLabsFile`）和测试。真实数据暴露两个问题并已修：法院案例的最后判决日期是带时间的 datetime，缺失的判决结果被计成 `"<NA>"`（531 件，现计为 "Not stated"）。另：相似事故接口的 `source_ids` 改用登记表 id 常量（S8.2 复审的小问题）。本步 Python 测试、ruff、vitest、tsc、oxlint 通过 |
| v0.2.15 | 2026-12-07 | S8.6 前半（任务 1–8）：4 个新服务 `UsageService`（任务文本 → 匹配的工作活动、各厂商指标、相关职业大类）、`DisclosureService`（筛选分页、总数、语义相似、统计）、`AtlasService`（文本 → ATLAS 技术及战术、缓解措施）、`BenchmarkService`（公司 → FMTI / FLI 评级和 Epoch 模型统计，按公司家族查）；风险评估新增 5 个字段（因果三维比例、使用情况、ATLAS 技术、厂商披露的相似案例、外部署名），都可选、失败只加警告，评分和 LLM 摘要不变；Markdown 报告新增 3 节；容器接上 5 个新组件、评估注入、报告用来源登记表，缓存命名空间加 5 个。本步服务、聊天、容器测试和全量 ruff 通过 |
| v0.2.16 | 2026-12-07 | S8.5 人工整理：5 家厂商的披露共 285 条（OpenAI 88、Anthropic 63、Google 71、Microsoft 29、Meta 34；威胁案例 247、自报事故 35、通告 3），安全评测文档 113 份（OpenAI 51、Anthropic 29、Google 33）。核对：207 个链接里 196 个返回 200，11 个（Meta 报告页、GitHub 限流）手动打开确认，没有死链；按固定种子各抽 10% 对照原文核对，Anthropic、Google、Microsoft 第一轮不合格（摘要超出原文、去掉了原文的"疑似"、只有月份的日期写成了 1 日、标题不是原文的名字），整份返工后重抽合格（Anthropic 返工两轮）。合计比设计估计的 150–250 条多，原因见整理报告。整理报告 `design/m8-curation-report.md`；`sources.yaml` 里 6 个来源的版本说明按实际收录范围更新，静态 JSON 随之重新生成。本步 knowledge 测试、静态 JSON 测试和 `--check` 通过 |
| v0.2.17 | 2026-12-07 | S8.7a 审查后修复：新增 `build_catalog_files`，测试直接用登记表和整理数据重建 `sources.json`、`safety-cards.json` 并逐字节比较（原来只比 `sources.yaml` 的哈希，`safety_cards.yaml` 改了也发现不了；v0.2.14 那次提交的 `safety-cards.json` 就是用未提交的 YAML 生成的，v0.2.16 已一起提交）；Anthropic 的国家指数和职业大类份额只取最新月份，缺的值留空，不再用旧月份补。重新生成后 8 个文件字节不变。本步测试、`--check`、vitest 通过 |
| v0.2.18 | 2026-12-07 | S8.6 后半（任务 9–11）：6 个新接口 `GET /sources`、`POST /usage/match`、`GET /disclosures`、`GET /disclosures/stats`、`GET /atlas/techniques`、`GET /organizations/{slug}/benchmarks`（都带署名）；4 个聊天工具（AI 使用情况、厂商披露、ATLAS 技术、公司评级），规划器按关键词加上，离线回答列出各类数据和署名，回答 prompt 写明这些不是事故、不能当事故 id 引用；容器把 4 个服务和来源登记表传给聊天；导出 `design/openapi-v0.3.0.json`，前端 schema 改读它并重新生成。本步 API、聊天、服务、容器测试 346 个通过，ruff、前端 typecheck / lint / test 通过 |
| v0.2.19 | 2026-12-07 | S8.6 前半审查后加固：评估时外部数据（使用情况 / ATLAS / 厂商披露）查询失败的结果照常保存、能按 id 打开，但不进缓存、同样的输入下次会重新计算（原来一次临时故障会被复用到数据版本更新）；摘要 prompt 的测试改为逐字节比较有无外部服务两次的 prompt；README 写明 `causal_mix` 存进 MySQL 后键的顺序会变，前端要自己按比例排序；ATLAS 不触发的测试先断言前提。另修静态 JSON 测试的模块说明。本步服务、接口、静态 JSON 测试 271 个通过，ruff 通过 |
| v0.2.20 | 2026-12-07 | S8.7b 前端：导航加 "AI labs"，页脚链接到 `/sources`；新页面 `/labs/usage`（6 部分：活动分布、自动化 / 辅助、工作占比、地区表、职业热力表、方法说明，OpenAI 标明是美国用户）、`/labs/disclosures`（时间线、厂商 × 类别热力图、自报事故披露间隔、安全评测文档、案例表，筛选写在 URL 里）、`/sources`（读静态登记表，可复制 BibTeX）；公司页加评级区（按被评实体分开）和厂商披露区；事故页加 MIT 严重度（标 "AI-rated"、仅供参考）、OECD 链接、因果 / GMF / CSET 标签；结果页加相似事故的原因比例、AI 使用情况、ATLAS 技术（链接到 ATLAS 技术页）、厂商披露的相似案例和外部数据署名；趋势页加原因随时间的变化和法院 AI 幻觉判决图；模型页的数据来源改为从登记表生成。共用：厂商固定颜色、图表末点标注、路由标签栏、数组查询参数、新的 hook。本步前端 typecheck、lint、test（142 个）、build 通过 |
| v0.2.21 | 2026-12-07 | S8.6 后半审查后修复：4 个外部数据聊天工具改成精简结果（使用情况每个活动只留各厂商最新一版的少数指标；公司评级只留每个来源最新一版的总分 / 总等级，按被评实体分开；披露只留标题、厂商、类型、日期和截短的摘要），原来在真实数据上 ai_usage 有 2.5 万字符、远超 prompt 里 3,000 字符的工具数据额度，LLM 看不到数据和署名；署名单独放进 prompt 的 `attribution` 字段，永不截断；工具数据额度按工具分配，小的先给足、剩下的分给大的，多个工具同时出现也都留有数据。启发式规划器追加工具时始终保留第一个基础动作（点名的事故或语义检索）。公司名识别跳过 "AI" 这类泛词，离线回答的评级最多 5 行。本步聊天、接口、容器测试 185 个通过，ruff 通过 |
| v0.2.22 | 2026-12-07 | S8.7b 浏览器检查和审查后修复：使用数据页 Google 算作有使用数据的厂商（4 家）、Anthropic 柱子按来源和月份标注、百分比坐标轴统一 0/25/50/75/100、国家表在自己的卡片里横向滚动（手机上页面不再变宽到 690px）、OpenAI 排名带季度、Google 职业带大类名、OpenAI 职业前景数字不再重叠、活动图明确用 Claude.ai 数据、职业前景改引 `openai_jobs`；披露页时间线加厂商名、热力图列名对齐且深色格子用浅色数字、披露间隔图按月标注并加署名、安全评测文档默认显示 12 份可展开、案例表显示 AI 角色和场景、署名合并所有已加载页、加载更多失败有提示、清空关键词不再回填；公司页 FMTI 数值不换行、领域分标明是指标数、署名只列这家公司用到的来源、加载中不显示 0；结果页 AI 使用情况只取每个数据集最新一期并标明指标名和 "US ChatGPT users"；趋势页原因随时间的图跟随年份筛选、连续年份、加署名，法院判决图最后一个月标 "(so far)"、AIID 误导信息用第二个坐标轴；模型页和各新页面的加载失败用统一的错误提示。本步前端 typecheck、lint、test（157 个）、build 通过 |
| v0.2.23 | 2026-12-07 | S8.6 复审后修复：缓解措施工具的署名原来是一个字符串，被新的署名字段逐字拆成 39 个字符，现在是一行；聊天里的 AI 使用情况每个活动对每家厂商各留一个最新指标（Anthropic 优先 Claude.ai），值带单位，署名只列实际出现的厂商（原来四家都署名但只显示 Anthropic）。集成测试的两处旧断言按 M8 更新：组织别名多了 deepseek-ai（4 个），带二进制排序规则的 slug 列多了 3 张新表的 `organization_slug`。本步聊天、接口、容器测试 187 个，集成测试 25 个通过，ruff 通过 |
| v0.2.24 | 2026-12-07 | S8.6 第三轮修复：聊天里的 AI 使用情况原来每家厂商取按字母排第一的指标，Anthropic 显示的是自主程度分、Microsoft 显示的是任务完成率，和 OpenAI 的使用占比放在一起像是 Copilot 用得多 250 倍；现在每家明确取"使用占比"指标（OpenAI `share_of_work_messages`、Anthropic `pct`、Microsoft `share_user`），没有的才退回第一个，值带单位，分数不会被当成百分比。为了单位能放进 3,000 字符的工具数据额度，只留最匹配的 4 个工作活动（原来 5 个）。本步聊天、接口、容器测试 187 个通过，ruff 通过 |
| v0.2.25 | 2026-12-07 | S8.7b 复审后修复：结果页 Microsoft 的使用指标原来显示原始字段名，现在叫 share of use / completion rate / impact scope，Anthropic 自主程度显示为 "autonomy score 2.53"（不带 %），每家先列使用占比；使用数据页手机上 Anthropic 自动化图的横轴改短标签（"C.ai / Nov 25"）不再重叠，工作占比表和提示按月份标注（原来两行同一个发布日期），sources.json 加载失败只弹一个提示（原来五个）；披露页案例表的署名只来自表格已加载的页（原来筛选 Meta 仍署名五家），删掉重复的合并函数；法院判决图 "(so far)" 按数据最后判决日期判断（不随今天日期变），刻度对齐放到右侧坐标轴，左侧判决数保持整数刻度。浏览器在 1440 检查了结果页和趋势页，在 390 检查了三个新页面（页面宽度都是 390）。本步前端 typecheck、lint、test（157 个）、build 通过 |
| v0.2.26 | 2026-12-07 | S8.6、S8.7b 审查通过后的小修：聊天里很小的使用占比原来按 4 位小数四舍五入成 0（本地数据里 Microsoft 59 个、OpenAI 42 个），现在保留 3 位有效数字；使用数据页 Anthropic 自动化表格按 "Apr 2026 · Claude.ai" 标注，手机上横轴分三行（来源 / 月 / 年），不再挤在一起；结果页测试改用接口真实的单位（Microsoft 是 0–1 的 share），去掉用不到的职业指标名。本步聊天、接口、容器测试 188 个，前端 typecheck、lint、test（157 个）、build 通过；390 宽度浏览器检查过新横轴 |
| v0.2.27 | 2026-12-07 | S8.8 整体审查后修复（数据、服务、前端三个 reviewer 共 13 个 Important）：厂商披露和 ATLAS 的相似度阈值原来 0.55，低于嵌入模型的噪声，无关描述（天气预报、配送机器人）也会配上 5 条"相似"案例，用真实集合校准后改为 0.66 / 0.65；AI 写的聊天回答漏掉的署名行现在由程序补上；Markdown 报告的使用数据改用和聊天同一个选取规则（每家最新一期的使用占比，按月份和数据集标注）；评估里三个外部查询并行、共用 30 秒期限，超时算查询失败、不缓存；保存的评估只留最新一期使用指标；事故详情、相似检索、因果分析三个接口补上署名文字。Anthropic v4/v5 的自动化比例改成和 v6 相同的口径（不含无法分类的对话，两者和为 100）；Microsoft Working with AI 标明只含美国 Bing Copilot 用户；OpenAI 工作占比是全球数据、国家排名是人均排名，文案改正；FMTI 的 "Stability" 和 "Stability AI" 合并成一个被评实体。署名：改动过的 CC BY 数据在署名里写明 "adapted by AI Risk Radar"，网站页脚和 /sources 加统一说明，/sources 每张卡片显示完整署名（含 O*NET 商标声明），Anthropic 经济指数的许可链接指向发布说明；AIID–OECD 对应表注明 Apache 2.0。前端：法院判决图的 AIID 线在人工标注截止后停止（原来补 0），原因随时间的图把 2026 标为 "(so far)"，只有 MIT 严重度的事故页也显示来源，Microsoft 公司页显示 AI Diffusion 使用数据，FLI / FMTI 评级链接到报告，静态 JSON 去掉从不显示的字段（189 KB → 149 KB），`/data/**` 加 `Cache-Control: no-cache`。导入阶段有修复或丢弃数据时记一条 WARNING；导出脚本缺任何一组向量集合就报错。本步单元测试 1,049 个、ruff、`build_vendor_static.py --check`、前端 typecheck、lint、test（166 个）、build 通过；本地重新导入（usage、benchmarks 两个阶段重跑）；浏览器检查了 /sources、事故页、两个公司页、趋势页、使用数据页、结果页（1440）和三个新页面（390） |
| v0.2.28 | 2026-12-07 | S8.8 复审（3 个 reviewer 都通过）后的小修：报告里很小的使用占比原来显示 0.0%，改为 3 位有效数字；评估的外部查询期限必须大于 0；公司页 FMTI 各版本的报告链接相同时只显示一个，只有 Microsoft 的公司页才下载国家使用数据；使用数据页 Microsoft 卡片两行分别写明 "US Bing Copilot users (Working with AI)" 和 "Countries (AI Diffusion)"；法院判决图最后一个月的 "(so far)" 标注加底色、画在柱子和折线上面（手机上原来被挡住一位数字）；ATLAS README 说明导入阶段的统一 WARNING。本地导出 `riskradar-data-20261207T233030Z.tar`（107 MB）里有 onet__ / atlas__ / disclosures__ 三组快照和 11 张新表。本步聊天、服务、接口、容器测试 368 个，ruff，前端 typecheck、lint、test（168 个）、build 通过；浏览器 1440 / 390 检查了趋势页法院判决图，1440 检查了公司页和使用数据页 |
| v0.3.0 | 2026-12-07 | M8 里程碑：AI 厂商数据与外部数据源（P0 + P1 + P2）。版本号改为 0.3.0、前端 1.5.0；`design/openapi-v0.3.0.json` 用同一命令重新导出（`info.version` 为 0.3.0），前端 schema 重新生成（无变化）。另外加入用户在工作区的趋势页改动：手机上每年事故数图的峰值标注靠近右边时右对齐，不再显示 "(so far)" 标注。本步接口和容器测试 95 个，前端 typecheck、test（168 个）、build 通过；合并前单元测试 1,052 个、集成测试 25 个通过 |
| v0.3.0（上线） | 2026-12-08 | S8.9：`m8-vendor-data` 用 `--no-ff` 合并进 `main`（10413e9，合并后的代码和测试过的分支完全一致），GitHub Actions 部署后端 0.3.0 成功，Amplify 构建 web 1.5.0。导入前先在 apps-1 用 mysqldump 备份了线上库；然后用 `import-data.sh` 导入本地导出的数据（MySQL 整库、5 组 Qdrant 集合、Neo4j、模型文件）。线上独有的 1 个聊天会话（4 条消息）用户表示补不补都可以，没有补回，它留在备份里。冒烟检查：`/ready` 全部正常，data_version 和本地一致；`/sources` 返回 32 个来源，`/disclosures` 共 285 条，`/organizations/openai/benchmarks` 返回 44 条评级，`/atlas/techniques`、`/usage/match` 有数据；两次完整评估成功（银行客服示例：ATLAS 4 条、厂商披露 5 条、使用情况 2 个活动、AI 摘要正常）；浏览器在 1440 打开 /labs/usage、/labs/disclosures、/sources 和结果页，显示 "Web 1.5.0 · API 0.3.0"。实测线上 `/data/**` 的响应头是 `max-age=0`，不是 `amplify.yml` 写的 `no-cache`，但浏览器同样每次重新验证，文档已按实测改正 |
| v0.3.1 | 2026-12-08 | M9 设计：M8 新界面的可视化升级与质感提升。用户确认的范围是 3 个新页面加老页面里的新区块，方案是 A（每页一个深色舞台 + 全面提质感）；3 个舞台分别是点阵世界地图、案例光点群、数据流向图；老页面的区块改成攻击链、匹配度圆环、等级圆环、半圆仪表等小型可视化；新数据是 Natural Earth 点阵和 ATLAS 战术顺序。设计见 `design/M9-UI-POLISH-DESIGN.md`，只改了文档 |
| v0.3.2 | 2026-12-08 | M9 实施计划 `design/M9-IMPLEMENTATION-PLAN.md`：全局约束、文件归属、8 个共用接口（两份静态文件的格式、前端 schema、图表辅助函数、舞台外框、小型仪表、披露类型图形、特效约定）和 U0 / U0b / U1–U5 / M9.9 的步骤。设计文档改为用 Natural Earth 的 Map Units（Countries 把法国海外省并进法国，7 个有数据的地区找不到；Map Units 只缺 Gibraltar），战术顺序改为从 `relationships["ATLAS-matrix"]["sequences"]` 读。只改了文档 |
| v0.3.3 | 2026-12-08 | M9 U0 数据部分：外部来源配置加 Natural Earth 1:50m Admin 0 Map Units v5.1.1（固定 sha256），来源登记表加 `natural_earth`（公共领域，"Made with Natural Earth."），共 33 个来源；静态构建新增 `world-dots.json`（1.5° 点阵，159 个国家有格子，88 个小国家用标注点，GI 来自补点表，南纬 60° 以南的点不画，代码为 -99 的单元最后处理，真实国家优先拿格子；Cyprus 唯一一个格子中心落在北塞浦路斯，所以它用标注点）和 `atlas-tactics.json`（16 个战术，按矩阵顺序），usage-geography 里的 223 个国家都在地图上，缺了会报错停止构建；全部 labs 文件重新生成（共 190,661 字节；`sources.json` 多了 natural_earth 一条，其余 7 份只有 `registry_sha256` 变了）。本步静态构建、配置、登记表测试 111 个，ruff，`--check` 通过 |
| v0.3.4 | 2026-12-08 | M9 U0 前端共用部分：舞台外框 `LabsStage`（标题和说明在左上、特效区、右侧面板、胶囊、底部统计，样式沿用趋势页舞台）；SVG 小仪表 `Ring`、`HalfGauge`、`DotScale`、`SplitBar`；披露类型图形 `glyphs.ts`；图表质感辅助函数（渐变圆角柱、悬停发光、渐变面积、终点光点、深色提示框、一次性入场）；`world-dots.json` 和 `atlas-tactics.json` 的 zod schema（已提交的文件能解析，格子都在范围内，223 个国家都找得到）；`company.*` 的 29 条界面文字原样移到 `i18n/areas/company.ts`。和计划的两处不同：仪表的几何函数文件叫 `gaugeGeometry.ts`（Windows 上 `gauges.ts` 和 `Gauges.tsx` 被当成同一个文件），统计数字的格式用 NumberFlow 自己的 `Format` 类型。本步前端 typecheck、lint、test（185 个）通过 |
| v0.3.5 | 2026-12-08 | M9 U0 审查后修复：小仪表的样式原来写在舞台的 CSS 里，没有舞台的页面（结果页、公司页）会显示错位，现在 `Gauges.tsx` 自己加载 `gauge-styles.css`；舞台内部改成纵向弹性布局，不传胶囊、统计或说明时不再错行；整屏宽改用百分比负外边距，放进 `.rr-page` 网格时不再把整页撑宽（1440 和 390 下页面宽度都等于视口宽度）；统计数字载入时从 0 滚到实际值（减少动态效果时直接显示）；图表辅助函数改用共用的 `reduced()`，深色提示框保留等宽数字和阴影，终点光点不会被 ECharts 抽样掉；手机上胶囊的焦点框不再被裁掉；分段条改成 HTML 条，圆角不再被拉伸；面板标题层级跟随舞台。外部数据包 README 改成 10 份静态文件、24 个固定文件（21 个固定 sha256）。本步前端 typecheck、lint、test（216 个）通过 |
| v0.3.6 | 2026-12-08 | M9 U0 第二轮修复：统计数字在页面设了"减少动态效果"（`data-motion="reduced"`）时也直接显示，不再从 0 滚动；测试环境统一提供 `matchMedia` 的替身，用到 `reveal()` 或统计栏的测试不用各自再写。本步前端 typecheck、lint、test（218 个）通过 |
| v0.3.7 | 2026-12-08 | M9 U1 `/labs/usage`：页首换成深色舞台，点阵世界地图（Equal Earth 投影，约 7,500 个光点）按所选指标发光：Microsoft 的 AI 使用率（可选时期，可从 2025 上半年播放到 2026 年第二季度）、Anthropic 使用指数、Google 工作占比、OpenAI 人均排名（只比最新一季）；右侧前 10 名面板，指向时地图上对应国家亮起（小国家加定位圈），点击跳到国家表的这一行；载入时从西向东扫亮一次；键盘 ←/→ 切换国家、Enter 跳转；底部统计数字滚动显示；舞台下面加章节轨道，滚动时当前章节亮起；页面图表套用共用的质感辅助函数。本步 `fx/geo`、`features/usage` 测试 33 个（新加 14 个，先失败后通过），lint 通过 |
| v0.3.8 | 2026-12-08 | M9 U2 `/labs/disclosures`：页首换成深色舞台，285 个案例按发布时间排进 5 家厂商的轨道（蜂群排布不重叠，同一天太多的案例叠在一列并标出总数），形状表示类型，载入时按发布顺序落进轨道一次；7 个风险领域胶囊联动高亮；指向显示标题、日期、类型和领域，点击在案例表上方打开"所选案例"面板；键盘 ←/→、Enter、Esc；底部统计（案例数、厂商数、月数）。"厂商 × 类别"热力图换成发光的气泡矩阵（面积正比于数量），披露间隔图加中间一半间隔的半透明带，安全评测卡片加厂商色条和统一标签，案例表的类型列用 SVG 图形。桌面舞台高 680（同一天最多 41 个案例，需要更高的轨道）。本步前端 typecheck、lint、test（218 个）通过 |
| v0.3.9 | 2026-12-08 | M9 U3 `/sources`：页首换成深色舞台，数据流向图左边是按 11 个类别分组的 33 个来源，右边是 6 个功能区（评估、趋势、公司、AI labs、事故库和缓解措施库、聊天），流带上有光点流动，载入时从左向右长出一次；指向来源高亮它的流带，右侧面板显示名称、许可证和署名，指向功能区高亮所有流进它的来源，点击来源跳到对应卡片；手机上改成纵向；底部统计（33 个来源、11 个类别、7 种许可证）；舞台下面有同一份数据的表格、类别筛选、搜索（名称、提供方、用途）和许可证徽章，宽屏 3 栏。来源到功能区的对应写在 `sourceAreas.ts`，测试保证登记表里每个来源都有对应。本步前端 typecheck、lint、test（224 个）通过 |
| v0.3.10 | 2026-12-08 | M9 U5 公司页：FLI 评分改成圆环（大字母，按 F 到 A+ 的位置填充），各领域评分是从中性色到主题色的小块，不用红色；FMTI 每个被评对象一个 0–100 半圆仪表，加历次版本的小折线（只有一版时不画），领域分用渐变条；Epoch 的模型数量滚动显示，最大训练算力标在 10²⁰–10²⁷ 的刻度上；5 家厂商页新增"披露案例时间线"（按月排列，指向或键盘聚焦显示标题，有自己的加载和重试状态）。和计划不同：FMTI 的领域条用 CSS 仿 `labsBar` 的样子（不是 ECharts 图）；评分小块用主题色混色，不用 `--v-ramp-*`（色阶第 3–5 级颜色很深，小块上的文字得换成浅色，一排小块深浅文字混在一起）。本步公司相关测试 39 个（新加 20 个，先失败后通过），typecheck、lint 通过 |
| v0.3.11 | 2026-12-08 | M9 U1 审查后修复：章节轨道跟着页头一起收起，滚动后页头和轨道之间不再露出页面内容；没有使用数据的地图单元（朝鲜、斯瓦尔巴、福克兰、梵蒂冈等）不再响应指向和点击，罗马附近指向时显示意大利，点击它们也不会清掉国家搜索；地图等两份数据都到了才挂载；键盘焦点离开地图时前 10 名的高亮也会清掉；章节跳转的落点不再偏低；手机上地图区域按地图比例（约 2:1）显示，不再上下留大片空白。共用部分：舞台里的提示框改成深色（`.labs-stage .fx-tip`），三个新页面的特效提示框一起生效；图表提示框的标题改成跟随文字颜色，深色提示框上也看得清。本步 `fx`、`features/usage`、`features/labs` 测试 66 个通过，lint 通过 |
| v0.3.12 | 2026-12-08 | M9 U4 结果页、事故页和趋势页的 M8 区块：结果页的 MITRE ATLAS 区块改成深色的"攻击链"，16 个战术按 ATLAS 矩阵顺序排成一条链，匹配到的战术发光并标出技术数，指向战术时对应的技术行亮起（手机上改成 4 × 4 网格）；厂商披露的相似案例卡片加相似度圆环和类型图形；使用数据和原因条套用共用的质感样式；事故页的严重程度改成小格子；趋势页的原因图和法律图套用渐变柱、发光和终点光点。本步前端 typecheck、lint、test（233 个）通过 |
| v0.3.13 | 2026-12-08 | M9 U2 审查后修复：同一厂商同一天叠在一起的案例（最多 41 个）现在也能指向和点击：提示框显示"{n} 个案例"和前 3 个标题，点击打开这一天的案例清单，再点其中一条打开该案例；领域胶囊去掉了彩色圆点（舞台上颜色只代表厂商）；Esc 同时取消固定的领域；同一个案例再点一次也会重新滚动并聚焦；手机上披露间隔图的"中间一半"标签移到图下说明里，不再盖住数据点。本步 `features/disclosures` 测试 40 个通过，typecheck、lint 通过 |
| v0.3.14 | 2026-12-08 | M9 U1 第二轮修复：手机上地图区域在数据载入前后都是 176 px 高，载入时下面的内容不再跳动；页面设了"减少动态效果"时章节轨道的位置变化也不再有动画。本步 lint 通过，390 下检查过 |
| v0.3.15 | 2026-12-08 | M9 U2 第二轮修复：只有真正放不下、叠在一起的那一天才按"一叠"显示；同一天有几个案例但都排得开时，每个案例仍显示自己的标题、类型和领域，点一下直接打开。决策记录补上 U1、U2、U4、U5 和舞台深色提示框的 Ruling。本步 `features/disclosures` 测试 40 个通过，typecheck、lint 通过 |
| v0.3.16 | 2026-12-08 | M9 U3 审查后修复：来源到功能区的对应按网站实际显示的数据重新核对（聊天实际用到 18 个来源，公司页 16 个；事故地图归评估和公司页，向量模型归评估和聊天；三个参考资料来源只按登记表的用途归到趋势，网站上不显示）；手机上第一次点来源显示名称和面板，再点一次才跳到卡片；跳转后目标卡片加外框；1440 下来源名称列加宽、侧面板缩窄，名称基本不再截断；功能区下的来源数改成更清楚的字号和颜色；手机上舞台从第一次渲染就是最终高度；表格类别列按名称排序；功能区标签可以点击固定高亮。本步 `features/labs`、`pages/sources` 测试 34 个通过，typecheck、lint 通过 |
| v0.3.17 | 2026-12-08 | M9 U5 审查后修复：披露案例时间线铺满整张卡片（宽度在挂载时就量好，不再先窄后宽），同一个月案例多时排成几列，Anthropic 的时间线从 410 px 降到 113 px 高；时间线键盘上只占一个 Tab 位，用 ←/→ 在案例间移动；Epoch 的模型数量真正从 0 滚到实际值（共用的 `RollIn` 从舞台组件导出）；算力写成 `9.4 × 10²⁶` 的上标形式；FLI 评分小块按字母分成 5 档深浅，B− 和 C 一眼能分开，文字对比度 9.7–11.7:1；删掉不再使用的代码和样式。本步公司和 `features/labs` 测试 73 个通过，typecheck、lint 通过 |
| v0.3.18 | 2026-12-08 | M9 U3 第二轮修复：中等宽度（如平板竖屏 820）下流带区域至少留 180 px，不再被来源名称挤窄；触屏上点过卡片再回到舞台时，第一次点仍先显示名称；功能区标签读屏能读出是否已固定；两端功能区标签对齐到节点边缘；舞台顶部提示按输入方式显示（鼠标是"点击打开"，触屏是"再点一次打开"）。本步 `features/labs`、`pages/sources` 测试 34 个通过，lint 通过 |
| v0.3.19 | 2026-12-08 | M9 U4 审查后修复：事故页 OECD 标签里的链接文字原来几乎是白色、看不清，现在用主题色；趋势页法律图的 AIID 折线改回共用的终点光点和入场写法（之前以为 ECharts 有问题，审查读源码并实测后确认没有，主线在浏览器里也复现不出）；原因图每一列最上面那段有数据的柱子才是圆角；结果页攻击链的战术可以点击（或 Enter、空格）固定高亮，再点或 Esc 取消，触屏上也能用；宽度 1240 以下，使用数据的小图换到名称下面一行，1024 宽时不再溢出。本步 `features/extras` 测试 28 个通过，typecheck、lint 通过 |
| v0.3.20 | 2026-12-08 | M9 U4、U5 第二轮修复：共用的滚动数字（`RollIn`）等进入视口才开始滚（公司页 Epoch 卡片在首屏下方，原来滚完了用户才看到；浏览器里实测进入视口前没有动画、进入后才有）；公司页时间线键盘聚焦时整个框有完整的焦点框，选中的案例描边高亮，手机上 ←/→ 会把选中的案例滚进视野，提示文字写明可以用 ←/→；结果页攻击链在任何位置按 Esc 都能取消固定，重新检查后不存在的战术不再保持固定。本步 `features` 测试 155 个通过，typecheck、lint 通过 |
| v0.3.21 | 2026-12-08 | M9 整支分支审查后的一轮修复：世界点阵地图揭示结束后不再每帧重绘（实测揭示后 1 秒内 0 帧，切换指标和面板高亮仍正常），揭示时整国的点一次画完，提示框只在换国家时重建、底边也不越界；折线图的终点光点和标签随线条一起出现（`reveal(i, true)`）；披露页的气泡图和间隔图也用深色提示框；结果页原因条进入视口才开始生长；使用页的章节滚动边距不再影响披露页；Enter 跳到表格行或来源卡片后焦点跟过去；流向图固定功能区时读屏状态正确，销毁时不再删掉宿主的 Tab 位；两处披露类型图形合成一个共用组件（`KindGlyph`）；删掉一个没用的文字键。后端：生成静态文件的工具读 ATLAS YAML 和 Natural Earth 文件时，文件、编码、JSON/YAML 和字段错误都转成数据质量错误（ATLAS 读取函数改为公开的 `load_atlas_yaml`），去掉 `--check` 时多打印的计时；删掉一段恒真的测试。`frontend/README.md` 按 M9 的页面重写了相应段落。本步前端 typecheck、lint、test（234 个）、build 通过；后端 external 和 ATLAS 相关测试 192 个、ruff 通过，静态文件检查为最新 |
| v0.3.22 / web 1.6.0 | 2026-12-08 | M9 里程碑：M8 新界面的可视化升级与质感提升完成。三个新页面各有一个深色舞台（`/labs/usage` 点阵世界地图、`/labs/disclosures` 案例光点群、`/sources` 数据流向图），结果页、事故页、趋势页、公司页的 M8 区块换成攻击链、相似度圆环、等级圆环、半圆仪表、算力刻度、案例时间线等，所有图表统一渐变、发光、深色提示框和一次性入场。整支分支复审最后一处：`/sources` 按 Enter 跳到卡片后焦点可靠落到卡片上（原来路由更新晚于聚焦时会落空）。前端版本 1.6.0。检查：前端 typecheck、lint、test（234 个）、build；后端 pytest 1069 个、ruff、静态文件检查；浏览器 1440 和 390（3 个新页面页面宽度都是 390）、减少动态效果时三个舞台第一帧就是静态画面；帧率（生产构建、无头 Chromium）：点阵地图揭示 100 fps，4 倍降速下切换指标到下一帧 75–126 ms。上线：合并提交 `main` 9050f90，GitHub Actions `deploy-backend` 成功，Amplify 发布 web 1.6.0，线上 `/api/v1/health` 是 0.3.22；线上冒烟检查 `/labs/usage`、`/labs/disclosures`、`/sources` 和结果页 `e5f76a05`：角标都是 Web 1.6.0 · API 0.3.22，三个舞台都画出来了，攻击链 16 个战术节点，没有控制台错误，390 下三个新页面宽度都是 390。不需要导入数据（只有前端和静态文件变化，静态文件随前端发布） |
| v0.3.23 | 2026-12-09 | P1 结果页 Summary 改版：每条关键风险一张卡片，左边领域色竖条，右上角写"N 个事故"；2 或 4 条两栏、3/5/6 条三栏，不再出现一行只剩一张的情况；AI 写的说明里的 "(1281)"、"(1812, 1783)" 原地变成可点的事故标签（只替换真的被引用的编号，像 "(2024)" 不动），卡片底部只放正文没提到的事故；"上线前要做的事"加小标题，编号 01–06，宽屏两栏，"措施名 (编号): 做法"拆成加粗的措施名、灰色等宽编号小标签（指向显示措施定义）和正文。解析写成纯函数 `inlineCites`、`splitAction`（`features/assessment/evidence.ts`），10 个测试先失败后通过。本步前端 typecheck、lint、test（256 个）、build 通过；浏览器 1440 和 390 检查过 |
| v0.3.24 | 2026-12-09 | P2 结果页 "Causes of similar incidents" 改版：三个维度（谁造成、是否故意、发生在上线前后）各一张卡片，宽屏一行三张、窄屏竖排；左边分段圆环（各答案按比例着色，最大的从 12 点钟方向开始，中间写最大答案的百分比），右边各答案的色点、名称、百分比和细比例条，最大的加粗；底部一句结论（"Mostly the AI itself"、"All after release"，最大答案不到 60% 时是 "Mixed causes"，"Other" 或未知答案不写）；进入视口时圆环顺时针画出一次，减少动态效果时直接显示。圆环几何和结论写成纯函数 `ringArcs`、`causalVerdict`，7 个新测试先失败后通过。本步前端 typecheck、lint、test 通过；浏览器 1440 和 390 检查过 |
| v0.3.25 | 2026-12-09 | P3 首页下半部分改成深色"风险行情板"：左上 "Risk board · last 12 months"，右上数据日期；指数行是 4 个滚动出现的数字，事故数旁边有近 24 个月的走势小折线和"▲ 400 in 12 months"；热榜按过去 12 个月的事故数给 7 类风险排名，每行有事故数、和前 12 个月相比的涨跌（前一年不少于 10 个时写百分比，否则写数量；上涨用主题光色 ▲、下跌用灰色 ▼，不用红绿）、12 个月小折线和占比条，点一行进入趋势页并筛选这类风险（含模型标签）；行第一次进入视口时依次出现；面板底部是深色的最新事故行情带。最近检查改成一排小卡片（手机上横向滑动）。数据来自现有的 `/analytics/trend`（按月、含模型标签，每个事故只算一个风险类型），后端不改；汇总写成纯函数 `riskBoard`（`features/assessment/board.ts`），5 个测试先失败后通过。手机上热榜只保留排名、名称、事故数、涨跌。首页文字放在新的 `i18n/areas/home.ts`。本步前端 typecheck、lint、test、build 通过；浏览器 1440 和 390 检查过，检查进行中下半部分照常收起 |
| v0.3.26 | 2026-12-09 | P1–P3 审查后修复：Summary 里结尾带措施编号的整句建议不再被误当成加粗标题（只有真正的"措施名 (编号)"开头才拆）；风险卡片变暗时恢复渐变。首页行情板：深色面板上的错误提示改成深色版本，文字看得清；页面设了"减少动态效果"（`data-motion`）时热榜行不再依次出现（系统设置的情况在 v0.3.27 才修好）；加载中的占位和加载完的高度完全一样，页面不再跳动（1440 和 390 实测）；热榜每行仍是表格的一行，名称单元格里是链接，读屏能读出"链接"；占位条在深色面板上改成深色；读屏把涨跌读成 "up 185%"、"down 29%"；没有快照日期时，把数据里最新的月份当作还没过完的快照月份，同样不算；删掉不再使用的文字和样式。`frontend/README.md` 补上首页行情板、Summary 和 Causes 的说明。决策记录补 3 条。本步前端 typecheck、lint、test（258 个）、build 通过 |
| v0.3.27 | 2026-12-09 | P3 复审后修复：系统设置"减少动态效果"时热榜行也直接显示，不再依次出现（在 Chromium 里模拟系统设置实测：进入视口前后都是不透明、无动画）；指向热榜行时风险名称不再变成深青色（原来在深色面板上看不清）；手机上"Data as of"那一行在数据到达前先放一个同高的占位，面板不再跳高（390 和 1440 实测，前后高度相同）；去掉一条多余的样式。本步前端 `features/assessment` 测试 26 个、typecheck、lint 通过 |
| v0.3.28 / web 1.7.0 | 2026-12-09 | P 系列里程碑：结果页 Summary（风险卡片、正文内事故标签、编号的上线前措施）、结果页 Causes（分段圆环卡片和一句结论）、首页深色风险行情板（指数行、7 类风险 12 个月热榜、深色最新事故行情带、最近检查小卡片）。前端版本 1.7.0。审查：一轮修复后复审，P1、P2 通过，P3 剩下的三处小问题由主线修好并在浏览器里实测（系统减少动态效果、指向时的颜色、手机上标题行的高度）。检查：前端 typecheck、lint、vitest 258、build；后端 pytest 1069、ruff；密钥扫描。上线：合并提交 `main` 5990e4f，GitHub Actions `deploy-backend` 成功，`/api/v1/health` 是 0.3.28，Amplify 发布 web 1.7.0；线上冒烟检查首页（1440 和 390：热榜 7 行，角标 Web 1.7.0 · API 0.3.28，没有页面横向滚动）和结果页 `83d150f5`（4 张风险卡片、7 个正文内事故标签、6 条上线前措施、3 张 Causes 卡片），都没有控制台错误 |

## 决策记录（Ruling）
- Ruling: 缓存用 theine 替代 Caffeine — Caffeine 是 Java 库，Python 里用不了；theine 参照 Caffeine 实现（W-TinyLFU、线程安全）— 如果选错，换掉 `cache/` 里的 `TheineCacheBackend` 一个类即可。
- Ruling: Embedding 用本地 fastembed `BAAI/bge-small-en-v1.5`，不用 OpenAI embedding — 免费，没有 key 也能检索 — 如果检索质量不够，可以通过 `Embedder` 接口换成 OpenAI 的实现。
- Ruling: Agent 采用"先规划、后执行、再回答"两次单轮结构化调用，不做多轮 function calling — 便于缓存、重试和测试，避免 reasoning item 回传的复杂度 — 代价是复杂问题上灵活性较低。
- Ruling: 单元测试用 SQLite 和 Qdrant `:memory:`，Neo4j 只做集成测试 — 评分者不启动 docker 也能跑单元测试 — MySQL 专有的行为由 `-m integration` 覆盖。
- Ruling: LLM 格式错误最多重试 3 次，加上第一次共 4 次尝试 — 按"三次重试"的字面意思理解 — 改 `RR_OPENAI_FORMAT_RETRIES` 即可调整。
- Ruling: MySQL 映射到宿主机 3316 端口 — 本机的 3306/3307/3308 已经被其他项目的容器占用 — 换端口只需改 `.env` 里的 `RR_MYSQL_PORT`。
- Ruling: single-flight 用按 key 的可重入锁（`KeyedLock`），不用分段锁 — 分段锁在嵌套加载时可能死锁 — 代价是锁表需要引用计数，开销很小。
- Ruling: 丢弃 812 条既没有 url 也没有 title 的报道（rule `missing_url`）— 已用 pandas 复核真实数据，这些行只有编号和日期 — 代价是这些报道不会在事故详情里出现。
- Ruling: 只把 `Published=True` 的 MIT 行合并进 incidents 的 MIT 列；别名只加 `facebook→meta`、`x-(twitter)→twitter`、`amazon-web-services-(aws)→amazon-web-services` 三条 — 不确定的不合并（例如 alphabet/google）— 代价是少数同一公司会分开统计。
- Ruling: `upsert_statement` / `fulltext_condition` 需要显式传入 `dialect` 参数 — Core 的 Table 对象不知道自己绑定的引擎 — 代价是调用方多传一个参数。
- Ruling: "活跃事故" = 未删除且 `canonical_incident_id IS NULL`；搜索的风险领域过滤只看人工标签 — 和训练集定义保持一致 — 代价是只有模型预测标签的事故不会被这个过滤器选中。
- Ruling: Neo4j 托管事务的超时通过 `neo4j.unit_of_work(timeout=...)` 设置 — 6.4 版驱动不接受在事务里传 `Query` 对象 — 代价：无。
- Ruling: `build_embedder` 的查询缓存 TTL 由容器传入 `CacheSettings.default_ttl_seconds`，不新增配置项 — 避免改动共享契约 — 代价是不能单独调这个 TTL。
- Ruling: 响应不完整（被 max_output_tokens 截断）记为 `INCOMPLETE` 状态，但按格式错误处理并重试 — 契约里有这个状态 — 代价：无。
- Ruling: M3/M4 按实际完成顺序提交：services（v0.0.8）→ pipeline（v0.0.9）→ acquire 快速路径（v0.0.10）→ agent（v0.0.11）→ 审查修复（v0.0.12）→ API（v0.0.13）— 版本号跟随提交顺序 — 代价：无。
- Ruling: 接受 `RiskAssessmentService` 直接查询 `Incident.description` 来组装 prompt（未新增 repository 方法）— 只读查询，范围小 — 代价是 services 里多了一处直接访问 ORM 的代码，后续可以收进 `IncidentRepository.descriptions()`。
- Ruling: 并行执行工具时不调用 `run_with_timeout`，改为一起提交到线程池并共享一个截止时间 — `run_with_timeout` 会阻塞，逐个调用就变成串行 — 代价：无（超时语义和上下文传递不变）。
- Ruling: API 进程每 30 秒最多查一次当前激活的模型版本，变化时刷新 — 导入在另一个进程里运行 — 代价是新模型最多延迟 30 秒生效。
- Ruling: 缺少 Definition 的措施，用 "Additional information" 补上定义，不直接丢弃 — 否则会丢掉 484 行（22%）— 代价是这 402 条的"定义"其实是原表里的补充说明。
- Ruling: 引用编号用 JSON Schema 的枚举来约束（每次请求动态生成 schema），原来的业务校验器保留，作为第二道检查 — 结构化输出能直接拦住模型凭记忆编出的编号，省掉格式重试 — 代价是 schema 随请求变化，但它本来就是缓存 key 的一部分，不影响缓存正确性。
- Ruling: M6 前端用 React，不用 PLAN 原来写的 Gradio — 用户指定 — 代价是需要单独的构建工具链（Vite），后端要配置 CORS。
- Ruling: 风格实验页用本地页面，不用 impeccable 自带的决策页 — 用户明确要求做成能切换页面、风格和配色的本地 HTML — impeccable 的流程照常执行（init、随机指定方向、挑战者评估、标准方案），只是换了一种呈现方式。
- Ruling: 切换语言用伪语言（en-XA）来演示，不放中文 — 用户要求界面里不能有任何中文 — 伪语言能同样证明所有文字都来自文本库。
- Ruling: 预留的警告色是红色（浅色主题 #D92D20，深色主题 #FF5A4E），只用来表示高风险、出错和删除，并且总是配图标和文字；成功、注意、信息三种颜色也只用来表示状态 — 代价是图表的 7 个数据系列里不能有红色和紫色。
- Ruling: 星图上"你的系统"放在它最相似事故的加权中心 — t-SNE 没法给新文本算坐标，如果每次评估都重算一遍又太慢 — 代价是位置是近似的，所以界面上会写明"放在最相似的事故中间"。
- Ruling: 动画区一律用深色"舞台"（`--c-stage*` 颜色角色），页面其余部分保持浅色 — 用户选的是"浅色为主的高级感"，同时要丰富的发光动画，而发光效果在浅色背景上看不出来 — 浅色和深色配色都适用。
- Ruling（用户决定）：不做登录和账号；前端和后端分开部署（CORS）；只用 Frost Teal 一套配色；前端版本号单独维护（`frontend/package.json`，交付版本为 1.0.0）。因为没有账号，所以"未登录跳转到登录页"这条要求不适用；其余跳转都做了：404、旧地址重定向、后端故障时跳到 `/offline`，恢复后自动回到原页面。
- Ruling（用户决定）：首页背景只放会缓慢流动的等高线花纹，不放星点；输入框加大（桌面宽 880px，文字框 8 行，最多自动长到 14 行）。星图自动巡游只放在结果页和公司页。
- Ruling（用户决定）：三个项目放在同一台服务器上。这个 AWS 账号只能开免费套餐里的机型，8 GB 的只有 m7i-flex.large，所以选它；费用大约每月 70 美元（原来两台合计约 27 美元），从账号的免费额度里扣。新服务器是从 gamecut 服务器做的镜像克隆的，两个固定 IP 都搬到了新服务器上（gamecut 的是主 IP，misescene 的是第二个 IP），所以 gamecut 和 misescene 的域名都不用改。
- Ruling：Risk Radar 的 MySQL 和 gamecut 共用同一个 MySQL（各自的库和用户），Qdrant 和 Neo4j 用 Docker 跑，并限制内存；misescene 仍然用自己的 Docker MySQL 和 Redis。整台机器的 80/443 端口由 nginx 统一接管，每个项目一个配置文件，证书都用 acme.sh 自动续期。
- Ruling（用户决定）：M8 采用方案 C — 凡是要和事故、评估、检索、聊天、公司实体关联的数据走后端（MySQL + Qdrant），只用来展示的汇总数据在构建时生成静态 JSON 随前端发布 — 两条路径共用 `external/` 的 reader，署名只有一份登记表 `knowledge/sources.yaml`，测试校验静态清单的 `registry_sha256` — 代价：静态数据更新要重新运行构建脚本并提交。
- Ruling：M8 在分支 `m8-vendor-data` 上逐步提交和推送，全部验收后一次合并到 `main` — 推送 `main` 会自动部署，而用户要求一次上线；这样既满足 CLAUDE.md "每步都提交并推送"，也满足一次上线 — 代价：分支期间线上不变，合并时改动量大，所以合并前要做独立审查。
- Ruling（用户决定）：MIT AI Incident Tracker 的最高严重度通过它网页背后的公开列表接口取得，只请求一次，存成本地快照并固定 sha256；不请求单个事故的明细接口 — 接口没有官方文档 — 代价：严重度停在快照日期，页面注明是 LLM 分类结果。
- Ruling：厂商披露（威胁案例、自报事故）和其他外部数据都不参与风险评分，也不进 LLM 摘要的 prompt — 评分保持只基于 AIID，以前的结果可以复现 — 代价：结果页上它们只作为参考，单独列出。
- Ruling（用户决定）：导航只加一项 "AI labs"，下面是 `/labs/usage` 和 `/labs/disclosures` 两个标签页；`/sources` 不进导航 — 手机底栏从 5 项变 6 项 — 代价：两个页面要多点一次才能到。
- Ruling（用户决定）：M8 不做透明度统计（政府数据请求、NCMEC 举报、封号和申诉数）— 它统计的是平台内容审核，不是 AI 风险事故，回答不了"同类系统出过什么事" — 代价：无。
- Ruling：OpenAI 的工作活动（IWA）使用占比只用美国数据（`dataset="signals_iwa_us"`）— Signals v3.0 的 IWA 表没有全球行，也没有可以用来加权合成全球值的消息量 — 代价：OpenAI 的活动指标只代表美国 ChatGPT 用户，界面要写明。
- Ruling：服务缓存改用 `cache_version()`（`data_version()` 加上外部导入阶段最新运行的哈希），`data_version()` 本身不变 — 导入在单独进程里跑，API 进程只能靠版本号发现外部数据变了；`data_version()` 又是 `index_vectors`、`sync_graph`、`predict_risks` 的阶段指纹，改它会让每次外部导入都触发这三个阶段重跑 — 代价：外部数据一变，事故星图要重算一次（约 5 秒）。
- Ruling：厂商披露的 `ai_role` 增加 `agent`（厂商自己的模型做出的行为），自报事故必须用它，威胁案例不能用 — 原来的 `misused` / `target` / `both` 都假定有外部攻击者，套在模型自己越权的事故上会误导筛选和统计 — 代价：无。
- Ruling：`org_map.yaml` 增加公司家族 `[google, google-deepmind]`，公司页的评级和 Epoch 模型统计查询整个家族，每条评级写出被评实体名（"Rated as Google DeepMind"）— AIID 里 Google 和 Google DeepMind 是两个实体，但 FLI 只评 Google DeepMind、Gemini 模型也记在 DeepMind 名下，不合并的话 Google 公司页就缺这两项 — 代价：家族成员互相显示对方的评级，靠 "Rated as" 标明。
- Ruling：`ingestion/aliases.yaml` 增加 `deepseek-ai: deepseek` — AIID 快照里同一家公司有两个 slug（6 起和 3 起），FLI、Epoch 的 DeepSeek 只能对到一个 — 代价：关系数据的指纹变化，S8.9 上线时会整体重导一次（本来就要导）。
- Ruling：FLI 2025 夏季版的领域等级以报告 PDF 第 16–20 页的领域表为准（42 格逐格核对过）；PDF 自身有一处不一致（DeepSeek 的 Current Harms：第 3 页计分卡写 D，第 17 页领域表写 D-、分数 0.85），取领域表的值并在 YAML 里注明 — 网页的领域弹窗是模板占位，不能用 — 代价：无。
- Ruling：FMTI 2024 年 5 月版没有领域列，指标的领域先按 2023 年 10 月版对应、再按 2025 年 12 月版对应，两个改名的指标用别名表；仍对不上的指标只计入总分 — 两版的指标名大多相同 — 代价：极少数指标的领域分可能偏差。
- Ruling：Epoch 的机构名超过 512 字符时截断并计入质量报告，不加宽列；多个机构时 `organization_slug` 取第一个能对上的 — 只有 1 行超长 — 代价：合作模型只归到一家公司。
- Ruling：ATLAS 关系只存 achieves / mitigates / specializes / employs，不存 sequences — sequences 的来源是 ATLAS-matrix，只表示战术的列顺序，不是对象，存进来会产生悬空 id — 代价：需要战术列顺序时得从 YAML 重新读。
- Ruling：OpenAI 的 IWA 使用占比只用美国 — Signals v3.0 的 IWA 表没有全球行，也没有可用来加权的消息量 — 代价：OpenAI 的活动指标代表美国 ChatGPT 用户，界面要写明。
- Ruling：occupation_activities 的权重按职业归一化（每个职业和为 1），权重为 0 的 160 对丢弃 — 原始权重和从 13 到 2,610 不等，不归一化时任务多的职业在 top_occupations 里天然占优 — 代价：权重不再是 Microsoft 发布的原值。
- Ruling：GMF 的单元格按逗号拆分（快照里没有 JSON 列表）；CSET 里两个本身带逗号的选项整体保留 — 用 pandas 在快照上核对过 — 代价：以后新增带逗号的选项要加进 `COMPOUND_LABELS`。
- Ruling：AIID 重复事故的 MIT Tracker 评级直接丢弃（计入 `unknown_incident`），不合并到主事故 — 和 OECD 链接同一规则 — 代价：少数重复事故的严重度不显示。
- Ruling：usage-occupations 的大类行用 Google 的任务饱和度（non_negligible_ai_use），broad 职业的份额单列前 20 — Google 大类行没有份额，broad 份额也不能加成大类 — 代价：四家在大类轴上比较的不是同一种指标，界面要写明。
- Ruling：前端 lint 用仓库自带的 oxlint（`npm run lint`），计划里写的 eslint 不用 — 仓库没有 eslint 配置 — 代价：无。
- Ruling：评估里的外部数据（使用情况 / ATLAS / 厂商披露）在排名和检查清单之后计算，不传给 LLM 摘要、不进评分；三个服务都是可选注入，失败只加一条警告 — 保证评分可复现、外部数据不影响 LLM 摘要 — 代价：评估多 3 次检索（各自有缓存）。
- Ruling：ATLAS 技术只在前 3 个领域含 "2. Privacy & Security" 时查询，collection 多取 3 倍再只留 technique — ATLAS 只覆盖针对 AI 系统的攻击；collection 同时存缓解措施 — 代价：其他领域的评估不显示 ATLAS。
- Ruling：`causal_mix` 按 `max(score, 0)` 加权、每个维度单独归一化，没有带人工标签的相似事故时为 null — 只用人工 MIT 因果标签，维度缺值不稀释其他维度 — 代价：标签少时比例波动大。
- Ruling：S8.6 拆成两段，中间的容器接线（任务 8）由主线做 — `container.py` 是共享契约，只能主线改 — 代价：多一次交接。
- Ruling：只有月份的日期不写进 `incident_date` / `discovered_date`；只有月份的发布日期取当月 1 日，并在 `page_ref` 末尾标 (month only) — Meta 报告和部分系统卡只写月份 — 代价：这些条目的披露延迟可能偏差最多 30 天，统计页只对有确切日期的自报事故算延迟。
- Ruling：厂商披露 285 条，比设计估计的 150–250 条多，不删减 — 按 R 规则每个点名的行为者、每份报告里不同的活动各算一条（Google 71 条、Anthropic 2026 年 9 月一份报告就有 41 个案例）— 代价：披露页条目多，靠筛选和搜索浏览。
- Ruling：4 个外部数据聊天工具只在服务和来源登记表都注入时注册；结果只放数据和署名，不算事故证据、不进被引用的事故 id，厂商披露不暴露内部 id — 外部数据不是 AIID 事故，披露是厂商自报 — 代价：回答里引用这些数据只能写标题和报告名，引用校验器检查不到。
- Ruling：启发式规划器追加工具时始终保留第一个基础动作（点名的事故查询或语义检索），其余位置给追加的工具，总数截到 `max_actions` — 用户点名的事故不能被丢掉 — 代价：`max_actions` 小的时候，部分点名的外部数据工具会被截掉。
- Ruling：聊天 prompt 的工具数据仍是 3,000 字符，按工具分配（小的先给足，剩下的平分给大的）；外部数据的署名放在单独的、不截断的 `attribution` 字段 — 署名必须到达模型，多个工具不能互相挤掉 — 代价：同时调用多个大工具时每个工具的数据都会被截短。
- Ruling：`design/openapi-v0.3.0.json` 现在导出时 `info.version` 还是分支版本，S8.9 改成 0.3.0 后用同一命令重新导出 — 版本号由主线统一管理 — 代价：中间状态文件名和 `info.version` 不一致。
- Ruling：评估时外部数据查询失败的结果保存但不缓存、不复用 — 保存才能按 id 打开分享链接；不复用才不会让临时故障一直留着 — 代价：故障期间同样的输入每次都重新计算。
- Ruling：职业对比用按列着色的 HTML 热力表，Google broad 份额单独列出、不加总到 SOC 大类 — 各厂商的单位不同 — 代价：不能跨列比较颜色深浅。
- Ruling：公司页的评级按被评实体（`organization_key`）分开展示，FMTI 有多个实体时每行写明实体名，领域明细和 FLI 只取最新一行的单一实体 — Google / Google DeepMind 这类合并的公司不能混成一条序列 — 代价：同一页可能出现两个实体名，读者要看 "Rated as"。
- Ruling：结果页的原因比例条按比例从大到小排，颜色按标签固定 — 存进 MySQL 后 `causal_mix` 的键序会变 — 代价：三条比例条里的段顺序各不相同。
- Ruling：MIT 严重度在所有显示的地方都标 "(AI-rated)"，提示文字写明仅供参考 — 它由 LLM 打分，不是人工 — 代价：徽章更长。
- Ruling：S8.8 的整体审查拆给 3 个 reviewer（数据和导入、服务和接口和聊天、前端和静态构建），不是计划里的 1 个 — 整个分支 311 个文件、2.9 万行，一个 reviewer 看不深 — 代价：跨区域的问题要主线自己对齐。
- Ruling：厂商披露阈值 0.66、ATLAS 阈值 0.65，规则同工作活动（没有无关命中的最小阈值 + 0.01）— 用 10 条相关、10 条无关描述在真实集合上校准 — 代价：披露的相关和无关只差约 0.001，"钓鱼邮件助手" 这类相关描述会漏掉；0.70 能挡住更多无关描述，但只留 6/10 的相关描述，没有选。
- Ruling：Anthropic v4/v5 的自动化 / 增强比例按 v6 的口径重新算（不含 "none"，两者和为 100）— 原来 v4/v5 含 "none"、v6 不含，图上 v5→v6 的变化有约 1.4 个百分点只是口径差 — 代价：显示的 v4/v5 数值和 Anthropic 发布的原值不同（署名写明 adapted）。
- Ruling：改动过的 CC BY 数据在署名行末尾写 "adapted by AI Risk Radar"（Charlotin 写 "counted by month"，Epoch 写 "aggregated per company"），页脚和 /sources 再加一句统一说明 — CC BY 4.0 要求注明修改 — 代价：署名行更长。
- Ruling：Anthropic 经济指数的许可按发布说明写 "CC BY"，链接指向固定版本的 `data_documentation.md`，并注明数据集卡片写的是 MIT — 两处说法不一致，取对数据本身的说明 — 代价：没有 CC 版本号。
- Ruling：MIT Tracker、Charlotin、Epoch 三个快照式来源仍不固定 sha256 — 线上导入的是导出的数据库，不重新下载；固定哈希会让新克隆的仓库第一次导入就失败 — 代价：新克隆重新下载时会拿到不同的数据，`--check` 可能报静态文件过期。
- Ruling：静态 labs JSON 的 `?v=registry_sha256` 保留，新鲜度靠响应头 — 这个版本号只随登记表变化，只改数据时不变；线上实测 `/data/**` 是 `max-age=0, s-maxage=31536000`（`amplify.yml` 里的 `no-cache` 没有生效，应该是控制台的自定义响应头优先），浏览器照样每次重新验证，Amplify 每次部署让 CDN 失效 — 代价：每次打开页面浏览器都要用 ETag 验证一次；以后改 Amplify 响应头要在控制台改。
- Ruling：Google 的 broad 职业不加职业名 — Google 文件没有名称列，O*NET 只有细分职业代码，20 个 broad 代码一个都对不上 — 代价：这些行只显示代码和大类名。
- Ruling：各来源自己的 "rows repaired or dropped" WARNING 保留，导入阶段另记一条统一的 WARNING — 静态构建也用这些来源，那条路径没有导入阶段 — 代价：导入日志里同一件事会出现两条。
- Ruling：M9 的 U0 / U0b 和之后的 U1–U5 都由子代理并行实现（SDD 技能要求一次只派一个实现者）— 计划给每个分片分配了互不重叠的文件，`fx/index.ts` 每个分片只加一行；M8 也是这样做的 — 代价：`fx/index.ts` 可能出现编辑冲突，手工合并即可。
- Ruling：M9 的前端共用部分（舞台外框、小仪表、图形、图表辅助函数、schema、`company.*` 文字迁移）交给子代理做，主线只改共享契约文件（`core/config.py`、`sources.yaml`）— 保持主线上下文干净 — 代价：无。
- Ruling：点阵地图里代码为 -99 的单元（Somaliland、N. Cyprus、Siachen Glacier）最后处理，真实国家先拿格子；南纬 60° 以南的标注点丢掉（设计不画南极）；Cyprus 唯一一个格子中心落在北塞浦路斯的轮廓里，所以 Cyprus 用标注点，不另加"抢格子"的规则 — 用 Natural Earth 的实际轮廓 — 代价：Cyprus 在地图上是一个点。
- Ruling：仪表的几何函数文件叫 `gaugeGeometry.ts`，不是计划里的 `gauges.ts` — Windows 不区分大小写，`gauges.ts` 和 `Gauges.tsx` 会被当成同一个文件（TS1149）— 代价：无。
- Ruling：`StageStats` 的数字格式用 NumberFlow 自己的 `Format` 类型，不是 `Intl.NumberFormatOptions` — NumberFlow 不接受更宽的选项 — 代价：无。
- Ruling：U0 / U0b 的任务审查还在进行时就开始 U1–U5 — 分片只用 U0 公开的接口，U0 修复如果改了接口会通知各分片 — 代价：某个分片可能要补一处小改动。
- Ruling：U1 把 `pages/labs/usage.css` 移到 `features/usage/usage.css`，另加 `UsageStage.tsx`，点阵地图多一个 `opts.order`（←/→ 按排名切换），手机舞台高度按地图比例（约 2.25:1）而不是固定 420 — 计划写了新样式文件的位置，留着旧文件会有两份样式；固定 420 时地图上下各空出 100 多 px — 代价：无。
- Ruling：没有使用数据的地图单元（朝鲜、斯瓦尔巴、福克兰、梵蒂冈等 24 个）画成灰点但不响应指向、点击和键盘 — 没有名称和数值可显示，梵蒂冈的标注点还会抢走罗马附近意大利的指向 — 代价：圣马力诺、摩纳哥这类陆地上的小国只有约 4 px 的指向范围，仍可用 ←/→、前 10 面板和表格找到。
- Ruling：舞台里的 `.fx-tip` 统一改成深色（`labs-stage.css`，主线改）；`simpleTip` 的标题颜色改成继承文字颜色 — 设计 §2 要求深色提示框，三个分片都报了浅色提示框在深色舞台上突兀 — 代价：只影响 `.labs-stage` 里的提示框，趋势页舞台不变。
- Ruling：U2 点击案例打开案例表上方的"所选案例"面板，不是展开表格里的那一行 — 案例表没有展开逻辑，被点的案例也可能在还没加载的分页里或被筛选隐藏 — 代价：面板和表格是两处显示。
- Ruling：U2 同一厂商同一天放不下的案例叠在同一列，桌面标出总数；只有真正放不下的那一天才按"一叠"显示提示框和清单 — 真实数据里 Anthropic 2026-09-10 一天就有 41 个案例，任何只在纵向错开的蜂群都放不下 — 代价：叠在一起的案例要先点开清单再选。
- Ruling：U2 删掉 `KIND_SYMBOL`，全部用 `KIND_GLYPH`；桌面舞台高 680（计划默认 560）；领域胶囊不带彩色圆点 — 唯一用它的时间线图已删除；560 时轨道只有约 43 px，溢出更多；舞台上颜色只代表厂商 — 代价：无。
- Ruling：U4 的结果页区块不另加来源说明，沿用结果页已有的整页署名 — 避免同一来源列两次 — 代价：署名离区块较远。
- Ruling：U5 的 FMTI 领域条用 CSS 仿 `labsBar` 的样子；FLI 领域评分小块用主题色混色（按字母 5 档：F 6%、D 12%、C 19%、B 26%、A 32%）而不是 `--v-ramp-*` — 这些不是 ECharts 图；色阶第 3–5 级很深，小块文字得换成浅色，一排里深浅文字混用 — 代价：两处样式各写了一份渐变；C 和 C+ 同一档，靠字母区分。
- Ruling：U3 的三个参考资料来源（International AI Safety Report、AI Index、AIID 编辑指南）在流向图里连到趋势 — 只有登记表的 `used_for` 能支撑，网站上没有直接显示它们的数据，但不连会让它们在图里成为孤点 — 代价：这三条连线表示"背景参考"，不是页面上的某张图。
- Ruling：U3 的 `/sources` 页 h1 仍是 "Sources"，舞台标题是 h2 "Where each dataset is used"；测试对 `@number-flow/react` 做 mock — `Page` 一定渲染 h1；NumberFlow 在 jsdom 里报 `willUpdate is not a function` — 代价：无。
- Ruling：U1 第二轮修复（两处 CSS 选择器，完全按审查给的写法）不再做复审 — 改动只有两行，实现者已在 390 下实测 — 代价：无。
- Ruling：U3 第二轮修复（5 个 P3，按审查给的写法）不再做复审，留给 M9.9 的整支分支审查 — 审查已判 Approved，这些是它列的顺手项 — 代价：无。
- Ruling：整支分支审查建议的 `kit.tip()` / `kit.sprite()` 共用函数（三个特效各有一份提示框定位、缓动和发光贴图）这次不做，只把 worlddots 和 swarm 的提示框底边限制补上 — 抽共用函数要同时改三个新特效和 8 个旧特效的约定，收益只是去重 — 代价：三份相似代码保留。
- Ruling：M9.9 的帧率测量用托管的无头 Chromium（CDP 限速 1× / 4×，生产构建）加 rAF 采样和 CDP Profiler，不是 Chrome 性能面板的界面 — 无头环境没有 DevTools 界面，数据来源相同 — 代价：没有面板截图。
- Ruling：首页风险行情板上涨用 `--c-glow`（深色舞台上的主题光色），不用 `--c-accent` — `--c-accent` 是给浅色页面用的深青色，在深色面板上对比度不够 — 代价：无。
- Ruling：Causes 卡片在最大答案不到 60% 时写 "Mixed causes"，即使最大答案是 "Other" 或未知；最大答案达到 60% 但是 "Other" 或未知时不写结论 — "混合"本身不依赖答案名称，而"大多是其他"没有信息量 — 代价：无。
- Ruling：首页热榜按"过去 12 个完整月"排名（快照所在月份不算，因为那个月还没过完），事故按含模型标签的风险类型计数，每个事故只算一类 — 和趋势页打开"包含模型标签"时的口径一致，点一行进入趋势页时也带上 `model=1` — 代价：近几个月里有一部分是模型判断的风险类型。

## 已知问题 / 待办
- ~~待补测：S5.3 的 LLM 模式~~：已在 v0.1.1 完成。
- ~~安全：用户在聊天里直接发过一次 OpenAI key~~：用户已换了新 key，并验证可用（`models.retrieve("gpt-6.2-sol")` 成功，`doctor` 显示 llm ok）。
- 候选外部数据：MIT AI Risk Mitigation Database 已在 v0.1.3–v0.1.5 接入；MITRE ATLAS、Anthropic Economic Index、OpenAI Signals 等已纳入 M8（见 `design/M8-VENDOR-DATA-PLAN.md`）。
- 可选优化：格式重试时只把错误原因发回给模型，不再附上被拒绝的输出（v0.1.5 实测出现过一次模型在重试中输出乱码；改成 schema 枚举后这种重试已经很少发生）。
- ~~待办（S6.2 和前端一起做，详见 `design/M6-UX-PLAN.md` 第 6 节）：`GET /stats/overview`；公司显示名改用 AIID 原始实体名（现在显示成 "Openai"）；风险等级 `level` 由后端给出；聊天会话可以带 `assessment_id`；事故列表返回总数（关键词、风险类型、年份、公司的筛选已经支持）；CORS 加上 Vite 开发地址。~~：已在 v0.2.0 完成。
