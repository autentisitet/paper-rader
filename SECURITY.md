# Security Policy

## Supported Versions

Security fixes target the latest code on the default branch. Older versions and unpublished
desktop builds may not receive fixes. The desktop app is currently a development preview, not a
packaged or signed release.

---

## Private Reporting

Do **not** publish exploit steps, API keys, private PDFs, vault paths, or affected user data in a
public issue. When this repository is published with GitHub Private Vulnerability Reporting
enabled, use **Security → Report a vulnerability** to contact the maintainer privately. If that
option is unavailable, open a public issue asking for a private security contact **without**
describing the vulnerability, or contact the maintainer privately through an already established
channel. There is no public security-report mailbox configured for this project.

Include the affected version/commit, operating system, minimal reproduction, impact, and whether
untrusted academic metadata or a downloaded PDF is required. Redact credentials and personal data.
We will acknowledge the report, assess the impact, and coordinate disclosure after a fix; no fixed
response-time guarantee is currently offered.

---

## Trust Boundaries

- Academic APIs return untrusted titles, abstracts, URLs, and identifiers. The Electron renderer
  displays them as text; generated Markdown escapes metadata and rejects non-HTTP(S) links.
- Electron exposes a narrow preload API, checks the calling frame, and prompts before opening
  unknown HTTPS domains. The development Vite page forwarded through VS Code Ports is only a UI
  preview; it cannot access the Python service without Electron's preload.
- Keys belong in `.env` (ignored by Git). Avoid pasting `.env`, full debug logs, or private vault
  contents into issues. PDF parsing and other third-party dependencies remain attack surfaces; a
  successful static check is not a security certification.

---

## Local Checks

Run these from the repository root before publishing a change:

```bash
.venv/bin/ruff check .
.venv/bin/pytest -q
pnpm --dir desktop install --frozen-lockfile
pnpm --dir desktop build
pnpm --dir desktop audit --registry=https://registry.npmjs.org --audit-level high
```

The npm audit registry is specified only for this command: the configured npmmirror registry does
not currently implement pnpm's audit endpoint. Audit reports can have false positives and only
cover published advisories; review the dependency path, runtime exposure, and upstream fix before
changing or overriding a dependency. Also inspect `uv.lock` and the pinned `pnpm-lock.yaml` during
dependency updates. Do not run untrusted paper metadata through a shell or evaluate it as HTML.
