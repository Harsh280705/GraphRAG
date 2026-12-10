"""Bounded Neo4j evidence-subgraph retrieval and visualization helpers."""

from __future__ import annotations

from typing import Any


class GraphVisualizer:
    """Build source-backed subgraphs around the current retrieved evidence."""

    def build_subgraph_data(
        self,
        retrieved: list[dict],
        neo4j_manager,
        max_nodes: int = 150,
        max_edges: int = 300,
        similarity_threshold: float = 0.85,
    ) -> dict:
        if not retrieved or neo4j_manager is None:
            return {"nodes": [], "links": [], "node_count": 0, "edge_count": 0}
        chunk_ids = list(
            dict.fromkeys(
                str(chunk.get("chunk_id") or "")
                for chunk in retrieved
                if chunk.get("chunk_id")
            )
        )
        scores = {
            str(chunk.get("chunk_id")): chunk
            for chunk in retrieved
            if chunk.get("chunk_id")
        }
        with neo4j_manager.session() as session:
            return neo4j_manager.get_retrieved_subgraph(
                session,
                chunk_ids,
                chunk_scores=scores,
                max_nodes=max_nodes,
                max_edges=max_edges,
                similarity_threshold=similarity_threshold,
            )

    def build_subgraph_graph(self, chunk_ids: list, neo4j_manager) -> Any:
        """Compatibility helper returning a NetworkX view for existing callers."""
        import networkx as nx

        graph = nx.DiGraph()
        if not chunk_ids or neo4j_manager is None:
            return graph
        with neo4j_manager.session() as session:
            if hasattr(neo4j_manager, "get_retrieved_subgraph"):
                data = neo4j_manager.get_retrieved_subgraph(session, chunk_ids)
            else:
                # Compatibility path for older manager adapters and lightweight callers.
                rows = session.run(
                    """MATCH (c:Chunk)-[:MENTIONS]->(e:Entity)<-[:MENTIONS]-(neighbor:Chunk)
                    WHERE c.chunk_id IN $chunkIds
                    OPTIONAL MATCH (c)-[:PART_OF]->(a:Article)
                    RETURN a.article_id AS article_id, c.chunk_id AS chunk_id,
                           e.name AS entity_name, e.type AS entity_type,
                           neighbor.chunk_id AS neighbor_chunk_id""",
                    {"chunkIds": chunk_ids},
                )
                nodes, links = {}, {}
                for row in rows:
                    article = row.get("article_id")
                    chunk = row.get("chunk_id")
                    neighbor = row.get("neighbor_chunk_id")
                    entity = row.get("entity_name")
                    if article:
                        nodes[f"Article:{article}"] = {"id": f"Article:{article}", "type": "Article"}
                    for cid in (chunk, neighbor):
                        if cid:
                            nodes[f"Chunk:{cid}"] = {"id": f"Chunk:{cid}", "type": "Chunk"}
                    if entity:
                        entity_id = f"Entity:{entity}"
                        nodes[entity_id] = {"id": entity_id, "type": row.get("entity_type") or "Entity"}
                        for cid in (chunk, neighbor):
                            if cid:
                                links[(f"Chunk:{cid}", entity_id)] = (f"Chunk:{cid}", entity_id)
                data = {"nodes": list(nodes.values()), "links": [
                    {"source": source, "target": target, "type": "MENTIONS"}
                    for source, target in links.values()]}
        for node in data.get("nodes") or []:
            graph.add_node(node["id"], **node)
        for link in data.get("links") or []:
            graph.add_edge(link["source"], link["target"], **link)
        return graph

    def visualize(self, graph, output_path: str) -> str:
        """Write a genuine 3D Plotly WebGL fallback HTML file."""
        import json
        from pathlib import Path

        from src.visualization.graph3d import build_plotly_3d_fallback, prepare_graph_payload

        data = {
            "nodes": [{**attributes, "id": node_id} for node_id, attributes in graph.nodes(data=True)],
            "links": [
                {**attributes, "source": source, "target": target}
                for source, target, attributes in graph.edges(data=True)
            ],
        }
        payload = prepare_graph_payload(data)
        figure = build_plotly_3d_fallback(payload)
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        figure.write_html(str(output), include_plotlyjs=True, full_html=True)
        return str(output)
