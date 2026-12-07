"""UsageRepository and OnetVectorRows over SQLite: joins, soft deletes, ranking, metrics."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest

from risk_radar.core.errors import InputValidationError
from risk_radar.db.audit import install_audit_hooks
from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.models import (
    OccupationActivity,
    OnetActivity,
    UsageActivityMetric,
    UsageOccupationMetric,
)
from risk_radar.db.repositories.usage import UsageRepository
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.external.onet.vectors import OnetVectorRows
from risk_radar.external.schema import onet_point_id

ACTIVITIES = (
    ("4.A.1.a.1", "GWA", "Getting Information", None),
    ("4.A.4.a.8", "GWA", "Performing for or Working Directly with the Public", None),
    (
        "4.A.1.a.1.I04",
        "IWA",
        "Gather information from physical or electronic sources.",
        "4.A.1.a.1",
    ),
    ("4.A.4.a.8.I03", "IWA", "Respond to customer problems or inquiries.", "4.A.4.a.8"),
    ("4.A.4.a.8.I03.D02", "DWA", "Respond to customer inquiries.", "4.A.4.a.8.I03"),
)
WEIGHTS = (
    ("43-4051", "4.A.4.a.8.I03", 0.6),
    ("43-4051", "4.A.1.a.1.I04", 0.4),
    ("15-1211", "4.A.1.a.1.I04", 0.2),
    ("41-2031", "4.A.4.a.8.I03", 0.3),
    ("41-9041", "4.A.4.a.8.I03", 0.5),
)


def _activities(rows) -> list[dict[str, Any]]:
    """Return onet_activities records."""
    return [
        {
            "code": c,
            "level": lv,
            "title": t,
            "parent_code": p,
            "point_id": onet_point_id(c),
            "content_hash": f"h-{c}-{t}",
        }
        for c, lv, t, p in rows
    ]


def _metric(vendor: str, iwa: str, metric: str, value: float, start: date) -> dict[str, Any]:
    """Return one usage_activity_metrics record."""
    return {
        "vendor": vendor,
        "dataset": "d",
        "release": "r",
        "period_start": start,
        "period_end": start,
        "iwa_code": iwa,
        "metric": metric,
        "value": value,
        "unit": "pct",
        "content_hash": f"{vendor}{iwa}{metric}{start}",
    }


@pytest.fixture
def db() -> Iterator[Database]:
    """Seed the O*NET and usage tables on SQLite."""
    database = Database.sqlite(session_hooks=(install_audit_hooks,))
    database.create_schema()
    sync = BulkSynchronizer(database)
    sync.sync(OnetActivity, _activities(ACTIVITIES), snapshot_id="onet-1")
    sync.sync(
        OccupationActivity,
        [
            {"soc_code": s, "iwa_code": i, "weight": w, "content_hash": f"{s}{i}"}
            for s, i, w in WEIGHTS
        ],
        snapshot_id="onet-1",
    )
    sync.sync(
        UsageActivityMetric,
        [
            _metric("openai", "4.A.4.a.8.I03", "share", 0.01, date(2026, 7, 1)),
            _metric("anthropic", "4.A.4.a.8.I03", "pct", 1.5, date(2026, 5, 1)),
            _metric("anthropic", "4.A.4.a.8.I03", "pct", 1.2, date(2026, 4, 1)),
        ],
        snapshot_id="usage-1",
    )
    sync.sync(
        UsageOccupationMetric,
        [
            {
                "vendor": "google",
                "dataset": "gemini_work",
                "release": "v1.0",
                "period_start": date(2026, 4, 1),
                "period_end": date(2026, 4, 30),
                "soc_code": "43-0000",
                "soc_level": "major",
                "title": "Office and Administrative Support Occupations",
                "metric": "full_automation_pct",
                "value": 30.3,
                "unit": "pct",
                "content_hash": "g",
            }
        ],
        snapshot_id="usage-1",
    )
    yield database
    database.dispose()


def test_vector_rows_join_the_gwa(db: Database) -> None:
    """Only IWAs become vector rows; text and payload carry the GWA."""
    rows = OnetVectorRows(db).vector_rows()
    assert [r.payload["code"] for r in rows] == ["4.A.1.a.1.I04", "4.A.4.a.8.I03"]
    assert (
        rows[1].text == "Respond to customer problems or inquiries."
        " (Performing for or Working Directly with the Public)"
    )
    assert rows[1].payload["gwa_code"] == "4.A.4.a.8"
    assert rows[1].point_id == onet_point_id("4.A.4.a.8.I03")
    assert len(rows[0].content_hash) == 64
    assert OnetVectorRows(db).load_stage == "load_onet"


def test_gwa_title_change_changes_the_vector_hash(db: Database) -> None:
    """Renaming the parent GWA re-embeds its IWAs."""
    before = {r.point_id: r.content_hash for r in OnetVectorRows(db).vector_rows()}
    renamed = [
        (c, lv, "Information Gathering" if c == "4.A.1.a.1" else t, p) for c, lv, t, p in ACTIVITIES
    ]
    BulkSynchronizer(db).sync(OnetActivity, _activities(renamed), snapshot_id="onet-2")
    after = {r.point_id: r.content_hash for r in OnetVectorRows(db).vector_rows()}
    pid = onet_point_id("4.A.1.a.1.I04")
    assert before[pid] != after[pid]
    assert before[onet_point_id("4.A.4.a.8.I03")] == after[onet_point_id("4.A.4.a.8.I03")]


def test_soft_deleted_iwa_is_hidden(db: Database) -> None:
    """A removed IWA disappears from rows and lookups and is listed as inactive."""
    BulkSynchronizer(db).sync(OnetActivity, _activities(ACTIVITIES[:3]), snapshot_id="onet-2")
    pid = onet_point_id("4.A.4.a.8.I03")
    assert pid in OnetVectorRows(db).inactive_point_ids()
    with UnitOfWork(db) as uow:
        found = uow.repo(UsageRepository).activities_by_point_ids(
            [pid, onet_point_id("4.A.1.a.1.I04")]
        )
    assert list(found) == [onet_point_id("4.A.1.a.1.I04")]
    assert found[onet_point_id("4.A.1.a.1.I04")].gwa_title == "Getting Information"
    assert found[onet_point_id("4.A.1.a.1.I04")].score == 0.0


def test_top_occupations_sum_weights_by_major_group(db: Database) -> None:
    """Weights of the given IWAs are summed per SOC major group, largest first."""
    with UnitOfWork(db) as uow:
        repo = uow.repo(UsageRepository)
        ranked = repo.top_occupations(["4.A.4.a.8.I03", "4.A.1.a.1.I04"])
        assert [(c, round(w, 6)) for c, w in ranked] == [
            ("43-0000", 1.0),
            ("41-0000", 0.8),
            ("15-0000", 0.2),
        ]
        assert repo.top_occupations(["4.A.4.a.8.I03"], limit=1) == [("41-0000", 0.8)]
        assert repo.top_occupations([]) == []
        with pytest.raises(InputValidationError):
            repo.top_occupations(["4.A.4.a.8.I03"], limit=0)


def test_metrics_are_grouped_and_ordered(db: Database) -> None:
    """Activity metrics are ordered by vendor and period; occupation metrics carry titles."""
    with UnitOfWork(db) as uow:
        repo = uow.repo(UsageRepository)
        metrics = repo.activity_metrics(["4.A.4.a.8.I03", "4.A.1.a.1.I04"])
        occ = repo.occupation_metrics(["43-0000", "15-0000"])
    assert list(metrics) == ["4.A.4.a.8.I03"]
    got = [(m.vendor, m.period_start, m.value) for m in metrics["4.A.4.a.8.I03"]]
    assert got == [
        ("anthropic", date(2026, 4, 1), 1.2),
        ("anthropic", date(2026, 5, 1), 1.5),
        ("openai", date(2026, 7, 1), 0.01),
    ]
    assert list(occ) == ["43-0000"]
    assert occ["43-0000"].title == "Office and Administrative Support Occupations"
    assert occ["43-0000"].metrics[0].metric == "full_automation_pct"


def test_soft_deleted_metrics_are_hidden(db: Database) -> None:
    """Metric rows missing from a later sync are soft-deleted and no longer returned."""
    sync = BulkSynchronizer(db)
    sync.sync(
        UsageActivityMetric,
        [
            _metric("openai", "4.A.4.a.8.I03", "share", 0.01, date(2026, 7, 1)),
            _metric("anthropic", "4.A.4.a.8.I03", "pct", 1.5, date(2026, 5, 1)),
        ],
        snapshot_id="usage-2",
    )
    sync.sync(UsageOccupationMetric, [], snapshot_id="usage-2")
    with UnitOfWork(db) as uow:
        repo = uow.repo(UsageRepository)
        metrics = repo.activity_metrics(["4.A.4.a.8.I03"])
        occ = repo.occupation_metrics(["43-0000"])
    got = [(m.vendor, m.period_start) for m in metrics["4.A.4.a.8.I03"]]
    assert got == [("anthropic", date(2026, 5, 1)), ("openai", date(2026, 7, 1))]
    assert occ == {}
