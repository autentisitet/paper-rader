# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

import asyncio
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from paperrader.domain.config import Config
from paperrader.domain.models import Paper
from paperrader.export.zotero import item_matches
from paperrader.storage.library import Store
from paperrader.storage.state import TrackState
from paperrader.track.config import TrackConfigError, load_track_config, parse_sources, parse_topics
from paperrader.track.http import RateLimitedClient
from paperrader.track.platforms import parse_dblp_hit
from paperrader.track.query import arxiv_query, match_topic, openalex_search, venue_ok
from paperrader.track.runner import compute_window, run_topic, zotero_tags

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 13, 1, 0, tzinfo=UTC)


def topic(**kw):
    raw = {"id": "agents", "name": "Agents", "any": ["LLM agent", "tool use"], **kw}
    topics, _ = parse_topics({"topics": [raw]})
    return topics[0]


ATOM = """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom">
 <entry>
  <title>An LLM Agent for Tool Use</title>
  <summary>We study tool use.</summary>
  <published>2026-12-12T10:00:00Z</published>
  <author><name>Ada Lovelace</name></author>
  <link rel="alternate" href="http://arxiv.org/abs/2612.00001v2"/>
  <link type="application/pdf" href="http://arxiv.org/pdf/2612.00001v2"/>
 </entry>
 <entry>
  <title>Unrelated Vision Paper</title>
  <summary>Images.</summary>
  <published>2026-12-12T10:00:00Z</published>
  <link rel="alternate" href="http://arxiv.org/abs/2612.00002v1"/>
 </entry>
</feed>"""


class TestConfig(unittest.TestCase):
    def test_example_files_load(self):
        wc = load_track_config(ROOT / "cli-config/sources.toml", ROOT / "cli-config/topics.example.toml")
        self.assertEqual(set(wc.sources), {"arxiv", "openalex", "dblp"})
        self.assertTrue(wc.topic("cv.multimodal").arxiv_categories)

    def test_packaged_defaults_exist_and_match_repo_examples(self):
        import tomllib
        from importlib import resources

        for name in ("sources.toml", "topics.example.toml"):
            bundled = resources.files("paperrader").joinpath("config", name)
            self.assertTrue(bundled.is_file())
            repo = ROOT / "cli-config" / name
            if repo.is_file():
                self.assertEqual(bundled.read_text(encoding="utf-8"), repo.read_text(encoding="utf-8"))
        with resources.as_file(resources.files("paperrader").joinpath("config", "sources.toml")) as path:
            sources = parse_sources(tomllib.loads(path.read_text(encoding="utf-8")))
        self.assertTrue(sources["arxiv"].enabled)
        with resources.as_file(resources.files("paperrader").joinpath("config", "topics.example.toml")) as path:
            topics, _ = parse_topics(tomllib.loads(path.read_text(encoding="utf-8")))
        self.assertTrue(any(topic.id == "cv.multimodal" for topic in topics))

    def test_rejects_unknown_source(self):
        with self.assertRaises(TrackConfigError):
            parse_sources({"sources": {"scholar": {}}})
        with self.assertRaises(TrackConfigError):
            parse_topics({"topics": [{"id": "x", "any": ["a"], "sources": ["scholar"]}]})

    def test_duplicate_ids_rejected(self):
        with self.assertRaises(TrackConfigError):
            parse_topics({"topics": [{"id": "x", "any": ["a"]}, {"id": "x", "any": ["b"]}]})

    def test_parent_is_parsed(self):
        topics, _ = parse_topics({
            "topics": [
                {"id": "cv", "name": "Computer Vision"},
                {"id": "cv.multimodal", "parent": "cv", "any": ["multimodal detection"]},
            ]
        })
        self.assertEqual(topics[0].parent, "")
        self.assertEqual(topics[1].parent, "cv")
        self.assertEqual(topics[1].any, ["multimodal detection"])

    def test_default_collection(self):
        self.assertEqual(topic().zotero_collection, "PaperRadar/Agents")


