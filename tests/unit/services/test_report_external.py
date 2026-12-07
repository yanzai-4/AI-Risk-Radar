"""Markdown report sections for usage, vendor disclosures and ATLAS, with attribution."""

from __future__ import annotations

from datetime import UTC, date, datetime

from risk_radar.domain.enums import AnswerMode
from risk_radar.domain.external import (
    ActivityUsage,
    AtlasMitigationRef,
    AtlasTechniqueRef,
    DisclosureHit,
    DisclosureRef,
    OccupationUsage,
    UsageContext,
    VendorMetric,
    WorkActivityMatch,
)
from risk_radar.knowledge.sources import SourceCatalog
from risk_radar.services.assessment import AssessmentResult
from risk_radar.services.models import AssessmentRequest
from risk_radar.services.report import ReportExporter

METRIC = VendorMetric(
    "anthropic", "claude_ai", "2026-06-26", date(2026, 4, 1), date(2026, 4, 30), "pct", 2.5, "pct"
)
SHARE = VendorMetric(
    "microsoft",
    "copilot_conversations",
    "v1.1",
    date(2024, 1, 1),
    date(2024, 9, 30),
    "share_user",
    0.012,
    "share",
)
USAGE = UsageContext(
    activities=(
        ActivityUsage(
            WorkActivityMatch(
                "4.A.3.b.1.I02",
                "Program computer systems.",
                "4.A.3.b.1",
                "Working with Computers",
                0.81,
            ),
            (METRIC, SHARE),
        ),
    ),
    occupations=(OccupationUsage("15-0000", "Computer and Mathematical Occupations", ()),),
    source_ids=("onet", "anthropic_aei", "ms_working_with_ai"),
)
DISCLOSURE = DisclosureRef(
    disclosure_id="openai-x",
    vendor="openai",
    kind="threat_case",
    title="Scam centre | phishing scripts",
    summary="Operators polished phishing scripts.",
    mit_subdomain="4.3. Fraud, scams, and targeted manipulation",
    mit_risk_domain="4. Malicious Actors & Misuse",
    ai_role="misused",
    published_date=date(2026, 6, 5),
    report_title="Disrupting malicious uses of AI: June 2026",
    report_url="https://openai.com/report",
    page_ref="p. 14",
)
TECHNIQUE = AtlasTechniqueRef(
    atlas_id="AML.T0051",
    name="LLM Prompt Injection",
    description="Crafted prompts.",
    score=0.7,
    tactics=("Execution",),
    mitigations=(AtlasMitigationRef("AML.M0015", "Adversarial Input Detection"),),
)


def _result(**update: object) -> AssessmentResult:
    """Return a minimal result with the given external fields."""
    base = AssessmentResult(
        assessment_id="a1",
        created_at=datetime(2026, 12, 1, tzinfo=UTC),
        input_hash="h",
        request=AssessmentRequest(description="chatbot", k=3),
        similar_incidents=(),
        ranked_risks=(),
        subdomains=(),
        checklist=(),
        summary=None,
        mode=AnswerMode.OFFLINE,
        warnings=(),
        data_version="v",
        model_version=None,
    )
    return base.model_copy(update=update)


def test_sections_render_with_attribution() -> None:
    """Each section lists its rows and the registry attribution lines."""
    catalog = SourceCatalog()
    md = ReportExporter(catalog).to_markdown(
        _result(
            usage_context=USAGE,
            vendor_disclosures=(DisclosureHit(DISCLOSURE, 0.66),),
            atlas_techniques=(TECHNIQUE,),
        )
    )
    usage_at = md.index("## AI usage for this kind of work")
    vendor_at = md.index("## Vendor-disclosed similar cases")
    atlas_at = md.index("## MITRE ATLAS techniques")
    assert usage_at < vendor_at < atlas_at < md.index("## Versions")
    assert "| Program computer systems. | Working with Computers | 0.810 |" in md
    assert "anthropic claude_ai pct: 2.5% (Apr 2026)" in md
    assert "microsoft copilot_conversations (US users) share_user: 1.2% (Jan 2024-Sep 2024)" in md
    assert "Computer and Mathematical Occupations (15-0000)" in md
    assert "Scam centre \\| phishing scripts" in md
    assert "[Disrupting malicious uses of AI: June 2026](https://openai.com/report)" in md
    assert "openai-x" not in md
    assert (
        "| LLM Prompt Injection (`AML.T0051`) | Execution | Adversarial Input Detection | 0.700 |"
        in md
    )
    for source_id in (
        "onet",
        "anthropic_aei",
        "ms_working_with_ai",
        "disclosures_openai",
        "mitre_atlas",
    ):
        assert catalog.get(source_id).attribution in md
    assert "not part of the risk score" in md


def test_sections_absent_without_data() -> None:
    """A result without external data has none of the three sections."""
    md = ReportExporter(SourceCatalog()).to_markdown(_result())
    assert "## AI usage" not in md
    assert "## Vendor-disclosed" not in md
    assert "## MITRE ATLAS" not in md


def _m(vendor: str, dataset: str, metric: str, month: int, value: float, unit: str = "pct"):
    """Return one 2026 monthly metric."""
    return VendorMetric(
        vendor,
        dataset,
        "2026-06-26",
        date(2026, month, 1),
        date(2026, month, 28),
        metric,
        value,
        unit,
    )


def test_usage_section_shows_latest_share_metric_per_vendor() -> None:
    """Each vendor's newest share metric is shown, by month; only shown vendors credited."""
    api = [_m("anthropic", "1p_api", "ai_autonomy_mean", m, 3.0 + m, "score") for m in (4, 5)]
    claude = [_m("anthropic", "claude_ai", "pct", m, float(m), "pct") for m in (4, 5)]
    microsoft = [_m("microsoft", "copilot_conversations", "share_user", 5, 0.02, "share")]
    metrics = (*api, *claude, *microsoft)
    usage = UsageContext(
        activities=(
            ActivityUsage(WorkActivityMatch("4.A", "Program.", "4", "Computers", 0.8), metrics),
        ),
        occupations=(OccupationUsage("15-0000", "Computer Occupations", metrics),),
        source_ids=("onet", "anthropic_aei", "openai_signals", "ms_working_with_ai"),
    )
    catalog = SourceCatalog()
    md = ReportExporter(catalog).to_markdown(_result(usage_context=usage))
    assert "anthropic claude_ai pct: 5% (May 2026)" in md
    assert "microsoft copilot_conversations (US users) share_user: 2% (May 2026)" in md
    assert "Apr 2026" not in md
    assert "ai_autonomy_mean" not in md
    occupation = next(line for line in md.splitlines() if "(15-0000)" in line)
    assert occupation.count(";") == 1
    assert catalog.get("openai_signals").attribution not in md
    assert catalog.get("ms_working_with_ai").attribution in md


def test_small_shares_keep_three_significant_digits() -> None:
    """Tiny shares and percentages are not rounded to 0.0%."""
    tiny = (
        _m("microsoft", "copilot_conversations", "share_user", 5, 0.000328, "share"),
        _m("anthropic", "claude_ai", "pct", 5, 0.0123, "pct"),
    )
    usage = UsageContext(
        activities=(ActivityUsage(WorkActivityMatch("4.A", "P.", "4", "C", 0.8), tiny),),
        source_ids=("onet",),
    )
    md = ReportExporter(SourceCatalog()).to_markdown(_result(usage_context=usage))
    assert "share_user: 0.0328% (May 2026)" in md
    assert "pct: 0.0123% (May 2026)" in md
