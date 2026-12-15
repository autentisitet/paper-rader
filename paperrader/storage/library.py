# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""SQLite-backed local paper library."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from ..domain.models import Paper

_SCHEMA = """
CREATE TABLE IF NOT EXISTS papers (
    key TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    authors TEXT NOT NULL,
    abstract TEXT NOT NULL,
    year INTEGER,
    venue TEXT NOT NULL,
    doi TEXT,
    arxiv_id TEXT,
    pmid TEXT,
    external_ids TEXT NOT NULL DEFAULT '{}',
    subjects TEXT NOT NULL DEFAULT '[]',
    subject_evidence TEXT NOT NULL DEFAULT '[]',
    work_type TEXT NOT NULL DEFAULT 'unknown',
    source_ranks TEXT NOT NULL DEFAULT '{}',
    url_pdf TEXT,
    url_landing TEXT,
    citation_count INTEGER,
    open_access INTEGER,
    full_text INTEGER NOT NULL DEFAULT 0,
    n_sources INTEGER NOT NULL DEFAULT 1,
    score REAL NOT NULL DEFAULT 0,
    score_breakdown TEXT NOT NULL,
    pdf_path TEXT,
    text_path TEXT,
    fetched_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_papers_title ON papers(title);
CREATE INDEX IF NOT EXISTS idx_papers_score ON papers(score DESC);
"""


class Store:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(papers)")}
            if "external_ids" not in cols:
                conn.execute(
                    "ALTER TABLE papers ADD COLUMN external_ids TEXT NOT NULL DEFAULT '{}'"
                )
            if "subjects" not in cols:
                conn.execute("ALTER TABLE papers ADD COLUMN subjects TEXT NOT NULL DEFAULT '[]'")
            if "subject_evidence" not in cols:
                conn.execute("ALTER TABLE papers ADD COLUMN subject_evidence TEXT NOT NULL DEFAULT '[]'")
            if "work_type" not in cols:
                conn.execute("ALTER TABLE papers ADD COLUMN work_type TEXT NOT NULL DEFAULT 'unknown'")
            if "source_ranks" not in cols:
                conn.execute("ALTER TABLE papers ADD COLUMN source_ranks TEXT NOT NULL DEFAULT '{}'")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def upsert(
        self,
        paper: Paper,
        *,
        pdf_path: str | None = None,
        text_path: str | None = None,
    ) -> None:
        key = paper.canonical_key()
        now = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT external_ids FROM papers WHERE key = ?", (key,)
            ).fetchone()
            merged_ids = dict(paper.external_ids)
            if row:
                try:
                    existing = json.loads(row["external_ids"] or "{}")
                except (TypeError, ValueError):
                    existing = {}
                merged_ids = {**existing, **merged_ids}
            conn.execute(
                """
                INSERT INTO papers (
                    key, source, title, authors, abstract, year, venue, doi, arxiv_id,
                    pmid, external_ids, subjects, subject_evidence, work_type, source_ranks,
                    url_pdf, url_landing, citation_count, open_access,
                    full_text, n_sources, score, score_breakdown, pdf_path, text_path, fetched_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    source=excluded.source,
                    title=excluded.title,
                    authors=excluded.authors,
                    abstract=excluded.abstract,
                    year=excluded.year,
                    venue=excluded.venue,
                    doi=excluded.doi,
                    arxiv_id=excluded.arxiv_id,
                    pmid=excluded.pmid,
                    external_ids=excluded.external_ids,
                    subjects=excluded.subjects,
                    subject_evidence=excluded.subject_evidence,
                    work_type=excluded.work_type,
                    source_ranks=excluded.source_ranks,
                    url_pdf=excluded.url_pdf,
                    url_landing=excluded.url_landing,
                    citation_count=excluded.citation_count,
                    open_access=excluded.open_access,
                    full_text=excluded.full_text,
                    n_sources=excluded.n_sources,
                    score=excluded.score,
                    score_breakdown=excluded.score_breakdown,
                    pdf_path=COALESCE(excluded.pdf_path, papers.pdf_path),
                    text_path=COALESCE(excluded.text_path, papers.text_path),
                    fetched_at=excluded.fetched_at
                """,
                (
                    key,
                    paper.source,
                    paper.title,
                    json.dumps(paper.authors, ensure_ascii=False),
                    paper.abstract,
                    paper.year,
                    paper.venue,
                    paper.doi,
                    paper.arxiv_id,
                    paper.pmid,
                    json.dumps(merged_ids, ensure_ascii=False),
                    json.dumps(paper.subjects, ensure_ascii=False),
                    json.dumps(paper.subject_evidence, ensure_ascii=False),
                    paper.work_type,
                    json.dumps(paper.source_ranks, ensure_ascii=False),
                    paper.url_pdf,
                    paper.url_landing,
                    paper.citation_count,
                    1 if paper.open_access else (0 if paper.open_access is False else None),
                    1 if paper.full_text else 0,
                    paper.n_sources,
                    paper.score,
                    json.dumps(paper.score_breakdown),
                    pdf_path,
                    text_path,
                    now,
                ),
            )

    def get(self, key: str) -> tuple[Paper, dict] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM papers WHERE key = ?", (key,)).fetchone()
        if row is None:
            return None
        return self._row_to_paper(row)

    def list_papers(self, query: str | None = None, limit: int = 50) -> list[tuple[Paper, dict]]:
        sql = "SELECT * FROM papers"
        args: tuple = ()
        if query:
            sql += " WHERE title LIKE ? OR abstract LIKE ?"
            like = f"%{query}%"
            args = (like, like)
        sql += " ORDER BY score DESC LIMIT ?"
        args = args + (limit,)
        with self._connect() as conn:
            rows = conn.execute(sql, args).fetchall()
        return [self._row_to_paper(r) for r in rows]

    @staticmethod
    def _row_to_paper(row: sqlite3.Row) -> tuple[Paper, dict]:
        d = dict(row)
        p = Paper(
            source=d["source"],
            title=d["title"],
            authors=json.loads(d["authors"]),
            abstract=d["abstract"],
            year=d["year"],
            venue=d["venue"],
            doi=d["doi"],
            arxiv_id=d["arxiv_id"],
            pmid=d["pmid"],
            external_ids=json.loads(d["external_ids"] or "{}"),
            subjects=json.loads(d.get("subjects") or "[]"),
            subject_evidence=json.loads(d.get("subject_evidence") or "[]"),
            work_type=d.get("work_type") or "unknown",
            source_ranks=json.loads(d.get("source_ranks") or "{}"),
            url_pdf=d["url_pdf"],
            url_landing=d["url_landing"],
            citation_count=d["citation_count"],
            open_access=d["open_access"],
            full_text=bool(d["full_text"]),
            n_sources=d["n_sources"],
            score=d["score"],
            score_breakdown=json.loads(d["score_breakdown"]),
        )
        return p, d
