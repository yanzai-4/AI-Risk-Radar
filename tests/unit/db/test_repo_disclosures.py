"""DisclosureRepository on SQLite: order, keyset cursor, filters, counts, stats, soft deletes."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select

from risk_radar.core.errors import InputValidationError
from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.models import VendorDisclosure
from risk_radar.db.repositories.disclosures import DisclosureRepository
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.external import VENDORS, DisclosureCount, DisclosureLag
from risk_radar.external.disclosures.source import DisclosureSource
from risk_radar.external.schema import VENDOR_DISCLOSURES, disclosure_point_id
from risk_radar.ingestion.schema import frame_to_records
from risk_radar.knowledge.curated import CuratedLoader

CURATED = Path(__file__).resolve().parents[2] / "fixtures" / "external" / "disclosures" / "curated"
SAFETY = "7. AI system safety, failures, and limitations"
MISUSE = "4. Malicious Actors & Misuse"
NEWEST_FIRST = [
    "openai-2026-prompt-inject-grader-filenames",
    "openai-2026-github-token-public-repo",
    "anthropic-2026-gtg-20006-russian-espionage",
    "openai-2026-hugging-face-notice",
    "anthropic-2026-mythos-5-pypi-package",
    "meta-2026-pakistan-ispr-network",
    # the two 2026-02-01 OpenAI cases follow in id-descending order (checked separately)
    "google-2025-promptflux",
]


def _records() -> list[dict[str, Any]]:
    """Return the fixture rows as plain records."""
    curated = CuratedLoader(CURATED).load()
    load = DisclosureSource(curated, curated.org_map).load()
    return frame_to_records(load.tables[0].frame, VENDOR_DISCLOSURES)


@pytest.fixture
def db(sqlite_db: Database) -> Database:
    """Sync the nine fixture disclosures."""
    BulkSynchronizer(sqlite_db).sync(VendorDisclosure, _records(), snapshot_id="d-1")
    return sqlite_db


def _ids(db: Database, **filters: Any) -> list[str]:
    """Return disclosure ids of one search page."""
    with UnitOfWork(db) as uow:
        page = uow.repo(DisclosureRepository).search(**filters)
    return [d.disclosure_id for d in page.items]


def test_search_orders_by_date_then_id_descending(db: Database) -> None:
    """Newest first; ties on the same date come back in id-descending order."""
    ids = _ids(db, limit=200)
    with db.session() as s:
        tie = (
            s.execute(
                select(VendorDisclosure.disclosure_id)
                .where(VendorDisclosure.published_date == date(2026, 2, 1))
                .order_by(VendorDisclosure.id.desc())
            )
            .scalars()
            .all()
        )
    assert len(tie) == 2
    assert ids == [*NEWEST_FIRST[:6], *tie, NEWEST_FIRST[6]]


def test_cursor_pages_cover_everything_once(db: Database) -> None:
    """Following next_cursor with a small limit returns every row exactly once."""
    seen: list[str] = []
    cursor: str | None = None
    with UnitOfWork(db) as uow:
        repo = uow.repo(DisclosureRepository)
        first = repo.search(limit=4)
        assert first.next_cursor is not None
        assert first.next_cursor.startswith("2026-08-26:")
        while True:
            page = repo.search(limit=4, cursor=cursor)
            seen.extend(d.disclosure_id for d in page.items)
            cursor = page.next_cursor
            if cursor is None:
                break
    assert seen == _ids(db, limit=200)


def test_filters_and_count_agree(db: Database) -> None:
    """Vendor, kind, domain and text filters combine; count uses the same filters."""
    assert _ids(db, vendors=["openai"], kinds=["self_incident"]) == NEWEST_FIRST[:2]
    assert len(_ids(db, risk_domains=[SAFETY])) == 4
    assert _ids(db, query="Rybar") == ["openai-2026-fish-food"]
    with UnitOfWork(db) as uow:
        repo = uow.repo(DisclosureRepository)
        assert repo.count() == 9
        assert repo.count(vendors=["openai", "google"], risk_domains=[MISUSE]) == 3
        assert repo.count(query="Rybar") == 1
        assert repo.count(vendors=["microsoft"]) == 0


@pytest.mark.parametrize(
    "bad",
    [
        {"vendors": ["xai"]},
        {"kinds": ["rumour"]},
        {"risk_domains": ["8. Other"]},
        {"query": "   "},
        {"cursor": "2026-02-30:3"},
        {"cursor": "yesterday"},
        {"cursor": "2026-02-01"},
        {"cursor": "2026-02-01:-4"},
        {"limit": 0},
    ],
)
def test_invalid_search_input_is_rejected(db: Database, bad: dict[str, Any]) -> None:
    """Unknown filter values, blank queries, malformed cursors and bad limits are invalid input."""
    with UnitOfWork(db) as uow, pytest.raises(InputValidationError):
        uow.repo(DisclosureRepository).search(**bad)


def test_stats(db: Database) -> None:
    """Counts per vendor key, lags for dated self-reported incidents, totals for every vendor."""
    with UnitOfWork(db) as uow:
        stats = uow.repo(DisclosureRepository).stats()
    assert stats.totals == {"openai": 5, "anthropic": 2, "google": 1, "microsoft": 0, "meta": 1}
    assert stats.by_domain == (
        DisclosureCount("anthropic", MISUSE, 1),
        DisclosureCount("anthropic", SAFETY, 1),
        DisclosureCount("google", MISUSE, 1),
        DisclosureCount("meta", MISUSE, 1),
        DisclosureCount("openai", MISUSE, 2),
        DisclosureCount("openai", SAFETY, 3),
    )
    assert len(stats.by_category) == 9
    assert DisclosureCount("openai", "Covert IO", 1) in stats.by_category
    assert stats.lags == (
        DisclosureLag(
            "openai-2026-prompt-inject-grader-filenames",
            "openai",
            "Trying to prompt-inject the grader in filenames",
            date(2026, 7, 3),
            date(2026, 11, 5),
            125,
        ),
        DisclosureLag(
            "openai-2026-github-token-public-repo",
            "openai",
            "Exposing a GitHub token in a public repository",
            date(2026, 5, 27),
            date(2026, 9, 25),
            121,
        ),
    )


def test_cursor_inside_a_date_tie(db: Database) -> None:
    """A cursor on the higher-id row of a date tie continues with the lower-id row of that date."""
    with db.session() as s:
        tie = s.execute(
            select(VendorDisclosure.id, VendorDisclosure.disclosure_id)
            .where(VendorDisclosure.published_date == date(2026, 2, 1))
            .order_by(VendorDisclosure.id.desc())
        ).all()
    (high_id, _), (low_id, low_disclosure) = tie
    with UnitOfWork(db) as uow:
        repo = uow.repo(DisclosureRepository)
        page = repo.search(limit=1, cursor=f"2026-02-01:{high_id}")
        assert [d.disclosure_id for d in page.items] == [low_disclosure]
        assert page.next_cursor == f"2026-02-01:{low_id}"
        after = repo.search(limit=1, cursor=page.next_cursor)
    assert [d.disclosure_id for d in after.items] == ["google-2025-promptflux"]
    assert after.next_cursor is None


def test_stats_on_empty_table(sqlite_db: Database) -> None:
    """With no rows every statistic is empty and every vendor total is zero."""
    with UnitOfWork(sqlite_db) as uow:
        stats = uow.repo(DisclosureRepository).stats()
    assert stats.by_category == ()
    assert stats.by_domain == ()
    assert stats.lags == ()
    assert stats.totals == dict.fromkeys(VENDORS, 0)


def test_soft_deleted_rows_disappear(db: Database) -> None:
    """A row missing from the next sync is hidden from search, lookups, stats and vector rows."""
    gone = "meta-2026-pakistan-ispr-network"
    kept = [r for r in _records() if r["disclosure_id"] != gone]
    BulkSynchronizer(db).sync(VendorDisclosure, kept, snapshot_id="d-2")
    pid = disclosure_point_id(gone)
    with UnitOfWork(db) as uow:
        repo = uow.repo(DisclosureRepository)
        assert gone not in [d.disclosure_id for d in repo.search(limit=200).items]
        assert repo.inactive_point_ids() == [pid]
        assert repo.by_point_ids([pid, disclosure_point_id("google-2025-promptflux")]).keys() == {
            disclosure_point_id("google-2025-promptflux")
        }
        assert repo.stats().totals["meta"] == 0
        assert pid not in {r.point_id for r in repo.vector_rows()}


def test_refs_and_vector_rows(db: Database) -> None:
    """Lookups rebuild DisclosureRef; vector rows carry title + summary and the filter payload."""
    pid = disclosure_point_id("openai-2026-fish-food")
    with UnitOfWork(db) as uow:
        repo = uow.repo(DisclosureRepository)
        ref = repo.by_point_ids([pid])[pid]
        rows = {r.point_id: r for r in repo.vector_rows()}
    assert ref.models == ("ChatGPT", "Sora")
    assert ref.organization_slug == "openai"
    assert ref.case_url == "https://openai.com/index/disrupting-malicious-uses-of-ai-fish-food/"
    assert ref.published_date == date(2026, 2, 1)
    assert ref.setting is None
    row = rows[pid]
    assert row.text == f"{ref.title}. {ref.summary}"
    assert row.payload == {
        "disclosure_id": "openai-2026-fish-food",
        "vendor": "openai",
        "kind": "threat_case",
        "mit_risk_domain": MISUSE,
        "published_date": "2026-02-01",
    }
    assert len(rows) == 9
    assert len(row.content_hash) == 64
