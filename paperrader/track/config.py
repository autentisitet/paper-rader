# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Load and validate track configuration (``sources.toml`` + ``topics.toml``)."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SUPPORTED_SOURCES = ("arxiv", "openalex", "dblp")
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")


class TrackConfigError(ValueError):
    pass


@dataclass
class SourceSettings:
    name: str
    enabled: bool = True
    base_url: str = ""
    rate_limit_seconds: float = 1.0
    max_results: int = 100


@dataclass
class Topic:
    id: str
    name: str
    parent: str = ""
    enabled: bool = True
    fields: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=lambda: list(SUPPORTED_SOURCES))
    any: list[str] = field(default_factory=list)
    all: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    arxiv_categories: list[str] = field(default_factory=list)
    venues: list[str] = field(default_factory=list)
    openalex_filters: list[str] = field(default_factory=list)
    lookback_days: int = 3
    max_results: int | None = None
    min_match: float = 1.0
    zotero_collection: str | None = None
    zotero_tags: list[str] = field(default_factory=list)


@dataclass
class TrackDefaults:
    lookback_days: int = 3
    overlap_days: int = 1
    min_match: float = 1.0
    zotero_root: str = "PaperRadar"
    attach_pdf_links: bool = True


@dataclass
class TrackConfig:
    sources: dict[str, SourceSettings]
    topics: list[Topic]
    defaults: TrackDefaults

    def topic(self, topic_id: str) -> Topic:
        for t in self.topics:
            if t.id == topic_id:
                return t
        raise TrackConfigError(f"unknown topic '{topic_id}'")


_SOURCE_DEFAULTS: dict[str, dict[str, Any]] = {
    "arxiv": {"base_url": "https://export.arxiv.org/api/query", "rate_limit_seconds": 3.0},
    "openalex": {"base_url": "https://api.openalex.org/works", "rate_limit_seconds": 0.2},
    "dblp": {"base_url": "https://dblp.org/search/publ/api", "rate_limit_seconds": 1.0},
}


def _str_list(value: Any, where: str) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise TrackConfigError(f"{where} must be a list of strings")
    return [v.strip() for v in value if v.strip()]


def _read_toml(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as f:
            return tomllib.load(f)
    except FileNotFoundError as e:
        raise TrackConfigError(f"config file not found: {path}") from e
    except tomllib.TOMLDecodeError as e:
        raise TrackConfigError(f"invalid TOML in {path}: {e}") from e


def parse_sources(data: dict[str, Any]) -> dict[str, SourceSettings]:
    raw = data.get("sources") or {}
    if not isinstance(raw, dict):
        raise TrackConfigError("[sources] must be a table")
    out: dict[str, SourceSettings] = {}
    for name in SUPPORTED_SOURCES:
        values = {**_SOURCE_DEFAULTS[name], **(raw.get(name) or {})}
        out[name] = SourceSettings(
            name=name,
            enabled=bool(values.get("enabled", True)),
            base_url=str(values["base_url"]),
            rate_limit_seconds=float(values.get("rate_limit_seconds", 1.0)),
            max_results=int(values.get("max_results", 100)),
        )
    unknown = set(raw) - set(SUPPORTED_SOURCES)
    if unknown:
        raise TrackConfigError(f"unsupported source(s): {', '.join(sorted(unknown))}")
    return out


def load_sources(path: Path) -> dict[str, SourceSettings]:
    """Load platform subscription settings from ``sources.toml``."""
    return parse_sources(_read_toml(path))


def parse_topics(data: dict[str, Any]) -> tuple[list[Topic], TrackDefaults]:
    d = data.get("defaults") or {}
    defaults = TrackDefaults(
        lookback_days=int(d.get("lookback_days", 3)),
        overlap_days=int(d.get("overlap_days", 1)),
        min_match=float(d.get("min_match", 1.0)),
        zotero_root=str(d.get("zotero_root", "PaperRadar")),
        attach_pdf_links=bool(d.get("attach_pdf_links", True)),
    )
    topics: list[Topic] = []
    seen: set[str] = set()
    for i, raw in enumerate(data.get("topics") or []):
        where = f"topics[{i}]"
        tid = str(raw.get("id", "")).strip()
        if not _ID_RE.match(tid):
            raise TrackConfigError(f"{where}.id must match [a-z0-9][a-z0-9_-]*")
        if tid in seen:
            raise TrackConfigError(f"duplicate topic id '{tid}'")
        seen.add(tid)
        sources = _str_list(raw.get("sources", list(SUPPORTED_SOURCES)), f"{where}.sources")
        bad = [s for s in sources if s not in SUPPORTED_SOURCES]
        if bad:
            raise TrackConfigError(f"{where}.sources has unsupported: {', '.join(bad)}")
        t = Topic(
            id=tid,
            name=str(raw.get("name") or tid),
            parent=str(raw.get("parent") or ""),
            enabled=bool(raw.get("enabled", True)),
            fields=_str_list(raw.get("fields"), f"{where}.fields"),
            sources=sources,
            any=_str_list(raw.get("any"), f"{where}.any"),
            all=_str_list(raw.get("all"), f"{where}.all"),
            exclude=_str_list(raw.get("exclude"), f"{where}.exclude"),
            arxiv_categories=_str_list(raw.get("arxiv_categories"), f"{where}.arxiv_categories"),
            venues=_str_list(raw.get("venues"), f"{where}.venues"),
            openalex_filters=_str_list(raw.get("openalex_filters"), f"{where}.openalex_filters"),
            lookback_days=int(raw.get("lookback_days", defaults.lookback_days)),
            max_results=int(raw["max_results"]) if raw.get("max_results") else None,
            min_match=float(raw.get("min_match", defaults.min_match)),
            zotero_collection=raw.get("zotero_collection") or f"{defaults.zotero_root}/{raw.get('name') or tid}",
            zotero_tags=_str_list(raw.get("zotero_tags"), f"{where}.zotero_tags"),
        )
        if t.lookback_days < 1:
            raise TrackConfigError(f"{where}.lookback_days must be >= 1")
        topics.append(t)
    return topics, defaults


def load_track_config(sources_path: Path, topics_path: Path) -> TrackConfig:
    sources = parse_sources(_read_toml(sources_path))
    topics, defaults = parse_topics(_read_toml(topics_path))
    return TrackConfig(sources=sources, topics=topics, defaults=defaults)
