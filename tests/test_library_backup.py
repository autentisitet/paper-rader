# SPDX-License-Identifier: GPL-3.0-or-later
"""Backup storage tests; temporary synthetic libraries only."""
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from paperrader.storage.backup import (
    DIRTY,
    BackupError,
    backup_library,
    library_access,
    restore_library,
)


class TestLibraryBackup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.source = self.root / "source library"
        self.source.mkdir()
        self.asset = self.source / "pdfs" / "paper one.pdf"
        self.asset.parent.mkdir()
        self.asset.write_bytes(b"%PDF-1.4 synthetic")
        self.bundle = self.root / "backup bundle"
        self.restored = self.root / "restored library"
        self.live = sqlite3.connect(self.source / "library.db")
        self.addCleanup(self.live.close)
        self.live.execute("PRAGMA journal_mode=WAL")
        self.live.execute("PRAGMA wal_autocheckpoint=0")
        self.live.execute("CREATE TABLE papers(key TEXT PRIMARY KEY, pdf_path TEXT, text_path TEXT)")
        self.live.execute("INSERT INTO papers VALUES(?,?,NULL)", ("p1", str(self.asset)))
        self.live.commit()
        with closing(sqlite3.connect(self.source / "track.db")) as db:
            db.execute("CREATE TABLE track_hits(paper_key TEXT)")
            db.execute("INSERT INTO track_hits VALUES('p1')")
            db.commit()

    def test_wal_and_portable_restore(self):
        self.assertGreater((self.source / "library.db-wal").stat().st_size, 32)
        backup_library(self.source, self.bundle)
        with closing(sqlite3.connect(self.bundle / "library.db")) as db:
            self.assertEqual(db.execute("SELECT pdf_path FROM papers").fetchone(), ("pdfs/paper one.pdf",))
        restore_library(self.bundle, self.restored)
        with closing(sqlite3.connect(self.restored / "library.db")) as db:
            self.assertEqual(db.execute("SELECT key,pdf_path FROM papers").fetchone(),
                             ("p1", str(self.restored / "pdfs" / self.asset.name)))
        with closing(sqlite3.connect(self.restored / "track.db")) as db:
            self.assertEqual(db.execute("SELECT paper_key FROM track_hits").fetchone(), ("p1",))
        self.assertEqual((self.restored / "pdfs" / self.asset.name).read_bytes(), self.asset.read_bytes())
        self.assertEqual(self.live.execute("SELECT pdf_path FROM papers").fetchone(), (str(self.asset),))

    def test_relative_path_as_written_by_default_config(self):
        relative = os.path.relpath(self.asset, Path.cwd())
        self.live.execute("UPDATE papers SET pdf_path=?", (relative,))
        self.live.commit()
        backup_library(self.source, self.bundle)
        restore_library(self.bundle, self.restored)
        self.assertTrue((self.restored / "pdfs" / self.asset.name).is_file())

    def test_missing_asset_refuses_publication(self):
        self.asset.unlink()
        with self.assertRaises(BackupError):
            backup_library(self.source, self.bundle)
        self.assertFalse(self.bundle.exists())

    def test_external_asset_refuses_publication(self):
        outside = self.root / "outside.pdf"
        outside.write_bytes(b"private")
        self.live.execute("UPDATE papers SET pdf_path=?", (str(outside),))
        self.live.commit()
        with self.assertRaises(BackupError):
            backup_library(self.source, self.bundle)
        self.assertFalse(self.bundle.exists())

    def test_busy_gate(self):
        with library_access(self.source, writer=True):
            with self.assertRaisesRegex(BackupError, "busy"):
                backup_library(self.source, self.bundle)
        backup_library(self.source, self.bundle)

    def test_interrupted_write_blocks_backup(self):
        with self.assertRaises(RuntimeError), library_access(self.source, writer=True):
            raise RuntimeError("interrupted")
        self.assertTrue((self.source / DIRTY).is_file())
        # A subsequent normal operation must not silently clear a previous marker.
        with library_access(self.source, writer=True):
            pass
        with self.assertRaisesRegex(BackupError, "incomplete"):
            backup_library(self.source, self.bundle)

    def test_existing_restore_destination_preserved(self):
        backup_library(self.source, self.bundle)
        self.restored.mkdir()
        sentinel = self.restored / "existing.txt"
        sentinel.write_text("keep", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            restore_library(self.bundle, self.restored)
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")

    def test_tampered_bundle_refused(self):
        backup_library(self.source, self.bundle)
        (self.bundle / "pdfs" / self.asset.name).write_bytes(b"changed")
        with self.assertRaisesRegex(BackupError, "checksum"):
            restore_library(self.bundle, self.restored)
        self.assertFalse(self.restored.exists())

    def test_manifest_traversal_refused(self):
        backup_library(self.source, self.bundle)
        manifest = self.bundle / "manifest.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["files"]["../outside"] = "0" * 64
        manifest.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(BackupError):
            restore_library(self.bundle, self.restored)
        self.assertFalse(self.restored.exists())

    def test_interrupted_restore_leaves_no_destination(self):
        backup_library(self.source, self.bundle)
        with patch("paperrader.storage.backup._copy", side_effect=OSError("simulated disk failure")):
            with self.assertRaisesRegex(OSError, "disk failure"):
                restore_library(self.bundle, self.restored)
        self.assertFalse(self.restored.exists())
        self.assertFalse(list(self.root.glob(".rader-stage-*")))

    def test_library_only_is_supported(self):
        (self.source / "track.db").unlink()
        backup_library(self.source, self.bundle)
        restore_library(self.bundle, self.restored)
        self.assertFalse((self.restored / "track.db").exists())

    def test_destination_inside_library_refused(self):
        with self.assertRaisesRegex(BackupError, "outside"):
            backup_library(self.source, self.source / "backup")
