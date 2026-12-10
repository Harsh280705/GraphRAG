"""Baseline comparisons across chunking strategies and graph expansion."""

from __future__ import annotations


def run_baseline_comparisons() -> dict:
    """Compare retrieval baselines for chunking strategy and graph expansion."""
    from src.evaluation.evaluation import compute_strategy_metrics, run_evaluation

    evaluation_results = run_evaluation()
    semantic = evaluation_results.get("retrieval", {}).get("semantic") or {}
    fixed = evaluation_results.get("retrieval", {}).get("fixed") or {}
    sentence = evaluation_results.get("retrieval", {}).get("sentence") or {}
    graph_semantic = evaluation_results.get("retrieval", {}).get("semantic_with_graph_expansion") or {}

    comparison = {
        "baselines": [
            {
                "strategy": "fixed",
                "graph_expansion": False,
                "recall_at_5": fixed.get("recall_at_5"),
                "recall_at_10": fixed.get("recall_at_10"),
                "mrr": fixed.get("mrr"),
            },
            {
                "strategy": "semantic",
                "graph_expansion": False,
                "recall_at_5": semantic.get("recall_at_5"),
                "recall_at_10": semantic.get("recall_at_10"),
                "mrr": semantic.get("mrr"),
            },
            {
                "strategy": "semantic",
                "graph_expansion": True,
                "recall_at_5": graph_semantic.get("recall_at_5") if graph_semantic else None,
                "recall_at_10": graph_semantic.get("recall_at_10") if graph_semantic else None,
                "mrr": graph_semantic.get("mrr") if graph_semantic else None,
            },
            {
                "strategy": "sentence",
                "graph_expansion": False,
                "recall_at_5": sentence.get("recall_at_5"),
                "recall_at_10": sentence.get("recall_at_10"),
                "mrr": sentence.get("mrr"),
            },
        ]
    }
    return comparison
