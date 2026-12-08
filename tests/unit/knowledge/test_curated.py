"""Curated YAML: validation rules for disclosures, safety cards, FLI, org map and geo aliases."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from risk_radar.core.errors import ConfigurationError, DataQualityError
from risk_radar.knowledge.curated import CuratedLoader, OrgMapFile

GOOD_ENTRY = {
    "disclosure_id": "openai-2026-fish-food",
    "kind": "threat_case",
    "title": 'Operation "Fish Food"',
    "summary": "A content farm used ChatGPT to draft articles. OpenAI banned the accounts.",
    "category_vendor": "Covert IO",
    "mit_subdomain": "4.1 Disinformation, surveillance, and influence at scale",
    "ai_role": "misused",
    "published_date": "2026-02-01",
    "report_title": "Disrupting malicious uses of AI: February 2026",
    "report_url": "https://openai.com/index/disrupting-malicious-ai-uses/",
    "case_url": "https://openai.com/index/disrupting-malicious-uses-of-ai-fish-food/",
    "page_ref": "case page",
}


def _write_tree(root: Path, openai_entries: list[dict]) -> Path:
    """Write a minimal curated tree with the given OpenAI entries."""
    (root / "disclosures").mkdir(parents=True)
    for vendor in ("openai", "anthropic", "google", "microsoft", "meta"):
        entries = openai_entries if vendor == "openai" else []
        (root / "disclosures" / f"{vendor}.yaml").write_text(
            yaml.safe_dump({"version": 1, "vendor": vendor, "entries": entries}), encoding="utf-8"
        )
    (root / "safety_cards.yaml").write_text("version: 1\ncards: []\n", encoding="utf-8")
    (root / "fli_index.yaml").write_text("version: 1\neditions: []\n", encoding="utf-8")
    (root / "org_map.yaml").write_text(
        "version: 1\nmappings:\n  OpenAI: openai\n", encoding="utf-8"
    )
    (root / "geo_aliases.yaml").write_text(
        "version: 1\naliases:\n  United Arab Emirates: AE\n  ARE: AE\nignore: [World]\n",
        encoding="utf-8",
    )
    return root


def test_packaged_files_are_valid() -> None:
    """The YAML files shipped in the package load without errors."""
    data = CuratedLoader().load()
    assert set(data.disclosures) == {"openai", "anthropic", "google", "microsoft", "meta"}
    assert data.org_map.resolve(" openai ") == "openai"
    assert data.org_map.family("google") == ("google", "google-deepmind")
    assert data.org_map.family("Google-DeepMind") == ("google-deepmind", "google")
    assert data.org_map.family("openai") == ("openai",)
    assert all(len(h) == 64 for h in data.hashes.values())


def test_good_entry_is_normalised(tmp_path: Path) -> None:
    """A valid entry loads and its subdomain becomes the canonical label."""
    data = CuratedLoader(_write_tree(tmp_path, [GOOD_ENTRY])).load()
    entry = data.disclosures["openai"].entries[0]
    assert entry.mit_subdomain == "4.1. Disinformation, surveillance, and influence at scale"


def test_summary_abbreviations_do_not_end_sentences(tmp_path: Path) -> None:
    """Version numbers, decimals and lower-case continuations after 'U.S.' are not sentence ends."""
    summary = "U.S. officials saw GPT-4.1 write 2.5x more spam. OpenAI banned the accounts."
    data = CuratedLoader(_write_tree(tmp_path, [{**GOOD_ENTRY, "summary": summary}])).load()
    assert data.disclosures["openai"].entries[0].summary == summary


@pytest.mark.parametrize(
    "families",
    [[["google"]], [["google", "google-deepmind"], ["google-deepmind", "deepmind-x"]]],
)
def test_bad_org_families_are_rejected(families: list[list[str]]) -> None:
    """A family needs two members and a slug may belong to one family only."""
    with pytest.raises(ValueError, match="family"):
        OrgMapFile(version=1, families=families)


@pytest.mark.parametrize(
    "change",
    [
        {"disclosure_id": "meta-2026-fish-food"},
        {"disclosure_id": "openai-2025-fish-food"},
        {"mit_subdomain": "9.9 Nothing"},
        {"kind": "self_incident"},
        {"setting": "training"},
        {"case_url": None},
        {"report_url": "http://openai.com/x"},
        {"summary": "One. Two. Three."},
        {"incident_date": "2026-03-01"},
        {"page_ref": ""},
        {"ai_role": "agent"},
        {"summary": "Version 4.1 of the model wrote spam. It was banned. Then it came back."},
        {"summary": 'It said "Stop." Then it left. Nobody knew why.'},
    ],
)
def test_invalid_entries_are_rejected(tmp_path: Path, change: dict) -> None:
    """Each broken rule makes the whole load fail with ConfigurationError."""
    entry = {**GOOD_ENTRY, **change}
    with pytest.raises(ConfigurationError):
        CuratedLoader(_write_tree(tmp_path, [entry])).load()


def test_duplicate_ids_are_rejected(tmp_path: Path) -> None:
    """The same disclosure id twice fails the load."""
    with pytest.raises(ConfigurationError):
        CuratedLoader(_write_tree(tmp_path, [GOOD_ENTRY, GOOD_ENTRY])).load()


def test_geo_aliases_fail_loudly(tmp_path: Path) -> None:
    """Known names resolve, ignored names are skipped and unknown names raise."""
    geo = CuratedLoader(_write_tree(tmp_path, [])).load().geo
    assert geo.require("ARE") == "AE"
    assert geo.require("united arab emirates") == "AE"
    assert geo.ignored("World")
    with pytest.raises(DataQualityError):
        geo.require("Atlantis")
