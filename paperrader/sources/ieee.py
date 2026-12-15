# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""IEEE Xplore official metadata API (opt-in with an API key)."""

from __future__ import annotations

import re
from typing import Any

import httpx

from ..domain.models import Paper
from .base import Source

_YEAR = re.compile(r"\d{4}")


def parse_ieee_article(article: dict[str, Any]) -> Paper:
    authors = (article.get("authors") or {}).get("authors") or []
    year_match = _YEAR.search(str(article.get("publication_year") or ""))
    access = article.get("accessType") == "Open Access"
    return Paper(
        source="ieee",
        title=article.get("title") or "",
        authors=[author.get("full_name", "") for author in authors if author.get("full_name")],
        abstract=article.get("abstract") or "",
        year=int(year_match.group()) if year_match else None,
        venue=article.get("publication_title") or "",
        doi=article.get("doi") or None,
        external_ids={"ieee": str(article["article_number"])} if article.get("article_number") else {},
        url_landing=article.get("html_url") or article.get("abstract_url"),
        citation_count=article.get("citing_paper_count"),
        open_access=access,
        work_type=(article.get("content_type") or "unknown").lower(),
    )


class IeeeSource(Source):
    name = "ieee"

    def __init__(self, client: httpx.AsyncClient, api_key: str) -> None:
        super().__init__(client)
        self.api_key = api_key

    async def search(self, query: str, limit: int = 10) -> list[Paper]:
        field = "doi" if re.fullmatch(r"10\.\d{4,9}/\S+", query, re.IGNORECASE) else "querytext"
        return await self._search({field: query}, limit)

    async def search_title(self, title: str, limit: int = 10) -> list[Paper]:
        return await self._search({"article_title": title}, limit)

    async def _search(self, fields: dict[str, str], limit: int) -> list[Paper]:
        params: dict[str, Any] = {"apikey": self.api_key, "max_records": min(limit, 200), **fields}
        try:
            data = await self.get_json("https://ieeexploreapi.ieee.org/api/v1/search/articles", params=params)
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(f"IEEE Xplore HTTP {exc.response.status_code}") from None
        except httpx.RequestError as exc:
            raise RuntimeError(f"IEEE Xplore connection failed ({type(exc).__name__})") from None
        return [parse_ieee_article(article) for article in (data.get("articles") or [])]
