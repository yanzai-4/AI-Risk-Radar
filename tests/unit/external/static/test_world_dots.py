"""World dot grid: cell ownership, holes, small units, unassigned units, coverage check."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from risk_radar.core.errors import DataQualityError
from risk_radar.external.static.world_dots import (
    EXTRA_POINTS,
    check_coverage,
    rasterize,
    read_map_units,
)

FIXTURE = Path(__file__).resolve().parents[3] / "fixtures/external/static/mini_map_units.geojson"


@pytest.fixture
def geojson() -> dict:
    """Return the hand-written mini map-units collection."""
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _center(grid: dict, cell: int) -> tuple[float, float]:
    """Return the (lon, lat) centre of one cell id."""
    row, col = divmod(cell, grid["cols"])
    return (
        grid["lon0"] + (col + 0.5) * grid["step"],
        grid["lat0"] - (row + 0.5) * grid["step"],
    )


def test_grid_shape(geojson: dict) -> None:
    """The default grid spans 180 degrees of longitude both ways and 90N to 60S."""
    grid = rasterize(geojson)["grid"]
    assert grid == {"step": 1.5, "lon0": -180, "lat0": 90, "cols": 240, "rows": 100}


def test_square_cells_skip_the_hole(geojson: dict) -> None:
    """AA owns the 16 cells of its square except the one under the hole."""
    dots = rasterize(geojson)
    cells = dots["countries"]["AA"]
    assert cells == sorted(cells)
    centers = [_center(dots["grid"], c) for c in cells]
    assert len(cells) == 15
    assert all(0 < lon < 6 and 40 < lat < 46 for lon, lat in centers)
    assert (2.25, 42.75) not in centers


def test_small_unit_becomes_a_label_point(geojson: dict) -> None:
    """BB gets no cell and appears in points at its label point."""
    dots = rasterize(geojson)
    assert "BB" not in dots["countries"]
    assert dots["points"]["BB"] == [10.15, 20.55]


def test_unknown_code_cells_are_unassigned(geojson: dict) -> None:
    """The -99 unit keeps only the two cells no coded unit (DD) claims."""
    dots = rasterize(geojson)
    assert len(dots["unassigned"]) == 2
    assert len(dots["countries"]["DD"]) == 2
    assert not set(dots["countries"]["DD"]) & set(dots["unassigned"])
    assert "-99" not in dots["countries"]
    assert "-99" not in dots["points"]
    assert all(
        20 < lon < 23 and 10 < lat < 13
        for lon, lat in (_center(dots["grid"], c) for c in dots["unassigned"])
    )


def test_multipolygon_parts_both_count(geojson: dict) -> None:
    """Both polygons of CC give it one cell each."""
    dots = rasterize(geojson)
    lons = sorted(_center(dots["grid"], c)[0] for c in dots["countries"]["CC"])
    assert lons == [30.75, 41.25]


def test_deterministic(geojson: dict) -> None:
    """Two runs give byte-identical JSON."""
    first = json.dumps(rasterize(geojson), sort_keys=True)
    assert first == json.dumps(rasterize(json.loads(FIXTURE.read_text("utf-8"))), sort_keys=True)


def test_extra_points_fill_known_gaps(geojson: dict) -> None:
    """Gibraltar is added from the explicit table."""
    dots = rasterize(geojson)
    assert dots["points"]["GI"] == list(EXTRA_POINTS["GI"])


def test_coverage_passes_and_fails(geojson: dict) -> None:
    """Covered codes pass; a missing code raises DataQualityError naming it."""
    dots = rasterize(geojson)
    check_coverage(dots, ["AA", "BB", "CC", "GI"])
    with pytest.raises(DataQualityError) as err:
        check_coverage(dots, ["AA", "XX"])
    assert err.value.details["missing"] == ["XX"]


def test_points_below_the_grid_are_dropped(geojson: dict) -> None:
    """A label point south of lat_min is not drawn, so coverage of that code fails."""
    dots = rasterize(geojson)
    assert "EE" not in dots["points"]
    with pytest.raises(DataQualityError):
        check_coverage(dots, ["EE"])


def test_bad_json_is_a_data_quality_error(tmp_path: Path) -> None:
    """A truncated GeoJSON file raises DataQualityError."""
    path = tmp_path / "units.geojson"
    path.write_text('{"features": [', encoding="utf-8")
    with pytest.raises(DataQualityError):
        read_map_units(path)


def test_missing_field_is_a_data_quality_error(tmp_path: Path) -> None:
    """A feature without ISO_A2_EH raises DataQualityError."""
    path = tmp_path / "units.geojson"
    feature = {"type": "Feature", "properties": {"NAME": "X"}, "geometry": None}
    path.write_text(json.dumps({"features": [feature]}), encoding="utf-8")
    with pytest.raises(DataQualityError):
        rasterize(read_map_units(path))
