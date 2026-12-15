# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Orchestrate scheduled topic runs and Zotero synchronisation."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import httpx

from ..domain.config import Config
from ..domain.dedupe import merge_papers
from ..domain.models import Paper
from ..domain.quality import rank_papers
from ..export.zotero import ZoteroClient, ZoteroError, paper_to_zotero_item
from ..storage.library import Store
from ..storage.state import TrackState, utcnow
from .config import Topic, TrackConfig, TrackConfigError
from .http import RateLimitedClient
from .platforms import fetch_arxiv, fetch_dblp, fetch_openalex
from .query import match_topic, venue_ok


@dataclass
class TopicRunResult:
    topic_id: str
    window: tuple[datetime, datetime]
    n_fetched: int = 0
    new: list[Paper] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)


def compute_window(
    topic: Topic, last_end: datetime | None, now: datetime, overlap_days: int
) -> tuple[datetime, datetime]:
    """Next fetch window: resume from the last success (with overlap) or look back."""
    if last_end is None:
        start = now - timedelta(days=topic.lookback_days)
    else:
        start = last_end - timedelta(days=overlap_days)
    return start, now


def _client(config: Config) -> httpx.AsyncClient:
    ua = config.user_agent
    if config.mailto:
        ua += f" (mailto:{config.mailto})"
    return httpx.AsyncClient(timeout=config.timeout, headers={"User-Agent": ua}, follow_redirects=True)


async def run_topic(
    topic: Topic,
    wc: TrackConfig,
    config: Config,
    state: TrackState,
    store: Store,
    clients: dict[str, RateLimitedClient],
    *,
    now: datetime | None = None,
    dry_run: bool = False,
) -> TopicRunResult:
    now = now or utcnow()
    start, end = compute_window(topic, state.last_success_end(topic.id), now, wc.defaults.overlap_days)
    result = TopicRunResult(topic.id, (start, end))
    run_id = None if dry_run else state.start_run(topic.id, start, end)

    sources = [s for s in topic.sources if wc.sources[s].enabled]
    tasks = []
    for name in sources:
        settings = wc.sources[name]
        http = clients[name]
        if name == "arxiv":
            tasks.append(fetch_arxiv(http, settings, topic, start, end))
        elif name == "openalex":
            tasks.append(fetch_openalex(http, settings, topic, start, end, config.mailto))
        elif name == "dblp":
            tasks.append(fetch_dblp(http, settings, topic, start, end))
    outcomes = await asyncio.gather(*tasks, return_exceptions=True)

    raw: list[Paper] = []
    for name, out in zip(sources, outcomes, strict=True):
        if isinstance(out, BaseException):
            result.errors[name] = f"{type(out).__name__}: {out}"
        else:
            if name == "dblp":
                out = [p for p in out if venue_ok(topic, p.venue)]
            raw.extend(out)
    result.n_fetched = len(raw)

    for p in rank_papers(merge_papers(raw)):
        m = match_topic(topic, p)
        if not m.ok:
            continue
        key = p.canonical_key()
        if dry_run:
            result.new.append(p)
            continue
        store.upsert(p)
        if state.add_hit(topic.id, key, m.score, m.matched):
            result.new.append(p)

    if run_id is not None:
        # A window only counts as done when every requested source answered.
        status = "ok" if not result.errors else ("partial" if len(result.errors) < len(sources) else "failed")
        errors = "; ".join(f"{k}: {v}" for k, v in result.errors.items())
        state.finish_run(run_id, status, result.n_fetched, len(result.new), errors)
    return result


async def run_track(
    wc: TrackConfig,
    config: Config,
    *,
    topic_ids: list[str] | None = None,
    dry_run: bool = False,
) -> list[TopicRunResult]:
    lib = config.ensure_library()
    state = TrackState(lib / "track.db")
    store = Store(lib / "library.db")
    if topic_ids:
        topics = [wc.topic(t) for t in topic_ids]
    else:
        topics = [t for t in wc.topics if t.enabled]
    # Container topics only organize the tree; they carry no terms and fetch nothing.
    topics = [t for t in topics if t.any or t.all]
    results: list[TopicRunResult] = []
    async with _client(config) as client:
        clients = {
            name: RateLimitedClient(client, s.rate_limit_seconds) for name, s in wc.sources.items()
        }
        # Topics run sequentially so per-source rate limits are respected globally.
        for topic in topics:
            results.append(
                await run_topic(topic, wc, config, state, store, clients, dry_run=dry_run)
            )
    return results


