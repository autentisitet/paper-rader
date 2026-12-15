# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Base class for academic search sources."""

from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from typing import Any

import httpx

from ..domain.models import Paper

RETRY_STATUS = {429, 500, 502, 503, 504}
MAX_RETRIES = 2


class Source(ABC):
    """A searchable academic data source."""

    name: str = "base"

    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    @abstractmethod
    async def search(self, query: str, limit: int = 10) -> list[Paper]:
        raise NotImplementedError

    async def search_title(self, title: str, limit: int = 10) -> list[Paper]:
        """Use a source-specific title query when available; otherwise use ordinary search."""
        return await self.search(title, limit=limit)

    async def _get(
        self, url: str, *, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None
    ) -> httpx.Response:
        """GET with a few retries on 429/5xx and transport errors (honours Retry-After, capped)."""
        for attempt in range(MAX_RETRIES + 1):
            last = attempt >= MAX_RETRIES
            try:
                resp = await self.client.get(url, params=params, headers=headers)
            except httpx.TransportError:
                if last:
                    raise
                await asyncio.sleep(2**attempt)
                continue
            if resp.status_code in RETRY_STATUS and not last:
                retry_after = resp.headers.get("Retry-After", "")
                delay = min(int(retry_after), 10) if retry_after.isdigit() else 2 ** (attempt + 1)
                await asyncio.sleep(delay)
                continue
            resp.raise_for_status()
            return resp
        raise RuntimeError("unreachable")  # pragma: no cover

    async def get_json(
        self, url: str, *, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None
    ) -> dict[str, Any]:
        return (await self._get(url, params=params, headers=headers)).json()

    async def get_text(
        self, url: str, *, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None
    ) -> str:
        return (await self._get(url, params=params, headers=headers)).text
