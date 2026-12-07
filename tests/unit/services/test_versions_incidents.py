"""Tests for DataVersionProvider and IncidentService."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from risk_radar.cache.service import CacheService
from risk_radar.core.errors import InputValidationError, NotFoundError
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.enums import AuditAction
from risk_radar.domain.models import SearchFilters
from risk_radar.services.incidents import IncidentService
from risk_radar.services.versions import DataVersionProvider


class Ticker:
    """Manually advanced monotonic clock."""

    def __init__(self) -> None:
        """Start at zero."""
        self.t = 0.0

    def __call__(self) -> float:
        """Return the current tick."""
        return self.t


def test_version_is_cached_until_ttl_then_reloaded(db: Database, fakes: SimpleNamespace) -> None:
    """A new load run is only visible after the TTL expires or after invalidate()."""
    tick = Ticker()
    provider = DataVersionProvider(db, ttl_seconds=30, monotonic=tick)
    first = provider.current()
    assert first.startswith("20261123100712:")
    run_id = fakes.record_load(db)
    assert provider.current() == first
    tick.t = 31
    assert provider.current().endswith(run_id)
    fakes.record_load(db)
    provider.invalidate()
    assert provider.current() != f"20261123100712:{run_id}"


def test_version_empty_database(sqlite_db: Database) -> None:
    """An unloaded database reports the 'empty' version."""
    assert DataVersionProvider(sqlite_db).current() == "empty"


def test_negative_ttl_rejected(sqlite_db: Database) -> None:
    """A negative TTL is a programming error."""
    with pytest.raises(ValueError, match="ttl_seconds"):
        DataVersionProvider(sqlite_db, ttl_seconds=-1)


@pytest.fixture
def incidents(db: Database, cache: CacheService, versions: DataVersionProvider) -> IncidentService:
    """Return the incident service over the seeded database."""
    return IncidentService(db, cache, versions, max_page_size=5)


def test_detail_is_cached_per_data_version(
    incidents: IncidentService, cache: CacheService, db: Database, fakes: SimpleNamespace
) -> None:
    """The second call is a cache hit; a new data version reloads."""
    detail = incidents.get_detail(4)
    assert detail.summary.title == "Uber AV Killed Pedestrian in Arizona"
    assert incidents.get_detail(4) is detail
    stats = {s.namespace: s for s in cache.namespace_stats()}["incident_detail"]
    assert (stats.hits, stats.loads) == (1, 1)
    fakes.record_load(db)
    assert incidents.get_detail(4) is not detail


def test_detail_unknown_incident(incidents: IncidentService) -> None:
    """Unknown ids raise NotFoundError."""
    with pytest.raises(NotFoundError):
        incidents.get_detail(424242)


def test_search_pages_and_filters(incidents: IncidentService) -> None:
    """Keyset pagination returns newest ids first and respects filters and the query."""
    first = incidents.search(limit=5)
    assert [i.incident_id for i in first.items] == [90002, 90001, 1057, 169, 112]
    second = incidents.search(limit=5, cursor=first.next_cursor)
    assert second.items[0].incident_id == 95
    filtered = incidents.search(
        filters=SearchFilters(risk_domains=("1. Discrimination and Toxicity",)), limit=5
    )
    assert {i.incident_id for i in filtered.items} == {1, 18, 95, 169}
    by_query = incidents.search(query="  pedestrian ", limit=5)
    assert [i.incident_id for i in by_query.items] == [4]


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"limit": 0}, "limit"),
        ({"limit": 6}, "limit"),
        ({"query": "   ", "limit": 5}, "blank"),
        ({"query": "x" * 201, "limit": 5}, "too long"),
        ({"cursor": 0, "limit": 5}, "cursor"),
    ],
)
def test_search_rejects_invalid_input(
    incidents: IncidentService, kwargs: dict, message: str
) -> None:
    """Bad limits, blank/long queries and bad cursors raise InputValidationError."""
    with pytest.raises(InputValidationError, match=message):
        incidents.search(**kwargs)


def test_history_returns_insert_entry(incidents: IncidentService) -> None:
    """The snapshot load is visible as an INSERT audit entry."""
    history = incidents.history(4)
    assert history
    assert history[0].action is AuditAction.INSERT
    assert incidents.history(424242) == []


def test_provider_returns_cache_version(sqlite_db: Database) -> None:
    """The provider exposes the cache version, so external loads invalidate cached results."""
    with UnitOfWork(sqlite_db) as uow:
        for stage, value in (("load_relational", "f1"), ("load_usage", "f2")):
            run_id = uow.runs.start(
                pipeline_run_id="p", stage=stage, snapshot_id="s1", input_fingerprint=value
            )
            uow.runs.succeed(run_id, {})
    with UnitOfWork(sqlite_db) as uow:
        expected = uow.runs.cache_version()
    assert DataVersionProvider(sqlite_db).current() == expected
    assert "+" in expected
