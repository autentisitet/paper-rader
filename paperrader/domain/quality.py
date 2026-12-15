# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Reading-priority scoring for papers."""

from __future__ import annotations

import math
import re
from datetime import date

from .models import Paper
from .subjects import normalize_subject, subject_matches


def score_paper(
    p: Paper,
    now_year: int | None = None,
    query: str | None = None,
    subjects: tuple[str, ...] | None = None,
) -> tuple[float, dict[str, float]]:
    """Return a 0-100 reading priority score and its dimension breakdown.

    Dimensions:
      - impact (0-50): time-normalized citation signal (missing citations are not penalized as 0)
      - freshness (0-50): smooth recency decay by publication year
      - availability (0-100): metadata & access completeness (informational only; not in priority)
    """
    now_year = now_year or date.today().year

    # 1. Impact (0-50)
    if p.year is None:
        age = 1
    else:
        age = max(0, now_year - p.year)

    if p.citation_count is None:
        # Missing citation metadata should not be treated as zero impact.
        impact = 5.0
    else:
        cites_per_year = p.citation_count / max(1, age)
        impact = min(15.0 * math.log10(1.0 + cites_per_year), 50.0)

    # 2. Freshness (0-50)
    if p.year is None:
        freshness = 15.0
    else:
        freshness = 50.0 * math.exp(-0.18 * age)

    # 3. Availability (0-100, informational only; does not affect priority ranking)
    availability = 0.0
    if p.open_access:
        availability += 30.0
    if p.url_pdf:
        availability += 30.0
    if p.abstract:
        availability += 20.0
    if p.venue:
        availability += 10.0
    if p.doi or p.arxiv_id:
        availability += 10.0

    breakdown = {
        "impact": round(impact, 1),
        "freshness": round(freshness, 1),
        "availability": round(availability, 1),
    }
    if query and _query_terms(query):
        # Relevance dominates when a query is known; impact/freshness are rescaled to 60.
        rel = relevance(p, query)
        breakdown["relevance"] = round(rel, 1)
        priority_score = min(rel + (impact + freshness) * 0.6, 100.0)
    else:
        priority_score = min(impact + freshness, 100.0)

    if subjects:
        affinity, known_mismatch = subject_affinity(p, subjects)
        breakdown["subject"] = round(affinity, 1)
        if known_mismatch:
            # An explicit, high-confidence wrong field must not be rescued by citations.
            priority_score = min(priority_score, 25.0)
        elif p.subjects:
            priority_score = min(priority_score + affinity, 100.0)
    return round(priority_score, 1), breakdown


_STOP = {"the", "and", "for", "with", "from", "that", "this", "are", "using", "based"}


def _query_terms(query: str) -> list[str]:
    seen: list[str] = []
    for t in re.findall(r"\w+", query.lower()):
        if len(t) >= 3 and t not in _STOP and t not in seen:
            seen.append(t)
    return seen


def relevance(p: Paper, query: str) -> float:
    """0-40: how well title/abstract cover the query terms (title counts double)."""
    terms = _query_terms(query)
    if not terms:
        return 0.0
    title = (p.title or "").lower()
    abstract = (p.abstract or "").lower()
    title_hits = sum(t in title for t in terms)
    abstract_hits = sum(t in abstract for t in terms)
    coverage = len({t for t in terms if t in title or t in abstract}) / len(terms)
    got = 2 * title_hits + abstract_hits
    score = 40.0 * min(1.0, got / (2.0 * len(terms))) * coverage
    if coverage < 0.6:
        score = min(score, 12.0)
    if len(terms) > 1 and " ".join(terms) in title:
        score = min(40.0, score + 5.0)
    return score


def subject_affinity(p: Paper, requested: tuple[str, ...]) -> tuple[float, bool]:
    """Return a 0-15 subject bonus and whether known evidence conflicts."""
    wanted = tuple(normalize_subject(s) for s in requested if normalize_subject(s))
    if not wanted or not p.subjects:
        return 0.0, False
    if any(subject_matches(actual, expected) for actual in p.subjects for expected in wanted):
        return 15.0, False
    strong = any(float(record.get("confidence") or 0.0) >= 0.8 for record in p.subject_evidence)
    return 0.0, strong


def rank_papers(
    papers: list[Paper],
    now_year: int | None = None,
    query: str | None = None,
    subjects: tuple[str, ...] | None = None,
) -> list[Paper]:
    for p in papers:
        p.score, p.score_breakdown = score_paper(p, now_year, query, subjects)
    rrf_values = {
        id(p): sum(1.0 / (60.0 + rank) for rank in p.source_ranks.values())
        for p in papers
    }
    max_rrf = max(rrf_values.values(), default=0.0)
    if max_rrf:
        for p in papers:
            bonus = 10.0 * rrf_values[id(p)] / max_rrf
            p.score_breakdown["rrf"] = round(bonus, 1)
            _, mismatch = subject_affinity(p, subjects or ())
            p.score = round(min(p.score + bonus, 25.0 if mismatch else 100.0), 1)
    return sorted(papers, key=lambda p: p.score, reverse=True)
