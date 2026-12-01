"""Unit tests for the idempotent ingestion pipeline (SQLite, in-memory Qdrant, fake graph)."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Any

import pytest
from sqlalchemy import func, select

from risk_radar.core.errors import (
    DataQualityError,
    IngestionLockedError,
    InputValidationError,
)
from risk_radar.db.models import AuditLog, Incident, IngestionRun, RiskPredictionRow, Snapshot
from risk_radar.domain.enums import RunStatus
from risk_radar.ingestion.aliases import AliasResolver
from risk_radar.pipeline import IngestionPipeline, PipelineContext
from risk_radar.pipeline.stages import LoadRelationalStage

if TYPE_CHECKING:
    from tests.unit.pipeline.conftest import Harness

SNAPSHOT_ID = "20261123100712"
ALL = (
    "acquire",
    "load_relational",
    "index_vectors",
    "sync_graph",
    "train_model",
    "predict_risks",
)


def _non_run_audit_rows(h: Harness) -> int:
    """Count audit rows of every table except the run bookkeeping table."""
    with h.db.session() as s:
        return s.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.entity_table != IngestionRun.__tablename__)
        )


def _runs(h: Harness) -> list[tuple[str, str]]:
    """Return (stage, status) of every recorded run in insertion order."""
    with h.db.session() as s:
        return [
            tuple(r)
            for r in s.execute(
                select(IngestionRun.stage, IngestionRun.status).order_by(IngestionRun.id)
            )
        ]


def test_first_run_executes_every_stage(harness: Harness) -> None:
    """A fresh database runs all six stages and fills every store."""
    report = harness.pipeline.run(SNAPSHOT_ID)
    assert report.statuses() == dict.fromkeys(ALL, "succeeded")
    load = report.outcome("load_relational").stats
    assert load["tables"]["incidents"]["inserted"] == 14
    assert load["quality"]["clean_rows"]["incidents"] == 14
    index = report.outcome("index_vectors").stats
    assert index["embedded"] == index["active"] == harness.store.count()
    assert index["soft_deleted"] == 0
    assert len(harness.graph.syncs) == 1
    snapshot, graph_run = harness.graph.syncs[0]
    assert graph_run == report.outcome("sync_graph").run_id
    assert len(snapshot.incidents) == 14
    assert {link.incident_id for link in snapshot.risk_links} >= {1, 3}
    train = report.outcome("train_model").stats
    assert train["trained"] is True
    assert harness.holder.current() is not None
    assert harness.holder.current().version == train["model_version"]
    predict = report.outcome("predict_risks").stats
    assert predict["model_version"] == train["model_version"]
    assert predict["predicted"] == predict["written"] > 0
    assert len(harness.changes) == 3  # relational load, model activation, predictions
    with harness.db.session() as s:
        snap = s.scalars(select(Snapshot)).one()
        assert snap.status == "extracted"
        assert s.scalar(select(func.count()).select_from(RiskPredictionRow)) == predict["written"]


def test_second_run_skips_everything_but_acquire(harness: Harness) -> None:
    """Re-running unchanged input performs no data writes, upserts or graph syncs."""
    first = harness.pipeline.run(SNAPSHOT_ID)
    audit_before = _non_run_audit_rows(harness)
    embedded_before = len(harness.embedder.embedded)
    changes_before = len(harness.changes)
    second = harness.pipeline.run(SNAPSHOT_ID)
    assert second.statuses() == {"acquire": "succeeded", **dict.fromkeys(ALL[1:], "skipped")}
    assert second.pipeline_run_id != first.pipeline_run_id
    for stage in ALL[1:]:
        assert second.outcome(stage).run_id == first.outcome(stage).run_id
        assert second.outcome(stage).fingerprint == first.outcome(stage).fingerprint
    assert _non_run_audit_rows(harness) == audit_before
    assert len(harness.embedder.embedded) == embedded_before
    assert len(harness.graph.syncs) == 1
    assert len(harness.changes) == changes_before
    assert harness.source.calls == 2


def test_failure_records_and_rerun_resumes(harness: Harness) -> None:
    """A failing stage stops the run; the re-run skips finished stages and resumes there."""
    harness.graph.fail = True
    with pytest.raises(RuntimeError, match="graph down"):
        harness.pipeline.run(SNAPSHOT_ID)
    assert _runs(harness) == [
        ("acquire", "succeeded"),
        ("load_relational", "succeeded"),
        ("index_vectors", "succeeded"),
        ("sync_graph", "failed"),
    ]
    with harness.db.session() as s:
        error = s.scalars(
            select(IngestionRun.error).where(IngestionRun.status == RunStatus.FAILED.value)
        ).one()
    assert error == {"type": "RuntimeError", "message": "graph down"}
    harness.graph.fail = False
    report = harness.pipeline.run(SNAPSHOT_ID)
    assert report.statuses() == {
        "acquire": "succeeded",
        "load_relational": "skipped",
        "index_vectors": "skipped",
        "sync_graph": "succeeded",
        "train_model": "succeeded",
        "predict_risks": "succeeded",
    }


def test_force_reruns_every_stage_without_changing_data(harness: Harness) -> None:
    """`force=True` executes skipped stages again; unchanged data stays unwritten."""
    harness.pipeline.run(SNAPSHOT_ID)
    audit_before = _non_run_audit_rows(harness)
    embedded_before = len(harness.embedder.embedded)
    report = harness.pipeline.run(SNAPSHOT_ID, force=True)
    assert report.statuses() == dict.fromkeys(ALL, "succeeded")
    assert report.outcome("load_relational").stats["writes"] == 0
    assert report.outcome("index_vectors").stats["embedded"] == 0
    assert report.outcome("train_model").stats["trained"] is False
    assert report.outcome("predict_risks").stats["written"] == 0
    assert len(harness.graph.syncs) == 2
    assert len(harness.embedder.embedded) == embedded_before
    assert _non_run_audit_rows(harness) == audit_before


def test_changed_row_reruns_downstream_and_reembeds_only_it(harness: Harness) -> None:
    """Editing one unlabelled incident reloads, re-embeds only it, re-syncs and re-predicts."""
    harness.pipeline.run(SNAPSHOT_ID)
    path = harness.raw_dir / "incidents.csv"
    text = path.read_text(encoding="utf-8")
    assert text.count("Synthetic bad date incident") == 1
    path.write_text(
        text.replace("Synthetic bad date incident", "Synthetic bad date incident v2"),
        encoding="utf-8",
    )
    embedded_before = len(harness.embedder.embedded)
    report = harness.pipeline.run(SNAPSHOT_ID)
    assert report.statuses() == {
        "acquire": "succeeded",
        "load_relational": "succeeded",
        "index_vectors": "succeeded",
        "sync_graph": "succeeded",
        "train_model": "skipped",  # the edited incident carries no human label
        "predict_risks": "succeeded",
    }
    tables = report.outcome("load_relational").stats["tables"]
    assert tables["incidents"]["updated"] == 1
    assert sum(t["inserted"] + t["soft_deleted"] for t in tables.values()) == 0
    assert harness.embedder.embedded[embedded_before:] == ["Synthetic bad date incident v2. "]
    assert report.outcome("index_vectors").stats["unchanged"] == (
        report.outcome("index_vectors").stats["active"] - 1
    )
    assert len(harness.graph.syncs) == 2


def test_concurrent_runs_exactly_one_locked(harness: Harness) -> None:
    """Two threads racing for the ingest lock: one runs, the other gets IngestionLockedError."""
    harness.graph.release = threading.Event()
    results: dict[str, Any] = {}

    def first() -> None:
        """Run the pipeline and keep its outcome."""
        try:
            results["first"] = harness.pipeline.run(SNAPSHOT_ID)
        except Exception as exc:  # pragma: no cover - reported via results
            results["first"] = exc

    worker = threading.Thread(target=first)
    worker.start()
    assert harness.graph.entered.wait(10)
    with pytest.raises(IngestionLockedError):
        harness.pipeline.run(SNAPSHOT_ID)
    harness.graph.release.set()
    worker.join(10)
    assert results["first"].statuses()["predict_risks"] == "succeeded"


def test_run_ids_appear_in_audit_rows(harness: Harness) -> None:
    """Audit rows written by a stage carry that stage's run id."""
    report = harness.pipeline.run(SNAPSHOT_ID)
    load_run = report.outcome("load_relational").run_id
    predict_run = report.outcome("predict_risks").run_id
    with harness.db.session() as s:
        by_table = {
            table: set(run_ids.split(","))
            for table, run_ids in s.execute(
                select(AuditLog.entity_table, func.group_concat(AuditLog.run_id.distinct()))
                .where(AuditLog.entity_table != IngestionRun.__tablename__)
                .group_by(AuditLog.entity_table)
            )
        }
    assert by_table["incidents"] == {load_run}
    assert by_table["risk_predictions"] == {predict_run}


