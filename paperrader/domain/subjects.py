# Copyright (C) 2026 autentisitet
# SPDX-License-Identifier: GPL-3.0-or-later

"""Canonical academic subjects and source-specific mappings."""

from __future__ import annotations

import re
from typing import Any

TOP_LEVEL_SUBJECTS = {
    "biology",
    "chemistry",
    "computer-science",
    "economics",
    "engineering",
    "environmental-science",
    "materials-science",
    "mathematics",
    "medicine",
    "physics",
    "psychology",
    "social-science",
    "statistics",
}

_ARXIV_PREFIXES = {
    "astro-ph": "physics.astronomy",
    "cond-mat": "physics.condensed-matter",
    "cs": "computer-science",
    "econ": "economics",
    "eess": "engineering",
    "gr-qc": "physics.gravitation",
    "hep-ex": "physics.high-energy-experiment",
    "hep-lat": "physics.high-energy-lattice",
    "hep-ph": "physics.high-energy-phenomenology",
    "hep-th": "physics.high-energy-theory",
    "math": "mathematics",
    "math-ph": "mathematics.mathematical-physics",
    "nlin": "physics.nonlinear-sciences",
    "nucl-ex": "physics.nuclear-experiment",
    "nucl-th": "physics.nuclear-theory",
    "physics": "physics",
    "q-bio": "biology",
    "q-fin": "economics.finance",
    "quant-ph": "physics.quantum",
    "stat": "statistics",
}

_ARXIV_CS = {
    "AI": "artificial-intelligence",
    "CL": "natural-language-processing",
    "CV": "computer-vision",
    "DB": "databases",
    "DC": "distributed-computing",
    "DS": "data-structures-algorithms",
    "GT": "game-theory",
    "HC": "human-computer-interaction",
    "IR": "information-retrieval",
    "LG": "machine-learning",
    "MA": "multi-agent-systems",
    "NE": "neural-computing",
    "NI": "networking",
    "OS": "operating-systems",
    "PL": "programming-languages",
    "RO": "robotics",
    "SE": "software-engineering",
    "SI": "social-information-networks",
    "SY": "systems-control",
}

_FIELD_MAP = {
    "biology": "biology",
    "business": "economics.business",
    "chemistry": "chemistry",
    "computer science": "computer-science",
    "economics": "economics",
    "engineering": "engineering",
    "environmental science": "environmental-science",
    "geography": "social-science.geography",
    "geology": "environmental-science.geology",
    "materials science": "materials-science",
    "mathematics": "mathematics",
    "medicine": "medicine",
    "philosophy": "social-science.philosophy",
    "physics": "physics",
    "political science": "social-science.political-science",
    "psychology": "psychology",
    "sociology": "social-science.sociology",
}


def normalize_subject(value: str) -> str:
    """Normalize a user- or source-provided subject identifier."""
    value = value.strip().lower().replace("_", "-")
    value = re.sub(r"\s+", "-", value)
    value = re.sub(r"[^a-z0-9.-]+", "", value)
    aliases = {
        "cs": "computer-science",
        "computer-sciences": "computer-science",
        "math": "mathematics",
        "medical": "medicine",
        "stat": "statistics",
    }
    return aliases.get(value, value)


def subject_matches(actual: str, requested: str) -> bool:
    """Return whether two canonical subjects overlap by hierarchy."""
    actual = normalize_subject(actual)
    requested = normalize_subject(requested)
    return actual == requested or actual.startswith(requested + ".") or requested.startswith(actual + ".")


def evidence(subject: str, source: str, native: str, confidence: float) -> dict[str, Any]:
    """Build a normalized, serializable subject-evidence record."""
    return {
        "subject": normalize_subject(subject),
        "source": source,
        "native": native,
        "confidence": round(max(0.0, min(float(confidence), 1.0)), 2),
    }


def arxiv_subject(category: str) -> str | None:
    """Map an arXiv category such as ``cs.IR`` to a canonical subject."""
    category = category.strip()
    if category.startswith("cs."):
        detail = _ARXIV_CS.get(category.split(".", 1)[1])
        return f"computer-science.{detail}" if detail else "computer-science"
    prefix = category.split(".", 1)[0]
    return _ARXIV_PREFIXES.get(prefix)


def field_subject(field: str) -> str | None:
    """Map a broad field-of-study label to a canonical subject."""
    return _FIELD_MAP.get(field.strip().lower())


def openalex_subjects(work: dict) -> list[dict[str, Any]]:
    """Extract canonical evidence from OpenAlex topic metadata."""
    records: list[dict[str, Any]] = []
    for topic in work.get("topics") or []:
        hierarchy = [topic.get("domain") or {}, topic.get("field") or {}, topic.get("subfield") or {}]
        mapped = None
        native = topic.get("display_name") or ""
        for level in hierarchy:
            name = level.get("display_name") or ""
            mapped = field_subject(name)
            if mapped:
                native = name
                break
        if mapped:
            records.append(evidence(mapped, "openalex", native, topic.get("score") or 0.8))
    return unique_evidence(records)


def unique_evidence(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate evidence while retaining the strongest record per source/native/subject."""
    merged: dict[tuple[str, str, str], dict[str, Any]] = {}
    for record in records:
        key = (record["subject"], record["source"], record["native"])
        if key not in merged or record["confidence"] > merged[key]["confidence"]:
            merged[key] = record
    return list(merged.values())


def subjects_from_evidence(records: list[dict[str, Any]]) -> list[str]:
    """Return stable unique canonical subjects represented by evidence records."""
    return sorted({r["subject"] for r in records if r.get("subject")})
