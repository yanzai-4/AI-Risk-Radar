"""Epoch notable-models reader: typing, organization resolution, repairs and invalid input."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from risk_radar.core.errors import DataQualityError
from risk_radar.external.benchmarks.epoch import model_key, read_epoch
from risk_radar.external.schema import AI_MODELS
from risk_radar.ingestion.schema import DataQualityReport, with_content_hash
from risk_radar.knowledge.curated import OrgMap

EPOCH = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "external"
    / "epoch"
    / "notable_ai_models.csv"
)
HEADER = (
    "Model,Organization,Publication date,Domain,Parameters,Training compute (FLOP),"
    "Notability criteria,Frontier model\n"
)


def _by_key(frame: pd.DataFrame) -> dict[str, dict]:
    """Index frame rows by model_key."""
    return {r["model_key"]: r for r in frame.to_dict("records")}


def test_fixture_rows_are_typed_and_resolved(org_map: OrgMap) -> None:
    """Every fixture row is kept with typed values and the first mappable organization."""
    quality = DataQualityReport()
    frame = read_epoch(EPOCH, org_map, quality)
    AI_MODELS.validate(with_content_hash(frame, AI_MODELS))
    assert len(frame) == 6
    rows = _by_key(frame)
    llama = rows["llama 3.1-405b"]
    assert llama["organization_slug"] == "meta"
    assert bool(llama["frontier"]) is True
    assert llama["parameters"] == 4.05e11
    assert llama["training_compute_flop"] == 3.8e25
    assert llama["publication_date"].date() == date(2024, 7, 23)
    assert rows["gemini 2.5 deep think"]["organization_slug"] == "google"
    assert rows["gemini 1.0 ultra"]["organization_slug"] == "google-deepmind"
    assert pd.isna(rows["transformer"]["organization_slug"])
    assert pd.isna(rows["ssd"]["organization_raw"])
    assert pd.isna(rows["ssd"]["organization_slug"])
    claude = rows["claude mythos 5.2"]
    assert bool(claude["frontier"]) is False
    assert pd.isna(claude["training_compute_flop"])
    assert claude["notability"] == "SOTA improvement,Significant use,Training cost"
    assert quality.count("ai_models", "multi_organization") == 2
    assert quality.raw_rows["ai_models"] == 6
    assert quality.clean_rows["ai_models"] == 6


def test_model_key_normalises_case_and_spaces() -> None:
    """Keys ignore case and repeated whitespace."""
    assert model_key("  GPT-4   Turbo ") == "gpt-4 turbo"


def test_bad_rows_are_repaired_or_dropped(tmp_path: Path, org_map: OrgMap) -> None:
    """Bad dates/numbers/flags are repaired; blank and duplicate names are dropped."""
    path = tmp_path / "epoch.csv"
    path.write_text(
        HEADER
        + "Alpha,OpenAI,2024-13-45,Language,-5,abc,Highly cited,yes\n"
        + ",OpenAI,2024-01-01,Language,,,Highly cited,\n"
        + "ALPHA,OpenAI,2024-01-01,Language,,,Highly cited,\n"
        + f"Beta,{'X' * 600},2024-01-01,Language,,,Highly cited,False\n",
        encoding="utf-8",
    )
    quality = DataQualityReport()
    frame = read_epoch(path, org_map, quality)
    rows = _by_key(frame)
    assert set(rows) == {"alpha", "beta"}
    alpha = rows["alpha"]
    assert pd.isna(alpha["publication_date"])
    assert pd.isna(alpha["parameters"])
    assert pd.isna(alpha["training_compute_flop"])
    assert bool(alpha["frontier"]) is False
    assert len(rows["beta"]["organization_raw"]) == 512
    for rule, count in {
        "invalid_publication_date": 1,
        "invalid_number": 2,
        "invalid_frontier": 1,
        "missing_model_name": 1,
        "duplicate_model_key": 1,
        "organization_truncated": 1,
    }.items():
        assert quality.count("ai_models", rule) == count, rule


def test_missing_column_raises(tmp_path: Path, org_map: OrgMap) -> None:
    """A file without a required column fails loudly."""
    path = tmp_path / "epoch.csv"
    path.write_text("Model,Organization\nAlpha,OpenAI\n", encoding="utf-8")
    with pytest.raises(DataQualityError):
        read_epoch(path, org_map, DataQualityReport())


def test_missing_file_raises(tmp_path: Path, org_map: OrgMap) -> None:
    """An unreadable file becomes DataQualityError."""
    with pytest.raises(DataQualityError):
        read_epoch(tmp_path / "nope.csv", org_map, DataQualityReport())


def test_long_text_is_truncated_and_long_names_dropped(tmp_path: Path, org_map: OrgMap) -> None:
    """Over-long domain/notability are cut to column size; over-long names are dropped."""
    path = tmp_path / "epoch.csv"
    path.write_text(
        HEADER
        + f"Gamma,OpenAI,2024-01-01,{'D' * 300},,,{'N' * 600},\n"
        + f"{'M' * 300},OpenAI,2024-01-01,Language,,,Highly cited,\n",
        encoding="utf-8",
    )
    quality = DataQualityReport()
    rows = _by_key(read_epoch(path, org_map, quality))
    assert set(rows) == {"gamma"}
    assert len(rows["gamma"]["domain"]) == 255
    assert len(rows["gamma"]["notability"]) == 512
    assert quality.count("ai_models", "text_truncated") == 2
    assert quality.count("ai_models", "model_name_too_long") == 1
