# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""DBLP official publication search API."""

from __future__ import annotations

import re
from typing import Any

from ..domain.models import Paper
from .arxiv import strip_arxiv_version
from .base import Source


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def parse_dblp_hit(info: dict[str, Any]) -> Paper:
    authors = [
        re.sub(r"\s+\d{4}$", "", author.get("text", "") if isinstance(author, dict) else str(author))
        for author in _as_list((info.get("authors") or {}).get("author"))
    ]
    year_raw = str(info.get("year") or "")
    doi = info.get("doi") or None
    arxiv_id = None
    ee = info.get("ee") or ""
    if isinstance(ee, list):
        ee = ee[0] if ee else ""
    if "arxiv.org/abs/" in ee:
        arxiv_id = strip_arxiv_version(ee.rsplit("/abs/", 1)[-1])
    if doi and doi.lower().startswith("10.48550/arxiv."):
        arxiv_id = arxiv_id or doi.split(".", 2)[-1]
    venue = info.get("venue") or ""
    if isinstance(venue, list):
        venue = ", ".join(venue)
    external_ids = {"dblp": info["key"]} if info.get("key") else {}
    return Paper(
        source="dblp",
        title=(info.get("title") or "").rstrip("."),
        authors=[author for author in authors if author],
        year=int(year_raw) if year_raw.isdigit() else None,
        venue=venue,
        doi=doi,
        arxiv_id=arxiv_id,
        external_ids=external_ids,
        url_landing=ee or info.get("url") or None,
    )


class DblpSource(Source):
    name = "dblp"

    async def search(self, query: str, limit: int = 10) -> list[Paper]:
        data = await self.get_json(
            "https://dblp.org/search/publ/api",
            params={"q": query, "format": "json", "h": limit},
        )
        hits = ((data.get("result") or {}).get("hits") or {}).get("hit")
        return [parse_dblp_hit(hit.get("info") or {}) for hit in _as_list(hits)]
