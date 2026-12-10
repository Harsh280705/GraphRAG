"""Download and preprocess PubMed datasets from Hugging Face."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import json
from pathlib import Path

from config.settings import DatasetConfig
from config.logging_config import logger
from src.ingestion.data_loader import sample_records, validate_records

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
RAW_PATH = RAW_DIR / "pubmed_5000.json"
PROCESSED_PATH = PROCESSED_DIR / "pubmedqa_matched_by_pubid.json"


def _normalize_pubmed_id(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if text.lower().startswith("pmid:"):
        text = text[5:].strip()
    if not text.isdigit():
        return None
    number = int(text)
    if number <= 0:
        return None
    return "PMID:" + str(number)


def _record_pubmed_id(record: dict) -> str | None:
    lowered = {str(key).lower(): key for key in record}
    for field in ("pubid", "pmid", "pubmed_id"):
        key = lowered.get(field)
        if key is not None:
            normalized = _normalize_pubmed_id(record.get(key))
            if normalized:
                return normalized
    article_id_key = lowered.get("article_id")
    if article_id_key is not None:
        value = record.get(article_id_key)
        if str(value or "").strip().lower().startswith("pmid:"):
            return _normalize_pubmed_id(value)
    return None


def download_scientific_papers(sample_size: int, random_seed: int) -> list:
    """Download PubMed abstracts and deterministically sample records."""
    from datasets import load_dataset

    dataset = load_dataset("ronitHF/pubmed-10k")
    records = []
    for row in dataset["train"]:
        abstract = str(row.get("abstract") or "")
        article = str(row.get("article") or "")
        source_article_id = str(row.get("article_id") or row.get("id") or row.get("pubmed_id") or row.get("PMID") or "")
        if not source_article_id:
            import hashlib

            source_article_id = "SHA:" + hashlib.sha1(abstract.strip().lower().encode("utf-8")).hexdigest()[:12]
        records.append(
            {
                "article_id": source_article_id,
                "title": str(row.get("title") or ""),
                "pub_date": str(row.get("pub_date") or row.get("publication_date") or ""),
                "abstract": abstract,
                "source_text": article,
            }
        )
    kept, issues = validate_records(records)
    logger.info("Validated %d records with %d issues", len(kept), len(issues))
    sampled = sample_records(kept, sample_size, random_seed)
    return sampled


def download_pubmedqa() -> list:
    """Download the labeled PubMedQA subset."""
    from datasets import load_dataset

    dataset = load_dataset("qiaojin/pubmed_qa", "pqa_labeled")
    questions = []
    for row in dataset["train"]:
        pubid = row.get("pubid")
        questions.append(
            {
                "pubid": int(pubid) if pubid is not None else None,
                "article_id": _normalize_pubmed_id(pubid),
                "question": str(row.get("question") or ""),
                "contexts": (row.get("context") or {}).get("contexts") or [],
                "long_answer": str(row.get("long_answer") or ""),
                "final_decision": str(row.get("final_decision") or ""),
            }
        )
    return questions


def save_raw_json(records: list) -> None:
    import json as _json

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    with open(RAW_PATH, "w", encoding="utf-8") as handle:
        _json.dump(records, handle, indent=2)


def load_existing_articles() -> list:
    with open(RAW_PATH, "r", encoding="utf-8") as handle:
        records = json.load(handle)
    if isinstance(records, dict):
        records = records.get("articles") or records.get("data") or []
    kept, issues = validate_records(records)
    if issues:
        logger.warning("Existing raw data contains %d invalid records", len(issues))
    return kept


def save_matched(questions: list, articles: list) -> list:
    articles_by_id = {
        article_id: article
        for article in articles
        if (article_id := _record_pubmed_id(article)) is not None
    }
    matched = []
    for question_record in questions:
        article_id = _normalize_pubmed_id(
            question_record.get("pubid") or question_record.get("article_id")
        )
        if not article_id or article_id not in articles_by_id:
            continue
        article = articles_by_id[article_id]
        matched.append(
            {
                "question": question_record.get("question") or "",
                "article_id": article_id,
                "contexts": [str(c) for c in question_record.get("contexts") or []],
                "long_answer": question_record.get("long_answer") or "",
                "final_decision": question_record.get("final_decision") or "",
                "title": str(article.get("title") or ""),
                "abstract": str(article.get("abstract") or ""),
            }
        )
    return matched


def main() -> None:
    parser = argparse.ArgumentParser(description="Download GraphRAG source datasets.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Redownload the scientific abstract corpus and replace the local raw file.",
    )
    args = parser.parse_args()
    dataset_config = DatasetConfig()
    if RAW_PATH.exists() and not args.force:
        articles = load_existing_articles()
        logger.info("Reusing %d existing raw articles from %s", len(articles), RAW_PATH)
    else:
        logger.info("Downloading PubMed scientific papers dataset")
        articles = download_scientific_papers(
            dataset_config.sample_size, dataset_config.random_seed
        )
        save_raw_json(articles)
        logger.info("Saved %d raw articles to %s", len(articles), RAW_PATH)

    logger.info("Downloading PubMedQA labeled subset")
    questions = download_pubmedqa()
    logger.info("Downloaded %d PubMedQA questions", len(questions))

    matched = save_matched(questions, articles)
    if len(matched) > dataset_config.eval_sample_size:
        matched = sample_records(
            matched, dataset_config.eval_sample_size, dataset_config.random_seed
        )
    logger.info("Matched %d questions by PubMed identifier", len(matched))
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    with open(PROCESSED_PATH, "w", encoding="utf-8") as handle:
        json.dump(matched, handle, indent=2)
    logger.info("Saved matched questions to %s", PROCESSED_PATH)


if __name__ == "__main__":
    main()
