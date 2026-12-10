"""Prepare an exact-PMID PubMedQA corpus without replacing existing data."""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.logging_config import logger

NCBI_EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"


def normalize_pmid(value) -> str | None:
    text = str(value or "").strip()
    if text.lower().startswith("pmid:"):
        text = text[5:].strip()
    if not text.isdigit() or int(text) <= 0:
        return None
    return "PMID:" + str(int(text))


def _element_text(element) -> str:
    return " ".join("".join(element.itertext()).split()) if element is not None else ""


def parse_pubmed_articles(xml_content: bytes) -> dict[str, dict]:
    """Parse EFetch XML and keep only records with an actual PMID and abstract."""
    root = ET.fromstring(xml_content)
    articles = {}
    for record in root.findall(".//PubmedArticle"):
        citation = record.find("./MedlineCitation")
        article = citation.find("./Article") if citation is not None else None
        pmid = normalize_pmid(
            citation.findtext("./PMID") if citation is not None else None
        )
        if not pmid or article is None:
            continue

        title = _element_text(article.find("./ArticleTitle"))
        abstract_parts = []
        abstract = article.find("./Abstract")
        if abstract is not None:
            for section in abstract.findall("./AbstractText"):
                text = _element_text(section)
                if not text:
                    continue
                label = str(section.get("Label") or "").strip()
                abstract_parts.append((label + ": " if label else "") + text)
        abstract_text = " ".join(abstract_parts).strip()
        if not abstract_text:
            continue

        pub_date = article.find("./Journal/JournalIssue/PubDate")
        date_text = ""
        if pub_date is not None:
            date_text = (
                pub_date.findtext("./Year")
                or pub_date.findtext("./MedlineDate")
                or ""
            )
        articles[pmid] = {
            "article_id": pmid,
            "title": title,
            "pub_date": " ".join(date_text.split()),
            "abstract": abstract_text,
            "source": "NCBI PubMed E-utilities",
        }
    return articles


def fetch_pubmed_articles(
    pmids: list[str], batch_size: int = 100, delay_seconds: float = 0.34
) -> dict[str, dict]:
    """Fetch PubMed abstracts in NCBI-compliant batches with explicit failures."""
    normalized_pmids = list(
        dict.fromkeys(pmid for value in pmids if (pmid := normalize_pmid(value)))
    )
    articles = {}
    api_key = os.environ.get("NCBI_API_KEY", "").strip()
    email = os.environ.get("NCBI_EMAIL", "").strip()

    for start in range(0, len(normalized_pmids), max(1, int(batch_size))):
        batch = normalized_pmids[start : start + max(1, int(batch_size))]
        params = {
            "db": "pubmed",
            "id": ",".join(pmid.removeprefix("PMID:") for pmid in batch),
            "retmode": "xml",
        }
        if api_key:
            params["api_key"] = api_key
        if email:
            params["email"] = email
        request = urllib.request.Request(
            NCBI_EFETCH_URL + "?" + urllib.parse.urlencode(params),
            headers={"User-Agent": "GraphRAG coursework PubMedQA dataset preparation"},
        )
        for attempt in range(3):
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    batch_articles = parse_pubmed_articles(response.read())
                articles.update(
                    {
                        pmid: article
                        for pmid, article in batch_articles.items()
                        if pmid in batch
                    }
                )
                break
            except (urllib.error.URLError, TimeoutError, ET.ParseError) as exc:
                if attempt == 2:
                    raise RuntimeError(
                        "PubMed EFetch failed for batch starting at record "
                        + str(start)
                    ) from exc
                time.sleep(2**attempt)
        if start + batch_size < len(normalized_pmids):
            time.sleep(max(0.0, float(delay_seconds)))
    return articles


