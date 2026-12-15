# Platform search syntax

## Contents

- [arXiv search](#arxiv-search)
- [OpenAlex search](#openalex-search)
- [DBLP search](#dblp-search)
- [IEEE Xplore search](#ieee-xplore-search)
- [Crossref search](#crossref-search)
- [Semantic Scholar search](#semantic-scholar-search)
- [Europe PMC search](#europe-pmc-search)
- [Zenodo search](#zenodo-search)

These are the platforms' **native query grammars**. `paperrader search` accepts a topic string;
each adapter submits it according to that source's API. The scheduled tracker constructs native
queries for its supported platforms. Do not assume every example below passes unchanged through
the interactive CLI.

---

## arXiv search

Field prefixes, uppercase Boolean operators (`AND`, `OR`, `ANDNOT`), and quoted phrases:

```text
cat:cs.LG AND (ti:"diffusion model" OR abs:diffusion) ANDNOT au:bengio
submittedDate:[202601010000 TO 202601312359]
```

Common fields are `ti:` (title), `au:` (author), `abs:` (abstract), `cat:` (category), and
`all:` (all fields). Exact-title verification uses a title-field query.

---

## OpenAlex search

`search=` supports text and operators (`AND`, `OR`, `NOT`); `filter=` uses comma-separated
AND conditions, pipe-separated OR values, and `!` for NOT:

```text
search="retrieval augmented generation" OR RAG
filter=from_publication_date:2026-01-01,to_publication_date:2026-12-31,type:article|preprint,primary_topic.field.id:17
```

Text filter keys include `title.search:`, `abstract.search:`, `fulltext.search:`, and
`default.search:`.

---

## DBLP search

Prefixes include `year:`, `author:`, `venue:`, `type:`, and `stream:`; `$` requests an exact term.
DBLP no longer supports its older phrase operator or Boolean `NOT`; its default matching is
case-insensitive prefix search.

```text
transformer year:2024:
author:Yoshua_Bengio$
```

DBLP-operated mirrors include `dblp.uni-trier.de` and `dblp.dagstuhl.de`.

---

## IEEE Xplore search

Configure `IEEE_XPLORE_API_KEY` in `.env`. Interactive search submits a `querytext` parameter to
IEEE's official metadata API. Citation checking uses its `article_title` or `doi` parameter;
this integration does not scrape or download paywalled full text.

---

## Crossref search

Crossref does **not** support Boolean operators in the free-text query. Useful parameters include
`query` (general), `query.bibliographic` (bibliographic fields), `query.author` (author), and
`filter=` for conditions such as `type:journal-article` or `from-pub-date:2026-01-01`.

---

## Semantic Scholar search

The search endpoint accepts plain text rather than a special query language. Filtering uses API
parameters such as year, venue, field of study, and availability:

```text
query=transformer&year=2024-2026&venue=NeurIPS&fieldsOfStudy=Computer Science&openAccessPdf
```

---

## Europe PMC search

Its Lucene-style query grammar supports `TITLE:`, `ABSTRACT:`, `AUTH:`, `PUB_YEAR:`, Boolean
operators, parentheses, and ranges:

```text
TITLE:"gene editing" AND PUB_YEAR:[2020 TO 2024] NOT AUTH:"Smith J"
```

---

## Zenodo search

The record API uses Elasticsearch-style `query_string` syntax:

```text
title:"LLM agent" AND keywords:artificial-intelligence
```

Common fields include `title:`, `creators.name:`, `doi:`, `keywords:`, and `communities:`.
