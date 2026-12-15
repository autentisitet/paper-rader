# Contributing

Issues and small, focused fixes are welcome. The project has two entry points: the Python CLI and
the Electron desktop preview. Python owns research logic and persistence; Electron provides desktop
interaction and must not implement a second paper-search pipeline.

## Setup

From the repository root (Python 3.11+ and pnpm 10 are required):

```bash
python -m venv .venv
.venv/bin/pip install -e '.[pdf]'
.venv/bin/pip install ruff pytest
pnpm --dir desktop install --frozen-lockfile
```

Do not commit `.env`, `library/`, vault files, `desktop/node_modules/`, `desktop/dist/`, or other
generated output. Use pnpm for frontend dependencies and commit `desktop/package.json` together
with `desktop/pnpm-lock.yaml`; do not add another JavaScript lock file.

---

## Make A Change

- Keep source-specific API parsing in `paperrader/sources/`, shared behavior in Python, and UI
  rendering in `desktop/src/`. Preserve the CLI for users who do not install the desktop app.
- Add mock tests for new academic response fields and failure modes. For security-sensitive changes,
  test untrusted metadata, malformed URLs, and boundaries such as vault paths.
- Update both `README.md` and `README_zh.md` when user-facing behavior changes. Do not describe
  browser-only Vite previews as functional Electron windows.
- Do not include private API keys or full private paper text in tests, issues, or screenshots.

---

## Verify

Run `make preflight` for the offline repository gate, then `make audit-desktop` to query npm
advisories for desktop dependencies. `make bootstrap` checks prerequisites without installation;
`make install` explicitly installs both dependency sets from their lock files. `make help` lists
the targets. None of these commands deletes the paper library or vault data.

CI also runs the Python test suite on Windows and macOS, builds and uninstalls the wheel on all
three platforms, and smoke-tests relocated Python sidecars inside the packaged Electron directory.
`scripts/verify_installed.py` is the shared check for installed packages and exit codes.

```bash
.venv/bin/ruff check .
.venv/bin/pytest -q
pnpm --dir desktop build
pnpm --dir desktop audit --registry=https://registry.npmjs.org --audit-level high
```

When changing the GUI, run `pnpm --dir desktop dev` and check both the Electron window and a
narrow browser layout. A browser tab opened through VS Code Ports does not have access to the local
Python service. If a check fails, include the command, sanitized output, environment, and a minimal
reproduction in the issue or pull request. Report vulnerabilities privately as described in
[`SECURITY.md`](SECURITY.md), not through a public bug report.
