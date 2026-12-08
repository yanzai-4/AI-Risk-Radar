"""UsageSource: merges every reader, hashes rows, deduplicates pins, is deterministic."""

from __future__ import annotations

from pathlib import Path

from risk_radar.core.config import ExternalSourcesSettings
from risk_radar.external.base import pinned_files
from risk_radar.external.usage.anthropic import AnthropicUsageReader
from risk_radar.external.usage.google import GoogleUsageReader
from risk_radar.external.usage.microsoft import MicrosoftUsageReader
from risk_radar.external.usage.openai import OpenAIUsageReader
from risk_radar.external.usage.source import UsageSource, default_usage_readers
from risk_radar.knowledge.curated import CuratedLoader


def test_default_readers_cover_the_pinned_usage_files() -> None:
    """The four readers use exactly the 11 usage file ids of the settings."""
    settings = ExternalSourcesSettings(_env_file=None)
    readers = default_usage_readers(settings, CuratedLoader().load())
    assert sorted(r.vendor for r in readers) == ["anthropic", "google", "microsoft", "openai"]
    ids = {p.file_id for r in readers for p in r.pins()}
    assert ids == {
        "aei_v6_claude_ai",
        "aei_v6_1p_api",
        "aei_v5_claude_ai",
        "aei_v4_claude_ai",
        "oai_signals",
        "oai_jobs",
        "google_atlas",
        "ms_wwai_iwa",
        "ms_wwai_soc",
        "ms_wwai_applicability",
        "ms_diffusion",
    }
    assert ids <= set(pinned_files(settings))


def test_load_merges_and_is_deterministic(
    usage_paths: dict[str, Path], make_pin, geo, make_downloader
) -> None:
    """Rows of all readers are merged with content hashes; a second load is identical."""
    readers = (
        AnthropicUsageReader(
            make_pin("aei_v6_claude_ai"),
            make_pin("aei_v6_1p_api"),
            make_pin("aei_v5_claude_ai"),
            make_pin("aei_v4_claude_ai"),
            geo,
        ),
        GoogleUsageReader(make_pin("google_atlas"), geo),
        MicrosoftUsageReader(
            make_pin("ms_wwai_iwa"),
            make_pin("ms_wwai_soc"),
            make_pin("ms_wwai_applicability"),
            make_pin("ms_diffusion"),
            geo,
        ),
        OpenAIUsageReader(make_pin("oai_signals"), make_pin("oai_jobs")),
    )
    downloader = make_downloader(usage_paths)
    source = UsageSource(downloader, readers)
    assert set(source.inputs()) == set(usage_paths)
    first, second = source.load(), source.load()
    activity, occupation = (t.frame for t in first.tables)
    for table in first.tables:
        table.spec.validate(table.frame)
    assert activity.groupby("vendor").size().to_dict() == {
        "anthropic": 9,
        "microsoft": 10,
        "openai": 6,
    }
    assert occupation.groupby("vendor").size().to_dict() == {
        "anthropic": 3,
        "google": 8,
        "microsoft": 8,
    }
    assert first.quality.clean_rows == {
        "usage_activity_metrics": 25,
        "usage_occupation_metrics": 19,
    }
    assert first.snapshot_id == second.snapshot_id
    assert first.snapshot_id.startswith("usage-")
    assert len(first.snapshot_id) == 32
    assert [t.frame["content_hash"].tolist() for t in first.tables] == [
        t.frame["content_hash"].tolist() for t in second.tables
    ]
