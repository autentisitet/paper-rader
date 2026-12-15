# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

import unittest

from paperrader.domain.subjects import arxiv_subject, normalize_subject, subject_matches


class TestSubjects(unittest.TestCase):
    def test_arxiv_mapping(self):
        self.assertEqual(arxiv_subject("cs.IR"), "computer-science.information-retrieval")
        self.assertEqual(arxiv_subject("math.OC"), "mathematics")
        self.assertEqual(arxiv_subject("quant-ph"), "physics.quantum")

    def test_normalize_alias(self):
        self.assertEqual(normalize_subject("CS"), "computer-science")
        self.assertEqual(normalize_subject("Computer Science"), "computer-science")

    def test_hierarchical_match(self):
        self.assertTrue(subject_matches("computer-science.information-retrieval", "computer-science"))
        self.assertFalse(subject_matches("medicine", "computer-science"))


if __name__ == "__main__":
    unittest.main()
