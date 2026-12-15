# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Europe PMC source: GET .../webservices/rest/search → JSON."""

from __future__ import annotations

from ..domain.models import Paper
from ..domain.subjects import evidence
from .base import Source


class EuropePmcSource(Source):
    name = "europepmc"

    def __init__(self, client, mailto: str = "") -> None:
        super().__init__(client)
        self.mailto = mailto

    async def search(self, query: str, limit: int = 10) -> list[Paper]:
        url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
        # `resultType=core` includes abstractText and fullTextUrlList.
        params: dict = {"query": query, "format": "json", "pageSize": limit, "resultType": "core"}
        if self.mailto:
            params["email"] = self.mailto
        data = await self.get_json(url, params=params)
        papers: list[Paper] = []
        for r in data.get("resultList", {}).get("result", []) or []:
            pdf_url = None
            for ft in r.get("fullTextUrlList", {}).get("fullTextUrl", []) or []:
                if ft.get("documentStyle") == "pdf":
                    pdf_url = ft.get("url")
                    break
            pmid = r.get("pmid") or None
            doi = r.get("doi") or None
            landing = None
            if doi:
                landing = f"https://doi.org/{doi}"
            elif pmid:
                landing = f"https://europepmc.org/article/MED/{pmid}"
            mesh_headings = r.get("meshHeadingList", {}).get("meshHeading", []) or []
            subject_evidence = (
                [evidence("medicine", self.name, "MeSH", 0.95)]
                if mesh_headings
                else []
            )
            papers.append(
                Paper(
                    source=self.name,
                    title=r.get("title") or "",
                    authors=[
                        a.strip()
                        for a in (r.get("authorString") or "").split(",")
                        if a.strip()
                    ],
                    abstract=r.get("abstractText") or "",
                    year=int(r["pubYear"]) if r.get("pubYear") else None,
                    venue=r.get("journalTitle") or "",
                    doi=doi,
                    pmid=pmid,
                    subjects=["medicine"] if subject_evidence else [],
                    subject_evidence=subject_evidence,
                    work_type="journal-article" if r.get("journalTitle") else "preprint",
                    url_pdf=pdf_url,
                    url_landing=landing,
                    citation_count=r.get("citedByCount"),
                    open_access=str(r.get("isOpenAccess", "")).upper() == "Y",
                    full_text=bool(pdf_url),
                )
            )
        return papers
