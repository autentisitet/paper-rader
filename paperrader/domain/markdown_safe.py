# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Escape untrusted academic metadata before writing Markdown documents."""

from __future__ import annotations

from urllib.parse import quote, urlsplit


def safe_text(value: str) -> str:
    """Render untrusted text literally rather than as Markdown or raw HTML."""
    escaped = value.replace("\\", "\\\\")
    for char in ("`", "*", "_", "[", "]", "<", ">", "|", "#"):
        escaped = escaped.replace(char, "\\" + char)
    return escaped.replace("&", "&amp;")


def safe_line(value: str) -> str:
    return safe_text(" ".join(value.split()))


def safe_url(value: str | None) -> str | None:
    """Only link to absolute HTTP(S) URLs, encoding Markdown delimiters."""
    if not value:
        return None
    parsed = urlsplit(value.strip())
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
        return None
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        return None
    return quote(parsed.geturl(), safe="/:@?&=+#%,;-._~!$'*")


def safe_link(label: str, value: str | None) -> str | None:
    url = safe_url(value)
    return f"[{label}]({url})" if url else None
