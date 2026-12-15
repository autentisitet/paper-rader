# Reading-priority scoring

## Contents

- [Base dimensions](#base-dimensions)
- [Query relevance](#query-relevance)
- [Subject affinity](#subject-affinity)
- [Interpretation and limits](#interpretation-and-limits)

`paperrader/core/quality.py` calculates a transparent reading-priority score from returned
metadata. It is a local curation heuristic, **not** a scientific-quality rating.

---

## Base dimensions

| Dimension | Range | Rule |
| --- | --- | --- |
| `impact` | 0–50 | Log-scaled citations per publication year; missing citation metadata receives 5 points |
| `freshness` | 0–50 | Exponential decay by publication age; unknown year receives 15 points |
| `availability` | 0–100 | OA, PDF, abstract, venue, and DOI/arXiv metadata; shown but not included in priority |

Without a query, the priority is `impact + freshness`, capped at 100. This applies to processes
such as scheduled tracking that do not have one interactive user query.

---

## Query relevance

Interactive searches calculate `relevance` (0–40) from query-term coverage in the title and
abstract. A title hit has twice the weight of an abstract hit; a full multiword phrase in the
title receives a bonus. If fewer than 60% of the query's core terms occur, relevance is capped at
12. Common English stop words and terms shorter than three characters are ignored.

```text
relevance + 0.6 × (impact + freshness)
```

The total is capped at 100. The lexical match is still a simple heuristic: it does not implement
BM25, stemming, or semantic reranking. Separate source rankings are also combined with Reciprocal
Rank Fusion (RRF), adding up to 10 points when source-rank information is available.

---

## Subject affinity

Specify one or more canonical subjects explicitly:

```bash
paperrader search "RAG evaluation" --subject computer-science.information-retrieval
paperrader search "graph learning" --subject computer-science,mathematics
```

Subject evidence comes from arXiv categories, OpenAlex topics/domains, Semantic Scholar fields of
study, and Europe PMC MeSH headings. Records keep the source, original label, and confidence.
Matching a requested field or its parent/child receives 15 points. A high-confidence mismatch
caps the final score at 25; missing subject metadata is not penalized. If `--subject` is omitted,
subjects are stored and shown but do not affect ranking.

---

## Interpretation and limits

`score_breakdown`, `subjects`, and `subject_evidence` are stored in `library.db`; digest reports
display the score dimensions. An RRF bonus favors records ranked highly by multiple sources, but
it cannot compensate for limited source recall or failed APIs. Citation rates differ across fields;
`impact` is not field-normalized. Subject mappings are a small taxonomy, not a complete ontology,
and interdisciplinary papers can correctly have multiple tags. An agent or reader must still
curate the results.
