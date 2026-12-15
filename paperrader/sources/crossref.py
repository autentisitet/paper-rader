# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Crossref source: GET https://api.crossref.org/works → JSON."""

from __future__ import annotations

import re

from ..domain.models import Paper
from .base import Source

_TAG = re.compile(r"<[^>]+>")


def _strip_markup(text: str | None) -> str:
    if not text:
        return ""
    return _TAG.sub(" ", text)


class CrossrefSource(Source):
    name = "crossref"

    def __init__(self, client, mailto: str = "") -> None:
        super().__init__(client)
        self.mailto = mailto

    async def search(self, query: str, limit: int = 10) -> list[Paper]:
        url = "https://api.crossref.org/works"
        params: dict = {
            "query.bibliographic": query,
            "rows": limit,
        }
        if self.mailto:
            params["mailto"] = self.mailto
        data = await self.get_json(url, params=params)
        papers: list[Paper] = []
        for item in data.get("message", {}).get("items", []) or []:
            title = item.get("title") or [""]
            title = title[0] if title else ""
            year = None
            date_parts = item.get("published", {}).get("date-parts") or item.get("issued", {}).get("date-parts")
            if date_parts and date_parts[0] and date_parts[0][0]:
                try:
                    year = int(date_parts[0][0])
                except (TypeError, ValueError):
                    year = None
            venue = ""
            ct = item.get("container-title") or []
            if ct:
                venue = ct[0]
            if venue.strip().lower() == title.strip().lower():
                venue = ""  # book/chapter records repeat the title as container
            papers.append(
                Paper(
                    source=self.name,
                    title=title,
                    authors=[
                        " ".join(p for p in [(a.get("given") or ""), (a.get("family") or "")] if p)
                        for a in (item.get("author") or [])
                    ],
                    abstract=_strip_markup(item.get("abstract")),
                    year=year,
                    venue=venue,
                    doi=item.get("DOI"),
                    work_type=item.get("type") or "unknown",
                    url_landing=item.get("URL"),
                    citation_count=item.get("is-referenced-by-count"),
                )
            )
        return papers
