"""Reads original organization names from the AIID `entities.bson` Mongo dump."""

from __future__ import annotations

import struct
from pathlib import Path

from risk_radar.core.errors import DataQualityError
from risk_radar.core.logging import get_logger, kv
from risk_radar.ingestion.aliases import normalize_slug

_logger = get_logger(__name__)

ENTITIES_MEMBER = "entities.bson"
_INT32 = struct.Struct("<i")
# Fixed payload sizes of BSON element types (double, ObjectId, bool, date, null, int32,
# timestamp, int64, decimal128, min key, max key).
_FIXED_SIZES = {
    0x01: 8,
    0x07: 12,
    0x08: 1,
    0x09: 8,
    0x0A: 0,
    0x10: 4,
    0x11: 8,
    0x12: 8,
    0x13: 16,
    0xFF: 0,
    0x7F: 0,
}
_LENGTH_PREFIXED = {0x03, 0x04}  # embedded document, array: int32 total length
_STRING_LIKE = {0x02, 0x0D, 0x0E}  # string, JavaScript code, symbol: int32 length + bytes


def _top_level_strings(doc: bytes) -> dict[str, str]:
    """Return the top-level string fields of one BSON document (other types are skipped)."""
    out: dict[str, str] = {}
    pos = 4
    end = len(doc) - 1
    while pos < end:
        kind = doc[pos]
        name_end = doc.index(b"\x00", pos + 1)
        name = doc[pos + 1 : name_end].decode("utf-8", "replace")
        pos = name_end + 1
        if kind in _STRING_LIKE:
            (size,) = _INT32.unpack_from(doc, pos)
            if kind == 0x02:
                out[name] = doc[pos + 4 : pos + 4 + size - 1].decode("utf-8", "replace")
            pos += 4 + size
        elif kind in _LENGTH_PREFIXED:
            (size,) = _INT32.unpack_from(doc, pos)
            pos += size
        elif kind == 0x05:
            (size,) = _INT32.unpack_from(doc, pos)
            pos += 5 + size
        elif kind == 0x0B:
            pos = doc.index(b"\x00", doc.index(b"\x00", pos) + 1) + 1
        elif kind in _FIXED_SIZES:
            pos += _FIXED_SIZES[kind]
        else:
            raise ValueError(f"unsupported BSON element type 0x{kind:02x}")
    return out


def read_entity_names(path: Path) -> dict[str, str]:
    """Return `{normalized entity slug: original display name}` from a Mongo `entities.bson`."""
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise DataQualityError("entities dump unreadable", details={"path": str(path)}) from exc
    names: dict[str, str] = {}
    pos = 0
    try:
        while pos < len(data):
            (size,) = _INT32.unpack_from(data, pos)
            if size < 5 or pos + size > len(data):
                raise ValueError(f"bad document length {size} at offset {pos}")
            fields = _top_level_strings(data[pos : pos + size])
            pos += size
            slug = normalize_slug(fields.get("entity_id", ""))
            name = fields.get("name", "").strip()
            if slug and name:
                names.setdefault(slug, name)
    except (ValueError, struct.error) as exc:
        raise DataQualityError(
            "entities dump is not valid BSON", details={"path": str(path), "offset": pos}
        ) from exc
    _logger.debug("read entity names", extra=kv(file=path.name, names=len(names)))
    return names


__all__ = ["ENTITIES_MEMBER", "read_entity_names"]
