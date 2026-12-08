"""Tests for MitigationWorkbookSource: reuse, verified download, mismatch, 404 and retries."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from risk_radar.core.config import MitigationSettings
from risk_radar.core.errors import DataQualityError, ExternalServiceError, NotFoundError
from risk_radar.core.resilience import RetryPolicy
from risk_radar.external.base import PROVENANCE_SUFFIX
from risk_radar.mitigations.source import WORKBOOK_NAME, MitigationWorkbookSource

GOOD = b"good workbook bytes"
URL = "https://example.test/AI-Risk-Mitigation-Repository.xlsx"


def _settings(content: bytes = GOOD) -> MitigationSettings:
    """Return settings pinning the sha256 of `content`."""
    return MitigationSettings(
        _env_file=None, workbook_url=URL, sha256=hashlib.sha256(content).hexdigest()
    )


def _source(
    raw_dir: Path, handler: Callable[[httpx.Request], httpx.Response], attempts: int = 3
) -> MitigationWorkbookSource:
    """Build a source over a mock transport with an instant retry policy."""
    client = httpx.Client(transport=httpx.MockTransport(handler))
    retry = RetryPolicy(max_attempts=attempts, sleep=lambda _s: None)
    return MitigationWorkbookSource(_settings(), client, retry, raw_dir)


def _no_network(request: httpx.Request) -> httpx.Response:
    """Fail the test if the network is used."""
    raise AssertionError(f"unexpected request {request.url}")


def test_reuses_verified_file(tmp_path: Path) -> None:
    """An existing file with the pinned hash is reused without a request."""
    (tmp_path / WORKBOOK_NAME).write_bytes(GOOD)
    got = _source(tmp_path, _no_network).acquire()
    assert got.reused is True
    assert got.sha256 == hashlib.sha256(GOOD).hexdigest()
    assert got.path == tmp_path / WORKBOOK_NAME


def test_downloads_and_verifies(tmp_path: Path) -> None:
    """A missing file is downloaded, verified and atomically renamed (no .part left)."""
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        """Serve the good workbook."""
        calls.append(str(request.url))
        return httpx.Response(200, content=GOOD)

    raw = tmp_path / "mit"
    got = _source(raw, handler).acquire()
    assert calls == [URL]
    assert got.reused is False
    assert got.path.read_bytes() == GOOD
    assert sorted(p.name for p in raw.iterdir()) == [
        WORKBOOK_NAME,
        WORKBOOK_NAME + PROVENANCE_SUFFIX,
    ]


def test_corrupt_local_file_is_replaced(tmp_path: Path) -> None:
    """A local file with a wrong hash is replaced by a verified download."""
    (tmp_path / WORKBOOK_NAME).write_bytes(b"corrupt")
    got = _source(tmp_path, lambda _r: httpx.Response(200, content=GOOD)).acquire()
    assert got.reused is False
    assert (tmp_path / WORKBOOK_NAME).read_bytes() == GOOD


def test_hash_mismatch_keeps_existing_file(tmp_path: Path) -> None:
    """A download with the wrong hash raises and never replaces the existing file."""
    (tmp_path / WORKBOOK_NAME).write_bytes(b"old")
    source = _source(tmp_path, lambda _r: httpx.Response(200, content=b"tampered"))
    with pytest.raises(DataQualityError) as err:
        source.acquire()
    assert err.value.details["actual"] == hashlib.sha256(b"tampered").hexdigest()
    assert err.value.details["expected"] == hashlib.sha256(GOOD).hexdigest()
    assert (tmp_path / WORKBOOK_NAME).read_bytes() == b"old"
    assert not (tmp_path / (WORKBOOK_NAME + ".part")).exists()


def test_404_raises_not_found_without_retry(tmp_path: Path) -> None:
    """HTTP 404 raises NotFoundError after a single attempt."""
    calls: list[int] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        """Answer 404."""
        calls.append(1)
        return httpx.Response(404)

    with pytest.raises(NotFoundError):
        _source(tmp_path, handler).acquire()
    assert len(calls) == 1
    assert not (tmp_path / WORKBOOK_NAME).exists()


def test_retries_transient_503(tmp_path: Path) -> None:
    """HTTP 503 is retried and the next good response succeeds."""
    responses = [httpx.Response(503), httpx.Response(200, content=GOOD)]
    got = _source(tmp_path, lambda _r: responses.pop(0)).acquire()
    assert got.path.read_bytes() == GOOD
    assert responses == []


def test_transport_errors_exhaust_retries(tmp_path: Path) -> None:
    """Persistent transport errors raise ExternalServiceError after all attempts."""
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        """Fail with a connection error."""
        calls.append(1)
        raise httpx.ConnectError("down", request=request)

    with pytest.raises(ExternalServiceError):
        _source(tmp_path, handler, attempts=2).acquire()
    assert len(calls) == 2


def test_client_error_is_not_retried(tmp_path: Path) -> None:
    """HTTP 403 raises a non-retryable ExternalServiceError after one attempt."""
    calls: list[int] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        """Answer 403."""
        calls.append(1)
        return httpx.Response(403)

    with pytest.raises(ExternalServiceError) as err:
        _source(tmp_path, handler).acquire()
    assert err.value.retryable is False
    assert len(calls) == 1


def test_data_version_comes_from_settings(tmp_path: Path) -> None:
    """The source exposes the pinned data version."""
    assert _source(tmp_path, _no_network).data_version == "2026-10-08"
