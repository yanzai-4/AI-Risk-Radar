"""Packaged FLI AI Safety Index data: editions, consistency and organization mapping."""

from __future__ import annotations

from risk_radar.knowledge.curated import CuratedLoader


def test_editions_are_unique_ordered_and_sourced() -> None:
    """Four editions, oldest first, each with an FLI https URL and unique company keys."""
    fli = CuratedLoader().load().fli
    editions = [e.edition for e in fli.editions]
    assert editions == ["2024-12", "2025-07", "2025-12", "2026-07"]
    assert [e.published for e in fli.editions] == sorted(e.published for e in fli.editions)
    for edition in fli.editions:
        assert edition.url.startswith("https://futureoflife.org/")
        keys = [g.organization_key for g in edition.grades]
        assert len(keys) == len(set(keys)), edition.edition


def test_every_company_has_the_same_domains_within_an_edition() -> None:
    """All grades of one edition cover the same six domains."""
    for edition in CuratedLoader().load().fli.editions:
        domain_sets = {tuple(g.domains) for g in edition.grades}
        assert len(domain_sets) == 1, edition.edition
        assert len(next(iter(domain_sets))) == 6


def test_every_graded_company_resolves_to_a_slug() -> None:
    """Every FLI company key of every edition maps to a slug; DeepMind is in Google's family."""
    data = CuratedLoader().load()
    keys = {g.organization_key for e in data.fli.editions for g in e.grades}
    unmapped = sorted(k for k in keys if data.org_map.resolve(k) is None)
    assert unmapped == []
    assert data.org_map.resolve("Google DeepMind") == "google-deepmind"
    assert "google-deepmind" in data.org_map.family("google")
    assert data.org_map.resolve("Z.ai") == "zhipu-ai"
