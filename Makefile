# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

SHELL := /bin/sh
.DEFAULT_GOAL := help

ROOT_DIR := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
PYTHON ?= $(firstword $(wildcard $(ROOT_DIR)/.venv/bin/python $(ROOT_DIR)/.venv/Scripts/python.exe))
DESKTOP := $(ROOT_DIR)/desktop

.PHONY: help info bootstrap install require-python require-pnpm \
	check-code pytest check-docs build-desktop preflight audit-desktop run-desktop \
	install-desktop-launcher uninstall-desktop-launcher desktop-sidecar

help:
	@printf 'paperrader maintenance targets\n\n'
	@printf '  make info           Show tool versions without reading secrets\n'
	@printf '  make bootstrap      Check uv, Node.js and pnpm prerequisites (no installation)\n'
	@printf '  make install        Install Python and desktop dependencies from lock files\n'
	@printf '  make check-code     Check Python code with ruff\n'
	@printf '  make pytest         Run Python tests\n'
	@printf '  make check-docs     Lint repository Markdown with locked markdownlint\n'
	@printf '  make build-desktop  Type-check and build the Electron renderer\n'
	@printf '  make preflight      Run all local checks without network access\n'
	@printf '  make audit-desktop  Check desktop dependencies against npm advisories (network)\n'
	@printf '  make run-desktop    Start Vite and the Electron development window\n'
	@printf '  make install-desktop-launcher  Install a local .desktop launcher for the built preview\n'
	@printf '  make uninstall-desktop-launcher  Remove the .desktop launcher and Desktop symlink\n'
	@printf '  make desktop-sidecar  Build a relocatable Python sidecar with uv (no PyInstaller)\n'

info:
	@printf 'Repository: %s\n' '$(ROOT_DIR)'
	@if [ -n '$(PYTHON)' ]; then '$(PYTHON)' --version; else printf 'Python venv: not found\n'; fi
	@if command -v node >/dev/null 2>&1; then node --version; else printf 'Node.js: not found\n'; fi
	@if command -v pnpm >/dev/null 2>&1; then pnpm --version; else printf 'pnpm: not found\n'; fi

bootstrap:
	@command -v uv >/dev/null 2>&1 || { printf 'Missing uv; install it before running make install.\n' >&2; exit 2; }
	@command -v node >/dev/null 2>&1 || { printf 'Missing Node.js; see README.md desktop setup.\n' >&2; exit 2; }
	@node -e 'if (Number(process.versions.node.split(".")[0]) < 22) { console.error("Node.js 22+ required"); process.exit(2) }'
	@command -v pnpm >/dev/null 2>&1 || { printf 'Missing pnpm; see README.md desktop setup.\n' >&2; exit 2; }
	@printf 'Prerequisites available; run make install to install project dependencies.\n'

install: bootstrap
	@cd '$(ROOT_DIR)' && uv sync --frozen --extra pdf --group dev
	@pnpm --dir '$(DESKTOP)' install --frozen-lockfile

require-python:
	@if [ -z '$(PYTHON)' ]; then printf 'Missing .venv; run make install or use README.md.\n' >&2; exit 2; fi

require-pnpm:
	@if ! command -v pnpm >/dev/null 2>&1; then printf 'Missing pnpm; see README.md desktop setup.\n' >&2; exit 2; fi

check-code: require-python
	@cd '$(ROOT_DIR)' && '$(PYTHON)' -m ruff check .

pytest: require-python
	@cd '$(ROOT_DIR)' && '$(PYTHON)' -m pytest -q

check-docs: require-pnpm
	@pnpm --dir '$(DESKTOP)' exec markdownlint-cli2 \
		'../**/*.md' '../.github/ISSUE_TEMPLATE/*.md' \
		'#../library/**' '#../templates/**' \
		'#../desktop/node_modules/**' '#../.venv/**' \
		--config ../.markdownlint.json

build-desktop: require-pnpm
	@pnpm --dir '$(DESKTOP)' build

preflight: check-code pytest check-docs build-desktop

# npmmirror lacks the audit endpoint. Override the registry for this request only.
# Report all severities; fail the target only for high/critical advisories.
audit-desktop: require-pnpm
	@pnpm --dir '$(DESKTOP)' audit --registry=https://registry.npmjs.org --audit-level high

run-desktop: require-pnpm
	@pnpm --dir '$(DESKTOP)' dev

install-desktop-launcher: require-pnpm
	@mkdir -p '$(HOME)/.local/share/icons/hicolor'
	@cp -r '$(ROOT_DIR)/desktop/build/icons/hicolor/'* '$(HOME)/.local/share/icons/hicolor/'
	@if [ ! -f '$(HOME)/.local/share/icons/hicolor/index.theme' ] && [ -f /usr/share/icons/hicolor/index.theme ]; then \
		cp /usr/share/icons/hicolor/index.theme '$(HOME)/.local/share/icons/hicolor/index.theme'; \
	fi
	@command -v gtk-update-icon-cache >/dev/null 2>&1 \
		&& gtk-update-icon-cache -f '$(HOME)/.local/share/icons/hicolor' || true
	@mkdir -p '$(HOME)/.local/share/applications'
	@sed 's|@REPO@|$(ROOT_DIR)|g' '$(ROOT_DIR)/deploy-config/paperrader-desktop.desktop.example' \
		> '$(HOME)/.local/share/applications/paperrader.desktop'
	@chmod +x '$(HOME)/.local/share/applications/paperrader.desktop'
	@if [ -d '$(HOME)/Desktop' ]; then \
		ln -sfn '$(HOME)/.local/share/applications/paperrader.desktop' '$(HOME)/Desktop/paperrader.desktop'; \
	fi
	@command -v update-desktop-database >/dev/null 2>&1 \
		&& update-desktop-database '$(HOME)/.local/share/applications' || true
	@printf 'Installed %s/.local/share/applications/paperrader.desktop\n' '$(HOME)'

uninstall-desktop-launcher:
	@rm -f '$(HOME)/.local/share/applications/paperrader.desktop'
	@rm -f '$(HOME)/Desktop/paperrader.desktop'
	@command -v update-desktop-database >/dev/null 2>&1 \
		&& update-desktop-database '$(HOME)/.local/share/applications' || true
	@printf 'Removed the paperrader desktop launcher\n'

desktop-sidecar:
	@sh '$(ROOT_DIR)/scripts/build-python-sidecar.sh' '$(DESKTOP)/dist-python'
