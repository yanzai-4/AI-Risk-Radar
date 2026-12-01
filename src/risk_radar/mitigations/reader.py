"""Reads and cleans the MIT AI Risk Mitigation Repository workbook into a `MITIGATIONS` frame."""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from risk_radar.core.errors import DataQualityError
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.ingestion.schema import DataQualityReport, with_content_hash
from risk_radar.mitigations.schema import (
    DOCUMENTS_SHEET,
    MITIGATIONS,
    MITIGATIONS_SHEET,
    RISK_DOMAIN_BY_CODE,
    mitigation_point_id,
)

_logger = get_logger(__name__)

TABLE = MITIGATIONS.name

#: Workbook column -> frame column for the plain text columns copied as-is (after cleaning).
TEXT_COLUMNS: dict[str, str] = {
    "Mitigation ID": "mitigation_id",
    "Name": "name",
    "Definition": "definition",
    "Additional information": "additional_information",
    "Source ID": "source_id",
    "Mitigation Domain": "mitigation_domain",
    "Mitigation Function": "mitigation_function",
    "Implementing AI Actor": "actor",
    "AI Lifecycle Stage": "lifecycle_stage",
    "AI Risk Subdomain": "risk_subdomain",
    "NIST AI RMF Function": "nist_function",
    "AI Risk: classified by": "risk_classified_by",
}
DOMAIN_CODE_COLUMN = "AI Risk Domain code"
DOMAIN_LABEL_COLUMN = "AI Risk Domain"
REQUIRED_COLUMNS: tuple[str, ...] = (*TEXT_COLUMNS, DOMAIN_CODE_COLUMN, DOMAIN_LABEL_COLUMN)
DOCUMENT_COLUMNS: tuple[str, ...] = ("Source ID", "Reference", "DOI", "URL")

#: Taxonomy columns where these placeholder values mean "no value".
CATEGORY_COLUMNS: tuple[str, ...] = (
    "mitigation_domain",
    "mitigation_function",
    "actor",
    "lifecycle_stage",
    "risk_subdomain",
    "nist_function",
)
PLACEHOLDERS = frozenset({"unable to classify", "subdomain not coded"})

#: Length of the `mitigations.name` column; longer names are dropped (`name_too_long`).
NAME_MAX_LENGTH = 1024

_WORD_RE = re.compile(r"[a-z0-9]+")


def _label_key(label: str) -> tuple[str, ...]:
    """Normalise a domain label for comparison ('&' = 'and', no numbering, no plural 's')."""
    text = re.sub(r"^\s*\d+\.\s*", "", label.lower()).replace("&", " and ")
    return tuple(w.removesuffix("s") for w in _WORD_RE.findall(text))


_CANONICAL_KEYS = {code: _label_key(label) for code, label in RISK_DOMAIN_BY_CODE.items()}


@dataclass(frozen=True, slots=True)
class MitigationFrame:
    """Clean, validated mitigations plus the data-quality report of the read."""

    frame: pd.DataFrame
    quality: DataQualityReport = field(default_factory=DataQualityReport)


def _strip(series: pd.Series) -> pd.Series:
    """Return a string series with whitespace stripped and blanks as NA."""
    out = series.astype("string").str.strip()
    return out.mask(out == "")


