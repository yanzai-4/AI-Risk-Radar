"""Builds org_ratings records and frames; converts the curated FLI AI Safety Index grades."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import pandas as pd

from risk_radar.external.schema import ORG_RATINGS
from risk_radar.ingestion.schema import with_content_hash
from risk_radar.knowledge.curated import FliIndexFile, OrgMap

FLI_SOURCE = "fli_index"
#: Payload columns of ORG_RATINGS (everything except content_hash), in spec order.
RATING_COLUMNS: tuple[str, ...] = ORG_RATINGS.payload_columns


def rating_record(
    source: str,
    edition: str,
    organization_key: str,
    metric: str,
    organization_slug: str | None,
    *,
    value_num: float | None = None,
    value_text: str | None = None,
    url: str | None = None,
) -> dict[str, Any]:
    """Return one org_ratings record (without content_hash)."""
    return {
        "source": source,
        "edition": edition,
        "organization_key": organization_key,
        "metric": metric,
        "organization_slug": organization_slug,
        "value_num": value_num,
        "value_text": value_text,
        "url": url,
    }


def ratings_frame(records: Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    """Return an ORG_RATINGS frame (typed columns plus content_hash) from records."""
    frame = pd.DataFrame(
        {
            column: pd.array(
                [r.get(column) for r in records],
                dtype="Float64" if column == "value_num" else "string",
            )
            for column in RATING_COLUMNS
        }
    )
    return with_content_hash(frame, ORG_RATINGS)


def fli_records(fli: FliIndexFile, org_map: OrgMap) -> list[dict[str, Any]]:
    """Return overall grade, overall score and one row per domain grade for every FLI edition."""
    records: list[dict[str, Any]] = []
    for edition in fli.editions:
        for grade in edition.grades:
            slug = org_map.resolve(grade.organization_key)
            key = (edition.edition, grade.organization_key)
            records.append(
                rating_record(
                    FLI_SOURCE,
                    *key,
                    "overall_grade",
                    slug,
                    value_text=grade.overall_grade,
                    url=edition.url,
                )
            )
            records.append(
                rating_record(
                    FLI_SOURCE,
                    *key,
                    "overall_score",
                    slug,
                    value_num=float(grade.overall_score),
                    url=edition.url,
                )
            )
            for name, letter in grade.domains.items():
                records.append(
                    rating_record(
                        FLI_SOURCE, *key, f"domain:{name}", slug, value_text=letter, url=edition.url
                    )
                )
    return records
