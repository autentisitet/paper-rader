# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Application operations shared by terminal and desktop clients."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..domain.config import Config
from ..domain.subjects import _ARXIV_CS, _ARXIV_PREFIXES, TOP_LEVEL_SUBJECTS
from ..sources import ALL_SOURCES
from ..storage.backup import library_access
from .background import lookup_background
from .pipeline import run_research
from .verification import verify_references


def list_subjects() -> list[dict[str, str]]:
    """Expose stable canonical subject IDs as a shallow selectable tree."""
    values = set(TOP_LEVEL_SUBJECTS) | set(_ARXIV_PREFIXES.values())
    values.update(f"computer-science.{name}" for name in _ARXIV_CS.values())
    return [
        {"id": value, "parent": value.rpartition(".")[0], "label": value.rpartition(".")[2].replace("-", " ").title()}
        for value in sorted(values)
    ]


def list_sources(config: Config | None = None) -> list[str]:
    return [name for name in ALL_SOURCES if name != "ieee" or (config and config.ieee_xplore_key)]


async def background(config: Config, query: str, language: str) -> dict[str, Any]:
    """Return encyclopedia context without adding works to the paper library."""
    return {"pages": await lookup_background(query, config, language=language)}


async def verify(
    config: Config,
    references: list[str],
    sources: tuple[str, ...],
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    return {"items": await verify_references(references, config, source_names=sources or None, on_event=on_event)}


async def search(
    config: Config,
    query: str,
    sources: tuple[str, ...],
    subjects: tuple[str, ...],
    limit: int,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Run the existing research pipeline and return serializable search results."""
    with library_access(config.library_dir, writer=True):
        result = await run_research(
            query, config, source_names=sources or None, subjects=subjects or None, limit=limit, on_event=on_event
        )
    return {
        "papers": [paper.to_dict() | {"key": paper.canonical_key()} for paper in result["papers"]],
        "errors": result["errors"],
        "report_path": str(result["report_path"]),
    }
