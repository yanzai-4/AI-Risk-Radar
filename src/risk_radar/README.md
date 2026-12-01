# risk_radar (root package)

Backend of AI Risk Radar. Layers depend downward only:

| Package | Responsibility |
|---|---|
| `core/` | settings, logging, errors, request context, resilience (retry/breaker/timeout/locks), hashing, clock |
| `cache/` | in-process theine cache with namespaces, versioned keys and single-flight loading |
| `domain/` | pure dataclasses and enums shared across layers |
| `ingestion/` | AIID snapshot download/extract and pandas cleaning into a `CleanSnapshot` |
| `db/` | MySQL schema, audit trail, soft delete, bulk sync, repositories, unit of work |
| `vector/` | embedders and the Qdrant vector store |
| `graph/` | the Neo4j knowledge-graph store |
| `llm/` | OpenAI client and the validated, cached, retried structured-output runner |
| `ml/` | risk-domain classifiers, training/evaluation, model registry |
| `analytics/` | pandas trend and distribution computations |
| `services/` | use cases consumed by the API |
| `agent/` | plan-execute-answer chat agent and its tools |
| `pipeline/` | idempotent ingestion pipeline stages |
| `api/` | FastAPI application |
| `container.py` | composition root wiring concrete implementations |

Version source of truth: `__version__` in `__init__.py`.

Last updated: v0.0.0
