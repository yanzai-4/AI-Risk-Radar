# AI Risk Radar

Pre-deployment AI risk lookup for product teams. Describe the AI system you plan to ship and get
the most similar real-world incidents from the [AI Incident Database](https://incidentdatabase.ai/),
predicted MIT risk domains, a mitigation checklist, and a citation-backed chat assistant.

> Status: backend under construction (see `PROGRESS.md`). Frontend comes in a later milestone.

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
docker compose up -d            # MySQL, Qdrant, Neo4j
```

## Tests

```powershell
.venv\Scripts\python.exe -m pytest                  # unit tests, no services needed
.venv\Scripts\python.exe -m pytest -m integration   # needs docker compose up -d
```

## Data and licence

Incident data comes from the AI Incident Database snapshot `backup-20261123100712`, shared under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Report contents remain subject to
their own rights; this project stores report titles and links only, never full article text.

Cite: McGregor, S. (2021) Preventing Repeated Real World AI Failures by Cataloging Incidents:
The AI Incident Database. IAAI-21.

## Running the API

```powershell
.venv\Scripts\risk-radar.exe init-db      # create the schema
.venv\Scripts\risk-radar.exe ingest       # download + ingest the pinned snapshot
.venv\Scripts\risk-radar.exe doctor       # check MySQL, Qdrant, Neo4j, LLM
.venv\Scripts\risk-radar.exe serve        # http://127.0.0.1:8000/docs
```
