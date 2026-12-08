"""Markdown export of an assessment result."""

from __future__ import annotations

from collections.abc import Sequence

from risk_radar.domain.external import VendorMetric
from risk_radar.knowledge.sources import SourceCatalog
from risk_radar.mitigations.schema import ATTRIBUTION as MITIGATION_ATTRIBUTION
from risk_radar.services.assessment import AssessmentResult
from risk_radar.services.atlas import ATLAS_SOURCE_ID
from risk_radar.services.disclosures import disclosure_source_ids
from risk_radar.services.usage import US_ONLY_DATASETS, headline_metrics, usage_source_ids

AIID_CITE_URL = "https://incidentdatabase.ai/cite/{incident_id}"
ATTRIBUTION = (
    "Incident data: AI Incident Database (https://incidentdatabase.ai/), licensed under "
    "CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/). Risk taxonomy: MIT AI Risk "
    "Repository (https://airisk.mit.edu/). This report is guidance, not legal or compliance advice."
)


NOT_SCORED = "Descriptive context only; it is not part of the risk score."
#: Headline metrics shown per vendor for each activity and occupation group.
METRICS_PER_VENDOR = 1


def _cell(text: str) -> str:
    """Escape a value for a Markdown table cell."""
    return " ".join(text.split()).replace("|", "\\|")


def _period(m: VendorMetric) -> str:
    """Return the metric's period as month(s), e.g. 'May 2026' or 'Jan 2024-Sep 2024'."""
    start, end = f"{m.period_start:%b %Y}", f"{m.period_end:%b %Y}"
    return start if start == end else f"{start}-{end}"


def _metric_text(m: VendorMetric) -> str:
    """Format one vendor metric: pct and share as a 3-significant-digit %, other units with unit."""
    if m.unit == "pct":
        value = f"{m.value:.3g}%"
    elif m.unit == "share":
        value = f"{m.value * 100:.3g}%"
    else:
        value = f"{m.value:.3g} ({m.unit})"
    us = " (US users)" if m.dataset in US_ONLY_DATASETS else ""
    return f"{m.vendor} {m.dataset}{us} {m.metric}: {value} ({_period(m)})"


def _metrics_text(metrics: Sequence[VendorMetric]) -> str:
    """Return the headline metrics of one activity or occupation group as one line."""
    picked = headline_metrics(metrics, per_vendor=METRICS_PER_VENDOR)
    return "; ".join(_metric_text(m) for m in picked) or "no vendor data"


