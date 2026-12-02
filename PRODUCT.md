# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

React, pinned by the user for M6 (replaces the Gradio plan in PLAN.md). Build tooling and libraries are delegated
and decided in the M6 design doc; prefer maintained open-source libraries over hand-built widgets. The FastAPI
backend in this repo (`/api/v1`) is the only data source; the frontend holds no AI configuration or API keys.

## Users

- **Builders:** product managers and developers about to ship an AI feature. They have a one-paragraph description
  of the system (often copied from a spec) and want to know, before launch, what went wrong for similar systems
  and what to do about it.
- **Reviewers:** people doing AI vendor procurement or compliance review. They start from a company name or a
  system type and need the incident record and risk mix, with sources they can cite.
- **Course graders:** CS5130 instructors and TAs watching a live demo or opening the app themselves. They judge
  the product in the first minute and look for working depth behind the first screen.
- **Curious public and students:** casual visitors, often on a phone, browsing what kinds of AI harm happen.

## Product Purpose

AI Risk Radar turns a plain-English description of an AI system into its likely risk picture, grounded in real
history: the most similar past incidents from the AI Incident Database, the probability of each MIT risk domain,
a checklist and recommended mitigations from the MIT AI Risk Mitigation Repository, an exportable report, and a
chat assistant whose answers cite incidents. Success: a user who pastes one paragraph understands within seconds
which two or three risks matter most, sees the real incidents that prove it, and leaves with concrete actions.

## Positioning

AIID's own search is keyword-only: you must already know what to look for. Risk Radar matches the meaning of your
system description to 1,832 real incidents and maps them onto the MIT risk taxonomy and mitigation repository, so
the evidence comes to you. Every risk claim traces back to a cited incident or mitigation source.

## Operating Context

- Used at a desk on a laptop or large monitor (desktop-first, 1280–1920 px wide); must stay usable on phones.
- Typical session: paste a description, read the ranked risks, open two or three incidents, export or copy the
  report, maybe ask the assistant a follow-up. Reviewers instead search a company and read its timeline.
- Demo setting: projected or screen-shared, read by people seeing it for the first time.
- No login. Recent assessments are remembered in the browser only (local history), reachable by link.

## Capabilities and Constraints

- Backend endpoints (all under `/api/v1`): incidents (list, detail, history, related via the knowledge graph),
  semantic search, assessments (create, fetch, Markdown report), organizations, analytics (trend by year, top
  organizations, risk distribution, label coverage, organization timeline), mitigations (filter by domain, actor,
  text), active model card, chat sessions with cited answers, health and readiness.
- Assessment input: English text up to 4,000 characters; results include up to 50 similar incidents.
- LLM answers (model fixed server-side) can be unavailable; the backend then returns heuristic results with
  warnings, and the UI must still show the full result and say plainly that the summary is template-based.
- Errors arrive as `{"error": {"code", "message", "details", "request_id"}}`; every one must surface in the
  app's fixed notification area.
- Pages in scope for v0.2.0: Assess (with results and report export), Trends dashboard (at least four
  interactive charts), Company lookup, Incident and mitigation libraries with detail views, Chat assistant
  (side panel reachable from every page), Model card, and HTTP error pages (404, 500, offline).
- Copy is American English only; no Chinese anywhere in the UI. Wording is short, direct, and simple enough for a
  child; icons replace text where meaning stays clear, with details on hover or expand.
- All visual decisions come from fixed token libraries (color, text strings, type styles, components, motion) so
  palette, language, and type can be swapped in one place.
- One warning color is reserved for risk and error meaning and is never used for decoration, branding, or links.

## Brand Commitments

- Name: "AI Risk Radar".
- Data attribution is mandatory wherever the data appears: AI Incident Database (incident text and links) and
  the MIT AI Risk Mitigation Repository (CC BY 4.0, Saeri et al.), plus the MIT AI Risk Repository taxonomy.
- Voice: plain, calm, factual. Never alarmist, never salesy, no hype words.
- Visual direction: undecided; chosen by the user from the M6 style lab.

## Evidence on Hand

- AIID snapshot `backup-20261123100712`: 1,834 incidents listed, 1,832 served by the API (active); 8,191 raw report
  records, 7,379 after cleaning (the figure the UI shows, from `/stats/overview`); 1,496 active incidents carry
  people-made MIT risk labels.
- MIT AI Risk Mitigation Repository (data version 2026-10-08): 2,124 mitigations after cleaning.
- Risk classifier (TF-IDF + logistic regression): macro-F1 0.609 on the seven MIT domains.
- Real assessment outputs can be produced from the running API for any demo description.
- Known data limits (README "Limitations of the data"): dates mostly record public disclosure, not the harm;
  over 95% of reports are in English; 2026 is partial and only about 30% of 2026 incidents carry MIT labels.
- No testimonials, customers, usage numbers, or press exist; none may be invented.

## Product Principles

1. Evidence first: every risk shown links to the incidents or mitigation sources behind it.
2. One box, whole picture: a single description gets the full result with no setup or configuration.
3. Most important first: the top risks and the action to take lead every result; detail waits behind a click.
4. Honest gaps: partial years, label coverage, and template fallbacks are visible where the data appears.
5. Few words: short plain sentences, icons and hover details over paragraphs.

## Accessibility & Inclusion

WCAG 2.2 AA contrast for text and controls in every palette; full keyboard use with visible focus; color never
the only carrier of risk level or status (icon and label too); `prefers-reduced-motion` respected; charts have
text equivalents (table or summary) for screen readers.
