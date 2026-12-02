"""Tests for snapshot catalog, resumable downloader, extractor and source facade."""

from __future__ import annotations

import hashlib
import io
import json
import logging
import tarfile
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from risk_radar.core.config import SnapshotSettings
from risk_radar.core.errors import (
    DataQualityError,
    ExternalServiceError,
    InputValidationError,
    NotFoundError,
)
from risk_radar.core.resilience import RetryPolicy
from risk_radar.ingestion.snapshot import (
    REQUIRED_CSVS,
    SnapshotCatalog,
    SnapshotDownloader,
    SnapshotExtractor,
    SnapshotRef,
    SnapshotSource,
    parse_snapshot_links,
)

SID = "20261123100712"
URL = f"https://archive.test/backup-{SID}.tar.bz2"
PAYLOAD = bytes(range(256)) * 40
SHA = hashlib.sha256(PAYLOAD).hexdigest()
HTML = """
<ul>
  <li><a href="https://pub.r2.dev/backup-20261116100652.tar.bz2">16 Nov</a></li>
  <li><a href='https://pub.r2.dev/backup-20261123100712.tar.bz2'>23 Nov</a></li>
  <li><a href="https://pub.r2.dev/backup-20261116100652.tar.bz2">again</a></li>
  <li><a href="/relative/backup-20990101000000.tar.bz2">relative ignored</a></li>
</ul>
"""

Handler = Callable[[httpx.Request], httpx.Response]


def _retry() -> RetryPolicy:
    """Return a fast retry policy that never sleeps."""
    return RetryPolicy(max_attempts=3, sleep=lambda _: None)


class Server:
    """Records requests and delegates to a handler function."""

    def __init__(self, handler: Handler) -> None:
        """Wrap a handler."""
        self.handler = handler
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        """Record and answer one request."""
        self.requests.append(request)
        return self.handler(request)


def _downloader(server: Server, chunk_bytes: int = 1000) -> SnapshotDownloader:
    """Build a downloader over a mock transport."""
    client = httpx.Client(transport=httpx.MockTransport(server))
    return SnapshotDownloader(client, _retry(), timeout_seconds=5, chunk_bytes=chunk_bytes)


def _ranged(request: httpx.Request) -> httpx.Response:
    """Serve PAYLOAD honouring a `Range: bytes=N-` header."""
    header = request.headers.get("Range")
    if header:
        start = int(header.removeprefix("bytes=").rstrip("-"))
        return httpx.Response(206, content=PAYLOAD[start:])
    return httpx.Response(200, content=PAYLOAD)


REF = SnapshotRef(SID, URL)


def test_fresh_download(tmp_path: Path) -> None:
    """A fresh download writes the archive and its sha256 sidecar."""
    server = Server(_ranged)
    result = _downloader(server).download(REF, tmp_path)
    assert result.path == tmp_path / f"backup-{SID}.tar.bz2"
    assert result.path.read_bytes() == PAYLOAD
    assert (result.sha256, result.size_bytes, result.reused) == (SHA, len(PAYLOAD), False)
    assert (tmp_path / f"backup-{SID}.tar.bz2.sha256").read_text() == SHA
    assert not (tmp_path / f"backup-{SID}.tar.bz2.part").exists()
    assert "Range" not in server.requests[0].headers


def test_resume_with_206(tmp_path: Path) -> None:
    """An existing .part file is resumed via Range and the full hash is correct."""
    (tmp_path / f"backup-{SID}.tar.bz2.part").write_bytes(PAYLOAD[:3000])
    server = Server(_ranged)
    result = _downloader(server).download(REF, tmp_path)
    assert server.requests[0].headers["Range"] == "bytes=3000-"
    assert result.path.read_bytes() == PAYLOAD
    assert result.sha256 == SHA


def test_server_ignoring_range_restarts(tmp_path: Path) -> None:
    """A 200 answer to a Range request overwrites the partial file."""
    (tmp_path / f"backup-{SID}.tar.bz2.part").write_bytes(b"garbage")
    server = Server(lambda _: httpx.Response(200, content=PAYLOAD))
    result = _downloader(server).download(REF, tmp_path)
    assert server.requests[0].headers["Range"] == "bytes=7-"
    assert result.path.read_bytes() == PAYLOAD
    assert result.sha256 == SHA


