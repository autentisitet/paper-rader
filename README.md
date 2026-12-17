# paperrader

<p align="center"><img src="desktop/build/icon.png" alt="paperrader logo" width="120" /></p>

<p align="center">
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.11+-3776AB.svg" alt="Python 3.11+"></a>
  <a href="https://nodejs.org/"><img src="https://img.shields.io/badge/Node.js-22+-339933.svg" alt="Node.js 22+"></a>
  <a href="https://react.dev/"><img src="https://img.shields.io/badge/React-19-61DAFB.svg?logo=react&logoColor=white" alt="React 19"></a>
  <a href="https://www.electronjs.org/"><img src="https://img.shields.io/badge/Electron-45-47848F.svg?logo=electron&logoColor=white" alt="Electron 45"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/version-0.3.0-blue.svg" alt="Version 0.3.0"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-GPL--3.0--or--later-blue.svg" alt="GPL-3.0-or-later"></a>
</p>

[English](README.md) | [中文](README_zh.md)

`paperrader` is a local literature-research workflow with a Python CLI and an Electron desktop
preview. It searches academic APIs, deduplicates and ranks results, and keeps research data locally.
An agent such as Codex handles judgment: query design, paper selection, reading, and interpretation.

It is not a hosted research service. Both interfaces use the same Python research pipeline;
the agent does not invent papers or bypass its retrieval path.

## Contents

