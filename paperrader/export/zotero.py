# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Zotero integration.

Two channels, matching the official v3 API:
  * Local API  — keyless read of the running desktop client's library
                  (http://127.0.0.1:23119/api, Zotero 7+).
  * Web API    — writes (create items, upload attachments) against the online
                  library, requiring ZOTERO_API_KEY and a user/group ID.
"""

from __future__ import annotations

import hashlib
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from ..domain.config import Config
from ..domain.models import Paper

_ARXIV_RE = re.compile(r"arxiv:\s*([0-9]{4}\.[0-9]{4,5}|[a-z-]+/[0-9]+)", re.I)
_CONF_KEYS = (
    "conference", "proceedings", "symposium", "workshop", "colloquium",
    "acl", "emnlp", "naacl", "iclr", "icml", "neurips", "nips", "cvpr",
    "iccv", "eccv", "aaai", "ijcai", "siggraph", "chi", "www", "kdd",
    "recsys", "interspeech", "icassp",
)


class ZoteroError(RuntimeError):
    pass


def _split_name(full: str) -> tuple[str, str]:
    parts = (full or "").split()
    if len(parts) >= 2:
        return parts[-1], " ".join(parts[:-1])
    return (full or "").strip(), ""


def infer_item_type(p: Paper) -> str:
    src = p.source.lower()
    venue = (p.venue or "").lower()
    if p.arxiv_id or "arxiv" in src or "preprint" in venue:
        return "preprint"
    if any(k in venue for k in _CONF_KEYS):
        return "conferencePaper"
    if "report" in venue:
        return "report"
    if "thesis" in venue or "dissertation" in venue:
        return "thesis"
    if "poster" in venue:
        return "presentation"
    if "dataset" in venue:
        return "dataset"
    return "journalArticle"


def paper_to_zotero_item(p: Paper, collection_key: str | None = None) -> dict[str, Any]:
    creators = []
    for a in p.authors:
        last, first = _split_name(a)
        creators.append({"creatorType": "author", "firstName": first, "lastName": last})
    if not creators:
        creators = [{"creatorType": "author", "name": "Unknown"}]

    item_type = infer_item_type(p)
    item: dict[str, Any] = {
        "itemType": item_type,
        "title": p.title or "(untitled)",
        "creators": creators,
        "abstractNote": p.abstract or "",
        "url": p.url_landing or "",
        "tags": [{"tag": "paperrader"}, {"tag": p.source}],
        "extra": "",
    }
    if item_type == "preprint":
        item["repository"] = "arXiv" if p.arxiv_id else (p.venue or "")
        item["archiveID"] = p.arxiv_id or ""
    elif item_type == "conferencePaper":
        item["proceedingsTitle"] = p.venue or ""
    else:
        item["publicationTitle"] = p.venue or ""
    item["date"] = str(p.year) if p.year else ""
    if p.doi:
        item["DOI"] = p.doi
    if p.arxiv_id and item_type != "preprint":
        item["extra"] = f"arXiv: {p.arxiv_id}"
    if collection_key:
        item["collections"] = [collection_key]
    return item


def zotero_item_to_paper(data: dict[str, Any]) -> Paper:
    authors: list[str] = []
    for c in data.get("creators") or []:
        if c.get("name"):
            authors.append(c["name"])
        else:
            name = " ".join(x for x in (c.get("firstName"), c.get("lastName")) if x)
            if name:
                authors.append(name)
    arxiv_id = None
    m = _ARXIV_RE.search(data.get("extra") or "")
    if m:
        arxiv_id = m.group(1)
    year_raw = str(data.get("date") or "")
    year = int(year_raw[:4]) if year_raw[:4].isdigit() else None
    venue = (
        data.get("publicationTitle")
        or data.get("proceedingsTitle")
        or data.get("repository")
        or ""
    )
    return Paper(
        source="zotero",
        title=data.get("title") or "",
        authors=authors,
        abstract=data.get("abstractNote") or "",
        year=year,
        venue=venue,
        doi=data.get("DOI"),
        arxiv_id=arxiv_id,
        url_landing=data.get("url") or "",
    )


class ZoteroClient:
    def __init__(self, config: Config, client: httpx.AsyncClient) -> None:
        self.config = config
        self.client = client

    # ---- local read API (keyless) ----
    @property
    def local_base(self) -> str:
        return self.config.zotero_local_url.rstrip("/")

    async def local_status(self) -> dict[str, Any]:
        r = await self.client.get(f"{self.local_base}/users/0/items", params={"limit": 1})
        r.raise_for_status()
        return {
            "ok": True,
            "base": self.local_base,
            "total": r.headers.get("Total-Results"),
        }

    async def local_search(self, query: str, limit: int = 25) -> list[dict[str, Any]]:
        r = await self.client.get(
            f"{self.local_base}/users/0/items",
            params={"q": query, "limit": limit, "format": "json"},
        )
        r.raise_for_status()
        items = r.json()
        return [it.get("data", it) for it in items]

    # ---- Web API (writes) ----
    @property
    def web_ready(self) -> bool:
        return bool(self.config.zotero_api_key and (self.config.zotero_user_id or self.config.zotero_group_id))

    def _prefix(self) -> str:
        if self.config.zotero_group_id:
            return f"/groups/{self.config.zotero_group_id}"
        return f"/users/{self.config.zotero_user_id}"

    def _web_headers(self) -> dict[str, str]:
        return {
            "Zotero-API-Version": "3",
            "Zotero-API-Key": self.config.zotero_api_key or "",
        }

    async def _library_version(self) -> str:
        r = await self.client.get(
            f"https://api.zotero.org{self._prefix()}/items",
            params={"limit": 1, "format": "json"},
            headers=self._web_headers(),
        )
        r.raise_for_status()
        return r.headers.get("Last-Modified-Version", "0")

    async def create_items(self, items: list[dict[str, Any]]) -> dict[str, Any]:
        if not items:
            return {}
        version = await self._library_version()
        headers = self._web_headers()
        headers["Content-Type"] = "application/json"
        headers["If-Unmodified-Since-Version"] = version
        r = await self.client.post(
            f"https://api.zotero.org{self._prefix()}/items",
            json=items,
            headers=headers,
        )
        r.raise_for_status()
        return r.json()

    @staticmethod
    def _first_key(resp: dict[str, Any]) -> str | None:
        success = resp.get("successful") or resp.get("success") or {}
        for v in success.values():
            if isinstance(v, str):
                return v
            if isinstance(v, dict):
                return v.get("key")
        return None

    async def upload_file(self, item_key: str, data: bytes, filename: str) -> None:
        md5 = hashlib.md5(data).hexdigest()
        mtime = int(time.time() * 1000)
        prefix = self._prefix()
        headers = self._web_headers()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        headers["If-None-Match"] = "*"
        body = f"md5={md5}&filename={quote(filename)}&filesize={len(data)}&mtime={mtime}"
        r = await self.client.post(
            f"https://api.zotero.org{prefix}/items/{item_key}/file",
            content=body,
            headers=headers,
        )
        r.raise_for_status()
        auth = r.json()
        if auth.get("exists"):
            return
        if not auth.get("uploadKey") or not auth.get("url"):
            raise ZoteroError(f"unexpected upload authorization: {auth}")
        up_headers = self._web_headers()
        up_headers["Content-Type"] = auth.get("contentType", "application/pdf")
        payload = (auth.get("prefix") or "").encode("utf-8") + data + (auth.get("suffix") or "").encode("utf-8")
        r2 = await self.client.post(auth["url"], content=payload, headers=up_headers)
        r2.raise_for_status()
        reg_headers = self._web_headers()
        reg_headers["Content-Type"] = "application/x-www-form-urlencoded"
        reg_headers["If-None-Match"] = "*"
        r3 = await self.client.post(
            f"https://api.zotero.org{prefix}/items/{item_key}/file",
            content=f"upload={auth['uploadKey']}",
            headers=reg_headers,
        )
        r3.raise_for_status()

    def attachment_item(
        self,
        parent_key: str,
        *,
        filename: str,
        url: str | None = None,
    ) -> dict[str, Any]:
        item: dict[str, Any] = {
            "itemType": "attachment",
            "parentItem": parent_key,
            "title": filename,
            "contentType": "application/pdf",
            "charset": "",
            "filename": filename,
            "md5": None,
            "mtime": None,
        }
        if url:
            item["linkMode"] = "imported_url"
            item["url"] = url
            item["accessDate"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        else:
            item["linkMode"] = "imported_file"
        return item

    async def existing_dois(self, query: str | None = None, limit: int = 100) -> set[str]:
        """Return DOIs already present in the target library (for dedup)."""
        params: dict[str, Any] = {"limit": limit, "format": "json", "itemType": "-attachment"}
        if query:
            params["q"] = query
        r = await self.client.get(
            f"https://api.zotero.org{self._prefix()}/items",
            params=params,
            headers=self._web_headers(),
        )
        r.raise_for_status()
        dois: set[str] = set()
        for it in r.json():
            d = it.get("data", it)
            if d.get("DOI"):
                dois.add(d["DOI"].lower())
        return dois


    # ---- collections / dedup helpers for track sync ----
    async def _get_all(self, path: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        start = 0
        while True:
            q = {"limit": 100, "start": start, "format": "json", **(params or {})}
            r = await self.client.get(
                f"https://api.zotero.org{self._prefix()}{path}", params=q, headers=self._web_headers()
            )
            r.raise_for_status()
            page = r.json()
            out.extend(page)
            total = int(r.headers.get("Total-Results", len(out)))
            start += len(page)
            if not page or start >= total:
                return out

    async def ensure_collection_path(self, path: str, cache: dict[str, str] | None = None) -> str:
        """Return the key of a nested collection like ``A/B/C``, creating missing levels."""
        cache = cache if cache is not None else {}
        if path in cache:
            return cache[path]
        if "__loaded__" not in cache:
            for c in await self._get_all("/collections"):
                d = c.get("data", c)
                cache[f"{d.get('parentCollection') or ''}\x00{d.get('name')}"] = d["key"]
            cache["__loaded__"] = "1"
        parent = ""
        for name in [x.strip() for x in path.split("/") if x.strip()]:
            ident = f"{parent}\x00{name}"
            key = cache.get(ident)
            if not key:
                payload: dict[str, Any] = {"name": name}
                if parent:
                    payload["parentCollection"] = parent
                headers = self._web_headers()
                headers["Content-Type"] = "application/json"
                r = await self.client.post(
                    f"https://api.zotero.org{self._prefix()}/collections",
                    json=[payload],
                    headers=headers,
                )
                r.raise_for_status()
                key = self._first_key(r.json())
                if not key:
                    raise ZoteroError(f"could not create collection '{name}': {r.text}")
                cache[ident] = key
            parent = key
        if not parent:
            raise ZoteroError("empty collection path")
        cache[path] = parent
        return parent

    async def find_existing(self, p: Paper) -> dict[str, Any] | None:
        """Find an item matching the paper's DOI or arXiv ID (full-record search)."""
        for ident in (p.doi, p.arxiv_id):
            if not ident:
                continue
            r = await self.client.get(
                f"https://api.zotero.org{self._prefix()}/items",
                params={"q": ident, "qmode": "everything", "itemType": "-attachment",
                        "format": "json", "limit": 25},
                headers=self._web_headers(),
            )
            r.raise_for_status()
            for it in r.json():
                d = it.get("data", it)
                if item_matches(d, p):
                    return d
        return None

    async def add_to_collection(self, item: dict[str, Any], collection_key: str, tags: list[str]) -> None:
        collections = list(item.get("collections") or [])
        existing_tags = {t.get("tag") for t in item.get("tags") or []}
        new_tags = [{"tag": t} for t in tags if t not in existing_tags]
        if collection_key in collections and not new_tags:
            return
        if collection_key not in collections:
            collections.append(collection_key)
        headers = self._web_headers()
        headers["Content-Type"] = "application/json"
        headers["If-Unmodified-Since-Version"] = str(item.get("version", 0))
        r = await self.client.patch(
            f"https://api.zotero.org{self._prefix()}/items/{item['key']}",
            json={"collections": collections, "tags": list(item.get("tags") or []) + new_tags},
            headers=headers,
        )
        r.raise_for_status()


def item_matches(data: dict[str, Any], p: Paper) -> bool:
    if p.doi and (data.get("DOI") or "").lower() == p.doi.lower():
        return True
    if p.arxiv_id:
        if (data.get("archiveID") or "").removeprefix("arXiv:") == p.arxiv_id:
            return True
        m = _ARXIV_RE.search(data.get("extra") or "")
        if m and m.group(1) == p.arxiv_id:
            return True
        if f"arxiv.org/abs/{p.arxiv_id}" in (data.get("url") or ""):
            return True
    return False


def _pdf_filename(p: Paper) -> str:
    safe = p.display_id().replace("/", "_").replace(":", "_")
    return f"{safe}.pdf"


async def export_papers(
    entries: list[tuple[Paper, str | None]],
    config: Config,
    client: httpx.AsyncClient,
) -> dict[str, Any]:
    """Push papers into Zotero (Web API), attaching local PDFs when available."""
    zc = ZoteroClient(config, client)
    if not zc.web_ready:
        raise ZoteroError("Zotero Web API is not configured")
    existing = await zc.existing_dois()
    created: list[tuple[str, str]] = []
    skipped: list[tuple[str, str]] = []
    failed: list[tuple[str, str]] = []

    for p, pdf_path in entries:
        if p.doi and p.doi.lower() in existing:
            skipped.append((p.display_id(), "duplicate DOI already in Zotero"))
            continue
        try:
            item = paper_to_zotero_item(p, config.zotero_collection)
            resp = await zc.create_items([item])
            key = zc._first_key(resp)
            if not key:
                failed.append((p.display_id(), f"create failed: {resp}"))
                continue

            pdf_bytes = None
            if pdf_path:
                try:
                    pdf_bytes = Path(pdf_path).read_bytes()
                except OSError:
                    pdf_bytes = None
            if pdf_bytes:
                filename = Path(pdf_path).name
                att_resp = await zc.create_items([zc.attachment_item(key, filename=filename)])
                att_key = zc._first_key(att_resp)
                if att_key:
                    await zc.upload_file(att_key, pdf_bytes, filename)
            elif p.url_pdf:
                await zc.create_items(
                    [zc.attachment_item(key, filename=_pdf_filename(p), url=p.url_pdf)]
                )
            if p.doi:
                existing.add(p.doi.lower())
            created.append((p.display_id(), key))
        except (httpx.HTTPError, ZoteroError) as e:
            failed.append((p.display_id(), str(e)))

    return {"created": created, "skipped": skipped, "failed": failed}


async def import_from_zotero(
    query: str,
    config: Config,
    client: httpx.AsyncClient,
    limit: int = 25,
) -> list[Paper]:
    """Read matching items from the local Zotero library and convert to Papers."""
    zc = ZoteroClient(config, client)
    items = await zc.local_search(query, limit=limit)
    return [zotero_item_to_paper(d) for d in items]
