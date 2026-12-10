import math

import pytest

from config.settings import BASE_DIR
from src.evaluation import evaluation
from src.evaluation.metrics import (
    compute_bert_score,
    compute_mrr,
    compute_recall_at_k,
    compute_rouge_l,
)


def test_recall_at_k_partial():
    retrieved = [
        {"chunk_id": "c1"},
        {"chunk_id": "c2"},
    ]
    gold = [{"chunk_id": "c2"}, {"chunk_id": "c3"}]
    assert compute_recall_at_k(retrieved, gold, k=5) == 0.5


def test_recall_at_k_perfect():
    retrieved = [{"chunk_id": "c1"}, {"chunk_id": "c2"}]
    gold = [{"chunk_id": "c1"}, {"chunk_id": "c2"}]
    assert compute_recall_at_k(retrieved, gold, k=5) == 1.0


def test_mrr_first_rank():
    retrieved = [{"chunk_id": "c1"}, {"chunk_id": "c2"}]
    gold = [{"chunk_id": "c2"}]
    assert math.isclose(compute_mrr(retrieved, gold), 0.5)


def test_rouge_l_perfect_match():
    assert compute_rouge_l("obesity causes diabetes", "obesity causes diabetes") > 0.9


def test_bert_score_structure():
    scores = compute_bert_score("obesity causes diabetes", "obesity causes diabetes")
    assert set(scores) == {"precision", "recall", "f1"}
    for value in scores.values():
        assert 0.0 <= float(value) <= 1.5


def test_evaluation_paths_resolve_from_project_root():
    assert evaluation.PROJECT_ROOT == BASE_DIR
    assert evaluation.CHUNKS_DIR == BASE_DIR / "data" / "chunks"
    assert evaluation.MATCHED_PATH.name == "pubmedqa_matched_by_pubid.json"


def test_local_retrieve_vectorized_cosine_keeps_rank_and_scores():
    class EmbeddingManager:
        def encode_query(self, query):
            return [1.0, 0.0]

    chunks = [
        {"chunk_id": "aligned", "article_id": "PMID:1", "text": "a"},
        {"chunk_id": "orthogonal", "article_id": "PMID:2", "text": "b"},
        {"chunk_id": "scaled", "article_id": "PMID:3", "text": "c"},
    ]
    ranked = evaluation.local_retrieve(
        "query",
        chunks,
        top_k=3,
        embedding_manager=EmbeddingManager(),
        chunk_vectors=[[1.0, 0.0], [0.0, 1.0], [3.0, 0.0]],
    )

    assert [row["chunk_id"] for row in ranked] == ["aligned", "scaled", "orthogonal"]
    assert ranked[0]["vector_similarity"] == pytest.approx(1.0)
    assert ranked[1]["vector_similarity"] == pytest.approx(1.0)
    assert ranked[2]["vector_similarity"] == pytest.approx(0.0)


def test_empty_verified_question_set_is_rejected(monkeypatch, tmp_path):
    matched_path = tmp_path / "pubmedqa_matched_by_pubid.json"
    matched_path.write_text("[]", encoding="utf-8")
    monkeypatch.setattr(evaluation, "MATCHED_PATH", matched_path)

    with pytest.raises(RuntimeError, match="No questions were loaded"):
        evaluation.run_evaluation()


def test_graph_evaluation_retrieves_ten_chunks_for_recall_at_ten(monkeypatch):
    class Manager:
        @classmethod
        def from_settings(cls):
            return cls()

        def is_available(self):
            return True

        def close(self):
            pass

    class Retriever:
        requested_limits = []

        def __init__(self, **kwargs):
            pass

        def retrieve(self, question, top_k, expand_graph):
            self.requested_limits.append(top_k)
            return [{"chunk_id": "chunk-" + str(i)} for i in range(top_k)]

    class Reranker:
        requested_limits = []

        def __init__(self, manager):
            pass

        def rerank(self, question, retrieved, top_k):
            self.requested_limits.append(top_k)
            return retrieved[:top_k]

    class EmbeddingManager:
        @classmethod
        def from_defaults(cls):
            return cls()

    from src.graph import neo4j_manager
    from src.rag import retriever
    from src.optimization import graph_reranker
    from src.embeddings import embedding_manager

    monkeypatch.setattr(neo4j_manager, "Neo4jManager", Manager)
    monkeypatch.setattr(retriever, "Retriever", Retriever)
    monkeypatch.setattr(graph_reranker, "GraphReranker", Reranker)
    monkeypatch.setattr(embedding_manager, "EmbeddingManager", EmbeddingManager)
    monkeypatch.setattr(
        evaluation,
        "get_gold_chunks",
        lambda article_id, strategy, prefix="": [{"chunk_id": "chunk-9"}],
    )

    metrics = evaluation.compute_graph_expanded_metrics(
        [{"question": "test", "article_id": "PMID:1"}]
    )

    assert Retriever.requested_limits == [10]
    assert Reranker.requested_limits == [10]
    assert metrics["recall_at_10"] == 1.0
