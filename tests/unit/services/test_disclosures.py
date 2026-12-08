"""Tests for DisclosureService: filters, keyset paging, totals, similarity, stats, validation."""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

import pytest

from risk_radar.cache.service import CacheService
from risk_radar.core.errors import InputValidationError
from risk_radar.db.session import Database
from risk_radar.external.disclosures.vectors import DisclosureVectorRows
from risk_radar.services.disclosures import DisclosureService, disclosure_source_ids
from risk_radar.services.versions import DataVersionProvider


def _text(db: Database, disclosure_id: str) -> str:
    """Return the indexed text of one sample disclosure."""
    rows = DisclosureVectorRows(db).vector_rows()
    from risk_radar.external.schema import disclosure_point_id

    return next(r.text for r in rows if r.point_id == disclosure_point_id(disclosure_id))


def test_search_orders_newest_first_and_pages(
    disclosure_service: DisclosureService, m8: Any
) -> None:
    """All three come newest first; a 2-row page continues with the cursor."""
    everything = disclosure_service.search(disclosure_service.filters())
    assert [d.disclosure_id for d in everything.items] == [
        m8.AGENT_ID,
        m8.PHISHING_ID,
        m8.PERSONA_ID,
    ]
    first = disclosure_service.search(disclosure_service.filters(), limit=2)
    assert isinstance(first.next_cursor, str)
    rest = disclosure_service.search(
        disclosure_service.filters(), cursor=first.next_cursor, limit=2
    )
    assert [d.disclosure_id for d in rest.items] == [m8.PERSONA_ID]
    assert disclosure_service.count(disclosure_service.filters()) == 3


def test_search_filters_combine(disclosure_service: DisclosureService, m8: Any) -> None:
    """Vendor, kind and domain filters narrow the list and the total."""
    threats = disclosure_service.filters(kinds=["threat_case"], vendors=["openai", "meta"])
    assert disclosure_service.count(threats) == 2
    privacy = disclosure_service.filters(risk_domains=[m8.PRIVACY])
    assert [d.disclosure_id for d in disclosure_service.search(privacy).items] == [m8.PERSONA_ID]
    none = disclosure_service.filters(vendors=["google"])
    assert disclosure_service.search(none).items == []
    assert disclosure_service.count(none) == 0


@pytest.mark.parametrize(
    "kwargs",
    [{"vendors": ["acme"]}, {"kinds": ["rumour"]}, {"risk_domains": ["9. Nope"]}],
)
def test_unknown_filter_values_rejected(disclosure_service: DisclosureService, kwargs: Any) -> None:
    """Unknown vendors, kinds and domains are validation errors."""
    with pytest.raises(InputValidationError):
        disclosure_service.filters(**kwargs)


@pytest.mark.parametrize("cursor", ["12", "2026-13-40:5", "2026-01-01", "x:1"])
def test_bad_cursor_rejected(disclosure_service: DisclosureService, cursor: str) -> None:
    """Malformed cursors are validation errors."""
    with pytest.raises(InputValidationError):
        disclosure_service.search(disclosure_service.filters(), cursor=cursor)


def test_bad_limit_rejected(disclosure_service: DisclosureService) -> None:
    """A non-positive page size is a validation error."""
    with pytest.raises(InputValidationError):
        disclosure_service.search(disclosure_service.filters(), limit=0)


def test_similar_ranks_exact_text_first(
    disclosure_service: DisclosureService, m8_db: Database, m8: Any
) -> None:
    """The disclosure whose own text is the query ranks first with score ~1."""
    hits = disclosure_service.similar(_text(m8_db, m8.PHISHING_ID))
    assert hits[0].disclosure.disclosure_id == m8.PHISHING_ID
    assert hits[0].score == pytest.approx(1.0, abs=1e-6)
    assert len(hits) <= disclosure_service.top_k
    assert [h.score for h in hits] == sorted((h.score for h in hits), reverse=True)


def test_similar_applies_threshold_and_k(
    m8_db: Database,
    embedder: Any,
    disclosure_store: Any,
    cache: CacheService,
    versions: DataVersionProvider,
    m8: Any,
) -> None:
    """A 0.99 threshold keeps only the exact match; k=1 keeps one hit."""
    strict = DisclosureService(
        m8_db, embedder, disclosure_store, cache, versions, top_k=5, min_score=0.99
    )
    hits = strict.similar(_text(m8_db, m8.AGENT_ID))
    assert [h.disclosure.disclosure_id for h in hits] == [m8.AGENT_ID]
    loose = DisclosureService(
        m8_db, embedder, disclosure_store, cache, versions, top_k=5, min_score=0.0
    )
    assert len(loose.similar(_text(m8_db, m8.AGENT_ID), k=1)) == 1


@pytest.mark.parametrize(("text", "k"), [("", None), ("x", 0), ("x", 21)])
def test_similar_rejects_bad_input(
    disclosure_service: DisclosureService, text: str, k: Any
) -> None:
    """Blank text and out-of-range k are validation errors."""
    with pytest.raises(InputValidationError):
        disclosure_service.similar(text, k=k)


def test_stale_index_hits_dropped_with_warning(
    disclosure_service: DisclosureService,
    m8_db: Database,
    m8: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A point whose row is gone is dropped and logged."""
    from sqlalchemy import update

    from risk_radar.db.models import VendorDisclosure
    from risk_radar.db.unit_of_work import UnitOfWork

    text = _text(m8_db, m8.PHISHING_ID)
    with UnitOfWork(m8_db) as uow:
        uow.session.execute(
            update(VendorDisclosure)
            .where(VendorDisclosure.disclosure_id == m8.PHISHING_ID)
            .values(is_deleted=True)
        )
    with caplog.at_level(logging.WARNING):
        hits = disclosure_service.similar(text)
    assert m8.PHISHING_ID not in {h.disclosure.disclosure_id for h in hits}
    assert "disclosure index is stale" in caplog.text


def test_stats_counts_and_lags(disclosure_service: DisclosureService, m8: Any) -> None:
    """Per-vendor totals and the self-incident disclosure lag come from the repository."""
    stats = disclosure_service.stats()
    assert stats.totals["openai"] == 1
    assert stats.totals["meta"] == 1
    assert [(lag.disclosure_id, lag.lag_days) for lag in stats.lags] == [(m8.AGENT_ID, 45)]
    assert stats.lags[0].incident_date == date(2026, 8, 1)
    assert disclosure_service.stats() is stats


def test_source_ids_follow_vendor_order() -> None:
    """Registry ids come in canonical vendor order without duplicates."""
    assert disclosure_source_ids(["meta", "openai", "meta"]) == (
        "disclosures_openai",
        "disclosures_meta",
    )
    assert disclosure_source_ids([]) == ()


def test_constructor_limits(
    m8_db: Database, embedder: Any, disclosure_store: Any, cache: CacheService, versions: Any
) -> None:
    """top_k and min_score are range-checked."""
    with pytest.raises(InputValidationError):
        DisclosureService(
            m8_db, embedder, disclosure_store, cache, versions, top_k=0, min_score=0.5
        )
    with pytest.raises(InputValidationError):
        DisclosureService(
            m8_db, embedder, disclosure_store, cache, versions, top_k=5, min_score=1.5
        )
