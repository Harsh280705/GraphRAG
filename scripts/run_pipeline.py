"""Run the GraphRAG pipeline and generate the 10-question comparison table."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import json
import csv
from pathlib import Path

from config.settings import settings
from src.rag.rag_pipeline import RAGPipeline
from config.logging_config import logger

PROJECT_ROOT = Path(__file__).resolve().parent.parent
COMPARISON_PATH = PROJECT_ROOT / "reports" / "comparisons" / "graph_expansion_comparison.json"
COMPARISON_CSV_PATH = PROJECT_ROOT / "reports" / "comparisons" / "graph_expansion_comparison.csv"


def load_matched_questions(path: Path) -> list:
    import json as _json

    if not path.exists():
        return []
    with open(path, "r", encoding="utf-8") as handle:
        data = _json.load(handle)
    if isinstance(data, dict):
        data = data.get("questions") or data.get("data") or []
    return data


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate the graph/no-graph PubMedQA comparison."
    )
    parser.add_argument(
        "--questions",
        default=str(
            PROJECT_ROOT
            / "data"
            / "processed"
            / "pubmedqa_matched_by_pubid_200.json"
        ),
        help="Verified PubMedQA/PMID question JSON file.",
    )
    args = parser.parse_args()
    questions_path = Path(args.questions)
    if not questions_path.is_absolute():
        questions_path = PROJECT_ROOT / questions_path
    questions_path = questions_path.resolve()
    if PROJECT_ROOT.resolve() not in questions_path.parents:
        raise ValueError("Question input must be inside the project root")
    questions = load_matched_questions(questions_path)
    if not questions:
        raise RuntimeError(
            "No verified PubMedQA/PMID matches are available. Run "
            "scripts/download_data.py after supplying a corpus with real PubMed identifiers."
        )
    logger.info("Loaded %d matched questions for comparison", len(questions))
    sample_size = settings.dataset.manual_comparison_size
    selected = questions[:sample_size]

    from src.embeddings.embedding_manager import EmbeddingManager
    from src.graph.neo4j_manager import Neo4jManager
    from src.rag.generator import LLMGenerator
    from src.rag.retriever import Retriever
    from src.optimization.graph_reranker import GraphReranker

    embedding_manager = EmbeddingManager.from_defaults()
    neo4j_manager = Neo4jManager.from_settings()
    retriever = Retriever(
        embedding_model=embedding_manager,
        neo4j_manager=neo4j_manager,
        top_k=settings.retrieval.top_k,
        graph_expansion_enabled=settings.retrieval.graph_expansion_enabled,
        graph_expansion_depth=settings.retrieval.graph_expansion_depth,
        similarity_threshold=settings.retrieval.semantic_similarity_threshold,
    )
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
    pipeline = RAGPipeline(
        retriever=retriever,
        generator=generator,
        graph_reranker=GraphReranker(neo4j_manager),
    )
    results = pipeline.compare_questions(
        [str(q.get("question") or "") for q in selected], top_k=settings.retrieval.top_k
    )
    COMPARISON_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(COMPARISON_PATH, "w", encoding="utf-8") as handle:
        json.dump(results, handle, indent=2)
    with open(COMPARISON_CSV_PATH, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "question",
                "answer_without_graph",
                "sources_without_graph",
                "answer_with_graph",
                "sources_with_graph",
                "observations",
            ],
        )
        writer.writeheader()
        for result in results:
            without_ids = {
                str(chunk.get("chunk_id") or "")
                for chunk in result["retrieved_without_graph"]
            }
            with_ids = {
                str(chunk.get("chunk_id") or "")
                for chunk in result["retrieved_with_graph"]
            }
            writer.writerow(
                {
                    "question": result["question"],
                    "answer_without_graph": result["answer_without_graph"],
                    "sources_without_graph": "; ".join(
                        str(chunk.get("article_id") or "")
                        for chunk in result["retrieved_without_graph"]
                    ),
                    "answer_with_graph": result["answer_with_graph"],
                    "sources_with_graph": "; ".join(
                        str(chunk.get("article_id") or "")
                        for chunk in result["retrieved_with_graph"]
                    ),
                    "observations": (
                        "Graph expansion added "
                        + str(len(with_ids - without_ids))
                        + " distinct chunk(s) to the top-k result."
                    ),
                }
            )
    logger.info("Comparison saved to %s", COMPARISON_PATH)


if __name__ == "__main__":
    main()
