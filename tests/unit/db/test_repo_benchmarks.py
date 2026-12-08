"""BenchmarkRepository on SQLite: ratings per slug, model statistics and soft deletes."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from risk_radar.core.errors import InputValidationError
from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.models import AiModel, OrgRatingRow
from risk_radar.db.repositories.benchmarks import BenchmarkRepository
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.external import OrgModelStats, OrgRating
from risk_radar.external.benchmarks.epoch import read_epoch
from risk_radar.external.benchmarks.ratings import rating_record, ratings_frame
from risk_radar.external.schema import AI_MODELS, ORG_RATINGS
from risk_radar.ingestion.schema import DataQualityReport, frame_to_records, with_content_hash
from risk_radar.knowledge.curated import OrgMap, OrgMapFile

EPOCH = (
    Path(__file__).resolve().parents[2]
    / "fixtures"
    / "external"
    / "epoch"
    / "notable_ai_models.csv"
)
FMTI = "https://crfm.stanford.edu/fmti/"
FLI = "https://futureoflife.org/ai-safety-index-summer-2026/"
ORG_MAP = OrgMap(
    OrgMapFile(
        version=1,
        mappings={
            "Google DeepMind": "google-deepmind",
            "Google": "google",
            "Meta AI": "meta",
            "Anthropic": "anthropic",
        },
    )
)


@pytest.fixture
def db(sqlite_db: Database) -> Database:
    """Load four ratings and the Epoch fixture, then soft-delete the 2023 FMTI rating."""
    ratings = ratings_frame(
        [
            rating_record(
                "fmti", "2025-12", "Anthropic", "total", "anthropic", value_num=46.0, url=FMTI
            ),
            rating_record(
                "fmti", "2023-10", "Anthropic", "total", "anthropic", value_num=36.0, url=FMTI
            ),
            rating_record(
                "fli_index",
                "2026-07",
                "Anthropic",
                "overall_grade",
                "anthropic",
                value_text="C+",
                url=FLI,
            ),
            rating_record("fmti", "2025-12", "OpenAI", "total", "openai", value_num=35.0, url=FMTI),
        ]
    )
    models = with_content_hash(read_epoch(EPOCH, ORG_MAP, DataQualityReport()), AI_MODELS)
    sync = BulkSynchronizer(sqlite_db)
    sync.sync(OrgRatingRow, frame_to_records(ratings, ORG_RATINGS), snapshot_id="b-1")
    sync.sync(AiModel, frame_to_records(models, AI_MODELS), snapshot_id="b-1")
    kept = ratings.loc[ratings["edition"] != "2023-10"]
    sync.sync(OrgRatingRow, frame_to_records(kept, ORG_RATINGS), snapshot_id="b-2")
    return sqlite_db


def test_ratings_for_returns_active_rows_in_order(db: Database) -> None:
    """Only active ratings of the slugs come back, ordered by source, edition and metric."""
    with UnitOfWork(db) as uow:
        ratings = uow.repo(BenchmarkRepository).ratings_for(("anthropic",))
    assert ratings == (
        OrgRating("fli_index", "2026-07", "overall_grade", None, "C+", FLI, "Anthropic"),
        OrgRating("fmti", "2025-12", "total", 46.0, None, FMTI, "Anthropic"),
    )


def test_ratings_for_family_keeps_rated_names(db: Database) -> None:
    """Several slugs merge their ratings; each keeps the name of the entity that was rated."""
    with UnitOfWork(db) as uow:
        ratings = uow.repo(BenchmarkRepository).ratings_for(("openai", "anthropic"))
    assert [(r.source, r.edition, r.organization_key) for r in ratings] == [
        ("fli_index", "2026-07", "Anthropic"),
        ("fmti", "2025-12", "Anthropic"),
        ("fmti", "2025-12", "OpenAI"),
    ]


def test_ratings_for_unknown_slug_is_empty(db: Database) -> None:
    """A slug without ratings returns an empty tuple."""
    with UnitOfWork(db) as uow:
        assert uow.repo(BenchmarkRepository).ratings_for(("nobody",)) == ()


def test_model_stats_aggregates_per_family(db: Database) -> None:
    """Counts, frontier counts, latest model and maximum compute over one or several slugs."""
    with UnitOfWork(db) as uow:
        repo = uow.repo(BenchmarkRepository)
        deepmind = repo.model_stats(("google-deepmind",))
        google = repo.model_stats(("google",))
        family = repo.model_stats(("google", "google-deepmind"))
        missing = repo.model_stats(("openai",))
    assert deepmind == OrgModelStats(1, 1, "Gemini 1.0 Ultra", date(2023, 12, 6), 5.0000000001e25)
    assert google == OrgModelStats(1, 0, "Gemini 2.5 Deep Think", date(2025, 8, 1), None)
    assert family == OrgModelStats(2, 1, "Gemini 2.5 Deep Think", date(2025, 8, 1), 5.0000000001e25)
    assert missing is None


@pytest.mark.parametrize("method", ["ratings_for", "model_stats"])
@pytest.mark.parametrize("slugs", [(), ("",), ("anthropic", "   ")])
def test_blank_slugs_are_rejected(db: Database, method: str, slugs: tuple[str, ...]) -> None:
    """An empty slug list or a blank slug is invalid input for both queries."""
    with UnitOfWork(db) as uow, pytest.raises(InputValidationError):
        getattr(uow.repo(BenchmarkRepository), method)(slugs)
