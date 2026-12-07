"""Chat tools over M8 data, heuristic planner keywords and the template answer."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from typing import Any

import pytest

from risk_radar.agent.composer import TemplateAnswerComposer
from risk_radar.agent.planner import (
    ATLAS_TOOL,
    BENCHMARK_TOOL,
    DISCLOSURE_TOOL,
    USAGE_TOOL,
    HeuristicPlanner,
    organization_name,
)
from risk_radar.agent.prompts import DATA_CHARS, build_answer_messages
from risk_radar.agent.registry import ToolRegistry
from risk_radar.agent.schemas import make_action
from risk_radar.agent.tools import (
    AiUsageTool,
    AtlasTechniquesTool,
    CompanyBenchmarksTool,
    ToolContext,
    ToolResult,
    VendorDisclosuresTool,
)
from risk_radar.core.errors import InputValidationError, NotFoundError
from risk_radar.domain.external import (
    ActivityUsage,
    AtlasMitigationRef,
    AtlasTechniqueRef,
    DisclosureHit,
    DisclosureRef,
    OccupationUsage,
    OrgBenchmarks,
    OrgModelStats,
    OrgRating,
    UsageContext,
    VendorMetric,
    WorkActivityMatch,
)
from risk_radar.domain.models import OrganizationRef
from risk_radar.knowledge.sources import SourceCatalog

CTX = ToolContext(question="q")
MISUSE = "4. Malicious Actors & Misuse"


def _ref(disclosure_id: str, vendor: str, domain: str = MISUSE) -> DisclosureRef:
    """Return a sample disclosure."""
    return DisclosureRef(
        disclosure_id=disclosure_id,
        vendor=vendor,
        kind="threat_case",
        title=f"{vendor} phishing case",
        summary="Scripts were polished.",
        mit_subdomain="4.3. Fraud, scams, and targeted manipulation",
        mit_risk_domain=domain,
        ai_role="misused",
        published_date=date(2026, 6, 5),
        report_title=f"{vendor} threat report",
        report_url=f"https://{vendor}.example/report",
        page_ref="p. 3",
    )


class FakeUsage:
    """UsageService stand-in."""

    def context(self, text: str) -> UsageContext:
        """Return one activity with one metric."""
        match = WorkActivityMatch(
            "4.A.3.b.1.I02", "Program computers.", "4.A.3.b.1", "Computers", 0.8
        )
        metric = VendorMetric(
            "anthropic",
            "claude_ai",
            "2026-06-26",
            date(2026, 4, 1),
            date(2026, 4, 30),
            "pct",
            2.5,
            "pct",
        )
        return UsageContext(
            activities=(ActivityUsage(match, (metric,)),), source_ids=("onet", "anthropic_aei")
        )


class FakeDisclosures:
    """DisclosureService stand-in."""

    top_k = 5

    def __init__(self) -> None:
        """Start with no calls."""
        self.k: int | None = None

    def similar(self, text: str, k: int | None = None) -> tuple[DisclosureHit, ...]:
        """Return two hits from two vendors and domains."""
        self.k = k
        return (
            DisclosureHit(_ref("openai-1", "openai"), 0.9),
            DisclosureHit(_ref("meta-1", "meta", "2. Privacy & Security"), 0.7),
        )


class FakeAtlas:
    """AtlasService stand-in."""

    top_k = 5

    def techniques_for(self, text: str, k: int | None = None) -> tuple[AtlasTechniqueRef, ...]:
        """Return one technique."""
        return (
            AtlasTechniqueRef(
                "AML.T0051",
                "LLM Prompt Injection",
                "d",
                0.8,
                ("Execution",),
                mitigations=(AtlasMitigationRef("AML.M0015", "Adversarial Input Detection"),),
            ),
        )


class FakeOrganizations:
    """OrganizationService stand-in with one organization."""

    def search(self, prefix: str, *, limit: int = 10) -> list[OrganizationRef]:
        """Match 'google' by prefix."""
        return [OrganizationRef("google", "Google")] if "google".startswith(prefix.lower()) else []


class FakeBenchmarks:
    """BenchmarkService stand-in."""

    def for_organization(self, slug: str) -> OrgBenchmarks:
        """Return Google's sample data or raise NotFoundError."""
        if slug != "google":
            raise NotFoundError("unknown organization")
        return OrgBenchmarks(
            slug="google",
            ratings=(
                OrgRating(
                    "fmti", "2025-12", "total", 41.0, None, "https://crfm.stanford.edu/fmti/"
                ),
            ),
            models=OrgModelStats(1, 1, "Gemini 2.5 Pro", date(2025, 3, 25), 5e25),
            source_ids=("fmti", "epoch"),
        )


