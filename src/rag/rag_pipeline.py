"""GraphRAG retrieval and generation pipeline."""

from __future__ import annotations

from typing import Any


class RAGPipeline:
    """Orchestrates retrieval and generation, including graph-expansion comparison."""

    def __init__(self, retriever, generator, graph_reranker=None) -> None:
        self.retriever = retriever
        self.generator = generator
        self.graph_reranker = graph_reranker

    def _rerank(
        self, question: str, retrieved: list, top_k: int, expand_graph: bool
    ) -> list:
        if not expand_graph or self.graph_reranker is None:
            return retrieved
        return self.graph_reranker.rerank(question, retrieved, top_k=top_k)

    def answer(self, question: str, top_k: int = 5, expand_graph: bool = True) -> dict:
        retrieved = self.retriever.retrieve(
            question, top_k=top_k, expand_graph=expand_graph
        )
        retrieved = self._rerank(question, retrieved, top_k, expand_graph)
        generation = self.generator.generate(question, retrieved)
        return {
            "question": question,
            "retrieved": retrieved,
            "answer": generation.get("answer") or "",
            "sources": generation.get("sources") or [],
            "citation_validation": generation.get("citation_validation") or {},
        }

    def answer_decomposed(
        self, question: str, top_k: int = 5, expand_graph: bool = True
    ) -> dict:
        from src.optimization.query_decomposer import QueryDecomposer

        subquestions = QueryDecomposer(self.generator).decompose(question)
        evidence_by_subquestion = {}
        merged = {}
        for subquestion in subquestions:
            results = self.retriever.retrieve(
                subquestion, top_k=top_k, expand_graph=expand_graph
            )
            evidence_by_subquestion[subquestion] = results
            for result in results:
                chunk_id = str(result.get("chunk_id") or "")
                if chunk_id and chunk_id not in merged:
                    merged[chunk_id] = result

        retrieved = sorted(
            merged.values(),
            key=lambda result: float(result.get("combined_score") or 0.0),
            reverse=True,
        )
        retrieved = self._rerank(question, retrieved, top_k, expand_graph)
        generation = self.generator.generate(question, retrieved)
        return {
            "question": question,
            "subquestions": subquestions,
            "evidence_by_subquestion": evidence_by_subquestion,
            "retrieved": retrieved,
            "answer": generation.get("answer") or "",
            "sources": generation.get("sources") or [],
            "citation_validation": generation.get("citation_validation") or {},
        }

    def compare_question(self, question: str, top_k: int = 5) -> dict:
        without = self.answer(question, top_k=top_k, expand_graph=False)
        with_graph = self.answer(question, top_k=top_k, expand_graph=True)
        return {
            "question": question,
            "retrieved_without_graph": without.get("retrieved") or [],
            "answer_without_graph": without.get("answer") or "",
            "retrieved_with_graph": with_graph.get("retrieved") or [],
            "answer_with_graph": with_graph.get("answer") or "",
        }

    def compare_questions(self, questions: list, top_k: int = 5) -> list:
        results = []
        for question in questions or []:
            results.append(self.compare_question(question, top_k=top_k))
        return results
