# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

import asyncio
import unittest

import httpx

from paperrader.sources.arxiv import ArxivSource, parse_arxiv_feed, strip_arxiv_version
from paperrader.sources.crossref import CrossrefSource
from paperrader.sources.dblp import DblpSource
from paperrader.sources.europepmc import EuropePmcSource
from paperrader.sources.ieee import IeeeSource
from paperrader.sources.openalex import OpenAlexSource
from paperrader.sources.semantic_scholar import SemanticScholarSource
from paperrader.sources.zenodo import ZenodoSource


def _run(coro):
    return asyncio.run(coro)


class TestCrossrefSource(unittest.TestCase):
    def test_parses_items(self):
        payload = {
            "message": {
                "items": [
                    {
                        "title": ["A <b>Title</b>"],
                        "DOI": "10.1000/abc",
                        "published": {"date-parts": [[2021, 5]]},
                    }
                ]
            }
        }

        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.url.params["rows"], "3")
            return httpx.Response(200, json=payload)

        async def go():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
                return await CrossrefSource(c).search("x", limit=3)

        papers = _run(go())
        self.assertEqual(len(papers), 1)
        self.assertEqual(papers[0].doi.lower(), "10.1000/abc")
        self.assertEqual(papers[0].year, 2021)

    def test_http_error_raises(self):
        async def go():
            transport = httpx.MockTransport(lambda r: httpx.Response(404))
            async with httpx.AsyncClient(transport=transport) as c:
                await CrossrefSource(c).search("x")

        with self.assertRaises(httpx.HTTPStatusError):
            _run(go())


class TestDblpSource(unittest.TestCase):
    def test_conference_record(self):
        payload = {"result": {"hits": {"hit": {"info": {
            "title": "A Conference Paper.", "authors": {"author": [{"text": "Ada Lovelace"}, "Bob"]},
            "year": "2024", "venue": "SIGIR", "doi": "10.1145/1234.5678",
            "key": "conf/sigir/paper", "ee": "https://doi.org/10.1145/1234.5678",
        }}}}}

        def handler(request):
            self.assertEqual(request.url.params["q"], "q")
            self.assertEqual(request.url.params["format"], "json")
            return httpx.Response(200, json=payload)

        paper = _search(DblpSource, handler)[0]
        self.assertEqual(paper.venue, "SIGIR")
        self.assertEqual(paper.title, "A Conference Paper")
        self.assertEqual(paper.external_ids["dblp"], "conf/sigir/paper")


class TestIeeeSource(unittest.TestCase):
    def test_query_uses_api_key_and_parses_metadata(self):
        payload = {"articles": [{
            "title": "Conference Paper", "authors": {"authors": [{"full_name": "Ada Lovelace"}]},
            "publication_year": "2023", "publication_title": "IEEE Conference",
            "doi": "10.1109/example", "article_number": "42", "content_type": "Conferences",
            "html_url": "https://ieeexplore.ieee.org/document/42",
        }]}

        def handler(request):
            self.assertEqual(request.url.params["apikey"], "private-key")
            self.assertEqual(request.url.params["querytext"], "q")
            return httpx.Response(200, json=payload)

        paper = _search(IeeeSource, handler, api_key="private-key")[0]
        self.assertEqual(paper.doi, "10.1109/example")
        self.assertEqual(paper.external_ids["ieee"], "42")
        self.assertIsNone(paper.url_pdf)

    def test_title_query_and_errors_do_not_expose_key(self):
        async def go(handler, title):
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                return await IeeeSource(client, "private-key").search_title(title)

        def success(request):
            self.assertEqual(request.url.params["article_title"], "A Title")
            return httpx.Response(200, json={"articles": []})

        self.assertEqual(_run(go(success, "A Title")), [])
        with self.assertRaisesRegex(RuntimeError, "IEEE Xplore HTTP 429") as error:
            _run(go(lambda request: httpx.Response(429, request=request), "A Title"))
        self.assertNotIn("private-key", str(error.exception))


