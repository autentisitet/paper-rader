# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Markdown report generation."""

from __future__ import annotations

from pathlib import Path

from ..domain.markdown_safe import safe_line, safe_link, safe_text, safe_url
from ..domain.models import Paper


def _fmt_authors(authors: list[str], max_n: int = 6) -> str:
    if not authors:
        return "Unknown"
    if len(authors) <= max_n:
        return ", ".join(authors)
    return ", ".join(authors[:max_n]) + " et al."


def _fmt_links(p: Paper) -> str:
    parts = []
    if p.url_pdf:
        parts.append(safe_link("PDF", p.url_pdf))
    if p.url_landing:
        parts.append(safe_link("landing", p.url_landing))
    return " · ".join(part for part in parts if part) or "—"


def render_markdown(papers: list[Paper], query: str, now_year: int) -> str:
    lines = [
        f"# Research digest: {safe_line(query)}",
        "",
        f"Top {len(papers)} papers, scored {now_year}.",
        "",
        "| # | Title | Venue | Year | Citations | Score | Access |",
        "|---|-------|-------|------|-----------|-------|--------|",
    ]
    for i, p in enumerate(papers, 1):
        access = []
        if p.open_access:
            access.append("OA")
        if p.full_text:
            access.append("PDF")
        access_str = "+".join(access) if access else "closed"
        url = safe_url(p.url_landing) or safe_url(p.url_pdf)
        title = f"[{safe_line(p.title)}]({url})" if url else safe_line(p.title)
        lines.append(
            f"| {i} | {title} | {safe_line(p.venue) if p.venue else '—'} | {p.year or '—'} | "
            f"{p.citation_count if p.citation_count is not None else '—'} | "
            f"{p.score:.1f} | {access_str} |"
        )

    lines += ["", "## Details", ""]
    for i, p in enumerate(papers, 1):
        breakdown = ", ".join(f"{k}={v:g}" for k, v in p.score_breakdown.items())
        lines += [
            f"### {i}. {safe_line(p.title)}",
            "",
            f"- **Authors:** {safe_line(_fmt_authors(p.authors))}",
            f"- **Venue / Year:** {safe_line(p.venue) if p.venue else '—'} · {p.year or '—'}",
            f"- **Citations:** {p.citation_count if p.citation_count is not None else '—'}",
            "- **IDs:** DOI " + safe_line(p.doi or "—")
            + " · arXiv " + safe_line(p.arxiv_id or "—")
            + " · PMID " + safe_line(p.pmid or "—"),
            f"- **Sources:** {safe_line(p.source)}",
            f"- **Subjects:** {safe_line(', '.join(p.subjects)) if p.subjects else '—'}",
            f"- **Score:** {p.score:.1f} ({breakdown})",
            f"- **Links:** {_fmt_links(p)}",
            "",
            safe_text(p.abstract[:1200] + "…" if len(p.abstract) > 1200 else p.abstract) or "*No abstract.*",
            "",
        ]
    return "\n".join(lines)


def print_summary(papers: list[Paper], query: str) -> None:
    print(f"\nQuery: {query}")
    print(f"Found {len(papers)} papers:\n")
    for i, p in enumerate(papers, 1):
        cites = p.citation_count if p.citation_count is not None else "—"
        print(f"  {i:>2}. [{p.score:>5.1f}] {p.title[:78]}")
        print(f"       {p.venue or '—'} · {p.year or '—'} · cites {cites} · {p.source}")


def write_report(path: Path, content: str) -> None:
    """Write a Markdown digest report to disk."""
    path.write_text(content, encoding="utf-8")
