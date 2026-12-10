"""Data loading utilities for the GraphRAG project."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from config.settings import BASE_DIR
from config.logging_config import logger

DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"


def _article_id_from_record(record: dict, source: str):
    """Map dataset-specific identifier fields to a normalized article_id."""
    candidates = [
        "article_id",
        "id",
        "pubmed_id",
        "PMID",
        "pmcid",
        "PMCID",
        "doi",
        "DOI",
    ]
    lowered = {str(k).lower(): k for k in record.keys()}
    for candidate in candidates:
        key = lowered.get(candidate.lower())
        if key is None:
            continue
        value = record.get(key)
        if value is None:
            continue
        text = str(value).strip()
        if not text:
            continue
        if text.isdigit():
            return "PMID:" + str(int(text))
        return text
    logger.debug("No identifier found for record in source %s: %s", source, record)
    return None


def load_raw_pubmed(path: Path):
    """Load raw PubMed abstract records from a JSON file."""
    records = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            records.append(json.loads(line))
    return records


def save_jsonl(records, path: Path) -> None:
    """Save records as JSON Lines to the given path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record) + "\n")


def sample_records(records, sample_size: int, random_seed: int):
    """Deterministically sample records from the full set."""
    import random

    if sample_size is None or sample_size >= len(records):
        return list(records)
    rng = random.Random(random_seed)
    return rng.sample(records, min(sample_size, len(records)))


def validate_records(records):
    """Validate and filter malformed records, returning kept records and issues."""
    kept = []
    issues = []
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            issues.append("Record at index " + str(index) + " is not a JSON object")
            continue
        if not record.get("abstract") or not str(record.get("abstract")).strip():
            issues.append("Record at index " + str(index) + " has empty abstract")
            continue
        article_id = _article_id_from_record(record, "pubmed")
        if not article_id:
            issues.append("Record at index " + str(index) + " has no usable article id")
            continue
        kept.append(record)
    return kept, issues