@pytest.fixture
def catalog() -> SourceCatalog:
    """Return the packaged source registry."""
    return SourceCatalog()


def test_ai_usage_tool(catalog: SourceCatalog) -> None:
    """Activities, metrics and attribution go to data; there is no incident evidence."""
    result = AiUsageTool(FakeUsage(), catalog).run(make_action("ai_usage", query="code"), CTX)
    assert result.evidence == ()
    activity = result.data["activities"][0]
    assert (activity["title"], activity["work_area"]) == ("Program computers.", "Computers")
    assert (activity["metrics"][0]["value"], activity["metrics"][0]["unit"]) == (2.5, "pct")
    assert result.data["attribution"] == list(catalog.attribution(["onet", "anthropic_aei"]))


class TinyUsage:
    """UsageService stand-in whose only share is very small."""

    def context(self, text: str) -> UsageContext:
        """Return one activity with a Microsoft share below 0.00005."""
        match = WorkActivityMatch("4.A.4.a.1", "Interpret meaning.", "4.A.4.a", "Talk", 0.7)
        metric = VendorMetric(
            "microsoft",
            "copilot_conversations",
            "2026-01-01",
            date(2025, 1, 1),
            date(2025, 9, 30),
            "share_user",
            0.0000281234,
            "share",
        )
        return UsageContext(
            activities=(ActivityUsage(match, (metric,)),), source_ids=("onet", "ms_working_with_ai")
        )


def test_ai_usage_keeps_tiny_shares(catalog: SourceCatalog) -> None:
    """A share below 0.00005 keeps three significant digits instead of printing as 0."""
    result = AiUsageTool(TinyUsage(), catalog).run(make_action("ai_usage", query="talk"), CTX)
    assert result.data["activities"][0]["metrics"][0]["value"] == 0.0000281


def test_vendor_disclosures_tool_hides_ids_and_filters_domain(catalog: SourceCatalog) -> None:
    """Disclosures are cited by title and source; no internal ids; domain filter applies."""
    service = FakeDisclosures()
    tool = VendorDisclosuresTool(service, catalog)
    result = tool.run(make_action("vendor_disclosures", query="phishing", limit=3), CTX)
    assert [d["title"] for d in result.data["disclosures"]] == [
        "openai phishing case",
        "meta phishing case",
    ]
    assert "openai-1" not in repr(result.data)
    assert result.data["disclosures"][0]["published_date"] == "2026-06-05"
    assert result.data["attribution"] == list(
        catalog.attribution(["disclosures_openai", "disclosures_meta"])
    )
    assert service.k == 3
    filtered = tool.run(
        make_action("vendor_disclosures", query="phishing", risk_domain="2. Privacy & Security"),
        CTX,
    )
    assert [d["vendor"] for d in filtered.data["disclosures"]] == ["meta"]


def test_atlas_tool(catalog: SourceCatalog) -> None:
    """Techniques list tactics and mitigation names with the MITRE attribution."""
    result = AtlasTechniquesTool(FakeAtlas(), catalog).run(
        make_action("atlas_techniques", query="prompt injection"), CTX
    )
    technique = result.data["techniques"][0]
    assert technique["mitigations"] == ["Adversarial Input Detection"]
    assert result.data["attribution"] == list(catalog.attribution(["mitre_atlas"]))


