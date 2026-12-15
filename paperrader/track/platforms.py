# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Incremental fetchers for the track pipeline.

Response formats: arXiv → Atom XML, OpenAlex → JSON, DBLP → JSON.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ..domain.models import Paper
from ..sources.arxiv import parse_arxiv_feed
from ..sources.dblp import parse_dblp_hit
from ..sources.openalex import parse_openalex_work
from .config import SourceSettings, Topic
from .http import RateLimitedClient
from .query import arxiv_query, dblp_queries, openalex_filter, openalex_search

PAGE_SIZE = 100


async def fetch_arxiv(
    http: RateLimitedClient, settings: SourceSettings, topic: Topic, start: datetime, end: datetime
) -> list[Paper]:
    cap = topic.max_results or settings.max_results
    query = arxiv_query(topic, start, end)
    papers: list[Paper] = []
    offset = 0
    while offset < cap:
        size = min(PAGE_SIZE, cap - offset)
        resp = await http.get(
            settings.base_url,
            params={
                "search_query": query,
                "start": offset,
                "max_results": size,
                "sortBy": "submittedDate",
                "sortOrder": "descending",
            },
        )
        page = parse_arxiv_feed(resp.text, "arxiv")
        papers.extend(page)
        if len(page) < size:
            break
        offset += size
    return papers


async def fetch_openalex(
    http: RateLimitedClient,
    settings: SourceSettings,
    topic: Topic,
    start: datetime,
    end: datetime,
    mailto: str = "",
) -> list[Paper]:
    cap = topic.max_results or settings.max_results
    params: dict[str, Any] = {
        "search": openalex_search(topic),
        "filter": openalex_filter(topic, start, end),
        "sort": "publication_date:desc",
        "per-page": min(PAGE_SIZE, cap),
        "cursor": "*",
    }
    if mailto:
        params["mailto"] = mailto
    papers: list[Paper] = []
    while params["cursor"] and len(papers) < cap:
        data = (await http.get(settings.base_url, params=params)).json()
        results = data.get("results") or []
        papers.extend(parse_openalex_work(w) for w in results)
        params["cursor"] = (data.get("meta") or {}).get("next_cursor")
        if not results:
            break
    return papers[:cap]


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


async def fetch_dblp(
    http: RateLimitedClient, settings: SourceSettings, topic: Topic, start: datetime, end: datetime
) -> list[Paper]:
    """DBLP indexes published venues; only year-level date filtering is available."""
    cap = topic.max_results or settings.max_results
    years = sorted({start.year, end.year})
    papers: list[Paper] = []
    for q in dblp_queries(topic, years):
        data = (
            await http.get(settings.base_url, params={"q": q, "format": "json", "h": min(cap, 1000)})
        ).json()
        hits = ((data.get("result") or {}).get("hits") or {}).get("hit") or []
        papers.extend(parse_dblp_hit(h.get("info") or {}) for h in _as_list(hits))
    return papers
