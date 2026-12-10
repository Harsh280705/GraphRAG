"""Full evaluation of retrieval and generation for the GraphRAG system."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import sys
from functools import lru_cache
from datetime import datetime, timezone
from pathlib import Path

from src.evaluation.metrics import (
    compute_mrr,
    compute_recall_at_k,
    compute_rouge_l,
)
from config.settings import BASE_DIR
from config.logging_config import logger

PROJECT_ROOT = BASE_DIR
CHUNKS_DIR = PROJECT_ROOT / "data" / "chunks"
MATCHED_PATH = PROJECT_ROOT / "data" / "processed" / "pubmedqa_matched_by_pubid.json"


@lru_cache(maxsize=12)
def load_jsonl_chunks(strategy: str, prefix: str = "") -> list:
    chunks = []
    filename = strategy + "_chunks.jsonl"
    if prefix:
        filename = prefix + "_" + filename
    path = CHUNKS_DIR / filename
    if not path.exists():
        return chunks
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            chunk = json.loads(line)
            chunk["strategy"] = strategy
            chunks.append(chunk)
    return chunks


def load_matched_questions(path: Path | None = None) -> list:
    matched_path = path or MATCHED_PATH
    if not matched_path.exists():
        logger.warning("No PubMedQA questions matched by PubMed identifier: %s", matched_path)
        return []
    with open(matched_path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if isinstance(data, dict):
        data = data.get("questions") or data.get("data") or []
    return data


def get_gold_chunks(article_id: str, strategy: str, prefix: str = "") -> list:
    chunks = load_jsonl_chunks(strategy, prefix=prefix)
    return [
        {
            "chunk_id": str(c.get("chunk_id") or ""),
            "article_id": str(c.get("article_id") or ""),
            "text": str(c.get("text") or ""),
        }
        for c in chunks
        if str(c.get("article_id") or "") == str(article_id)
    ]


def cosine_similarity(a: list, b: list) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(float(x) * float(y) for x, y in zip(a, b))
    norm_a = sum(float(x) ** 2 for x in a) ** 0.5
    norm_b = sum(float(y) ** 2 for y in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _cached_chunk_vectors(strategy: str, prefix: str, chunk_records: list, embedding_manager):
    """Persist deterministic corpus embeddings so evaluations can resume cheaply."""
    import numpy as np

    # Resolve the same path convention as load_jsonl_chunks without relying on
    # the cache's contents; the source digest invalidates stale embeddings.
    filename = (prefix + "_" if prefix else "") + strategy + "_chunks.jsonl"
    chunk_path = CHUNKS_DIR / filename
    digest = hashlib.sha256()
    digest.update(str(embedding_manager.model_name).encode("utf-8"))
    with open(chunk_path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    cache_dir = PROJECT_ROOT / "data" / ".evaluation_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"{strategy}_{digest.hexdigest()[:20]}.npy"
    if cache_path.is_file():
        vectors = np.load(cache_path, mmap_mode="r")
        if len(vectors) == len(chunk_records):
            return vectors
    vectors = embedding_manager.encode(
        [str(chunk.get("text") or "") for chunk in chunk_records],
        normalize_embeddings=True,
    )
    matrix = np.asarray(vectors, dtype=np.float32)
    temporary = cache_path.with_suffix(".npy.tmp")
    with open(temporary, "wb") as handle:
        np.save(handle, matrix, allow_pickle=False)
    os.replace(temporary, cache_path)
    return matrix


def local_retrieve(
    query: str,
    chunk_records: list,
    top_k: int = 10,
    embedding_manager=None,
    chunk_vectors: list | None = None,
) -> list:
    from src.embeddings.embedding_manager import EmbeddingManager

    if embedding_manager is None:
        embedding_manager = EmbeddingManager.from_defaults()
    query_vector = embedding_manager.encode_query(query)
    if chunk_vectors is None:
        chunk_vectors = embedding_manager.encode(
            [str(chunk.get("text") or "") for chunk in chunk_records or []],
            normalize_embeddings=True,
        )
    if len(chunk_vectors) != len(chunk_records or []):
        raise ValueError("chunk_vectors must align with chunk_records")
    # Matrix multiplication keeps the cosine definition while avoiding a
    # Python loop over every embedding dimension for every query.
    import numpy as np

    matrix = np.asarray(chunk_vectors, dtype=np.float32)
    query = np.asarray(query_vector, dtype=np.float32)
    if matrix.ndim != 2 or query.ndim != 1 or matrix.shape[1] != query.shape[0]:
        raise ValueError("query and chunk embeddings must have matching dimensions")
    dots = matrix @ query
    norms = np.linalg.norm(matrix, axis=1) * np.linalg.norm(query)
    similarities = np.divide(
        dots, norms, out=np.zeros_like(dots, dtype=np.float32), where=norms != 0
    )
    scored = []
    for chunk, similarity in zip(chunk_records or [], similarities.tolist()):
        scored.append(
            {
                "chunk_id": str(chunk.get("chunk_id") or ""),
                "article_id": str(chunk.get("article_id") or ""),
                "text": str(chunk.get("text") or ""),
                "vector_similarity": float(similarity),
                "graph_distance": None,
                "combined_score": float(similarity),
            }
        )
    scored.sort(key=lambda item: item["combined_score"], reverse=True)
    return scored[: int(top_k)]


def compute_strategy_metrics(
    strategy: str, questions: list, top_k: int = 10, chunk_prefix: str = ""
) -> dict:
    if not questions:
        return {
            "strategy": strategy,
            "recall_at_5": None,
            "recall_at_10": None,
            "mrr": None,
            "questions_evaluated": 0,
            "notes": "No PubMedQA questions have a verified PubMed identifier match in the article corpus.",
        }
    chunk_records = load_jsonl_chunks(strategy, prefix=chunk_prefix)
    from src.embeddings.embedding_manager import EmbeddingManager

    embedding_manager = EmbeddingManager.from_defaults()
    chunk_vectors = _cached_chunk_vectors(
        strategy, chunk_prefix, chunk_records, embedding_manager
    )
    chunks_by_article: dict[str, list[dict]] = {}
    for chunk in chunk_records:
        chunks_by_article.setdefault(str(chunk.get("article_id") or ""), []).append(
            {
                "chunk_id": str(chunk.get("chunk_id") or ""),
                "article_id": str(chunk.get("article_id") or ""),
                "text": str(chunk.get("text") or ""),
            }
        )
    recalls_5 = []
    recalls_10 = []
    mrps = []
    for question_record in questions:
        question = str(question_record.get("question") or "")
        gold_article_id = str(question_record.get("article_id") or "")
        gold_chunks = chunks_by_article.get(gold_article_id, [])
        retrieved_full = local_retrieve(
            question,
            chunk_records,
            top_k=top_k,
            embedding_manager=embedding_manager,
            chunk_vectors=chunk_vectors,
        )
        recalls_5.append(compute_recall_at_k(retrieved_full, gold_chunks, k=5))
        recalls_10.append(compute_recall_at_k(retrieved_full, gold_chunks, k=10))
        mrps.append(compute_mrr(retrieved_full, gold_chunks))
    return {
        "strategy": strategy,
        "recall_at_5": float(sum(recalls_5) / len(recalls_5)) if recalls_5 else 0.0,
        "recall_at_10": float(sum(recalls_10) / len(recalls_10)) if recalls_10 else 0.0,
        "mrr": float(sum(mrps) / len(mrps)) if mrps else 0.0,
        "questions_evaluated": len(recalls_5),
    }


def compute_graph_expanded_metrics(
    questions: list, top_k: int = 5, chunk_prefix: str = ""
) -> dict | None:
    """Compute retrieval metrics using Neo4j vector search plus graph expansion."""
    if not questions:
        return None
    from src.graph.neo4j_manager import Neo4jManager
    from src.rag.retriever import Retriever
    from src.optimization.graph_reranker import GraphReranker
    from src.embeddings.embedding_manager import EmbeddingManager

    manager = Neo4jManager.from_settings()
    if not manager.is_available():
        manager.close()
        return None
    try:
        embedding_manager = EmbeddingManager.from_defaults()
        retrieval_limit = max(int(top_k), 10)
        retriever = Retriever(
            embedding_model=embedding_manager,
            neo4j_manager=manager,
            top_k=retrieval_limit,
            graph_expansion_enabled=True,
            graph_expansion_depth=2,
        )
        reranker = GraphReranker(manager)
        recalls_5 = []
        recalls_10 = []
        mrps = []
        for question_record in questions:
            question = str(question_record.get("question") or "")
            gold_article_id = str(question_record.get("article_id") or "")
            gold_chunks = get_gold_chunks(
                gold_article_id, "semantic", prefix=chunk_prefix
            )
            retrieved = retriever.retrieve(
                question, top_k=retrieval_limit, expand_graph=True
            )
            retrieved = reranker.rerank(
                question, retrieved, top_k=retrieval_limit
            )
            recalls_5.append(compute_recall_at_k(retrieved, gold_chunks, k=5))
            recalls_10.append(compute_recall_at_k(retrieved, gold_chunks, k=10))
            mrps.append(compute_mrr(retrieved, gold_chunks))
        return {
            "strategy": "semantic",
            "recall_at_5": float(sum(recalls_5) / len(recalls_5)) if recalls_5 else 0.0,
            "recall_at_10": float(sum(recalls_10) / len(recalls_10)) if recalls_10 else 0.0,
            "mrr": float(sum(mrps) / len(mrps)) if mrps else 0.0,
            "questions_evaluated": len(mrps),
        }
    finally:
        manager.close()


def _questions_hash(questions: list) -> str:
    payload = json.dumps(questions, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _library_version(name: str) -> str | None:
    try:
        from importlib.metadata import version

        return version(name)
    except Exception:
        return None


def _normalise_retrieved(retrieved: list) -> list:
    contexts = []
    for row in retrieved or []:
        contexts.append(
            {
                "chunk_id": str(row.get("chunk_id") or ""),
                "article_id": str(row.get("article_id") or ""),
                "text": str(row.get("text") or ""),
                "vector_similarity": row.get("vector_similarity"),
                "graph_distance": row.get("graph_distance"),
                "combined_score": row.get("combined_score"),
                "connected_entities": list(row.get("connected_entities") or []),
            }
        )
    return contexts


def _source_article_ids(retrieved: list) -> list:
    return sorted(
        {
            str(row.get("article_id") or "").strip()
            for row in retrieved or []
            if str(row.get("article_id") or "").strip()
        }
    )


def _generation_metadata(settings, top_k: int) -> dict:
    from src.rag.prompts import PROMPT_VERSION

    provider = str(settings.llm.provider or "").lower()
    model = (
        settings.llm.ollama_model
        if provider in {"ollama", "local"}
        else settings.llm.openai_model
    )
    return {
        "provider": settings.llm.provider,
        "model": model,
        "ollama_base_url": settings.llm.ollama_base_url,
        "ollama_timeout": settings.llm.ollama_timeout,
        "ollama_num_predict": settings.llm.ollama_num_predict,
        "ollama_think": settings.llm.ollama_think,
        "prompt_version": PROMPT_VERSION,
        "top_k": top_k,
        "expand_graph": True,
        "graph_expansion_depth": 2,
        "python_version": sys.version,
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "library_versions": {
            name: _library_version(name)
            for name in (
                "ollama",
                "openai",
                "sentence-transformers",
                "torch",
                "transformers",
                "bert-score",
                "rouge-score",
                "neo4j",
                "spacy",
                "en-core-sci-sm",
            )
        },
        "metric_settings": {
            "rouge_l": (
                "rouge_score.RougeScorer(['rougeL'], use_stemmer=False).fmeasure"
            ),
            "bert_score_model": "bert-base-uncased",
            "bert_score_lang": "en",
        },
    }


def _load_generation_checkpoint(
    checkpoint_path: Path | None, questions_hash: str
) -> dict:
    if checkpoint_path is None or not checkpoint_path.exists():
        return {}
    try:
        data = json.loads(checkpoint_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read checkpoint %s: %s", checkpoint_path, exc)
        return {}
    if data.get("questions_hash") != questions_hash:
        raise RuntimeError(
            "Checkpoint does not match the selected questions. "
            "Use a different --checkpoint path or delete the stale checkpoint."
        )
    records = data.get("records")
    return records if isinstance(records, dict) else {}


def _save_generation_checkpoint(
    checkpoint_path: Path | None, questions_hash: str, records: dict
) -> None:
    if checkpoint_path is None:
        return
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1,
        "questions_hash": questions_hash,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "records": records,
    }
    temp_path = checkpoint_path.with_suffix(checkpoint_path.suffix + ".tmp")
    with open(temp_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
    os.replace(temp_path, checkpoint_path)


def compute_generation_metrics(
    questions: list,
    top_k: int = 5,
    chunk_prefix: str = "",
    checkpoint_path: Path | None = None,
    resume: bool = False,
    checkpoint_every: int = 5,
) -> dict:
    """Generate evidence-grounded answers and compare them with PubMedQA references.

    Each question is answered independently. A failing question is recorded in
    the checkpoint and in ``per_question`` but does not abort the rest of the
    run. Results are only returned after BERTScore succeeds, so null metrics
    are never silently produced.
    """
    if not questions:
        raise RuntimeError("No verified PubMedQA questions are available.")

    from config.settings import settings

    if settings.llm.provider == "openai" and not settings.llm.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured.")

    metadata = _generation_metadata(settings, top_k)
    started_at = datetime.now(timezone.utc).isoformat()

    from src.graph.neo4j_manager import Neo4jManager
    from src.rag.retriever import Retriever
    from src.rag.generator import LLMGenerator
    from src.rag.rag_pipeline import RAGPipeline
    from src.optimization.graph_reranker import GraphReranker
    from src.embeddings.embedding_manager import EmbeddingManager

    questions_hash = _questions_hash(questions)
    records = (
        _load_generation_checkpoint(checkpoint_path, questions_hash)
        if resume
        else {}
    )
    if resume and records:
        logger.info(
            "Resuming generation evaluation from %s (%d recorded questions)",
            checkpoint_path,
            len(records),
        )

    pending = [
        (index, record)
        for index, record in enumerate(questions)
        if str(record.get("long_answer") or "").strip()
    ]
    if not pending:
        raise RuntimeError(
            "Matched PubMedQA records contain no non-empty long-answer references."
        )

    manager = Neo4jManager.from_settings()
    graph_available = manager.is_available()
    if not graph_available:
        manager.close()
        manager = None

    try:
        embedding_manager = EmbeddingManager.from_defaults()
        generator = LLMGenerator(
            provider=settings.llm.provider,
            openai_api_key=settings.llm.openai_api_key,
            openai_model=settings.llm.openai_model,
            ollama_base_url=settings.llm.ollama_base_url,
            ollama_model=settings.llm.ollama_model,
            ollama_timeout=settings.llm.ollama_timeout,
            ollama_num_predict=settings.llm.ollama_num_predict,
            ollama_think=settings.llm.ollama_think,
        )
        if graph_available:
            retriever = Retriever(
                embedding_model=embedding_manager,
                neo4j_manager=manager,
                top_k=top_k,
                graph_expansion_enabled=True,
                graph_expansion_depth=2,
            )
            pipeline = RAGPipeline(
                retriever,
                generator,
                graph_reranker=GraphReranker(manager),
            )
            local_chunks = []
            local_chunk_vectors = []
        else:
            pipeline = None
            local_chunks = load_jsonl_chunks("semantic", prefix=chunk_prefix)
            if not local_chunks:
                raise RuntimeError(
                    "Neither a reachable Neo4j graph nor semantic chunk outputs "
                    "are available for generation evaluation."
                )
            local_chunk_vectors = embedding_manager.encode(
                [str(chunk.get("text") or "") for chunk in local_chunks],
                normalize_embeddings=True,
            )

        total = len(pending)
        for position, (index, question_record) in enumerate(pending, start=1):
            existing = records.get(str(index))
            if (
                existing
                and existing.get("status") == "ok"
                and str(existing.get("answer") or existing.get("generated_answer") or "").strip()
                and str(existing.get("reference") or existing.get("reference_answer") or "").strip()
            ):
                logger.info(
                    "Skipping completed generation question %d/%d (index=%d)",
                    position,
                    total,
                    index,
                )
                continue

            reference = str(question_record.get("long_answer") or "").strip()
            question = str(question_record.get("question") or "")
            question_id = (
                question_record.get("pmid")
                or question_record.get("pubid")
                or question_record.get("article_id")
                or question_record.get("id")
                or question_record.get("question_id")
            )
            logger.info(
                "Generation question %d/%d (index=%d, id=%s)",
                position,
                total,
                index,
                question_id,
            )
            provider = str(settings.llm.provider or "").lower()
            record_generation_parameters = {
                "provider": settings.llm.provider,
                "model": metadata["model"],
                "temperature": 0.2,
                "num_predict": (
                    metadata["ollama_num_predict"]
                    if provider in {"ollama", "local"}
                    else None
                ),
                "think": (
                    metadata["ollama_think"]
                    if provider in {"ollama", "local"}
                    else None
                ),
                "timeout": (
                    metadata["ollama_timeout"]
                    if provider in {"ollama", "local"}
                    else None
                ),
                "prompt_version": metadata["prompt_version"],
                "top_k": top_k,
                "expand_graph": True,
                "graph_expansion_depth": 2,
            }
            try:
                if pipeline is not None:
                    generation_result = pipeline.answer(
                        question, top_k=top_k, expand_graph=True
                    )
                else:
                    retrieved = local_retrieve(
                        question,
                        local_chunks,
                        top_k=top_k,
                        embedding_manager=embedding_manager,
                        chunk_vectors=local_chunk_vectors,
                    )
                    generation_result = generator.generate(question, retrieved)
                    generation_result["retrieved"] = retrieved
                retrieved_rows = generation_result.get("retrieved") or []
                answer = generation_result.get("answer") or ""
                if not str(answer).strip():
                    raise ValueError("LLM returned an empty generated answer")
                contexts = _normalise_retrieved(retrieved_rows)
                source_article_ids = _source_article_ids(retrieved_rows)
                source_chunk_ids = [
                    context["chunk_id"]
                    for context in contexts
                    if context.get("chunk_id")
                ]
                records[str(index)] = {
                    "index": index,
                    "question_id": question_id,
                    "question": question,
                    "reference": reference,
                    "reference_answer": reference,
                    "answer": answer,
                    "generated_answer": answer,
                    "rouge_l": compute_rouge_l(reference, answer),
                    "retrieved_contexts": contexts,
                    "retrieved_chunk_ids": source_chunk_ids,
                    "source_article_ids": source_article_ids,
                    "source_chunk_ids": source_chunk_ids,
                    "generator_sources": generation_result.get("sources") or [],
                    "generation_model": metadata["model"],
                    "generation_parameters": record_generation_parameters,
                    "generation_status": "ok",
                    "error_message": None,
                    "status": "ok",
                    "error": None,
                }
            except Exception as exc:
                logger.exception(
                    "Generation failed for question index %d (id=%s)",
                    index,
                    question_id,
                )
                error_message = f"{type(exc).__name__}: {exc}"
                records[str(index)] = {
                    "index": index,
                    "question_id": question_id,
                    "question": question,
                    "reference": reference,
                    "reference_answer": reference,
                    "answer": None,
                    "generated_answer": None,
                    "rouge_l": None,
                    "bert_score": None,
                    "retrieved_contexts": [],
                    "retrieved_chunk_ids": [],
                    "source_article_ids": [],
                    "source_chunk_ids": [],
                    "generator_sources": [],
                    "generation_model": metadata["model"],
                    "generation_parameters": record_generation_parameters,
                    "generation_status": "failed",
                    "error_message": error_message,
                    "status": "failed",
                    "error": error_message,
                }

            if checkpoint_every > 0 and (
                position % checkpoint_every == 0 or position == total
            ):
                _save_generation_checkpoint(
                    checkpoint_path, questions_hash, records
                )
                logger.info(
                    "Checkpoint saved after generation question %d/%d",
                    position,
                    total,
                )

        ordered_records = [
            records[str(index)]
            for index, _ in pending
            if str(index) in records
        ]
        successful = [
            record
            for record in ordered_records
            if record.get("status") == "ok"
            and str(record.get("answer") or record.get("generated_answer") or "").strip()
            and str(record.get("reference") or record.get("reference_answer") or "").strip()
        ]
        failed = [
            record for record in ordered_records if record not in successful
        ]
        if not successful:
            raise RuntimeError(
                "All generation questions failed. "
                "The checkpoint has been retained for inspection and resume."
            )

        references = [record["reference"] for record in successful]
        hypotheses = [record["answer"] for record in successful]
        rouge_scores = [
            compute_rouge_l(record["reference"], record["answer"])
            for record in successful
        ]
        for record, rouge_score in zip(successful, rouge_scores):
            record["rouge_l"] = rouge_score

        try:
            from bert_score import score

            precision, recall, f1 = score(
                references, hypotheses, model_type="bert-base-uncased", lang="en"
            )
            precision_values = [float(value) for value in precision.tolist()]
            recall_values = [float(value) for value in recall.tolist()]
            f1_values = [float(value) for value in f1.tolist()]
        except Exception as exc:
            raise RuntimeError(
                "BERTScore computation failed; no null metrics were written. "
                f"The checkpoint is retained at {checkpoint_path}."
            ) from exc

        for record, p_value, r_value, f_value in zip(
            successful, precision_values, recall_values, f1_values
        ):
            record["bert_score"] = {
                "precision": p_value,
                "recall": r_value,
                "f1": f_value,
            }
            record["evaluation_metrics"] = {
                "rouge_l": record["rouge_l"],
                "bert_score": record["bert_score"],
            }

        for record in failed:
            record["evaluation_metrics"] = None

        notes = None if graph_available else (
            "Neo4j unavailable; answers use local semantic-vector retrieval "
            "without graph expansion."
        )
        if failed:
            failed_note = f"{len(failed)} generation question(s) failed."
            notes = f"{notes} {failed_note}" if notes else failed_note

        return {
            "rouge_l_mean": float(sum(rouge_scores) / len(rouge_scores)),
            "bert_score": {
                "precision": float(sum(precision_values) / len(precision_values)),
                "recall": float(sum(recall_values) / len(recall_values)),
                "f1": float(sum(f1_values) / len(f1_values)),
            },
            "questions_evaluated": len(successful),
            "failed_questions": len(failed),
            "failed_question_indices": [record["index"] for record in failed],
            "per_question": ordered_records,
            "retrieval_mode": (
                "graph_expanded" if graph_available else "local_vector_fallback"
            ),
            "run_metadata": {
                **metadata,
                "questions_sha256": questions_hash,
                "started_at": started_at,
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "total_questions_loaded": len(questions),
                "questions_with_references": len(pending),
            },
            "notes": notes,
        }
    finally:
        if manager is not None:
            manager.close()


def run_evaluation(
    matched_path: Path | None = None,
    chunk_prefix: str = "",
    checkpoint_path: Path | None = None,
    resume: bool = False,
    checkpoint_every: int = 5,
) -> dict:
    questions = load_matched_questions(matched_path)
    if not questions:
        raise RuntimeError(
            "No questions were loaded. Provide a non-empty verified PubMedQA "
            "JSON file with --questions."
        )
    results = {
        "questions_evaluated": len(questions),
        "questions_sha256": _questions_hash(questions),
        "questions_path": str(matched_path or MATCHED_PATH),
        "chunk_prefix": chunk_prefix,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "retrieval": {},
        "generation": {},
        "baselines": {},
    }
    for strategy in ["semantic", "sentence", "fixed"]:
        results["retrieval"][strategy] = compute_strategy_metrics(
            strategy, questions, chunk_prefix=chunk_prefix
        )

    graph_metrics = compute_graph_expanded_metrics(
        questions, chunk_prefix=chunk_prefix
    )
    if not graph_metrics:
        raise RuntimeError(
            "Graph-expanded retrieval metrics are unavailable. Start Neo4j with "
            "the populated vector index, or do not write a partial evaluation."
        )
    results["retrieval"]["semantic_with_graph_expansion"] = graph_metrics
    results["generation"] = compute_generation_metrics(
        questions,
        chunk_prefix=chunk_prefix,
        checkpoint_path=checkpoint_path,
        resume=resume,
        checkpoint_every=checkpoint_every,
    )
    results["baselines"] = {
        "semantic_without_expansion": results["retrieval"].get("semantic") or {},
        "semantic_with_graph_expansion": results["retrieval"].get("semantic_with_graph_expansion") or {},
        "fixed_without_expansion": results["retrieval"].get("fixed") or {},
        "sentence_without_expansion": results["retrieval"].get("sentence") or {},
    }
    results["completed_at"] = datetime.now(timezone.utc).isoformat()
    return results
