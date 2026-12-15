# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Deterministic research workflow."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from datetime import date
from typing import Any

import httpx

from ..clients.download import download_pdf
from ..domain.config import Config
from ..domain.dedupe import merge_papers
from ..domain.models import Paper, safe_filename_stem, slugify
from ..domain.quality import rank_papers
from ..export.report import render_markdown, write_report
from ..parsing.pdf import extract_text
from ..sources import build_sources
from ..storage.library import Store


class AllSourcesFailedError(RuntimeError):
    """No selected search source returned a response."""


SearchEvent = Callable[[dict[str, Any]], None]


async def search_all(
    query: str,
    config: Config,
    *,
    source_names: tuple[str, ...] | None = None,
    limit: int = 10,
    subjects: tuple[str, ...] | None = None,
    on_event: SearchEvent | None = None,
    title_query: bool = False,
) -> tuple[list[Paper], dict[str, str]]:
    """Query every enabled source concurrently and return merged, ranked papers."""
    async with httpx.AsyncClient(
        timeout=config.timeout,
        headers={"User-Agent": config.user_agent},
        follow_redirects=True,
    ) as client:
        sources = build_sources(config, client)
        names = list(source_names) if source_names else list(sources.keys())
        unavailable = set(names) - set(sources)
        if unavailable:
            raise ValueError(f"search source unavailable or unconfigured: {', '.join(sorted(unavailable))}")
        selected = {n: sources[n] for n in names if n in sources}

        async def search_source(name: str, source: Any) -> tuple[str, list[Paper] | BaseException]:
            if on_event:
                on_event({"event": "source_started", "source": name})
            try:
                search_method = (
                    source.search_title if title_query and hasattr(source, "search_title") else source.search
                )
                result = await search_method(query, limit=limit)
            except Exception as exc:
                if on_event:
                    on_event({"event": "source_failed", "source": name, "message": str(exc)})
                return name, exc
            if on_event:
                on_event({"event": "source_finished", "source": name, "count": len(result)})
            return name, result

        results = await asyncio.gather(*(search_source(n, s) for n, s in selected.items()))

        papers: list[Paper] = []
        errors: dict[str, str] = {}
        for name, res in results:
            if isinstance(res, BaseException):
                errors[name] = f"{type(res).__name__}: {res}"
                if on_event is None:
                    print(f"[warn] source '{name}' failed: {errors[name]}")
            else:
                for rank, paper in enumerate(res, 1):
                    paper.source_ranks[name] = rank
                papers.extend(res)
                if on_event is None:
                    print(f"[info] {name}: {len(res)} results")

    if selected and len(errors) == len(selected):
        raise AllSourcesFailedError("all selected search sources failed; existing report was left unchanged")

    merged = [paper for paper in merge_papers(papers) if _is_research_work(paper)]
    ranked = rank_papers(merged, query=query, subjects=subjects)
    return ranked, errors


def _is_research_work(paper: Paper) -> bool:
    excluded = {
        "component", "dataset", "figure", "image", "other", "poster", "presentation",
        "software", "table",
    }
    if paper.work_type.lower() in excluded:
        return False
    doi = (paper.doi or "").lower()
    return not bool(doi.endswith(tuple(f"/fig-{n}" for n in range(1, 100))) or re.search(r"\.s\d+$", doi))


async def run_research(
    query: str,
    config: Config,
    *,
    source_names: tuple[str, ...] | None = None,
    limit: int = 10,
    download_top: int = 0,
    subjects: tuple[str, ...] | None = None,
    on_event: SearchEvent | None = None,
) -> dict[str, Any]:
    ranked, errors = await search_all(
        query, config, source_names=source_names, limit=limit, subjects=subjects, on_event=on_event
    )
    store = Store(config.ensure_library() / "library.db")

    fetched = 0
    async with httpx.AsyncClient(
        timeout=config.timeout,
        headers={"User-Agent": config.user_agent},
        follow_redirects=True,
    ) as client:
        for p in ranked[:download_top]:
            pdf_path = None
            text_path = None
            if p.url_pdf:
                safe_id = safe_filename_stem(p.display_id())
                dest = config.library_dir / "pdfs" / f"{safe_id}.pdf"
                ok = await download_pdf(
                    p.url_pdf,
                    dest,
                    client,
                    max_mb=config.max_pdf_mb,
                    user_agent=config.user_agent,
                )
                if ok:
                    pdf_path = str(dest)
                    text = extract_text(dest)
                    if text:
                        txt = dest.with_suffix(".txt")
                        txt.write_text(text, encoding="utf-8")
                        text_path = str(txt)
                    p.full_text = True
                    fetched += 1
            store.upsert(p, pdf_path=pdf_path, text_path=text_path)

    for p in ranked[download_top:]:
        store.upsert(p)

    report_path = config.library_dir / f"digest-{slugify(query)}.md"
    write_report(report_path, render_markdown(ranked, query, date.today().year))

    return {
        "query": query,
        "papers": ranked,
        "n_results": len(ranked),
        "n_fetched": fetched,
        "errors": errors,
        "report_path": report_path,
    }
