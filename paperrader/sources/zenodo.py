# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Zenodo source: GET https://zenodo.org/api/records → JSON (Elasticsearch hits)."""

from __future__ import annotations

import re

from ..domain.models import Paper
from .base import Source

_TAG = re.compile(r"<[^>]+>")


def _strip_html(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", _TAG.sub(" ", text)).strip()


class ZenodoSource(Source):
    name = "zenodo"

    async def search(self, query: str, limit: int = 10) -> list[Paper]:
        url = "https://zenodo.org/api/records"
        params: dict = {"q": query, "size": limit}
        data = await self.get_json(url, params=params)
        papers: list[Paper] = []
        for hit in data.get("hits", {}).get("hits", []) or []:
            md = hit.get("metadata") or {}
            pub = md.get("publication_date") or ""
            year = int(pub[:4]) if pub[:4].isdigit() else None
            doi = md.get("doi")
            landing = hit.get("links", {}).get("self_html") or (
                f"https://zenodo.org/records/{hit['id']}" if hit.get("id") else None
            )
            pdf_url = None
            for f in hit.get("files") or []:
                key = f.get("key") or ""
                if key.lower().endswith(".pdf"):
                    pdf_url = (f.get("links") or {}).get("self")
                    break
            open_access = (md.get("access_right") or "").lower() == "open"
            external_ids = {"zenodo": str(hit["id"])} if hit.get("id") else {}
            resource_type = md.get("resource_type") or {}
            papers.append(
                Paper(
                    source=self.name,
                    title=md.get("title") or "",
                    authors=[c.get("name", "") for c in (md.get("creators") or [])],
                    abstract=_strip_html(md.get("description")),
                    year=year,
                    venue=resource_type.get("title") or "Zenodo",
                    doi=doi,
                    external_ids=external_ids,
                    work_type=resource_type.get("type")
                    or resource_type.get("title", "unknown").lower().replace(" ", "-"),
                    url_pdf=pdf_url,
                    url_landing=landing,
                    open_access=open_access,
                    full_text=bool(pdf_url),
                )
            )
        return papers