def test_company_benchmarks_tool(catalog: SourceCatalog) -> None:
    """A resolvable name returns ratings and models; an unknown name is an empty result."""
    tool = CompanyBenchmarksTool(FakeBenchmarks(), FakeOrganizations(), catalog)
    found = tool.run(make_action("company_benchmarks", organization="Google"), CTX)
    assert found.data["found"] is True
    assert found.data["ratings"][0]["value_num"] == 41.0
    assert found.data["models"]["latest_model"] == "Gemini 2.5 Pro"
    assert found.data["attribution"] == list(catalog.attribution(["fmti", "epoch"]))
    missing = tool.run(make_action("company_benchmarks", organization="Nobody Inc"), CTX)
    assert missing.data == {"organization": "Nobody Inc", "found": False}


@pytest.mark.parametrize(
    ("tool", "action"),
    [
        (lambda c: AiUsageTool(FakeUsage(), c), make_action("ai_usage")),
        (lambda c: VendorDisclosuresTool(FakeDisclosures(), c), make_action("vendor_disclosures")),
        (lambda c: AtlasTechniquesTool(FakeAtlas(), c), make_action("atlas_techniques")),
        (
            lambda c: CompanyBenchmarksTool(FakeBenchmarks(), FakeOrganizations(), c),
            make_action("company_benchmarks"),
        ),
    ],
)
def test_required_arguments(catalog: SourceCatalog, tool: Any, action: Any) -> None:
    """Missing required arguments are validation errors."""
    with pytest.raises(InputValidationError):
        tool(catalog).run(action, CTX)


# ------------------------------------------------------------------------- planner


@pytest.fixture
def registry(fakes: Any) -> ToolRegistry:
    """Registry with semantic search plus the four M8 tools."""
    tools = []
    for name, required in (
        ("semantic_search", ("query",)),
        (USAGE_TOOL, ("query",)),
        (DISCLOSURE_TOOL, ("query",)),
        (ATLAS_TOOL, ("query",)),
        (BENCHMARK_TOOL, ("organization",)),
    ):
        tool = fakes.StaticTool(name)
        tool.required_args = required
        tools.append(tool)
    return ToolRegistry(tools)


@pytest.mark.parametrize(
    ("question", "tool"),
    [
        ("How widely is AI adoption happening for coding work?", USAGE_TOOL),
        ("Can AI automate invoice processing?", USAGE_TOOL),
        ("Which threat reports disclosed phishing with chatbots?", DISCLOSURE_TOOL),
        ("Any misalignment cases in agents?", DISCLOSURE_TOOL),
        ("What attack techniques target LLM apps?", ATLAS_TOOL),
        ("Show the ATLAS entries for prompt injection", ATLAS_TOOL),
        ("What is the transparency index score of OpenAI?", BENCHMARK_TOOL),
        ("Safety index rating for Anthropic", BENCHMARK_TOOL),
    ],
)
def test_keywords_add_tools(registry: ToolRegistry, question: str, tool: str) -> None:
    """Each keyword family adds its tool after the semantic search."""
    plan = HeuristicPlanner(registry, max_actions=3).plan(question, []).plan
    names = [a.tool for a in plan.actions]
    assert names[0] == "semantic_search"
    assert tool in names


def test_benchmark_needs_an_organization(registry: ToolRegistry) -> None:
    """Without a recognisable organization the benchmark tool is not planned."""
    plan = HeuristicPlanner(registry, max_actions=3).plan("what does a rating mean", []).plan
    assert BENCHMARK_TOOL not in [a.tool for a in plan.actions]


def test_plan_respects_max_actions(registry: ToolRegistry) -> None:
    """Many intents are truncated to max_actions, keeping the added tools first."""
    question = "threat reports, attack techniques and the transparency index of Meta"
    plan = HeuristicPlanner(registry, max_actions=2).plan(question, []).plan
    assert len(plan.actions) == 2


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("rating of OpenAI", "openai"),
        ("safety index for microsoft please", "microsoft"),
        ("transparency index for Stability AI", "Stability AI"),
        ("what is a rating", None),
    ],
)
def test_organization_name(question: str, expected: str | None) -> None:
    """Vendor names are found case-insensitively; other capitalised names after 'of/for'."""
    assert organization_name(question) == expected


# ------------------------------------------------------------------------- composer


