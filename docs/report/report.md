# AI Risk Radar: Technical Report

**Ziyu Yan and Robert Zhou**

CS5130 Applied Programming and Data Processing for AI, Final Project, December 16, 2026

Live app: <https://riskradar.ryan-yan.site> &nbsp;|&nbsp; Code: <https://github.com/yanzai-4/AI-Risk-Radar>

## 1. Executive Summary

AI Risk Radar is a web app for teams that are about to launch an AI product and want to know how similar products have already failed. The user types one paragraph describing the product. The app returns a score for each of seven risk types, the ten most similar past incidents with links to the news reports behind them, and recommended fixes for the three highest risks. Trend pages and a chat panel let the user explore the same data further.

The data comes from the AI Incident Database (AIID), a public collection of real cases where an AI system caused harm, and from the MIT AI Risk Repository, which supplies the seven risk types and a list of known mitigations. A pandas pipeline cleans these files and writes them to MySQL, Qdrant (vector search) and Neo4j (a graph of incidents and companies). The backend is Python with FastAPI, 17 packages and about 26,000 lines. The frontend is React with ECharts.

Each risk score is computed in code. Three quarters comes from a scikit-learn classifier trained on the 1,496 incidents that the MIT AI Incident Tracker has labeled (with a language-model pipeline, not by hand), and one quarter from the labels of the ten retrieved incidents. A language model only writes the summary text. Main results:

- The cleaned dataset holds 1,832 incidents, 7,379 news reports and 2,124 mitigations, and every dropped or repaired row is counted (Section 4).
- The best of three classifiers reaches a macro-F1 of 0.609 over seven classes in 5-fold cross-validation. With the retrieved incidents added, the true risk type is among the top three scores for 94% of held-out incidents.
- 1,076 unit tests pass and cover 97% of the backend lines. Another 25 integration tests run against real databases.
- The app is deployed, and GitHub Actions deploys a backend change only after the linter and the tests pass.

## 2. Problem Statement & Use Case

AIID lists 8 incidents for 2012 and 474 for 2025. Some of that growth is better reporting, but the cases also repeat: chatbots that give unsafe advice, deepfake fraud, hiring tools that screen out the wrong people. Each entry is documented harm to real people, and a team building something similar could learn from it before launch. In practice the relevant cases are hard to find. A keyword search only returns incidents that use the same words as the query, so a team building a "symptom checker" will miss a case written up as a "medical chatbot".

We had three kinds of users in mind: AI product teams who want a quick risk review before launch, compliance or procurement reviewers who have to judge a product they did not build, and students or researchers who want to see how AI harm changes by year, risk type and company.

Here is one real run. We entered: "A chatbot in our hospital app asks patients about their symptoms and tells them whether to go to the emergency room, see a doctor, or stay home." Safety and failures came back as High (26 out of 100), and bias and toxicity (22) and human-AI interaction (18) as Elevated. The closest match, at 70% similarity, was incident #631, in which the support chatbot of the delivery company DPD swore at customers and criticized its own company. The result shows what went wrong for similar systems. It is not evidence that a product is safe.

## 3. System Architecture & Design

![Figure 1](figures/architecture.svg)

*Figure 1. Architecture. Services depend on the dashed interfaces, and `container.py` is the only module that builds the adapters under them. The pipeline fills the three stores ahead of time.*

**Layers.** The web app calls a REST API, which validates input and turns errors into HTTP status codes. The logic sits in the service layer, one class per feature. Services never import a database driver or the OpenAI client. They receive interfaces (`typing.Protocol` or abstract base classes), and adapters behind those interfaces do the outside calls.

**Data flow of one risk check.**

1. `SimilarIncidentSearch` turns the text into a 384-number vector with a small embedding model (`bge-small-en-v1.5`), asks Qdrant for the ten nearest incidents and loads their rows from MySQL.
2. `SklearnRiskModel.predict_proba` gives a probability for each of the seven risk types.
3. `RiskAssessmentService` computes `score = 0.75 * probability + 0.25 * neighbor share`, where the neighbor share is the similarity-weighted fraction of the ten incidents with that label. A score of 0.25 or more is High, and 0.12 or more is Elevated.
4. The top three risk types select mitigations from the MIT library.
5. The language model writes a summary from the ten incidents. `SummaryCitationValidator` rejects a summary that cites any other incident.

*Table 1. Main classes.*

| Class | Package | Responsibility |
|---|---|---|
| `CleanSnapshotBuilder` | `ingestion` | Runs the cleaners; returns DataFrames and a `DataQualityReport`. |
| `IngestionPipeline` | `pipeline` | Runs the stages and skips a stage whose input has not changed. |
| `ModelTrainer`, `SklearnRiskModel` | `ml` | Trains and compares three classifiers; serves the best one. |
| `RiskAssessmentService` | `services` | Builds the risk report (the five steps above). |
| `ChatAgent`, `Tool` | `agent` | Picks tools for a question, runs them and writes a cited answer. |

Inheritance is clearest in the chat. `Tool` is an abstract base class whose public `run()` validates the arguments and then calls the abstract `_run()`. Each of the ten tools is a subclass that implements only `_run()`.

