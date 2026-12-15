# Desktop packaging

This document records the packaging plan for the Electron desktop client. The hard requirement is
a **portable ("green") build**: unpack and run, with no installer, no registry or system-wide
changes, and no administrative rights.

## Python sidecar

The desktop client needs the Python research pipeline without asking the user to install Python.
The sidecar is built by:

```bash
make desktop-sidecar
```

On Windows PowerShell, run `.\scripts\build-python-sidecar.ps1`; the GitHub Actions package job
uses that script on Windows and `scripts/build-python-sidecar.sh` on Linux/macOS.

### Chosen runtime

- **python-build-standalone**, installed through `uv` (`scripts/build-python-sidecar.sh`).
- The standalone runtime is moved to a stable `runtime/` path, and `paperrader` is installed directly
  into it with its dependencies. A Windows venv launcher stores an absolute base-Python path, so
  keeping the standalone runtime avoids breaking when the sidecar folder moves.
- The build script removes uv's PEP 668 marker and ensures `pip` is available so the packaged
  environment can install or remove the optional PDF component from the desktop Components panel
  without bundling `uv`.
- The sidecar launcher runs `runtime/bin/python -m paperrader.interface.bridge` (or
  `runtime/python.exe` on Windows).

Layout produced under `desktop/dist-python/` (gitignored):

```text
dist-python/
├── runtime/              # standalone CPython runtime + paperrader + dependencies
├── paperrader            # POSIX launcher for the bridge process
└── paperrader.cmd        # Windows launcher for the bridge process
```

### Why not PyInstaller

PyInstaller's bootloader unpacks and executes an embedded archive at startup. That is an opaque
attack surface and a common source of antivirus false positives. This project deliberately avoids
it. python-build-standalone keeps a stock CPython interpreter and a normal `site-packages`; wheels
are installed the same way `uv` installs them anywhere else. There is no custom bootloader and no
additional deserialization step.

The optional PDF text extraction uses `pypdf` (BSD-licensed) instead of PyMuPDF, so the packaged
sidecar does not inherit PyMuPDF's AGPL obligations.

Optional components are managed by the fixed registry in `paperrader/components.py`. The desktop
Components panel and `paperrader components install|uninstall|status` both operate on the current
Python environment; for a packaged desktop that is the bundled sidecar runtime. Only registry entries are
installable, never arbitrary package names.

### Trade-offs

- The sidecar is larger than a PyInstaller one-file binary because it ships a full CPython runtime.
  For a green folder distribution this is acceptable.
- A separate sidecar must be built per platform (Linux/macOS/Windows). CI should build one per
  target and copy it into the Electron `resources` tree.
- The build script emits a POSIX `paperrader` launcher on Linux/macOS and a `paperrader.cmd`
  shim on Windows; the Electron packaged path calls `runtime/bin/python` or `runtime/python.exe`
  directly, so it does not depend on the shim's executable bit.
- The sidecar must be tested by moving the folder on each platform; the CI `package` job
  performs this smoke test on Linux, macOS, and Windows before running `electron-builder --dir`.

---

## Electron packaging

- Use `electron-builder` with **unpacked directory or zip targets**, not `nsis`/installer targets.
  The Windows `portable` single-file target is also avoided because it self-extracts to a
  temporary directory at runtime.
- Copy `desktop/dist-python/` into the packaged app's `resources/python/`; the existing packaged
  code path already expects `resources/python/runtime`.
- When `app.isPackaged`, the paper library is stored at `library/` next to the executable so all
  data stays inside the green folder. Electron's Chromium profile is relocated to `userData/`
  next to the executable for the same reason. In development both remain under Electron's
  per-user application-data directory.

---

## Verification

```bash
make desktop-sidecar
printf '%s\n' '{"protocol":1,"request_id":"t1","method":"catalog.list","params":{}}' \
  | desktop/dist-python/paperrader
```

CI exercises the same contract on Linux, macOS, and Windows:

- `distribution` builds the wheel and sdist, installs the wheel into a clean venv with `pip`,
  verifies the installed CLI and bundled track configs from a directory outside the checkout,
  installs and uninstalls the `pdf` component, then uninstalls `paperrader` and checks that the
  import and console scripts are gone.
- `package` builds the Python sidecar, moves it before running the same checks, runs
  `electron-builder --dir`, then moves the unpacked green directory and re-runs the checks against
  `resources/python` (or `Contents/Resources/python` on macOS).
- `scripts/verify_installed.py` asserts the CLI exit-code contract (`0` success, `1` runtime
  failure, `2` usage/config error), JSON-lines bridge errors without tracebacks, and UTF-8 stdio
  even when Windows would otherwise use a legacy code page. Codes only keep their standard POSIX
  meanings; HTTP status codes and shell-reserved codes (`126`/`127`, other `128+n` signals) are not
  used as application statuses.

Before releasing a packaged build, move the unpacked folder to a different path and confirm the
sidecar and library path still work on each target platform.

---

## Releases

The `Release` workflow runs on `v*` tags and can also be started manually with an existing tag:

```bash
gh workflow run release.yml -f tag=v0.3.0
```

It builds the Python wheel and sdist plus Linux `.tar.gz`, Windows `.zip`, and macOS `.zip` green
desktop archives. The final job generates `SHA256SUMS` and publishes everything as a GitHub
Release. Only that publish job has `contents: write`; build jobs are read-only. This repository
does not currently publish to PyPI or GitHub Packages.

`paperrader check-update` and the desktop update banner/Help panel query GitHub Releases and link
to the release page. They do not download or replace a running installation automatically.

---

## Measured footprint (Linux x64, reference only)

- Unpacked directory: **~386 MB** (`release/linux-unpacked`), of which the Python sidecar is
  ~111 MB and the app itself is ~275 MB (Electron runtime).
- Compressed archive: **~153 MB** (`.tar.gz`); a Windows `.zip` is expected to be in the same
  range.
- Runtime memory (cold start, measured locally): Electron ~650 MB total resident across
  main/GPU/network/renderer processes; the Python bridge adds roughly 40–60 MB only while a
  search or citation check is running. These numbers vary with GPU, desktop environment, and
  query size.
- Non-packaged `pnpm --dir desktop start`: memory is similar (~700 MB Electron plus the same
  short-lived Python bridge), but it requires the development dependencies
  (`desktop/node_modules` ~823 MB and `.venv` ~296 MB) to be present. It is a development loop,
  not a distribution format.

To reproduce these numbers on Linux, run `scripts/measure-desktop-footprint.sh`; it is a manual
measurement helper, not part of the automated test suite.
