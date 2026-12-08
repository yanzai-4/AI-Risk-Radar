"""Tests for AtlasService: technique matching, tactics, mitigations, thresholds, staleness."""

from __future__ import annotations

import logging
from typing import Any

import pytest

from risk_radar.cache.service import CacheService
from risk_radar.core.errors import InputValidationError
from risk_radar.db.session import Database
from risk_radar.external.atlas.vectors import AtlasVectorRows
from risk_radar.external.schema import atlas_point_id
from risk_radar.services.atlas import AtlasService
from risk_radar.services.versions import DataVersionProvider


def _text(db: Database, atlas_id: str) -> str:
    """Return the indexed text of one ATLAS object."""
    return next(
        r.text for r in AtlasVectorRows(db).vector_rows() if r.point_id == atlas_point_id(atlas_id)
    )


def test_exact_technique_ranks_first_with_tactics_and_mitigations(
    atlas_service: AtlasService, m8_db: Database
) -> None:
    """Prompt injection matches itself, with its tactic and mitigation resolved."""
    refs = atlas_service.techniques_for(_text(m8_db, "AML.T0051"))
    top = refs[0]
    assert top.atlas_id == "AML.T0051"
    assert top.score == pytest.approx(1.0, abs=1e-6)
    assert top.tactics == ("Execution",)
    assert [m.atlas_id for m in top.mitigations] == ["AML.M0015"]


def test_mitigation_hits_are_skipped_silently(
    atlas_service: AtlasService, m8_db: Database, caplog: pytest.LogCaptureFixture
) -> None:
    """Querying with a mitigation's own text returns techniques only and logs no staleness."""
    with caplog.at_level(logging.WARNING):
        refs = atlas_service.techniques_for(_text(m8_db, "AML.M0015"))
    assert {r.atlas_id for r in refs} <= {"AML.T0051", "AML.T0024"}
    assert "stale" not in caplog.text


def test_threshold_and_k(
    m8_db: Database,
    embedder: Any,
    atlas_store: Any,
    cache: CacheService,
    versions: DataVersionProvider,
) -> None:
    """A 0.99 threshold keeps only the exact technique; k=1 keeps one."""
    strict = AtlasService(m8_db, embedder, atlas_store, cache, versions, top_k=5, min_score=0.99)
    assert [r.atlas_id for r in strict.techniques_for(_text(m8_db, "AML.T0024"))] == ["AML.T0024"]
    loose = AtlasService(m8_db, embedder, atlas_store, cache, versions, top_k=5, min_score=0.0)
    assert len(loose.techniques_for(_text(m8_db, "AML.T0024"), k=1)) == 1


def test_stale_technique_dropped_with_warning(
    atlas_service: AtlasService, m8_db: Database, caplog: pytest.LogCaptureFixture
) -> None:
    """A technique point whose row was soft-deleted is dropped and logged."""
    from sqlalchemy import update

    from risk_radar.db.models import AtlasObject
    from risk_radar.db.unit_of_work import UnitOfWork

    text = _text(m8_db, "AML.T0051")
    with UnitOfWork(m8_db) as uow:
        uow.session.execute(
            update(AtlasObject).where(AtlasObject.atlas_id == "AML.T0051").values(is_deleted=True)
        )
    with caplog.at_level(logging.WARNING):
        refs = atlas_service.techniques_for(text)
    assert "AML.T0051" not in {r.atlas_id for r in refs}
    assert "atlas index is stale" in caplog.text


@pytest.mark.parametrize(("text", "k"), [("", None), ("prompt", 0), ("prompt", 21)])
def test_rejects_bad_input(atlas_service: AtlasService, text: str, k: Any) -> None:
    """Blank text and out-of-range k are validation errors."""
    with pytest.raises(InputValidationError):
        atlas_service.techniques_for(text, k=k)


def test_results_are_cached(atlas_service: AtlasService, embedder: Any) -> None:
    """The second identical call does not embed again."""
    atlas_service.techniques_for("prompt injection")
    before = embedder.queries
    atlas_service.techniques_for(" prompt   injection ")
    assert embedder.queries == before
