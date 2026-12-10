"""Compare vector, graph-expanded, and GDS-reranked retrieval on one corpus."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.evaluation.evaluation import get_gold_chunks, load_matched_questions
from src.evaluation.metrics import compute_mrr, compute_recall_at_k


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--questions", required=True)
    parser.add_argument("--chunk-prefix", default="pubmed_verified")
    parser.add_argument("--output", required=True)
    parser.add_argument("--top-k", type=int, default=10)
    args = parser.parse_args()
    questions_path = Path(args.questions)
    if not questions_path.is_absolute():
        questions_path = ROOT / questions_path
    output_path = Path(args.output)
    if not output_path.is_absolute():
        output_path = ROOT / output_path
    if output_path.exists():
        raise SystemExit(f"Refusing to overwrite {output_path}")
    questions = load_matched_questions(questions_path)
    if len(questions) != 200:
        raise SystemExit(f"Expected exactly 200 questions, found {len(questions)}")

    from src.graph.neo4j_manager import Neo4jManager
    from src.rag.retriever import Retriever
    from src.optimization.graph_reranker import GraphReranker
    from src.embeddings.embedding_manager import EmbeddingManager

    manager = Neo4jManager.from_settings()
    if not manager.is_available():
        manager.close()
        raise SystemExit("Neo4j is unavailable; no comparison report was written")
    embeddings = EmbeddingManager.from_defaults()
    retriever = Retriever(
        embedding_model=embeddings,
        neo4j_manager=manager,
        top_k=args.top_k,
        graph_expansion_enabled=True,
        graph_expansion_depth=2,
    )
    reranker = GraphReranker(manager)
    modes = {
        "vector_only": [],
        "graph_expansion": [],
        "graph_expansion_pagerank": [],
    }
    try:
        for index, record in enumerate(questions):
            query = str(record.get("question") or "")
            gold = get_gold_chunks(
                str(record.get("article_id") or ""), "semantic", args.chunk_prefix
            )
            vector = retriever.retrieve(query, top_k=args.top_k, expand_graph=False)
            graph = retriever.retrieve(query, top_k=args.top_k, expand_graph=True)
            pagerank = reranker.rerank(query, graph, top_k=args.top_k)
            for name, found in (
                ("vector_only", vector),
                ("graph_expansion", graph),
                ("graph_expansion_pagerank", pagerank),
            ):
                modes[name].append(
                    {
                        "index": index,
                        "question_id": record.get("pmid") or record.get("pubid"),
                        "recall_at_5": compute_recall_at_k(found, gold, k=5),
                        "recall_at_10": compute_recall_at_k(found, gold, k=10),
                        "mrr": compute_mrr(found, gold),
                        "retrieved_chunk_ids": [row.get("chunk_id") for row in found],
                        "source_article_ids": sorted(
                            {str(row.get("article_id") or "") for row in found}
                        ),
                    }
                )
    finally:
        manager.close()

    summary = {}
    for name, rows in modes.items():
        summary[name] = {
            "questions_evaluated": len(rows),
            "recall_at_5": sum(row["recall_at_5"] for row in rows) / len(rows),
            "recall_at_10": sum(row["recall_at_10"] for row in rows) / len(rows),
            "mrr": sum(row["mrr"] for row in rows) / len(rows),
        }
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "questions_sha256": hashlib.sha256(
            json.dumps(questions, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest(),
        "questions_path": str(questions_path),
        "graph_corpus": "live Neo4j graph and chunk_embedding_index",
        "gold_definition": "retrieved chunk_id matches a chunk of the PMID-matched Article",
        "top_k": args.top_k,
        "graph_expansion_depth": 2,
        "gds_projection_cleanup": "GraphReranker drops each temporary projection in finally",
        "summary": summary,
        "per_question": modes,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"Wrote {output_path}")


if __name__ == "__main__":
    main()
