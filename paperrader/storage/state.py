# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""SQLite state for scheduled tracking: run windows, seen papers and Zotero sync."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS track_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id TEXT NOT NULL,
    window_start TEXT NOT NULL,
    window_end TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    n_fetched INTEGER NOT NULL DEFAULT 0,
    n_new INTEGER NOT NULL DEFAULT 0,
    errors TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_track_runs_topic ON track_runs(topic_id, status, window_end);

CREATE TABLE IF NOT EXISTS track_hits (
    topic_id TEXT NOT NULL,
    paper_key TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    match_score REAL NOT NULL,
    matched_terms TEXT NOT NULL,
    zotero_status TEXT NOT NULL DEFAULT 'pending',
    zotero_error TEXT,
    PRIMARY KEY (topic_id, paper_key)
);
CREATE INDEX IF NOT EXISTS idx_track_hits_sync ON track_hits(zotero_status);

CREATE TABLE IF NOT EXISTS zotero_links (
    paper_key TEXT PRIMARY KEY,
    zotero_key TEXT NOT NULL,
    synced_at TEXT NOT NULL
);
"""


def utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass
class PendingHit:
    topic_id: str
    paper_key: str


class TrackState:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    # ---- runs ----
    def last_success_end(self, topic_id: str) -> datetime | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT MAX(window_end) AS e FROM track_runs WHERE topic_id=? AND status='ok'",
                (topic_id,),
            ).fetchone()
        return datetime.fromisoformat(row["e"]) if row and row["e"] else None

    def start_run(self, topic_id: str, start: datetime, end: datetime) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO track_runs (topic_id, window_start, window_end, started_at, status)"
                " VALUES (?, ?, ?, ?, 'running')",
                (topic_id, start.isoformat(), end.isoformat(), utcnow().isoformat()),
            )
            return int(cur.lastrowid)

    def finish_run(self, run_id: int, status: str, n_fetched: int, n_new: int, errors: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE track_runs SET finished_at=?, status=?, n_fetched=?, n_new=?, errors=?"
                " WHERE id=?",
                (utcnow().isoformat(), status, n_fetched, n_new, errors, run_id),
            )

    def recent_runs(self, limit: int = 20) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM track_runs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    # ---- hits ----
    def add_hit(self, topic_id: str, paper_key: str, score: float, matched: list[str]) -> bool:
        """Record a topic match. Returns True when the paper is new for this topic."""
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT OR IGNORE INTO track_hits"
                " (topic_id, paper_key, first_seen, match_score, matched_terms)"
                " VALUES (?, ?, ?, ?, ?)",
                (topic_id, paper_key, utcnow().isoformat(), score, ", ".join(matched)),
            )
            return cur.rowcount == 1

    def pending_hits(self, topic_id: str | None = None, *, retry_failed: bool = True) -> list[PendingHit]:
        statuses = ("pending", "failed") if retry_failed else ("pending",)
        sql = f"SELECT topic_id, paper_key FROM track_hits WHERE zotero_status IN ({','.join('?' * len(statuses))})"
        args: list = list(statuses)
        if topic_id:
            sql += " AND topic_id=?"
            args.append(topic_id)
        sql += " ORDER BY first_seen"
        with self._connect() as conn:
            rows = conn.execute(sql, args).fetchall()
        return [PendingHit(r["topic_id"], r["paper_key"]) for r in rows]

    def mark_hit(self, topic_id: str, paper_key: str, status: str, error: str | None = None) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE track_hits SET zotero_status=?, zotero_error=? WHERE topic_id=? AND paper_key=?",
                (status, error, topic_id, paper_key),
            )

    def hit_counts(self) -> dict[str, dict[str, int]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT topic_id, zotero_status, COUNT(*) AS n FROM track_hits"
                " GROUP BY topic_id, zotero_status"
            ).fetchall()
        out: dict[str, dict[str, int]] = {}
        for r in rows:
            out.setdefault(r["topic_id"], {})[r["zotero_status"]] = r["n"]
        return out

    # ---- zotero links ----
    def zotero_key(self, paper_key: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT zotero_key FROM zotero_links WHERE paper_key=?", (paper_key,)
            ).fetchone()
        return row["zotero_key"] if row else None

    def link_zotero(self, paper_key: str, zotero_key: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO zotero_links (paper_key, zotero_key, synced_at) VALUES (?, ?, ?)"
                " ON CONFLICT(paper_key) DO UPDATE SET zotero_key=excluded.zotero_key,"
                " synced_at=excluded.synced_at",
                (paper_key, zotero_key, utcnow().isoformat()),
            )
