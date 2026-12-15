# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

import tempfile
import unittest
from pathlib import Path

from paperrader.storage.topics import TopicStore
from paperrader.track.config import Topic, TrackConfigError


class TestTopicStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = TopicStore(Path(self.tmp.name) / "track.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_add_get_and_tree_depth(self):
        self.store.add(Topic(id="cv", name="Computer Vision"))
        self.store.add(Topic(id="cv.multimodal", name="Multimodal", parent="cv", any=["x"]))
        tree = self.store.tree()
        self.assertEqual({t.id: d for d, t in tree}, {"cv": 0, "cv.multimodal": 1})

    def test_parent_must_exist(self):
        with self.assertRaises(TrackConfigError):
            self.store.add(Topic(id="orphan", name="Orphan", parent="nope"))

    def test_remove_cascades(self):
        self.store.add(Topic(id="a", name="A"))
        self.store.add(Topic(id="a.b", name="B", parent="a"))
        self.store.add(Topic(id="a.b.c", name="C", parent="a.b"))
        self.store.remove("a")
        self.assertEqual(self.store.list_all(), [])

    def test_enable_disable_and_update(self):
        self.store.add(Topic(id="t", name="T", any=["a", "b"]))
        self.store.set_enabled("t", False)
        self.assertFalse(self.store.get("t").enabled)
        self.store.update("t", {"enabled": True, "any_terms": ["x"], "sources": ["arxiv"]})
        t = self.store.get("t")
        self.assertTrue(t.enabled)
        self.assertEqual(t.any, ["x"])
        self.assertEqual(t.sources, ["arxiv"])

    def test_apply_file_upserts(self):
        path = Path(self.tmp.name) / "topics.toml"
        path.write_text(
            """
[[topics]]
id = "cv"
name = "Computer Vision"

[[topics]]
id = "cv.sod"
name = "Small Object Detection"
parent = "cv"
enabled = true
any = ["small object detection"]
""",
            encoding="utf-8",
        )
        added, updated = self.store.apply_file(path)
        self.assertEqual((added, updated), (2, 0))
        self.assertTrue(self.store.get("cv.sod").enabled)
        # Re-applying updates the existing node instead of duplicating it.
        added, updated = self.store.apply_file(path)
        self.assertEqual((added, updated), (0, 2))



    def test_normalize_and_explicit_aliases(self):
        from paperrader.storage.topics import normalize_topic_name

        self.assertEqual(normalize_topic_name("ＬＬＭ-Agent!! "), "llm agent")
        self.store.add(Topic(id="ai.agent", name="Agent"))
        self.store.add(Topic(id="ai.llm_agent", name="LLM Agent"))

        with self.assertRaises(TrackConfigError):
            self.store.add(Topic(id="ai.llm_agent_dup", name="llm-agent"))

        self.store.add_alias("ai.llm_agent", "LLM Agents")
        self.assertEqual(self.store.resolve_name("llm agents"), "ai.llm_agent")
        self.assertEqual(self.store.list_aliases("ai.llm_agent"), [("LLM Agents", "ai.llm_agent")])

        with self.assertRaises(TrackConfigError):
            self.store.add(Topic(id="ai.llm_agents", name="LLM Agents"))

        self.assertTrue(self.store.remove_alias("LLM Agents"))
        self.assertIsNone(self.store.resolve_name("llm agents"))

if __name__ == "__main__":
    unittest.main()
