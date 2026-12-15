# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

import tempfile
import unittest
from pathlib import Path

from paperrader.domain.models import Paper
from paperrader.storage.library import Store


class TestStoreExternalIds(unittest.TestCase):
    def test_roundtrip_and_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "library.db")
            p = Paper(
                source="openalex",
                title="A Paper",
                doi="10.1000/x",
                external_ids={"openalex": "W1"},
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
            store.upsert(p)
            got, _ = store.get(p.canonical_key())
            self.assertEqual(got.external_ids, {"openalex": "W1"})
            self.assertEqual(got.subjects, ["computer-science"])
            self.assertEqual(got.subject_evidence[0]["source"], "openalex")

            # A second record with the same key adds its own source id.
            q = Paper(
                source="dblp",
                title="A Paper",
                doi="10.1000/x",
                external_ids={"dblp": "conf/x"},
            )
            store.upsert(q)
            got, _ = store.get(p.canonical_key())
            self.assertEqual(got.external_ids, {"openalex": "W1", "dblp": "conf/x"})


if __name__ == "__main__":
    unittest.main()