def test_retry_on_503_then_success(tmp_path: Path) -> None:
    """A 503 is retried and the second attempt succeeds."""
    answers = iter([httpx.Response(503), httpx.Response(200, content=PAYLOAD)])
    server = Server(lambda _: next(answers))
    result = _downloader(server).download(REF, tmp_path)
    assert len(server.requests) == 2
    assert result.sha256 == SHA


def test_transport_errors_exhaust_retries(tmp_path: Path) -> None:
    """Persistent transport errors surface as retryable ExternalServiceError after 3 tries."""

    def fail(request: httpx.Request) -> httpx.Response:
        """Raise a connection error."""
        raise httpx.ConnectError("down", request=request)

    server = Server(fail)
    with pytest.raises(ExternalServiceError) as info:
        _downloader(server).download(REF, tmp_path)
    assert info.value.retryable
    assert len(server.requests) == 3


def test_404_not_retried(tmp_path: Path) -> None:
    """A 404 raises NotFoundError after a single request."""
    server = Server(lambda _: httpx.Response(404))
    with pytest.raises(NotFoundError):
        _downloader(server).download(REF, tmp_path)
    assert len(server.requests) == 1


def test_403_not_retried(tmp_path: Path) -> None:
    """Other 4xx statuses raise non-retryable ExternalServiceError once."""
    server = Server(lambda _: httpx.Response(403))
    with pytest.raises(ExternalServiceError) as info:
        _downloader(server).download(REF, tmp_path)
    assert not info.value.retryable
    assert len(server.requests) == 1


def _no_network(request: httpx.Request) -> httpx.Response:
    """Fail the test if any request is made."""
    raise AssertionError(f"unexpected request {request.url}")


def test_sidecar_reuse(tmp_path: Path) -> None:
    """A final archive with a matching sidecar is reused without network access."""
    (tmp_path / f"backup-{SID}.tar.bz2").write_bytes(PAYLOAD)
    (tmp_path / f"backup-{SID}.tar.bz2.sha256").write_text(SHA)
    result = _downloader(Server(_no_network)).download(REF, tmp_path)
    assert result.reused
    assert result.sha256 == SHA


def test_sidecar_mismatch_redownloads(tmp_path: Path) -> None:
    """A corrupt archive (hash differs from sidecar) is downloaded again."""
    (tmp_path / f"backup-{SID}.tar.bz2").write_bytes(b"corrupt")
    (tmp_path / f"backup-{SID}.tar.bz2.sha256").write_text(SHA)
    server = Server(_ranged)
    result = _downloader(server).download(REF, tmp_path)
    assert not result.reused
    assert result.path.read_bytes() == PAYLOAD
    assert len(server.requests) == 1


