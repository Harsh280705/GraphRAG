"""Build the Neo4j knowledge graph from chunks and entities."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import json
from pathlib import Path

from config.settings import settings
from src.embeddings.embedding_manager import EmbeddingManager
from src.graph.entity_extractor import EntityExtractor
from src.graph.neo4j_manager import Neo4jManager
from config.logging_config import logger

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_chunks(path: Path) -> list:
    import json as _json

    chunks = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            chunk = _json.loads(line)
            chunks.append(chunk)
    return chunks


def load_articles(path: Path) -> list:
    with open(path, "r", encoding="utf-8") as handle:
        articles = json.load(handle)
    if isinstance(articles, dict):
        articles = articles.get("articles") or articles.get("data") or []
    return articles


def _write_batches(session, writer, rows: list, batch_size: int = 500) -> int:
    written = 0
    for start in range(0, len(rows), batch_size):
        written += writer(session, rows[start : start + batch_size])
    return written


def cosine_similarity(a: list, b: list) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(float(x) * float(y) for x, y in zip(a, b))
    norm_a = sum(float(x) ** 2 for x in a) ** 0.5
    norm_b = sum(float(y) ** 2 for y in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the Neo4j knowledge graph.")
    parser.add_argument(
        "--articles",
        default="data/raw/pubmed_5000.json",
        help="Article JSON file relative to the project root.",
    )
    parser.add_argument(
        "--chunks",
        default="data/chunks/semantic_chunks.jsonl",
        help="Semantic chunk JSONL file relative to the project root.",
    )
    args = parser.parse_args()

    def project_path(value: str) -> Path:
        path = Path(value)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        path = path.resolve()
        if PROJECT_ROOT.resolve() not in path.parents:
            raise ValueError("Graph input paths must be inside the project root")
        if not path.is_file():
            raise FileNotFoundError("Graph input does not exist: " + str(path))
        return path

    logger.info("Connecting to Neo4j")
    manager = Neo4jManager.from_settings()
    if not manager.is_available():
        raise RuntimeError("Neo4j is not reachable at " + settings.neo4j.uri)

    with manager.session() as session:
        manager.create_constraints(session)
        manager.create_vector_index(session, dimension=settings.embedding.dimension)

    embedding_manager = EmbeddingManager.from_defaults()
    extractor = EntityExtractor(model_name="en_core_sci_sm")

    source_articles = load_articles(project_path(args.articles))
    articles_by_id = {
        str(article.get("article_id") or article.get("id") or ""): article
        for article in source_articles
    }
    chunks = load_chunks(project_path(args.chunks))
    logger.info("Loaded %d chunks", len(chunks))

    texts = [str(chunk.get("text") or "") for chunk in chunks]
    vectors = embedding_manager.encode(texts, normalize_embeddings=True)
    article_rows = []
    chunk_rows = []
    similarity_pairs = []
    by_article: dict = {}

    for chunk, vector in zip(chunks, vectors):
        article_id = str(chunk.get("article_id") or "")
        text = str(chunk.get("text") or "")
        chunk_id = str(chunk.get("chunk_id") or "")
        chunk_rows.append(
            {
                "chunk_id": chunk_id,
                "article_id": article_id,
                "text": text,
                "embedding": vector,
            }
        )
        by_article.setdefault(article_id, []).append((chunk_id, text, vector))

    article_rows = [
        {
            "article_id": article_id,
            "pmid": str(article.get("pmid") or article_id.removeprefix("PMID:")) or None,
            "title": str(article.get("title") or ""),
            "pub_date": str(article.get("pub_date") or ""),
        }
        for article_id, article in articles_by_id.items()
        if article_id
    ]
    with manager.session() as session:
        created_articles = _write_batches(session, manager.write_articles, article_rows)
        created_chunks = _write_batches(session, manager.write_chunks, chunk_rows)
        mention_rows = extractor.extract_from_chunks(chunks)
        created_mentions = _write_batches(session, manager.write_mentions, mention_rows)
        for article_id, items in by_article.items():
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    similarity = cosine_similarity(items[i][2], items[j][2])
                    if similarity > 0.85:
                        similarity_pairs.append(
                            {
                                "source_chunk_id": items[i][0],
                                "target_chunk_id": items[j][0],
                                "similarity": similarity,
                            }
                        )
        created_similarities = _write_batches(
            session, manager.write_semantic_similarities, similarity_pairs
        )

    statistics = None
    with manager.session() as session:
        statistics = manager.get_statistics(session)

    logger.info(
        "Graph build complete: articles=%d chunks=%d mentions=%d similarities=%d stats=%s",
        created_articles,
        created_chunks,
        created_mentions,
        created_similarities,
        statistics,
    )
    manager.close()


if __name__ == "__main__":
    main()
