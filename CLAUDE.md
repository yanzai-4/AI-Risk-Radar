# AI Working Agreement — AI Risk Radar

Read these first, every session: `PLAN.md` (design authority), `PROGRESS.md` (status ledger), then the `README.md` of every package you touch.

## Language
- Everything in the repository is English: code, comments, docstrings, every Markdown file (including `PLAN.md`, `PROGRESS.md` and `design/`), commit messages, API docs, test data. No Chinese characters or full-width punctuation anywhere.
- Style: plain, natural, direct. Say the point; no filler.
- Replies to the user in chat: Chinese.

## Environment (Windows)
- Python: `.venv/Scripts/python.exe` (create with `py -3 -m venv .venv`; the bare `python` command is a Microsoft Store stub).
- Install: `.venv/Scripts/python.exe -m pip install -r requirements.txt`
- Services: `docker compose up -d` (MySQL 8.4 on host port 3316, Qdrant 1.20, Neo4j 2026.10); add `--profile test` to also start the throw-away `neo4j-test` container (port 7688). Credentials in `.env` (copy `.env.example`; keep LF line endings).
- Unit tests (no services): `.venv/Scripts/python.exe -m pytest`
- Integration tests: `.venv/Scripts/python.exe -m pytest -m integration` (they only touch the `risk_radar_test` database, the `neo4j-test` container and throw-away Qdrant collections — never application data).
- Lint: `.venv/Scripts/python.exe -m ruff check src tests` and `ruff format --check src tests`
- Remote: `origin` = https://github.com/yanzai-4/cs5130-ai-risk-radar (PUBLIC). Push `main` after each committed step; run a secret scan first (`git ls-files` must not list `.env`, `data/`, `logs/`, `artifacts/`).

## Code rules
- SOLID; services depend on Protocols/ABCs; only `container.py` wires concrete classes.
- Every class and every function/method gets a one-line English docstring (what it does, not how).
- Every package has a `README.md`: purpose, main classes, invariants, `Last updated: vX.Y.Z`. Update it in the same commit as the code.
- Third-party exceptions are caught only in adapters and re-raised as `risk_radar.core.errors` types with `raise ... from exc`.
- Every external call has a timeout; transient failures go through `RetryPolicy`; LLM calls go through `StructuredOutputRunner` only.
- Log with `risk_radar.core.logging.get_logger(__name__)`; DEBUG detail, INFO milestones, WARNING retries/fallbacks/data repairs, ERROR failures with `exc_info`.
- Thread safety: no module-level mutable state; one SQLAlchemy session per unit of work; lazy singletons behind locks.
- Database: every deletion is a soft delete; audit columns + `audit_log` are mandatory; queries are parameterised; keyset pagination; batch writes of 1000.
- Secrets live only in `.env` (git-ignored). Never print or log key values; `SecretStr` everywhere.
- Tests: pytest, deterministic, no network; cover normal, edge and invalid inputs; fakes live in `tests/`, never in `src/` (exception: `HashingEmbedder`, a real offline fallback).

## Versioning and commits
- Version source of truth: `src/risk_radar/__init__.py` (`__version__`). Start: `0.0.0`.
- Small step: bump patch (`0.0.x`). Milestone: bump minor (`0.x.0`).
- Commit after every step. Subject: `vX.Y.Z 📌 <short summary>`. Body: bullet list of what changed and why, written for the next AI.
- After each step: run the step's tests + ruff, tick the step in `PROGRESS.md`, add a version-log row, then commit.

## Parallel work
- Sub-agents edit only the directories assigned to them; shared contracts (`core/`, `cache/`, `domain/`, `db/models.py`, `*/base.py`, `ingestion/schema.py`) change only via the main thread.
- Record every design deviation as a `Ruling:` line in `PROGRESS.md`.
