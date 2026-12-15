# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Configuration loading (environment + optional .env file)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(path: Path) -> None:
    """Minimal .env loader: never overrides already-set environment variables."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("\"'")
        if key and key not in os.environ:
            os.environ[key] = value


def _env_float(name: str, default: str) -> float:
    raw = os.environ.get(name, default)
    try:
        return float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {raw!r}") from None


def _env_int(name: str, default: str) -> int:
    raw = os.environ.get(name, default)
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be an integer, got {raw!r}") from None


@dataclass
class Config:
    library_dir: Path
    semantic_scholar_key: str | None = None
    ieee_xplore_key: str | None = None
    mailto: str = ""
    timeout: float = 25.0
    max_pdf_mb: int = 50
    user_agent: str = "paperrader/0.3 (local research CLI)"
    zotero_local_url: str = "http://127.0.0.1:23119/api"
    zotero_api_key: str | None = None
    zotero_user_id: str | None = None
    zotero_group_id: str | None = None
    zotero_collection: str | None = None
    obsidian_vault: str | None = None
    obsidian_folder: str = "literature"

    @classmethod
    def load(cls, dotenv_path: str | Path = ".env") -> Config:
        load_dotenv(Path(dotenv_path))
        lib = Path(os.environ.get("PAPERRADER_LIBRARY", "./library")).expanduser()
        return cls(
            library_dir=lib,
            semantic_scholar_key=os.environ.get("SEMANTIC_SCHOLAR_API_KEY") or None,
            ieee_xplore_key=os.environ.get("IEEE_XPLORE_API_KEY") or None,
            mailto=os.environ.get("PAPERRADER_MAILTO", ""),
            timeout=_env_float("PAPERRADER_TIMEOUT", "25"),
            max_pdf_mb=_env_int("PAPERRADER_MAX_PDF_MB", "50"),
            zotero_local_url=os.environ.get("ZOTERO_LOCAL_URL", "http://127.0.0.1:23119/api"),
            zotero_api_key=os.environ.get("ZOTERO_API_KEY") or None,
            zotero_user_id=os.environ.get("ZOTERO_USER_ID") or None,
            zotero_group_id=os.environ.get("ZOTERO_GROUP_ID") or None,
            zotero_collection=os.environ.get("ZOTERO_COLLECTION") or None,
            obsidian_vault=os.environ.get("OBSIDIAN_VAULT") or None,
            obsidian_folder=os.environ.get("OBSIDIAN_FOLDER", "literature"),
        )

    def ensure_library(self) -> Path:
        self.library_dir.mkdir(parents=True, exist_ok=True)
        return self.library_dir


_PROXY_VARS = ("ALL_PROXY", "all_proxy", "HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy")


def normalize_proxy_env(environ=None) -> None:
    """Rewrite ``socks://`` proxy URLs to ``socks5://`` (httpx rejects the bare scheme)."""
    import os

    env = os.environ if environ is None else environ
    for name in _PROXY_VARS:
        value = env.get(name)
        if value and value.lower().startswith("socks://"):
            env[name] = "socks5://" + value[len("socks://") :]