def load_labeled_questions() -> list[dict]:
    from datasets import load_dataset

    dataset = load_dataset("qiaojin/PubMedQA", "pqa_labeled")
    questions = []
    for row in dataset["train"]:
        pmid = normalize_pmid(row.get("pubid"))
        question = str(row.get("question") or "").strip()
        reference = str(row.get("long_answer") or "").strip()
        if not pmid or not question or not reference:
            continue
        context = row.get("context") or {}
        questions.append(
            {
                "pubid": pmid.removeprefix("PMID:"),
                "article_id": pmid,
                "question": question,
                "contexts": [
                    str(item)
                    for item in (context.get("contexts") or [])
                    if str(item).strip()
                ],
                "long_answer": reference,
                "final_decision": str(row.get("final_decision") or ""),
            }
        )
    return questions


def prepare_verified_records(
    questions: list[dict],
    sample_size: int = 200,
    random_seed: int = 42,
    batch_size: int = 100,
    delay_seconds: float = 0.34,
) -> tuple[list[dict], list[dict]]:
    """Fetch exact-PMID abstracts until the requested number of questions match."""
    shuffled = list(questions)
    random.Random(random_seed).shuffle(shuffled)
    unique_pmids = list(
        dict.fromkeys(
            question["article_id"]
            for question in shuffled
            if normalize_pmid(question.get("article_id"))
        )
    )

    articles = {}
    matched = []
    for start in range(0, len(unique_pmids), max(1, int(batch_size))):
        batch = unique_pmids[start : start + max(1, int(batch_size))]
        articles.update(
            fetch_pubmed_articles(
                batch,
                batch_size=len(batch),
                delay_seconds=delay_seconds,
            )
        )
        matched = [
            question
            for question in shuffled
            if question["article_id"] in articles
        ][: max(0, int(sample_size))]
        if len(matched) >= sample_size:
            break
        if start + batch_size < len(unique_pmids):
            time.sleep(max(0.0, float(delay_seconds)))

    matched_ids = {question["article_id"] for question in matched}
    selected_articles = [
        articles[pmid] for pmid in unique_pmids if pmid in matched_ids
    ]
    return selected_articles, matched


def _write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    try:
        with temporary_path.open("w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        temporary_path.replace(path)
    except Exception:
        if temporary_path.exists():
            temporary_path.unlink()
        raise


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fetch genuine PubMed abstracts for labeled PubMedQA questions."
    )
    parser.add_argument("--sample-size", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--force",
        action="store_true",
        help="Replace only this script's curated output files.",
    )
    args = parser.parse_args()
    if args.sample_size < 1:
        raise ValueError("--sample-size must be at least 1")

    raw_path = (
        PROJECT_ROOT
        / "data"
        / "raw"
        / ("pubmedqa_articles_" + str(args.sample_size) + ".json")
    )
    matched_path = (
        PROJECT_ROOT
        / "data"
        / "processed"
        / ("pubmedqa_matched_by_pubid_" + str(args.sample_size) + ".json")
    )
    existing = [path for path in (raw_path, matched_path) if path.exists()]
    if existing and not args.force:
        raise FileExistsError(
            "Refusing to overwrite existing curated data: "
            + ", ".join(str(path) for path in existing)
            + ". Use --force only if replacement is intended."
        )

    questions = load_labeled_questions()
    articles, matched = prepare_verified_records(
        questions, sample_size=args.sample_size, random_seed=args.seed
    )
    if len(matched) != args.sample_size:
        raise RuntimeError(
            "Only "
            + str(len(matched))
            + " exact-PMID questions had PubMed abstracts; expected "
            + str(args.sample_size)
            + ". No output files were written."
        )

    article_ids = {article["article_id"] for article in articles}
    if any(question["article_id"] not in article_ids for question in matched):
        raise RuntimeError("Internal exact-PMID match validation failed")
    _write_json(raw_path, articles)
    _write_json(matched_path, matched)
    logger.info(
        "Saved %d PubMed articles and %d exact-PMID questions to %s and %s",
        len(articles),
        len(matched),
        raw_path,
        matched_path,
    )


if __name__ == "__main__":
    main()
