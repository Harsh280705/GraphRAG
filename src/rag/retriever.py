"""Vector retrieval with optional knowledge-graph expansion."""

from __future__ import annotations

import math
from typing import Any

from config.logging_config import logger


class Retriever:
    """Hybrid retriever: dense vector search plus graph traversal."""

    VECTOR_WEIGHT = 0.7
    GRAPH_WEIGHT = 0.3
    MAX_ENTITY_CHUNK_FREQUENCY = 5

    def __init__(
        self,
        embedding_model,
        neo4j_manager=None,
        top_k: int = 5,
        graph_expansion_enabled: bool = True,
        graph_expansion_depth: int = 2,
        similarity_threshold: float = 0.85,
    ) -> None:
        self.embedding_model = embedding_model
        self.neo4j_manager = neo4j_manager
        self.top_k = int(top_k)
        self.graph_expansion_enabled = bool(graph_expansion_enabled)
        self.graph_expansion_depth = int(graph_expansion_depth)
        self.similarity_threshold = float(similarity_threshold)

    def embed_query(self, query: str) -> list:
        return self.embedding_model.encode_query(query)

    def vector_search(
        self, query: str, top_k: int = 5, query_vector: list | None = None
    ) -> list:
        if self.neo4j_manager is None:
            return []
        vector = query_vector if query_vector is not None else self.embed_query(query)
        with self.neo4j_manager.session() as session:
            return self.neo4j_manager.query_similar_chunks(session, vector, top_k)

    def _run_expand_query(self, session, chunk_ids: list, hop: int, query_vector: list) -> list:
        query = """
            MATCH (c:Chunk)-[:MENTIONS]->(e:Entity)<-[:MENTIONS]-(c2:Chunk)
            WHERE c.chunk_id IN $chunkIds
              AND COUNT { (e)<-[:MENTIONS]-(:Chunk) } <= $maxEntityChunkFrequency
            RETURN c2.chunk_id AS chunk_id, c2.article_id AS article_id,
                   c2.text AS text, c2.embedding AS embedding,
                   collect(DISTINCT e.name) AS connected_entities
        """
        result = session.run(
            query,
            {
                "chunkIds": chunk_ids,
                "maxEntityChunkFrequency": self.MAX_ENTITY_CHUNK_FREQUENCY,
            },
        )
        rows = []
        for record in result:
            vector = record["embedding"] or []
            similarity = self._cosine_similarity(query_vector, vector)
            rows.append(
                {
                    "chunk_id": str(record["chunk_id"]),
                    "article_id": str(record["article_id"] or ""),
                    "text": str(record["text"] or ""),
                    "graph_distance": hop,
                    "vector_similarity": similarity,
                    "connected_entities": list(record["connected_entities"] or []),
                }
            )
        return rows

    def expand_via_entities(
        self, chunk_ids: list, depth: int = 2, query_vector: list | None = None
    ) -> list:
        if not chunk_ids or self.neo4j_manager is None:
            return []
        if query_vector is None:
            query_vector = []
        results = []
        current_ids = [str(cid) for cid in chunk_ids if cid]
        visited = set(current_ids)
        with self.neo4j_manager.session() as session:
            for hop in range(1, max(1, int(depth)) + 1):
                if not current_ids:
                    break
                found = self._run_expand_query(
                    session, current_ids, hop, query_vector
                )
                new_results = []
                for row in found:
                    key = row.get("chunk_id")
                    if not key or key in visited:
                        continue
                    visited.add(key)
                    row["graph_distance"] = hop
                    new_results.append(row)
                if not new_results:
                    break
                results.extend(new_results)
                current_ids = [row["chunk_id"] for row in new_results]
        return results

    def retrieve(self, query: str, top_k: int = 5, expand_graph: bool = True) -> list:
        """Retrieve ranked chunks for a query."""
        k = int(top_k) if top_k else self.top_k
        query_vector = self.embed_query(query)
        initial = self.vector_search(query, k, query_vector=query_vector)
        merged: dict = {}
        order: list = []
        for row in initial:
            key = str(row.get("chunk_id"))
            if key in merged:
                continue
            merged[key] = {
                "chunk_id": key,
                "article_id": str(row.get("article_id") or ""),
                "text": str(row.get("text") or ""),
                "vector_similarity": float(row.get("similarity") or 0.0),
                "graph_distance": None,
                "combined_score": 0.0,
                "connected_entities": row.get("connected_entities") or [],
            }
            order.append(key)
        graph_rows: list = []
        if expand_graph and self.graph_expansion_enabled and self.neo4j_manager is not None:
            graph_rows = self.expand_via_entities(
                list(merged.keys()),
                self.graph_expansion_depth,
                query_vector=query_vector,
            )
        for row in graph_rows:
            key = str(row.get("chunk_id"))
            if key in merged:
                merged[key]["graph_distance"] = row.get("graph_distance")
            else:
                merged[key] = {
                    "chunk_id": key,
                    "article_id": str(row.get("article_id") or ""),
                    "text": str(row.get("text") or ""),
                    "vector_similarity": float(row.get("vector_similarity") or 0.0),
                    "graph_distance": row.get("graph_distance"),
                    "combined_score": 0.0,
                    "connected_entities": row.get("connected_entities") or [],
                }
                order.append(key)
        scored = []
        for key in order:
            row = merged[key]
            vector_similarity = float(row.get("vector_similarity") or 0.0)
            distance = row.get("graph_distance")
            graph_component = self._graph_component(distance)
            combined = self.VECTOR_WEIGHT * vector_similarity + self.GRAPH_WEIGHT * graph_component
            scored.append(
                {
                    "chunk_id": key,
                    "article_id": row.get("article_id") or "",
                    "text": row.get("text") or "",
                    "vector_similarity": vector_similarity,
                    "graph_distance": distance,
                    "combined_score": combined,
                    "connected_entities": row.get("connected_entities") or [],
                }
            )
        scored.sort(key=lambda item: item["combined_score"], reverse=True)
        return scored[:k]

    @staticmethod
    def _cosine_similarity(left: list, right: list) -> float:
        if not left or not right or len(left) != len(right):
            return 0.0
        dot = sum(float(a) * float(b) for a, b in zip(left, right))
        norm_left = math.sqrt(sum(float(value) ** 2 for value in left))
        norm_right = math.sqrt(sum(float(value) ** 2 for value in right))
        if not norm_left or not norm_right:
            return 0.0
        return dot / (norm_left * norm_right)

    def _graph_component(self, distance) -> float:
        if distance is None:
            return 0.0
        depth = max(1, self.graph_expansion_depth)
        return math.exp(-float(distance) / float(depth))
