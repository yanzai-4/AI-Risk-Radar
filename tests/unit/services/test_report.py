"""Tests for the Markdown report exporter."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from risk_radar.cache.service import CacheService
from risk_radar.db.session import Database
from risk_radar.knowledge.checklists import ChecklistProvider
from risk_radar.services.assessment import RiskAssessmentService
from risk_radar.services.models import AssessmentRequest
from risk_radar.services.report import ReportExporter
from risk_radar.services.search import SimilarIncidentSearch
from risk_radar.services.versions import DataVersionProvider


def test_markdown_contains_every_section(
    similar_search: SimilarIncidentSearch,
    checklists: ChecklistProvider,
    db: Database,
    cache: CacheService,
    versions: DataVersionProvider,
    clock: Any,
    fakes: SimpleNamespace,
) -> None:
    """Title, input, warnings, risks, AIID links, checklist, summary, versions and licence."""
    model = fakes.FixedModel(
        {
            "7. AI system safety, failures, and limitations": 0.8,
            "1. Discrimination and Toxicity": 0.2,
        }
    )
    service = RiskAssessmentService(
        similar_search,
        fakes.FixedModelProvider(model),
        checklists,
        fakes.ScriptedLLM(available=False),
        db,
        cache,
        versions,
        clock=clock,
    )
    result = service.assess(
        AssessmentRequest(description="Self-driving bus | pedestrian detection", k=3)
    )
    md = ReportExporter().to_markdown(result)
    assert md.startswith("# AI Risk Radar assessment")
    assert "> Self-driving bus | pedestrian detection" in md
    assert "## Warnings" in md
    assert "LLM not configured" in md
    assert "| 1 | 7. AI system safety, failures, and limitations |" in md
    assert "80.0%" in md
    first = result.similar_incidents[0].incident.incident_id
    assert f"(https://incidentdatabase.ai/cite/{first})" in md
    assert "- [ ] **Test on out-of-distribution and edge cases**" in md
    assert "## Summary" in md
    assert "Recommended actions:" in md
    assert f"`{result.data_version}`" in md
    assert "`abc123`" in md
    assert "CC BY-SA 4.0" in md
