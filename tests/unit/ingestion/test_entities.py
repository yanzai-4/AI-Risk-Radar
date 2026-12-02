"""Reading original organization names from the AIID entities BSON dump."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from risk_radar.core.errors import DataQualityError
from risk_radar.ingestion.cleaning import display_name
from risk_radar.ingestion.entities import read_entity_names


def _cstring(text: str) -> bytes:
    """Encode a BSON cstring."""
    return text.encode() + b"\x00"


def _string(name: str, value: str) -> bytes:
    """Encode a BSON string element."""
    data = value.encode() + b"\x00"
    return b"\x02" + _cstring(name) + struct.pack("<i", len(data)) + data


def _document(*elements: bytes) -> bytes:
    """Wrap elements into a BSON document."""
    body = b"".join(elements) + b"\x00"
    return struct.pack("<i", len(body) + 4) + body


def _object_id() -> bytes:
    """Encode an `_id` ObjectId element."""
    return b"\x07" + _cstring("_id") + bytes(12)


def _date(name: str) -> bytes:
    """Encode a UTC datetime element."""
    return b"\x09" + _cstring(name) + struct.pack("<q", 0)


def _sub_document(name: str) -> bytes:
    """Encode an embedded document element with one string field."""
    return b"\x03" + _cstring(name) + _document(_string("name", "nested"))


def test_reads_names_and_skips_other_types(tmp_path: Path) -> None:
    """Top-level entity_id/name pairs are read; ids normalised, nested names ignored."""
    dump = (
        _document(
            _object_id(),
            _string("entity_id", "openai"),
            _sub_document("meta"),
            _string("name", "OpenAI"),
        )
        + _document(
            _string("entity_id", " Heriot-Watt-University "),
            _date("created_at"),
            _string("name", "Heriot-Watt University"),
        )
        + _document(_string("entity_id", "no-name"))
    )
    path = tmp_path / "entities.bson"
    path.write_bytes(dump)
    names = read_entity_names(path)
    assert names == {"openai": "OpenAI", "heriot-watt-university": "Heriot-Watt University"}


def test_corrupt_dump_raises(tmp_path: Path) -> None:
    """A truncated document is a DataQualityError, not silent data loss."""
    path = tmp_path / "entities.bson"
    path.write_bytes(_document(_string("entity_id", "openai"))[:-3])
    with pytest.raises(DataQualityError):
        read_entity_names(path)


def test_display_name_prefers_original_name() -> None:
    """Known slugs use the AIID name; unknown slugs fall back to title case."""
    names = {"openai": "OpenAI"}
    assert display_name("openai", names) == "OpenAI"
    assert display_name("deepmind-lab", names) == "Deepmind Lab"