**Three ways to retrieve data.** SQL on MySQL answers exact questions such as one incident by ID or counts per year. Vector search on Qdrant followed by the language model is retrieval-augmented generation (RAG), which produces the similar incidents and the summary. Neo4j stores incidents, companies and risk types as a graph, so from one incident it can find others that share a deployer, a risk subtype or a harmed party. The chat passes those to the language model (GraphRAG). The cost is three services to run.

**Design rationale.** Four decisions shaped the code.

- *Interfaces instead of concrete classes.* Unit tests replace Qdrant, Neo4j and the language model with in-memory fakes. That is why 1,076 tests run in about two minutes without a database or network.
- *Scores come from code.* A language model can give a different number for the same text on two runs, and we could not write a test for that. With the formula, the same input gives the same score, and each score traces back to a probability and ten named incidents. We first weighted the two parts equally. On 25 held-out splits the macro-F1 was 0.600 for the classifier alone, 0.528 for the neighbors alone, 0.580 for the equal blend and 0.608 for 0.75/0.25, so we changed the weights.
- *The pipeline is idempotent.* Each stage stores a fingerprint of its input and skips input it has already processed, and writes are upserts keyed by ID. The first full import took about 106 seconds. A second run on the same snapshot took 0.2 seconds, so a failed run can simply be started again.
- *One failure should not take down the page.* Every external call has a timeout and a retry policy. If Neo4j is down, an incident page loads without its related incidents and shows a warning. If the language model is down, a template writes the summary and the page says so.

## 4. Data Processing with pandas

**Loading.** `AiidCsvReader` reads six CSV files from the AIID snapshot of November 23, 2026. Every cell is read as a string (`dtype="string"`) so that pandas cannot silently turn an ID into a float. A missing required column raises `DataQualityError`. `reports.csv` is read in chunks of 2,000 rows with only the columns we use.

**Cleaning.** Each table has a cleaner class, and `DataQualityReport` counts what each rule dropped or repaired.

*Table 2. Cleaning results on the real data.*

| Table | Rule | Action | Rows |
|---|---|---|---|
| News reports (8,191 raw) | No URL, so there is no source to show | Dropped | 812 |
| Mitigations (2,206 raw) | Blank definition, filled from "Additional information" | Repaired | 402 |
| Mitigations | No definition at all | Dropped | 82 |
| Incident-organization links | Same incident, organization and role twice | Dropped | 23 |
| Incidents (1,834 listed) | Marked as a duplicate of another incident | Kept, flagged | 2 |

The two flagged incidents are left out of every count, which gives the 1,832 used in the app. The mitigation rule was a judgment call. Dropping every row without a definition would have lost 484 rows, 22% of the library, so we fill what we can from another column.

**Transformations.** Dates go through `pd.to_datetime(..., errors="coerce")`, so an invalid date becomes `NaT` instead of raising. AIID stores the organizations of an incident as a JSON list in one cell, and the cleaner turns these into one row per incident, organization and role. Names pass through an alias map (`facebook` becomes `meta`) so a company is not counted twice.

**Analysis.** `IncidentAnalytics` takes the clean frames and returns one DataFrame per chart. The trend is a `groupby`:

```python
frame = (
    df.assign(period=period.to_numpy())
    .groupby(["period", "risk_domain", "label_source"], as_index=False)
    .size()
    .rename(columns={"size": "count"})
    .sort_values(["period", "risk_domain", "label_source"], ignore_index=True)
)
```

Top organizations use `groupby("organization_slug")["incident_id"].nunique()`, and the company timeline is a `merge` of the links table with the incidents table. Only 82% of incidents have a risk label in the snapshot. The charts show the classifier's prediction for the rest only when the user turns on "Include model guesses", and those rows keep a separate `label_source`.

**Validation.** Checks happen at three points: required columns when a file is loaded, a column contract on the clean frames before they are written to the database, and user parameters before any computation. A start year after the end year, an unknown risk type or a top-N outside 1 to 100 raises `InputValidationError`, which the API returns as a 400 response with a readable message.

## 5. Visualization Strategy

Each chart answers one question and has at least one control (Table 3, Figure 2). The seven risk types keep the same colors everywhere, and the trend charts have a button that switches each one to a plain table.

*Table 3. Four of the charts.*

| Chart | Question it answers | Type | User interaction |
|---|---|---|---|
| (a) Incidents per year | Is AI harm growing, and in which risk types? | Stacked bars | Year range, risk-type chips, "Include model guesses" switch |
| (b) Year and risk type | Which risk grew in which year? | Heatmap | Same filters; hover for the count |
| (c) Top organizations | Who appears most often? | Ranked list with sparklines | Developers or Deployers toggle; click a row for the company page |
| (d) Risk scores | What are the main risks of my product? | Split bars and a radar | Follows the text entered; click an incident chip to open it |

