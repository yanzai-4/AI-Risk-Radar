"""Model predictions per incident and model version."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from risk_radar.core.errors import InputValidationError
from risk_radar.db.models import RiskPredictionRow
from risk_radar.db.repositories._common import chunked

_FIELDS = ("predicted_domain", "confidence", "probabilities")


class PredictionRepository:
    """Idempotent batched upsert and lookup of risk predictions."""

    def __init__(self, session: Session) -> None:
        """Bind to one unit-of-work session."""
        self._s = session

    @staticmethod
    def _validate(row: Mapping[str, Any]) -> tuple[int, str]:
        """Validate one prediction row and return its natural key."""
        missing = [k for k in ("incident_id", "model_version", *_FIELDS) if k not in row]
        if missing:
            raise InputValidationError("prediction row is incomplete", details={"missing": missing})
        return int(row["incident_id"]), str(row["model_version"])

    def upsert_many(self, rows: Sequence[Mapping[str, Any]]) -> int:
        """Insert or update predictions in batches of 1000; return the number of rows written."""
        by_key: dict[tuple[int, str], Mapping[str, Any]] = {}
        for row in rows:
            by_key[self._validate(row)] = row
        written = 0
        for batch in chunked(list(by_key.items())):
            versions = {version for (_id, version), _row in batch}
            ids = [incident_id for (incident_id, _v), _row in batch]
            stmt = select(RiskPredictionRow).where(
                RiskPredictionRow.model_version.in_(versions),
                RiskPredictionRow.incident_id.in_(ids),
            )
            existing = {
                (p.incident_id, p.model_version): p for p in self._s.execute(stmt).scalars()
            }
            for key, row in batch:
                values = {
                    "predicted_domain": str(row["predicted_domain"]),
                    "confidence": float(row["confidence"]),
                    "probabilities": {str(k): float(v) for k, v in row["probabilities"].items()},
                }
                current = existing.get(key)
                if current is None:
                    self._s.add(
                        RiskPredictionRow(incident_id=key[0], model_version=key[1], **values)
                    )
                    written += 1
                    continue
                changed = current.is_deleted
                current.restore()
                for field, value in values.items():
                    if getattr(current, field) != value:
                        setattr(current, field, value)
                        changed = True
                written += int(changed)
            self._s.flush()
        return written

    def for_model(self, model_version: str) -> dict[int, RiskPredictionRow]:
        """Return non-deleted predictions of one model keyed by incident id."""
        stmt = select(RiskPredictionRow).where(
            RiskPredictionRow.model_version == model_version,
            RiskPredictionRow.is_deleted.is_(False),
        )
        return {p.incident_id: p for p in self._s.execute(stmt).scalars()}
