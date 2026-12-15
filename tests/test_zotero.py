# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

import unittest

from paperrader.domain.models import Paper
from paperrader.export.zotero import (
    _split_name,
    infer_item_type,
    paper_to_zotero_item,
    zotero_item_to_paper,
)


class TestSplitName(unittest.TestCase):
    def test_simple(self):
        self.assertEqual(_split_name("Ada Lovelace"), ("Lovelace", "Ada"))

    def test_middle_name(self):
        self.assertEqual(_split_name("John Ronald Reuel Tolkien"), ("Tolkien", "John Ronald Reuel"))

    def test_single_word(self):
        self.assertEqual(_split_name("Socrates"), ("Socrates", ""))


class TestInferItemType(unittest.TestCase):
    def test_arxiv_is_preprint(self):
        p = Paper(source="arxiv", arxiv_id="2401.00001")
        self.assertEqual(infer_item_type(p), "preprint")

    def test_conference(self):
        p = Paper(source="openalex", venue="Proceedings of NeurIPS 2024")
        self.assertEqual(infer_item_type(p), "conferencePaper")

    def test_thesis(self):
        p = Paper(source="zenodo", venue="Doctoral thesis")
        self.assertEqual(infer_item_type(p), "thesis")

    def test_default_journal(self):
        p = Paper(source="crossref", venue="Journal of X")
        self.assertEqual(infer_item_type(p), "journalArticle")


class TestPaperToZoteroItem(unittest.TestCase):
    def test_journal_article_fields(self):
        p = Paper(
            source="crossref",
            title="My Paper",
            authors=["Ada Lovelace"],
            abstract="abs",
            year=2024,
            venue="Journal of X",
            doi="10.1000/x",
            url_landing="https://doi.org/10.1000/x",
        )
        item = paper_to_zotero_item(p)
        self.assertEqual(item["itemType"], "journalArticle")
        self.assertEqual(item["publicationTitle"], "Journal of X")
        self.assertEqual(item["DOI"], "10.1000/x")
        self.assertEqual(item["date"], "2024")
        self.assertEqual(item["creators"][0], {"creatorType": "author", "firstName": "Ada", "lastName": "Lovelace"})

    def test_preprint_fields(self):
        p = Paper(source="arxiv", title="P", arxiv_id="2401.00001")
        item = paper_to_zotero_item(p)
        self.assertEqual(item["itemType"], "preprint")
        self.assertEqual(item["repository"], "arXiv")
        self.assertEqual(item["archiveID"], "2401.00001")

    def test_collection(self):
        p = Paper(source="x", title="t")
        item = paper_to_zotero_item(p, collection_key="ABC123")
        self.assertEqual(item["collections"], ["ABC123"])


class TestZoteroItemToPaper(unittest.TestCase):
    def test_roundtrip(self):
        data = {
            "itemType": "journalArticle",
            "title": "T",
            "creators": [{"creatorType": "author", "firstName": "Ada", "lastName": "Lovelace"}],
            "abstractNote": "a",
            "date": "2024",
            "publicationTitle": "J",
            "DOI": "10.1000/x",
        }
        p = zotero_item_to_paper(data)
        self.assertEqual(p.title, "T")
        self.assertEqual(p.authors, ["Ada Lovelace"])
        self.assertEqual(p.year, 2024)
        self.assertEqual(p.doi, "10.1000/x")

    def test_arxiv_extra(self):
        p = zotero_item_to_paper({"title": "t", "extra": "arXiv: 2401.00001"})
        self.assertEqual(p.arxiv_id, "2401.00001")


if __name__ == "__main__":
    unittest.main()
