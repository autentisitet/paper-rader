# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from paperrader.application.pipeline import AllSourcesFailedError, run_research
from paperrader.domain.config import Config
from paperrader.domain.models import Paper
from paperrader.interface.cli import _build_parser, _cmd_search


class FakeSource:
    def __init__(self, papers=None, error=None):
        self.papers = papers or []
        self.error = error

    async def search(self, query, limit=10):
        if self.error:
            raise self.error
        return self.papers


class TestResearchFailures(unittest.TestCase):
    def setUp(self):
        proxy_keys = ("ALL_PROXY", "all_proxy", "HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy")
        proxy_env = patch.dict(os.environ, {key: "" for key in proxy_keys})
        proxy_env.start()
        self.addCleanup(proxy_env.stop)

    def test_all_sources_failed_preserves_existing_report_and_returns_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            report = library / "digest-test-query.md"
            report.write_text("previous successful search", encoding="utf-8")
            config = Config(library_dir=library)
            sources = {"arxiv": FakeSource(error=ConnectionError("offline"))}
            with patch("paperrader.application.pipeline.build_sources", return_value=sources):
                with self.assertRaises(AllSourcesFailedError):
                    asyncio.run(run_research("test query", config, source_names=("arxiv",)))
                args = _build_parser().parse_args(["search", "test query", "--sources", "arxiv"])
                self.assertEqual(asyncio.run(_cmd_search(args, config)), 1)
            self.assertEqual(report.read_text(encoding="utf-8"), "previous successful search")
            self.assertFalse((library / "library.db").exists())

    def test_successful_empty_source_writes_empty_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Config(library_dir=Path(tmp))
            with patch("paperrader.application.pipeline.build_sources", return_value={"arxiv": FakeSource()}):
                result = asyncio.run(run_research("test query", config))
            self.assertEqual(result["n_results"], 0)
            self.assertIn("Top 0 papers", result["report_path"].read_text(encoding="utf-8"))

    def test_partial_failure_keeps_successful_papers(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Config(library_dir=Path(tmp))
            sources = {
                "arxiv": FakeSource([Paper(source="arxiv", title="A paper")]),
                "openalex": FakeSource(error=ConnectionError("offline")),
            }
            with patch("paperrader.application.pipeline.build_sources", return_value=sources):
                result = asyncio.run(run_research("test query", config))
            self.assertEqual(result["n_results"], 1)
            self.assertIn("openalex", result["errors"])

    def test_source_events_do_not_write_human_output(self):
        from contextlib import redirect_stdout
        from io import StringIO

        with tempfile.TemporaryDirectory() as tmp:
            config = Config(library_dir=Path(tmp))
            sources = {"arxiv": FakeSource([Paper(source="arxiv", title="A paper")])}
            events = []
            output = StringIO()
            with patch("paperrader.application.pipeline.build_sources", return_value=sources):
                with redirect_stdout(output):
                    asyncio.run(run_research("paper", config, on_event=events.append))
            self.assertEqual(output.getvalue(), "")
            self.assertEqual([event["event"] for event in events], ["source_started", "source_finished"])
