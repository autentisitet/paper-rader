# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

import unittest

import httpx

from paperrader.application import list_sources
from paperrader.domain.config import Config
from paperrader.sources import build_sources


class TestSearchSources(unittest.TestCase):
    def test_optional_ieee_and_public_dblp(self):
        client = httpx.AsyncClient(trust_env=False)
        self.addCleanup(lambda: __import__("asyncio").run(client.aclose()))
        from pathlib import Path

        config = Config(library_dir=Path("library"))
        self.assertIn("dblp", build_sources(config, client))
        self.assertNotIn("ieee", build_sources(config, client))
        self.assertNotIn("ieee", list_sources(config))
        config.ieee_xplore_key = "private-key"
        self.assertIn("ieee", build_sources(config, client))
        self.assertIn("ieee", list_sources(config))
