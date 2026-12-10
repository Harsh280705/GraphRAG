"""Run the three chunking strategies and persist chunk outputs."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import json
from pathlib import Path

from config.settings import ChunkingConfig
from src.embeddings.embedding_manager import EmbeddingManager
from src.ingestion.chunker import (
    FixedTokenChunker,
    SentenceBoundaryChunker,
    SemanticChunker,
)
from src.visualization.chunk_visualizer import ChunkVisualizer
from config.logging_config import logger

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
CHUNKS_DIR = DATA_DIR / "chunks"


def load_articles(path: Path) -> list:
    import json as _json

    articles = []
    with open(path, "r", encoding="utf-8") as handle:
        data = _json.load(handle)
        if isinstance(data, dict):
            data = data.get("articles") or data.get("data") or []
        articles = data
    return articles


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate fixed, sentence and semantic chunks.")
    parser.add_argument(
        "--input",
        default="data/raw/pubmed_5000.json",
        help="Article JSON file relative to the project root.",
    )
    parser.add_argument(
        "--output-prefix",
        default="",
        help="Optional filename prefix so existing chunk outputs are preserved.",
    )
    args = parser.parse_args()
    output_prefix = args.output_prefix.strip()
    if output_prefix and not re.fullmatch(r"[A-Za-z0-9_-]+", output_prefix):
        raise ValueError("--output-prefix may contain only letters, digits, '_' and '-'")

    config = ChunkingConfig()
    input_path = Path(args.input)
    if not input_path.is_absolute():
        input_path = PROJECT_ROOT / input_path
    input_path = input_path.resolve()
    if PROJECT_ROOT.resolve() not in input_path.parents:
        raise ValueError("--input must resolve to a file inside the project root")
    articles = load_articles(input_path)
    logger.info("Loaded %d articles for chunking", len(articles))

    fixed_chunks = []
    sentence_chunks = []
    semantic_chunks = []

    for article in articles:
        fixed_chunks.extend(FixedTokenChunker(chunk_size=config.fixed_token_chunk_size).chunk(article))
        sentence_chunks.extend(SentenceBoundaryChunker(token_limit=config.sentence_chunk_token_limit).chunk(article))

    embedding_manager = EmbeddingManager.from_defaults()
    semantic_chunker = SemanticChunker(
        embedding_model=embedding_manager,
        token_limit=config.token_limit,
        similarity_threshold=0.85,
        id_prefix=(output_prefix + "_semantic") if output_prefix else "semantic",
    )
    for article in articles:
        semantic_chunks.extend(semantic_chunker.chunk(article))

    CHUNKS_DIR.mkdir(parents=True, exist_ok=True)
    def output_path(strategy: str) -> Path:
        filename = strategy + "_chunks.jsonl"
        if output_prefix:
            filename = output_prefix + "_" + filename
        return CHUNKS_DIR / filename

    with open(output_path("fixed"), "w", encoding="utf-8") as handle:
        for chunk in fixed_chunks:
            handle.write(json.dumps(chunk) + "\n")
    with open(output_path("sentence"), "w", encoding="utf-8") as handle:
        for chunk in sentence_chunks:
            handle.write(json.dumps(chunk) + "\n")
    with open(output_path("semantic"), "w", encoding="utf-8") as handle:
        for chunk in semantic_chunks:
            handle.write(json.dumps(chunk) + "\n")

    visualization_sample = semantic_chunks[:1000]
    if len(visualization_sample) >= 3:
        sample_embeddings = embedding_manager.encode(
            [chunk["text"] for chunk in visualization_sample],
            normalize_embeddings=True,
        )
        cluster_labels = [
            int(chunk.get("local_cluster_id") if chunk.get("local_cluster_id") is not None else -1)
            for chunk in visualization_sample
        ]
        visualizer = ChunkVisualizer()
        visualizer.plot_t_sne(
            sample_embeddings,
            cluster_labels,
            PROJECT_ROOT
            / "reports"
            / "comparisons"
            / (
                "semantic_chunks_tsne"
                + ("_" + output_prefix if output_prefix else "")
                + ".png"
            ),
        )

    logger.info(
        "Saved chunks: fixed=%d sentence=%d semantic=%d",
        len(fixed_chunks),
        len(sentence_chunks),
        len(semantic_chunks),
    )


if __name__ == "__main__":
    main()