def _search(source_cls, handler, *args, **kw):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await source_cls(c, *args, **kw).search("q", limit=2)

    return _run(go())


ARXIV_FEED = """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
<entry>
  <title>Attention
   Is All</title>
  <summary> An abstract.  </summary>
  <published>2017-06-12T00:00:00Z</published>
  <author><name>A. One</name></author><author><name>B. Two</name></author>
  <link rel="alternate" href="http://arxiv.org/abs/1706.03762v5"/>
  <link type="application/pdf" href="http://arxiv.org/pdf/1706.03762v5"/>
  <arxiv:doi>10.1000/att</arxiv:doi>
  <category term="cs.CL"/>
</entry>
</feed>"""


class TestArxiv(unittest.TestCase):
    def test_strip_version(self):
        self.assertEqual(strip_arxiv_version("2401.00001v2"), "2401.00001")

    def test_parse(self):
        p = parse_arxiv_feed(ARXIV_FEED)[0]
        self.assertEqual(p.title, "Attention Is All")
        self.assertEqual(p.authors, ["A. One", "B. Two"])
        self.assertEqual(p.arxiv_id, "1706.03762")
        self.assertEqual(p.year, 2017)
        self.assertEqual(p.doi, "10.1000/att")
        self.assertTrue(p.full_text)
        self.assertEqual(p.subjects, ["computer-science.natural-language-processing"])

    def test_search(self):
        papers = _search(ArxivSource, lambda r: httpx.Response(200, text=ARXIV_FEED))
        self.assertEqual(len(papers), 1)

    def test_title_search_uses_title_field(self):
        async def go():
            def handler(request):
                self.assertEqual(request.url.params["search_query"], 'ti:"Attention Is All You Need"')
                return httpx.Response(200, text=ARXIV_FEED)

            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                return await ArxivSource(client).search_title("Attention Is All You Need", limit=3)

        self.assertEqual(len(_run(go())), 1)


class TestOpenAlex(unittest.TestCase):
    def test_parse(self):
        work = {
            "id": "https://openalex.org/W1",
            "title": "T",
            "doi": "https://doi.org/10.1/x",
            "publication_year": 2020,
            "cited_by_count": 7,
            "abstract_inverted_index": {"world": [1], "hello": [0]},
            "authorships": [{"author": {"display_name": "Ada"}}],
            "open_access": {"is_oa": True},
            "best_oa_location": {"pdf_url": "https://x/p.pdf"},
            "locations": [{"landing_page_url": "https://arxiv.org/abs/2001.00001v2"}],
            "primary_location": {"source": {"display_name": "Nature"}},
            "topics": [
                {
                    "display_name": "Artificial intelligence",
                    "score": 0.91,
                    "domain": {"display_name": "Computer Science"},
                }
            ],
        }
        papers = _search(OpenAlexSource, lambda r: httpx.Response(200, json={"results": [work]}))
        p = papers[0]
        self.assertEqual(p.doi, "10.1/x")
        self.assertEqual(p.abstract, "hello world")
        self.assertEqual(p.arxiv_id, "2001.00001")
        self.assertEqual(p.venue, "Nature")
        self.assertEqual(p.external_ids["openalex"], "https://openalex.org/W1")
        self.assertTrue(p.full_text)
        self.assertEqual(p.subjects, ["computer-science"])

    def test_empty(self):
        self.assertEqual(_search(OpenAlexSource, lambda r: httpx.Response(200, json={})), [])