- [What It Does](#what-it-does)
- [Quick Start](#quick-start)
- [Desktop GUI](#desktop-gui)
- [CLI](#cli)
- [Optional Components](#optional-components)
- [Agent Workflow](#agent-workflow)
- [Data And Integrations](#data-and-integrations)
- [Scheduled Tracking](#scheduled-tracking)
- [Configuration And Documentation](#configuration-and-documentation)
- [Development](#development)
- [License](#license)

---

## What It Does

- Searches arXiv, OpenAlex, Crossref, Semantic Scholar, Europe PMC, Zenodo, and DBLP;
  IEEE Xplore metadata is available with an API key.
- Deduplicates by DOI, arXiv ID, and normalized title, then exposes the score breakdown.
- Downloads open-access PDFs and extracts text when the optional PDF dependency is installed.
- Keeps metadata, reports, PDFs, and extracted text in a local library.
- Exports literature notes to an Obsidian vault and references to Zotero.
- Tracks registered topics on a schedule through arXiv, OpenAlex, and DBLP.
- Checks exact paper titles or DOIs against returned metadata, with an explicit inconclusive state.
- Looks up English or Chinese Wikipedia for separate concept background, without adding encyclopedia
  pages to the paper library or treating them as citation evidence.

`paperrader` only integrates with international academic sources. It does not search domestic
Chinese literature databases.

---

## Quick Start

Run these commands **from the repository root**. Python 3.11 or newer is required for both
interfaces; the desktop preview also needs Node.js and pnpm.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .            # use '.[pdf]' to include PDF full-text extraction
cp .env.example .env
```

On Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
Copy-Item .env.example .env
```

Then choose one interface:

| Interface | Start here | Available now |
| --- | --- | --- |
| Desktop | `pnpm --dir desktop install --frozen-lockfile` then `pnpm --dir desktop dev` | Search, subject/source selection, citation checks, paper details |
| CLI | `paperrader search "retrieval-augmented generation survey"` | Search, PDF downloads, library, topic tracking, Obsidian/Zotero exports |

The seven default search sources do not require an API key. A Semantic Scholar key is optional and
raises its rate limit; IEEE Xplore requires `IEEE_XPLORE_API_KEY` in `.env`.
Setting `PAPERRADER_MAILTO` is recommended for more reliable OpenAlex and Crossref requests, and
required when you choose to use Wikipedia concept lookup.

---

## Desktop GUI

After the shared Python setup, install the frontend dependencies and open the **Electron window**:

```bash
pnpm --dir desktop install --frozen-lockfile
pnpm --dir desktop dev
```

The first screen is the Search workspace:

1. Enter a research query; select academic sources and, optionally, subjects in the left sidebar.
   Subject selection affects ranking; it is **not** a strict filter.
2. Select **Search** to see per-source progress, ranked papers, abstracts, subjects, and score details.
   Click a result to inspect it; **Open record/PDF** opens the source URL in your system browser.
3. Switch to **Verify citations** to check up to five entries, one complete title or DOI per line.
   Use `Title | DOI` to check both. A missing result is **not** proof that a reference is fabricated.
4. Open **Background** to look up a concept on English or Chinese Wikipedia. This separate view
   needs `PAPERRADER_MAILTO` and does not contribute to paper scores or citation checks.

`pnpm --dir desktop dev` is the development loop with a live Vite server. For everyday use, launch
the built renderer with `pnpm --dir desktop start` (no dev server, lighter startup), or install a
Linux desktop entry with `make install-desktop-launcher`. See
[`desktop/README.md`](desktop/README.md) for details.

Use the top-right **中文 / EN** switch for the interface and **Help** for an in-app guide. Google
Scholar and ACM DL buttons open a browser search; they do not scrape or import those sites. IEEE
Xplore appears among the sources only when `IEEE_XPLORE_API_KEY` is configured.

This is a **development preview**, not an installer. Desktop Search saves metadata and a report,
but it does not download PDFs, manage topics, or export to Obsidian/Zotero yet. Use the CLI for those
operations. See [`desktop/README.md`](desktop/README.md) for setup and current limitations.

<details>
<summary>VS Code Ports: previewing the UI</summary>

With `pnpm --dir desktop dev` running, open the VS Code terminal panel's **Ports** tab. Choose
**Forward a Port**, enter `5173`, then **Open in Browser**. The forwarded Vite page is only a visual
preview: browser tabs do not have Electron's Python bridge, so search and citation checks will not
run there. Use the Electron window for actual work.

</details>

---

## CLI

The Python CLI works without a desktop window:

```bash
paperrader search "retrieval-augmented generation survey" --limit 10 --download 3
paperrader search "RAG evaluation" --subject computer-science.information-retrieval
paperrader verify "Attention Is All You Need" --sources arxiv
paperrader background "variational autoencoder" --language en
paperrader library --query "retrieval-augmented generation"
paperrader show <doi-or-arxiv-id>
```

The CLI can download PDFs, inspect stored papers, manage topic subscriptions, and export to
Obsidian/Zotero. `rader` is an alias for `paperrader`.
Check for a newer GitHub release with `paperrader check-update` (add `--json` for machine-readable
output).

Exit status is consistent across Linux, macOS, and Windows: `0` for success, `1` for a runtime
failure (failed sources, missing stored paper, download or component install failure), `2` for an
invalid command, input, or configuration, and `130` when interrupted. These keep their standard
POSIX/argparse meanings (`true`, generic `false`, usage, and `128+SIGINT`); HTTP status codes such
as `404`/`500` and shell-reserved codes such as `126`/`127` are never reused for application errors.
Run `paperrader exit-codes` to print the table from the CLI.

<details>
<summary>More CLI commands</summary>

```bash
paperrader search "<topic>" [--limit N] [--download N] [--sources arxiv,openalex,...]
                           [--subject computer-science,medicine,...]
paperrader verify "<paper title | DOI>" [--sources arxiv,crossref,...]
paperrader background "<concept>" [--language en|zh]
paperrader library [--query "<text>"]
paperrader show <doi-or-arxiv-id-or-key>
paperrader fetch <id>
paperrader obsidian export <id-or-all>
paperrader zotero export <id-or-all>
paperrader exit-codes
paperrader check-update [--json]
paperrader track --help
```

</details>

---

## Optional Components

PDF full-text extraction is an optional component. The base install can still download PDFs for
Zotero/Obsidian export, but it will not extract text unless the component is installed.

Install it with the `pdf` extra, or with the CLI component manager:

```bash
pip install -e '.[pdf]'
# equivalent, and useful for removing it later:
paperrader components install pdf
```

Check or remove the component at any time:

```bash
paperrader components status
paperrader components uninstall pdf
```

The desktop preview has a Components panel (package icon in the top bar) that installs, checks,
or uninstalls the same component inside its bundled Python environment. Uninstalling removes the
dependency and frees the disk space it used.

---

## Agent Workflow

Point Codex at this repository and ask for a concrete research task, for example:

```text
Find the latest work on retrieval-augmented generation, download the five most relevant papers,
and write concise reading notes to my Obsidian vault.
```

The repository's [`AGENTS.md`](AGENTS.md) defines the contract: the agent builds multilingual
queries, runs `paperrader`, curates only returned papers, and writes interpretations based on the
retrieved abstract or full text. The CLI owns retrieval, persistence, and exports.

```mermaid
flowchart LR
    Q[Research question] --> A[Agent<br/>queries and curation]
    A --> S[paperrader search<br/>seven default sources]
    S --> L[(Local library<br/>metadata, PDF, text)]
    L --> R[Agent<br/>read and interpret]
    R --> E[Obsidian / Zotero]
```

---

## Data And Integrations

The CLI uses `./library/` by default (or `PAPERRADER_LIBRARY` from `.env`). The desktop client
uses its **own** library below Electron's per-user application-data directory. Searching in one
interface does not automatically show the other's stored papers. To keep the Git checkout read-only
during normal CLI research, set `PAPERRADER_LIBRARY` in `.env` to a directory outside the repo.

The following integrations currently run through the **CLI**, not the desktop preview.

To export Markdown notes, configure an existing Obsidian vault:

```bash
OBSIDIAN_VAULT=/absolute/path/to/vault
OBSIDIAN_FOLDER=literature
```

Notes are written below `OBSIDIAN_FOLDER`; attachments are placed in the note directory's `assets/`
subdirectory.

Zotero is optional. Local reads use the Zotero 7 desktop API without a key. Writes require a Zotero
Web API key and a user or group library ID:

```bash
ZOTERO_API_KEY=your_key
ZOTERO_USER_ID=your_user_id
# ZOTERO_GROUP_ID=your_group_id
```

See [`docs/zotero.md`](docs/zotero.md) for collection mapping and deduplication behavior.

---

### Local backup and restore

Use `rader backup <new-directory>` and `rader restore <backup-directory> <new-library>`
to back up the SQLite library and referenced PDFs/text to a new location. See the
[backup and restore scope and limitations](docs/lifecycle.md#backup-and-restore-local-library-only).

## Scheduled Tracking

Topic tracking is separate from interactive search. It polls arXiv, OpenAlex, and DBLP, records new
matches in SQLite, and can file them into per-topic Zotero collections.

```bash
paperrader track init
paperrader track topic tree
paperrader track topic add <id> --name "..." --parent <parent-id> --any "term-a,term-b"
paperrader track topic enable <id>
paperrader track check
paperrader track run --dry-run
paperrader track run --sync
paperrader track status
```

Linux user-service examples are provided in `deploy-config/`. No server, web framework, or nginx
deployment is involved. To install the daily tracker:

```bash
cp deploy-config/paperrader-track.service.example ~/.config/systemd/user/paperrader-track.service
# replace @REPO@ with the absolute path of this checkout, then:
cp deploy-config/paperrader-track.env.example deploy-config/paperrader-track.env  # set your proxy
cp deploy-config/paperrader-track.timer ~/.config/systemd/user/paperrader-track.timer
systemctl --user daemon-reload
systemctl --user enable --now paperrader-track.timer
```

---

## Configuration And Documentation

Secrets and machine-local paths belong in `.env`; source limits and endpoints live in
`cli-config/sources.toml`. Installed packages also ship default copies of `sources.toml` and
`topics.example.toml`, so `paperrader track init|check` works outside a checkout; a local
`cli-config/sources.toml` still takes precedence (legacy `config/sources.toml` is also read).
Do not commit API keys.

- [`docs/README.md`](docs/README.md): documentation index and source guides
- [`docs/search-syntax.md`](docs/search-syntax.md): supported search behavior
- [`docs/scoring.md`](docs/scoring.md): ranking dimensions and score interpretation
- [`docs/verification.md`](docs/verification.md): exact title/DOI citation checks and limitations
- [`docs/zotero.md`](docs/zotero.md): Zotero setup and synchronization
- [`cli-config/topics.example.toml`](cli-config/topics.example.toml): bulk topic-registration example
- [`CHANGELOG.md`](CHANGELOG.md): release history
- [`SECURITY.md`](SECURITY.md): private vulnerability reporting and security checks
- [`CONTRIBUTING.md`](CONTRIBUTING.md): development workflow and issue guidance

---

## Development

The root Makefile wraps routine checks without changing the underlying Python or pnpm tooling:

```bash
make help
make bootstrap      # Inspect prerequisites; install nothing.
make install        # Explicitly install both sets of pinned dependencies.
make preflight      # Offline: Python, docs, and desktop checks.
make audit-desktop  # Network: desktop dependency advisories only.
```

Equivalent commands can still be run directly:

```bash
pip install -e '.[pdf]'
pip install ruff pytest
ruff check .
pytest
```

The project is currently at version `0.3.0`. Ranking is a transparent reading-priority heuristic,
not a claim about scientific quality; inspect the score breakdown and curate results before relying
on them.

---

## License

Copyright (C) 2026 autentisitet. Licensed under GPL-3.0-or-later; see [`LICENSE`](LICENSE).
Source files include SPDX copyright and license headers.
