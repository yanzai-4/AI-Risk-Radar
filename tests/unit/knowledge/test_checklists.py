"""Tests for ChecklistProvider."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest

from risk_radar.core.errors import ConfigurationError, InputValidationError
from risk_radar.domain.risk import MIT_RISK_DOMAINS
from risk_radar.knowledge.checklists import ChecklistProvider

VALID = """
version: 1
sections:
  - domain: "3. Misinformation"
    summary: "s"
    items:
      - {id: a, title: "A", detail: "d"}
"""


def _write(tmp_path: Path, text: str) -> Path:
    """Write a checklist file and return its path."""
    path = tmp_path / "c.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_packaged_file_covers_every_domain() -> None:
    """The shipped YAML has one non-empty section per MIT domain, in taxonomy order."""
    sections = ChecklistProvider().all()
    assert [s.domain for s in sections] == list(MIT_RISK_DOMAINS)
    assert all(s.items for s in sections)


def test_for_domains_preserves_requested_order() -> None:
    """Sections come back in the requested order; duplicates collapse."""
    provider = ChecklistProvider()
    wanted = [MIT_RISK_DOMAINS[6], MIT_RISK_DOMAINS[0], MIT_RISK_DOMAINS[6]]
    assert [s.domain for s in provider.for_domains(wanted)] == wanted[:2]
    assert provider.for_domains([]) == []


def test_for_domains_skips_domains_without_section(tmp_path: Path) -> None:
    """Known domains absent from the file are skipped; unknown labels are rejected."""
    provider = ChecklistProvider(_write(tmp_path, VALID))
    assert [s.domain for s in provider.for_domains(MIT_RISK_DOMAINS)] == ["3. Misinformation"]
    with pytest.raises(InputValidationError):
        provider.for_domains(["8. Aliens"])


def test_loaded_once_under_concurrency(tmp_path: Path) -> None:
    """Concurrent first calls share one load; later file edits are not re-read."""
    path = _write(tmp_path, VALID)
    provider = ChecklistProvider(path)
    results: list[int] = []
    threads = [
        threading.Thread(target=lambda: results.append(id(provider.all()[0]))) for _ in range(8)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(set(results)) == 1
    path.write_text("broken: [", encoding="utf-8")
    assert provider.all()[0].domain == "3. Misinformation"


@pytest.mark.parametrize(
    ("text", "fragment"),
    [
        (VALID.replace("3. Misinformation", "9. Space"), "unknown risk domain"),
        (
            VALID + '  - domain: "3. Misinformation"\n    summary: s\n    items:\n'
            "      - {id: b, title: B, detail: d}\n",
            "duplicate domains",
        ),
        (
            VALID + '  - domain: "2. Privacy & Security"\n    summary: s\n    items:\n'
            "      - {id: a, title: B, detail: d}\n",
            "duplicate item ids",
        ),
        (
            VALID.replace('      - {id: a, title: "A", detail: "d"}', "      []").replace(
                "items:\n      []", "items: []"
            ),
            "at least 1",
        ),
        ("version: 1\nsections: [\n", None),
    ],
)
def test_invalid_files_raise_configuration_error(
    tmp_path: Path, text: str, fragment: str | None
) -> None:
    """Unknown domains, duplicates, empty items and bad YAML raise ConfigurationError."""
    provider = ChecklistProvider(_write(tmp_path, text))
    with pytest.raises(ConfigurationError) as info:
        provider.all()
    if fragment is not None:
        assert fragment in str(info.value.details)


def test_missing_file(tmp_path: Path) -> None:
    """A missing file raises ConfigurationError."""
    with pytest.raises(ConfigurationError):
        ChecklistProvider(tmp_path / "nope.yaml").for_domains([])


def test_section_to_dict() -> None:
    """Sections serialise to plain JSON-compatible dicts."""
    data = ChecklistProvider().all()[0].to_dict()
    assert data["items"][0]["id"] == "dt-1"
