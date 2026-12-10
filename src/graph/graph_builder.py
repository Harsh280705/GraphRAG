"""Knowledge graph construction from chunks, entities and similarity pairs."""

from __future__ import annotations

from typing import Any


def build_article_nodes(articles: list) -> list[dict]:
    nodes = []
    for article in articles or []:
        nodes.append(
            {
                "article_id": str(article.get("article_id") or ""),
                "title": str(article.get("title") or ""),
                "pub_date": str(article.get("pub_date") or ""),
            }
        )
    return nodes


def build_chunk_nodes(chunks: list) -> list[dict]:
    nodes = []
    for chunk in chunks or []:
        embedding = chunk.get("embedding")
        if embedding is None:
            embedding = chunk.get("vector") or chunk.get("embedding_list") or []
        nodes.append(
            {
                "chunk_id": str(chunk.get("chunk_id") or ""),
                "text": str(chunk.get("text") or ""),
                "embedding": [float(x) for x in (embedding or [])],
            }
        )
    return nodes


def build_entity_mentions(mentions: list) -> list[dict]:
    rows = []
    for mention in mentions or []:
        rows.append(
            {
                "chunk_id": str(mention.get("chunk_id") or ""),
                "entity_name": str(mention.get("entity_name") or ""),
                "entity_type": str(mention.get("entity_type") or ""),
            }
        )
    return rows


def build_semantic_similarity_pairs(pairs: list) -> list[dict]:
    rows = []
    for pair in pairs or []:
        rows.append(
            {
                "source_chunk_id": str(pair.get("source_chunk_id") or pair.get("chunk_id") or ""),
                "target_chunk_id": str(pair.get("target_chunk_id") or pair.get("chunk_id") or ""),
                "similarity": float(pair.get("similarity") or 0.0),
            }
        )
    return rows
