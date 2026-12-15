# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

import unittest

from paperrader.domain.models import Paper
from paperrader.domain.quality import rank_papers, score_paper


class TestScorePaper(unittest.TestCase):
    def test_bounds_and_breakdown_keys(self):
        p = Paper(
            source="openalex",
            title="t",
            venue="Nature",
            year=2024,
            citation_count=1_000_000,
            open_access=True,
            url_pdf="http://x/y.pdf",
            abstract="a",
            n_sources=3,
        )
        score, breakdown = score_paper(p, now_year=2025)
        self.assertLessEqual(score, 100.0)
        self.assertGreater(score, 80.0)
        self.assertEqual(set(breakdown.keys()), {"impact", "freshness", "availability"})
        self.assertEqual(breakdown["availability"], 90.0)

    def test_missing_citations_not_penalized_as_zero(self):
        missing = Paper(source="arxiv", year=2025, citation_count=None)
        zero = Paper(source="arxiv", year=2025, citation_count=0)
        s_missing, b_missing = score_paper(missing, now_year=2025)
        s_zero, b_zero = score_paper(zero, now_year=2025)
        self.assertGreater(b_missing["impact"], b_zero["impact"])
        self.assertGreater(s_missing, s_zero)

    def test_availability_does_not_affect_priority_ranking(self):
        new_sparse = Paper(source="arxiv", title="new", year=2025, citation_count=5)
        old_rich = Paper(
            source="openalex",
            title="old",
            year=2010,
            citation_count=5,
            open_access=True,
            url_pdf="http://x/y.pdf",
            abstract="abs",
            venue="ICML",
            doi="10.1/x",
        )
        ranked = rank_papers([old_rich, new_sparse], now_year=2025)
        self.assertEqual(ranked[0].title, "new")
        self.assertGreater(old_rich.score_breakdown["availability"], new_sparse.score_breakdown["availability"])


class TestRelevance(unittest.TestCase):
    def test_on_topic_beats_off_topic(self):
        on = Paper(source="a", title="Retrieval-Augmented Generation: a survey", year=2023, citation_count=5)
        off = Paper(source="a", title="Medical students and chatbots", year=2025, citation_count=None)
        ranked = rank_papers([off, on], now_year=2025, query="retrieval-augmented generation survey")
        self.assertIs(ranked[0], on)
        self.assertIn("relevance", on.score_breakdown)

    def test_no_query_keeps_old_behavior(self):
        p = Paper(source="a", title="x", year=2025)
        _, b = score_paper(p, now_year=2025)
        self.assertNotIn("relevance", b)

    def test_explicit_subject_caps_known_mismatch(self):
        relevant = Paper(
            source="arxiv",
            title="Retrieval augmented generation",
            year=2022,
            citation_count=1,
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
        wrong_field = Paper(
            source="europepmc",
            title="Retrieval augmented generation in medical education",
            year=2025,
            citation_count=1000,
            subjects=["medicine"],
            subject_evidence=[
                {"subject": "medicine", "source": "europepmc", "native": "Europe PMC", "confidence": 0.95}
            ],
        )
        ranked = rank_papers(
            [wrong_field, relevant],
            now_year=2025,
            query="retrieval augmented generation",
            subjects=("computer-science",),
        )
        self.assertIs(ranked[0], relevant)
        self.assertEqual(wrong_field.score, 25.0)
        self.assertEqual(relevant.score_breakdown["subject"], 15.0)

    def test_unknown_subject_is_not_penalized(self):
        paper = Paper(source="crossref", title="Graph retrieval", year=2025)
        score, breakdown = score_paper(
            paper,
            now_year=2025,
            query="graph retrieval",
            subjects=("computer-science",),
        )
        self.assertGreater(score, 25.0)
        self.assertEqual(breakdown["subject"], 0.0)


if __name__ == "__main__":
    unittest.main()
