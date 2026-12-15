#!/bin/sh
# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

# Reproduce the Linux footprint numbers documented in docs/packaging.md.
# This is a manual helper, not an automated test: it launches a GUI and samples RSS,
# so it needs a desktop session and is intentionally not wired into the Makefile.
set -eu

REPO="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
APP_DIR="$REPO/desktop/release/linux-unpacked"
APP_BIN="$APP_DIR/paperrader-desktop"

disk() {
    du -sh "$1" 2>/dev/null | cut -f1
}

echo "# paperrader desktop footprint (Linux x64)"
echo
if [ -d "$APP_DIR" ]; then
    echo "- Unpacked green dir: $(disk "$APP_DIR")"
else
    echo "- Unpacked green dir: not built (run: pnpm --dir desktop dist)"
fi
echo "- Python sidecar: $(disk "$REPO/desktop/dist-python")"
echo "- Dev dependencies: desktop/node_modules $(disk "$REPO/desktop/node_modules"), .venv $(disk "$REPO/.venv")"

if [ -d "$APP_DIR" ]; then
    ARCHIVE="/tmp/paperrader-linux-x64.tar.gz"
    rm -f "$ARCHIVE"
    tar -czf "$ARCHIVE" -C "$REPO/desktop/release" linux-unpacked
    echo "- Compressed archive: $(disk "$ARCHIVE")"
    rm -f "$ARCHIVE"
fi

if [ ! -x "$APP_BIN" ]; then
    echo
    echo "Skipping memory sample: $APP_BIN not built."
    exit 0
fi

echo
echo "Sampling memory for 12s (--no-sandbox is only for this measurement)..."
"$APP_BIN" --no-sandbox >/tmp/paperrader-footprint.log 2>&1 &
APP_PID=$!
sleep 12
ps -eo rss,cmd | grep -E 'linux-unpacked/paperrader-desktop|resources/python' | grep -v grep || true
TOTAL="$(ps -eo rss,cmd | grep -E 'linux-unpacked/paperrader-desktop|resources/python' | grep -v grep | awk '{s+=$1} END {printf "%.0f", s/1024}')"
kill "$APP_PID" 2>/dev/null || true
pkill -f 'linux-unpacked/paperrader-desktop' 2>/dev/null || true
echo
echo "- Total RSS while idle: ${TOTAL} MB"
