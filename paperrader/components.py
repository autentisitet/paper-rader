# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Optional runtime components.

Some capabilities are deliberately not part of the base install. They can be
installed and removed at runtime by the CLI or the desktop bridge, for example
PDF full-text extraction (``pypdf``).

Security note: components are defined in this registry and never accept
arbitrary package names from the UI.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from importlib.metadata import PackageNotFoundError, version
from typing import Any

COMPONENTS: dict[str, dict[str, str]] = {
    "pdf": {
        "id": "pdf",
        "title": "PDF full-text extraction",
        "description": "Extract text from downloaded PDFs with pypdf (pure Python).",
        "module": "pypdf",
        "specifier": "pypdf>=5",
    },
}

_PIP_TIMEOUT = 300


def _tail(text: str, limit: int = 500) -> str:
    cleaned = " ".join(text.split())
    return cleaned[-limit:] if len(cleaned) > limit else cleaned


def _pip_available() -> bool:
    try:
        import pip  # noqa: F401
        return True
    except ImportError:
        pass
    return importlib.util.find_spec("ensurepip") is not None


def _run_python(args: list[str], *, timeout: int = _PIP_TIMEOUT) -> subprocess.CompletedProcess[str]:
    """Run Python/pip with a UTF-8 pipe environment on every platform."""
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    try:
        return subprocess.run(
            [sys.executable, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"python {' '.join(args)} timed out after {timeout}s") from None
    except OSError as exc:
        raise RuntimeError(f"cannot run python {' '.join(args)}: {exc}") from None


def _ensure_pip() -> None:
    try:
        import pip  # noqa: F401
        return
    except ImportError:
        pass
    result = _run_python(["-m", "ensurepip", "--default-pip"])
    if result.returncode != 0:
        detail = _tail(result.stderr or result.stdout) or f"exit status {result.returncode}"
        raise RuntimeError(f"pip bootstrap failed: {detail}")


def _pip(command: list[str]) -> None:
    _ensure_pip()
    result = _run_python(
        ["-m", "pip", *command, "--disable-pip-version-check", "--no-input"],
    )
    if result.returncode != 0:
        detail = _tail(result.stderr or result.stdout) or f"pip exited with status {result.returncode}"
        raise RuntimeError(detail)


def status() -> list[dict[str, Any]]:
    """Report every registered component and whether it is installed."""
    installable = _pip_available()
    result: list[dict[str, Any]] = []
    for spec in COMPONENTS.values():
        module = spec["module"]
        installed = importlib.util.find_spec(module) is not None
        installed_version: str | None = None
        if installed:
            try:
                installed_version = version(spec.get("distribution", module))
            except PackageNotFoundError:
                installed_version = None
        result.append(
            {
                "id": spec["id"],
                "title": spec["title"],
                "description": spec["description"],
                "installed": installed,
                "version": installed_version,
                "installable": installable,
            }
        )
    return result


def install(component: str) -> dict[str, Any]:
    """Install an optional component into the current Python environment."""
    spec = COMPONENTS.get(component)
    if spec is None:
        raise ValueError(f"unknown component: {component}")
    _pip(["install", spec["specifier"]])
    for item in status():
        if item["id"] == component:
            return item
    raise RuntimeError(f"component {component} disappeared after install")


def uninstall(component: str) -> None:
    """Remove an optional component from the current Python environment."""
    spec = COMPONENTS.get(component)
    if spec is None:
        raise ValueError(f"unknown component: {component}")
    _pip(["uninstall", "-y", spec["module"]])
