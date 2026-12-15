# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""arXiv source: GET https://export.arxiv.org/api/query → Atom XML."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from ..domain.models import Paper
from ..domain.subjects import arxiv_subject, evidence, subjects_from_evidence
from .base import Source

_ATOM = "http://www.w3.org/2005/Atom"
_ARXIV = "http://arxiv.org/schemas/atom"


class ArxivSource(Source):
    name = "arxiv"

    async def search(self, query: str, limit: int = 10) -> list[Paper]:
        return await self._search_query(f"all:{query}", limit)

    async def search_title(self, title: str, limit: int = 10) -> list[Paper]:
        phrase = " ".join(title.replace('"', " ").split())
        return await self._search_query(f'ti:"{phrase}"', limit)

    async def _search_query(self, search_query: str, limit: int) -> list[Paper]:
        url = "https://export.arxiv.org/api/query"
        params = {
            "search_query": search_query,
            "start": 0,
            "max_results": limit,
            "sortBy": "relevance",
        }
        text = await self.get_text(url, params=params)
        return parse_arxiv_feed(text, self.name)


def strip_arxiv_version(arxiv_id: str) -> str:
    """Drop the trailing version marker (``2401.00001v2`` -> ``2401.00001``)."""
    return re.sub(r"v\d+$", "", arxiv_id.strip())


def parse_arxiv_feed(text: str, source: str = "arxiv") -> list[Paper]:
    """Parse an arXiv Atom response into papers."""
    root = ET.fromstring(text)
    papers: list[Paper] = []
    for entry in root.findall(f"{{{_ATOM}}}entry"):
        title = " ".join(entry.findtext(f"{{{_ATOM}}}title", default="").split())
        abstract = " ".join(entry.findtext(f"{{{_ATOM}}}summary", default="").split())
        published = entry.findtext(f"{{{_ATOM}}}published", default="")
        year = int(published[:4]) if published and published[:4].isdigit() else None

        authors = [
            a.findtext(f"{{{_ATOM}}}name", default="").strip()
            for a in entry.findall(f"{{{_ATOM}}}author")
        ]
        authors = [a for a in authors if a]

        url_pdf = None
        url_landing = None
        for link in entry.findall(f"{{{_ATOM}}}link"):
            if link.get("type") == "application/pdf":
                url_pdf = link.get("href")
            elif link.get("rel") == "alternate":
                url_landing = link.get("href")

        arxiv_id = None
        if url_landing and "/abs/" in url_landing:
            arxiv_id = strip_arxiv_version(url_landing.rsplit("/abs/", 1)[-1])

        doi = None
        doi_el = entry.find(f"{{{_ARXIV}}}doi")
        if doi_el is not None and doi_el.text:
            doi = doi_el.text.strip()

        categories = [c.get("term", "") for c in entry.findall(f"{{{_ATOM}}}category")]
        subject_evidence = [
            evidence(mapped, source, category, 1.0)
            for category in categories
            if (mapped := arxiv_subject(category))
        ]

        papers.append(
            Paper(
                source=source,
                title=title,
                authors=authors,
                abstract=abstract,
                year=year,
                venue="arXiv",
                doi=doi,
                arxiv_id=arxiv_id,
                subjects=subjects_from_evidence(subject_evidence),
                subject_evidence=subject_evidence,
                work_type="preprint",
                url_pdf=url_pdf,
                url_landing=url_landing,
                open_access=True,
                full_text=bool(url_pdf),
            )
        )
    return papers