def test_adopt_existing_archive(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """An archive without sidecar is hashed, adopted and gets a sidecar written."""
    (tmp_path / f"backup-{SID}.tar.bz2").write_bytes(PAYLOAD)
    with caplog.at_level(logging.WARNING, logger="risk_radar"):
        result = _downloader(Server(_no_network)).download(REF, tmp_path)
    assert result.reused
    assert (tmp_path / f"backup-{SID}.tar.bz2.sha256").read_text() == SHA
    assert "adopted existing archive" in caplog.text


def _settings() -> SnapshotSettings:
    """Return snapshot settings with test URLs."""
    return SnapshotSettings(
        page_url="https://site.test/snapshots/", archive_base_url="https://archive.test/"
    )


def test_parse_snapshot_links() -> None:
    """Absolute archive links are de-duplicated and sorted newest first."""
    refs = parse_snapshot_links(HTML)
    assert [r.snapshot_id for r in refs] == ["20261123100712", "20261116100652"]
    assert refs[0].archive_url == "https://pub.r2.dev/backup-20261123100712.tar.bz2"
    assert parse_snapshot_links("<p>nothing</p>") == []


def test_catalog_ref_and_latest() -> None:
    """ref() builds URLs offline; latest() fetches the page and picks the newest."""
    server = Server(lambda _: httpx.Response(200, text=HTML))
    catalog = SnapshotCatalog(
        _settings(), httpx.Client(transport=httpx.MockTransport(server)), _retry()
    )
    assert catalog.ref(SID).archive_url == URL
    assert server.requests == []
    with pytest.raises(InputValidationError):
        catalog.ref("2026-11-23")
    assert catalog.latest().snapshot_id == "20261123100712"
    assert str(server.requests[0].url) == "https://site.test/snapshots/"


def test_catalog_latest_without_links() -> None:
    """A page without archive links raises NotFoundError."""
    server = Server(lambda _: httpx.Response(200, text="<html></html>"))
    catalog = SnapshotCatalog(
        _settings(), httpx.Client(transport=httpx.MockTransport(server)), _retry()
    )
    with pytest.raises(NotFoundError):
        catalog.latest()


def _make_tar(path: Path, members: dict[str, bytes]) -> Path:
    """Write a bz2 tar containing the given member names and contents."""
    with tarfile.open(path, "w:bz2") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return path


def _all_members(prefix: str = "mongodump_full_snapshot/") -> dict[str, bytes]:
    """Return contents for every required CSV under a prefix."""
    return {f"{prefix}{name}": f"data of {name}".encode() for name in REQUIRED_CSVS}


def test_extract_flattens_member_paths(tmp_path: Path) -> None:
    """Traversal paths are flattened to basenames inside out_dir; extras are ignored."""
    members = _all_members()
    members["../../evil/incidents.csv"] = members.pop("mongodump_full_snapshot/incidents.csv")
    members["/abs/reports.csv"] = members.pop("mongodump_full_snapshot/reports.csv")
    members["mongodump_full_snapshot/submissions.csv"] = b"ignored"
    archive = _make_tar(tmp_path / "a.tar.bz2", members)
    out = tmp_path / "out"
    paths = SnapshotExtractor().extract(archive, out)
    assert set(paths) == set(REQUIRED_CSVS)
    assert all(p.parent == out for p in paths.values())
    assert paths["incidents.csv"].read_bytes() == b"data of incidents.csv"
    assert sorted(p.name for p in out.iterdir()) == sorted(REQUIRED_CSVS)
    assert not (tmp_path / "evil").exists()


def test_extract_missing_member(tmp_path: Path) -> None:
    """Missing required members raise DataQualityError listing them."""
    members = _all_members()
    del members["mongodump_full_snapshot/duplicates.csv"]
    archive = _make_tar(tmp_path / "a.tar.bz2", members)
    with pytest.raises(DataQualityError) as info:
        SnapshotExtractor().extract(archive, tmp_path / "out")
    assert info.value.details["missing"] == ["duplicates.csv"]


def test_extract_twice_is_noop(tmp_path: Path) -> None:
    """A second extraction leaves already-extracted files untouched."""
    archive = _make_tar(tmp_path / "a.tar.bz2", _all_members())
    out = tmp_path / "out"
    first = SnapshotExtractor().extract(archive, out)
    stamps = {n: p.stat().st_mtime_ns for n, p in first.items()}
    second = SnapshotExtractor().extract(archive, out)
    assert {n: p.stat().st_mtime_ns for n, p in second.items()} == stamps


def test_extract_corrupt_archive(tmp_path: Path) -> None:
    """A non-tar file raises DataQualityError."""
    bad = tmp_path / "bad.tar.bz2"
    bad.write_bytes(b"not an archive")
    with pytest.raises(DataQualityError):
        SnapshotExtractor().extract(bad, tmp_path / "out")


def test_source_acquire(tmp_path: Path) -> None:
    """acquire() downloads the archive and extracts into raw_dir/<snapshot_id>/."""
    archive_bytes = _make_tar(tmp_path / "src.tar.bz2", _all_members()).read_bytes()
    server = Server(lambda _: httpx.Response(200, content=archive_bytes))
    client = httpx.Client(transport=httpx.MockTransport(server))
    source = SnapshotSource(
        SnapshotCatalog(_settings(), client, _retry()),
        SnapshotDownloader(client, _retry(), timeout_seconds=5),
        SnapshotExtractor(),
        tmp_path / "raw",
    )
    acquired = source.acquire(SID)
    assert acquired.archive_path == tmp_path / "raw" / f"backup-{SID}.tar.bz2"
    assert acquired.sha256 == hashlib.sha256(archive_bytes).hexdigest()
    assert acquired.csv_paths["reports.csv"].parent == tmp_path / "raw" / SID
    assert str(server.requests[0].url) == URL
    assert acquired.archive_url == URL
    assert (tmp_path / "raw" / SID / ".extract-manifest.json").exists()


def _forbid_tar_open(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make any tarfile.open call fail the test."""

    def boom(*args: object, **kwargs: object) -> None:
        """Fail on archive access."""
        raise AssertionError("archive was opened")

    monkeypatch.setattr(tarfile, "open", boom)


def _extract_with_manifest(tmp_path: Path) -> tuple[Path, Path]:
    """Extract a test archive with a sha so the manifest is written; return (archive, out)."""
    archive = _make_tar(tmp_path / "a.tar.bz2", _all_members())
    out = tmp_path / "out"
    SnapshotExtractor().extract(archive, out, archive_sha256="abc")
    return archive, out


def test_manifest_hit_skips_archive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A matching manifest returns the paths without opening the archive."""
    archive, out = _extract_with_manifest(tmp_path)
    manifest = json.loads((out / ".extract-manifest.json").read_text())
    assert manifest["archive_sha256"] == "abc"
    assert manifest["members"]["duplicates.csv"] == len(b"data of duplicates.csv")
    _forbid_tar_open(monkeypatch)
    paths = SnapshotExtractor().extract(archive, out, archive_sha256="abc")
    assert paths == {name: out / name for name in REQUIRED_CSVS}


def _counting_open(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Count tarfile.open calls while delegating to the real function."""
    calls: list[int] = []
    real = tarfile.open

    def counting(*args: object, **kwargs: object) -> tarfile.TarFile:
        """Record and delegate one open."""
        calls.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(tarfile, "open", counting)
    return calls


def test_manifest_sha_mismatch_reextracts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A different archive hash re-extracts and rewrites the manifest."""
    archive, out = _extract_with_manifest(tmp_path)
    calls = _counting_open(monkeypatch)
    SnapshotExtractor().extract(archive, out, archive_sha256="def")
    assert len(calls) == 1
    assert json.loads((out / ".extract-manifest.json").read_text())["archive_sha256"] == "def"


@pytest.mark.parametrize("damage", ["delete", "resize"])
def test_manifest_stale_file_reextracts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    """A deleted or resized extracted file forces a real extraction that restores it."""
    archive, out = _extract_with_manifest(tmp_path)
    target = out / "reports.csv"
    if damage == "delete":
        target.unlink()
    else:
        target.write_bytes(b"x")
    calls = _counting_open(monkeypatch)
    SnapshotExtractor().extract(archive, out, archive_sha256="abc")
    assert len(calls) == 1
    assert target.read_bytes() == b"data of reports.csv"


def test_corrupt_manifest_reextracts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An unparseable manifest triggers extraction and is rewritten."""
    archive, out = _extract_with_manifest(tmp_path)
    (out / ".extract-manifest.json").write_text("{not json")
    calls = _counting_open(monkeypatch)
    SnapshotExtractor().extract(archive, out, archive_sha256="abc")
    assert len(calls) == 1
    assert json.loads((out / ".extract-manifest.json").read_text())["archive_sha256"] == "abc"


def test_no_sha_ignores_manifest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Without archive_sha256 the archive is always scanned and no manifest is written."""
    archive = _make_tar(tmp_path / "a.tar.bz2", _all_members())
    out = tmp_path / "out"
    calls = _counting_open(monkeypatch)
    SnapshotExtractor().extract(archive, out)
    SnapshotExtractor().extract(archive, out)
    assert len(calls) == 2
    assert not (out / ".extract-manifest.json").exists()


def test_extract_optional_members_present_absent_and_cached(tmp_path: Path) -> None:
    """Optional members are extracted when present, tolerated when absent, and manifest-cached."""
    members = _all_members()
    members["mongodump_full_snapshot/aiidprod/entities.bson"] = b"bson"
    with_entities = _make_tar(tmp_path / "a.tar.bz2", members)
    out = tmp_path / "out"
    paths = SnapshotExtractor().extract(
        with_entities, out, optional=("entities.bson",), archive_sha256="s1"
    )
    assert paths["entities.bson"].read_bytes() == b"bson"
    again = SnapshotExtractor().extract(
        tmp_path / "missing.tar.bz2", out, optional=("entities.bson",), archive_sha256="s1"
    )
    assert set(again) == set(REQUIRED_CSVS) | {"entities.bson"}
    without = _make_tar(tmp_path / "b.tar.bz2", _all_members())
    out2 = tmp_path / "out2"
    paths2 = SnapshotExtractor().extract(
        without, out2, optional=("entities.bson",), archive_sha256="s2"
    )
    assert set(paths2) == set(REQUIRED_CSVS)
    cached = SnapshotExtractor().extract(
        tmp_path / "missing.tar.bz2", out2, optional=("entities.bson",), archive_sha256="s2"
    )
    assert set(cached) == set(REQUIRED_CSVS)
