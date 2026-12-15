# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Pure functions turning a Topic into per-platform queries, plus local matching."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from ..domain.models import Paper
from .config import Topic

_WS = re.compile(r"\s+")


def _quote(term: str) -> str:
    term = term.replace('"', "")
    return f'"{term}"' if " " in term else term


def _or(terms: list[str], prefix: str = "") -> str:
    parts = [f"{prefix}{_quote(t)}" for t in terms]
    return parts[0] if len(parts) == 1 else "(" + " OR ".join(parts) + ")"


def arxiv_query(topic: Topic, start: datetime, end: datetime) -> str:
    """Build an arXiv API ``search_query`` (categories AND terms AND date window)."""
    clauses: list[str] = []
    if topic.arxiv_categories:
        clauses.append(_or(topic.arxiv_categories, "cat:"))
    if topic.any:
        clauses.append(_or(topic.any, "all:"))
    for term in topic.all:
        clauses.append(f"all:{_quote(term)}")
    fmt = "%Y%m%d%H%M"
    clauses.append(f"submittedDate:[{start.strftime(fmt)} TO {end.strftime(fmt)}]")
    query = " AND ".join(clauses)
    for term in topic.exclude:
        query += f" ANDNOT all:{_quote(term)}"
    return query


def openalex_search(topic: Topic) -> str:
    """Build an OpenAlex boolean ``search`` expression."""
    clauses: list[str] = []
    if topic.any:
        clauses.append(_or(topic.any))
    clauses += [_quote(t) for t in topic.all]
    expr = " AND ".join(clauses)
    for term in topic.exclude:
        expr += f" NOT {_quote(term)}"
    return expr


def openalex_filter(topic: Topic, start: datetime, end: datetime) -> str:
    filters = [
        f"from_publication_date:{start.date().isoformat()}",
        f"to_publication_date:{end.date().isoformat()}",
        "type:article|preprint",
        *topic.openalex_filters,
    ]
    return ",".join(filters)


def dblp_queries(topic: Topic, years: list[int]) -> list[str]:
    """DBLP has no boolean phrase search; issue one query per ``any`` term and year."""
    terms = topic.any or [topic.all[0]]
    return [f"{t} year:{y}:" for t in terms for y in years]


def _norm(text: str) -> str:
    return _WS.sub(" ", re.sub(r"[^a-z0-9]+", " ", (text or "").lower())).strip()


def _contains(haystack: str, term: str) -> bool:
    needle = _norm(term)
    return bool(needle) and f" {needle} " in f" {haystack} "


@dataclass
class MatchResult:
    ok: bool
    score: float
    matched: list[str]
    reason: str = ""


def match_topic(topic: Topic, paper: Paper) -> MatchResult:
    """Deterministic relevance check on title + abstract.

    Title hits weigh 2, abstract hits weigh 1. All ``all`` terms must appear, no
    ``exclude`` term may appear, and the weighted ``any`` score must reach
    ``topic.min_match`` (when ``any`` is non-empty).
    """
    title = _norm(paper.title)
    body = _norm(paper.abstract)
    text = f"{title} {body}"

    for term in topic.exclude:
        if _contains(text, term):
            return MatchResult(False, 0.0, [], f"excluded by '{term}'")
    for term in topic.all:
        if not _contains(text, term):
            return MatchResult(False, 0.0, [], f"missing required '{term}'")

    score = 0.0
    matched: list[str] = []
    for term in topic.any:
        if _contains(title, term):
            score += 2.0
            matched.append(term)
        elif _contains(body, term):
            score += 1.0
            matched.append(term)
    if topic.any and score < topic.min_match:
        return MatchResult(False, score, matched, "below min_match")
    if not topic.any:
        score = float(len(topic.all))
    return MatchResult(True, score, matched)


def venue_ok(topic: Topic, venue: str) -> bool:
    if not topic.venues:
        return True
    v = _norm(venue)
    return any(_contains(v, name) for name in topic.venues)
