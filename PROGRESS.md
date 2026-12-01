# 进度看板（PROGRESS）

> 每完成一步：勾选对应项，在「版本日志」追加一行，然后 commit。
> 恢复工作时以本文件 + `git log` 为准，不要凭记忆。

## 当前状态
- **当前版本**：v0.0.2
- **当前阶段**：M2 并行模块（5 个子代理并行开发中）
- **下一步**：S2.1–S2.5 汇合，依次提交 v0.0.3–v0.0.7

## 步骤清单
| 步骤 | 内容 | 版本 | 状态 | 负责 |
|---|---|---|---|---|
| S0.1 | 仓库骨架 | v0.0.0 | ✅ | 主线 |
| S0.2 | 规划文档 | v0.0.0 | ✅ | 主线 |
| S1.1 | core | v0.0.1 | ✅ | 主线 |
| S1.2 | cache | v0.0.1 | ✅ | 主线 |
| S1.3 | 共享契约（domain / schema / models / protocols） | v0.0.1 | ✅ | 主线 |
| S1.4 | 测试隔离环境（MySQL 测试库、neo4j-test 容器）+ analytics/ml 帧契约 | v0.0.2 | ✅ | 主线 |
| S2.1 | ingestion | v0.0.3 | 🔄 | 子代理 |
| S2.2 | db | v0.0.4 | 🔄 | 子代理 |
| S2.3 | vector + graph | v0.0.5 | 🔄 | 子代理 |
| S2.4 | llm | v0.0.6 | 🔄 | 子代理 |
| S2.5 | ml + analytics | v0.0.7 | 🔄 | 子代理 |
| S3.1 | services + checklists | v0.0.8 | ⬜ | 子代理 |
| S3.2 | agent + chat | v0.0.9 | ⬜ | 子代理 |
| S3.3 | pipeline | v0.0.10 | ⬜ | 子代理 |
| S4.x | container + API + CLI | v0.0.11 | ⬜ | 主线 / 子代理 |
| S5.x | 集成验证 + 文档 | v0.1.0 | ⬜ | 主线 |
| M6 | 前端 | v0.2.0 | ⏸ 等待指示 | — |

## 版本日志
| 版本 | 日期 | 内容 |
|---|---|---|
| v0.0.0 | 2026-12-01 | 初始化仓库：规划文档、gitignore、env 模板、docker compose、pyproject |
| v0.0.1 | 2026-12-01 | core（配置、日志、错误、上下文、重试/熔断/超时/KeyedLock、hashing、clock）、theine 缓存服务、全部共享契约（domain、CleanSnapshot schema、MySQL 模型、vector/graph/llm/ml 协议）；56 个单元测试和 2 个 MySQL 集成测试通过 |
| v0.0.2 | 2026-12-01 | MySQL 参数改为命令行传入（Windows 挂载的 cnf 会被忽略）；新增 `risk_radar_test` 测试库（init 脚本）和 `neo4j-test` 容器（profile test，端口 7688，tmpfs）；集成测试只连隔离资源；新增 analytics 输入帧和 ML 训练帧的列契约；`.env` 改为 LF 换行 |

## 决策记录（Ruling）
- Ruling: 缓存用 theine 替代 Caffeine — Caffeine 是 Java 库，Python 里用不了；theine 参照 Caffeine 实现（W-TinyLFU、线程安全）— 如果选错，换掉 `cache/` 里的 `TheineCacheBackend` 一个类即可。
- Ruling: Embedding 用本地 fastembed `BAAI/bge-small-en-v1.5`，不用 OpenAI embedding — 免费，没有 key 也能检索 — 如果检索质量不够，可以通过 `Embedder` 接口换成 OpenAI 的实现。
- Ruling: Agent 采用"先规划、后执行、再回答"两次单轮结构化调用，不做多轮 function calling — 便于缓存、重试和测试，避免 reasoning item 回传的复杂度 — 代价是复杂问题上灵活性较低。
- Ruling: 单元测试用 SQLite 和 Qdrant `:memory:`，Neo4j 只做集成测试 — 评分者不启动 docker 也能跑单元测试 — MySQL 专有的行为由 `-m integration` 覆盖。
- Ruling: LLM 格式错误最多重试 3 次，加上第一次共 4 次尝试 — 按"三次重试"的字面意思理解 — 改 `RR_OPENAI_FORMAT_RETRIES` 即可调整。
- Ruling: MySQL 映射到宿主机 3316 端口 — 本机的 3306/3307/3308 已经被其他项目的容器占用 — 换端口只需改 `.env` 里的 `RR_MYSQL_PORT`。
- Ruling: single-flight 用按 key 的可重入锁（`KeyedLock`），不用分段锁 — 分段锁在嵌套加载时可能死锁 — 代价是锁表需要引用计数，开销很小。

## 已知问题 / 待办
- 本机 shell 里没有设置 `OPENAI_API_KEY`：做 LLM 真实调用的冒烟测试（S5.3）之前，需要把 key 写进 `.env`。
