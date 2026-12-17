# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Command-line interface."""

from __future__ import annotations

import argparse
import asyncio
import json
import sqlite3
import sys
from contextlib import contextmanager
from importlib import resources
from pathlib import Path

import httpx

from .. import __version__, components
from ..application import background, verify
from ..application.pipeline import AllSourcesFailedError, run_research
from ..application.updates import check_for_update
from ..clients.download import download_pdf
from ..domain.config import Config, normalize_proxy_env
from ..domain.models import safe_filename_stem
from ..domain.subjects import normalize_subject
from ..export.obsidian import export_notes
from ..export.report import print_summary
from ..export.zotero import (
    ZoteroClient,
    ZoteroError,
    export_papers,
    import_from_zotero,
)
from ..parsing.pdf import extract_text, pdf_text_available
from ..sources import ALL_SOURCES
from ..storage.backup import backup_library, library_access, restore_library
from ..storage.library import Store
from ..track.config import TrackConfigError
from .exit_codes import render_exit_codes
from .stdio import configure_stdio


def _parse_sources(value: str | None) -> tuple[str, ...] | None:
    if not value:
        return None
    names = tuple(n.strip() for n in value.split(",") if n.strip())
    invalid = [n for n in names if n not in ALL_SOURCES]
    if invalid:
        raise argparse.ArgumentTypeError(f"unknown source(s): {', '.join(invalid)}")
    return names


def _parse_subjects(value: str | None) -> tuple[str, ...] | None:
    if not value:
        return None
    subjects = tuple(normalize_subject(item) for item in value.split(",") if normalize_subject(item))
    return subjects or None


def _resolve(store: Store, paper_id: str):
    found = store.get(paper_id)
    if found is not None:
        return found
    for p, d in store.list_papers(None, 10000):
        if p.display_id() == paper_id or p.canonical_key() == paper_id:
            return p, d
    return None