class TestSemanticScholar(unittest.TestCase):
    def test_parse_and_key_header(self):
        seen = {}

        def handler(request):
            seen["key"] = request.headers.get("x-api-key")
            item = {
                "paperId": "abc",
                "title": "T",
                "authors": [{"name": "Ada"}],
                "year": 2022,
                "externalIds": {"DOI": "10.2/y", "ArXiv": "2201.00002"},
                "citationCount": 3,
                "isOpenAccess": True,
                "openAccessPdf": {"url": "https://x/a.pdf"},
                "fieldsOfStudy": ["Computer Science"],
            }
            return httpx.Response(200, json={"data": [item]})

        p = _search(SemanticScholarSource, handler, api_key="k")[0]
        self.assertEqual(seen["key"], "k")
        self.assertEqual(p.doi, "10.2/y")
        self.assertEqual(p.arxiv_id, "2201.00002")
        self.assertEqual(p.url_pdf, "https://x/a.pdf")
        self.assertEqual(p.subjects, ["computer-science"])

    def test_no_key_header(self):
        seen = {}

        def handler(request):
            seen["key"] = request.headers.get("x-api-key")
            return httpx.Response(200, json={"data": None})

        self.assertEqual(_search(SemanticScholarSource, handler), [])
        self.assertIsNone(seen["key"])


class TestEuropePmc(unittest.TestCase):
    def test_parse(self):
        rec = {
            "title": "T",
            "authorString": "Doe J, Roe R",
            "pubYear": "2019",
            "journalTitle": "J",
            "doi": "10.3/z",
            "pmid": "123",
            "isOpenAccess": "Y",
            "citedByCount": 4,
            "meshHeadingList": {"meshHeading": [{"descriptorName": "Humans"}]},
            "fullTextUrlList": {"fullTextUrl": [{"documentStyle": "pdf", "url": "https://x/e.pdf"}]},
        }
        handler = lambda r: httpx.Response(200, json={"resultList": {"result": [rec]}})  # noqa: E731
        p = _search(EuropePmcSource, handler)[0]
        self.assertEqual(p.authors, ["Doe J", "Roe R"])
        self.assertEqual(p.year, 2019)
        self.assertTrue(p.open_access)
        self.assertEqual(p.url_landing, "https://doi.org/10.3/z")
        self.assertEqual(p.url_pdf, "https://x/e.pdf")
        self.assertEqual(p.subjects, ["medicine"])

    def test_pmid_landing_when_no_doi(self):
        rec = {"title": "T", "pmid": "9"}
        handler = lambda r: httpx.Response(200, json={"resultList": {"result": [rec]}})  # noqa: E731
        p = _search(EuropePmcSource, handler)[0]
        self.assertEqual(p.url_landing, "https://europepmc.org/article/MED/9")
        self.assertFalse(p.open_access)
        self.assertEqual(p.subjects, [])


class TestZenodo(unittest.TestCase):
    def test_parse(self):
        hit = {
            "id": 42,
            "links": {"self_html": "https://zenodo.org/records/42"},
            "metadata": {
                "title": "Data",
                "creators": [{"name": "Ada"}],
                "description": "<p>Hello   <b>world</b></p>",
                "publication_date": "2023-04-01",
                "doi": "10.5281/zenodo.42",
                "access_right": "open",
                "resource_type": {"title": "Dataset"},
            },
            "files": [{"key": "a.csv"}, {"key": "P.PDF", "links": {"self": "https://x/p"}}],
        }
        handler = lambda r: httpx.Response(200, json={"hits": {"hits": [hit]}})  # noqa: E731
        p = _search(ZenodoSource, handler)[0]
        self.assertEqual(p.abstract, "Hello world")
        self.assertEqual(p.year, 2023)
        self.assertEqual(p.venue, "Dataset")
        self.assertEqual(p.url_pdf, "https://x/p")
        self.assertTrue(p.open_access)
        self.assertEqual(p.external_ids["zenodo"], "42")


class TestRetry(unittest.TestCase):
    def test_retries_then_succeeds(self):
        import paperrader.sources.base as base

        calls = {"n": 0}

        def handler(request):
            calls["n"] += 1
            if calls["n"] < 2:
                return httpx.Response(429, headers={"Retry-After": "0"})
            return httpx.Response(200, json={"results": []})

        self.assertEqual(_search(OpenAlexSource, handler), [])
        self.assertEqual(calls["n"], 2)
        self.assertEqual(base.MAX_RETRIES, 2)


if __name__ == "__main__":
    unittest.main()