def zotero_tags(topic: Topic, p: Paper) -> list[str]:
    tags = ["paperrader", f"topic/{topic.id}", *topic.zotero_tags]
    tags += [f"source/{s}" for s in p.source.split("+") if s]
    return list(dict.fromkeys(tags))


@dataclass
class SyncResult:
    created: list[tuple[str, str]] = field(default_factory=list)
    linked: list[tuple[str, str]] = field(default_factory=list)
    failed: list[tuple[str, str]] = field(default_factory=list)


async def sync_zotero(
    wc: TrackConfig,
    config: Config,
    *,
    topic_id: str | None = None,
    limit: int | None = None,
) -> SyncResult:
    """Push pending topic hits into per-topic Zotero collections (idempotent)."""
    lib = config.ensure_library()
    state = TrackState(lib / "track.db")
    store = Store(lib / "library.db")
    result = SyncResult()
    pending = state.pending_hits(topic_id)
    if limit is not None:
        pending = pending[:limit]
    if not pending:
        return result

    async with _client(config) as client:
        zc = ZoteroClient(config, client)
        if not zc.web_ready:
            raise ZoteroError("Zotero Web API is not configured (ZOTERO_API_KEY + ZOTERO_USER_ID/GROUP_ID)")
        collections: dict[str, str] = {}
        for hit in pending:
            found = store.get(hit.paper_key)
            if found is None:
                state.mark_hit(hit.topic_id, hit.paper_key, "failed", "paper missing from local store")
                result.failed.append((hit.paper_key, "missing"))
                continue
            p, _ = found
            try:
                topic = wc.topic(hit.topic_id)
            except TrackConfigError:
                result.failed.append((p.display_id(), f"topic '{hit.topic_id}' no longer configured"))
                continue
            tags = zotero_tags(topic, p)
            try:
                coll = await zc.ensure_collection_path(topic.zotero_collection or topic.name, collections)
                existing = None
                known = state.zotero_key(hit.paper_key)
                if known is None:
                    existing = await zc.find_existing(p)
                if known is not None or existing is not None:
                    if existing is None:
                        r = await client.get(
                            f"https://api.zotero.org{zc._prefix()}/items/{known}",
                            headers=zc._web_headers(),
                        )
                        r.raise_for_status()
                        existing = r.json().get("data")
                    await zc.add_to_collection(existing, coll, tags)
                    state.link_zotero(hit.paper_key, existing["key"])
                    result.linked.append((p.display_id(), existing["key"]))
                else:
                    item = paper_to_zotero_item(p, coll)
                    item["tags"] = [{"tag": t} for t in tags]
                    resp = await zc.create_items([item])
                    key = zc._first_key(resp)
                    if not key:
                        raise ZoteroError(f"create failed: {resp.get('failed') or resp}")
                    if wc.defaults.attach_pdf_links and p.url_pdf:
                        await zc.create_items([_link_attachment(key, p.url_pdf)])
                    state.link_zotero(hit.paper_key, key)
                    result.created.append((p.display_id(), key))
                state.mark_hit(hit.topic_id, hit.paper_key, "synced")
            except (httpx.HTTPError, ZoteroError, KeyError) as e:
                state.mark_hit(hit.topic_id, hit.paper_key, "failed", str(e)[:500])
                result.failed.append((p.display_id(), str(e)))
    return result


def _link_attachment(parent: str, url: str) -> dict:
    """A linked-URL attachment: no file upload, no Zotero storage quota used."""
    return {
        "itemType": "attachment",
        "parentItem": parent,
        "linkMode": "linked_url",
        "title": "Full Text PDF",
        "url": url,
        "contentType": "application/pdf",
        "accessDate": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