class TestQuery(unittest.TestCase):
    def test_arxiv_query(self):
        t = topic(arxiv_categories=["cs.AI", "cs.CL"], all=["benchmark"], exclude=["survey"])
        q = arxiv_query(t, NOW - timedelta(days=1), NOW)
        self.assertEqual(
            q,
            '(cat:cs.AI OR cat:cs.CL) AND (all:"LLM agent" OR all:"tool use") AND '
            "all:benchmark AND submittedDate:[202612120100 TO 202612130100] ANDNOT all:survey",
        )

    def test_openalex_search(self):
        t = topic(exclude=["medical"])
        self.assertEqual(openalex_search(t), '("LLM agent" OR "tool use") NOT medical')

    def test_match_weights_title_over_abstract(self):
        t = topic(min_match=2)
        self.assertTrue(match_topic(t, Paper(source="x", title="LLM Agents? An LLM agent study")).ok)
        self.assertFalse(match_topic(t, Paper(source="x", title="X", abstract="an LLM agent")).ok)
        self.assertTrue(match_topic(t, Paper(source="x", title="X", abstract="LLM agent with tool use")).ok)

    def test_match_exclude_and_all(self):
        t = topic(all=["benchmark"], exclude=["survey"])
        self.assertFalse(match_topic(t, Paper(source="x", title="LLM agent benchmark survey")).ok)
        self.assertFalse(match_topic(t, Paper(source="x", title="LLM agent")).ok)
        self.assertTrue(match_topic(t, Paper(source="x", title="LLM agent benchmark")).ok)

    def test_word_boundaries(self):
        t = topic(any=["RAG"])
        self.assertFalse(match_topic(t, Paper(source="x", title="Storage fragments")).ok)
        self.assertTrue(match_topic(t, Paper(source="x", title="Better RAG")).ok)

    def test_venue(self):
        t = topic(venues=["ICLR"])
        self.assertTrue(venue_ok(t, "ICLR"))
        self.assertFalse(venue_ok(t, "CoRR"))


class TestParsers(unittest.TestCase):
    def test_dblp_hit(self):
        p = parse_dblp_hit({
            "title": "Agents Everywhere.",
            "authors": {"author": [{"text": "Ada Lovelace 0001"}, {"text": "Alan Turing"}]},
            "venue": "ICLR",
            "year": "2026",
            "ee": "https://arxiv.org/abs/2601.00001v3",
        })
        self.assertEqual(p.title, "Agents Everywhere")
        self.assertEqual(p.authors, ["Ada Lovelace", "Alan Turing"])
        self.assertEqual(p.arxiv_id, "2601.00001")
        self.assertEqual(p.year, 2026)

    def test_dblp_single_author_object(self):
        p = parse_dblp_hit({"title": "T", "authors": {"author": {"text": "Solo"}}})
        self.assertEqual(p.authors, ["Solo"])


class TestStateAndWindow(unittest.TestCase):
    def test_window(self):
        t = topic(lookback_days=3)
        self.assertEqual(compute_window(t, None, NOW, 1), (NOW - timedelta(days=3), NOW))
        last = NOW - timedelta(days=1)
        self.assertEqual(compute_window(t, last, NOW, 1), (last - timedelta(days=1), NOW))

    def test_hits_are_deduplicated(self):
        with tempfile.TemporaryDirectory() as d:
            s = TrackState(Path(d) / "w.db")
            self.assertTrue(s.add_hit("t", "arxiv:1", 2, ["a"]))
            self.assertFalse(s.add_hit("t", "arxiv:1", 2, ["a"]))
            self.assertTrue(s.add_hit("u", "arxiv:1", 2, ["a"]))
            s.mark_hit("t", "arxiv:1", "synced")
            self.assertEqual([h.topic_id for h in s.pending_hits()], ["u"])


class TestRunTopic(unittest.TestCase):
    def test_incremental_run_with_mock_transport(self):
        calls = []

        def handler(request):
            calls.append(request)
            return httpx.Response(200, text=ATOM)

        async def go(state, store, wc):
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
                clients = {"arxiv": RateLimitedClient(c, 0)}
                return await run_topic(wc.topics[0], wc, Config(library_dir=Path(d)),
                                       state, store, clients, now=NOW)

        from paperrader.track.config import TrackConfig
        t = topic(sources=["arxiv"], min_match=2)
        wc = TrackConfig(sources=parse_sources({}), topics=[t], defaults=parse_topics({})[1])
        with tempfile.TemporaryDirectory() as d:
            state, store = TrackState(Path(d) / "w.db"), Store(Path(d) / "l.db")
            r1 = asyncio.run(go(state, store, wc))
            self.assertEqual([p.arxiv_id for p in r1.new], ["2612.00001"])
            self.assertEqual(r1.n_fetched, 2)
            r2 = asyncio.run(go(state, store, wc))
            self.assertEqual(r2.new, [])
            self.assertEqual(state.last_success_end("agents"), NOW)
            self.assertEqual(calls[0].url.params["sortBy"], "submittedDate")


class TestZoteroHelpers(unittest.TestCase):
    def test_tags(self):
        t = topic(zotero_tags=["ai"])
        p = Paper(source="arxiv+openalex")
        self.assertEqual(zotero_tags(t, p),
                         ["paperrader", "topic/agents", "ai", "source/arxiv", "source/openalex"])

    def test_item_matches(self):
        p = Paper(source="x", doi="10.1/ABC", arxiv_id="2601.00001")
        self.assertTrue(item_matches({"DOI": "10.1/abc"}, p))
        self.assertTrue(item_matches({"archiveID": "arXiv:2601.00001"}, p))
        self.assertTrue(item_matches({"extra": "arXiv: 2601.00001"}, p))
        self.assertFalse(item_matches({"DOI": "10.1/other", "title": "x"}, p))


if __name__ == "__main__":
    unittest.main()
