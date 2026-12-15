# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Optional PDF text extraction (``pypdf``)."""

from __future__ import annotations

import importlib.util
from pathlib import Path


def extract_text(pdf_path: Path) -> str | None:
    """Extract text from a PDF with pypdf (installed via the ``pdf`` extra)."""
    try:
        from pypdf import PdfReader
    except ImportError:
        return None

    try:
        reader = PdfReader(str(pdf_path))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception:
        return None


def pdf_text_available() -> bool:
    """Return True when the optional ``pypdf`` component is installed."""
    return importlib.util.find_spec("pypdf") is not None
