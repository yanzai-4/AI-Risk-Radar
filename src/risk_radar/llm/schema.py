"""Strict JSON-schema builder for Structured Outputs (isolates the private OpenAI helper)."""

from __future__ import annotations

import re

from openai.lib._pydantic import to_strict_json_schema
from pydantic import BaseModel

from risk_radar.llm.base import JsonSchemaFormat

_INVALID_NAME_CHARS = re.compile(r"[^A-Za-z0-9_-]")
_MAX_NAME_LENGTH = 64


def sanitize_schema_name(name: str) -> str:
    """Return a name matching `^[A-Za-z0-9_-]{1,64}$` derived from `name`."""
    cleaned = _INVALID_NAME_CHARS.sub("_", name.strip())[:_MAX_NAME_LENGTH]
    return cleaned or "schema"


def strict_schema_for(model: type[BaseModel], *, name: str | None = None) -> JsonSchemaFormat:
    """Build the strict `text.format` schema of a pydantic model."""
    schema = to_strict_json_schema(model)
    return JsonSchemaFormat(
        name=sanitize_schema_name(name or model.__name__), schema=schema, strict=True
    )