We chose stacked bars for (a) because the data are counts per whole year and the mix inside each bar matters as much as its height. The 2026 bar is hatched and labeled "so far" because the snapshot ends in November. For (b) a heatmap fits because seven risk types over fifteen years is 105 numbers, and a grid is easier to scan than seven crossing lines. The jump in misuse stands out: 65 incidents in 2023, 155 in 2024 and 237 in 2025. In (d) each bar is split into the classifier part and the similar-incident part, so the user can see where a score comes from.

![Figure 2](figures/visualizations.png)

*Figure 2. The four charts from Table 3, captured from the live site.*

Chart (c) also showed us a weakness in the data. The top "developers" are generic AIID entries such as "Deepfake technology developers" (457 incidents), with OpenAI only third (205). We kept the original names.

## 6. AI Tools Usage

We used one AI tool, Claude Code, Anthropic's command-line coding agent, and no other assistant.

**What it did.** Claude Code wrote most of the code in this repository. We worked with it from December 1 to December 16, in about 80 prompts. It drafted the project plan, implemented the backend packages and their tests, built the React frontend, set up deployment and CI, and wrote first drafts of the README, the slides and this report.

**What we did.** We chose the dataset. Robert wrote the first version of the snapshot download script before we brought the tool in, and it was later rewritten into the `SnapshotDownloader` class. We set the goal, a working web app that solves a real problem for its user, picked the risk-check idea from the directions the tool proposed and added the chat assistant to it. We set the engineering rules, chose which extra data sources to add and which planned features to cut, and picked the visual design after rejecting the first round of mockups entirely. A large share of our prompts were corrections after looking at the live site, usually with a screenshot attached.

**How we checked its output.**

- *Written rules.* `CLAUDE.md` in the repository is a working agreement the tool reads at the start of each session: every function needs a docstring, tests must cover normal, edge and invalid input, and tests may not touch the network. Each step had to pass pytest and ruff before it was committed.
- *Independent review.* After each milestone a separate review pass read the code with a fresh context. The first backend review found 12 defects. For example, a language-model timeout did not fall back to the template summary, and fallback results were being cached as if they were real ones. Each fix came with a regression test.
- *Real data.* A later review ran the new search features on the real collections and found that a similarity threshold of 0.55 was too low: a description of a weather forecast app got five "similar" vendor cases. The thresholds were recalibrated to 0.66 and 0.65.
- *Security review and our own eyes.* A review of the frontend found four issues, including an unescaped incident title in a chart tooltip. We also went through every page on the live site ourselves and sent back whatever looked wrong.
- *Claims against sources.* The tool's drafts of the site, the slides and this report said the training labels were assigned by people. A check of the snapshot file and the tracker's documentation showed that a language-model pipeline produced them, and we corrected the text.

What we took from this is that passing tests were necessary but not enough. The worst mistakes passed the tests and were only caught by a reviewer or by real data.

## 7. Testing & Future Enhancements

The backend has 1,076 unit tests and 25 integration tests in 117 test files. Line coverage of the unit suite is 97% (12,472 statements, 360 missed). Unit tests need no services. Integration tests are marked with `@pytest.mark.integration` and run against MySQL, Qdrant and Neo4j in Docker.

*Table 4. Examples of tests for normal, edge and invalid input, and for a failing service.*

| Kind | Test | What it checks |
|---|---|---|
| Normal | `test_yearly_trend_counts` | Five known incidents give a total of five. |
| Edge | `test_empty_inputs` | Empty tables give an empty frame, no exception. |
| Invalid | `test_validation_errors` | A bad unit, `n=0` or reversed years raise an error. |
| Failure | `test_related_incidents_degrade_when_graph_down` | Neo4j down: empty list and a warning, not a 500. |

Other tested edge cases include a pipeline stage that is run twice, a duplicate chain that loops back on itself and malformed JSON lists.

**Limitations.**

- AIID dates mostly record when an incident became public, so the trend partly measures media attention.
- Over 95% of the reports are in English. Harm reported in other languages is under-counted.
- 2026 is a partial year, and only about 30% of its incidents have a tracker label so far.
- The labels we train on were produced by another model, so 0.609 measures agreement with the tracker, and we do not know the tracker's own error rate.
- The High and Elevated thresholds (0.25 and 0.12) are fixed values that we have not checked against expert judgment, and we have no measure of search quality yet.

**Proposed improvements.** First, build a small labeled set of descriptions with their relevant incidents and report precision at 10 for the search. Second, send the classifier's least confident predictions to human reviewers and retrain. Third, add incident sources in other languages. Fourth, let users save a check and get an alert when a new similar incident is added.

## References

- McGregor, S. (2021). Preventing Repeated Real World AI Failures by Cataloging Incidents: The AI Incident Database. IAAI-21. Data: <https://incidentdatabase.ai>, snapshot `backup-20261123100712`, CC BY-SA 4.0.
- MIT AI Risk Repository and AI Risk Mitigation Repository, MIT AI Risk Initiative, <https://airisk.mit.edu>, CC BY 4.0.
- MIT AI Incident Tracker, the source of the risk-type labels in the AIID snapshot, <https://airisk.mit.edu/ai-incident-tracker>.
