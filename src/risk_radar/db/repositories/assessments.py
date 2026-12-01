"""Stored risk assessments."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from risk_radar.core.errors import ConflictError, NotFoundError
from risk_radar.db.audit import json_safe
from risk_radar.db.models import RiskAssessment


class AssessmentRepository:
    """Saves assessments and finds reusable ones by input hash and versions."""

    def __init__(self, session: Session) -> None:
        """Bind to one unit-of-work session."""
        self._s = session

    def _find(self, assessment_id: str) -> RiskAssessment | None:
        """Return a non-deleted assessment by id, if any."""
        stmt = select(RiskAssessment).where(
            RiskAssessment.assessment_id == assessment_id, RiskAssessment.is_deleted.is_(False)
        )
        return self._s.execute(stmt).scalar_one_or_none()

    def save(
        self,
        *,
        assessment_id: str,
        input_hash: str,
        input_text: str,
        parameters: Mapping[str, Any],
        result: Mapping[str, Any],
        data_version: str,
        model_version: str | None,
        mode: str,
    ) -> RiskAssessment:
        """Insert an assessment; saving the same id again with the same input is a no-op."""
        existing = self._find(assessment_id)
        if existing is not None:
            if existing.input_hash != input_hash:
                raise ConflictError(
                    "assessment id already used for another input",
                    details={"assessment_id": assessment_id},
                )
            return existing
        row = RiskAssessment(
            assessment_id=assessment_id,
            input_hash=input_hash,
            input_text=input_text,
            parameters=json_safe(dict(parameters)),
            result=json_safe(dict(result)),
            data_version=data_version,
            model_version=model_version,
            mode=mode,
        )
        self._s.add(row)
        self._s.flush()
        return row

    def get(self, assessment_id: str) -> RiskAssessment:
        """Return an assessment or raise NotFoundError."""
        row = self._find(assessment_id)
        if row is None:
            raise NotFoundError("assessment not found", details={"assessment_id": assessment_id})
        return row

    def latest_by_input(
        self, input_hash: str, data_version: str, model_version: str | None
    ) -> RiskAssessment | None:
        """Return the newest assessment for the same input, data version and model version."""
        model_cond = (
            RiskAssessment.model_version.is_(None)
            if model_version is None
            else RiskAssessment.model_version == model_version
        )
        stmt = (
            select(RiskAssessment)
            .where(
                RiskAssessment.input_hash == input_hash,
                RiskAssessment.data_version == data_version,
                model_cond,
                RiskAssessment.is_deleted.is_(False),
            )
            .order_by(RiskAssessment.created_at.desc(), RiskAssessment.id.desc())
            .limit(1)
        )
        return self._s.execute(stmt).scalar_one_or_none()
