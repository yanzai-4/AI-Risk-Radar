"""Persistence of trained models (joblib artifacts + ml_models rows) and the active-model holder."""

from __future__ import annotations

import os
import re
import tempfile
import threading
from pathlib import Path
from typing import Any

import joblib
from sqlalchemy import select

from risk_radar.core.errors import DataQualityError, InputValidationError, NotFoundError
from risk_radar.core.logging import get_logger, kv
from risk_radar.db.models import MLModel
from risk_radar.db.session import Database
from risk_radar.ml.base import RiskModel
from risk_radar.ml.model import SklearnRiskModel
from risk_radar.ml.trainer import TrainingReport

_logger = get_logger(__name__)
_VERSION_RE = re.compile(r"^[0-9a-f]{8,32}$")


class ModelRegistry:
    """Stores model artifacts under `models_dir` and their metadata in `ml_models`."""

    def __init__(self, db: Database, models_dir: Path) -> None:
        """Bind the registry to a database and an artifact directory."""
        self._db = db
        self._models_dir = Path(models_dir)

    def find_by_fingerprint(self, training_fingerprint: str) -> str | None:
        """Return a non-deleted model version trained on exactly this data, if any."""
        with self._db.session() as s:
            return s.scalars(
                select(MLModel.model_version)
                .where(
                    MLModel.training_fingerprint == training_fingerprint,
                    MLModel.is_deleted.is_(False),
                )
                .order_by(MLModel.id)
                .limit(1)
            ).first()

    def register(self, report: TrainingReport, model: SklearnRiskModel) -> str:
        """Save the artifact atomically and insert the metadata row if absent (idempotent)."""
        version = _checked_version(model.version)
        path = self._artifact_path(version)
        if not path.exists():
            self._models_dir.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self._models_dir, suffix=".tmp")
            os.close(fd)
            try:
                joblib.dump(model, tmp)
                os.replace(tmp, path)
            except BaseException:
                Path(tmp).unlink(missing_ok=True)
                raise
            _logger.info("model artifact saved", extra=kv(version=version, path=str(path)))
        with self._db.session() as s:
            row = s.scalars(select(MLModel).where(MLModel.model_version == version)).first()
            if row is None:
                s.add(
                    MLModel(
                        model_version=version,
                        algorithm=report.best_candidate,
                        labels=list(model.labels),
                        metrics=report.to_dict(),
                        training_fingerprint=report.training_fingerprint,
                        artifact_path=path.name,
                        library_versions=dict(report.library_versions),
                    )
                )
                _logger.info("model registered", extra=kv(version=version))
            elif row.is_deleted:
                row.restore()
                _logger.warning(
                    "soft-deleted model restored on re-register", extra=kv(version=version)
                )
            else:
                _logger.debug("model already registered", extra=kv(version=version))
        return version

    def activate(self, version: str) -> None:
        """Mark `version` as the only active model in a single transaction."""
        with self._db.session() as s:
            target = self._row(s, version)
            for row in s.scalars(select(MLModel).where(MLModel.is_active.is_(True))):
                if row.model_version != version:
                    row.is_active = False
            target.is_active = True
        _logger.info("model activated", extra=kv(version=version))

    def active_version(self) -> str | None:
        """Return the version of the active, non-deleted model, if any."""
        with self._db.session() as s:
            return s.scalars(
                select(MLModel.model_version).where(
                    MLModel.is_active.is_(True), MLModel.is_deleted.is_(False)
                )
            ).first()

    def load(self, version: str) -> SklearnRiskModel:
        """Load a registered model artifact from `models_dir` and verify its version."""
        with self._db.session() as s:
            artifact = self._row(s, version).artifact_path
        root = self._models_dir.resolve()
        path = (root / artifact).resolve()
        if path.parent != root:
            raise DataQualityError(
                "artifact path escapes the models directory", details={"artifact_path": artifact}
            )
        if not path.is_file():
            raise NotFoundError(
                "model artifact missing", details={"version": version, "path": str(path)}
            )
        try:
            model = joblib.load(path)
        except Exception as exc:
            raise DataQualityError(
                "model artifact unreadable", details={"version": version, "error": str(exc)}
            ) from exc
        if not isinstance(model, SklearnRiskModel) or model.version != version:
            raise DataQualityError(
                "model artifact does not match its version",
                details={"version": version, "embedded": getattr(model, "version", None)},
            )
        _logger.debug("model loaded", extra=kv(version=version))
        return model

    def load_active(self) -> SklearnRiskModel | None:
        """Load the active model, or None when none is active."""
        version = self.active_version()
        return None if version is None else self.load(version)

    def report(self, version: str) -> dict[str, Any]:
        """Return the stored training report of a model."""
        with self._db.session() as s:
            return dict(self._row(s, version).metrics)

    def _artifact_path(self, version: str) -> Path:
        """Return the artifact path of a version inside `models_dir`."""
        return self._models_dir / f"{version}.joblib"

    @staticmethod
    def _row(session: Any, version: str) -> MLModel:
        """Return the non-deleted row of `version` or raise NotFoundError."""
        row = session.scalars(
            select(MLModel).where(MLModel.model_version == version, MLModel.is_deleted.is_(False))
        ).first()
        if row is None:
            raise NotFoundError("model version not found", details={"version": version})
        return row


def _checked_version(version: str) -> str:
    """Validate that a version is a lowercase hex string usable as a file name."""
    if not _VERSION_RE.fullmatch(version):
        raise InputValidationError("invalid model version", details={"version": version})
    return version


class ActiveModelHolder:
    """Thread-safe holder of the currently active model (atomic reference swap)."""

    def __init__(self, model: RiskModel | None = None) -> None:
        """Start with an optional initial model."""
        self._lock = threading.RLock()
        self._model = model

    def current(self) -> RiskModel | None:
        """Return the active model, or None."""
        with self._lock:
            return self._model

    def swap(self, model: RiskModel | None) -> RiskModel | None:
        """Replace the active model and return the previous one."""
        with self._lock:
            previous, self._model = self._model, model
        _logger.info(
            "active model swapped",
            extra=kv(version=None if model is None else model.version),
        )
        return previous

    def refresh(self, registry: ModelRegistry) -> RiskModel | None:
        """Load the registry's active model and swap it in; return the new model."""
        model = registry.load_active()
        with self._lock:
            if model is None or self._model is None or self._model.version != model.version:
                self.swap(model)
            return self._model
