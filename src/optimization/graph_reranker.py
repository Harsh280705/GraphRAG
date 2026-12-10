"""Graph-based reranking using a temporary Neo4j GDS projection."""

from __future__ import annotations

from uuid import uuid4


class GraphReranker:
    """Combine retrieval relevance with centrality in the retrieved subgraph."""

    MAX_ENTITY_CHUNK_FREQUENCY = 5

    def __init__(self, neo4j_manager, alpha: float = 0.7) -> None:
        if not 0.0 <= alpha <= 1.0:
            raise ValueError("alpha must be between 0 and 1")
        self.neo4j_manager = neo4j_manager
        self.alpha = float(alpha)

    def compute_centrality(self, session, node_ids: list) -> dict:
        chunk_ids = list(dict.fromkeys(str(node_id) for node_id in node_ids if node_id))
        if not chunk_ids:
            return {}

        graph_name = "retrieved_subgraph_" + uuid4().hex
        projection_created = False
        centrality = {}
        try:
            projection = session.run(
                """
                MATCH (c:Chunk)-[:MENTIONS]->(e:Entity)
                WHERE c.chunk_id IN $chunkIds
                  AND COUNT { (e)<-[:MENTIONS]-(:Chunk) } <= $maxEntityChunkFrequency
                WITH gds.graph.project(
                    $graphName, c, e, {}, {undirectedRelationshipTypes: ['*']}
                ) AS graph
                RETURN graph.graphName AS graphName
                """,
                {
                    "graphName": graph_name,
                    "chunkIds": chunk_ids,
                    "maxEntityChunkFrequency": self.MAX_ENTITY_CHUNK_FREQUENCY,
                },
            )
            projection_rows = list(projection)
            projection_created = any(
                row["graphName"] == graph_name for row in projection_rows
            )
            if not projection_created:
                return {}
            scores = session.run(
                """
                CALL gds.pageRank.stream($graphName)
                YIELD nodeId, score
                WITH gds.util.asNode(nodeId) AS node, score
                WHERE node:Chunk
                RETURN node.chunk_id AS chunk_id, score AS pagerank
                """,
                {"graphName": graph_name},
            )
            centrality = {
                str(record["chunk_id"]): float(record["pagerank"])
                for record in scores
                if record["chunk_id"]
            }
        finally:
            if projection_created:
                session.run(
                    "CALL gds.graph.drop($graphName, false) YIELD graphName",
                    {"graphName": graph_name},
                )
        return centrality

    def rerank(self, question: str, retrieved_chunks: list, top_k: int = 5) -> list:
        """Rerank candidates by relevance and normalized subgraph centrality."""
        chunks = list(retrieved_chunks or [])
        if not chunks:
            return []
        centrality = {}
        chunk_ids = [str(chunk.get("chunk_id") or "") for chunk in chunks]
        if self.neo4j_manager is not None:
            with self.neo4j_manager.session() as session:
                centrality = self.compute_centrality(session, chunk_ids)

        max_centrality = max(centrality.values(), default=0.0)
        reranked = []
        for chunk in chunks:
            centrality_value = centrality.get(str(chunk.get("chunk_id") or ""), 0.0)
            normalized_centrality = (
                centrality_value / max_centrality if max_centrality else 0.0
            )
            retrieval_score = float(
                chunk.get("combined_score") or chunk.get("vector_similarity") or 0.0
            )
            final_score = (
                self.alpha * retrieval_score
                + (1.0 - self.alpha) * normalized_centrality
            )
            reranked.append(
                dict(
                    chunk,
                    graph_centrality=centrality_value,
                    final_score=final_score,
                )
            )
        reranked.sort(key=lambda item: item["final_score"], reverse=True)
        return reranked[: max(0, int(top_k))]
