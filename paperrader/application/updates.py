"""Check GitHub Releases for newer paperrader versions."""

from __future__ import annotations

import re
from typing import Any

import httpx

from .. import __version__
from ..domain.config import Config

LATEST_RELEASE_URL = "https://github.com/autentisitet/paper-rader/releases/latest"
_VERSION = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)")
_RELEASE_TAG = re.compile(r"/releases/tag/([^/?#]+)")


def parse_version(value: str) -> tuple[int, int, int] | None:
    """Parse the numeric X.Y.Z prefix of a release version or tag."""
    match = _VERSION.match((value or "").strip())
    if match is None:
        return None
    return tuple(int(part) for part in match.groups())


def is_newer_version(current: str, latest: str) -> bool:
    """Return whether ``latest`` has a newer numeric version than ``current``."""
    current_version = parse_version(current)
    latest_version = parse_version(latest)
    if current_version is None or latest_version is None:
        return False
    return latest_version > current_version


async def check_for_update(
    config: Config,
    *,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Return release metadata without downloading or installing anything."""
    owned_client = client is None
    if client is None:
        client = httpx.AsyncClient(
            timeout=min(config.timeout, 15.0),
            headers={
                "User-Agent": config.user_agent,
            },
            follow_redirects=True,
        )
    try:
        response = await client.get(LATEST_RELEASE_URL, follow_redirects=True)
        response.raise_for_status()
        release_url = str(response.url).split("?", 1)[0].split("#", 1)[0]
        match = _RELEASE_TAG.search(release_url)
    finally:
        if owned_client:
            await client.aclose()
    if match is None:
        raise ValueError("GitHub did not redirect to a release tag")
    tag = match.group(1)
    latest = tag.lstrip("v")
    return {
        "current": __version__,
        "latest": latest,
        "tag": tag,
        "update_available": is_newer_version(__version__, latest),
        "url": release_url,
        "name": f"paperrader {latest}",
        "published_at": None,
    }
