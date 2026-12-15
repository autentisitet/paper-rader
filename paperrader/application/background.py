# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Wikipedia concept lookup, isolated from the paper search pipeline."""

from __future__ import annotations

from html.parser import HTMLParser
from typing import Any
from urllib.parse import quote

import httpx

from ..domain.config import Config


class _PlainText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _text(value: str) -> str:
    parser = _PlainText()
    parser.feed(value)
    return " ".join("".join(parser.parts).split())


def parse_wikipedia_pages(data: dict[str, Any], language: str) -> list[dict[str, str]]:
    """Use only descriptive page fields; construct links from the chosen Wikipedia host."""
    pages: list[dict[str, str]] = []
    for item in data.get("pages") or []:
        key = item.get("key") or ""
        title = item.get("title") or ""
        if not key or not title:
            continue
        pages.append({
            "title": _text(title),
            "description": _text(item.get("description") or ""),
            "excerpt": _text(item.get("excerpt") or ""),
            "url": f"https://{language}.wikipedia.org/wiki/{quote(key, safe='')}",
        })
    return pages


async def lookup_background(
    query: str,
    config: Config,
    *,
    language: str = "en",
    limit: int = 5,
    client: httpx.AsyncClient | None = None,
) -> list[dict[str, str]]:
    """Look up encyclopedia context; do not persist it as academic literature."""
    if language not in ("en", "zh"):
        raise ValueError("Wikipedia language must be en or zh")
    if not query.strip() or len(query) > 120:
        raise ValueError("Wikipedia query must contain 1–120 characters")
    if not 1 <= limit <= 5:
        raise ValueError("Wikipedia limit must be between 1 and 5")
    if not config.mailto:
        raise ValueError("set PAPERRADER_MAILTO in .env before using Wikipedia lookup")

    endpoint = f"https://{language}.wikipedia.org/w/rest.php/v1/search/page"
    params = {"q": query.strip(), "limit": limit}
    if client is None:
        async with httpx.AsyncClient(
            timeout=config.timeout,
            follow_redirects=False,
            headers={"User-Agent": f"{config.user_agent} (mailto:{config.mailto})"},
        ) as owned_client:
            response = await owned_client.get(endpoint, params=params)
    else:
        response = await client.get(endpoint, params=params)
    response.raise_for_status()
    return parse_wikipedia_pages(response.json(), language)