def test_only_runs_selected_stages_plus_always_run(harness: Harness) -> None:
    """`only` restricts execution to the named stages plus the always-run acquire stage."""
    report = harness.pipeline.run(SNAPSHOT_ID, only=["load_relational"])
    assert report.statuses() == {"acquire": "succeeded", "load_relational": "succeeded"}
    assert harness.embedder.embedded == []
    assert harness.graph.syncs == []


def test_only_rejects_unknown_stage(harness: Harness) -> None:
    """Unknown stage names are rejected before anything runs."""
    with pytest.raises(InputValidationError):
        harness.pipeline.run(SNAPSHOT_ID, only=["nope"])
    assert _runs(harness) == []


def test_duplicate_stage_names_rejected(harness: Harness) -> None:
    """A pipeline cannot contain two stages with the same name."""
    stage = LoadRelationalStage(None, None, lambda: None, aliases=AliasResolver({}))  # type: ignore[arg-type]
    with pytest.raises(InputValidationError):
        IngestionPipeline([stage, stage], harness.db, None)  # type: ignore[arg-type]


def test_load_requires_acquired_paths() -> None:
    """Without the acquire stage's CSV paths the relational fingerprint cannot be computed."""
    stage = LoadRelationalStage(None, None, lambda: None, aliases=AliasResolver({}))  # type: ignore[arg-type]
    with pytest.raises(DataQualityError):
        stage.fingerprint(PipelineContext(snapshot_id=SNAPSHOT_ID, pipeline_run_id="p"))


