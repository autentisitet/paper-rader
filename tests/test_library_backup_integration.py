# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise actual upstream storage and entry points with synthetic data."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from paperrader.application import search
from paperrader.domain.config import Config
from paperrader.domain.models import Paper
from paperrader.interface.cli import main
from paperrader.storage.backup import BackupError, backup_library, library_access
from paperrader.storage.library import Store
from paperrader.storage.state import TrackState
from paperrader.storage.topics import TopicStore
from paperrader.track.config import Topic


class TestBackupIntegration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.source = self.root / "source"
        self.source.mkdir()
        self.config = Config(library_dir=self.source)
        self.bundle = self.root / "bundle"
        self.restored = self.root / "restored"

    def test_cli_round_trip_actual_store_topics_and_hits(self):
        store = Store(self.source / "library.db")
        topics = TopicStore(self.source / "track.db")
        state = TrackState(self.source / "track.db")
        pdf = self.source / "pdfs" / "test.pdf"
        pdf.parent.mkdir()
        pdf.write_bytes(b"%PDF-1.4 synthetic only")
        txt = pdf.with_suffix(".txt")
        txt.write_text("synthetic", encoding="utf-8")
        paper = Paper(source="arxiv", title="Synthetic", doi="10.1000/synthetic")
        key = paper.canonical_key()
        store.upsert(paper, pdf_path=str(pdf), text_path=str(txt))
        topics.add(Topic(id="example", name="Example"))
        state.add_hit("example", key, 1.0, ["synthetic"])
        state.link_zotero(key, "SYNTHETIC")
        with patch("paperrader.interface.cli.Config.load", return_value=self.config):
            self.assertEqual(main(["backup", str(self.bundle)]), 0)
            self.assertEqual(main(["restore", str(self.bundle), str(self.restored)]), 0)
            self.assertEqual(main(["restore", str(self.bundle), str(self.restored)]), 1)
        result = Store(self.restored / "library.db").get(key)
        self.assertIsNotNone(result)
        _, metadata = result
        self.assertEqual(Path(metadata["pdf_path"]).read_bytes(), pdf.read_bytes())
        self.assertEqual(Path(metadata["text_path"]).read_text(encoding="utf-8"), "synthetic")
        self.assertEqual(Path(metadata["pdf_path"]).parent.parent, self.restored)
        self.assertEqual(TopicStore(self.restored / "track.db").get("example").name, "Example")
        restored_state = TrackState(self.restored / "track.db")
        self.assertEqual(restored_state.zotero_key(key), "SYNTHETIC")
        self.assertEqual(restored_state.pending_hits("example")[0].paper_key, key)
        self.assertEqual(store.get(key)[1]["pdf_path"], str(pdf))

    def test_cli_storage_command_obeys_gate(self):
        with patch("paperrader.interface.cli.Config.load", return_value=self.config):
            with library_access(self.source, writer=True):
                self.assertEqual(main(["library"]), 1)
            self.assertEqual(main(["library"]), 0)

    def test_desktop_shared_search_holds_gate(self):
        Store(self.source / "library.db")

        async def fake_pipeline(*args, **kwargs):
            with self.assertRaisesRegex(BackupError, "busy"):
                backup_library(self.source, self.bundle)
            return {"papers": [], "errors": {}, "report_path": self.source / "digest.md"}

        with patch("paperrader.application.run_research", side_effect=fake_pipeline):
            asyncio.run(search(self.config, "synthetic", (), (), 1))
        backup_library(self.source, self.bundle)
        self.assertTrue(self.bundle.is_dir())
