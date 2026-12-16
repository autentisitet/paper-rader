# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `paperrader check-update` and desktop update banner/Help panel checks for newer GitHub Releases.
- Native Windows PowerShell sidecar builder (`scripts/build-python-sidecar.ps1`).

### Changed

- Moved repository CLI tracking config from `config/` to `cli-config/` (legacy `config/` is
  still read when present).
- Windows CI and Release jobs run native PowerShell steps, including sidecar builds, smoke tests,
  and green-directory verification.

## [0.3.0] - 2026-12-15

### Added

- Python CLI (`paperrader` / `rader`) for searching arXiv, OpenAlex, Crossref, Semantic Scholar,
  Europe PMC, Zenodo, DBLP, and optional IEEE Xplore metadata.
- Deterministic deduplication and transparent scoring with subject-aware ranking.
- Local SQLite paper library, PDF download, optional `pypdf` full-text extraction, and Markdown
  digest reports in `library/`.
- Obsidian note export with frontmatter, metadata, and local `assets/` attachments.
- Zotero local reads and Web API exports/sync.
- Scheduled topic tracking with a SQLite topic tree (`track init|check|run|sync|status`).
- Citation verification for exact titles/DOIs and separate Wikipedia concept background lookup.
- Electron desktop preview with search, citation verification, background, and component panels.
- JSON-lines desktop bridge and installable/uninstallable optional PDF component.
- `paperrader exit-codes` command documenting the CLI exit status contract.
- Relocatable Python sidecar build script using `uv` / python-build-standalone and portable green
  Electron packaging configuration.
- Cross-platform CI (Linux, macOS, Windows) covering unit tests, wheel install/uninstall, component
  installation, sidecar relocation, and packaged green-directory verification.
- Tag-triggered and manual GitHub Release workflow publishing Python wheel/sdist, Linux/macOS/
  Windows green desktop archives, and `SHA256SUMS`.
- Bundled default `sources.toml` and `topics.example.toml` so installed packages work outside a
  checkout.

### Changed

- Standardized CLI exit codes: `0` success, `1` generic failure, `2` usage/configuration error,
  and `130` SIGINT; HTTP and shell-reserved codes are not reused for application errors.
- UTF-8 stdio and subprocess environments are enforced for CLI, bridge, and component pip calls on
  all platforms.
- `rader`/`paperrader` program-name detection strips Windows executable extensions.
- Lockfile version synchronized to `0.3.0`.
- Desktop build tooling overrides the transitive `tar` dependency to a patched release.
- Added SPDX copyright and license headers to source files.
- Updated GitHub Actions dependencies (checkout v7, setup-node v7, setup-uv 10.4.2, and
  pnpm/action-setup 6.1.1).

### Fixed

- `track init` and `track check` now find bundled configs from installed wheels and arbitrary
  working directories.
- Bridge exceptions always return JSON errors instead of tracebacks.
- Component install/uninstall converts pip timeouts and launch errors into clean runtime errors.
- PDF and asset filenames sanitize Windows-forbidden characters and reserved names.
- SQLite connections close after each operation so Windows test cleanup and file moves do not fail.
- The Python sidecar ships a relocatable standalone runtime, avoiding Windows venv path lock-in.
- Desktop icon and README logo assets are tracked in the repository.

### Security

- Keys stay in ignored `.env` files; generated files, local libraries, and build outputs are
  gitignored.
- Desktop renderer uses context isolation, a narrow preload API, CSP, and HTTPS-only external links.
- Markdown exports escape untrusted metadata and reject non-HTTP(S) links.

[0.3.0]: https://github.com/autentisitet/paper-rader/releases/tag/v0.3.0