def test_soft_deleted_incident_hidden_in_vectors(harness: Harness) -> None:
    """An incident that disappears from the CSV is soft-deleted and its point hidden."""
    harness.pipeline.run(SNAPSHOT_ID)
    active_before = harness.store.count()
    path = harness.raw_dir / "incidents.csv"
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    kept = [line for line in lines if ",90002," not in line]
    assert len(kept) == len(lines) - 1
    path.write_text("".join(kept), encoding="utf-8")
    report = harness.pipeline.run(SNAPSHOT_ID)
    assert report.outcome("load_relational").stats["tables"]["incidents"]["soft_deleted"] == 1
    assert report.outcome("index_vectors").stats["soft_deleted"] >= 1
    assert harness.store.count() == active_before - 1


def _rewrite(h: Harness, old: str, new: str) -> None:
    """Replace one unique fragment of the fixture incidents.csv."""
    path = h.raw_dir / "incidents.csv"
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_alias_change_reruns_load_relational(harness: Harness) -> None:
    """Changing the alias mapping with identical CSVs changes the fingerprint and reloads."""
    harness.pipeline.run(SNAPSHOT_ID)
    aliases = dict(AliasResolver.from_yaml().aliases)
    aliases["navya"] = "keolis-north-america"
    report = harness.make_pipeline(AliasResolver(aliases)).run(SNAPSHOT_ID)
    assert report.outcome("load_relational").status is RunStatus.SUCCEEDED
    tables = report.outcome("load_relational").stats["tables"]
    assert tables["organizations"]["updated"] >= 1


def test_restored_incident_found_again_by_vector_search(harness: Harness) -> None:
    """An incident dropped in run 2 and restored unchanged in run 3 is searchable again."""
    harness.pipeline.run(SNAPSHOT_ID)
    path = harness.raw_dir / "incidents.csv"
    original = path.read_text(encoding="utf-8")
    lines = original.splitlines(keepends=True)
    path.write_text("".join(line for line in lines if ",90002," not in line), encoding="utf-8")
    harness.pipeline.run(SNAPSHOT_ID)
    query = harness.embedder.embed_query("Synthetic bad date incident. ")
    assert 90002 not in {h.point_id for h in harness.store.search(query, limit=50)}
    path.write_text(original, encoding="utf-8")
    report = harness.pipeline.run(SNAPSHOT_ID)
    assert report.outcome("load_relational").stats["tables"]["incidents"]["restored"] == 1
    hits = harness.store.search(query, limit=50)
    assert 90002 in {h.point_id for h in hits}


def test_snapshot_a_b_a_reloads_a(harness: Harness) -> None:
    """Rolling back to an earlier snapshot reloads it instead of skipping, restoring A's data."""
    first = harness.pipeline.run(SNAPSHOT_ID)
    _rewrite(harness, "Synthetic bad date incident", "Synthetic bad date incident B")
    harness.pipeline.run(SNAPSHOT_ID)
    _rewrite(harness, "Synthetic bad date incident B", "Synthetic bad date incident")
    third = harness.pipeline.run(SNAPSHOT_ID)
    load = third.outcome("load_relational")
    assert load.status is RunStatus.SUCCEEDED
    assert load.fingerprint == first.outcome("load_relational").fingerprint
    assert load.stats["tables"]["incidents"]["updated"] == 1
    with harness.db.session() as s:
        title = s.scalar(select(Incident.title).where(Incident.incident_id == 90002))
    assert title == "Synthetic bad date incident"
