"""Tests for IncidentRepository against the seeded SQLite data set."""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import select

from risk_radar.analytics.schema import ANALYTICS_ENTITY_COLUMNS, ANALYTICS_INCIDENT_COLUMNS
from risk_radar.core.errors import InputValidationError, NotFoundError
from risk_radar.db.models import MLModel
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.enums import RiskLabelSource
from risk_radar.domain.models import SearchFilters
from risk_radar.ml.base import PREDICTION_INPUT_COLUMNS, TRAINING_COLUMNS


def test_get_and_require(seeded_db: Database) -> None:
    """get returns rows, require raises NotFoundError for unknown ids."""
    with UnitOfWork(seeded_db) as uow:
        assert uow.incidents.get(1).title == "Face recognition bias"
        assert uow.incidents.get(999) is None
        with pytest.raises(NotFoundError):
            uow.incidents.require(999)


def test_summaries_label_precedence_and_deployers(seeded_db: Database) -> None:
    """Human labels win, else the active model's prediction; deployers are canonical."""
    with UnitOfWork(seeded_db) as uow:
        sums = uow.incidents.summaries([1, 2, 5, 999, 1])
    assert set(sums) == {1, 2, 5}
    assert sums[1].risk.source is RiskLabelSource.HUMAN
    assert sums[1].risk.domain == "1. Discrimination and Toxicity"
    assert sums[1].risk.subdomain == "1.1. Unfair discrimination"
    assert sums[1].deployers == ("meta",)
    assert sums[2].risk.source is RiskLabelSource.MODEL
    assert (sums[2].risk.model_version, sums[2].risk.confidence) == ("m-active", 0.8)
    assert sums[5].risk is None  # only the inactive model predicted it
    assert sums[1].incident_date == date(2018, 3, 1)


def test_summaries_without_active_model(seeded_db: Database) -> None:
    """With no active model unlabeled incidents have no risk label."""
    with seeded_db.session() as s:
        for m in s.execute(select(MLModel)).scalars():
            m.is_active = False
    with UnitOfWork(seeded_db) as uow:
        assert uow.incidents.summaries([2])[2].risk is None
        assert uow.incidents.summaries([]) == {}


def test_detail(seeded_db: Database) -> None:
    """Detail groups entities by role, orders reports newest first, maps classifications."""
    with UnitOfWork(seeded_db) as uow:
        d = uow.incidents.detail(1)
        d3 = uow.incidents.detail(3)
        with pytest.raises(NotFoundError):
            uow.incidents.detail(999)
    assert d.developers == ("openai",)
    assert d.harmed_parties == ()
    assert [r.report_number for r in d.reports] == [11, 10, 12]
    assert d.classifications == {"MIT": {"a": 1}, "GMF": {"g": "x"}}
    assert d.description == "Camera misidentified people."
    assert d3.harmed_parties == ("victims",)
    assert d3.reports == ()


def test_search_pagination_boundaries(seeded_db: Database) -> None:
    """Keyset pages run newest-first, exclude duplicates, and end with no cursor."""
    with UnitOfWork(seeded_db) as uow:
        p1 = uow.incidents.search(limit=2)
        p2 = uow.incidents.search(cursor=p1.next_cursor, limit=2)
        exact = uow.incidents.search(limit=4)
        empty = uow.incidents.search(cursor=1, limit=2)
    assert [s.incident_id for s in p1.items] == [5, 3]
    assert p1.next_cursor == 3
    assert [s.incident_id for s in p2.items] == [2, 1]
    assert p2.next_cursor is None
    assert len(exact.items) == 4
    assert exact.next_cursor is None
    assert list(empty.items) == []
    assert empty.next_cursor is None


def test_search_filters_query_and_org(seeded_db: Database) -> None:
    """Year, domain, exclusion, text and organization (alias) filters combine."""
    with UnitOfWork(seeded_db) as uow:
        repo = uow.incidents

        def ids(**kw: object) -> list[int]:
            """Return ids of a search."""
            return [s.incident_id for s in repo.search(**kw).items]  # type: ignore[arg-type]

        assert ids(filters=SearchFilters(year_from=2020, year_to=2021)) == [3, 2]
        assert ids(filters=SearchFilters(risk_domains=("3. Misinformation",))) == [3]
        assert ids(filters=SearchFilters(exclude_incident_ids=(5, 3))) == [2, 1]
        assert ids(query="fake_news") == [3]
        assert ids(query="BIAS") == [1]
        assert ids(organization_slug="facebook") == [3, 1]
        assert ids(organization_slug="openai") == [2, 1]
        with pytest.raises(NotFoundError):
            repo.search(organization_slug="nope")
        with pytest.raises(InputValidationError):
            repo.search(query="  ")
        with pytest.raises(InputValidationError):
            repo.search(limit=0)
        with pytest.raises(InputValidationError):
            repo.search(filters=SearchFilters(year_from=2022, year_to=2020))


