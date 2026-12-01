"""Multi-level logging: readable console output plus rotating JSON-lines files with context."""

from __future__ import annotations

import json
import logging
import logging.handlers
import threading
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from risk_radar.core.config import LogSettings
from risk_radar.core.context import context_snapshot

APP_LOGGER = "risk_radar"
FIELDS_ATTR = "fields"
NOISY_LOGGERS = ("httpx", "httpcore", "urllib3", "neo4j", "fastembed", "sqlalchemy.engine")

_configure_lock = threading.Lock()
_configured = False


def kv(**fields: Any) -> dict[str, dict[str, Any]]:
    """Build the `extra=` argument that attaches structured fields to one log record."""
    return {FIELDS_ATTR: fields}


class ContextFilter(logging.Filter):
    """Inject request_id, run_id and actor from contextvars into every record."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Attach the current context values to the record; never drops records."""
        for key, value in context_snapshot().items():
            setattr(record, key, value if value is not None else "-")
        return True


class ConsoleFormatter(logging.Formatter):
    """Human-readable single-line format with structured fields appended as k=v."""

    def __init__(self) -> None:
        """Create the formatter with the project console layout."""
        super().__init__(
            fmt="%(asctime)s %(levelname)-8s [%(request_id)s|%(run_id)s] %(name)s: %(message)s",
            datefmt="%H:%M:%S",
        )

    def format(self, record: logging.LogRecord) -> str:
        """Format the record and append its structured fields."""
        text = super().format(record)
        fields = getattr(record, FIELDS_ATTR, None)
        if fields:
            text += " | " + " ".join(f"{k}={_short(v)}" for k, v in fields.items())
        return text


class JsonFormatter(logging.Formatter):
    """One JSON object per line, for machine-readable post-mortems."""

    def format(self, record: logging.LogRecord) -> str:
        """Serialise the record, context and structured fields as JSON."""
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
            "run_id": getattr(record, "run_id", "-"),
            "actor": getattr(record, "actor", "-"),
            "thread": record.threadName,
            "module": f"{record.module}:{record.lineno}",
        }
        fields = getattr(record, FIELDS_ATTR, None)
        if fields:
            payload["fields"] = fields
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str, ensure_ascii=False)


def _short(value: Any, limit: int = 120) -> str:
    """Render a field value for the console, truncating long values."""
    text = str(value)
    return text if len(text) <= limit else text[: limit - 3] + "..."


def configure_logging(
    settings: LogSettings, logs_dir: Path, *, force: bool = False, process_label: str = "app"
) -> None:
    """Install console and rotating file handlers on the app logger (idempotent).

    Files are named `<process_label>.jsonl` and `<process_label>-error.jsonl` so that
    concurrently running processes (API, CLI) never rotate the same file, which fails on Windows.
    """
    if not process_label or not process_label.replace("-", "").replace("_", "").isalnum():
        raise ValueError(f"invalid process_label: {process_label!r}")
    global _configured
    with _configure_lock:
        if _configured and not force:
            return
        app_logger = logging.getLogger(APP_LOGGER)
        for handler in list(app_logger.handlers):
            app_logger.removeHandler(handler)
            handler.close()
        app_logger.setLevel(logging.DEBUG)
        app_logger.propagate = False
        context_filter = ContextFilter()

        console = logging.StreamHandler()
        console.setLevel(settings.level)
        console.setFormatter(ConsoleFormatter())
        console.addFilter(context_filter)
        app_logger.addHandler(console)

        if settings.to_files:
            logs_dir.mkdir(parents=True, exist_ok=True)
            files = (
                (f"{process_label}.jsonl", settings.file_level),
                (f"{process_label}-error.jsonl", "WARNING"),
            )
            for filename, level in files:
                handler = logging.handlers.RotatingFileHandler(
                    logs_dir / filename,
                    maxBytes=settings.max_bytes,
                    backupCount=settings.backup_count,
                    encoding="utf-8",
                )
                handler.setLevel(level)
                handler.setFormatter(JsonFormatter())
                handler.addFilter(context_filter)
                app_logger.addHandler(handler)

        for name in NOISY_LOGGERS:
            logging.getLogger(name).setLevel(logging.WARNING)
        _configured = True


def get_logger(name: str) -> logging.Logger:
    """Return a logger under the application namespace."""
    if name == APP_LOGGER or name.startswith(APP_LOGGER + "."):
        return logging.getLogger(name)
    return logging.getLogger(f"{APP_LOGGER}.{name}")


@contextmanager
def log_duration(
    logger: logging.Logger,
    operation: str,
    *,
    level: int = logging.INFO,
    **fields: Any,
) -> Iterator[dict[str, Any]]:
    """Log start (DEBUG), success with duration (`level`) or failure (ERROR) of an operation.

    The yielded dict can be filled by the caller with result fields (row counts, hits).
    """
    result: dict[str, Any] = {}
    start = time.perf_counter()
    logger.debug("%s started", operation, extra=kv(**fields))
    try:
        yield result
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
        logger.error(
            "%s failed after %.1f ms: %s",
            operation,
            elapsed_ms,
            exc,
            exc_info=True,
            extra=kv(**fields, **result, duration_ms=elapsed_ms, error_type=type(exc).__name__),
        )
        raise
    elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
    logger.log(
        level,
        "%s finished in %.1f ms",
        operation,
        elapsed_ms,
        extra=kv(**fields, **result, duration_ms=elapsed_ms),
    )


def redact(mapping: Mapping[str, Any], secret_keys: frozenset[str] | None = None) -> dict[str, Any]:
    """Return a copy of a mapping with secret-looking values replaced by '***'."""
    keys = secret_keys or frozenset({"password", "api_key", "authorization", "token", "secret"})
    return {k: ("***" if k.lower() in keys else v) for k, v in mapping.items()}
