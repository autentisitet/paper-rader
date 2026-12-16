# Academic sources

## Contents

- [Structured API sources](#structured-api-sources)
- [Browser-only searches](#browser-only-searches)
- [Concept background](#concept-background)
- [Data use](#data-use)

---

## Structured API sources

Interactive search adapters live in `paperrader/sources/`. Scheduled tracking registers its
platform URLs, rate limits, and caps in `cli-config/sources.toml`, with fetchers in
`paperrader/track/platforms.py`. SQLite stores the topic tree and run state, not platform
registrations.

| Source | Coverage | Key | Structured API |
| --- | --- | --- | --- |
| arXiv | Preprints in physics, mathematics, CS, biology, and other fields | None | `export.arxiv.org/api/query` (Atom) |
| OpenAlex | Aggregated scholarly works, including articles and preprints | None; mailto recommended | `api.openalex.org/works` (JSON) |
| DBLP | Computer-science journals and conferences | None | `dblp.org/search/publ/api` (JSON) |
| Crossref | DOI-registered articles, proceedings, books, and other works | None; mailto recommended | `api.crossref.org/works` (JSON) |
| Semantic Scholar | Research papers and preprints | Optional for higher limits | `api.semanticscholar.org/graph/v1/paper/search` (JSON) |
| Europe PMC | Biomedical literature and preprints | None | `www.ebi.ac.uk/europepmc/webservices/rest/search` (JSON) |
| Zenodo | Deposited papers, datasets, software, and other research objects | None | `zenodo.org/api/records` (JSON) |
| IEEE Xplore | IEEE journal and conference metadata | `IEEE_XPLORE_API_KEY` required | `ieeexploreapi.ieee.org/api/v1/search/articles` (JSON) |

The seven default interactive search sources do not require keys. IEEE Xplore only appears when
its key is configured in `.env`; the integration fetches metadata, not paywalled full-text PDFs.
Scheduled tracking currently uses arXiv, OpenAlex, and DBLP, independently of interactive search.

---

## Browser-only searches

Google Scholar and ACM Digital Library are **not** automatic data sources. The desktop buttons
open the current query in a system browser only; they do not scrape the page or import its results.
ACM and IEEE conference works may still appear via DBLP, OpenAlex, or Crossref metadata, which is
indirect coverage rather than direct access to ACM DL.

The interactive Google Scholar site is not integrated as a supported structured search API in
this project. Automating its HTML pages would break the API-only design and create brittle,
rate-limited retrieval. ACM DL is also not directly queried: the project has no configured
official ACM DL integration, and should not imply that DBLP or Crossref results came from ACM's
site. The browser links keep both platforms available for manual checking without mislabeling
them as searchable paper sources.

---

## Concept background

Wikipedia is a **separate encyclopedia lookup**, not the eighth default academic-paper source.
`paperrader background "graph theory" --language en` and the desktop Background view query the
English or Chinese Wikipedia REST search endpoint after `PAPERRADER_MAILTO` identifies the client.
The result contains titles, short descriptions, excerpts, and page links. No Wikipedia page is
stored as a `Paper`, ranked with academic works, or accepted as proof that a citation exists.

---

## Data use

Not every source returns only papers: aggregators and repositories also include chapters, figures,
software, and datasets. The project uses structured APIs rather than scraping HTML pages. Respect
each provider's API terms and rate limits; a metadata license does not automatically grant rights
to redistribute an associated PDF or abstract.
