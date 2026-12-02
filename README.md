# AI Risk Radar

Pre-deployment AI risk lookup for product teams. Describe the AI system you plan to ship and get
the most similar real-world incidents from the [AI Incident Database](https://incidentdatabase.ai/),
predicted MIT risk domains, a mitigation checklist, and a citation-backed chat assistant.

> Status: backend v0.1.0 complete (see `PROGRESS.md`). The web frontend is the next milestone.

## Architecture

FastAPI backend (Python 3.12) over MySQL 8.4 (system of record, audit trail, soft deletes),
Qdrant (semantic incident search), Neo4j (incident knowledge graph), an in-process theine cache
(W-TinyLFU), and OpenAI `gpt-6.2-sol` with strict Structured Outputs. See `PLAN.md` for the full
design.

## Setup

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env          # then edit the passwords; OPENAI_API_KEY is optional
docker compose up -d            # MySQL (host port 3316), Qdrant, Neo4j
```

## Tests

```powershell
.venv\Scripts\python.exe -m pytest                  # unit tests, no services needed
.venv\Scripts\python.exe -m pytest -m integration   # needs: docker compose --profile test up -d
```

## Data and licence

Incident data comes from the AI Incident Database snapshot `backup-20261123100712`, shared under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Report contents remain subject to
their own rights; this project stores report titles and links only, never full article text.

Mitigations come from the MIT AI Risk Mitigation Repository (Saeri, Zhao, Slattery et al.),
https://airisk.mit.edu/ai-risk-mitigations, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Cite: McGregor, S. (2021) Preventing Repeated Real World AI Failures by Cataloging Incidents:
The AI Incident Database. IAAI-21.

## Limitations of the data

- AIID dates usually record when an incident entered the public record, not when the harm occurred, so trend
  charts partly measure disclosure and media attention rather than true incident frequency.
- Incidents are collected from news reports and public submissions (over 95% of reports are in English), so
  coverage is biased towards widely reported events.
- The snapshot ends on 2026-11-23: the last year is partial (`partial_period_end` in trend responses), and MIT
  risk labels cover only about 30% of 2026 incidents; model-predicted labels are flagged as such.
- Risk assessments show what went wrong for similar systems; they are not proof that a system is safe.

## Running the API

```powershell
.venv\Scripts\risk-radar.exe init-db      # create the schema
.venv\Scripts\risk-radar.exe ingest       # download + ingest the pinned snapshot
.venv\Scripts\risk-radar.exe doctor       # check MySQL, Qdrant, Neo4j, LLM
.venv\Scripts\risk-radar.exe serve        # http://127.0.0.1:8000/docs
```

First ingest of the real snapshot takes about 2 minutes (the local embedding model downloads once);
re-running `ingest` with unchanged data skips every stage in under a second.

Without `OPENAI_API_KEY` everything works in offline mode: assessments use a deterministic summary
template and the chat assistant answers from retrieved incidents without an LLM.

## Main endpoints (`/api/v1`)

| Endpoint | Purpose |
|---|---|
| `POST /assessments`, `GET /assessments/{id}/report` | Risk assessment for a system description; Markdown report |
| `POST /search/similar` | Semantic incident search |
| `GET /mitigations` | Cited mitigations (MIT AI Risk Mitigation Repository) by risk domain, actor, text |
| `GET /stats/overview` | Headline counts (incidents, reports, labels, mitigations) and data versions |
| `GET /incidents`, `GET /incidents/{id}`, `/history`, `/related` | Browse incidents (with `total`), audit history, graph neighbours |
| `GET /organizations/{slug}` | Organization risk profile |
| `GET /analytics/trend`, `/top-organizations`, `/risk-distribution`, `/label-coverage` | Dashboard data |
| `GET /analytics/incident-map` | 2D t-SNE map of all incident embeddings (cached; 503 `map_unavailable` while unavailable) |
| `GET /models/active` | Classifier comparison (macro-F1, confusion matrix) |
| `POST /chat/sessions` (optional `assessment_id`), `POST /chat/sessions/{id}/messages` | Citation-backed chat assistant, optionally about one risk check |
| `GET /ready` | Dependency health |


## Deployment

- **API**: `https://api.riskradar.ryan-yan.site` on the shared EC2 host `apps-1` — nginx (TLS) → uvicorn
  (1 worker, `127.0.0.1:8090`, systemd `riskradar.service`) → native MySQL 8.4 + Qdrant and Neo4j containers.
  Every push to `main` that touches the backend runs `.github/workflows/deploy-backend.yml`: ruff + unit tests,
  then upload of the commit and an atomic release with health check and automatic rollback.
- **Web**: `https://riskradar.ryan-yan.site` on AWS Amplify, built by `amplify.yml` from `frontend/` with
  `VITE_API_BASE_URL=https://api.riskradar.ryan-yan.site` and security/caching headers.
- **AI limits for public traffic**: per client IP 10 risk checks and 30 chat messages per hour use the LLM;
  the whole site at most 500 LLM calls per day (`RR_AI_LIMIT_*`). Over a limit the answer comes from the
  offline template and the response says `"notice": "ai_limit"`.
- First install, data migration, rollback and logs: see [`deploy/README.md`](deploy/README.md).
