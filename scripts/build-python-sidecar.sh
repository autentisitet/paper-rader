#!/bin/sh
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

uv venv --python "$PYBIN" --relocatable --clear "$DIST/venv"
if [ "$OS" = "windows" ]; then
    VPY="$DIST/venv/Scripts/python.exe"
else
    VPY="$DIST/venv/bin/python"
fi
"$VPY" -m ensurepip --default-pip
uv pip install --python "$VPY" "$REPO"

if [ "$OS" != "windows" ]; then
    # `uv venv` leaves `venv/bin/python` as an absolute symlink into the standalone
    # runtime. Rewrite it to a relative target so the whole sidecar folder stays portable.
    CPY_BIN="$(dirname "$PYBIN")"
    CPY_DIR="$(dirname "$CPY_BIN")"
    REL_PY="../../$(basename "$CPY_DIR")/bin/$(basename "$PYBIN")"
    ln -sfn "$REL_PY" "$VPY"

    # `uv python install` also leaves an absolute alias symlink (e.g.
    # `cpython-3.12-linux-x86_64-gnu`). Remove it so moving the sidecar leaves
    # no broken links inside the packaged resources tree.
    for link in "$DIST"/cpython-"${PYTHON_VERSION}"-*; do
        if [ -L "$link" ]; then
            rm -f "$link"
        fi
    done
fi

if [ "$OS" = "windows" ]; then
    cat > "$DIST/paperrader.cmd" <<'EOF'
@echo off
"%~dp0venv\Scripts\python.exe" -m paperrader.interface.bridge %*
EOF
else
    cat > "$DIST/paperrader" <<EOF
#!/bin/sh
BASE="\$(CDPATH= cd -- "\$(dirname -- "\$0")" && pwd)"
exec "\$BASE/venv/bin/python" -m paperrader.interface.bridge "\$@"
EOF
    chmod +x "$DIST/paperrader"
fi

if [ "$OS" = "windows" ]; then
    echo "Built $DIST/paperrader.cmd (standalone CPython via uv/python-build-standalone)"
else
    echo "Built $DIST/paperrader (standalone CPython via uv/python-build-standalone)"
fi
