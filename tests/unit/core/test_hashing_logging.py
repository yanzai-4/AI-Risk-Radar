"""Tests for canonical hashing and structured logging."""

from __future__ import annotations

import json
import logging
from datetime import date
from pathlib import Path

import pytest

from risk_radar.core.config import LogSettings
from risk_radar.core.context import bind_context
from risk_radar.core.hashing import fingerprint, stable_json
from risk_radar.core.logging import configure_logging, get_logger, kv, log_duration, redact
from risk_radar.domain.enums import EntityRole


def test_stable_json_is_key_order_independent() -> None:
    """Equal mappings hash equally regardless of insertion order."""
    assert fingerprint({"a": 1, "b": [1, 2]}) == fingerprint({"b": [1, 2], "a": 1})


def test_stable_json_handles_dates_enums_sets() -> None:
    """Non-native values serialise deterministically."""
    text = stable_json({"d": date(2026, 1, 2), "r": EntityRole.DEPLOYER, "s": {3, 1}})
    assert text == '{"d":"2026-01-02","r":"deployer","s":[1,3]}'


def test_stable_json_rejects_nan() -> None:
    """NaN must be converted to None before hashing."""
    with pytest.raises(ValueError, match="Out of range float"):
        stable_json({"x": float("nan")})


def test_stable_json_rejects_unknown_types() -> None:
    """Arbitrary objects are not silently stringified."""
    with pytest.raises(TypeError):
        stable_json({"x": object()})


@pytest.fixture
def logs_dir(tmp_path: Path) -> Path:
    """Configure file logging into a temp dir and restore afterwards."""
    directory = tmp_path / "logs"
    configure_logging(LogSettings(_env_file=None, level="WARNING"), directory, force=True)
    yield directory
    for handler in list(logging.getLogger("risk_radar").handlers):
        handler.close()
    configure_logging(LogSettings(_env_file=None, to_files=False), directory, force=True)


def _read_json_lines(path: Path) -> list[dict]:
    """Flush handlers and parse a JSON-lines log file."""
    for handler in logging.getLogger("risk_radar").handlers:
        handler.flush()
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_json_log_contains_context_and_fields(logs_dir: Path) -> None:
    """File records carry request/run ids and structured fields."""
    logger = get_logger("test.ctx")
    with bind_context(request_id="req-9", run_id="run-3"):
        logger.info("hello", extra=kv(rows=5))
    record = _read_json_lines(logs_dir / "app.jsonl")[-1]
    assert record["message"] == "hello"
    assert record["request_id"] == "req-9"
    assert record["run_id"] == "run-3"
    assert record["fields"] == {"rows": 5}


def test_log_duration_logs_error_and_reraises(logs_dir: Path) -> None:
    """Failures are logged at ERROR with the exception and re-raised."""
    logger = get_logger("test.duration")
    with pytest.raises(RuntimeError), log_duration(logger, "explode", step="x"):
        raise RuntimeError("boom")
    errors = _read_json_lines(logs_dir / "app-error.jsonl")
    assert errors[-1]["level"] == "ERROR"
    assert "boom" in errors[-1]["exception"]
    assert errors[-1]["fields"]["error_type"] == "RuntimeError"


def test_get_logger_namespaces_names() -> None:
    """Loggers live under the application namespace."""
    assert get_logger("x.y").name == "risk_radar.x.y"
    assert get_logger("risk_radar.z").name == "risk_radar.z"


def test_redact_hides_secrets() -> None:
    """Secret-looking keys are masked."""
    assert redact({"password": "p", "host": "h"}) == {"password": "***", "host": "h"}
