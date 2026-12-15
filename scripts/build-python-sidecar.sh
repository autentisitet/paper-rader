#!/bin/sh
# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

set -eu

REPO="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
DIST="${1:-$REPO/desktop/dist-python}"
PYTHON_VERSION="${PYTHON_VERSION:-3.12}"

command -v uv >/dev/null 2>&1 || {
    echo "Missing uv; install it before building the Python sidecar." >&2
    exit 2
}

case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*) OS=windows ;;
    *) OS=unix ;;
esac

mkdir -p "$DIST"
UV_PYTHON_INSTALL_DIR="$DIST" uv python install "$PYTHON_VERSION"

if [ "$OS" = "windows" ]; then
    PYBIN="$(find "$DIST" -maxdepth 2 -type f -path "*/cpython-${PYTHON_VERSION}.*/python.exe" | head -n 1)"
else
    PYBIN="$(find "$DIST" -maxdepth 3 -type f -path "*/cpython-${PYTHON_VERSION}.*/bin/python3*" ! -name '*-config' | head -n 1)"
fi
[ -n "$PYBIN" ] && [ -f "$PYBIN" ] || {
    echo "Standalone Python not found at $PYBIN" >&2
    exit 2
}

if [ "$OS" = "windows" ]; then
    PYDIR="$(dirname "$PYBIN")"
else
    PYDIR="$(dirname "$(dirname "$PYBIN")")"
fi

# Install directly into the standalone runtime under a stable path. A venv's
# Windows launcher stores an absolute base-Python path, so moving the sidecar
# would break it; the standalone runtime resolves its own prefix after moving.
RUNTIME="$DIST/runtime"
rm -rf "$RUNTIME"
mv "$PYDIR" "$RUNTIME"

for leftover in "$DIST"/cpython-"${PYTHON_VERSION}"-*; do
    if [ -L "$leftover" ]; then
        rm -rf "$leftover"
    fi
done

if [ "$OS" = "windows" ]; then
    RUNTIME_PY="$RUNTIME/python.exe"
else
    RUNTIME_PY="$RUNTIME/bin/python"
fi

# This is a dedicated sidecar runtime, not a system Python. Remove uv's PEP 668
# marker so pip can install and uninstall optional components at runtime.
find "$RUNTIME" -name EXTERNALLY-MANAGED -exec rm -f {} +

if ! "$RUNTIME_PY" -m pip --version >/dev/null 2>&1; then
    "$RUNTIME_PY" -m ensurepip --default-pip
fi
uv pip install --python "$RUNTIME_PY" --break-system-packages "$REPO"

# Console scripts installed outside a venv embed this build path. The desktop
# app and sidecar launcher use `-m`, so remove the wrappers before relocation.
rm -f "$RUNTIME/bin/paperrader" "$RUNTIME/bin/rader" \
      "$RUNTIME/Scripts/paperrader.exe" "$RUNTIME/Scripts/rader.exe"

if [ "$OS" = "windows" ]; then
    cat > "$DIST/paperrader.cmd" <<'EOF'
@echo off
"%~dp0runtime\python.exe" -m paperrader.interface.bridge %*
EOF
else
    cat > "$DIST/paperrader" <<EOF
#!/bin/sh
BASE="\$(CDPATH= cd -- "\$(dirname -- "\$0")" && pwd)"
exec "\$BASE/runtime/bin/python" -m paperrader.interface.bridge "\$@"
EOF
    chmod +x "$DIST/paperrader"
fi

if [ "$OS" = "windows" ]; then
    echo "Built $DIST/paperrader.cmd (standalone CPython via uv/python-build-standalone)"
else
    echo "Built $DIST/paperrader (standalone CPython via uv/python-build-standalone)"
fi