def test_template_lists_external_data(catalog: SourceCatalog) -> None:
    """The offline answer lists each data kind with sources and never shows disclosure ids."""
    results = [
        AiUsageTool(FakeUsage(), catalog).run(make_action("ai_usage", query="x"), CTX),
        VendorDisclosuresTool(FakeDisclosures(), catalog).run(
            make_action("vendor_disclosures", query="x"), CTX
        ),
        AtlasTechniquesTool(FakeAtlas(), catalog).run(
            make_action("atlas_techniques", query="x"), CTX
        ),
        CompanyBenchmarksTool(FakeBenchmarks(), FakeOrganizations(), catalog).run(
            make_action("company_benchmarks", organization="google"), CTX
        ),
    ]
    text = TemplateAnswerComposer().compose("q", [], [], results).answer.answer
    assert "AI usage for this kind of work" in text
    assert "Program computers. (Computers): anthropic pct 2.5" in text
    assert "- openai phishing case - openai threat report (https://openai.example/report)" in text
    assert "openai-1" not in text
    assert "LLM Prompt Injection (AML.T0051)" in text
    assert "fmti 2025-12 total: 41.0" in text
    assert catalog.get("mitre_atlas").attribution in text
    assert "No matching incidents" not in text


def test_template_skips_empty_external_results() -> None:
    """Empty tool data adds nothing and the no-incident message still appears."""
    empty = ToolResult(tool="vendor_disclosures", data={"disclosures": []})
    text = TemplateAnswerComposer().compose("q", [], [], [empty]).answer.answer
    assert "No matching incidents" in text


def test_plan_keeps_a_base_action(registry: ToolRegistry, fakes: Any) -> None:
    """Added tools never push out the explicit incident lookup or the semantic search."""
    lookup = fakes.StaticTool("incident_lookup")
    lookup.required_args = ("incident_id",)
    tools = [registry.get(name) for name in registry.names]
    with_lookup = ToolRegistry([*tools, lookup])
    question = "For incident 42, how do we prevent misuse of automated systems?"
    plan = HeuristicPlanner(with_lookup, max_actions=2).plan(question, []).plan
    names = [a.tool for a in plan.actions]
    assert len(names) == 2
    assert names[0] == "incident_lookup"
    many = "threat reports, attack techniques and the transparency index of Meta"
    plan = HeuristicPlanner(registry, max_actions=2).plan(many, []).plan
    assert plan.actions[0].tool == "semantic_search"


# ------------------------------------------------------------------- prompt budget


#: The usage-share metric each vendor publishes (Google has none: the first metric is kept).
SHARE_METRICS = {
    "openai": "share_of_work_messages",
    "anthropic": "pct",
    "microsoft": "share_user",
}


class BigUsage:
    """Usage stand-in at production size: 5 IWAs, 4 vendors x 6 metrics x 3 releases each."""

    def context(self, text: str) -> UsageContext:
        """Return a large context."""
        metrics = tuple(
            VendorMetric(
                vendor,
                f"{vendor}_dataset_name",
                f"release-{r}",
                date(2024 + r, 1, 1),
                date(2024 + r, 6, 30),
                metric,
                10.0 + r,
                "score" if metric.startswith("a") else "pct",
            )
            for vendor in ("openai", "anthropic", "google", "microsoft")
            for metric in (
                "ai_autonomy_mean",
                "completion_user",
                *([SHARE_METRICS[vendor]] if vendor in SHARE_METRICS else []),
                *(f"x_metric_{n}" for n in range(3)),
            )
            for r in range(3)
        )
        activities = tuple(
            ActivityUsage(
                WorkActivityMatch(
                    f"4.A.{i}", f"Activity title number {i} " * 3, "4.A", "Area", 0.7
                ),
                metrics,
            )
            for i in range(5)
        )
        occupations = tuple(
            OccupationUsage(f"{i}-0000", f"Occupation group {i}", metrics) for i in range(11, 16)
        )
        return UsageContext(
            activities=activities,
            occupations=occupations,
            source_ids=(
                "onet",
                "anthropic_aei",
                "openai_signals",
                "google_atlas",
                "ms_working_with_ai",
            ),
        )


