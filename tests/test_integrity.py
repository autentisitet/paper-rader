# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

import argparse
import asyncio
import errno
import io
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx

from paperrader.application.pipeline import run_research
from paperrader.clients.download import download_pdf
from paperrader.domain.config import Config
from paperrader.domain.models import Paper
from paperrader.export.obsidian import export_notes
from paperrader.export.report import write_report
from paperrader.interface.cli import _build_parser, main
from paperrader.storage.library import Store
from paperrader.storage.topics import TopicStore
from paperrader.track.config import Topic


class FakeSource:
    def __init__(self, papers=None, error=None):
        self.papers = papers or []
        self.error = error

    async def search(self, query, limit=10):
        if self.error:
            raise self.error
        return self.papers


class TestSqliteIntegrity(unittest.TestCase):
    def test_integrity_and_foreign_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "library.db")
            topics = TopicStore(Path(tmp) / "track.db")
            store.upsert(Paper(source="arxiv", title="X", doi="10.1/x"))
            topics.add(Topic(id="cv", name="Computer Vision"))
            topics.add(Topic(id="cv.sod", name="Small Object Detection", parent="cv"))

            for db_path in (store.db_path, topics.db_path):
                with closing(sqlite3.connect(db_path)) as conn:
                    self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                    self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])


class TestDiskFull(unittest.TestCase):
    @unittest.skipUnless(Path("/dev/full").exists(), "requires Linux /dev/full")
    def test_download_handles_enospc(self):
        async def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=b"%PDF-1.4 fake pdf body")

        async def run() -> bool:
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                return await download_pdf("https://example.com/a.pdf", Path("/dev/full"), client, max_mb=1)

        self.assertFalse(asyncio.run(run()))

    @unittest.skipUnless(Path("/dev/full").exists(), "requires Linux /dev/full")
    def test_report_write_to_full_device_raises_enospc(self):
        with self.assertRaises(OSError):
            write_report(Path("/dev/full"), "report content")


class TestDiskFullMocked(unittest.TestCase):
    def test_download_handles_mocked_enospc(self):
        async def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=b"%PDF-1.4 fake pdf body")

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "a.pdf"

            async def run() -> bool:
                async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                    with patch("builtins.open", side_effect=OSError(errno.ENOSPC, "No space left on device")):
                        return await download_pdf("https://example.com/a.pdf", dest, client, max_mb=1)

            self.assertFalse(asyncio.run(run()))
            self.assertFalse(dest.exists())

    def test_store_propagates_disk_full_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "library.db")
            fake = MagicMock()
            fake.__enter__.return_value = fake
            fake.__exit__.return_value = False
            fake.execute.side_effect = sqlite3.OperationalError("database or disk is full")
            with patch.object(store, "_connect", return_value=fake):
                with self.assertRaises(sqlite3.OperationalError):
                    store.upsert(Paper(source="arxiv", title="X"))

    def test_cli_reports_io_error_without_traceback(self):
        proxy_keys = ("ALL_PROXY", "all_proxy", "HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy")
        with tempfile.TemporaryDirectory() as tmp:
            config = Config(library_dir=Path(tmp))
            sources = {"arxiv": FakeSource()}
            out = io.StringIO()
            with patch.dict(os.environ, {key: "" for key in proxy_keys}), \
                 patch("paperrader.interface.cli.Config.load", return_value=config), \
                 patch("paperrader.application.pipeline.build_sources", return_value=sources), \
                 patch(
                     "paperrader.application.pipeline.write_report",
                     side_effect=OSError(errno.ENOSPC, "No space left on device"),
                 ):
                with redirect_stdout(out):
                    code = main(["search", "test query", "--sources", "arxiv"])
            self.assertEqual(code, 1)
            self.assertIn("I/O error", out.getvalue())
            self.assertIn("No space left on device", out.getvalue())

    def test_obsidian_export_propagates_enospc(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp) / "vault"
            config = Config(library_dir=Path(tmp) / "lib", obsidian_vault=str(vault))
            paper = Paper(source="x", title="T")
            with patch.object(Path, "write_text", side_effect=OSError(errno.ENOSPC, "No space left on device")):
                with self.assertRaises(OSError):
                    export_notes([(paper, {})], config)


class _OversizeStream(httpx.AsyncByteStream):
    def __init__(self, chunk: bytes, limit_chunks: int):
        self.chunk = chunk
        self.limit_chunks = limit_chunks
        self.chunks_read = 0

    async def __aiter__(self):
        while True:
            if self.chunks_read >= self.limit_chunks:
                raise AssertionError("download_pdf kept reading past the size cap")
            self.chunks_read += 1
            yield self.chunk


class TestDownloadSizeCap(unittest.TestCase):
    def test_oversized_stream_aborts_early(self):
        stream = _OversizeStream(b"x" * (64 * 1024), limit_chunks=20)

        async def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, stream=stream)

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "big.pdf"

            async def run() -> bool:
                async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                    return await download_pdf("https://example.com/big.pdf", dest, client, max_mb=1)

            self.assertFalse(asyncio.run(run()))
            self.assertFalse(dest.exists())
            # 1 MB cap with 64 KB chunks aborts on chunk 17, far below the 20-chunk guard.
            self.assertLessEqual(stream.chunks_read, 18)


class TestPipelineReportFailure(unittest.TestCase):
    def test_report_write_failure_surfaces_from_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Config(library_dir=Path(tmp))
            sources = {"arxiv": FakeSource()}
            with patch("paperrader.application.pipeline.build_sources", return_value=sources), \
                 patch(
                     "paperrader.application.pipeline.write_report",
                     side_effect=OSError(errno.ENOSPC, "No space left on device"),
                 ):
                with self.assertRaises(OSError):
                    asyncio.run(run_research("test query", config, source_names=("arxiv",)))


class TestCliShape(unittest.TestCase):
    def test_leaf_commands_have_fewer_than_eight_parameters(self):
        def walk(parser: argparse.ArgumentParser) -> None:
            subparsers = [
                action
                for action in parser._actions
                if isinstance(action, argparse._SubParsersAction)
            ]
            if not subparsers:
                parameters = [action for action in parser._actions if action.dest != "help"]
                self.assertLess(len(parameters), 8)
                return
            for action in subparsers:
                for child in action.choices.values():
                    walk(child)

        walk(_build_parser())


if __name__ == "__main__":
    unittest.main()
