"""Dot-grid world map: rasterises Natural Earth map units into country-owned grid cells."""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from risk_radar.core.errors import DataQualityError

#: Code Natural Earth uses for units without an ISO alpha-2 code.
NO_CODE = "-99"
#: Countries absent from the 1:50m map units, placed by hand as [lon, lat].
#: Gibraltar is too small to be a separate 1:50m unit (it is merged into its neighbour).
EXTRA_POINTS: dict[str, tuple[float, float]] = {"GI": (-5.35, 36.14)}


def _rings(geometry: Mapping[str, Any]) -> list[list[list[float]]]:
    """Return every ring (outer and holes) of a Polygon or MultiPolygon."""
    if geometry["type"] == "Polygon":
        return list(geometry["coordinates"])
    if geometry["type"] == "MultiPolygon":
        return [ring for polygon in geometry["coordinates"] for ring in polygon]
    raise DataQualityError("unsupported geometry type", details={"type": geometry["type"]})


def _crossings(
    rings: Iterable[list[list[float]]], *, step: float, lat0: float, rows: int
) -> dict[int, list[float]]:
    """Return row -> longitudes where ring edges cross that row's centre latitude."""
    hits: dict[int, list[float]] = {}
    for ring in rings:
        for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1], strict=True):
            if y1 == y2:
                continue
            lo, hi = min(y1, y2), max(y1, y2)
            # Rows whose centre latitude c satisfies lo <= c < hi (half-open, no double hits).
            first = max(0, math.ceil((lat0 - hi) / step - 0.5))
            last = min(rows - 1, math.floor((lat0 - lo) / step - 0.5))
            for row in range(first, last + 1):
                lat = lat0 - (row + 0.5) * step
                if lo <= lat < hi:
                    hits.setdefault(row, []).append(x1 + (lat - y1) * (x2 - x1) / (y2 - y1))
    return hits


def _cells(
    geometry: Mapping[str, Any], *, step: float, lon0: float, lat0: float, cols: int, rows: int
) -> list[int]:
    """Return the cells whose centres fall inside the geometry (even-odd rule)."""
    cells: list[int] = []
    for row, xs in _crossings(_rings(geometry), step=step, lat0=lat0, rows=rows).items():
        xs.sort()
        for left, right in zip(xs[::2], xs[1::2], strict=False):
            first = max(0, math.ceil((left - lon0) / step - 0.5))
            last = min(cols - 1, math.ceil((right - lon0) / step - 0.5) - 1)
            cells.extend(row * cols + col for col in range(first, last + 1))
    return cells


def _whole(value: float) -> float | int:
    """Return an integral float as int so the grid header reads -180 / 90."""
    return int(value) if float(value).is_integer() else value


def read_map_units(path: Path) -> dict:
    """Return the parsed Natural Earth GeoJSON; raise DataQualityError when unreadable."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DataQualityError("map units file unreadable", details={"path": str(path)}) from exc


def rasterize(geojson: Mapping[str, Any], *, step: float = 1.5, lat_min: float = -60.0) -> dict:
    """Return {grid, countries, unassigned, points} for a map-units FeatureCollection."""
    lon0, lat0 = -180.0, 90.0
    cols, rows = round(360 / step), round((lat0 - lat_min) / step)
    try:
        features = sorted(
            enumerate(geojson["features"]),
            key=lambda item: (
                str(item[1]["properties"]["ISO_A2_EH"]) == NO_CODE,
                str(item[1]["properties"]["ISO_A2_EH"]),
                item[0],
            ),
        )
        owner: dict[int, str] = {}
        points: dict[str, list[float]] = {}
        for _, feature in features:
            props = feature["properties"]
            code = str(props["ISO_A2_EH"])
            cells = _cells(
                feature["geometry"], step=step, lon0=lon0, lat0=lat0, cols=cols, rows=rows
            )
            new = [c for c in cells if c not in owner]
            owner.update(dict.fromkeys(new, code))
            if not new and code != NO_CODE and props["LABEL_Y"] >= lat_min:
                points.setdefault(code, [props["LABEL_X"], props["LABEL_Y"]])
    except (KeyError, TypeError) as exc:
        raise DataQualityError(
            "map units lack a required field", details={"missing": str(exc)}
        ) from exc
    countries: dict[str, list[int]] = {}
    for cell, code in sorted(owner.items()):
        countries.setdefault(code, []).append(cell)
    unassigned = countries.pop(NO_CODE, [])
    points = {code: xy for code, xy in points.items() if code not in countries}
    for code, (lon, lat) in EXTRA_POINTS.items():
        if code not in countries:
            points.setdefault(code, [lon, lat])
    return {
        "grid": {
            "step": step,
            "lon0": _whole(lon0),
            "lat0": _whole(lat0),
            "cols": cols,
            "rows": rows,
        },
        "countries": dict(sorted(countries.items())),
        "unassigned": unassigned,
        "points": dict(sorted(points.items())),
    }


def check_coverage(dots: Mapping[str, Any], iso2s: Iterable[str]) -> None:
    """Raise DataQualityError when any iso2 has neither cells nor a point."""
    missing = sorted(
        {code for code in iso2s if code not in dots["countries"] and code not in dots["points"]}
    )
    if missing:
        raise DataQualityError(
            "countries missing from the world dot map", details={"missing": missing}
        )
