"""PinnedDownloader: pinned and snapshot modes, provenance records, errors and retries."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from risk_radar.core.errors import DataQualityError, ExternalServiceError, NotFoundError
from risk_radar.core.resilience import RetryPolicy
from risk_radar.external.base import PROVENANCE_SUFFIX, PinnedDownloader, PinnedFile

GOOD = b"good bytes"
URL = "https://example.test/data.csv"
NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


def _pinned(sha: str | None = hashlib.sha256(GOOD).hexdigest()) -> PinnedFile:
    """Return a pinned file description (pass sha=None for snapshot mode)."""
    return PinnedFile(
        file_id="demo",
        source_id="demo_source",
        url=URL,
        filename="data.csv",
        version="v1",
        sha256=sha,
    )


def _downloader(
    raw: Path, handler: Callable[[httpx.Request], httpx.Response], attempts: int = 3
) -> PinnedDownloader:
    """Build a downloader over a mock transport with an instant retry policy."""
    client = httpx.Client(transport=httpx.MockTransport(handler))
    retry = RetryPolicy(max_attempts=attempts, sleep=lambda _s: None)
    return PinnedDownloader(client, retry, raw, timeout_seconds=5.0, now=lambda: NOW)


def _no_network(request: httpx.Request) -> httpx.Response:
    """Fail the test if the network is used."""
    raise AssertionError(f"unexpected request {request.url}")


def _serve(body: bytes) -> Callable[[httpx.Request], httpx.Response]:
    """Return a handler that always answers 200 with `body`."""
    return lambda _request: httpx.Response(200, content=body)


def test_pinned_download_verifies_and_records_provenance(tmp_path: Path) -> None:
    """A missing file is downloaded, verified, renamed atomically and recorded."""
    got = _downloader(tmp_path, _serve(GOOD)).acquire(_pinned())
    assert got.path == tmp_path / "data.csv"
    assert got.path.read_bytes() == GOOD
    assert got.reused is False
    assert got.sha256 == hashlib.sha256(GOOD).hexdigest()
    record = json.loads((tmp_path / ("data.csv" + PROVENANCE_SUFFIX)).read_text("utf-8"))
    assert record == {
        "file_id": "demo",
        "source_id": "demo_source",
        "url": URL,
        "version": "v1",
        "sha256": got.sha256,
        "size_bytes": len(GOOD),
        "fetched_at": NOW.isoformat(),
    }
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "data.csv",
        "data.csv" + PROVENANCE_SUFFIX,
    ]


def test_pinned_reuse_needs_no_request_and_backfills_provenance(tmp_path: Path) -> None:
    """A verified local file is reused; a missing provenance record is written."""
    (tmp_path / "data.csv").write_bytes(GOOD)
    got = _downloader(tmp_path, _no_network).acquire(_pinned())
    assert got.reused is True
    assert got.provenance.sha256 == got.sha256
    assert (tmp_path / ("data.csv" + PROVENANCE_SUFFIX)).exists()


def test_pinned_corrupt_local_file_is_replaced(tmp_path: Path) -> None:
    """A local file with the wrong hash is replaced by a verified download."""
    (tmp_path / "data.csv").write_bytes(b"corrupt")
    got = _downloader(tmp_path, _serve(GOOD)).acquire(_pinned())
    assert got.reused is False
    assert got.path.read_bytes() == GOOD


def test_pinned_hash_mismatch_keeps_existing_file(tmp_path: Path) -> None:
    """A download with an unexpected hash raises and never replaces the existing file."""
    (tmp_path / "data.csv").write_bytes(b"old")
    with pytest.raises(DataQualityError):
        _downloader(tmp_path, _serve(b"tampered")).acquire(_pinned())
    assert (tmp_path / "data.csv").read_bytes() == b"old"
    assert not (tmp_path / "data.csv.part").exists()


def test_snapshot_mode_records_once_then_reuses(tmp_path: Path) -> None:
    """Snapshot mode records the first download's hash and reuses the file afterwards."""
    first = _downloader(tmp_path, _serve(b"rolling v1")).acquire(_pinned(sha=None))
    again = _downloader(tmp_path, _no_network).acquire(_pinned(sha=None))
    assert first.reused is False
    assert again.reused is True
    assert again.sha256 == first.sha256 == hashlib.sha256(b"rolling v1").hexdigest()


def test_snapshot_file_changed_after_recording_raises(tmp_path: Path) -> None:
    """Editing a recorded snapshot file is detected."""
    _downloader(tmp_path, _serve(b"rolling v1")).acquire(_pinned(sha=None))
    (tmp_path / "data.csv").write_bytes(b"edited by hand")
    with pytest.raises(DataQualityError):
        _downloader(tmp_path, _no_network).acquire(_pinned(sha=None))


def test_404_raises_not_found_after_one_attempt(tmp_path: Path) -> None:
    """HTTP 404 is not retried."""
    calls: list[int] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        """Count calls and answer 404."""
        calls.append(1)
        return httpx.Response(404)

    with pytest.raises(NotFoundError):
        _downloader(tmp_path, handler).acquire(_pinned())
    assert len(calls) == 1
    assert not (tmp_path / "data.csv").exists()


def test_503_is_retried(tmp_path: Path) -> None:
    """A transient 503 is retried and the next good response wins."""
    responses = [httpx.Response(503), httpx.Response(200, content=GOOD)]
    got = _downloader(tmp_path, lambda _r: responses.pop(0)).acquire(_pinned())
    assert got.path.read_bytes() == GOOD
    assert responses == []


def test_403_is_not_retried(tmp_path: Path) -> None:
    """Other client errors raise a non-retryable error after one attempt."""
    calls: list[int] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        """Count calls and answer 403."""
        calls.append(1)
        return httpx.Response(403)

    with pytest.raises(ExternalServiceError) as info:
        _downloader(tmp_path, handler).acquire(_pinned())
    assert info.value.retryable is False
    assert len(calls) == 1
