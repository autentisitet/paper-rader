# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""One-request JSON Lines bridge for the desktop client."""

from __future__ import annotations

import asyncio
import json
import sqlite3
import sys
from typing import Any

from .. import __version__, components
from ..application import background, list_sources, list_subjects, search, verify
from ..application.updates import check_for_update
from ..domain.config import Config, normalize_proxy_env
from .stdio import configure_stdio

PROTOCOL_VERSION = 1


def emit(message: dict[str, Any]) -> None:
    print(json.dumps({"protocol": PROTOCOL_VERSION, **message}, ensure_ascii=False), flush=True)


async def handle(request: dict[str, Any]) -> None:
    request_id = request.get("request_id")
    if not isinstance(request_id, str) or not request_id or request.get("protocol") != PROTOCOL_VERSION:
        raise ValueError("invalid request ID or protocol version")
    method = request.get("method")
    params = request.get("params") or {}
    if not isinstance(params, dict):
        raise ValueError("params must be an object")
    if method == "catalog.list":
        result = {"subjects": list_subjects(), "sources": list_sources(Config.load()), "version": __version__}
    elif method == "search.start":
        query = params.get("query")
        sources = params.get("sources", [])
        subjects = params.get("subjects", [])
        limit = params.get("limit", 10)
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a nonempty string")
        available_sources = list_sources(Config.load())
        if not isinstance(sources, list) or not all(
            isinstance(source, str) and source in available_sources for source in sources
        ):
            raise ValueError("unknown search source")
        known_subjects = {s["id"] for s in list_subjects()}
        if not isinstance(subjects, list) or not all(isinstance(s, str) and s in known_subjects for s in subjects):
            raise ValueError("unknown subject")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer between 1 and 100")
        normalize_proxy_env()
        result = await search(
            Config.load(), query.strip(), tuple(sources), tuple(subjects), limit,
            on_event=lambda event: emit({"type": "event", "request_id": request_id, **event}),
        )
    elif method == "citation.verify":
        references = params.get("references")
        sources = params.get("sources", [])
        if not isinstance(references, list) or not 1 <= len(references) <= 5 or not all(
            isinstance(item, str) and item.strip() and len(item) <= 500 for item in references
        ):
            raise ValueError("provide 1-5 nonempty titles/DOIs, each at most 500 characters")
        if not isinstance(sources, list) or not sources or not all(
            isinstance(source, str) and source in list_sources(Config.load()) for source in sources
        ):
            raise ValueError("select at least one known source")
        normalize_proxy_env()
        result = await verify(
            Config.load(), references, tuple(sources),
            on_event=lambda event: emit({"type": "event", "request_id": request_id, **event}),
        )
    elif method == "background.lookup":
        query = params.get("query")
        language = params.get("language", "en")
        if not isinstance(query, str) or not isinstance(language, str):
            raise ValueError("Wikipedia lookup requires a query and language")
        normalize_proxy_env()
        result = await background(Config.load(), query, language)
    elif method == "components.status":
        result = components.status()
    elif method == "components.install":
        component = params.get("component")
        if component not in components.COMPONENTS:
            raise ValueError("unknown component")
        result = components.install(component)
    elif method == "components.uninstall":
        component = params.get("component")
        if component not in components.COMPONENTS:
            raise ValueError("unknown component")
        components.uninstall(component)
        result = {"component": component, "removed": True}
    elif method == "updates.check":
        result = await check_for_update(Config.load())
    else:
        raise ValueError("unknown method")
    emit({"type": "response", "request_id": request_id, "result": result})


def main() -> int:
    configure_stdio()
    request: dict[str, Any] = {}
    try:
        request = json.loads(sys.stdin.readline())
        if not isinstance(request, dict):
            raise ValueError("request must be an object")
        asyncio.run(handle(request))
    except (ValueError, RuntimeError, OSError, sqlite3.Error, KeyError) as exc:
        emit({
            "type": "error",
            "request_id": request.get("request_id"),
            "message": str(exc) or type(exc).__name__,
        })
        return 1
    except Exception as exc:  # noqa: BLE001 — the bridge must always return JSON, never a traceback
        emit({
            "type": "error",
            "request_id": request.get("request_id"),
            "message": f"{type(exc).__name__}: {exc or ''}".rstrip(),
        })
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