def test_search_hides_soft_deleted(seeded_db: Database) -> None:
    """Soft-deleted incidents disappear from search and become inactive."""
    with UnitOfWork(seeded_db) as uow:
        uow.incidents.require(5).soft_delete()
    with UnitOfWork(seeded_db) as uow:
        assert 5 not in [s.incident_id for s in uow.incidents.search().items]
        assert uow.incidents.inactive_ids() == [4, 5]
        assert uow.incidents.count_active() == 3


def test_vector_rows_and_inactive(seeded_db: Database) -> None:
    """Vector rows cover active canonical incidents with ISO dates and deployers."""
    with UnitOfWork(seeded_db) as uow:
        rows = uow.incidents.vector_rows()
        inactive = uow.incidents.inactive_ids()
        count = uow.incidents.count_active()
    assert [r["incident_id"] for r in rows] == [1, 2, 3, 5]
    assert rows[0]["incident_date"] == "2018-03-01"
    assert rows[2]["incident_date"] is None
    assert rows[0]["deployers"] == ["meta"]
    assert rows[1]["deployers"] == ["openai"]
    assert len(rows[0]["content_hash"]) == 64
    assert set(rows[0]) == {
        "incident_id",
        "title",
        "description",
        "incident_date",
        "year",
        "mit_risk_domain",
        "deployers",
        "content_hash",
    }
    assert inactive == [4]
    assert count == 4


def test_analytics_frames_columns_and_dtypes(seeded_db: Database) -> None:
    """Analytics frames follow the analytics schema contract exactly."""
    with UnitOfWork(seeded_db) as uow:
        incidents, entities = uow.incidents.analytics_frames()
    assert tuple(incidents.columns) == ANALYTICS_INCIDENT_COLUMNS
    assert tuple(entities.columns) == ANALYTICS_ENTITY_COLUMNS
    assert str(incidents["incident_id"].dtype) == "int64"
    assert str(incidents["incident_date"].dtype) == "datetime64[s]"
    assert str(incidents["year"].dtype) == "Int64"
    assert str(incidents["month"].dtype) == "Int64"
    assert str(incidents["predicted_domain"].dtype) == "string"
    assert str(incidents["predicted_confidence"].dtype) == "Float64"
    assert list(incidents["incident_id"]) == [1, 2, 3, 5]
    by_id = incidents.set_index("incident_id")
    assert by_id.loc[2, "predicted_domain"] == "3. Misinformation"
    assert by_id.loc[5, "predicted_domain"] is pd_na()
    assert str(entities["organization_slug"].dtype) == "string"
    assert str(entities["incident_id"].dtype) == "int64"
    meta_rows = entities[(entities.incident_id == 1) & (entities.role == "deployer")]
    assert list(meta_rows["organization_slug"]) == ["meta"]
    assert list(meta_rows["display_name"]) == ["Meta"]
    assert 4 not in set(entities["incident_id"])


def pd_na() -> object:
    """Return pandas.NA."""
    import pandas as pd

    return pd.NA


def test_training_and_prediction_frames(seeded_db: Database) -> None:
    """Training uses human labels; prediction input lists unlabeled (or all) incidents."""
    with UnitOfWork(seeded_db) as uow:
        train = uow.incidents.training_frame()
        unlabeled = uow.incidents.prediction_input_frame()
        everything = uow.incidents.prediction_input_frame(only_unlabeled=False)
    assert tuple(train.columns) == TRAINING_COLUMNS
    assert list(train["incident_id"]) == [1, 3]
    assert train.loc[0, "text"] == "Face recognition bias. Camera misidentified people."
    assert str(train["text"].dtype) == "string"
    assert str(train["incident_id"].dtype) == "int64"
    assert tuple(unlabeled.columns) == PREDICTION_INPUT_COLUMNS
    assert list(unlabeled["incident_id"]) == [2, 5]
    assert list(everything["incident_id"]) == [1, 2, 3, 5]


def test_empty_frames_keep_contract(sqlite_db: Database) -> None:
    """Frames from an empty database still have the contract columns and dtypes."""
    with UnitOfWork(sqlite_db) as uow:
        incidents, entities = uow.incidents.analytics_frames()
        train = uow.incidents.training_frame()
    assert tuple(incidents.columns) == ANALYTICS_INCIDENT_COLUMNS
    assert incidents.empty
    assert str(incidents["incident_date"].dtype) == "datetime64[s]"
    assert tuple(entities.columns) == ANALYTICS_ENTITY_COLUMNS
    assert str(train["label"].dtype) == "string"
