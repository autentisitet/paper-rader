# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""PDF download (streamed to disk with a size cap)."""

from __future__ import annotations

from pathlib import Path

import httpx


def _looks_like_pdf(path: Path) -> bool:
    try:
        with open(path, "rb") as f:
            return f.read(5).startswith(b"%PDF")
    except OSError:
        return False


def _safe_unlink(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


async def download_pdf(
    url: str,
    dest: Path,
    client: httpx.AsyncClient,
    *,
    max_mb: int = 50,
    user_agent: str = "paperrader/0.3",
) -> bool:
    """Stream a PDF to disk, enforcing a size cap. Returns True on success."""
    headers = {"User-Agent": user_agent, "Accept": "application/pdf,*/*"}
    limit = max_mb * 1024 * 1024
    try:
        async with client.stream("GET", url, headers=headers, follow_redirects=True) as resp:
            if resp.status_code != 200:
                return False
            dest.parent.mkdir(parents=True, exist_ok=True)
            total = 0
            with open(dest, "wb") as f:
                async for chunk in resp.aiter_bytes():
                    total += len(chunk)
                    if total > limit:
                        f.close()
                        _safe_unlink(dest)
                        return False
                    f.write(chunk)
    except httpx.HTTPError:
        _safe_unlink(dest)
        return False
    except OSError:
        _safe_unlink(dest)
        return False

    if not _looks_like_pdf(dest):
        _safe_unlink(dest)
        return False
    return True
