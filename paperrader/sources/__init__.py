# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Academic search sources registry.

Platforms are registered in ``cli-config/sources.toml`` (watch pipeline) and in this
module (interactive search). The topic tree lives in SQLite; platform parsers here
only know how to turn one platform's response into :class:`~paperrader.domain.models.Paper`.
"""

from __future__ import annotations

import httpx

from ..domain.config import Config
from .arxiv import ArxivSource
from .base import Source
from .crossref import CrossrefSource
from .dblp import DblpSource
from .europepmc import EuropePmcSource
from .ieee import IeeeSource
from .openalex import OpenAlexSource
from .semantic_scholar import SemanticScholarSource
from .zenodo import ZenodoSource


def build_sources(config: Config, client: httpx.AsyncClient) -> dict[str, Source]:
    """Construct all enabled sources keyed by their short name."""
    sources: dict[str, Source] = {
        "arxiv": ArxivSource(client),
        "semantic_scholar": SemanticScholarSource(client, config.semantic_scholar_key),
        "openalex": OpenAlexSource(client, config.mailto),
        "crossref": CrossrefSource(client, config.mailto),
        "europepmc": EuropePmcSource(client, config.mailto),
        "zenodo": ZenodoSource(client),
        "dblp": DblpSource(client),
    }
    if config.ieee_xplore_key:
        sources["ieee"] = IeeeSource(client, config.ieee_xplore_key)
    return sources


ALL_SOURCES = ("arxiv", "semantic_scholar", "openalex", "crossref", "europepmc", "zenodo", "dblp", "ieee")
