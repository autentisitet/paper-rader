# paperrader desktop

The desktop client is a first-stage Search workspace built with Electron, React, TypeScript and Vite.
It calls the existing Python research pipeline through `paperrader.interface.bridge`; Electron does not
implement retrieval, ranking or database access.

## Run Locally

From the repository root, set up the Python environment and install frontend dependencies:

```bash
python -m venv .venv
.venv/bin/pip install -e '.[pdf]'
pnpm --dir desktop install --frozen-lockfile
pnpm --dir desktop dev
```

The command opens an Electron window. Vite is available at `http://127.0.0.1:5173/` for layout
inspection, but browser-only access cannot call the local Python service. Use the Electron window
for actual searches.

The interface includes English/Chinese switching, an in-app Help view, and a Components panel
(package icon in the top bar) for installing or removing optional components such as PDF
full-text extraction. Language choice is remembered locally in the desktop window.

---

## Lightweight Preview

`pnpm --dir desktop dev` keeps a Vite dev server and file watchers running, which is heavy for
day-to-day use. To launch the built renderer instead, run:

```bash
pnpm --dir desktop start
```

This compiles the TypeScript entry points, runs `vite build`, and opens Electron against
`desktop/dist/index.html` (`--preview` mode) without a dev server. The Python bridge still uses the
repository's `.venv`. After changing frontend code, run the same command again; it rebuilds first.

On Linux you can install a `.desktop` launcher that runs the built renderer directly:

```bash
make install-desktop-launcher
```

The generated launcher executes `pnpm --dir <repo>/desktop start` (the same command shown above).
The resulting `~/.local/share/applications/paperrader.desktop` can also be symlinked onto the
desktop if the distribution does not show application entries automatically.

For a future packaged build, the Python sidecar is built with `make desktop-sidecar`. This uses
uv's `python-build-standalone` runtime (stock CPython with a normal `site-packages`) — not
PyInstaller, so no custom bootloader unpacks or deserializes embedded payloads at startup. See
[`../docs/packaging.md`](../docs/packaging.md) for the full portable ("green") packaging plan.

---

## VS Code Ports

1. Run `pnpm --dir desktop dev` in the repository terminal. Vite listens on `127.0.0.1:5173`.
2. In VS Code open the **Ports** panel (Terminal panel, **Ports** tab). If 5173 was not detected,
   choose **Forward a Port** and enter `5173`.
3. Use the **Open in Browser** action on the forwarded port to inspect the UI. If using a remote
   workspace, ensure the forwarded port is private; the Vite development server is not a published
   application.

**Port forwarding only previews the UI.** Browser tabs do not have the Electron preload API, so
search, catalog and local data access are intentionally unavailable there. For real searches, run
the desktop app in a graphical session and use its Electron window. A remote VS Code session
cannot turn the forwarded Vite page into a desktop executable.

---

## Current Scope

- Search academic sources with a query, source checkboxes, subject tree and per-source result limit.
- Search DBLP conference metadata and optionally IEEE Xplore metadata (`IEEE_XPLORE_API_KEY` in `.env`).
- Open Google Scholar and ACM Digital Library in the system browser; neither is scraped or imported.
- Verify up to five paper titles or DOIs against the same sources; no results are written to the library.
- Look up English/Chinese Wikipedia concept background separately when `PAPERRADER_MAILTO` is set;
  no encyclopedia pages are saved as research papers or used for citation verification.
- View source progress, partial failures, ranked papers, abstracts and score breakdowns.
- Open HTTPS record/PDF links using the system browser; cancel an in-progress search.

Research data is stored in Electron's per-user application-data directory under
`paperrader-desktop/library/`, not in the application directory. The CLI continues to use its own
configured `PAPERRADER_LIBRARY`. Searches do not download PDF files; the PDF button opens the source
URL in the system browser.

The **Components** panel manages optional Python components inside the bundled environment: install
to enable PDF full-text extraction for the shared pipeline, or uninstall to remove it and free disk
space. In development this targets the repository `.venv`; in a packaged build it targets the
bundled sidecar runtime next to the executable. The component registry is fixed in code, so the desktop never
installs arbitrary package names.

This is a **development preview**, not a signed release. CI builds and smoke-tests green directories
with the bundled Python sidecar on Linux, macOS, and Windows; installers, code signing, upgrades,
migration/backup, and automated GUI coverage are not yet done. In development Electron starts the
Python environment at the repository root; keep `.venv` installed. Only pnpm manages frontend
dependencies (`package.json` + `pnpm-lock.yaml`).

---

## Check References

Select **Verify citations** in the desktop window. Enter one full paper title or DOI per line, up to
five; `Paper title | 10.xxxx/identifier` checks both. The CLI also supports
`paperrader verify "Paper title | 10.xxxx/identifier"` for a single entry.

The checker compares returned metadata, not the paper's scientific contents. An exact match does
not validate authors, venue or publication date; no match does **not** establish that an AI invented
the citation. API limits, incomplete metadata and different title variants can prevent confirmation.
