<h1 align="center">
  <img src="frontend/public/favicon.svg" alt="" width="64"><br>
  AI Risk Radar
</h1>

<p align="center"><b>See how systems like yours failed, before you ship.</b><br>
Describe the AI system you plan to launch. Get the closest real-world incidents, a score for each of 7 risk types,
cited mitigations and an assistant that answers with sources.</p>

<p align="center">
  <a href="https://riskradar.ryan-yan.site"><img alt="Live site" src="https://img.shields.io/badge/live-riskradar.ryan--yan.site-0d7480"></a>
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-0a0b0d">
  <img alt="FastAPI 0.165" src="https://img.shields.io/badge/FastAPI-0.165-0a0b0d">
  <img alt="React 19" src="https://img.shields.io/badge/React-19-0d7480">
  <img alt="TypeScript strict" src="https://img.shields.io/badge/TypeScript-strict-0d7480">
  <img alt="MySQL 8.4 · Qdrant · Neo4j" src="https://img.shields.io/badge/data-MySQL%20·%20Qdrant%20·%20Neo4j-0a0b0d">
  <img alt="Incidents: 1,832" src="https://img.shields.io/badge/incidents-1%2C832-c08a12">
</p>

<p align="center">
  <a href="https://riskradar.ryan-yan.site">
    <img src="docs/media/screens/hero-results.webp" alt="A risk check: the AI summary over a star map of 1,832 incidents, with lines to the closest matches" width="100%">
  </a>
  <br>
  <sub>▶ <a href="https://riskradar.ryan-yan.site">Try it live</a> · no sign-up, no key needed</sub>
</p>

