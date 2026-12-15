# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""OpenAlex source: GET https://api.openalex.org/works → JSON."""

from __future__ import annotations

from ..domain.models import Paper
from ..domain.subjects import openalex_subjects, subjects_from_evidence
from .arxiv import strip_arxiv_version
from .base import Source


def _reconstruct_abstract(inverted: dict | None) -> str:
    if not inverted:
        return ""
    positions: dict[int, str] = {}
    for word, idxs in inverted.items():
        for i in idxs:
            positions[i] = word
    return " ".join(positions[i] for i in sorted(positions))


class OpenAlexSource(Source):
    name = "openalex"

    def __init__(self, client, mailto: str = "") -> None:
        super().__init__(client)
        self.mailto = mailto

    async def search(self, query: str, limit: int = 10) -> list[Paper]:
        url = "https://api.openalex.org/works"
        params: dict = {"search": query, "per-page": limit}
        if self.mailto:
            params["mailto"] = self.mailto
        data = await self.get_json(url, params=params)
        return [parse_openalex_work(w, self.name) for w in data.get("results", []) or []]


def parse_openalex_work(w: dict, source: str = "openalex") -> Paper:
    """Convert one OpenAlex ``Work`` object into a Paper."""
    primary = w.get("primary_location") or {}
    source_info = primary.get("source") or {}
    oa = w.get("open_access") or {}
    best_oa = w.get("best_oa_location") or {}
    venue = source_info.get("display_name") or primary.get("raw_source_name") or ""
    doi = w.get("doi")
    if doi:
        doi = doi.removeprefix("https://doi.org/")
    arxiv_id = None
    for loc in w.get("locations") or []:
        landing = (loc or {}).get("landing_page_url") or ""
        if "arxiv.org/abs/" in landing:
            arxiv_id = strip_arxiv_version(landing.rsplit("/abs/", 1)[-1])
            break
    external_ids = {"openalex": w["id"]} if w.get("id") else {}
    subject_evidence = openalex_subjects(w)
    return Paper(
        source=source,
        title=w.get("title") or w.get("display_name") or "",
        authors=[
            (a.get("author") or {}).get("display_name", "")
            for a in (w.get("authorships") or [])
        ],
        abstract=_reconstruct_abstract(w.get("abstract_inverted_index")),
        year=w.get("publication_year"),
        venue=venue,
        doi=doi,
        arxiv_id=arxiv_id,
        external_ids=external_ids,
        subjects=subjects_from_evidence(subject_evidence),
        subject_evidence=subject_evidence,
        work_type=w.get("type") or "unknown",
        url_pdf=best_oa.get("pdf_url"),
        url_landing=best_oa.get("landing_page_url") or w.get("id"),
        citation_count=w.get("cited_by_count"),
        open_access=oa.get("is_oa"),
        full_text=bool(best_oa.get("pdf_url")),
    )
