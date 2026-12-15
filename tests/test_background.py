# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

from paperrader.application.background import lookup_background, parse_wikipedia_pages
from paperrader.domain.config import Config
from paperrader.interface.cli import _build_parser


class TestBackground(unittest.TestCase):
    def test_parses_text_without_injecting_markup_or_remote_url(self):
        pages = parse_wikipedia_pages({"pages": [{
            "key": "Graph_theory", "title": "Graph theory",
            "excerpt": "A <span class='searchmatch'>graph</span> studies edges.",
            "description": "Field of mathematics",
            "url": "https://untrusted.example/elsewhere",
        }]}, "en")
        self.assertEqual(pages[0]["excerpt"], "A graph studies edges.")
        self.assertEqual(pages[0]["url"], "https://en.wikipedia.org/wiki/Graph_theory")

    def test_lookup_is_read_only_and_scoped_to_selected_wikipedia(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Config(library_dir=Path(tmp) / "library", mailto="researcher@example.org")

            def handler(request: httpx.Request) -> httpx.Response:
                self.assertEqual(request.url.host, "zh.wikipedia.org")
                self.assertEqual(request.url.params["q"], "变分自编码器")
                return httpx.Response(200, json={"pages": [{"key": "变分自编码器", "title": "变分自编码器"}]})

            async def run():
                async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                    return await lookup_background("变分自编码器", config, language="zh", client=client)

            pages = asyncio.run(run())
            self.assertEqual(len(pages), 1)
            self.assertTrue(pages[0]["url"].startswith("https://zh.wikipedia.org/wiki/"))
            self.assertFalse(config.library_dir.exists())

    def test_requires_contact_and_restricts_language(self):
        config = Config(library_dir=Path("library"))
        with self.assertRaisesRegex(ValueError, "PAPERRADER_MAILTO"):
            asyncio.run(lookup_background("graph theory", config))
        with self.assertRaisesRegex(ValueError, "en or zh"):
            asyncio.run(lookup_background("graph theory", config, language="fr"))

    def test_owned_client_identifies_contact_in_user_agent(self):
        config = Config(library_dir=Path("library"), mailto="researcher@example.org")
        real_client = httpx.AsyncClient

        def handler(request: httpx.Request) -> httpx.Response:
            self.assertIn("mailto:researcher@example.org", request.headers["User-Agent"])
            return httpx.Response(200, json={"pages": []})

        def client_factory(**kwargs):
            return real_client(transport=httpx.MockTransport(handler), **kwargs)

        with patch("paperrader.application.background.httpx.AsyncClient", side_effect=client_factory):
            self.assertEqual(asyncio.run(lookup_background("graph theory", config)), [])

    def test_cli_does_not_add_wikipedia_to_search_sources(self):
        from paperrader.sources import ALL_SOURCES

        args = _build_parser().parse_args(["background", "graph theory", "--language", "zh"])
        self.assertEqual(args.command, "background")
        self.assertNotIn("wikipedia", ALL_SOURCES)
