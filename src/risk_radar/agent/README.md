# risk_radar.agent

Citation-backed chat agent over the AI Incident Database: **plan → execute tools in parallel → answer**, using two
single-turn structured LLM calls, each with a deterministic offline fallback, plus persistent chat sessions.

## Modules
| File | Contents |
|---|---|
| `schemas.py` | `PlannedAction` (tool + nullable `query`, `incident_id`, `organization`, `year_from`, `year_to`, `risk_domain` (MIT label), `limit`), `QueryPlan` (`intent`, 1..max actions), `ChatAnswer` (`answer`, `cited_incident_ids`, ≤3 `follow_up_questions`); `build_plan_schema(names, *, max_actions)` derives a strict-schema subclass whose `tool` is a `Literal` of the registered names; `make_action(tool, **args)`. |
| `tools.py` | `Tool` ABC (`name`, `description`, `required_args`, `run(action, ctx)`), `ToolContext`, `ToolResult(tool, evidence, data, error)`, `Evidence(incident_id, title, snippet, score, source)`. Built-ins: `semantic_search`, `incident_lookup`, `related_incidents`, `organization_profile`, `risk_statistics`, `mitigation_search` (only when `default_tools(..., mitigations=...)` gets a `MitigationService`), `ai_usage`, `vendor_disclosures`, `atlas_techniques`, `company_benchmarks` (each only when its service and `sources` are wired); `resolve_organization(organizations, name)`; `default_tools(...)`. |
| `registry.py` | `ToolRegistry(tools)`: `names`, `get`, `describe()` (planner prompt), `validate_action`, `plan_validator` (LLM output validator). |
| `prompts.py` | Planner and answer prompt builders (question, truncated history, evidence, tool data as JSON). |
| `planner.py` | `HeuristicPlanner(registry, *, max_actions)`, `LLMQueryPlanner(llm, registry, *, max_actions)` (purpose `chat_plan`), `PlanOutcome`, `parse_incident_ids`. |
| `composer.py` | `CitationValidator`, `TemplateAnswerComposer`, `LLMAnswerComposer(llm)` (purpose `chat_answer`), `ComposedAnswer`. |
| `agent.py` | `ChatAgent(registry, planner, composer, *, executor, tool_timeout_seconds, history_turns).respond(question, history) -> AgentReply`; `merge_evidence`, `validate_question`. |
| `service.py` | `ChatService(db, agent, *, history_turns)`: `create_session`, `send`, `messages`, `delete_session`; `ChatTurn`, `ChatMessageView`. |
| `factory.py` | `build_chat_service(*, db, llm, incidents, search, organizations, analytics, graph, executor, settings, mitigations=None, usage=None, disclosures=None, atlas=None, benchmarks=None, sources=None)` (optional services add their tools). |

## Flow
1. **Validate**: blank questions or questions longer than 2000 characters → `InputValidationError`.
2. **Plan**: `LLMQueryPlanner` sends the tool catalogue, the last `history_turns` messages and the question; the
   output must match the per-registry schema and pass `ToolRegistry.plan_validator` (known tool, required arguments,
   limit 1..20, valid year range). LLM unavailable → heuristic plan silently; LLM errors (`ExternalServiceError`,
   `LLMFormatError`/`LLMRefusalError`, `OperationTimeoutError`) → heuristic plan + WARNING + reply warning.
   The heuristic planner maps `#123` / `incident 123` to `incident_lookup` + `related_incidents` per id, otherwise
   one `semantic_search` with the question. Keywords then add tools: mitigation words -> `mitigation_search`;
   usage/adoption/automat* -> `ai_usage`; disclos*/threat report/misuse/misalign* -> `vendor_disclosures`;
   attack technique/atlas -> `atlas_techniques`; rating/transparency index/safety index plus an organization name
   (`organization_name`: a vendor name, else a capitalised name after of/for/from/by) -> `company_benchmarks`. The
   first base action (incident lookup or semantic search) is always kept, then the added tools, cut to
   `max_actions` actions.
3. **Execute**: every action is submitted to the shared executor wrapped in `with_current_context` (request id,
   run id and actor are visible in tool threads) and awaited with one shared deadline of `tool_timeout_seconds`.
   A timed-out or failing tool becomes a reply warning (WARNING log; unexpected exceptions ERROR with traceback);
   the reply never fails because of a tool.
4. **Merge**: evidence is de-duplicated by incident id keeping the highest score, sorted best first.
5. **Answer**: `LLMAnswerComposer` sends the question, history, top 15 evidence items and tool data; the
   `CitationValidator` requires a non-empty answer citing only the shown evidence. LLM unavailable or failing →
   `TemplateAnswerComposer` (mode `offline`; WARNING + reply warning on failure), which lists the top 5 evidence
   items with `https://incidentdatabase.ai/cite/<id>/` links (and a statistics line when `risk_statistics` ran, and
   the top 5 mitigations with their sources plus the CC BY attribution when `mitigation_search` ran). The LLM prompt
   tells the model to recommend mitigations from tool data by name and id; citations stay incident ids only.
   Tool warnings are passed to both composers: when every executed tool failed or timed out, the template answer says
   the incident sources are currently unavailable (never "no incidents found"), and the LLM prompt lists
   `unavailable_tools` so the model does not claim absence of data.

