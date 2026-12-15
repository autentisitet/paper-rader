# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Core data model for papers."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any


def normalize_title(title: str) -> str:
    """Lower-case, strip accents and non-alphanumerics for fuzzy title matching."""
    t = unicodedata.normalize("NFKD", title or "")
    t = t.encode("ascii", "ignore").decode("ascii", "ignore")
    t = t.lower()
    return re.sub(r"[^a-z0-9]+", "", t)


_UNSAFE_FILENAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def safe_filename_stem(value: str, max_len: int = 120) -> str:
    """Return a filename stem that is portable to Windows, macOS, and Linux."""
    stem = _UNSAFE_FILENAME.sub("_", value or "").strip(" .")
    stem = stem[:max_len].rstrip(" .")
    if not stem:
        return "untitled"
    if stem.split(".", 1)[0].upper() in _WINDOWS_RESERVED:
        stem = f"_{stem}"
    return stem


def slugify(text: str, max_len: int = 80) -> str:
    """Turn a title/query into a filesystem-safe slug (keeps CJK characters)."""
    s = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "-", text or "").strip("-")
    s = s[:max_len]
    if not s:
        return "untitled"
    if s.split(".", 1)[0].upper() in _WINDOWS_RESERVED:
        return f"_{s}"
    return s


@dataclass
class Paper:
    """A single bibliographic record, possibly merged from several sources."""

    source: str
    title: str = ""
    authors: list[str] = field(default_factory=list)
    abstract: str = ""
    year: int | None = None
    venue: str = ""
    doi: str | None = None
    arxiv_id: str | None = None
    pmid: str | None = None
    external_ids: dict[str, str] = field(default_factory=dict)
    subjects: list[str] = field(default_factory=list)
    subject_evidence: list[dict[str, Any]] = field(default_factory=list)
    work_type: str = "unknown"
    source_ranks: dict[str, int] = field(default_factory=dict)
    url_pdf: str | None = None
    url_landing: str | None = None
    citation_count: int | None = None
    open_access: bool | None = None
    full_text: bool = False
    n_sources: int = 1

    score: float = 0.0
    score_breakdown: dict[str, float] = field(default_factory=dict)

    def canonical_key(self) -> str:
        """Stable identity used for deduplication."""
        if self.doi:
            return "doi:" + self.doi.lower().strip()
        if self.arxiv_id:
            return "arxiv:" + self.arxiv_id.strip()
        t = normalize_title(self.title)
        if t:
            return "title:" + hashlib.sha1(t.encode("utf-8")).hexdigest()[:16]
        return "opaque:" + str(id(self))

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "title": self.title,
            "authors": self.authors,
            "abstract": self.abstract,
            "year": self.year,
            "venue": self.venue,
            "doi": self.doi,
            "arxiv_id": self.arxiv_id,
            "pmid": self.pmid,
            "external_ids": dict(self.external_ids),
            "subjects": list(self.subjects),
            "subject_evidence": list(self.subject_evidence),
            "work_type": self.work_type,
            "source_ranks": dict(self.source_ranks),
            "url_pdf": self.url_pdf,
            "url_landing": self.url_landing,
            "citation_count": self.citation_count,
            "open_access": self.open_access,
            "full_text": self.full_text,
            "n_sources": self.n_sources,
            "score": self.score,
            "score_breakdown": self.score_breakdown,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Paper:
        return cls(
            source=d.get("source", ""),
            title=d.get("title", ""),
            authors=list(d.get("authors") or []),
            abstract=d.get("abstract", ""),
            year=d.get("year"),
            venue=d.get("venue", ""),
            doi=d.get("doi"),
            arxiv_id=d.get("arxiv_id"),
            pmid=d.get("pmid"),
            external_ids=dict(d.get("external_ids") or {}),
            subjects=list(d.get("subjects") or []),
            subject_evidence=list(d.get("subject_evidence") or []),
            work_type=d.get("work_type") or "unknown",
            source_ranks={str(k): int(v) for k, v in (d.get("source_ranks") or {}).items()},
            url_pdf=d.get("url_pdf"),
            url_landing=d.get("url_landing"),
            citation_count=d.get("citation_count"),
            open_access=d.get("open_access"),
            full_text=bool(d.get("full_text")),
            n_sources=int(d.get("n_sources") or 1),
            score=float(d.get("score") or 0.0),
            score_breakdown=dict(d.get("score_breakdown") or {}),
        )

    def display_id(self) -> str:
        return self.doi or self.arxiv_id or self.pmid or self.canonical_key()
