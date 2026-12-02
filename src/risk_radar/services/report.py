"""Markdown export of an assessment result."""

from __future__ import annotations

from risk_radar.mitigations.schema import ATTRIBUTION as MITIGATION_ATTRIBUTION
from risk_radar.services.assessment import AssessmentResult

AIID_CITE_URL = "https://incidentdatabase.ai/cite/{incident_id}"
ATTRIBUTION = (
    "Incident data: AI Incident Database (https://incidentdatabase.ai/), licensed under "
    "CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/). Risk taxonomy: MIT AI Risk "
    "Repository (https://airisk.mit.edu/). This report is guidance, not legal or compliance advice."
)


def _cell(text: str) -> str:
    """Escape a value for a Markdown table cell."""
    return " ".join(text.split()).replace("|", "\\|")


class ReportExporter:
    """Renders an AssessmentResult as a self-contained Markdown document."""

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
