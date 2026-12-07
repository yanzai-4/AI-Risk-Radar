"""File helpers for external readers: zip members, CSV parsing as strings, required columns."""

from __future__ import annotations

import io
import zipfile
from collections.abc import Iterator, Sequence
from pathlib import Path

import pandas as pd

from risk_radar.core.errors import DataQualityError

#: Rows per chunk when scanning the large Anthropic Economic Index files.
CHUNK_ROWS = 250_000


def zip_member(archive: zipfile.ZipFile, name: str) -> str:
    """Return the only member whose base name is `name` (macOS metadata entries ignored)."""
    hits = [
        m
        for m in archive.namelist()
        if not m.startswith("__MACOSX/") and m.rsplit("/", 1)[-1] == name
    ]
    if len(hits) != 1:
        raise DataQualityError(
            "archive member not found exactly once", details={"member": name, "matches": hits}
        )
    return hits[0]


def parse_table(raw: bytes, name: str, *, sep: str = ",", encoding: str = "utf-8") -> pd.DataFrame:
    """Parse CSV/TSV bytes into a frame of strings (empty cells stay empty strings)."""
    try:
        text = raw.decode(encoding)
        return pd.read_csv(io.StringIO(text), sep=sep, dtype=str, keep_default_na=False)
    except (UnicodeDecodeError, ValueError) as exc:
        raise DataQualityError(
            "cannot parse table", details={"file": name, "error": str(exc)}
        ) from exc


def read_zip_table(
    path: Path, name: str, *, sep: str = ",", encoding: str = "utf-8"
) -> pd.DataFrame:
    """Read one CSV/TSV member of a zip archive as strings."""
    try:
        with zipfile.ZipFile(path) as archive:
            raw = archive.read(zip_member(archive, name))
    except (OSError, zipfile.BadZipFile) as exc:
        raise DataQualityError(
            "cannot read archive", details={"path": str(path), "error": str(exc)}
        ) from exc
    return parse_table(raw, name, sep=sep, encoding=encoding)


def read_table(path: Path, *, encoding: str = "utf-8") -> pd.DataFrame:
    """Read one CSV file as strings."""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise DataQualityError(
            "cannot read file", details={"path": str(path), "error": str(exc)}
        ) from exc
    return parse_table(raw, path.name, encoding=encoding)


def require_columns(frame: pd.DataFrame, columns: Sequence[str], source: str) -> None:
    """Raise DataQualityError when any of `columns` is missing from `frame`."""
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        raise DataQualityError(
            "input file is missing columns", details={"source": source, "missing": missing}
        )


def iter_chunks(
    path: Path, columns: Sequence[str], *, chunk_rows: int = CHUNK_ROWS
) -> Iterator[pd.DataFrame]:
    """Yield string chunks of a large CSV restricted to `columns` (missing -> DataQualityError)."""
    try:
        header = pd.read_csv(path, nrows=0, dtype=str)
    except (OSError, ValueError) as exc:
        raise DataQualityError(
            "cannot read file", details={"path": str(path), "error": str(exc)}
        ) from exc
    require_columns(header, columns, path.name)
    try:
        yield from pd.read_csv(
            path, dtype=str, keep_default_na=False, usecols=list(columns), chunksize=chunk_rows
        )
    except (OSError, ValueError) as exc:
        raise DataQualityError(
            "cannot read file", details={"path": str(path), "error": str(exc)}
        ) from exc


def to_number(series: pd.Series) -> pd.Series:
    """Parse numbers ('1,234', '59.40%', ' 2.5 ') to Float64; anything else becomes NA."""
    text = series.astype("string").str.strip().str.replace(",", "", regex=False)
    text = text.str.removesuffix("%")
    return pd.to_numeric(text, errors="coerce").astype("Float64")
