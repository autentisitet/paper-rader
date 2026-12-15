# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""CLI exit status contract and its user-facing description."""

from __future__ import annotations

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_USAGE = 2
EXIT_INTERRUPTED = 130

EXIT_CODES: tuple[tuple[int, str, str], ...] = (
    (EXIT_OK, "success", "the command completed (shell true)"),
    (EXIT_FAILURE, "failure", "generic runtime failure; not subdivided"),
    (EXIT_USAGE, "usage error", "invalid command, input, or configuration (argparse convention)"),
    (EXIT_INTERRUPTED, "interrupted", "Ctrl+C / SIGINT (128 + SIGINT); never a business error"),
)


def render_exit_codes() -> str:
    lines = ["Exit status codes (same on Linux, macOS, and Windows):", ""]
    for code, name, description in EXIT_CODES:
        lines.append(f"  {code:<4} {name:<12} {description}")
    lines += [
        "",
        "HTTP status codes (e.g. 404, 500) and shell-reserved codes (126, 127, other 128+n)",
        "are never returned as application statuses.",
    ]
    return "\n".join(lines)