class BigBenchmarks:
    """Benchmark stand-in with 44 ratings over two editions per source, FLI first."""

    def for_organization(self, slug: str) -> OrgBenchmarks:
        """Return many ratings."""
        ratings = tuple(
            OrgRating(source, edition, metric, 50.0, "B", "https://example.org/x", entity)
            for source, editions, metrics in (
                (
                    "fli_index",
                    ("2025-summer", "2026-summer"),
                    ("overall_grade", *[f"d{i}" for i in range(10)]),
                ),
                ("fmti", ("2024-05", "2025-12"), ("total", *[f"i{i}" for i in range(10)])),
            )
            for edition in editions
            for metric in metrics
            for entity in ("Google",)
        )
        return OrgBenchmarks(
            slug="google",
            ratings=ratings,
            models=OrgModelStats(40, 12, "Gemini 2.5 Pro", date(2025, 3, 25), 5e25),
            source_ids=("fmti", "fli_index", "epoch"),
        )


class BigDisclosures(FakeDisclosures):
    """Disclosure stand-in returning 5 hits with long summaries."""

    def similar(self, text: str, k: int | None = None) -> tuple[DisclosureHit, ...]:
        """Return five long hits."""
        long = "Operators used the model to translate and polish phishing scripts. " * 12
        return tuple(
            DisclosureHit(replace(_ref(f"id-{i}", vendor), summary=long), 0.8)
            for i, vendor in enumerate(("openai", "anthropic", "google", "microsoft", "meta"))
        )


def test_tool_data_fits_budget_and_attribution_survives(catalog: SourceCatalog) -> None:
    """Each M8 tool's data fits the tool_data budget; every attribution line reaches the prompt."""
    results = [
        AiUsageTool(BigUsage(), catalog).run(make_action("ai_usage", query="x"), CTX),
        VendorDisclosuresTool(BigDisclosures(), catalog).run(
            make_action("vendor_disclosures", query="x", limit=5), CTX
        ),
        AtlasTechniquesTool(FakeAtlas(), catalog).run(
            make_action("atlas_techniques", query="x"), CTX
        ),
        CompanyBenchmarksTool(BigBenchmarks(), FakeOrganizations(), catalog).run(
            make_action("company_benchmarks", organization="google"), CTX
        ),
    ]
    for result in results:
        data = {k: v for k, v in result.data.items() if k != "attribution"}
        assert len(json.dumps(data, default=str)) <= DATA_CHARS, result.tool
    ratings = results[3].data["ratings"]
    assert {(r["source"], r["edition"], r["metric"]) for r in ratings} == {
        ("fli_index", "2026-summer", "overall_grade"),
        ("fmti", "2025-12", "total"),
    }
    payload = json.loads(build_answer_messages("q", [], [], results)[1].content)
    expected = {line for r in results for line in r.data["attribution"]}
    assert expected <= set(payload["attribution"])
    assert "attribution" not in payload["tool_data"]


def test_benchmarks_without_data_print_nothing(catalog: SourceCatalog) -> None:
    """An organization with no ratings and no models adds no template lines."""

    class Empty:
        """Benchmark stand-in without data."""

        def for_organization(self, slug: str) -> OrgBenchmarks:
            """Return nothing."""
            return OrgBenchmarks(slug="google")

    result = CompanyBenchmarksTool(Empty(), FakeOrganizations(), catalog).run(
        make_action("company_benchmarks", organization="google"), CTX
    )
    text = TemplateAnswerComposer().compose("q", [], [], [result]).answer.answer
    assert "External ratings" not in text


@pytest.mark.parametrize("question", ["rating of AI systems", "safety index for The AI"])
def test_generic_words_are_not_organizations(question: str) -> None:
    """Generic capitalised words alone are not organization names."""
    assert organization_name(question) is None


