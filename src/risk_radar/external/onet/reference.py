"""O*NET 30.2 work activity reference (GWA / IWA / DWA) and Microsoft occupation-IWA weights."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pandas as pd

from risk_radar.core.config import ExternalSourcesSettings
from risk_radar.core.hashing import fingerprint
from risk_radar.core.logging import get_logger, log_duration
from risk_radar.db.models import OccupationActivity, OnetActivity
from risk_radar.external.base import (
    AcquiredFile,
    ExternalLoad,
    PinnedDownloader,
    TableFrame,
    pinned_files,
)
from risk_radar.external.schema import (
    OCCUPATION_ACTIVITIES,
    ONET_ACTIVITIES,
    onet_point_id,
)
from risk_radar.external.usage.codes import DWA_RE, GWA_RE, IWA_RE, typed_frame
from risk_radar.external.usage.files import (
    read_table,
    read_zip_table,
    require_columns,
    to_number,
)
from risk_radar.ingestion.schema import DataQualityReport, with_content_hash

_logger = get_logger(__name__)

#: Bump to force `load_onet` to re-read unchanged inputs after a cleaning-rule change.
CLEANING_VERSION = "1"
IWA_FILE = "IWA Reference.txt"
DWA_FILE = "DWA Reference.txt"
CONTENT_MODEL_FILE = "Content Model Reference.txt"
#: O*NET text files are tab separated, UTF-8, with a header row.
SEP = "\t"
#: File ids (keys of `pinned_files`) this source reads.
FILE_IDS = ("onet", "ms_wwai_soc_to_iwas", "ms_wwai_soc_iwa_weights")

ACTIVITIES = ONET_ACTIVITIES.name
OCCUPATIONS = OCCUPATION_ACTIVITIES.name


def read_gwas(zip_path: Path) -> pd.DataFrame:
    """Return the 41 Generalized Work Activities (code, title) of the Content Model, by code."""
    raw = read_zip_table(zip_path, CONTENT_MODEL_FILE, sep=SEP)
    require_columns(raw, ("Element ID", "Element Name"), CONTENT_MODEL_FILE)
    code = raw["Element ID"].str.strip()
    rows = raw[code.str.fullmatch(GWA_RE.pattern)]
    out = pd.DataFrame(
        {"code": rows["Element ID"].str.strip(), "title": rows["Element Name"].str.strip()}
    )
    return out.drop_duplicates("code").sort_values("code", ignore_index=True)


def _level(
    raw: pd.DataFrame,
    *,
    code_col: str,
    title_col: str,
    parent_col: str,
    pattern: str,
    parents: set[str],
    level: str,
    quality: DataQualityReport,
) -> pd.DataFrame:
    """Return clean (code, level, title, parent_code) rows of one level; record dropped rows."""
    frame = pd.DataFrame(
        {
            "code": raw[code_col].str.strip(),
            "title": raw[title_col].str.strip(),
            "parent_code": raw[parent_col].str.strip(),
        }
    )
    bad_code = ~frame["code"].str.fullmatch(pattern)
    quality.add(
        ACTIVITIES,
        f"{level.lower()}_invalid_code",
        int(bad_code.sum()),
        "dropped",
        frame.loc[bad_code, "code"].tolist(),
    )
    frame = frame[~bad_code]
    orphan = ~frame["parent_code"].isin(parents)
    quality.add(
        ACTIVITIES,
        f"{level.lower()}_unknown_parent",
        int(orphan.sum()),
        "dropped",
        frame.loc[orphan, "code"].tolist(),
    )
    frame = frame[~orphan]
    blank = frame["title"] == ""
    quality.add(ACTIVITIES, f"{level.lower()}_missing_title", int(blank.sum()), "dropped")
    frame = frame[~blank]
    dup = frame["code"].duplicated()
    quality.add(
        ACTIVITIES,
        f"{level.lower()}_duplicate_code",
        int(dup.sum()),
        "dropped",
        frame.loc[dup, "code"].tolist(),
    )
    frame = frame[~dup].copy()
    frame["level"] = level
    return frame


def read_activities(zip_path: Path, quality: DataQualityReport) -> pd.DataFrame:
    """Return GWA, IWA and DWA rows matching `ONET_ACTIVITIES` (without content_hash)."""
    gwas = read_gwas(zip_path)
    iwa_raw = read_zip_table(zip_path, IWA_FILE, sep=SEP)
    require_columns(iwa_raw, ("Element ID", "IWA ID", "IWA Title"), IWA_FILE)
    dwa_raw = read_zip_table(zip_path, DWA_FILE, sep=SEP)
    require_columns(dwa_raw, ("IWA ID", "DWA ID", "DWA Title"), DWA_FILE)
    quality.raw_rows[ACTIVITIES] = len(gwas) + len(iwa_raw) + len(dwa_raw)
    iwas = _level(
        iwa_raw,
        code_col="IWA ID",
        title_col="IWA Title",
        parent_col="Element ID",
        pattern=IWA_RE.pattern,
        parents=set(gwas["code"]),
        level="IWA",
        quality=quality,
    )
    dwas = _level(
        dwa_raw,
        code_col="DWA ID",
        title_col="DWA Title",
        parent_col="IWA ID",
        pattern=DWA_RE.pattern,
        parents=set(iwas["code"]),
        level="DWA",
        quality=quality,
    )
    records: list[dict[str, Any]] = [
        {"code": r.code, "level": "GWA", "title": r.title, "parent_code": None}
        for r in gwas.itertuples(index=False)
    ]
    for frame in (iwas, dwas):
        records.extend(
            {"code": r.code, "level": r.level, "title": r.title, "parent_code": r.parent_code}
            for r in frame.itertuples(index=False)
        )
    for record in records:
        record["point_id"] = onet_point_id(record["code"])
    quality.clean_rows[ACTIVITIES] = len(records)
    return typed_frame(records, ONET_ACTIVITIES)


def read_occupation_activities(
    soc_to_iwas: Path, weights: Path, iwa_codes: set[str], quality: DataQualityReport
) -> pd.DataFrame:
    """Return (soc_code, iwa_code, weight) with weights normalised to sum to 1 per occupation.

    Pairs come from `soc_to_iwas`; their raw weight is the matching cell of the wide weight table.
    """
    pairs = read_table(soc_to_iwas)
    require_columns(pairs, ("SOC Code", "IWA"), soc_to_iwas.name)
    wide = read_table(weights)
    require_columns(wide, ("SOC Code",), weights.name)
    quality.raw_rows[OCCUPATIONS] = len(pairs)
    long = wide.melt(id_vars="SOC Code", var_name="IWA", value_name="raw_weight")
    long["SOC Code"] = long["SOC Code"].str.strip()
    long["IWA"] = long["IWA"].str.strip()
    long["weight"] = to_number(long["raw_weight"])
    frame = pd.DataFrame(
        {"soc_code": pairs["SOC Code"].str.strip(), "iwa_code": pairs["IWA"].str.strip()}
    ).drop_duplicates()
    frame = frame.merge(
        long.rename(columns={"SOC Code": "soc_code", "IWA": "iwa_code"})[
            ["soc_code", "iwa_code", "weight"]
        ],
        on=["soc_code", "iwa_code"],
        how="left",
    )
    rules = (
        ("invalid_soc", lambda f: ~f["soc_code"].str.fullmatch(r"\d{2}-\d{4}")),
        ("unknown_iwa", lambda f: ~f["iwa_code"].isin(iwa_codes)),
        ("invalid_weight", lambda f: f["weight"].isna() | (f["weight"] < 0)),
        ("zero_weight", lambda f: f["weight"] == 0),
    )
    for rule, condition in rules:
        mask = condition(frame).fillna(True).astype(bool)
        quality.add(
            OCCUPATIONS,
            rule,
            int(mask.sum()),
            "dropped",
            (frame.loc[mask, "soc_code"] + " " + frame.loc[mask, "iwa_code"]).tolist(),
        )
        frame = frame[~mask]
    totals = frame.groupby("soc_code")["weight"].transform("sum")
    frame = frame.assign(weight=(frame["weight"] / totals).astype(float))
    quality.clean_rows[OCCUPATIONS] = len(frame)
    return typed_frame(frame.to_dict("records"), OCCUPATION_ACTIVITIES)


class OnetSource:
    """`load_onet` table source: O*NET activities and occupation-activity weights."""

    cleaning_version = CLEANING_VERSION

    def __init__(self, downloader: PinnedDownloader, settings: ExternalSourcesSettings) -> None:
        """Bind the downloader and the three pinned files."""
        pins = pinned_files(settings)
        self._downloader = downloader
        self._pins = {fid: pins[fid] for fid in FILE_IDS}

    def _acquire(self) -> dict[str, AcquiredFile]:
        """Acquire the three input files."""
        return {fid: self._downloader.acquire(pin) for fid, pin in self._pins.items()}

    def inputs(self) -> Mapping[str, str]:
        """Return file_id -> sha256 of the inputs."""
        return {fid: got.sha256 for fid, got in self._acquire().items()}

    def load(self) -> ExternalLoad:
        """Read and clean both tables."""
        acquired = self._acquire()
        quality = DataQualityReport()
        with log_duration(_logger, "onet reference read") as out:
            activities = read_activities(acquired["onet"].path, quality)
            iwa_codes = set(activities.loc[activities["level"] == "IWA", "code"])
            occupations = read_occupation_activities(
                acquired["ms_wwai_soc_to_iwas"].path,
                acquired["ms_wwai_soc_iwa_weights"].path,
                iwa_codes,
                quality,
            )
            out.update(activities=len(activities), occupation_activities=len(occupations))
        inputs = {fid: got.sha256 for fid, got in acquired.items()}
        return ExternalLoad(
            snapshot_id="onet-" + fingerprint(inputs)[:27],
            tables=(
                TableFrame(
                    OnetActivity, ONET_ACTIVITIES, with_content_hash(activities, ONET_ACTIVITIES)
                ),
                TableFrame(
                    OccupationActivity,
                    OCCUPATION_ACTIVITIES,
                    with_content_hash(occupations, OCCUPATION_ACTIVITIES),
                ),
            ),
            quality=quality,
            inputs=inputs,
        )