Most AI risk checklists are generic. **AI Risk Radar starts from what actually went wrong.** It searches 1,832 real
incidents from the [AI Incident Database](https://incidentdatabase.ai/) for the ones closest to your description,
scores the 7 risk types of the MIT AI Risk Repository, and pulls concrete fixes from the MIT AI Risk Mitigation
Repository. Every claim in the AI summary points at an incident you can open. Vendor usage data, self-reported misuse
cases, company ratings, MITRE ATLAS techniques and court decisions sit next to the result as context; none of them
changes the score.

## Why AI Risk Radar is different

| | |
|---|---|
| 🔎 **Real incidents, not opinions** | The score comes from 1,832 documented incidents and the 1,496 risk labels the MIT AI Incident Tracker gave them, not a questionnaire. |
| 🔗 **Every claim is cited** | The model can only cite incident ids it was shown (schema enum), and a validator checks again. |
| 🧭 **A known taxonomy** | Risks use the 7 MIT risk domains; the classifier was picked by macro-F1 (logistic regression on word and character TF-IDF 0.640, vs 0.609, 0.584 and 0.565 for three word-only models). |
| 🛠 **Fixes you can act on** | 2,124 mitigations from the MIT AI Risk Mitigation Repository, matched to your top risks, with who does them. |
| 🧱 **Context never moves the score** | Vendor data, ratings and ATLAS techniques are shown next to the result and kept out of the score. |
| 📴 **Works without an LLM** | No `OPENAI_API_KEY`? Checks use a deterministic summary template and chat answers from retrieved incidents. |
| 📚 **Every number has a source** | 33 registered sources, each with version, licence, citation and an attribution line under every chart that uses it. |

## A risk check, piece by piece

### ✍️ Describe your system

<img src="docs/media/screens/home.webp" alt="Home page: 'What does your AI system do?' input card over a contour field" width="100%">

One paragraph of plain English is enough. The check then runs in six visible steps (describe, embed, search, score,
explain, act). The description is embedded locally (`bge-small-en-v1.5`) and compared with every incident in Qdrant.

### 🎯 Seven risk types, scored

<img src="docs/media/screens/risks.webp" alt="Top risks list with levels and score bars next to a radar chart of the 7 risk types" width="100%">

Each risk type gets a score from two parts you can see in the bar: the classifier's prediction for your text and the
share of similar incidents in that domain. The number is the score out of 100, rounded; High starts at 25 and
Elevated at 12, before rounding. The chips under each row are the incidents behind it.

### 🧾 A summary that cites its evidence

<img src="docs/media/screens/summary.webp" alt="Summary: key-risk cards with inline incident chips, then numbered before-launch actions" width="100%">

The summary model (OpenAI with strict Structured Outputs) writes one card per key risk. Incident numbers in the text
turn into chips you can open. "Before launch" lists concrete steps, each tied to a named mitigation.

### 🕸 How the incidents connect

<img src="docs/media/screens/graph.webp" alt="Knowledge graph: your system in the middle, linked to its closest incidents, companies and kinds of harm" width="100%">

A Neo4j knowledge graph links your closest incidents through shared companies and harm types. "Strongest links"
lists the patterns that repeat.

### 🛡 Attack chain, causes and vendor cases

<table>
  <tr>
    <td width="50%"><img src="docs/media/screens/atlas.webp" alt="MITRE ATLAS attack chain: 4 of 16 tactics lit, with technique rows and fix tags"></td>
    <td width="50%"><img src="docs/media/screens/causes.webp" alt="Causes of similar incidents: three ring charts for who, intent and timing"></td>
  </tr>
</table>

MITRE ATLAS techniques that match your description sit on the 16-tactic attack chain. The causes of similar
incidents (who caused it, on purpose or not, before or after release) come from the MIT causal taxonomy. Cases that
AI vendors disclosed about their own models show up with a match score and are marked as self-reported.

### 💬 Ask about it

Every check has an "Ask about this" button. The chat assistant picks tools (semantic search, incident lookup,
related incidents, risk statistics, mitigations, company profiles and ratings, AI usage, vendor disclosures, ATLAS
techniques) and answers with citations. Public traffic gets 10 LLM checks and 30 chat messages per IP per hour;
past that, answers come from the offline path.

## Explore the data

### 📈 Home board and trends

<table>
  <tr>
    <td width="50%"><img src="docs/media/screens/board.webp" alt="Home risk board: headline counts and a 12-month hot list of the 7 risk types"></td>
    <td width="50%"><img src="docs/media/screens/trends.webp" alt="Trends: one dot per incident by the year it became public, colored by risk type"></td>
  </tr>
</table>

The home page ranks the 7 risk types by incidents in the last 12 full months, with the change against the 12 months
before. Trends puts every incident on the year it became public, with causes over time and court decisions about
AI-made-up citations next to the misinformation count.

### 🏢 Companies

<table>
  <tr>
    <td width="50%"><img src="docs/media/screens/company.webp" alt="Company page: incident counts and a star map with the company's incidents lit"></td>
    <td width="50%"><img src="docs/media/screens/company-ratings.webp" alt="Ratings: FMTI half gauge, FLI grade ring and Epoch model counts"></td>
  </tr>
</table>

Each company page shows its incidents by role (built it, used it, was harmed), its risk mix over time and third-party
ratings: the Foundation Model Transparency Index, the FLI AI Safety Index and Epoch AI model statistics, each kept per
rated entity and edition.

### 🌍 AI labs

<table>
  <tr>
    <td width="50%"><img src="docs/media/screens/usage-map.webp" alt="How people use AI: a dot world map lit by one vendor measure, with a top-10 panel"></td>
    <td width="50%"><img src="docs/media/screens/disclosures.webp" alt="What the vendors disclosed: 285 cases on five vendor lanes by publish date"></td>
  </tr>
</table>

What people use OpenAI, Anthropic, Google and Microsoft assistants for, from the vendors' own published data, and the
285 threat reports and incidents the five big labs published about their own models. Vendors are never put on one
scale; each dataset keeps its own sample and period.

### 📚 Sources

<img src="docs/media/screens/sources.webp" alt="Where each dataset is used: 33 sources flowing into six product areas" width="100%">

All 33 datasets, where each one is used, its licence and how to cite it.

## Architecture

```mermaid
flowchart TB
  web["Web app<br/>React 19 · Vite · AWS Amplify"]
  labs["Static data files<br/>frontend/public/data/labs"]
  api["API · FastAPI<br/>src/risk_radar/api"]
  services["Services<br/>risk check · search · chat agent · analytics"]
  ml["Classifier<br/>TF-IDF + logistic regression"]
  llm["LLM runner<br/>OpenAI Structured Outputs"]
  mysql[("MySQL 8.4<br/>system of record")]
  qdrant[("Qdrant<br/>incident vectors")]
  neo4j[("Neo4j<br/>knowledge graph")]
  ingest["Ingest pipeline<br/>AIID snapshot + 33 sources"]
  static["Static builder<br/>tools/build_vendor_static.py"]

  web -- "REST /api/v1" --> api --> services
  labs --> web
  services --> ml & llm
  services --> mysql & qdrant & neo4j
  ingest --> mysql & qdrant & neo4j
  static --> labs
```

MySQL is the system of record (audit columns, `audit_log`, soft deletes). Qdrant holds incident embeddings for
similarity search; Neo4j holds the incident graph. Every LLM call goes through one structured-output runner with
timeouts, retries and a circuit breaker; when it fails or no key is set, the deterministic template takes over. The
ingest pipeline is idempotent: re-running it with unchanged data skips every stage. Vendor usage data, the ATLAS
tactics, the court-decision counts and the source list ship as static JSON files built offline.
The full design is in [`PLAN.md`](PLAN.md).

## Data and attribution

Incident data comes from the AI Incident Database snapshot `backup-20261123100712`, shared under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Report contents keep their own rights; this project
stores report titles and links only, never full article text.

Mitigations come from the MIT AI Risk Mitigation Repository (Saeri, Zhao, Slattery et al.),
https://airisk.mit.edu/ai-risk-mitigations, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Cite: McGregor, S. (2021) Preventing Repeated Real World AI Failures by Cataloging Incidents: The AI Incident
Database. IAAI-21.

Every other source is registered with version, licence, citation and attribution text in
[`src/risk_radar/knowledge/sources.yaml`](src/risk_radar/knowledge/sources.yaml), served by `GET /api/v1/sources` and
listed on the `/sources` page. Every chart or block that shows their data carries their attribution line.

| Source | Provider | Licence | Used for |
|---|---|---|---|
| MIT AI Risk Repository (domain and causal taxonomies) | MIT AI Risk Initiative | CC BY 4.0 | risk domains, causal labels |
| MIT AI Incident Tracker | MIT AI Risk Initiative (classification by Arcola AI) | CC BY 4.0 | severity of similar incidents |
| GMF taxonomy, CSET AI Harm Taxonomy | Responsible AI Collaborative, CSET | CC BY-SA 4.0 (AIID classifications) | incident pages |
| AIID–OECD cross-references | Responsible AI Collaborative | Apache 2.0 (AIID code repository); AIID data CC BY-SA 4.0 | links to OECD AIM |
| OECD AI Incidents and Hazards Monitor | OECD.AI | OECD terms (linked, not copied) | link targets |
| AI Hallucination Cases Database | Damien Charlotin | CC BY 4.0 | court-decision trend |
| Foundation Model Transparency Index | Stanford CRFM | CC BY 4.0 | company ratings |
| AI Safety Index | Future of Life Institute | no licence stated; grades cited as facts with a link | company ratings |
| Data on AI models | Epoch AI | CC BY 4.0 | company model statistics |
| MITRE ATLAS | The MITRE Corporation | Apache 2.0 | attack techniques |
| O*NET 30.2 Database | USDOL/ETA | CC BY 4.0 | work-activity taxonomy |
| OpenAI Signals, AI Jobs Transition Framework | OpenAI Economic Research | CC BY 4.0 | usage by work activity, work share, countries, occupations |
| Anthropic Economic Index | Anthropic | CC BY | usage by work activity, automation share |
| Google AI & Economy ATLAS | Google | CC BY 4.0 | usage by occupation, countries |
| Working with AI results (US Bing Copilot users, 2024); AI Diffusion Report data | Microsoft Research; Microsoft AI Economy Institute | CC BY 4.0; MIT | usage by work activity; country adoption |
| Natural Earth (1:50m Admin 0 map units) | Natural Earth | public domain | world dot map |
| Threat reports and model safety documentation of OpenAI, Anthropic, Google, Microsoft, Meta | the vendors | vendor copyright: only facts, case titles and links are stored; summaries are written by AI Risk Radar | vendor-disclosed cases, safety documentation catalog |

## Limitations of the data

- AIID dates usually record when an incident entered the public record, not when the harm happened, so trends partly
  measure disclosure and media attention, not true incident frequency.
- Incidents come from news reports and public submissions (over 95% of reports are in English), so coverage leans
  towards widely reported events.
- The snapshot ends on 2026-11-23: the last year is partial (`partial_period_end` in trend responses), and MIT risk
  labels cover only about 30% of 2026 incidents; model-predicted labels are flagged as such.
- A risk check shows what went wrong for similar systems. It is not proof that a system is safe.
- Vendor disclosures are self-reported: each vendor picks what to publish and when, so counts compare disclosure
  practice, not how often each vendor's models are misused. Some cases only give a month.
- Vendor usage data come from different samples and periods (OpenAI: ChatGPT consumer users, activity groups for US
  users only; Anthropic: Claude.ai and the API; Microsoft: US Bing Copilot users in 2024; Google: occupations and
  countries in April 2026), so their levels are not directly comparable. They describe AI use, not risk. Figures
  from these datasets are selected, aggregated, normalised and rounded by AI Risk Radar.
- Company ratings (FLI AI Safety Index, FMTI) are third-party judgements at one point in time, kept per rated entity
  and per edition.

## 💛 Thank you, data providers

AI Risk Radar is a thin layer over other people's careful work.

| | What it powers here |
|---|---|
| [**AI Incident Database**](https://incidentdatabase.ai/) (Responsible AI Collaborative) | Every incident, report link, GMF and CSET classification, and the OECD cross-references. |
| [**MIT AI Risk Initiative**](https://airisk.mit.edu/) | The 7 risk domains, the causal taxonomy, the incident tracker's severity ratings and the 2,124 mitigations. |
| [**MITRE ATLAS**](https://atlas.mitre.org/) | The attack techniques and the 16-tactic chain on every result. |
| [**Stanford CRFM**](https://crfm.stanford.edu/fmti/), [**Future of Life Institute**](https://futureoflife.org/index), [**Epoch AI**](https://epoch.ai/data) | Company ratings and model statistics. |
| **OpenAI, Anthropic, Google, Microsoft** research teams | The published usage data behind the AI labs pages. |
| [**Damien Charlotin**](https://www.damiencharlotin.com/hallucinations/) | The court decisions on AI-made-up citations. |
| [**O\*NET**](https://www.onetcenter.org/), [**Natural Earth**](https://www.naturalearthdata.com/) | The work-activity taxonomy and the world map. |

---

## Getting started

### Requirements

- **Python 3.12** (`py -3` on Windows; the bare `python` command there is a Microsoft Store stub).
- **Docker** for MySQL 8.4, Qdrant and Neo4j (`docker compose`).
- **Node.js 24** and npm for the web app.
- **`OPENAI_API_KEY`**: optional. Without it everything runs in offline mode.

### Quick start

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env                    # then set the passwords; OPENAI_API_KEY is optional
docker compose up -d                      # MySQL (host port 3316), Qdrant, Neo4j
.venv\Scripts\risk-radar.exe init-db      # create the schema
.venv\Scripts\risk-radar.exe ingest       # download and ingest the pinned AIID snapshot
.venv\Scripts\risk-radar.exe serve        # API on http://127.0.0.1:8000 (docs at /docs)
```

Then the web app:

```powershell
cd frontend
npm ci
npm run dev                               # http://127.0.0.1:5173, talks to VITE_API_BASE_URL (default http://127.0.0.1:8000)
```

### Configuration

All backend settings live in `.env` ([`.env.example`](.env.example) is the template). The ones you are most likely
to touch:

| Variable | Purpose |
|---|---|
| `RR_MYSQL_HOST` · `RR_MYSQL_PORT` · `RR_MYSQL_DATABASE` · `RR_MYSQL_USER` · `RR_MYSQL_PASSWORD` | MySQL connection (the compose file maps MySQL to host port 3316). |
| `RR_QDRANT_URL` | Qdrant endpoint. |
| `OPENAI_API_KEY` · `RR_OPENAI_MODEL` · `RR_OPENAI_REASONING_EFFORT` | LLM for summaries and chat. Leave the key empty for offline mode. |
| `RR_AI_LIMIT_ASSESSMENTS_PER_HOUR` · `RR_AI_LIMIT_CHAT_MESSAGES_PER_HOUR` · `RR_AI_LIMIT_LLM_CALLS_PER_DAY` | LLM limits per client IP and for the whole site; over a limit the offline path answers and the response says `"notice": "ai_limit"`. |
| `RR_SNAPSHOT_ID` | Which AIID snapshot to ingest. |
| `RR_LOG_LEVEL` · `RR_LOG_FILE_LEVEL` | Console and file log levels. |

Secrets live only in `.env`, which is git-ignored. Keep its line endings LF.

### Commands

| Command | What it does |
|---|---|
| `risk-radar init-db` | Create the database schema (idempotent). |
| `risk-radar ingest` | Run the ingest pipeline; unchanged data skips every stage. |
| `risk-radar doctor` | Check every dependency, like `GET /ready`. |
| `risk-radar serve` | Run the API with uvicorn. |
| `.venv\Scripts\python.exe tools\build_vendor_static.py` (`--check`) | Rebuild (or verify) the static files in `frontend/public/data/labs/`. |
| `npm run dev` · `npm run build` (in `frontend/`) | Web dev server · production bundle. |
| `npm run typecheck` · `npm run lint` · `npm test` | `tsc -b` · oxlint · vitest. |
| `python build_deck.py` (in `presentation/`) | Rebuild the class presentation `AI-Risk-Radar.pptx` (see [`presentation/README.md`](presentation/README.md)). |

### Tests

```powershell
.venv\Scripts\python.exe -m pytest                  # unit tests, no services needed
.venv\Scripts\python.exe -m pytest -m integration   # needs: docker compose --profile test up -d
.venv\Scripts\python.exe -m ruff check src tests    # lint (and: ruff format --check src tests)
```

Integration tests only touch the `risk_radar_test` database, the `neo4j-test` container and throw-away Qdrant
collections.

## API

REST under `/api/v1`; interactive docs at `/docs`.

| Endpoint | Purpose |
|---|---|
| `POST /assessments`, `GET /assessments/{id}/report` | Risk check for a system description; Markdown report |
| `POST /search/similar` | Semantic incident search |
| `GET /mitigations` | Cited mitigations by risk domain, actor, text |
| `GET /stats/overview` | Headline counts (incidents, reports, labels, mitigations) and data versions |
| `GET /incidents`, `GET /incidents/{id}`, `/history`, `/related` | Browse incidents (with `total`), audit history, graph neighbours |
| `GET /organizations/{slug}`, `/benchmarks` | Company risk profile; third-party ratings and model statistics |
| `GET /analytics/trend`, `/top-organizations`, `/risk-distribution`, `/label-coverage`, `/causal` | Dashboard data |
| `GET /analytics/incident-map` | 2D t-SNE map of all incident embeddings (cached; 503 `map_unavailable` while it builds) |
| `GET /disclosures`, `/disclosures/stats` | Vendor-disclosed cases (keyset pages, filters) and counts |
| `GET /atlas/techniques` | MITRE ATLAS techniques matching a text |
| `POST /usage/match` | O*NET work activities matching a description, with vendor usage metrics |
| `GET /sources` | Source registry: version, licence, citation, attribution |
| `GET /models/active` | Classifier comparison (macro-F1 ± spread, accuracy, no-model baselines, confusion matrix) |
| `POST /chat/sessions` (optional `assessment_id`), `POST /chat/sessions/{id}/messages` | Citation-backed chat assistant, optionally about one risk check |
| `GET /health`, `GET /ready` | Version; dependency health |

## Deployment

- **API**: `https://api.riskradar.ryan-yan.site` on a shared EC2 host: nginx (TLS) → uvicorn (1 worker,
  `127.0.0.1:8090`, systemd `riskradar.service`) → native MySQL 8.4 plus Qdrant and Neo4j containers. Every push to
  `main` that touches the backend runs [`deploy-backend.yml`](.github/workflows/deploy-backend.yml): ruff and unit
  tests, then an atomic release with a health check and automatic rollback.
- **Web**: `https://riskradar.ryan-yan.site` on AWS Amplify, built by [`amplify.yml`](amplify.yml) from `frontend/`
  with security and caching headers.
- First install, data migration, rollback and logs: [`deploy/README.md`](deploy/README.md).

## Repository layout

| Path | What it is |
|---|---|
| [`src/risk_radar/`](src/risk_radar/README.md) | Backend: FastAPI, services, ingest pipeline, ML, vector and graph adapters, LLM runner. Every package has its own README. |
| [`frontend/`](frontend/README.md) | Web app: React 19, Vite, TypeScript strict, ECharts, canvas effects. |
| `tests/` | Unit and integration tests (pytest) with small fixtures. |
| `tools/` | Offline builders, e.g. the static AI labs files. |
| [`deploy/`](deploy/README.md) | Server setup, release and data export/import scripts. |
| `design/` | Milestone plans and design specs. |
| `docs/media/` | README screenshots. |
| [`docs/report/`](docs/report/report.md) | Course technical report: Markdown source, figures and the built PDF. |
| [`PLAN.md`](PLAN.md) · [`PROGRESS.md`](PROGRESS.md) | Design authority; status ledger, version log and rulings. |

## Contributing

Read [`CLAUDE.md`](CLAUDE.md) first. The short version: services depend on protocols and only `container.py` wires
concrete classes; every class and function gets a one-line docstring; every package has a README with
`Last updated`; third-party exceptions are caught only in adapters; every external call has a timeout; every
deletion is a soft delete with an audit trail; secrets stay in `.env`. Commits follow `vX.Y.Z 📌 <summary>`, with
`PROGRESS.md` and the version updated in the same commit. Everything in the repo is written in English.
