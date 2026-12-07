"""Shared reader helpers: zip members, string parsing, numbers, codes, periods, typed frames."""

from __future__ import annotations

import zipfile
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from risk_radar.core.errors import DataQualityError
from risk_radar.external.schema import USAGE_ACTIVITY_METRICS
from risk_radar.external.usage.codes import (
    concat_typed,
    gwa_of,
    month_end,
    quarter_end,
    soc_major,
    typed_frame,
)
from risk_radar.external.usage.files import (
    iter_chunks,
    read_table,
    read_zip_table,
    require_columns,
    to_number,
)


def test_zip_member_skips_macos_metadata(tmp_path: Path) -> None:
    """The real member is found by base name; __MACOSX copies are ignored."""
    archive = tmp_path / "a.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("dir/t.csv", "a,b\n1,\n")
        z.writestr("__MACOSX/dir/._t.csv", "junk")
    frame = read_zip_table(archive, "t.csv")
    assert frame.to_dict("records") == [{"a": "1", "b": ""}]
    with pytest.raises(DataQualityError):
        read_zip_table(archive, "missing.csv")


def test_bad_inputs_raise_data_quality_error(tmp_path: Path) -> None:
    """Corrupt archives, wrong encodings and missing columns become DataQualityError."""
    (tmp_path / "x.zip").write_bytes(b"not a zip")
    with pytest.raises(DataQualityError):
        read_zip_table(tmp_path / "x.zip", "t.csv")
    (tmp_path / "m.csv").write_bytes("Economy\nT\x9frkiye\n".encode("latin-1"))
    with pytest.raises(DataQualityError):
        read_table(tmp_path / "m.csv")
    assert read_table(tmp_path / "m.csv", encoding="mac_roman")["Economy"][0] == "Türkiye"
    with pytest.raises(DataQualityError):
        require_columns(pd.DataFrame({"a": []}), ("a", "b"), "demo")


def test_iter_chunks_checks_columns(tmp_path: Path) -> None:
    """Chunks hold only the requested columns; a missing column raises before reading."""
    path = tmp_path / "big.csv"
    path.write_text("a,b,c\n1,2,3\n4,5,6\n7,8,9\n", encoding="utf-8")
    chunks = list(iter_chunks(path, ("a", "c"), chunk_rows=2))
    assert [len(c) for c in chunks] == [2, 1]
    assert list(chunks[0].columns) == ["a", "c"]
    with pytest.raises(DataQualityError):
        list(iter_chunks(path, ("a", "z")))


def test_to_number() -> None:
    """Thousands separators, percent signs and blanks are handled."""
    got = to_number(pd.Series(["1,234", "59.40%", " 2.5 ", "", "n/a"]))
    assert got.tolist()[:3] == [1234.0, 59.4, 2.5]
    assert got.isna().tolist() == [False, False, False, True, True]


def test_codes_and_periods() -> None:
    """GWA of an IWA, SOC major groups and inclusive period ends."""
    assert gwa_of("4.A.1.a.1.I04") == "4.A.1.a.1"
    assert soc_major("15-1252") == soc_major("15-1252.00") == soc_major("15") == "15-0000"
    assert soc_major("99-1234") is None
    assert soc_major("Jobs that grow") is None
    assert month_end(date(2026, 2, 1)) == date(2026, 2, 28)
    assert month_end(date(2026, 12, 1)) == date(2026, 12, 31)
    assert quarter_end(date(2026, 7, 1)) == date(2026, 9, 30)
    assert quarter_end(date(2025, 10, 1)) == date(2025, 12, 31)


def test_typed_frames_follow_the_spec() -> None:
    """Typed frames carry spec dtypes, also when empty or concatenated."""
    record = {
        "vendor": "openai",
        "dataset": "d",
        "release": "r",
        "period_start": date(2026, 1, 1),
        "period_end": date(2026, 3, 31),
        "iwa_code": "4.A.1.a.1.I04",
        "metric": "m",
        "value": 0.5,
        "unit": "share",
    }
    frame = typed_frame([record], USAGE_ACTIVITY_METRICS)
    empty = typed_frame((), USAGE_ACTIVITY_METRICS)
    assert str(frame["value"].dtype) == "Float64"
    assert str(frame["period_start"].dtype) == "datetime64[s]"
    assert list(empty.columns) == list(frame.columns)
    assert len(empty) == 0
    assert str(empty["value"].dtype) == "Float64"
    both = concat_typed([empty, frame, frame], USAGE_ACTIVITY_METRICS)
    assert len(both) == 2
    assert str(both["vendor"].dtype) == "string"
    assert len(concat_typed([empty], USAGE_ACTIVITY_METRICS)) == 0
