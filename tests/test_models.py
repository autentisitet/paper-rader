# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

import unittest

from paperrader.domain.models import Paper, normalize_title, safe_filename_stem, slugify


class TestNormalizeTitle(unittest.TestCase):
    def test_strips_punctuation_and_case(self):
        self.assertEqual(normalize_title("The Cat's Cradle!"), "thecatscradle")

    def test_strips_accents(self):
        self.assertEqual(normalize_title("Étude naïve"), "etudenaive")


class TestCanonicalKey(unittest.TestCase):
    def test_doi_priority(self):
        p = Paper(source="a", doi=" 10.1000/XYZ ", arxiv_id="1234.5678")
        self.assertEqual(p.canonical_key(), "doi:10.1000/xyz")

    def test_arxiv_fallback(self):
        p = Paper(source="a", arxiv_id="1234.5678")
        self.assertEqual(p.canonical_key(), "arxiv:1234.5678")

    def test_title_fallback(self):
        p1 = Paper(source="a", title="A B C")
        p2 = Paper(source="b", title="A! B? C.")
        self.assertEqual(p1.canonical_key(), p2.canonical_key())

    def test_external_ids_roundtrip(self):
        p = Paper(
            source="a",
            title="X",
            external_ids={"openalex": "W1", "dblp": "conf/x"},
            subjects=["computer-science"],
            subject_evidence=[{"subject": "computer-science", "source": "a", "native": "cs", "confidence": 1.0}],
        )
        restored = Paper.from_dict(p.to_dict())
        self.assertEqual(restored.external_ids, p.external_ids)
        self.assertEqual(restored.subjects, p.subjects)
        self.assertEqual(restored.subject_evidence, p.subject_evidence)


class TestProxyEnv(unittest.TestCase):
    def test_socks_scheme_rewritten(self):
        from paperrader.domain.config import normalize_proxy_env

        env = {"ALL_PROXY": "socks://127.0.0.1:1", "HTTP_PROXY": "http://127.0.0.1:2"}
        normalize_proxy_env(env)
        self.assertEqual(env["ALL_PROXY"], "socks5://127.0.0.1:1")
        self.assertEqual(env["HTTP_PROXY"], "http://127.0.0.1:2")


class TestSafeFilenames(unittest.TestCase):
    def test_windows_forbidden_characters_are_replaced(self):
        stem = safe_filename_stem('10.1000/a:b?c*d"e<f>g|h\\i')
        self.assertEqual(stem, "10.1000_a_b_c_d_e_f_g_h_i")

    def test_reserved_names_and_trailing_dots_are_neutralized(self):
        self.assertEqual(safe_filename_stem("CON"), "_CON")
        self.assertEqual(safe_filename_stem("nul.txt"), "_nul.txt")
        self.assertEqual(safe_filename_stem("..."), "untitled")
        self.assertEqual(slugify("CON"), "_CON")


if __name__ == "__main__":
    unittest.main()
