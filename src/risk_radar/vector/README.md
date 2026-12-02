# risk_radar.vector

Turns incident text into embeddings and stores them in Qdrant for semantic search.

## Modules
| File | Contents |
|---|---|
| `base.py` | Contract (main thread): `Embedder`, `VectorStore` protocols, `VectorPoint`, `VectorHit`, payload key constants. |
| `embedders.py` | `HashingEmbedder`, `FastEmbedEmbedder`, `CachedEmbedder`, `build_embedder(settings, cache)`. |
| `qdrant_store.py` | `QdrantVectorStore`, `build_qdrant_client(settings)`, `collection_name_for(prefix, model, dim)`. |

## Collaboration
`build_embedder` picks the backend from `EmbeddingSettings.backend` (`fastembed` or `hashing`) and, when a
`CacheService` is given, wraps it in `CachedEmbedder` (namespace `embed_query`, key = model name + text,
single-flight). The ingestion pipeline embeds documents and calls `QdrantVectorStore.upsert`; search embeds
the query and calls `search(vector, limit, filters)`.

## Invariants
- `HashingEmbedder` is deterministic across processes (blake2b, never `hash()`), uses lower-cased word unigrams
  and bigrams with signed hashing, and returns L2-normalised vectors (all-zero for token-less text).
- `FastEmbedEmbedder` loads the model lazily under a lock, retries the (possibly downloading) load through
  `RetryPolicy`, and verifies the model dimension equals the configured one. Queries use `query_embed`,
  documents use batched `passage_embed`, sorted by text length (vectors are returned in input order) because the
  model pads each batch to its longest text: measured 58.9 s → 27.3 s for 512 mitigation texts. Indexing stages hand
  `EmbeddingSettings.index_chunk_size` (1024) documents per call so the sort spans large chunks.
- The same store class also serves the mitigation collection (`mitigations__…`), whose point id is
  `mitigation_point_id(mitigation_id)` and whose `mit_risk_domain` payload holds the mitigation's MIT domain.
- One collection per model and dimension (`incidents__bge-small-en-v1_5__384`), COSINE distance, payload indexes
  on `year`, `mit_risk_domain`, `deployers`, `is_deleted`. `ensure_collection` is idempotent.
- Point id = incident id. `upsert` always writes `is_deleted=False`; `mark_deleted` is a soft delete via payload
  that also blanks `content_hash` (`content_hashes` reports `""`), so a restored incident is always re-upserted.
  `search` and `count()` always exclude deleted points; `count(include_deleted=True)` does not.
- `active_points(batch_size=512)` scrolls every non-deleted point with vector and payload (sorted by id); used by
  the incident map.

## Errors
- Model load failure or dimension mismatch, existing collection with a different vector size → `ConfigurationError`.
- Qdrant/httpx failures → `VectorStoreError` (connection problems and 5xx retryable, 4xx not), retried by the
  injected `RetryPolicy`.

Last updated: v0.2.0
