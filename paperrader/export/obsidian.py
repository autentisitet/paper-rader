# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Obsidian integration: write literature notes into a vault."""

from __future__ import annotations

import json
import re
import shutil
from datetime import date
from pathlib import Path
from typing import Any

from ..domain.config import Config
from ..domain.markdown_safe import safe_line, safe_link, safe_text
from ..domain.models import Paper, safe_filename_stem, slugify


def _yaml_scalar(v: Any) -> str:
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, (int, float)):
        return str(v)
    s = str(v)
    special = set(':#"\'{}[],&*!|>%@`')
    if (
        s == ""
        or s != s.strip()
        or any(ch in s for ch in special)
        or s.lower() in ("true", "false", "null", "yes", "no", "~")
        or s[0] in "-?"
        or any(ch in s for ch in "\r\n\t")
    ):
        return json.dumps(s, ensure_ascii=False)
    return s


def note_filename(p: Paper) -> str:
    base = slugify(p.title) if p.title else p.display_id().replace("/", "_")
    return f"{base}.md"


def _unique_path(folder: Path, filename: str) -> Path:
    dest = folder / filename
    if not dest.exists():
        return dest
    stem, ext = filename.rsplit(".", 1)
    i = 2
    while True:
        candidate = folder / f"{stem}-{i}.{ext}"
        if not candidate.exists():
            return candidate
        i += 1


def render_note(
    p: Paper,
    *,
    now_year: int | None = None,
    local: dict[str, Any] | None = None,
    assets: dict[str, str] | None = None,
) -> str:
    now_year = now_year or date.today().year
    local = local or {}
    assets = assets or {}
    authors = [a for a in p.authors if a]

    front: list[str] = ["---"]
    front.append(f"title: {_yaml_scalar(p.title)}")
    if authors:
        front.append("authors:")
        for a in authors:
            front.append(f"  - {_yaml_scalar(a)}")
    if p.year:
        front.append(f"year: {p.year}")
    if p.venue:
        front.append(f"venue: {_yaml_scalar(p.venue)}")
    if p.doi:
        front.append(f"doi: {_yaml_scalar(p.doi)}")
    if p.arxiv_id:
        front.append(f"arxiv: {_yaml_scalar(p.arxiv_id)}")
    if p.pmid:
        front.append(f"pmid: {_yaml_scalar(p.pmid)}")
    front.append(f"source: {_yaml_scalar(p.source)}")
    front.append("tags:")
    front.append("  - paperrader")
    front.append(f"  - {_yaml_scalar(p.source)}")
    if p.citation_count is not None:
        front.append(f"citation_count: {p.citation_count}")
    if p.open_access is not None:
        front.append(f"open_access: {'true' if p.open_access else 'false'}")
    front.append(f"score: {p.score}")
    front.append(f"created: {date.today().isoformat()}")
    front.append("---")

    body: list[str] = ["", f"# {safe_line(p.title)}", ""]

    links = []
    if p.url_pdf:
        links.append(safe_link("PDF", p.url_pdf))
    if p.url_landing:
        links.append(safe_link("landing", p.url_landing))
    links_str = " · ".join(link for link in links if link) or "—"

    cites = p.citation_count if p.citation_count is not None else "—"
    breakdown = ", ".join(f"{k}={v:g}" for k, v in p.score_breakdown.items())
    body += [
        "> [!info] Metadata",
        f"> **Authors:** {safe_line(', '.join(authors)) if authors else '—'}",
        f"> **Venue / Year:** {safe_line(p.venue) if p.venue else '—'} · {p.year or '—'}",
        f"> **Citations:** {cites}",
        f"> **Sources:** {safe_line(p.source)}",
        f"> **Score:** {p.score:.1f} ({breakdown})",
        f"> **Links:** {links_str}",
        "",
    ]

    body += ["## Abstract", "", safe_text(p.abstract) if p.abstract else "*No abstract.*", ""]

    if p.score_breakdown:
        body += ["## Score breakdown", "", "| signal | value |", "|---|---|"]
        for k, v in p.score_breakdown.items():
            body.append(f"| {k} | {v:g} |")
        body.append("")

    pdf_embed = assets.get("pdf")
    text_link = assets.get("text")
    if pdf_embed or text_link or local.get("pdf_path") or local.get("text_path"):
        body += ["## Local files", ""]
        if pdf_embed:
            body.append(f"- PDF: ![[{pdf_embed}]]")
        elif local.get("pdf_path"):
            body.append(f"- PDF: {safe_line(str(local['pdf_path']))}")
        if text_link:
            body.append(f"- Text: [[{text_link}]]")
        elif local.get("text_path"):
            body.append(f"- Text: {safe_line(str(local['text_path']))}")
        body.append("")

    body += ["## Notes", "", ""]
    return "\n".join(front + body)


def export_notes(
    entries: list[tuple[Paper, dict[str, Any]]],
    config: Config,
    *,
    folder: str | None = None,
) -> list[Path]:
    """Write one Markdown note per paper into the Obsidian vault."""
    if not config.obsidian_vault:
        raise ValueError("OBSIDIAN_VAULT is not set — point it at your vault root")
    folder_name = folder or config.obsidian_folder
    if any(char in folder_name for char in "[]|\\\r\n"):
        raise ValueError("Obsidian folder contains unsafe link characters")
    vault = Path(config.obsidian_vault).expanduser().resolve()
    target = (vault / folder_name).resolve()
    if not target.is_relative_to(vault) or target == vault:
        raise ValueError("Obsidian folder must be a subdirectory of the vault")
    target.mkdir(parents=True, exist_ok=True)
    assets_dir = target / "assets"
    written: list[Path] = []
    for p, d in entries:
        assets: dict[str, str] = {}
        if d.get("pdf_path"):
            name = _copy_asset(d["pdf_path"], assets_dir)
            if name:
                assets["pdf"] = f"{folder_name}/assets/{name}"
        if d.get("text_path"):
            name = _copy_asset(d["text_path"], assets_dir)
            if name:
                assets["text"] = f"{folder_name}/assets/{name}"
        dest = _unique_path(target, note_filename(p))
        dest.write_text(render_note(p, local=d, assets=assets), encoding="utf-8")
        written.append(dest)
    return written


def _copy_asset(src: str, assets_dir: Path) -> str:
    """Copy a local file into the vault's assets/ subfolder; return its filename."""
    src_path = Path(src)
    if not src_path.is_file():
        return ""
    assets_dir.mkdir(parents=True, exist_ok=True)
    name = safe_filename_stem(re.sub(r"[^\w.\-]+", "_", src_path.name))
    shutil.copy2(src_path, assets_dir / name)
    return name
