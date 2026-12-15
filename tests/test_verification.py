# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from paperrader.application.pipeline import AllSourcesFailedError
from paperrader.application.verification import normalize_reference_title, parse_reference, verify_references
from paperrader.domain.config import Config
from paperrader.domain.models import Paper
from paperrader.interface.cli import _build_parser


class TestReferenceInput(unittest.TestCase):
    def test_doi_and_unicode_titles(self):
        self.assertEqual(parse_reference("A Paper | https://doi.org/10.1000/XYZ."), ("A Paper", "10.1000/xyz"))
        self.assertEqual(parse_reference("doi:10.1000/XYZ"), ("", "10.1000/xyz"))
        self.assertEqual(normalize_reference_title("Étude: 多模态-AI"), normalize_reference_title("Etude 多模态 AI"))

    def test_invalid_inputs(self):
        for value in ("", "No | not-a-doi", "x", "A | B | C"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_reference(value)

    def test_cli_command_is_small(self):
        args = _build_parser().parse_args(["verify", "A Paper | 10.1000/xyz", "--sources", "arxiv"])
        self.assertEqual(args.command, "verify")
        self.assertEqual(args.sources, ("arxiv",))


class TestVerification(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = Config(library_dir=Path(self.tmp.name))

    def test_exact_title_and_doi(self):
        paper = Paper(source="openalex", title="Étude: 多模态 AI", doi="10.1000/xyz", year=2024)
        with patch(
            "paperrader.application.verification.search_all", new_callable=AsyncMock, return_value=([paper], {})
        ) as search:
            items = asyncio.run(verify_references(["Etude 多模态-AI | 10.1000/xyz"], self.config))
        self.assertEqual(items[0]["status"], "matched")
        self.assertEqual(items[0]["match"]["source"], "openalex")
        self.assertEqual(search.call_args.args[0], "10.1000/xyz")
        self.assertFalse((Path(self.tmp.name) / "library.db").exists())

    def test_doi_title_conflict_is_not_match(self):
        paper = Paper(source="crossref", title="Different paper", doi="10.1000/xyz")
        with patch(
            "paperrader.application.verification.search_all",
            new_callable=AsyncMock,
            return_value=([paper], {}),
        ):
            items = asyncio.run(verify_references(["Expected paper | 10.1000/xyz"], self.config))
        self.assertEqual(items[0]["status"], "conflict")
        self.assertEqual(items[0]["match"]["title"], "Different paper")

    def test_no_match_is_unconfirmed_with_candidates_and_partial_errors(self):
        paper = Paper(source="arxiv", title="Other topic")
        with patch("paperrader.application.verification.search_all", new_callable=AsyncMock,
                   return_value=([paper], {"openalex": "HTTP 429"})):
            items = asyncio.run(verify_references(["Missing paper"], self.config))
        self.assertEqual(items[0]["status"], "unconfirmed")
        self.assertEqual(items[0]["candidates"][0]["title"], "Other topic")
        self.assertIn("openalex", items[0]["errors"])

    def test_all_failed_is_unavailable(self):
        with patch("paperrader.application.verification.search_all", new_callable=AsyncMock,
                   side_effect=AllSourcesFailedError("all selected search sources failed")):
            items = asyncio.run(verify_references(["Missing paper"], self.config))
        self.assertEqual(items[0]["status"], "unavailable")

    def test_batch_and_events(self):
        events = []
        with patch("paperrader.application.verification.search_all", new_callable=AsyncMock, return_value=([], {})):
            items = asyncio.run(verify_references(["First paper", "Second paper"], self.config, on_event=events.append))
        self.assertEqual(len(items), 2)
        self.assertEqual([item["index"] for item in events if item["event"] == "reference_finished"], [0, 1])
        with self.assertRaises(ValueError):
            asyncio.run(verify_references(["Title of paper"] * 6, self.config))
