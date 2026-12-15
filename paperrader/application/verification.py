# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Conservative title and DOI checks against the existing academic search pipeline."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from typing import Any

from ..domain.config import Config
from ..domain.models import Paper
from .pipeline import AllSourcesFailedError, search_all

_DOI = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)


def normalize_doi(value: str) -> str:
    value = value.strip().removeprefix("https://doi.org/").removeprefix("http://doi.org/")
    value = re.sub(r"^doi:\s*", "", value, flags=re.IGNORECASE).rstrip(".,;").lower()
    if not _DOI.fullmatch(value):
        raise ValueError("DOI must look like 10.xxxx/...; use 'Title | DOI' to check both")
    return value


def normalize_reference_title(value: str) -> str:
    """Unicode-aware exact comparison; punctuation and accents do not affect identity."""
    value = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in value if char.isalnum() and not unicodedata.combining(char))


def parse_reference(raw: str) -> tuple[str, str | None]:
    parts = raw.strip().split("|")
    if len(parts) > 2:
        raise ValueError("use one title and at most one DOI per line")
    if len(parts) == 2:
        title, doi = parts[0].strip(), normalize_doi(parts[1])
        if not title:
            raise ValueError("add a title before | or enter the DOI alone")
        return title, doi
    value = parts[0].strip()
    if not value:
        raise ValueError("enter a paper title or DOI")
    if value.lower().startswith(("doi:", "https://doi.org/", "http://doi.org/", "10.")):
        return "", normalize_doi(value)
    if len(normalize_reference_title(value)) < 6:
        raise ValueError("title is too short for a reliable exact comparison")
    return value, None


def _paper_details(paper: Paper) -> dict[str, Any]:
    return {
        "title": paper.title,
        "doi": paper.doi,
        "year": paper.year,
        "authors": paper.authors,
        "source": paper.source,
        "url_landing": paper.url_landing,
    }


async def verify_references(
    references: list[str],
    config: Config,
    *,
    source_names: tuple[str, ...] | None = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> list[dict[str, Any]]:
    """Check up to five titles/DOIs without treating failed retrieval as proof of invention."""
    if not 1 <= len(references) <= 5:
        raise ValueError("provide between 1 and 5 references")
    parsed = [parse_reference(reference) for reference in references]
    results: list[dict[str, Any]] = []
    for index, (reference, (title, doi)) in enumerate(zip(references, parsed, strict=True)):
        if on_event:
            on_event({"event": "reference_started", "index": index})

        def source_event(event: dict[str, Any], item_index: int = index) -> None:
            if on_event:
                on_event({**event, "index": item_index})

        try:
            papers, errors = await search_all(
                doi or title, config, source_names=source_names, limit=15,
                on_event=source_event if on_event else None, title_query=not doi,
            )
        except AllSourcesFailedError as exc:
            results.append({
                "reference": reference, "status": "unavailable", "match": None,
                "candidates": [], "errors": {"all": str(exc)},
            })
            if on_event:
                on_event({"event": "reference_finished", "index": index, "status": "unavailable"})
            continue

        normalized_title = normalize_reference_title(title)
        title_matches = [
            paper for paper in papers
            if title and normalize_reference_title(paper.title) == normalized_title
        ]
        doi_matches = [paper for paper in papers if doi and paper.doi and paper.doi.strip().lower() == doi]
        if doi and title:
            exact = next((paper for paper in doi_matches if paper in title_matches), None)
            conflict = next((paper for paper in doi_matches if paper not in title_matches), None)
            conflict = conflict or next(
                (paper for paper in title_matches if paper.doi and paper.doi.lower() != doi), None
            )
        else:
            exact = (doi_matches or title_matches or [None])[0]
            conflict = None
        matched = exact or conflict
        status = "matched" if exact else "conflict" if conflict else "unconfirmed"
        results.append({
            "reference": reference,
            "status": status,
            "match": _paper_details(matched) if matched else None,
            "candidates": [] if matched else [_paper_details(paper) for paper in papers[:3]],
            "errors": errors,
        })
        if on_event:
            on_event({"event": "reference_finished", "index": index, "status": status})
    return results
