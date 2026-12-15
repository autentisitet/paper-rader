# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Make CLI and JSON-lines stdio use UTF-8 on every platform."""

from __future__ import annotations

import sys
from collections.abc import Iterable
from typing import IO


def configure_stdio(streams: Iterable[IO[str]] | None = None) -> None:
    """Reconfigure text streams to UTF-8 with replacement for bad input.

    Python defaults redirected stdio on Windows to the legacy ANSI code page
    (often cp1252). Paper titles, CJK queries, and CLI symbols such as ``✓``
    then either raise :class:`UnicodeEncodeError` or arrive mis-decoded over
    the desktop bridge pipe. Electron reads the bridge as UTF-8.
    """
    targets = tuple(streams) if streams is not None else (sys.stdin, sys.stdout, sys.stderr)
    for stream in targets:
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass
