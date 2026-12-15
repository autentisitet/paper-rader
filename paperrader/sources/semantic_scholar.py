# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Semantic Scholar source: GET /graph/v1/paper/search → JSON (optional x-api-key)."""

from __future__ import annotations

from ..domain.models import Paper
from ..domain.subjects import evidence, field_subject, subjects_from_evidence
from .base import Source


class SemanticScholarSource(Source):
    name = "semantic_scholar"

    def __init__(self, client, api_key: str | None = None) -> None:
        super().__init__(client)
        self.api_key = api_key

    async def search(self, query: str, limit: int = 10) -> list[Paper]:
        url = "https://api.semanticscholar.org/graph/v1/paper/search"
        params = {
            "query": query,
            "limit": limit,
            "fields": (
                "title,abstract,authors,year,venue,externalIds,citationCount,"
                "isOpenAccess,openAccessPdf,url,fieldsOfStudy,publicationTypes"
            ),
        }
        headers = {"x-api-key": self.api_key} if self.api_key else {}
        data = await self.get_json(url, params=params, headers=headers)
        papers: list[Paper] = []
        for item in data.get("data", []) or []:
            ext = item.get("externalIds") or {}
            oa_pdf = (item.get("openAccessPdf") or {}).get("url")
            external_ids = {"semantic_scholar": item["paperId"]} if item.get("paperId") else {}
            subject_evidence = [
                evidence(mapped, self.name, field, 0.9)
                for field in (item.get("fieldsOfStudy") or [])
                if (mapped := field_subject(field))
            ]
            publication_types = item.get("publicationTypes") or []
            papers.append(
                Paper(
                    source=self.name,
                    title=item.get("title") or "",
                    authors=[a.get("name", "") for a in (item.get("authors") or [])],
                    abstract=item.get("abstract") or "",
                    year=item.get("year"),
                    venue=item.get("venue") or "",
                    doi=ext.get("DOI"),
                    arxiv_id=ext.get("ArXiv"),
                    pmid=ext.get("PubMed"),
                    external_ids=external_ids,
                    subjects=subjects_from_evidence(subject_evidence),
                    subject_evidence=subject_evidence,
                    work_type=(publication_types[0].lower().replace(" ", "-") if publication_types else "unknown"),
                    url_pdf=oa_pdf,
                    url_landing=item.get("url"),
                    citation_count=item.get("citationCount"),
                    open_access=item.get("isOpenAccess"),
                    full_text=bool(oa_pdf),
                )
            )
        return papers
