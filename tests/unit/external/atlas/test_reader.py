"""ATLAS reader and AtlasSource: objects, kept relations, quality counts and invalid files."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from risk_radar.core.errors import DataQualityError
from risk_radar.core.logging import FIELDS_ATTR
from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.session import Database
from risk_radar.external.atlas.reader import AtlasSource, plain_text, read_atlas, vector_text
from risk_radar.external.schema import ATLAS_OBJECTS, ATLAS_RELATIONS, atlas_point_id
from risk_radar.ingestion.schema import DataQualityReport, frame_to_records, with_content_hash

MINI = Path(__file__).resolve().parents[3] / "fixtures" / "external" / "atlas" / "atlas_mini.yaml"


def test_objects_are_typed_by_kind() -> None:
    """Every object is kept with kind-specific platforms, categories and maturity."""
    frames = read_atlas(MINI, DataQualityReport())
    ATLAS_OBJECTS.validate(with_content_hash(frames.objects, ATLAS_OBJECTS))
    assert frames.version == "2026.09"
    objects = {r["atlas_id"]: r for r in frames.objects.to_dict("records")}
    assert len(objects) == 9
    kinds = sorted(r["kind"] for r in objects.values())
    assert kinds == ["case_study"] + ["mitigation"] * 2 + ["tactic"] * 2 + ["technique"] * 4
    injection = objects["AML.T0051"]
    assert injection["platforms"] == ["Generative AI", "Agentic AI"]
    assert injection["maturity"] == "Realized"
    assert injection["categories"] == []
    assert objects["AML.M0020"]["categories"] == ["Technical - AI"]
    assert objects["AML.M0020"]["platforms"] == []
    assert objects["AML.TA0004"]["maturity"] is None
    assert injection["point_id"] == atlas_point_id("AML.T0051")
    assert "[MathGPT](https://mathgpt.streamlit.app/)" in objects["AML.CS0016"]["description"]


def test_relations_keep_four_types_and_report_the_rest() -> None:
    """The four kept types survive; sequences, duplicates and dangling ones are counted."""
    quality = DataQualityReport()
    frames = read_atlas(MINI, quality)
    ATLAS_RELATIONS.validate(with_content_hash(frames.relations, ATLAS_RELATIONS))
    triples = set(frames.relations.itertuples(index=False, name=None))
    assert triples == {
        ("AML.T0051", "achieves", "AML.TA0005"),
        ("AML.T0051.000", "achieves", "AML.TA0005"),
        ("AML.T0052", "achieves", "AML.TA0004"),
        ("AML.T0051.000", "specializes", "AML.T0051"),
        ("AML.T0051.001", "specializes", "AML.T0051"),
        ("AML.M0020", "mitigates", "AML.T0051"),
        ("AML.M0024", "mitigates", "AML.T0051"),
        ("AML.M0024", "mitigates", "AML.T0051.000"),
        ("AML.CS0016", "employs", "AML.T0051.000"),
    }
    assert quality.count("atlas_relations", "relation_type_skipped") == 2
    assert quality.count("atlas_relations", "duplicate_relation") == 1
    assert quality.count("atlas_relations", "dangling_relation") == 2


def test_bad_objects_are_dropped_or_repaired(
    mini_doc: dict[str, Any], write_doc: Callable[[Any], Path]
) -> None:
    """Blank text drops an object; a mismatched id field is repaired to the key."""
    mini_doc["mitigations"]["AML.M0024"]["description"] = "  "
    mini_doc["techniques"]["AML.T0052"]["id"] = "AML.T9999"
    mini_doc["tactics"]["AML.TA0099"] = "not a mapping"
    quality = DataQualityReport()
    frames = read_atlas(write_doc(mini_doc), quality)
    ids = set(frames.objects["atlas_id"])
    assert "AML.M0024" not in ids
    assert "AML.T0052" in ids
    assert "AML.TA0099" not in ids
    assert quality.count("atlas_objects", "missing_text") == 1
    assert quality.count("atlas_objects", "id_mismatch") == 1
    assert quality.count("atlas_objects", "malformed_object") == 1
    assert ("AML.M0024", "mitigates", "AML.T0051") not in set(
        frames.relations.itertuples(index=False, name=None)
    )


def test_unknown_relation_type_is_dropped(
    mini_doc: dict[str, Any], write_doc: Callable[[Any], Path]
) -> None:
    """A relation type outside the kept set and the skipped set is counted and dropped."""
    mini_doc["relationships"]["AML.T0052"]["inspires"] = [
        {"source": "AML.T0052", "target": "AML.T0051", "relationship-type": "inspires"}
    ]
    quality = DataQualityReport()
    frames = read_atlas(write_doc(mini_doc), quality)
    assert "inspires" not in set(frames.relations["relation"])
    assert quality.count("atlas_relations", "unknown_relation_type") == 1


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.update({"format-version": "5.2.0"}),
        lambda d: d.pop("techniques"),
        lambda d: d.update({"mitigations": ["AML.M0020"]}),
        lambda d: d.pop("relationships"),
    ],
)
def test_layout_errors_raise(
    mini_doc: dict[str, Any], write_doc: Callable[[Any], Path], mutate: Callable[[dict], Any]
) -> None:
    """Unsupported versions and missing or malformed sections fail loudly."""
    mutate(mini_doc)
    with pytest.raises(DataQualityError):
        read_atlas(write_doc(mini_doc), DataQualityReport())


def test_invalid_yaml_and_missing_file_raise(tmp_path: Path) -> None:
    """Unparseable or unreadable files become DataQualityError."""
    bad = tmp_path / "bad.yaml"
    bad.write_text("tactics: [unclosed\n", encoding="utf-8")
    with pytest.raises(DataQualityError):
        read_atlas(bad, DataQualityReport())
    with pytest.raises(DataQualityError):
        read_atlas(tmp_path / "nope.yaml", DataQualityReport())


def test_vector_text_strips_markdown_and_is_bounded() -> None:
    """Links collapse to their label, whitespace collapses and the text is capped."""
    assert plain_text("See [MathGPT](https://x.example/)\n\nnow.") == "See MathGPT now."
    text = vector_text("Name", "word " * 1000)
    assert text.startswith("Name. word")
    assert len(text) <= 1200


def test_source_loads_tables_and_is_idempotent(
    make_source: Callable[..., AtlasSource], sqlite_db: Database
) -> None:
    """AtlasSource returns both tables with its snapshot id; a second sync writes nothing."""
    atlas_source = make_source()
    load = atlas_source.load()
    assert [t.spec.name for t in load.tables] == ["atlas_objects", "atlas_relations"]
    assert load.snapshot_id == "atlas-2026.09"
    assert set(load.inputs) == {"mitre_atlas"}
    assert dict(load.inputs) == dict(atlas_source.inputs())
    assert atlas_source.cleaning_version == "1"
    sync = BulkSynchronizer(sqlite_db)
    writes = []
    for _ in range(2):
        load = atlas_source.load()
        writes.append(
            sum(
                sync.sync(
                    t.model, frame_to_records(t.frame, t.spec), snapshot_id=load.snapshot_id
                ).writes
                for t in load.tables
            )
        )
    assert writes == [18, 0]


def test_version_mismatch_is_reported(make_source: Callable[..., AtlasSource]) -> None:
    """A pin version that differs from the file's collection version is kept but reported."""
    load = make_source(MINI, "2026.10").load()
    assert load.quality.count("atlas_objects", "version_mismatch") == 1
    assert load.snapshot_id == "atlas-2026.10"


