"""Text preprocessing utilities for the GraphRAG project."""

from __future__ import annotations

import re
from html import unescape
from typing import Any

from config.logging_config import logger

_UNWANTED_PATTERNS = [
    re.compile(r"^\s*(?:#|\d+\.)\s+", re.IGNORECASE),
    re.compile(r"\s+", re.IGNORECASE),
]


def clean_text(text: str) -> str:
    """Clean raw abstract text: unescape HTML entities and collapse whitespace."""
    if not text:
        return ""
    cleaned = unescape(str(text))
    cleaned = cleaned.replace("\xa0", " ")
    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = cleaned.strip()
    return cleaned


def truncate(text: str, max_length: int) -> str:
    """Truncate text to a maximum number of characters."""
    if text is None:
        return ""
    text = str(text)
    if len(text) <= max_length:
        return text
    return text[:max_length]


def prepare_record(record: dict, title_key: str = "title", abstract_key: str = "abstract") -> dict:
    """Normalize a raw dataset record into article_id/title/pub_date/abstract."""
    prepared = dict(record)
    prepared["title"] = clean_text(str(prepared.get(title_key) or ""))
    prepared["abstract"] = clean_text(str(prepared.get(abstract_key) or ""))
    prepared["pub_date"] = clean_text(str(prepared.get("pub_date") or prepared.get("publication_date") or ""))
    prepared["article_id"] = str(prepared.get("article_id") or prepared.get("id") or "")
    return prepared
