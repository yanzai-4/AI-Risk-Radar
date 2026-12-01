"""Tests for ModelRegistry and ActiveModelHolder."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest
from sqlalchemy import func, select

from risk_radar.core.errors import NotFoundError
from risk_radar.db.models import MLModel
from risk_radar.db.session import Database
from risk_radar.ml.registry import ActiveModelHolder, ModelRegistry

TEXTS = ["password leak breach", "autopilot crash", "toxic slur"]


class _FakeModel:
    """Minimal RiskModel stand-in for holder tests."""

    def __init__(self, version: str) -> None:
        """Store the version."""
        self.version = version
        self.labels = ("a",)

    def predict_proba(self, texts):  # type: ignore[no-untyped-def]
        """Return certain predictions."""
        return [{"a": 1.0} for _ in texts]


def _count(db: Database) -> int:
    """Return the number of ml_models rows."""
    with db.session() as s:
        return int(s.scalar(select(func.count()).select_from(MLModel)) or 0)


def _active(db: Database) -> list[str]:
    """Return the versions flagged active."""
    with db.session() as s:
        return list(s.scalars(select(MLModel.model_version).where(MLModel.is_active.is_(True))))


def test_register_is_idempotent(sqlite_db: Database, tmp_path: Path, trained) -> None:
    """A second register adds no row and keeps the same file."""
    report, model = trained
    reg = ModelRegistry(sqlite_db, tmp_path)
    assert reg.register(report, model) == model.version
    path = tmp_path / f"{model.version}.joblib"
    mtime = path.stat().st_mtime_ns
    assert reg.register(report, model) == model.version
    assert _count(sqlite_db) == 1
    assert path.stat().st_mtime_ns == mtime
    assert [p.name for p in tmp_path.iterdir()] == [path.name]
    assert reg.report(model.version)["best_candidate"] == report.best_candidate


def test_activate_keeps_exactly_one(sqlite_db: Database, tmp_path: Path, trained) -> None:
    """Activating another version deactivates the previous one."""
    report, model = trained
    reg = ModelRegistry(sqlite_db, tmp_path)
    reg.register(report, model)
    with sqlite_db.session() as s:
        s.add(
            MLModel(
                model_version="ffff0000ffff0000",
                algorithm="x",
                labels=["a"],
                metrics={},
                training_fingerprint="f",
                artifact_path="ffff0000ffff0000.joblib",
                library_versions={},
            )
        )
    assert reg.active_version() is None
    reg.activate(model.version)
    assert _active(sqlite_db) == [model.version]
    reg.activate("ffff0000ffff0000")
    assert _active(sqlite_db) == ["ffff0000ffff0000"]
    reg.activate(model.version)
    assert _active(sqlite_db) == [model.version]
    assert reg.active_version() == model.version


def test_activate_unknown_raises(sqlite_db: Database, tmp_path: Path) -> None:
    """Unknown versions cannot be activated."""
    with pytest.raises(NotFoundError):
        ModelRegistry(sqlite_db, tmp_path).activate("0123456789abcdef")


def test_load_round_trip(sqlite_db: Database, tmp_path: Path, trained) -> None:
    """A loaded model predicts exactly like the original."""
    report, model = trained
    reg = ModelRegistry(sqlite_db, tmp_path)
    reg.register(report, model)
    assert reg.load_active() is None
    reg.activate(model.version)
    loaded = reg.load_active()
    assert loaded is not None
    assert loaded.version == model.version
    assert loaded.predict_proba(TEXTS) == model.predict_proba(TEXTS)


def test_missing_artifact_raises(sqlite_db: Database, tmp_path: Path, trained) -> None:
    """A deleted artifact file yields NotFoundError."""
    report, model = trained
    reg = ModelRegistry(sqlite_db, tmp_path)
    reg.register(report, model)
    (tmp_path / f"{model.version}.joblib").unlink()
    with pytest.raises(NotFoundError):
        reg.load(model.version)


def test_unknown_version_raises(sqlite_db: Database, tmp_path: Path) -> None:
    """Unknown versions cannot be loaded or reported."""
    reg = ModelRegistry(sqlite_db, tmp_path)
    with pytest.raises(NotFoundError):
        reg.load("0123456789abcdef")
    with pytest.raises(NotFoundError):
        reg.report("0123456789abcdef")


def test_find_by_fingerprint(sqlite_db: Database, tmp_path: Path, trained) -> None:
    """The fingerprint lookup finds registered data and ignores unknown data."""
    report, model = trained
    reg = ModelRegistry(sqlite_db, tmp_path)
    assert reg.find_by_fingerprint(report.training_fingerprint) is None
    reg.register(report, model)
    assert reg.find_by_fingerprint(report.training_fingerprint) == model.version
    assert reg.find_by_fingerprint("nope") is None


def test_holder_refresh(sqlite_db: Database, tmp_path: Path, trained) -> None:
    """refresh loads the active model into the holder."""
    report, model = trained
    reg = ModelRegistry(sqlite_db, tmp_path)
    holder = ActiveModelHolder()
    assert holder.refresh(reg) is None
    reg.register(report, model)
    reg.activate(model.version)
    current = holder.refresh(reg)
    assert current is holder.current()
    assert current is not None
    assert current.version == model.version


def test_holder_concurrent_swap() -> None:
    """Concurrent swaps and reads always see a complete model."""
    models = [_FakeModel(f"{i:016x}") for i in range(8)]
    known = {id(m) for m in models}
    holder = ActiveModelHolder(models[0])
    errors: list[str] = []
    start = threading.Barrier(12)

    def reader() -> None:
        """Read the current model a bounded number of times, yielding between reads."""
        start.wait()
        for _ in range(500):
            m = holder.current()
            if id(m) not in known:
                errors.append(repr(m))
            time.sleep(0)

    def writer(model: _FakeModel) -> None:
        """Swap many times, yielding between swaps."""
        start.wait()
        for _ in range(200):
            holder.swap(model)
            time.sleep(0)

    threads = [threading.Thread(target=reader) for _ in range(4)]
    threads += [threading.Thread(target=writer, args=(m,)) for m in models]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert not any(t.is_alive() for t in threads)
    assert not errors
    assert id(holder.current()) in known
    assert id(holder.swap(None)) in known
    assert holder.current() is None