def test_too_long_and_duplicate_ids_are_dropped(
    mini_doc: dict[str, Any], write_doc: Callable[[Any], Path]
) -> None:
    """Over-long ids are dropped; an id repeated in a later section keeps the first one."""
    mini_doc["tactics"]["AML.TA" + "9" * 40] = dict(mini_doc["tactics"]["AML.TA0004"], id=None)
    mini_doc["mitigations"]["AML.T0052"] = dict(mini_doc["mitigations"]["AML.M0024"], id=None)
    quality = DataQualityReport()
    objects = read_atlas(write_doc(mini_doc), quality).objects
    assert quality.count("atlas_objects", "too_long") == 1
    assert quality.count("atlas_objects", "duplicate_id") == 1
    assert objects.loc[objects["atlas_id"] == "AML.T0052", "kind"].tolist() == ["technique"]


def test_repairs_are_logged_as_warning(
    make_source: Callable[..., AtlasSource], caplog: pytest.LogCaptureFixture
) -> None:
    """Dropped relations are logged once at WARNING; deliberate skips are not listed."""
    with caplog.at_level(logging.WARNING, logger="risk_radar"):
        make_source().load()
    records = [r for r in caplog.records if r.getMessage() == "atlas rows repaired or dropped"]
    assert len(records) == 1
    rules = {issue[1] for issue in getattr(records[0], FIELDS_ATTR)["issues"]}
    assert "duplicate_relation" in rules
    assert "relation_type_skipped" not in rules
