"""Citation integrity checks for generated answers and retrieved evidence."""

from __future__ import annotations

import re

PMID_CITATION_RE = re.compile(r"(?i)\bPMID\s*:\s*(\d{4,9})\b")
PMID_ARTICLE_RE = re.compile(r"(?i)^\s*PMID\s*:\s*(\d{4,9})\s*$")


def _pmid_set(values) -> set[str]:
    pmids: set[str] = set()
    for value in values or []:
        if isinstance(value, dict):
            candidates = (value.get("pmid"), value.get("article_id"))
        else:
            candidates = (value,)
        for candidate in candidates:
            if candidate is None:
                continue
            match = PMID_ARTICLE_RE.match(str(candidate))
            if match:
                pmids.add(match.group(1))
            elif str(candidate).strip().isdigit():
                pmids.add(str(candidate).strip())
    return pmids


def validate_answer_citations(answer: str, retrieved: list[dict]) -> dict:
    """Separate supported and unsupported PMID citations without inventing IDs.

    The raw hypothesis is retained for audit. The display-safe text replaces
    each unsupported PMID token with a neutral warning and returns verified
    citation IDs separately.
    """
    raw = str(answer or "")
    available = _pmid_set(retrieved)
    cited = sorted(set(PMID_CITATION_RE.findall(raw)))
    unsupported = sorted(set(cited) - available)

    def replace_unsupported(match: re.Match) -> str:
        pmid = match.group(1)
        if pmid in available:
            return match.group(0)
        return "[citation not verified against retrieved sources]"

    safe_text = PMID_CITATION_RE.sub(replace_unsupported, raw)
    return {
        "raw_answer": raw,
        "display_answer": safe_text,
        "retrieved_pmids": sorted(available),
        "cited_pmids": cited,
        "verified_pmids": sorted(set(cited) & available),
        "unsupported_pmids": unsupported,
        "has_verified_citation": bool(set(cited) & available),
        "citation_warning": (
            bool(unsupported)
            or (bool(available) and not bool(set(cited) & available))
        ),
    }
