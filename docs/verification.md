# Verify citations

## Contents

- [Input](#input)
- [Result statuses](#result-statuses)
- [Limits](#limits)

---

## Input

`paperrader verify` uses the existing academic-source search and deduplication pipeline to check
an exact title or DOI against returned metadata. It does not download PDFs, write to the paper
library, or change topic subscriptions.

```bash
paperrader verify "Attention Is All You Need" --sources arxiv
paperrader verify "10.1000/example" --sources crossref,openalex
paperrader verify "Complete paper title | 10.1000/example"
```

The desktop **Verify citations** mode accepts one full title, DOI, or `Title | DOI` per line, up to
five lines. It does not guess how to split arbitrary formatted bibliographies into fields.

---

## Result statuses

| Status | Meaning |
| --- | --- |
| `matched` | An exact title or DOI was found; if both were supplied, both must identify the same returned record |
| `conflict` | A returned DOI points to a different title, or an exact title has a different returned DOI |
| `unconfirmed` | At least one source responded, but no returned candidate met the exact comparison |
| `unavailable` | Every selected source failed; this attempt cannot establish a match |

Title matching folds case, accents, and punctuation. Similar topics, paraphrased titles, and
substring matches are **not** considered exact. A `matched` status confirms only the returned
title/DOI metadata, not that the cited authors, year, venue, or scientific claims are correct.

---

## Limits

- No match does **not** prove a reference is fabricated. Coverage, rate limits, result caps, and
  preprint/published-title differences can prevent confirmation.
- Check conflicts against the source record before treating two works as the same publication.
- When available, provide both the complete title and DOI; title-only matches can be ambiguous.
- Desktop batches are limited to five entries to limit API requests. Parsing arbitrary reference
  styles and verifying every citation field require separate, structured input and tests.
