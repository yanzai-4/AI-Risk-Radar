"""Raw CSV readers for the AIID snapshot files (strings only, column checks)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from risk_radar.core.errors import DataQualityError
from risk_radar.core.logging import get_logger, kv

_logger = get_logger(__name__)

INCIDENT_COLUMNS: tuple[str, ...] = (
    "incident_id",
    "date",
    "reports",
    "Alleged deployer of AI system",
    "Alleged developer of AI system",
    "Alleged harmed or nearly harmed parties",
    "description",
    "title",
)
REPORT_COLUMNS: tuple[str, ...] = (
    "report_number",
    "title",
    "url",
    "source_domain",
    "date_published",
    "epoch_date_published",
    "language",
    "authors",
)
CLASSIFICATION_COLUMNS: tuple[str, ...] = ("Namespace", "Incident ID", "Published")
MIT_COLUMNS: tuple[str, ...] = (
    *CLASSIFICATION_COLUMNS,
    "Risk Domain",
    "Risk Subdomain",
    "Entity",
    "Timing",
    "Intent",
)
DUPLICATE_COLUMNS: tuple[str, ...] = ("duplicate_incident_number", "true_incident_number")


def _require(frame_columns: Sequence[str], required: Sequence[str], path: Path) -> None:
    """Raise DataQualityError naming every required column absent from a file."""
    missing = [c for c in required if c not in frame_columns]
    if missing:
        raise DataQualityError(
            f"{path.name} is missing required columns",
            details={"file": path.name, "missing": missing},
        )


class AiidCsvReader:
    """Reads each AIID CSV as an all-string DataFrame (empty cells become NA)."""

    def _read(self, path: Path, required: Sequence[str]) -> pd.DataFrame:
        """Read a whole CSV as strings after checking its header."""
        header = pd.read_csv(path, nrows=0).columns
        _require(list(header), required, path)
        frame = pd.read_csv(path, dtype="string", keep_default_na=False, na_values=[""])
        _logger.debug("read csv", extra=kv(file=path.name, rows=len(frame)))
        return frame

    def incidents(self, path: Path) -> pd.DataFrame:
        """Read incidents.csv."""
        return self._read(path, INCIDENT_COLUMNS)

    def mit(self, path: Path) -> pd.DataFrame:
        """Read classifications_MIT.csv."""
        return self._read(path, MIT_COLUMNS)

    def gmf(self, path: Path) -> pd.DataFrame:
        """Read classifications_GMF.csv."""
        return self._read(path, CLASSIFICATION_COLUMNS)

    def cset(self, path: Path) -> pd.DataFrame:
        """Read classifications_CSETv1.csv (duplicate headers get pandas' `.1` suffix)."""
        return self._read(path, CLASSIFICATION_COLUMNS)

    def duplicates(self, path: Path) -> pd.DataFrame:
        """Read duplicates.csv."""
        return self._read(path, DUPLICATE_COLUMNS)

    def reports(self, path: Path, *, chunksize: int = 2000) -> pd.DataFrame:
        """Read only the used columns of reports.csv in chunks (skips the heavy `text`)."""
        if chunksize < 1:
            raise ValueError("chunksize must be >= 1")
        header = pd.read_csv(path, nrows=0).columns
        _require(list(header), REPORT_COLUMNS, path)
        chunks = pd.read_csv(
            path,
            usecols=list(REPORT_COLUMNS),
            dtype="string",
            keep_default_na=False,
            na_values=[""],
            chunksize=chunksize,
        )
        with chunks as reader:
            parts = list(reader)
        frame = (
            pd.concat(parts, ignore_index=True)
            if parts
            else pd.DataFrame({c: pd.Series(dtype="string") for c in REPORT_COLUMNS})
        )
        frame = frame.loc[:, list(REPORT_COLUMNS)]
        _logger.debug("read csv", extra=kv(file=path.name, rows=len(frame), chunks=len(parts)))
        return frame