def _build_parser() -> argparse.ArgumentParser:
    prog = Path(sys.argv[0]).stem or "paperrader"
    if prog not in ("paperrader", "rader"):
        prog = "paperrader"
    parser = argparse.ArgumentParser(
        prog=prog,
        description="Local research workflow CLI: fetch and rank high-quality academic papers.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("exit-codes", help="show CLI exit status codes and conventions")
    p_backup = sub.add_parser("backup", help="create a verified local library backup")
    p_backup.add_argument("destination", type=Path)
    p_restore = sub.add_parser("restore", help="restore a verified backup to a new library")
    p_restore.add_argument("source", type=Path)
    p_restore.add_argument("destination", type=Path)
    p_update = sub.add_parser("check-update", help="check GitHub Releases for a newer version")
    p_update.add_argument("--json", action="store_true", help="print the release check as JSON")

    p_search = sub.add_parser("search", help="search a research topic across academic sources")
    p_search.add_argument("query")
    p_search.add_argument("--limit", type=int, default=10, help="results per source (default 10)")
    p_search.add_argument("--download", type=int, default=0, metavar="N",
                          help="download PDFs for the top N results")
    p_search.add_argument("--sources", type=_parse_sources, default=None,
                          help=f"comma-separated subset of: {', '.join(ALL_SOURCES)}")
    p_search.add_argument(
        "--subject",
        type=_parse_subjects,
        default=None,
        help="comma-separated canonical subjects, e.g. computer-science,medicine",
    )
    p_search.add_argument("--obsidian", action="store_true",
                          help="also write the top results as Obsidian notes")

    p_verify = sub.add_parser("verify", help="check an exact paper title or DOI against academic sources")
    p_verify.add_argument("reference", help="paper title, DOI, or 'Title | DOI'")
    p_verify.add_argument("--sources", type=_parse_sources, default=None)

    p_background = sub.add_parser("background", help="look up encyclopedia context, not research papers")
    p_background.add_argument("query")
    p_background.add_argument("--language", choices=("en", "zh"), default="en")

    p_components = sub.add_parser("components", help="manage optional components (e.g. PDF full-text extraction)")
    csub = p_components.add_subparsers(dest="components_command", required=True)
    csub.add_parser("status", help="show installed optional components")
    c_install = csub.add_parser("install", help="install an optional component")
    c_install.add_argument("component", choices=sorted(components.COMPONENTS), help="component to install")
    c_uninstall = csub.add_parser("uninstall", help="remove an optional component")
    c_uninstall.add_argument("component", choices=sorted(components.COMPONENTS), help="component to remove")

    p_lib = sub.add_parser("library", help="list the local paper library")
    p_lib.add_argument("--query", default=None, help="filter by title/abstract substring")
    p_lib.add_argument("--limit", type=int, default=50)

    p_show = sub.add_parser("show", help="show a single stored paper")
    p_show.add_argument("paper_id")

    p_fetch = sub.add_parser("fetch", help="download the PDF for a stored paper")
    p_fetch.add_argument("paper_id")

    p_zot = sub.add_parser("zotero", help="Zotero integration (local read, web write)")
    zsub = p_zot.add_subparsers(dest="zotero_command", required=True)
    zsub.add_parser("status", help="check local API and web API configuration")
    z_search = zsub.add_parser("search", help="search the local Zotero library")
    z_search.add_argument("query")
    z_search.add_argument("--limit", type=int, default=25)
    z_export = zsub.add_parser("export", help="push stored paper(s) into Zotero")
    z_export.add_argument("paper_id", help="a paper id, or 'all'")
    z_export.add_argument("--collection", default=None, help="target Zotero collection key")
    z_import = zsub.add_parser("import", help="read matching items from local Zotero")
    z_import.add_argument("query")
    z_import.add_argument("--limit", type=int, default=25)
    z_import.add_argument("--store", action="store_true",
                          help="also save the items into the paperrader library")

    p_obs = sub.add_parser("obsidian", help="write literature notes into an Obsidian vault")
    osub = p_obs.add_subparsers(dest="obsidian_command", required=True)
    osub.add_parser("status", help="show vault configuration")
    o_export = osub.add_parser("export", help="write notes for stored paper(s)")
    o_export.add_argument("paper_id", help="a paper id, or 'all'")
    o_export.add_argument("--folder", default=None, help="override target subfolder")

    p_track = sub.add_parser(
        "track",
        help="scheduled topic tracking (SQLite topic registry)",
        description="Track subscribed research topics: fetch new papers from registered "
                    "platforms, match them locally, and sync hits to Zotero.",
        epilog="Model: the topic tree classifies (parent_id); enabled + terms subscribe. "
               "Platforms are registered in cli-config/sources.toml. See docs/README.md.",
    )
    p_track.add_argument(
        "--sources-file",
        default=None,
        help="platform settings file (default: ./cli-config/sources.toml, then bundled defaults)",
    )
    wsub = p_track.add_subparsers(dest="track_command", required=True)
    wsub.add_parser("init", help="create the topic registry and seed example topics")
    wsub.add_parser("check", help="show the topic tree and generated queries")
    w_run = wsub.add_parser(
        "run",
        help="fetch new papers for enabled topics",
        description="Run the fetch → dedupe → score → match pipeline for enabled topics.",
        epilog="--dry-run fetches and matches without saving state. "
               "--sync pushes new hits to Zotero afterwards. "
               "The window resumes from the last successful run (with one day of overlap).",
    )
    w_run.add_argument("--topic", action="append", default=None, help="only this topic id (repeatable)")
    w_run.add_argument("--dry-run", action="store_true", help="fetch and match without saving state")
    w_run.add_argument("--sync", action="store_true", help="push new hits to Zotero afterwards")
    w_sync = wsub.add_parser("sync", help="push pending topic hits into Zotero collections")
    w_sync.add_argument("--topic", default=None)
    w_sync.add_argument("--limit", type=int, default=None)
    wsub.add_parser("status", help="show recent runs and Zotero sync counts")

    t_topic = wsub.add_parser(
        "topic",
        help="manage the topic tree",
        description="Manage the topic tree stored in library/track.db · topics.",
        epilog="add/set/apply register nodes; enable/disable subscribe; tree shows the "
               "hierarchy. Subscribing is explicit: enabling a parent never pulls in children.",
    )
    topicsub = t_topic.add_subparsers(dest="topic_command", required=True)
    t_add = topicsub.add_parser(
        "add",
        help="register a topic node",
        description="Register a node in the topic tree (a new row in track.db · topics).",
        epilog="Example: rader track topic add cv.multimodal --name 'Multimodal Detection' "
               "--parent cv --any 'multimodal detection,cross-modal detection'. "
               "Use topic enable to subscribe and topic apply for advanced fields.",
    )
    t_add.add_argument("id")
    t_add.add_argument("--name", required=True, help="human-readable name (must be unique)")
    t_add.add_argument("--parent", default="", help="parent topic id; empty = root node")
    t_add.add_argument("--any", default="", help="comma-separated terms")
    t_add.add_argument("--all", default="", help="comma-separated required terms")
    t_add.add_argument("--exclude", default="", help="comma-separated excluded terms")

    t_set = topicsub.add_parser(
        "set",
        help="update a topic node",
        description="Update fields of an existing topic node; only the options you pass change.",
        epilog="Example: rader track topic set cv.multimodal --any 'a,b'. "
               "Use topic apply for source, schedule, platform, and Zotero fields.",
    )
    t_set.add_argument("id")
    t_set.add_argument("--name", default=None, help="rename the node")
    t_set.add_argument("--parent", default=None, help="move under another parent id")
    t_set.add_argument("--any", default=None, help="comma-separated terms")
    t_set.add_argument("--all", default=None, help="comma-separated required terms")
    t_set.add_argument("--exclude", default=None, help="comma-separated excluded terms")

    topicsub.add_parser("tree", help="show the topic tree")
    t_apply = topicsub.add_parser("apply", help="upsert topics from a TOML file")
    t_apply.add_argument("file")
    t_rm = topicsub.add_parser("rm", help="remove a topic node and its descendants")
    t_rm.add_argument("id")
    t_en = topicsub.add_parser("enable", help="subscribe to a topic")
    t_en.add_argument("id")
    t_dis = topicsub.add_parser("disable", help="unsubscribe from a topic")
    t_dis.add_argument("id")
    return parser


async def _cmd_search(args, config: Config) -> int:
    try:
        summary = await run_research(
            args.query,
            config,
            source_names=args.sources,
            limit=args.limit,
            download_top=args.download,
            subjects=args.subject,
        )
    except ValueError as exc:
        print(f"Search failed: {exc}")
        return 2
    except AllSourcesFailedError as exc:
        print(f"Search failed: {exc}")
        return 1
    final = summary["papers"]
    print_summary(final, args.query)
    print(f"\nReport: {summary['report_path']}")
    if args.download and summary["n_fetched"] and not pdf_text_available():
        print("PDFs saved, but full-text extraction is unavailable — run `paperrader components install pdf`.")
    if args.obsidian:
        store = Store(config.ensure_library() / "library.db")
        entries = []
        for p in final[: args.limit]:
            row = store.get(p.canonical_key())
            entries.append((p, row[1] if row else {}))
        try:
            paths = export_notes(entries, config)
            folder = Path(config.obsidian_vault).expanduser() / config.obsidian_folder
            print(f"Obsidian: wrote {len(paths)} notes into {folder}")
        except ValueError as e:
            print(f"Obsidian: {e}")
            return 2
    return 0


async def _cmd_verify(args, config: Config) -> int:
    try:
        result = await verify(config, [args.reference], args.sources or ())
    except ValueError as exc:
        print(f"Invalid reference: {exc}")
        return 2
    item = result["items"][0]
    print(f"Status: {item['status']}")
    if item["match"]:
        paper = item["match"]
        print(f"Title:  {paper['title']}")
        print(f"DOI:    {paper['doi'] or '—'}")
        print(f"Source: {paper['source']}")
    elif item["candidates"]:
        print("No exact match. Closest returned candidates:")
        for candidate in item["candidates"]:
            print(f"  {candidate['title']} ({candidate['source']})")
    if item["errors"]:
        print("Source failures: " + ", ".join(item["errors"]))
    if item["status"] != "matched":
        print("No match or metadata conflict is not proof that a reference is fabricated.")
    return 1 if item["status"] in ("unavailable", "conflict") else 0


async def _cmd_background(args, config: Config) -> int:
    try:
        pages = (await background(config, args.query, args.language))["pages"]
    except ValueError as exc:
        print(f"Wikipedia lookup failed: {exc}")
        return 2
    except httpx.HTTPError as exc:
        print(f"Wikipedia lookup failed: {exc}")
        return 1
    for page in pages:
        print(f"{page['title']} — {page['description'] or page['excerpt']}")
        print(f"  {page['url']}")
    if not pages:
        print("No encyclopedia pages found.")
    return 0


def _cmd_components(args, config: Config) -> int:
    if args.components_command == "status":
        for item in components.status():
            state = f"installed v{item['version']}" if item["installed"] else (
                "installable" if item["installable"] else "not installable (pip unavailable)"
            )
            print(f"{item['id']:<8} {state}")
            print(f"           {item['title']} — {item['description']}")
        return 0
    if args.components_command == "install":
        try:
            item = components.install(args.component)
        except ValueError as e:
            print(f"Install failed: {e}")
            return 2
        except RuntimeError as e:
            print(f"Install failed: {e}")
            return 1
        print(f"Installed {item['id']} v{item['version']}")
        return 0
    if args.components_command == "uninstall":
        try:
            components.uninstall(args.component)
        except ValueError as e:
            print(f"Uninstall failed: {e}")
            return 2
        except RuntimeError as e:
            print(f"Uninstall failed: {e}")
            return 1
        print(f"Uninstalled {args.component}")
        return 0
    return 2


def _cmd_library(args, config: Config) -> int:
    store = Store(config.ensure_library() / "library.db")
    rows = store.list_papers(args.query, args.limit)
    if not rows:
        print("Library is empty.")
        return 0
    for i, (p, d) in enumerate(rows, 1):
        cites = p.citation_count if p.citation_count is not None else "—"
        pdf = d.get("pdf_path") or "—"
        print(f"{i:>3}. [{p.score:>5.1f}] {p.title[:70]}")
        print(f"       {p.venue or '—'} · {p.year or '—'} · cites {cites} · {p.source}")
        print(f"       id={p.display_id()} · pdf={pdf}")
    return 0


def _cmd_show(args, config: Config) -> int:
    store = Store(config.ensure_library() / "library.db")
    found = _resolve(store, args.paper_id)
    if found is None:
        print(f"No paper with id '{args.paper_id}'.")
        return 1
    p, d = found
    print(f"Title:    {p.title}")
    print(f"Authors:  {', '.join(p.authors) if p.authors else '—'}")
    print(f"Venue:    {p.venue or '—'} ({p.year or '—'})")
    print(f"Citations:{p.citation_count if p.citation_count is not None else '—'}")
    print(f"IDs:      doi={p.doi or '—'} arxiv={p.arxiv_id or '—'} pmid={p.pmid or '—'}")
    print(f"Sources:  {p.source}  Score: {p.score}")
    print(f"Subjects: {', '.join(p.subjects) if p.subjects else '—'}")
    print(f"PDF:      {d.get('pdf_path') or 'not downloaded'}")
    print(f"Text:     {d.get('text_path') or '—'}")
    print(f"\n{p.abstract or '(no abstract)'}")
    return 0


async def _cmd_fetch(args, config: Config) -> int:
    store = Store(config.ensure_library() / "library.db")
    found = _resolve(store, args.paper_id)
    if found is None:
        print(f"No paper with id '{args.paper_id}'.")
        return 1
    p, d = found
    if d.get("pdf_path"):
        print(f"Already downloaded: {d['pdf_path']}")
        return 0
    if not p.url_pdf:
        print("No PDF URL known for this paper.")
        return 1
    safe_id = safe_filename_stem(p.display_id())
    dest = config.library_dir / "pdfs" / f"{safe_id}.pdf"
    async with httpx.AsyncClient(
        timeout=config.timeout,
        headers={"User-Agent": config.user_agent},
        follow_redirects=True,
    ) as client:
        ok = await download_pdf(
            p.url_pdf, dest, client, max_mb=config.max_pdf_mb, user_agent=config.user_agent
        )
    if not ok:
        print(f"Download failed for {p.url_pdf}")
        return 1
    text_path = None
    text = extract_text(dest)
    if text:
        txt = dest.with_suffix(".txt")
        txt.write_text(text, encoding="utf-8")
        text_path = str(txt)
    store.upsert(p, pdf_path=str(dest), text_path=text_path)
    print(f"Saved: {dest}")
    if not text and not pdf_text_available():
        print("Text extraction skipped — install the optional PDF component with `paperrader components install pdf`.")
    return 0


async def _cmd_zotero_status(args, config: Config) -> int:
    async with httpx.AsyncClient(timeout=config.timeout, follow_redirects=True) as client:
        zc = ZoteroClient(config, client)
        try:
            s = await zc.local_status()
            print(f"Local API: OK  base={s['base']}  total={s['total']}")
        except httpx.HTTPError as e:
            print(f"Local API: unavailable ({e})")
        if zc.web_ready:
            target = config.zotero_user_id or config.zotero_group_id
            print(f"Web API:   ready (target={target})")
        else:
            print("Web API:   not configured — set ZOTERO_API_KEY + "
                  "ZOTERO_USER_ID (or ZOTERO_GROUP_ID) to enable writes")
    return 0


async def _cmd_zotero_search(args, config: Config) -> int:
    async with httpx.AsyncClient(timeout=config.timeout, follow_redirects=True) as client:
        zc = ZoteroClient(config, client)
        try:
            items = await zc.local_search(args.query, args.limit)
        except httpx.HTTPError as e:
            print(f"Cannot reach the local Zotero API ({e}). Is Zotero desktop running?")
            return 1
    if not items:
        print("No matching items in the local Zotero library.")
        return 0
    for i, d in enumerate(items, 1):
        authors = ", ".join(
            c.get("name") or " ".join(x for x in (c.get("firstName"), c.get("lastName")) if x)
            for c in (d.get("creators") or [])
        )
        print(f"{i:>3}. {d.get('title', '')[:72]}")
        print(f"       {d.get('itemType')} · {d.get('date', '—')} · {d.get('DOI') or '—'}")
        print(f"       {authors[:80]}")
    return 0


async def _cmd_zotero_export(args, config: Config) -> int:
    if args.collection:
        config.zotero_collection = args.collection
    store = Store(config.ensure_library() / "library.db")
    if args.paper_id == "all":
        rows = store.list_papers(None, 100000)
    else:
        found = _resolve(store, args.paper_id)
        rows = [found] if found else []
    if not rows:
        print("Nothing to export (no matching stored paper).")
        return 1
    async with httpx.AsyncClient(timeout=config.timeout, follow_redirects=True) as client:
        zc = ZoteroClient(config, client)
        if not zc.web_ready:
            print("Zotero write requires the Web API credentials:")
            print("  1. create a key at https://www.zotero.org/settings/keys")
            print("  2. set ZOTERO_API_KEY and ZOTERO_USER_ID (from the same page)")
            print("Local read-only search still works: paperrader zotero search <q>")
            return 2
        try:
            result = await export_papers([(p, d.get("pdf_path")) for p, d in rows], config, client)
        except Exception as e:  # noqa: BLE001 — surface any failure clearly
            print(f"Export failed: {e}")
            return 1
    print(f"Created: {len(result['created'])}  Skipped: {len(result['skipped'])}  Failed: {len(result['failed'])}")
    for pid, key in result["created"]:
        print(f"  + {pid} -> {key}")
    for pid, why in result["skipped"]:
        print(f"  = {pid} skipped ({why})")
    for pid, why in result["failed"]:
        print(f"  ! {pid} failed ({why})")
    return 0


async def _cmd_zotero_import(args, config: Config) -> int:
    async with httpx.AsyncClient(timeout=config.timeout, follow_redirects=True) as client:
        try:
            papers = await import_from_zotero(args.query, config, client, args.limit)
        except httpx.HTTPError as e:
            print(f"Cannot reach the local Zotero API ({e}). Is Zotero desktop running?")
            return 1
    if not papers:
        print("No matching items in the local Zotero library.")
        return 0
    for i, p in enumerate(papers, 1):
        authors = ", ".join(p.authors[:6])
        print(f"{i:>3}. {p.title[:72]}")
        print(f"       {p.venue or '—'} · {p.year or '—'} · {p.doi or '—'}")
        print(f"       {authors[:80]}")
    if args.store:
        store = Store(config.ensure_library() / "library.db")
        for p in papers:
            store.upsert(p)
        print(f"\nSaved {len(papers)} items into the paperrader library.")
    return 0


def _cmd_obsidian_status(args, config: Config) -> int:
    if config.obsidian_vault:
        vault = Path(config.obsidian_vault).expanduser()
        print(f"Vault:   {vault} (exists={vault.is_dir()})")
        print(f"Folder:  {config.obsidian_folder}")
    else:
        print("OBSIDIAN_VAULT is not set — point it at your vault root in .env.")
    return 0


def _cmd_obsidian_export(args, config: Config) -> int:
    store = Store(config.ensure_library() / "library.db")
    if args.paper_id == "all":
        rows = store.list_papers(None, 100000)
    else:
        found = _resolve(store, args.paper_id)
        rows = [found] if found else []
    if not rows:
        print("Nothing to export (no matching stored paper).")
        return 1
    try:
        paths = export_notes([(p, d) for p, d in rows], config, folder=args.folder)
    except ValueError as e:
        print(f"Error: {e}")
        return 2
    print(f"Wrote {len(paths)} notes:")
    for pth in paths:
        print(f"  {pth}")
    return 0


def _track_db(config: Config) -> Path:
    return config.ensure_library() / "track.db"


@contextmanager
def _resolve_track_config(name: str):
    """Prefer a cwd override (cli-config/, then legacy config/), then bundled data."""
    for directory in ("cli-config", "config"):
        local = Path(directory) / name
        if local.is_file():
            yield local
            return
    with resources.as_file(resources.files("paperrader").joinpath("config", name)) as path:
        yield path


def _topic_store(config: Config):
    from ..storage.topics import TopicStore

    return TopicStore(_track_db(config))


def _track_config(args, config: Config):
    from ..track.config import TrackConfig, TrackDefaults, load_sources

    if args.sources_file:
        sources = load_sources(Path(args.sources_file))
    else:
        with _resolve_track_config("sources.toml") as path:
            sources = load_sources(path)
    return TrackConfig(
        sources=sources,
        topics=_topic_store(config).list_all(),
        defaults=TrackDefaults(),
    )


def _cmd_track_init(args, config: Config) -> int:
    from ..storage.state import TrackState

    store = _topic_store(config)
    TrackState(_track_db(config))  # ensure run/hit tables exist too
    if store.count() > 0:
        print("Topic registry already exists; keeping current topics.")
        return 0
    with _resolve_track_config("topics.example.toml") as example:
        n = store.import_toml(example)
        source = str(example)
    print(f"Seeded {n} topics from {source}")
    print("Manage with: paperrader track topic add|rm|tree|enable|disable|set")
    return 0


def _cmd_track_check(args, config: Config) -> int:
    from datetime import timedelta

    from ..storage.state import utcnow
    from ..track.query import arxiv_query, dblp_queries, openalex_filter, openalex_search

    wc = _track_config(args, config)
    now = utcnow()
    print("Sources: " + ", ".join(f"{n}{'' if s.enabled else ' (disabled)'}" for n, s in wc.sources.items()))
    print("\nTopic tree (✓ = subscribed):")
    for depth, t in _topic_store(config).tree():
        mark = "✓" if t.enabled else " "
        print(f"  {'  ' * depth}[{mark}] {t.id}  ({t.name})")

    print("\nGenerated queries:")
    for t in wc.topics:
        if not t.enabled or not (t.any or t.all):
            continue
        start = now - timedelta(days=t.lookback_days)
        print(f"\n[{t.id}] {t.name} -> Zotero '{t.zotero_collection}'")
        if "arxiv" in t.sources:
            print(f"  arxiv:    {arxiv_query(t, start, now)}")
        if "openalex" in t.sources:
            print(f"  openalex: search={openalex_search(t)}")
            print(f"            filter={openalex_filter(t, start, now)}")
        if "dblp" in t.sources:
            n = len(dblp_queries(t, sorted({start.year, now.year})))
            print(f"  dblp:     {n} queries, venues={t.venues or 'any'}")
    return 0


async def _cmd_track_run(args, config: Config) -> int:
    from ..track.runner import run_track

    wc = _track_config(args, config)
    results = await run_track(wc, config, topic_ids=args.topic, dry_run=args.dry_run)
    failed = False
    for r in results:
        s, e = r.window
        print(f"[{r.topic_id}] {s:%Y-%m-%d %H:%M} → {e:%Y-%m-%d %H:%M} UTC: "
              f"fetched {r.n_fetched}, new {len(r.new)}")
        for name, err in r.errors.items():
            failed = True
            print(f"  ! {name}: {err}")
        for p in r.new[:20]:
            print(f"  + [{p.score:>5.1f}] {p.title[:90]}  ({p.display_id()})")
        if len(r.new) > 20:
            print(f"  … {len(r.new) - 20} more")
    if args.sync and not args.dry_run:
        rc = await _print_sync(wc, config, None, None)
        failed = failed or rc != 0
    return 1 if failed else 0


async def _print_sync(wc, config: Config, topic: str | None, limit: int | None) -> int:
    from ..track.runner import sync_zotero

    try:
        res = await sync_zotero(wc, config, topic_id=topic, limit=limit)
    except ZoteroError as e:
        print(f"Zotero sync skipped: {e}")
        return 1
    print(f"Zotero: created {len(res.created)}, linked {len(res.linked)}, failed {len(res.failed)}")
    for pid, why in res.failed:
        print(f"  ! {pid}: {why}")
    return 1 if res.failed else 0


def _csv(value: str | None) -> list[str]:
    return [x.strip() for x in (value or "").split(",") if x.strip()]


def _cmd_topic_add(args, config: Config) -> int:
    from ..track.config import Topic

    store = _topic_store(config)
    topic = Topic(
        id=args.id,
        name=args.name,
        parent=args.parent or "",
        enabled=False,
        any=_csv(args.any),
        all=_csv(args.all),
        exclude=_csv(args.exclude),
        zotero_collection=f"PaperRadar/{args.name}",
    )
    store.add(topic)
    print(f"Added topic '{topic.id}'")
    return 0


def _cmd_topic_rm(args, config: Config) -> int:
    _topic_store(config).remove(args.id)
    print(f"Removed topic '{args.id}' and its descendants")
    return 0


def _cmd_topic_tree(args, config: Config) -> int:
    for depth, t in _topic_store(config).tree():
        mark = "✓" if t.enabled else " "
        print(f"{'  ' * depth}[{mark}] {t.id}  ({t.name})")
    return 0


def _cmd_topic_apply(args, config: Config) -> int:
    added, updated = _topic_store(config).apply_file(Path(args.file))
    print(f"Applied {Path(args.file)}: added {added}, updated {updated}")
    return 0


def _cmd_topic_enable(args, config: Config) -> int:
    _topic_store(config).set_enabled(args.id, True)
    print(f"Subscribed to '{args.id}'")
    return 0


def _cmd_topic_disable(args, config: Config) -> int:
    _topic_store(config).set_enabled(args.id, False)
    print(f"Unsubscribed from '{args.id}'")
    return 0


def _cmd_topic_set(args, config: Config) -> int:
    changes: dict[str, object] = {}
    if args.name is not None:
        changes["name"] = args.name
    if args.parent is not None:
        changes["parent_id"] = args.parent
    if args.any is not None:
        changes["any_terms"] = _csv(args.any)
    if args.all is not None:
        changes["all_terms"] = _csv(args.all)
    if args.exclude is not None:
        changes["exclude_terms"] = _csv(args.exclude)
    _topic_store(config).update(args.id, changes)
    print(f"Updated topic '{args.id}'")
    return 0


def _cmd_track_status(args, config: Config) -> int:
    from ..storage.state import TrackState

    state = TrackState(config.ensure_library() / "track.db")
    for topic, counts in sorted(state.hit_counts().items()):
        print(f"{topic}: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    print("\nRecent runs:")
    for r in state.recent_runs():
        print(f"  #{r['id']} {r['topic_id']} {r['status']} {r['window_end'][:16]} "
              f"fetched={r['n_fetched']} new={r['n_new']} {r['errors'][:80]}")
    return 0


def _cmd_exit_codes() -> int:
    print(render_exit_codes())
    return 0


async def _cmd_check_update(args, config: Config) -> int:
    try:
        info = await check_for_update(config)
    except (httpx.HTTPError, ValueError) as exc:
        print(f"Update check failed: {str(exc) or type(exc).__name__}")
        return 1
    if args.json:
        print(json.dumps(info, ensure_ascii=False, sort_keys=True))
        return 0
    if info["update_available"]:
        print(f"Update available: {info['current']} -> {info['latest']}")
    else:
        print(f"paperrader {info['current']} is up to date.")
    print(f"Release: {info['url']}")
    return 0


def _dispatch(args, config: Config) -> int:
    if args.command == "search":
        return asyncio.run(_cmd_search(args, config))
    if args.command == "verify":
        return asyncio.run(_cmd_verify(args, config))
    if args.command == "background":
        return asyncio.run(_cmd_background(args, config))
    if args.command == "check-update":
        return asyncio.run(_cmd_check_update(args, config))
    if args.command == "components":
        return _cmd_components(args, config)
    if args.command == "library":
        return _cmd_library(args, config)
    if args.command == "show":
        return _cmd_show(args, config)
    if args.command == "fetch":
        return asyncio.run(_cmd_fetch(args, config))
    if args.command == "zotero":
        if args.zotero_command == "status":
            return asyncio.run(_cmd_zotero_status(args, config))
        if args.zotero_command == "search":
            return asyncio.run(_cmd_zotero_search(args, config))
        if args.zotero_command == "export":
            return asyncio.run(_cmd_zotero_export(args, config))
        if args.zotero_command == "import":
            return asyncio.run(_cmd_zotero_import(args, config))
    if args.command == "obsidian":
        if args.obsidian_command == "status":
            return _cmd_obsidian_status(args, config)
        if args.obsidian_command == "export":
            return _cmd_obsidian_export(args, config)
    if args.command == "track":
        if args.track_command == "init":
            return _cmd_track_init(args, config)
        if args.track_command == "check":
            return _cmd_track_check(args, config)
        if args.track_command == "run":
            return asyncio.run(_cmd_track_run(args, config))
        if args.track_command == "sync":
            return asyncio.run(_print_sync(_track_config(args, config), config, args.topic, args.limit))
        if args.track_command == "status":
            return _cmd_track_status(args, config)
        if args.track_command == "topic":
            if args.topic_command == "add":
                return _cmd_topic_add(args, config)
            if args.topic_command == "rm":
                return _cmd_topic_rm(args, config)
            if args.topic_command == "tree":
                return _cmd_topic_tree(args, config)
            if args.topic_command == "apply":
                return _cmd_topic_apply(args, config)
            if args.topic_command == "enable":
                return _cmd_topic_enable(args, config)
            if args.topic_command == "disable":
                return _cmd_topic_disable(args, config)
            if args.topic_command == "set":
                return _cmd_topic_set(args, config)
    print(f"Unhandled command: {args.command}", file=sys.stderr)
    return 2


def main(argv: list[str] | None = None) -> int:
    # Exit contract: 0 success, 1 generic failure, 2 CLI usage/config (argparse),
    # 130 SIGINT. Never reuse HTTP status codes or shell-reserved 126/127 for errors.
    configure_stdio()
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "exit-codes":
        return _cmd_exit_codes()
    normalize_proxy_env()
    try:
        config = Config.load()
    except ValueError as e:
        print(f"Config error: {e}")
        return 2
    try:
        if args.command == "backup":
            print(f"Backup: {backup_library(config.library_dir, args.destination)}")
            return 0
        if args.command == "restore":
            print(f"Restored: {restore_library(args.source, args.destination)}")
            return 0
        gate = args.command in ("search", "library", "show", "fetch", "track")
        writer = args.command in ("search", "fetch")
        if args.command == "track":
            writer = args.track_command in ("run", "sync", "init", "topic")
        if args.command == "zotero":
            writer = args.zotero_command == "import" and args.store
            gate = writer or args.zotero_command == "export"
        if args.command == "obsidian":
            gate = args.obsidian_command == "export"
        if gate:
            with library_access(config.library_dir, writer=writer):
                return _dispatch(args, config)
        return _dispatch(args, config)
    except TrackConfigError as e:
        print(f"Config error: {e}")
        return 2
    except OSError as e:
        print(f"I/O error: {e}")
        return 1
    except sqlite3.Error as e:
        print(f"Database error: {e}")
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
