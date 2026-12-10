"""Retrieval and generation evaluation metrics."""

from __future__ import annotations

from typing import Any


def compute_recall_at_k(retrieved: list, gold_chunks: list, k: int) -> float:
    """Recall@k at chunk level: fraction of gold chunks retrieved in top-k."""
    if not gold_chunks:
        return 0.0
    retrieved_keys = set()
    for index, chunk in enumerate(retrieved or []):
        if index >= k:
            break
        key = chunk.get("chunk_id") or chunk.get("id")
        if key:
            retrieved_keys.add(str(key))
    gold_keys = set()
    for chunk in gold_chunks or []:
        key = chunk.get("chunk_id") or chunk.get("id")
        if key:
            gold_keys.add(str(key))
    if not gold_keys:
        return 0.0
    hits = len(retrieved_keys & gold_keys)
    return float(hits) / float(len(gold_keys))


def compute_mrr(retrieved: list, gold_chunks: list) -> float:
    """Mean reciprocal rank: 1 / (rank of first relevant chunk + 1)."""
    if not gold_chunks:
        return 0.0
    gold_keys = set()
    for chunk in gold_chunks or []:
        key = chunk.get("chunk_id") or chunk.get("id")
        if key:
            gold_keys.add(str(key))
    if not gold_keys:
        return 0.0
    for index, chunk in enumerate(retrieved or []):
        key = chunk.get("chunk_id") or chunk.get("id")
        if key and str(key) in gold_keys:
            return float(1.0 / (index + 1))
    return 0.0


def compute_rouge_l(reference: str, hypothesis: str) -> float:
    """ROUGE-L score between reference and generated answer."""
    if not reference or not hypothesis:
        return 0.0
    from rouge_score import rouge_scorer

    scorer = rouge_scorer.RougeScorer(["rougeL"], use_stemmer=False)
    scores = scorer.score(reference, hypothesis)
    return float(scores["rougeL"].fmeasure)


def compute_bert_score(reference: str, hypothesis: str) -> dict:
    """BERTScore precision/recall/F1 between reference and hypothesis."""
    if not reference or not hypothesis:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0}
    from bert_score import score

    precision, recall, f1 = score(
        [reference], [hypothesis], model_type="bert-base-uncased", lang="en"
    )
    return {
        "precision": float(precision.item()),
        "recall": float(recall.item()),
        "f1": float(f1.item()),
    }
