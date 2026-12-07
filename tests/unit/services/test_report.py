"""Tests for the Markdown report exporter."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from risk_radar.cache.service import CacheService
from risk_radar.db.session import Database
from risk_radar.knowledge.checklists import ChecklistProvider
from risk_radar.knowledge.sources import SourceCatalog
from risk_radar.mitigations.schema import ATTRIBUTION
from risk_radar.services.assessment import RiskAssessmentService
from risk_radar.services.mitigations import MitigationService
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
    md = ReportExporter(SourceCatalog()).to_markdown(result)
    assert md.startswith("# AI Risk Radar assessment")
    assert "> Self-driving bus | pedestrian detection" in md
    assert "## Warnings" in md
    assert "LLM unavailable" in md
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


def test_markdown_lists_mitigations_with_sources(
    similar_search: SimilarIncidentSearch,
    checklists: ChecklistProvider,
    db: Database,
    cache: CacheService,
    versions: DataVersionProvider,
    clock: Any,
    fakes: SimpleNamespace,
    mitigation_service: MitigationService,
) -> None:
    """The mitigation section shows name, id, actor, stage, linked source and attribution."""
    model = fakes.FixedModel({"7. AI system safety, failures, and limitations": 1.0})
    service = RiskAssessmentService(
        similar_search,
        fakes.FixedModelProvider(model),
        checklists,
        fakes.ScriptedLLM(available=False),
        db,
        cache,
        versions,
        clock=clock,
        mitigations=mitigation_service,
    )
    result = service.assess(AssessmentRequest(description="Self-driving bus pedestrians", k=3))
    md = ReportExporter(SourceCatalog()).to_markdown(result)
    assert "## Recommended mitigations (MIT AI Risk Mitigation Repository)" in md
    assert "### 7. AI system safety, failures, and limitations" in md
    first = result.mitigations["7. AI system safety, failures, and limitations"][0]
    mid = first.mitigation_id
    assert (
        f"(`{mid}`) | {first.actor} | Deploy | [Author ({mid}) Paper](https://example.org/{mid})"
        in md
    )
    assert f"_{ATTRIBUTION}_" in md


def test_markdown_omits_mitigations_when_absent(
    similar_search: SimilarIncidentSearch,
    checklists: ChecklistProvider,
    db: Database,
    cache: CacheService,
    versions: DataVersionProvider,
    clock: Any,
    fakes: SimpleNamespace,
) -> None:
    """Without mitigations there is no mitigation section."""
    service = RiskAssessmentService(
        similar_search,
        fakes.FixedModelProvider(None),
        checklists,
        fakes.ScriptedLLM(available=False),
        db,
        cache,
        versions,
        clock=clock,
    )
    md = ReportExporter(SourceCatalog()).to_markdown(
        service.assess(AssessmentRequest(description="bus", k=3))
    )
    assert "Recommended mitigations" not in md
