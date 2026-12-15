# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Polite HTTP helper: per-host minimum interval plus bounded retries."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx

RETRY_STATUS = {429, 500, 502, 503, 504}


class RateLimitedClient:
    def __init__(self, client: httpx.AsyncClient, min_interval: float, retries: int = 3) -> None:
        self.client = client
        self.min_interval = max(min_interval, 0.0)
        self.retries = retries
        self._last = 0.0
        self._lock = asyncio.Lock()

    async def _wait_turn(self) -> None:
        async with self._lock:
            delay = self._last + self.min_interval - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
            self._last = time.monotonic()

    async def get(self, url: str, *, params: dict[str, Any] | None = None) -> httpx.Response:
        attempt = 0
        while True:
            await self._wait_turn()
            try:
                resp = await self.client.get(url, params=params)
            except httpx.TransportError:
                if attempt >= self.retries:
                    raise
            else:
                if resp.status_code not in RETRY_STATUS or attempt >= self.retries:
                    resp.raise_for_status()
                    return resp
                retry_after = resp.headers.get("Retry-After", "")
                if retry_after.isdigit():
                    await asyncio.sleep(min(int(retry_after), 60))
            attempt += 1
            await asyncio.sleep(min(2 ** attempt, 30))
