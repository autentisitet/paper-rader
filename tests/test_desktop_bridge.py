# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

import asyncio
import io
import json
import sqlite3
import unittest
from contextlib import redirect_stdout
from unittest.mock import AsyncMock, patch

from paperrader.application import list_subjects
from paperrader.domain.models import Paper
from paperrader.interface.bridge import handle, main


class TestDesktopBridge(unittest.TestCase):
    def test_catalog_and_protocol(self):
        out = io.StringIO()
        with redirect_stdout(out):
            asyncio.run(handle({"protocol": 1, "request_id": "r1", "method": "catalog.list"}))
        response = json.loads(out.getvalue())
        self.assertEqual(response["type"], "response")
        self.assertIn("computer-science.information-retrieval", {s["id"] for s in response["result"]["subjects"]})
        self.assertIn("arxiv", response["result"]["sources"])

    def test_invalid_request_returns_error_without_traceback_on_stdout(self):
        out = io.StringIO()
        with patch("sys.stdin", io.StringIO('{"protocol":2,"request_id":"r2","method":"catalog.list"}\n')):
            with redirect_stdout(out):
                self.assertEqual(main(), 1)
        response = json.loads(out.getvalue())
        self.assertEqual(response["type"], "error")
        self.assertEqual(response["request_id"], "r2")

    def test_search_events_and_result_are_separate_messages(self):
        async def fake_search(config, query, sources, subjects, limit, on_event):
            on_event({"event": "source_started", "source": "arxiv"})
            paper = Paper(source="arxiv", title="A paper")
            return {"papers": [paper.to_dict() | {"key": paper.canonical_key()}], "errors": {}, "report_path": "x"}

        out = io.StringIO()
        subject = "computer-science.information-retrieval"
        self.assertIn(subject, {s["id"] for s in list_subjects()})
        with patch("paperrader.interface.bridge.search", side_effect=fake_search):
            with redirect_stdout(out):
                asyncio.run(handle({
                    "protocol": 1, "request_id": "r3", "method": "search.start",
                    "params": {"query": "paper", "sources": ["arxiv"], "subjects": [subject], "limit": 5},
                }))
        messages = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([item["type"] for item in messages], ["event", "response"])
        self.assertEqual(messages[0]["event"], "source_started")
        self.assertEqual(messages[1]["result"]["papers"][0]["title"], "A paper")

    def test_verify_events_and_result(self):
        async def fake_verify(config, references, sources, on_event):
            on_event({"event": "reference_started", "index": 0})
            return {"items": [{"reference": references[0], "status": "unconfirmed"}]}

        out = io.StringIO()
        with patch("paperrader.interface.bridge.verify", side_effect=fake_verify):
            with redirect_stdout(out):
                asyncio.run(handle({
                    "protocol": 1, "request_id": "r4", "method": "citation.verify",
                    "params": {"references": ["A paper title"], "sources": ["arxiv"]},
                }))
        messages = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([message["type"] for message in messages], ["event", "response"])
        self.assertEqual(messages[1]["result"]["items"][0]["status"], "unconfirmed")

    def test_background_response_does_not_look_like_papers(self):
        async def fake_background(config, query, language):
            return {"pages": [{"title": "Concept", "url": "https://en.wikipedia.org/wiki/Concept"}]}

        out = io.StringIO()
        with patch("paperrader.interface.bridge.background", side_effect=fake_background):
            with redirect_stdout(out):
                asyncio.run(handle({
                    "protocol": 1, "request_id": "r5", "method": "background.lookup",
                    "params": {"query": "concept", "language": "en"},
                }))
        response = json.loads(out.getvalue())
        self.assertEqual(response["result"]["pages"][0]["title"], "Concept")
        self.assertNotIn("papers", response["result"])

    def test_components_status_and_unknown_component(self):
        out = io.StringIO()
        with redirect_stdout(out):
            asyncio.run(handle({"protocol": 1, "request_id": "r6", "method": "components.status"}))
        response = json.loads(out.getvalue())
        self.assertEqual(response["type"], "response")
        self.assertIn("pdf", {item["id"] for item in response["result"]})

        out = io.StringIO()
        with patch("sys.stdin", io.StringIO(json.dumps({
            "protocol": 1, "request_id": "r7", "method": "components.install",
            "params": {"component": "not-a-component"},
        }) + "\n")):
            with redirect_stdout(out):
                self.assertEqual(main(), 1)
        response = json.loads(out.getvalue())
        self.assertEqual(response["type"], "error")

    def test_components_install_delegates(self):
        def fake_install(component):
            return {"id": component, "installed": True}

        out = io.StringIO()
        with patch("paperrader.interface.bridge.components.install", side_effect=fake_install):
            with redirect_stdout(out):
                asyncio.run(handle({
                    "protocol": 1, "request_id": "r8", "method": "components.install",
                    "params": {"component": "pdf"},
                }))
        response = json.loads(out.getvalue())
        self.assertEqual(response["type"], "response")
        self.assertEqual(response["result"]["id"], "pdf")

    def test_updates_check_delegates(self):
        info = {"current": "0.3.0", "latest": "0.4.0", "update_available": True}
        out = io.StringIO()
        with patch(
            "paperrader.interface.bridge.check_for_update",
            new_callable=AsyncMock,
            return_value=info,
        ):
            with redirect_stdout(out):
                asyncio.run(handle({"protocol": 1, "request_id": "u1", "method": "updates.check"}))
        response = json.loads(out.getvalue())
        self.assertEqual(response["type"], "response")
        self.assertTrue(response["result"]["update_available"])

    def test_storage_error_returns_error_json(self):
        out = io.StringIO()
        with patch(
            "paperrader.interface.bridge.components.install",
            side_effect=sqlite3.OperationalError("database or disk is full"),
        ):
            with patch("sys.stdin", io.StringIO(json.dumps({
                "protocol": 1, "request_id": "r9", "method": "components.install",
                "params": {"component": "pdf"},
            }) + "\n")):
                with redirect_stdout(out):
                    self.assertEqual(main(), 1)
        response = json.loads(out.getvalue())
        self.assertEqual(response["type"], "error")
        self.assertIn("disk is full", response["message"])