def test_tool_data_budget_is_shared_per_tool(catalog: SourceCatalog) -> None:
    """Three large M8 tools each keep a non-empty slice; the total stays within DATA_CHARS."""
    results = [
        AiUsageTool(BigUsage(), catalog).run(make_action("ai_usage", query="x"), CTX),
        VendorDisclosuresTool(BigDisclosures(), catalog).run(
            make_action("vendor_disclosures", query="x", limit=5), CTX
        ),
        CompanyBenchmarksTool(BigBenchmarks(), FakeOrganizations(), catalog).run(
            make_action("company_benchmarks", organization="google"), CTX
        ),
    ]
    payload = json.loads(build_answer_messages("q", [], [], results)[1].content)
    pieces = payload["tool_data"].split("\n")
    assert len(payload["tool_data"]) <= DATA_CHARS
    for result, piece in zip(results, pieces, strict=True):
        assert piece.startswith(f'{{"tool": "{result.tool}", "data": {{')
        assert len(piece) > len(f'{{"tool": "{result.tool}", "data": {{')
    benchmarks = json.loads(pieces[2])
    assert benchmarks["data"]["ratings"]
    expected = {line for r in results for line in r.data["attribution"]}
    assert expected <= set(payload["attribution"])


def test_mitigation_attribution_is_one_prompt_line() -> None:
    """The mitigation attribution reaches the prompt as one line, not as characters."""
    from risk_radar.mitigations.schema import ATTRIBUTION as MITIGATION_ATTRIBUTION

    result = ToolResult(
        tool="mitigation_search",
        data={"mitigations": [], "attribution": [MITIGATION_ATTRIBUTION]},
    )
    legacy = ToolResult(tool="risk_statistics", data={"attribution": MITIGATION_ATTRIBUTION})
    payload = json.loads(build_answer_messages("q", [], [], [result, legacy])[1].content)
    assert payload["attribution"] == [MITIGATION_ATTRIBUTION]


def test_usage_keeps_several_vendors_and_attributes_only_them(catalog: SourceCatalog) -> None:
    """Each activity shows metrics from every vendor with data; attribution names only those."""
    result = AiUsageTool(BigUsage(), catalog).run(make_action("ai_usage", query="x"), CTX)
    for activity in result.data["activities"]:
        vendors = {m["vendor"] for m in activity["metrics"]}
        assert vendors == {"openai", "anthropic", "google", "microsoft"}
        assert all("dataset" in m for m in activity["metrics"])
        kept = {m["vendor"]: m for m in activity["metrics"]}
        for vendor, metric in SHARE_METRICS.items():
            assert (kept[vendor]["metric"], kept[vendor]["unit"]) == (metric, "pct")
            assert kept[vendor]["value"] == 12.0
        assert (kept["google"]["metric"], kept["google"]["unit"]) == ("ai_autonomy_mean", "score")
    only_anthropic = AiUsageTool(FakeUsage(), catalog).run(make_action("ai_usage", query="x"), CTX)
    assert only_anthropic.data["attribution"] == list(
        catalog.attribution(["onet", "anthropic_aei"])
    )


def test_template_marks_us_only_datasets() -> None:
    """Metrics from US-only datasets are labelled in the offline answer."""
    data = {
        "activities": [
            {
                "title": "T",
                "work_area": "W",
                "metrics": [
                    {"vendor": "openai", "dataset": "signals_iwa_us", "metric": "m", "value": 1},
                    {
                        "vendor": "microsoft",
                        "dataset": "copilot_conversations",
                        "metric": "s",
                        "value": 2,
                    },
                    {"vendor": "anthropic", "dataset": "claude_ai", "metric": "pct", "value": 3},
                ],
            }
        ]
    }
    text = TemplateAnswerComposer().compose("q", [], [], [ToolResult(tool="ai_usage", data=data)])
    line = text.answer.answer
    assert "openai (US users) m 1" in line
    assert "microsoft (US users) s 2" in line
    assert "anthropic pct 3" in line


@pytest.mark.parametrize(
    ("question", "expected"),
    [("ratings for xAI", "xAI"), ("transparency index of iFlytek Co", "iFlytek Co")],
)
def test_organization_name_allows_inner_capitals(question: str, expected: str) -> None:
    """Names that start lower-case but contain a capital (xAI, iFlytek) are recognised."""
    assert organization_name(question) == expected