class ReportExporter:
    """Renders an AssessmentResult as a self-contained Markdown document."""

    def __init__(self, sources: SourceCatalog) -> None:
        """Bind the source registry used for attribution lines."""
        self._sources = sources

    def to_markdown(self, result: AssessmentResult) -> str:
        """Return the Markdown report."""
        lines: list[str] = ["# AI Risk Radar assessment", ""]
        lines += [
            f"- Assessment id: `{result.assessment_id}`",
            f"- Created: {result.created_at.isoformat()}",
            f"- Summary mode: {result.mode.value}",
            "",
            "## Input",
            "",
        ]
        lines += [f"> {line}" for line in result.request.description.splitlines() or [""]]
        lines.append("")
        if result.warnings:
            lines += ["## Warnings", ""]
            lines += [f"- {w}" for w in result.warnings]
            lines.append("")
        lines += self._risks(result)
        lines += self._incidents(result)
        lines += self._checklist(result)
        lines += self._mitigations(result)
        lines += self._usage(result)
        lines += self._disclosures(result)
        lines += self._atlas(result)
        lines += self._summary(result)
        lines += [
            "## Versions",
            "",
            f"- Data version: `{result.data_version}`",
            f"- Model version: `{result.model_version or 'none'}`",
            "",
            "---",
            "",
            ATTRIBUTION,
            "",
        ]
        return "\n".join(lines)

    @staticmethod
    def _risks(result: AssessmentResult) -> list[str]:
        """Render the ranked risk table."""
        lines = ["## Ranked risks", ""]
        if not result.ranked_risks:
            return [*lines, "No risk signal found.", ""]
        lines += [
            "| Rank | Risk domain | Level | Score | Classifier probability | Neighbour share |",
            "|---|---|---|---|---|---|",
        ]
        for i, r in enumerate(result.ranked_risks, start=1):
            prob = "n/a" if r.classifier_probability is None else f"{r.classifier_probability:.1%}"
            lines.append(
                f"| {i} | {_cell(r.domain)} | {r.level} | {r.score:.3f} | {prob} "
                f"| {r.neighbour_share:.1%} |"
            )
        return [*lines, ""]

    @staticmethod
    def _incidents(result: AssessmentResult) -> list[str]:
        """Render the similar-incident table with AIID citation links."""
        lines = ["## Similar incidents", ""]
        if not result.similar_incidents:
            return [*lines, "No similar incidents found.", ""]
        lines += ["| Incident | Title | Year | Risk domain | Similarity |", "|---|---|---|---|---|"]
        for s in result.similar_incidents:
            inc = s.incident
            url = AIID_CITE_URL.format(incident_id=inc.incident_id)
            domain = inc.risk.domain if inc.risk else "unlabelled"
            year = "" if inc.year is None else str(inc.year)
            lines.append(
                f"| [#{inc.incident_id}]({url}) | {_cell(inc.title)} | {year} | "
                f"{_cell(domain)} | {s.score:.3f} |"
            )
        return [*lines, ""]

    @staticmethod
    def _checklist(result: AssessmentResult) -> list[str]:
        """Render the checklist sections as task lists."""
        lines = ["## Checklist", ""]
        if not result.checklist:
            return [*lines, "No checklist applies.", ""]
        for section in result.checklist:
            lines += [f"### {section.domain}", "", section.summary, ""]
            lines += [f"- [ ] **{item.title}** — {item.detail}" for item in section.items]
            lines.append("")
        return lines

    @staticmethod
    def _mitigations(result: AssessmentResult) -> list[str]:
        """Render the recommended mitigations per domain with sources and attribution."""
        if not result.mitigations:
            return []
        lines = ["## Recommended mitigations (MIT AI Risk Mitigation Repository)", ""]
        for domain, refs in result.mitigations.items():
            lines += [f"### {domain}", ""]
            lines += ["| Mitigation | Actor | Lifecycle stage | Source |", "|---|---|---|---|"]
            for m in refs:
                source = _cell(m.source_reference or "n/a")
                if m.source_url:
                    source = f"[{source}]({m.source_url})"
                lines.append(
                    f"| **{_cell(m.name)}** (`{m.mitigation_id}`) | {_cell(m.actor or 'n/a')} | "
                    f"{_cell(m.lifecycle_stage or 'n/a')} | {source} |"
                )
            lines.append("")
        lines += [f"_{result.mitigation_attribution or MITIGATION_ATTRIBUTION}_", ""]
        return lines

    def _attribution(self, source_ids: list[str] | tuple[str, ...]) -> list[str]:
        """Return the italic attribution lines of the given sources."""
        return [f"_{line}_" for line in self._sources.attribution(source_ids)] + [""]

    def _usage(self, result: AssessmentResult) -> list[str]:
        """Render matched work activities, their vendor metrics and linked occupation groups."""
        usage = result.usage_context
        if usage is None or not usage.activities:
            return []
        lines = ["## AI usage for this kind of work", "", NOT_SCORED, ""]
        lines += ["| Work activity | Work area | Match | Vendor metrics |", "|---|---|---|---|"]
        for a in usage.activities:
            metrics = _metrics_text(a.metrics)
            lines.append(
                f"| {_cell(a.match.title)} | {_cell(a.match.gwa_title)} | "
                f"{a.match.score:.3f} | {_cell(metrics)} |"
            )
        lines.append("")
        if usage.occupations:
            lines += ["Linked occupation groups:", ""]
            for o in usage.occupations:
                metrics = _metrics_text(o.metrics)
                lines.append(f"- {o.title or 'Untitled'} ({o.soc_code}): {metrics}")
            lines.append("")
        shown = [
            m.vendor
            for group in (
                *(a.metrics for a in usage.activities),
                *(o.metrics for o in usage.occupations),
            )
            for m in headline_metrics(group, per_vendor=METRICS_PER_VENDOR)
        ]
        return lines + self._attribution(usage_source_ids(shown))

    def _disclosures(self, result: AssessmentResult) -> list[str]:
        """Render vendor-disclosed similar cases by title and source (no internal ids)."""
        if not result.vendor_disclosures:
            return []
        lines = [
            "## Vendor-disclosed similar cases",
            "",
            "Self-reported by the AI vendors. " + NOT_SCORED,
            "",
            "| Case | Vendor | Kind | Published | Source | Similarity |",
            "|---|---|---|---|---|---|",
        ]
        for hit in result.vendor_disclosures:
            d = hit.disclosure
            source = f"[{_cell(d.report_title)}]({d.case_url or d.report_url}), {_cell(d.page_ref)}"
            lines.append(
                f"| {_cell(d.title)} | {d.vendor} | {d.kind.replace('_', ' ')} | "
                f"{d.published_date.isoformat()} | {source} | {hit.score:.3f} |"
            )
        lines.append("")
        vendors = disclosure_source_ids(h.disclosure.vendor for h in result.vendor_disclosures)
        return lines + self._attribution(vendors)

    def _atlas(self, result: AssessmentResult) -> list[str]:
        """Render matched MITRE ATLAS techniques with tactics and mitigations."""
        if not result.atlas_techniques:
            return []
        lines = [
            "## MITRE ATLAS techniques",
            "",
            "| Technique | Tactics | Mitigations | Similarity |",
            "|---|---|---|---|",
        ]
        for t in result.atlas_techniques:
            tactics = ", ".join(t.tactics) or "n/a"
            mitigations = ", ".join(m.name for m in t.mitigations) or "n/a"
            lines.append(
                f"| {_cell(t.name)} (`{t.atlas_id}`) | {_cell(tactics)} | "
                f"{_cell(mitigations)} | {t.score:.3f} |"
            )
        lines.append("")
        return lines + self._attribution((ATLAS_SOURCE_ID,))

    @staticmethod
    def _summary(result: AssessmentResult) -> list[str]:
        """Render the narrative summary."""
        if result.summary is None:
            return []
        s = result.summary
        lines = ["## Summary", "", f"**{s.headline}**", ""]
        for risk in s.key_risks:
            cites = ", ".join(
                f"[#{i}]({AIID_CITE_URL.format(incident_id=i)})" for i in risk.cited_incident_ids
            )
            lines.append(
                f"- **{risk.risk_domain}**: {risk.rationale}" + (f" ({cites})" if cites else "")
            )
        lines += ["", "Recommended actions:", ""]
        lines += [f"1. {a}" for a in s.recommended_actions]
        return [*lines, ""]
