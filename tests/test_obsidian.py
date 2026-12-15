# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

import tempfile
import unittest
from pathlib import Path

from paperrader.domain.config import Config
from paperrader.domain.models import Paper
from paperrader.export.obsidian import (
    _yaml_scalar,
    export_notes,
    note_filename,
    render_note,
)


class TestYamlScalar(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(_yaml_scalar("hello"), "hello")

    def test_colon_quoted(self):
        self.assertEqual(_yaml_scalar("a: b"), '"a: b"')

    def test_bool_quoted(self):
        self.assertEqual(_yaml_scalar("true"), '"true"')

    def test_newline_cannot_inject_frontmatter(self):
        self.assertEqual(_yaml_scalar("title\nadmin: true"), '"title\\nadmin: true"')


class TestNoteFilename(unittest.TestCase):
    def test_slug(self):
        p = Paper(source="x", title="Hello, World: A Survey?")
        self.assertEqual(note_filename(p), "Hello-World-A-Survey.md")


class TestRenderNote(unittest.TestCase):
    def test_frontmatter_and_body(self):
        p = Paper(
            source="openalex",
            title="My Paper",
            authors=["Ada Lovelace", "Alan Turing"],
            year=2024,
            venue="Journal of X",
            doi="10.1000/x",
            citation_count=42,
            open_access=True,
            score=77.1,
            score_breakdown={"citations": 16.3, "recency": 20.0},
            abstract="An abstract.",
        )
        text = render_note(p)
        self.assertIn("---\ntitle: My Paper", text)
        self.assertIn("doi: 10.1000/x", text)
        self.assertIn("## Abstract", text)
        self.assertIn("An abstract.", text)
        self.assertIn("## Notes", text)

    def test_no_title_uses_id(self):
        p = Paper(source="x", title="", doi="10.1000/y")
        self.assertEqual(note_filename(p), "10.1000_y.md")

    def test_untrusted_text_and_urls_are_not_active_markdown(self):
        p = Paper(
            source="x",
            title="<script>alert(1)</script>",
            abstract="<img src=x onerror=alert(1)> [click](javascript:alert(1))",
            url_landing="javascript:alert(1)",
        )
        note = render_note(p)
        self.assertIn('title: "<script>alert(1)</script>"', note)
        self.assertIn(r"# \<script\>", note)
        self.assertIn(r"\<img", note)
        self.assertNotIn("[click](javascript:alert(1))", note)
        self.assertNotIn("[landing](javascript:", note)


class TestExportNotes(unittest.TestCase):
    def test_writes_notes_into_vault(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            config = Config(library_dir=Path(tmp) / "lib", obsidian_vault=str(vault))
            p = Paper(source="arxiv", title="Alpha", year=2024)
            paths = export_notes([(p, {})], config)
            self.assertEqual(len(paths), 1)
            self.assertTrue(paths[0].is_file())
            self.assertIn("title: Alpha", paths[0].read_text(encoding="utf-8"))

    def test_missing_vault_raises(self):
        config = Config(library_dir=Path("/tmp/x"))
        with self.assertRaises(ValueError):
            export_notes([(Paper(source="x", title="t"), {})], config)

    def test_export_copies_pdf_into_assets_subfolder(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            lib = Path(tmp) / "lib"
            pdf_src = lib / "papers" / "10.1_x.pdf"
            pdf_src.parent.mkdir(parents=True)
            pdf_src.write_bytes(b"%PDF-1.4\n%%EOF\n")
            config = Config(library_dir=lib, obsidian_vault=str(vault))
            p = Paper(source="arxiv", title="Alpha", year=2024)
            paths = export_notes([(p, {"pdf_path": str(pdf_src)})], config)
            note = paths[0].read_text(encoding="utf-8")
            self.assertIn("![[literature/assets/10.1_x.pdf]]", note)
            self.assertTrue((vault / "literature" / "assets" / "10.1_x.pdf").is_file())

    def test_rejects_vault_escape_and_unsafe_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp) / "vault"
            config = Config(library_dir=Path(tmp) / "lib", obsidian_vault=str(vault))
            for folder in ("../../outside", "bad]]name", "/tmp/other"):
                with self.subTest(folder=folder), self.assertRaises(ValueError):
                    export_notes([(Paper(source="x", title="A"), {})], config, folder=folder)
            self.assertFalse(vault.exists())


if __name__ == "__main__":
    unittest.main()
