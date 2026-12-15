# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""SQLite-backed topic registry: the single source of truth for tracked topics."""

from __future__ import annotations

import json
import re
import sqlite3
import tomllib
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from ..track.config import Topic, TrackConfigError, parse_topics
from .state import utcnow

_SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER NOT NULL
);
INSERT OR IGNORE INTO schema_version (version) VALUES (1);

CREATE TABLE IF NOT EXISTS topics (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    parent_id TEXT REFERENCES topics(id) ON DELETE CASCADE,
    enabled INTEGER NOT NULL DEFAULT 0,
    fields TEXT NOT NULL DEFAULT '[]',
    sources TEXT NOT NULL DEFAULT '[]',
    any_terms TEXT NOT NULL DEFAULT '[]',
    all_terms TEXT NOT NULL DEFAULT '[]',
    exclude_terms TEXT NOT NULL DEFAULT '[]',
    arxiv_categories TEXT NOT NULL DEFAULT '[]',
    venues TEXT NOT NULL DEFAULT '[]',
    openalex_filters TEXT NOT NULL DEFAULT '[]',
    lookback_days INTEGER NOT NULL DEFAULT 3,
    max_results INTEGER,
    min_match REAL NOT NULL DEFAULT 1.0,
    zotero_collection TEXT,
    zotero_tags TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_topics_parent ON topics(parent_id);

CREATE TABLE IF NOT EXISTS topic_aliases (
    alias_key TEXT PRIMARY KEY,
    alias_name TEXT NOT NULL,
    topic_id TEXT NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_topic_aliases_topic ON topic_aliases(topic_id);
"""

_JSON_COLS = {
    "fields",
    "sources",
    "any_terms",
    "all_terms",
    "exclude_terms",
    "arxiv_categories",
    "venues",
    "openalex_filters",
    "zotero_tags",
}


def normalize_topic_name(name: str) -> str:
    """Deterministic topic name normalization (NFKC + casefold + punctuation/space collapse)."""
    name = unicodedata.normalize("NFKC", name or "")
    name = name.casefold()
    name = re.sub(r"[^\w]+", " ", name)
    return " ".join(name.split())


def _loads(value: str) -> list[str]:
    try:
        out = json.loads(value or "[]")
    except (TypeError, ValueError):
        return []
    return out if isinstance(out, list) else []


class TopicStore:
    """CRUD for the topic tree, stored in the same SQLite file as track state."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def count(self) -> int:
        with self._connect() as conn:
            return int(conn.execute("SELECT COUNT(*) AS n FROM topics").fetchone()["n"])

    def add(self, topic: Topic) -> None:
        if topic.parent and self.get(topic.parent) is None:
            raise TrackConfigError(f"parent topic '{topic.parent}' does not exist")
        name_key = normalize_topic_name(topic.name)
        if name_key:
            for existing in self.list_all():
                if existing.id != topic.id and normalize_topic_name(existing.name) == name_key:
                    raise TrackConfigError(
                        f"topic '{topic.name}' conflicts with existing topic '{existing.name}'"
                    )
            resolved = self.resolve_name(topic.name)
            if resolved is not None and resolved != topic.id:
                raise TrackConfigError(
                    f"topic '{topic.name}' conflicts with alias for topic '{resolved}'"
                )
        now = utcnow().isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO topics (
                    id, name, parent_id, enabled, fields, sources, any_terms, all_terms,
                    exclude_terms, arxiv_categories, venues, openalex_filters,
                    lookback_days, max_results, min_match, zotero_collection, zotero_tags,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    topic.id,
                    topic.name,
                    topic.parent or None,
                    1 if topic.enabled else 0,
                    json.dumps(topic.fields, ensure_ascii=False),
                    json.dumps(topic.sources, ensure_ascii=False),
                    json.dumps(topic.any, ensure_ascii=False),
                    json.dumps(topic.all, ensure_ascii=False),
                    json.dumps(topic.exclude, ensure_ascii=False),
                    json.dumps(topic.arxiv_categories, ensure_ascii=False),
                    json.dumps(topic.venues, ensure_ascii=False),
                    json.dumps(topic.openalex_filters, ensure_ascii=False),
                    topic.lookback_days,
                    topic.max_results,
                    topic.min_match,
                    topic.zotero_collection,
                    json.dumps(topic.zotero_tags, ensure_ascii=False),
                    now,
                    now,
                ),
            )

    def remove(self, topic_id: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM topics WHERE id = ?", (topic_id,))

    def get(self, topic_id: str) -> Topic | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM topics WHERE id = ?", (topic_id,)).fetchone()
        return self._row_to_topic(row) if row else None

    def list_all(self) -> list[Topic]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM topics ORDER BY id").fetchall()
        return [self._row_to_topic(r) for r in rows]

    def resolve_name(self, name_or_id: str) -> str | None:
        """Resolve a topic id, exact name, normalized name, or explicit alias to topic_id."""
        if self.get(name_or_id) is not None:
            return name_or_id
        key = normalize_topic_name(name_or_id)
        if not key:
            return None
        with self._connect() as conn:
            row = conn.execute(
                "SELECT topic_id FROM topic_aliases WHERE alias_key = ?", (key,)
            ).fetchone()
            if row is not None:
                return str(row["topic_id"])
        for existing in self.list_all():
            if normalize_topic_name(existing.name) == key:
                return existing.id
        return None

    def add_alias(self, topic_id: str, alias: str) -> None:
        if self.get(topic_id) is None:
            raise TrackConfigError(f"topic '{topic_id}' does not exist")
        key = normalize_topic_name(alias)
        if not key:
            raise TrackConfigError(f"invalid alias '{alias}'")
        for existing in self.list_all():
            if normalize_topic_name(existing.name) == key:
                raise TrackConfigError(
                    f"alias '{alias}' conflicts with existing topic '{existing.name}'"
                )
        now = utcnow().isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO topic_aliases (alias_key, alias_name, topic_id, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(alias_key) DO UPDATE SET
                    alias_name = excluded.alias_name,
                    topic_id = excluded.topic_id
                """,
                (key, alias.strip(), topic_id, now),
            )

    def remove_alias(self, alias: str) -> bool:
        key = normalize_topic_name(alias)
        if not key:
            return False
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM topic_aliases WHERE alias_key = ?", (key,))
            return cur.rowcount > 0

    def list_aliases(self, topic_id: str | None = None) -> list[tuple[str, str]]:
        with self._connect() as conn:
            if topic_id is None:
                rows = conn.execute(
                    "SELECT alias_name, topic_id FROM topic_aliases ORDER BY alias_name"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT alias_name, topic_id FROM topic_aliases WHERE topic_id = ? ORDER BY alias_name",
                    (topic_id,),
                ).fetchall()
        return [(str(r["alias_name"]), str(r["topic_id"])) for r in rows]

    def set_enabled(self, topic_id: str, enabled: bool) -> None:
        if self.get(topic_id) is None:
            raise TrackConfigError(f"unknown topic '{topic_id}'")
        with self._connect() as conn:
            conn.execute(
                "UPDATE topics SET enabled = ?, updated_at = ? WHERE id = ?",
                (1 if enabled else 0, utcnow().isoformat(), topic_id),
            )

    def update(self, topic_id: str, changes: dict[str, object]) -> None:
        if self.get(topic_id) is None:
            raise TrackConfigError(f"unknown topic '{topic_id}'")
        allowed = {
            "name",
            "parent_id",
            "enabled",
            "fields",
            "sources",
            "any_terms",
            "all_terms",
            "exclude_terms",
            "arxiv_categories",
            "venues",
            "openalex_filters",
            "lookback_days",
            "max_results",
            "min_match",
            "zotero_collection",
            "zotero_tags",
        }
        bad = set(changes) - allowed
        if bad:
            raise TrackConfigError(f"unknown topic fields: {', '.join(sorted(bad))}")
        if "parent_id" in changes and changes["parent_id"]:
            parent = str(changes["parent_id"])
            if parent == topic_id or self.get(parent) is None:
                raise TrackConfigError(f"invalid parent '{parent}'")
        sets: list[str] = []
        values: list[object] = []
        for key, value in changes.items():
            sets.append(f"{key} = ?")
            if key in _JSON_COLS:
                values.append(json.dumps(value if isinstance(value, list) else [], ensure_ascii=False))
            elif key == "enabled":
                values.append(1 if value else 0)
            elif key == "parent_id":
                values.append(value or None)
            else:
                values.append(value)
        sets.append("updated_at = ?")
        values.append(utcnow().isoformat())
        values.append(topic_id)
        with self._connect() as conn:
            conn.execute(f"UPDATE topics SET {', '.join(sets)} WHERE id = ?", values)

    def tree(self) -> list[tuple[int, Topic]]:
        topics = {t.id: t for t in self.list_all()}
        depth_cache: dict[str, int] = {}

        def depth(t: Topic) -> int:
            if t.id in depth_cache:
                return depth_cache[t.id]
            seen: set[str] = set()
            cur = t
            d = 0
            while cur.parent and cur.parent in topics and cur.parent not in seen:
                seen.add(cur.id)
                d += 1
                cur = topics[cur.parent]
            depth_cache[t.id] = d
            return d

        return [(depth(t), t) for t in topics.values()]

    def import_toml(self, path: Path) -> int:
        with path.open("rb") as f:
            data = tomllib.load(f)
        topics, _ = parse_topics(data)
        for t in topics:
            if self.get(t.id) is None:
                self.add(t)
        return len(topics)

    def apply_file(self, path: Path) -> tuple[int, int]:
        """Upsert every topic in a TOML file; the DB remains the source of truth."""
        with path.open("rb") as f:
            data = tomllib.load(f)
        topics, _ = parse_topics(data)
        added = updated = 0
        for t in topics:
            if self.get(t.id) is None:
                self.add(t)
                added += 1
            else:
                self.update(t.id, self._topic_changes(t))
                updated += 1
        return added, updated

    @staticmethod
    def _topic_changes(t: Topic) -> dict[str, object]:
        return {
            "name": t.name,
            "parent_id": t.parent or None,
            "enabled": t.enabled,
            "fields": t.fields,
            "sources": t.sources,
            "any_terms": t.any,
            "all_terms": t.all,
            "exclude_terms": t.exclude,
            "arxiv_categories": t.arxiv_categories,
            "venues": t.venues,
            "openalex_filters": t.openalex_filters,
            "lookback_days": t.lookback_days,
            "max_results": t.max_results,
            "min_match": t.min_match,
            "zotero_collection": t.zotero_collection,
            "zotero_tags": t.zotero_tags,
        }

    @staticmethod
    def _row_to_topic(row: sqlite3.Row) -> Topic:
        return Topic(
            id=row["id"],
            name=row["name"],
            parent=row["parent_id"] or "",
            enabled=bool(row["enabled"]),
            fields=_loads(row["fields"]),
            sources=_loads(row["sources"]),
            any=_loads(row["any_terms"]),
            all=_loads(row["all_terms"]),
            exclude=_loads(row["exclude_terms"]),
            arxiv_categories=_loads(row["arxiv_categories"]),
            venues=_loads(row["venues"]),
            openalex_filters=_loads(row["openalex_filters"]),
            lookback_days=int(row["lookback_days"]),
            max_results=int(row["max_results"]) if row["max_results"] is not None else None,
            min_match=float(row["min_match"]),
            zotero_collection=row["zotero_collection"],
            zotero_tags=_loads(row["zotero_tags"]),
        )
