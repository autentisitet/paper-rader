# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Merge and deduplicate papers coming from multiple sources."""

from __future__ import annotations

from .models import Paper, normalize_title
from .subjects import subjects_from_evidence, unique_evidence


def _merge_fields(m: Paper, p: Paper) -> None:
    """Fold record `p` into `m`, keeping the richer value for each field."""
    if not m.title:
        m.title = p.title
    if not m.abstract:
        m.abstract = p.abstract
    if not m.venue:
        m.venue = p.venue
    if not m.authors:
        m.authors = p.authors
    if m.year is None:
        m.year = p.year
    m.doi = m.doi or p.doi
    m.arxiv_id = m.arxiv_id or p.arxiv_id
    m.pmid = m.pmid or p.pmid
    m.url_pdf = m.url_pdf or p.url_pdf
    m.url_landing = m.url_landing or p.url_landing
    if m.citation_count is None or (p.citation_count is not None and p.citation_count > m.citation_count):
        m.citation_count = p.citation_count
    if m.open_access is None and p.open_access is not None:
        m.open_access = p.open_access
    elif p.open_access:
        m.open_access = True
    m.full_text = m.full_text or p.full_text
    if p.source not in m.source.split("+"):
        m.source = "+".join(sorted(m.source.split("+") + [p.source]))
    m.n_sources = len([s for s in m.source.split("+") if s])
    m.external_ids = {**p.external_ids, **m.external_ids}
    m.subject_evidence = unique_evidence(m.subject_evidence + p.subject_evidence)
    m.subjects = sorted(set(m.subjects) | set(p.subjects) | set(subjects_from_evidence(m.subject_evidence)))
    if m.work_type == "unknown" and p.work_type != "unknown":
        m.work_type = p.work_type
    for source, rank in p.source_ranks.items():
        m.source_ranks[source] = min(rank, m.source_ranks.get(source, rank))


def _merge_by_key(papers: list[Paper]) -> list[Paper]:
    merged: dict[str, Paper] = {}
    order: list[str] = []
    for p in papers:
        key = p.canonical_key()
        if key not in merged:
            merged[key] = Paper(source=p.source)
            order.append(key)
        _merge_fields(merged[key], p)
    return [merged[k] for k in order]


def merge_papers(papers: list[Paper]) -> list[Paper]:
    """Deduplicate in two passes.

    1. Merge by canonical identity (DOI > arXiv > PMID > title hash).
    2. Merge remaining records that share a normalized title, so the same paper
       found under different IDs (e.g. arXiv vs DOI) is unified. Conflicting
       publication years are kept separate to avoid false merges.
    """
    first = _merge_by_key(papers)

    buckets: dict[str, list[Paper]] = {}
    for p in first:
        t = normalize_title(p.title)
        if not t:
            continue
        buckets.setdefault(t, []).append(p)

    out: list[Paper] = []
    seen_titles: set[str] = set()
    for p in first:
        t = normalize_title(p.title)
        if not t or t in seen_titles:
            if not t:
                out.append(p)
            continue
        seen_titles.add(t)
        group = buckets[t]
        if len(group) == 1:
            out.append(group[0])
            continue
        # Group by year when years conflict.
        years: dict[int | None, list[Paper]] = {}
        for g in group:
            years.setdefault(g.year, []).append(g)
        for ygroup in years.values():
            base = Paper(source=ygroup[0].source)
            for g in ygroup:
                _merge_fields(base, g)
            out.append(base)
    return out