class MitigationReader:
    """Cleans the Mitigations sheet and joins source documents (stateless, thread-safe)."""

    def read(self, path: Path) -> MitigationFrame:
        """Read `path` and return the clean frame and its quality report."""
        with log_duration(_logger, "mitigation workbook read", path=str(path)) as result:
            raw, documents = self._load(path)
            quality = DataQualityReport()
            frame = self.clean(raw, documents, quality)
            result.update(raw_rows=len(raw), clean_rows=len(frame))
        return MitigationFrame(frame, quality)

    @staticmethod
    def _load(path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Load both sheets as strings; translate unreadable workbooks to DataQualityError."""
        try:
            sheets = pd.read_excel(
                path, sheet_name=[MITIGATIONS_SHEET, DOCUMENTS_SHEET], dtype=str, engine="openpyxl"
            )
        except (ValueError, KeyError, OSError, zipfile.BadZipFile) as exc:
            raise DataQualityError(
                "cannot read mitigation workbook", details={"path": str(path), "error": str(exc)}
            ) from exc
        return sheets[MITIGATIONS_SHEET], sheets[DOCUMENTS_SHEET]

    def clean(
        self, raw: pd.DataFrame, documents: pd.DataFrame, quality: DataQualityReport
    ) -> pd.DataFrame:
        """Apply every cleaning rule, record issues in `quality` and return the valid frame."""
        self._require(raw, REQUIRED_COLUMNS, MITIGATIONS_SHEET)
        self._require(documents, DOCUMENT_COLUMNS, DOCUMENTS_SHEET)
        quality.raw_rows[TABLE] = len(raw)
        frame = pd.DataFrame({dst: _strip(raw[src]) for src, dst in TEXT_COLUMNS.items()})
        frame = self._repair_definitions(frame, quality)
        code = _strip(raw[DOMAIN_CODE_COLUMN])
        label = _strip(raw[DOMAIN_LABEL_COLUMN])
        frame = self._drop_incomplete(frame, quality)
        frame = self._drop_duplicates(frame, quality)
        frame = self._drop_long_names(frame, quality)
        frame["risk_domain"] = self._domains(
            code.loc[frame.index], label.loc[frame.index], frame["mitigation_id"], quality
        )
        for column in CATEGORY_COLUMNS:
            frame[column] = self._without_placeholders(frame[column])
        frame["risk_subdomain"] = frame["risk_subdomain"].mask(frame["risk_domain"].isna())
        frame = self._join_documents(frame, documents, quality)
        frame["point_id"] = pd.array(
            [mitigation_point_id(m) for m in frame["mitigation_id"]], dtype="Int64"
        )
        frame = with_content_hash(frame.reset_index(drop=True), MITIGATIONS)
        MITIGATIONS.validate(frame)
        quality.clean_rows[TABLE] = len(frame)
        _logger.info("mitigations cleaned", extra=kv(raw=len(raw), clean=len(frame)))
        return frame

    @staticmethod
    def _require(frame: pd.DataFrame, columns: tuple[str, ...], sheet: str) -> None:
        """Raise DataQualityError listing the required columns missing from a sheet."""
        missing = [c for c in columns if c not in frame.columns]
        if missing:
            raise DataQualityError(
                "mitigation workbook is missing required columns",
                details={"sheet": sheet, "missing": missing},
            )

    @staticmethod
    def _repair_definitions(frame: pd.DataFrame, quality: DataQualityReport) -> pd.DataFrame:
        """Use 'Additional information' as the definition when the definition is blank."""
        repair = frame["definition"].isna() & frame["additional_information"].notna()
        quality.add(
            TABLE,
            "definition_from_additional_information",
            int(repair.sum()),
            "repaired",
            frame.loc[repair, "mitigation_id"],
        )
        frame.loc[repair, "definition"] = frame.loc[repair, "additional_information"]
        frame.loc[repair, "additional_information"] = pd.NA
        return frame

    @staticmethod
    def _drop_incomplete(frame: pd.DataFrame, quality: DataQualityReport) -> pd.DataFrame:
        """Drop rows without id, name, definition or source id (counted per rule)."""
        keep = pd.Series(True, index=frame.index)
        for column in ("mitigation_id", "name", "definition", "source_id"):
            missing = keep & frame[column].isna()
            quality.add(
                TABLE,
                f"missing_{column}",
                int(missing.sum()),
                "dropped",
                frame.loc[missing, "mitigation_id"].fillna("<no id>"),
            )
            keep &= ~missing
        return frame.loc[keep].copy()

    @staticmethod
    def _drop_duplicates(frame: pd.DataFrame, quality: DataQualityReport) -> pd.DataFrame:
        """Keep the first row of each mitigation id."""
        duplicated = frame["mitigation_id"].duplicated(keep="first")
        quality.add(
            TABLE,
            "duplicate_mitigation_id",
            int(duplicated.sum()),
            "dropped",
            frame.loc[duplicated, "mitigation_id"],
        )
        return frame.loc[~duplicated]

    @staticmethod
    def _drop_long_names(frame: pd.DataFrame, quality: DataQualityReport) -> pd.DataFrame:
        """Drop rows whose name does not fit the `mitigations.name` column."""
        long = frame["name"].str.len() > NAME_MAX_LENGTH
        quality.add(
            TABLE, "name_too_long", int(long.sum()), "dropped", frame.loc[long, "mitigation_id"]
        )
        return frame.loc[~long]

    @staticmethod
    def _domains(
        code: pd.Series, label: pd.Series, ids: pd.Series, quality: DataQualityReport
    ) -> pd.Series:
        """Map domain codes to canonical labels; count uncoded rows and label mismatches."""
        domain = code.map(RISK_DOMAIN_BY_CODE).astype("string")
        uncoded = domain.isna()
        quality.add(TABLE, "domain_not_coded", int(uncoded.sum()), "kept", ids[uncoded])
        mismatch = pd.Series(
            [
                c in _CANONICAL_KEYS and (pd.isna(lb) or _label_key(lb) != _CANONICAL_KEYS[c])
                for c, lb in zip(code.fillna(""), label, strict=True)
            ],
            index=code.index,
        )
        quality.add(
            TABLE,
            "domain_label_mismatch",
            int(mismatch.sum()),
            "kept",
            ids[mismatch],
        )
        return domain

    @staticmethod
    def _without_placeholders(series: pd.Series) -> pd.Series:
        """Replace 'Unable to Classify'-style placeholders with NA."""
        return series.mask(series.str.lower().isin(PLACEHOLDERS))

    @staticmethod
    def _join_documents(
        frame: pd.DataFrame, documents: pd.DataFrame, quality: DataQualityReport
    ) -> pd.DataFrame:
        """Add `source_reference` and `source_url` (URL, else https://doi.org/<DOI>)."""
        docs = pd.DataFrame({c: _strip(documents[c]) for c in DOCUMENT_COLUMNS})
        docs = docs.dropna(subset=["Source ID"]).drop_duplicates("Source ID")
        doi = docs["DOI"].str.replace(r"^(https?://(dx\.)?doi\.org/|doi:)", "", regex=True)
        docs["source_url"] = docs["URL"].fillna("https://doi.org/" + doi)
        refs = docs.set_index("Source ID")
        frame["source_reference"] = frame["source_id"].map(refs["Reference"]).astype("string")
        frame["source_url"] = frame["source_id"].map(refs["source_url"]).astype("string")
        unknown = ~frame["source_id"].isin(refs.index)
        quality.add(
            TABLE,
            "unknown_source_id",
            int(unknown.sum()),
            "kept",
            frame.loc[unknown, "source_id"].unique(),
        )
        return frame
