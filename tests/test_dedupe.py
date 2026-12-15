# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

import unittest

from paperrader.domain.dedupe import merge_papers
from paperrader.domain.models import Paper


class TestMergePapers(unittest.TestCase):
    def test_merges_by_doi(self):
        a = Paper(source="arxiv", title="", doi="10.1000/x", citation_count=5)
        b = Paper(source="openalex", title="Real Title", doi="10.1000/X", citation_count=20)
        merged = merge_papers([a, b])
        self.assertEqual(len(merged), 1)
        m = merged[0]
        self.assertEqual(m.title, "Real Title")
        self.assertEqual(m.citation_count, 20)
        self.assertEqual(m.n_sources, 2)
        self.assertIn("arxiv", m.source)
        self.assertIn("openalex", m.source)

    def test_keeps_distinct_titles(self):
        a = Paper(source="arxiv", title="Alpha")
        b = Paper(source="arxiv", title="Beta")
        self.assertEqual(len(merge_papers([a, b])), 2)

    def test_merges_external_ids(self):
        a = Paper(source="arxiv", title="Same", doi="10.1000/x", external_ids={"arxiv": "old"})
        b = Paper(source="openalex", title="Same", doi="10.1000/x", external_ids={"openalex": "W1"})
        m = merge_papers([a, b])[0]
        self.assertEqual(m.external_ids, {"arxiv": "old", "openalex": "W1"})

    def test_merges_subject_evidence(self):
        a = Paper(
            source="arxiv",
            title="Same",
            doi="10.1000/x",
            subjects=["computer-science.information-retrieval"],
            subject_evidence=[
                {
                    "subject": "computer-science.information-retrieval",
                    "source": "arxiv",
                    "native": "cs.IR",
                    "confidence": 1.0,
                }
            ],
        )
        b = Paper(
            source="openalex",
            title="Same",
            doi="10.1000/x",
            subjects=["computer-science"],
            subject_evidence=[
                {
                    "subject": "computer-science",
                    "source": "openalex",
                    "native": "Computer Science",
                    "confidence": 0.9,
                }
            ],
        )
        merged = merge_papers([a, b])[0]
        self.assertEqual(
            merged.subjects,
            ["computer-science", "computer-science.information-retrieval"],
        )
        self.assertEqual(len(merged.subject_evidence), 2)


if __name__ == "__main__":
    unittest.main()
