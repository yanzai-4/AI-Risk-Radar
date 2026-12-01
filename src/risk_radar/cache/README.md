# risk_radar.cache

In-process first-level (L1) cache. Caffeine is a Java library, so this package uses
[theine](https://github.com/Yiling-J/theine), a Caffeine-inspired Python cache with the same
adaptive W-TinyLFU eviction policy, a Rust core and thread-safe operations.

| Symbol | Role |
|---|---|
| `CacheBackend` (Protocol) | get/set/delete/clear/stats/close with per-entry TTL |
| `TheineCacheBackend` | production backend (bounded by entry count) |
| `NullCacheBackend` | disables caching without changing callers |
| `CacheService` | facade used by the rest of the code base |

`CacheService` key format: `namespace:g<generation>:v<version>:<sha256(params)>`
- `version` carries the data version (latest successful ingestion) so re-ingestion naturally bypasses stale entries.
- `invalidate_namespace()` bumps the generation: O(1) invalidation of a whole namespace.
- `get_or_compute()` is single-flight: concurrent misses on one key run the loader once (per-key `KeyedLock`, double-checked).
- `None` results are not cached unless `cache_none=True`.

Invariants
- Cached values are shared across threads: treat them as read-only (DataFrames rely on pandas Copy-on-Write).
- The persistent L2 cache for LLM outputs lives in MySQL (`llm_cache`), owned by `llm/`.

Last updated: v0.0.1