## Tools
| Tool | Required | Service | Evidence score |
|---|---|---|---|
| `semantic_search` | `query` | `SimilarIncidentSearch.search` (filters from years / domain, `k ≤ max_k`) | similarity |
| `incident_lookup` | `incident_id` | `IncidentService.get_detail` (description snippet) | 1.0 |
| `related_incidents` | `incident_id` | `GraphStore.related_incidents` + `IncidentRepository.summaries` (inactive dropped) | graph score |
| `organization_profile` | `organization` | `OrganizationService.search` (name, then slugified name) + `profile` | 0.5 |
| `risk_statistics` | – | `AnalyticsService.trend` + `risk_distribution` (data only) | – |
| `mitigation_search` | `query` | `MitigationService.similar` (optional `risk_domain`, `limit ≤ 10`); data `mitigations[]` (id, name, domain, actor, lifecycle stage, source reference/url, score) + `attribution` | – (mitigations are not incidents) |
| `ai_usage` | `query` | `UsageService.context`; data `activities[]` (title, work_area, score, metrics), `occupations[]`, `warnings`, `attribution` | – |
| `vendor_disclosures` | `query` | `DisclosureService.similar` (optional `risk_domain` filter, `limit`); data `disclosures[]` (title, vendor, kind, summary, published_date, report_title, report_url, page_ref, score; never the internal id) + `attribution` | – |
| `atlas_techniques` | `query` | `AtlasService.techniques_for`; data `techniques[]` (atlas_id, name, tactics, mitigation names, score) + `attribution` | – |
| `company_benchmarks` | `organization` | `resolve_organization` + `BenchmarkService.for_organization`; data `organization`, `found`, `ratings[]`, `models`, `attribution` | – |

The four M8 tools return data only: they are not incidents, never go into `cited_incident_ids`, and vendor
disclosures are cited by title and report (self-reported). Their data is compact for the 3,000-char `tool_data`
budget: `ai_usage` keeps the 4 best-matching IWAs and one metric per vendor per IWA: the vendor's usage-share metric (`USAGE_SHARE_METRICS`: OpenAI `share_of_work_messages`, Anthropic `pct` from Claude.ai first, Microsoft `share_user`; else the first metric) at its newest release, as vendor, dataset, metric, value and unit, attributes only the vendors shown, and keeps only SOC group codes/titles;
`vendor_disclosures` keeps a 200-char summary; `company_benchmarks` keeps each source's latest edition and headline
metric (FMTI `total`, FLI `overall_grade`) per rated entity. The attribution lines of every tool result go into a
separate, never-truncated `attribution` prompt field, and `LLMAnswerComposer` appends any of those lines the model
left out of its answer (`results_attribution`), so stored answers always carry them. The template answer lists each kind with its attribution
lines and prints nothing for an organization without ratings or models.

The answer schema is per request (`answer_schema_for(shown_ids)`): `cited_incident_ids` is an integer enum of the
shown evidence ids (`maxItems: 0` without evidence).

Heuristic planner: questions matching mitigat*/safeguard(s)/prevent*/control(s)/"what should we do"
(case-insensitive) also plan `mitigation_search` with the question as query, appended last within `max_actions`.
The LLM answer prompt carries mitigations in their own compact field `mitigations` (id, name, source; 2000-char
budget) separate from `tool_data` (3000 chars), so large tool data never truncates them.

"No results" (unknown incident or organization, graph `NotFoundError`, no hits) is an empty `ToolResult`, never an exception. Adding a tool
means implementing `Tool` and passing it to `ToolRegistry`; the plan schema, prompt and validation follow (OCP).

## Assessment context
`ChatService.create_session(title, assessment_id=None)` validates the id as a UUID (`InputValidationError`), checks
it exists (`NotFoundError`) and stores it on the session. Each `send` of such a session loads the stored result and
builds `assessment_context(result)` (`context.py`): a `ToolResult` named `assessment_context` with the description,
summary headline, top 3 risks with levels, recommended actions and the top 5 matched incidents as evidence. The
agent shows it to the planner as a leading `context` turn and puts it first in the composer's results, so matched
incidents can be cited; the template answer starts with "Your risk check: <headline>".

## Persistence
`send` validates the message, verifies the session and loads the last `history_turns` messages in a short unit of
work, runs the agent outside any transaction, then stores the user message and the assistant message (mode,
citations, plan (`QueryPlan` + `planner`), evidence, LLM call ids) together in ONE unit of work, user first. If the
agent raises, nothing is persisted and the error propagates, so no orphan user turn is left behind.
`ChatTurn` / `ChatMessageView` are frozen dataclasses with `to_dict()`.

## Errors
- `InputValidationError`: invalid question/message, tool arguments, `messages` limit outside 1..200.
- `NotFoundError`: unknown or soft-deleted session (`send`, `messages`, `delete_session`).
- `delete_session` soft-deletes the session and its messages; nothing is physically deleted.
- Database errors propagate unchanged.

Last updated: v0.2.27
