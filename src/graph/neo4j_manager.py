"""Neo4j driver manager with schema, batch writes and vector queries."""

from __future__ import annotations

from typing import Any

from config.settings import Neo4jConfig
from config.logging_config import logger

VECTOR_INDEX_NAME = "chunk_embedding_index"


class Neo4jManager:
    """Manages the Neo4j connection, schema, batch writes and vector search."""

    def __init__(self, config: Neo4jConfig) -> None:
        from neo4j import GraphDatabase

        self.config = config
        self.driver = GraphDatabase.driver(
            uri=config.uri,
            auth=(config.username, config.password),
        )

    @classmethod
    def from_settings(cls) -> "Neo4jManager":
        from config.settings import settings

        return cls(settings.neo4j)

    def close(self) -> None:
        try:
            self.driver.close()
        except Exception:
            pass

    def session(self):
        return self.driver.session(database=self.config.database)

    def is_available(self) -> bool:
        try:
            with self.session() as session:
                session.run("RETURN 1")
            return True
        except Exception:
            return False

    def create_constraints(self, session) -> None:
        session.run(
            "CREATE CONSTRAINT article_id_constraint IF NOT EXISTS "
            "FOR (n:Article) REQUIRE n.article_id IS UNIQUE"
        )
        session.run(
            "CREATE CONSTRAINT chunk_id_constraint IF NOT EXISTS "
            "FOR (n:Chunk) REQUIRE n.chunk_id IS UNIQUE"
        )
        session.run(
            "CREATE CONSTRAINT entity_identity_constraint IF NOT EXISTS "
            "FOR (n:Entity) REQUIRE (n.normalized_name, n.type) IS UNIQUE"
        )

    def create_vector_index(self, session, dimension: int = 384) -> None:
        session.run(
            "CREATE VECTOR INDEX " + VECTOR_INDEX_NAME + " IF NOT EXISTS"
            + " FOR (n:Chunk) ON (n.embedding) OPTIONS {"
            + "indexConfig: {"
            + "`vector.dimensions`: " + str(int(dimension))
            + ", `vector.similarity_function`: 'cosine'"
            + "}"
            + "}",
            timeout=60,
        )

    def write_articles(self, session, articles: list) -> int:
        if not articles:
            return 0
        query = (
            "UNWIND $rows AS row "
            "MERGE (a:Article {article_id: row.article_id}) "
            "SET a.title = coalesce(row.title, a.title), "
            "a.pub_date = coalesce(row.pub_date, a.pub_date), "
            "a.pmid = coalesce(row.pmid, a.pmid) "
            "RETURN count(a) AS created"
        )
        result = session.run(query, {"rows": articles})
        return int(list(result)[0][0])

    def write_chunks(self, session, chunks: list) -> int:
        if not chunks:
            return 0
        query = (
            "UNWIND $rows AS row "
            "MERGE (a:Article {article_id: row.article_id}) "
            "MERGE (c:Chunk {chunk_id: row.chunk_id}) "
            "ON CREATE SET c.text = row.text, c.embedding = row.embedding, "
            "c.article_id = row.article_id "
            "MERGE (a)-[:HAS_CHUNK]->(c) "
            "RETURN count(c) AS processed"
        )
        result = session.run(query, {"rows": chunks})
        return int(list(result)[0][0])

    def write_mentions(
        self, session, mentions: list
    ) -> int:
        query = (
            "UNWIND $rows AS row "
            "MERGE (c:Chunk {chunk_id: row.chunk_id}) "
            "MERGE (e:Entity {normalized_name: row.normalized_name, type: row.entity_type}) "
            "ON CREATE SET e.name = row.entity_name "
            "MERGE (c)-[r:MENTIONS]->(e) "
            "RETURN count(r) AS processed"
        )
        if not mentions:
            return 0
        result = session.run(query, {"rows": mentions})
        return int(list(result)[0][0])

    def write_semantic_similarities(self, session, pairs: list) -> int:
        if not pairs:
            return 0
        query = (
            "UNWIND $rows AS row "
            "WITH row WHERE row.source_chunk_id <> row.target_chunk_id "
            "MERGE (a:Chunk {chunk_id: row.source_chunk_id}) "
            "MERGE (b:Chunk {chunk_id: row.target_chunk_id}) "
            "MERGE (a)-[r:SEMANTIC_SIMILAR]->(b) "
            "SET r.similarity = row.similarity "
            "RETURN count(r) AS processed"
        )
        result = session.run(query, {"rows": pairs})
        return int(list(result)[0][0])

    def query_similar_chunks(self, session, query_vector: list, top_k: int = 5):
        result = session.run(
            "CALL db.index.vector.queryNodes("
            + "'chunk_embedding_index'"
            + ", $topK, $queryVector "
            + ") YIELD node, score "
            + "OPTIONAL MATCH (node)-[:MENTIONS]->(entity:Entity) "
            + "RETURN node.chunk_id AS chunk_id, node.article_id AS article_id, "
            + "node.text AS text, node.embedding AS embedding, "
            + "collect(DISTINCT entity.name) AS connected_entities, "
            + "score AS similarity "
            + "ORDER BY score DESC",
            {"queryVector": query_vector, "topK": int(top_k)},
        )
        rows = []
        for record in result:
            rows.append(
                {
                    "chunk_id": record["chunk_id"],
                    "article_id": record["article_id"],
                    "text": record["text"],
                    "embedding": record["embedding"],
                    "connected_entities": list(record["connected_entities"] or []),
                    "similarity": float(record["similarity"]),
                }
            )
        return rows

    def get_statistics(self, session) -> dict:
        articles = session.run("MATCH (a:Article) RETURN count(a) AS count")
        article_count = int(list(articles)[0][0])
        chunks = session.run("MATCH (c:Chunk) RETURN count(c) AS count")
        chunk_count = int(list(chunks)[0][0])
        entities = session.run("MATCH (e:Entity) RETURN count(e) AS count")
        entity_count = int(list(entities)[0][0])
        rels = session.run(
            "MATCH ()-[r]->() RETURN count(r) AS count"
        )
        relationship_count = int(list(rels)[0][0])
        vector_index = session.run(
            "SHOW VECTOR INDEXES YIELD name, state "
            "WHERE name = $name RETURN state",
            {"name": VECTOR_INDEX_NAME},
        )
        index_rows = list(vector_index)
        return {
            "article_count": article_count,
            "chunk_count": chunk_count,
            "entity_count": entity_count,
            "relationship_count": relationship_count,
            "vector_index_status": (
                str(index_rows[0][0]) if index_rows else "MISSING"
            ),
        }

    def get_retrieved_subgraph(
        self,
        session,
        chunk_ids: list[str],
        chunk_scores: dict | None = None,
        max_nodes: int = 150,
        max_edges: int = 300,
        max_entity_frequency: int = 25,
        similarity_threshold: float = 0.85,
    ) -> dict:
        """Fetch a bounded, source-backed graph around retrieved chunks only."""
        ids = list(dict.fromkeys(str(value) for value in chunk_ids if value))
        node_cap = max(1, min(int(max_nodes), 150))
        edge_cap = max(1, min(int(max_edges), 300))
        if not ids:
            return {"nodes": [], "links": [], "node_count": 0, "edge_count": 0}

        nodes: dict[str, dict] = {}
        links: dict[tuple[str, str, str], dict] = {}
        scores = chunk_scores or {}

        def add_node(node_id: str, kind: str, label: str, **properties) -> bool:
            if node_id in nodes:
                for key, value in properties.items():
                    if value is not None and nodes[node_id].get(key) in (None, ""):
                        nodes[node_id][key] = value
                return True
            if len(nodes) >= node_cap:
                return False
            nodes[node_id] = {
                "id": node_id,
                "type": kind,
                "label": str(label or kind),
                **{key: value for key, value in properties.items() if value is not None},
            }
            return True

        def add_link(source: str, target: str, kind: str, **properties) -> None:
            if len(links) >= edge_cap:
                return
            key = (source, target, kind)
            if key not in links:
                links[key] = {
                    "source": source,
                    "target": target,
                    "type": kind,
                    **{name: value for name, value in properties.items() if value is not None},
                }

        seed_rows = session.run(
            "MATCH (a:Article)-[:HAS_CHUNK]->(c:Chunk) "
            "WHERE c.chunk_id IN $chunkIds "
            "RETURN a.article_id AS article_id, a.pmid AS pmid, "
            "a.title AS title, a.pub_date AS pub_date, c.chunk_id AS chunk_id, "
            "c.article_id AS chunk_article_id, c.text AS text",
            {"chunkIds": ids},
        )
        seed_by_chunk = {str(row["chunk_id"]): row for row in seed_rows}
        ordered_seeds = [seed_by_chunk[cid] for cid in ids if cid in seed_by_chunk]
        for row in ordered_seeds:
            article_id = str(row.get("article_id") or row.get("chunk_article_id") or "")
            chunk_id = str(row.get("chunk_id") or "")
            article_node = "Article|" + article_id
            chunk_node = "Chunk|" + chunk_id
            score = scores.get(chunk_id, {})
            if isinstance(score, (int, float)):
                score = {"combined_score": float(score), "vector_similarity": float(score)}
            add_node(
                article_node,
                "Article",
                row.get("title") or row.get("pmid") or article_id,
                article_id=article_id,
                pmid=str(row.get("pmid") or ""),
                title=str(row.get("title") or ""),
                pub_date=str(row.get("pub_date") or ""),
                source="PubMed" if row.get("pmid") else "Unavailable",
            )
            add_node(
                chunk_node,
                "Chunk",
                chunk_id,
                chunk_id=chunk_id,
                article_id=article_id,
                text=str(row.get("text") or ""),
                relevance=float(score.get("combined_score") or 0.0),
                similarity=float(score.get("vector_similarity") or 0.0),
                graph_distance=score.get("graph_distance"),
                retrieved=True,
            )
            add_link(article_node, chunk_node, "HAS_CHUNK")

        eligible_ids = [
            str(row.get("chunk_id"))
            for row in ordered_seeds
            if "Chunk|" + str(row.get("chunk_id")) in nodes
        ]
        if eligible_ids and len(links) < edge_cap:
            entity_rows = session.run(
                "MATCH (a:Article)-[:HAS_CHUNK]->(c:Chunk)-[:MENTIONS]->(e:Entity) "
                "WHERE c.chunk_id IN $chunkIds "
                "WITH a, c, e, COUNT { (e)<-[:MENTIONS]-(:Chunk) } AS degree "
                "WHERE degree <= $maxEntityFrequency "
                "RETURN a.article_id AS article_id, c.chunk_id AS chunk_id, e.name AS name, "
                "e.normalized_name AS normalized_name, e.type AS entity_type, "
                "degree AS degree "
                "ORDER BY CASE e.type WHEN 'DISEASE' THEN 0 WHEN 'CHEMICAL' THEN 1 ELSE 2 END, degree DESC, e.name "
                "LIMIT $limit",
                {
                    "chunkIds": eligible_ids,
                    "maxEntityFrequency": int(max_entity_frequency),
                    "limit": edge_cap,
                },
            )
            for row in entity_rows:
                chunk_node = "Chunk|" + str(row.get("chunk_id") or "")
                if chunk_node not in nodes:
                    continue
                entity_type = str(row.get("entity_type") or "ENTITY").upper()
                normalized = str(row.get("normalized_name") or row.get("name") or "")
                entity_node = "Entity|" + entity_type + "|" + normalized
                display_type = {
                    "DISEASE": "Disease",
                    "CHEMICAL": "Chemical",
                }.get(entity_type, "Entity")
                if not add_node(
                    entity_node,
                    display_type,
                    row.get("name") or normalized,
                    entity_type=entity_type,
                    normalized_name=normalized,
                    degree=int(row.get("degree") or 0),
                ):
                    continue
                entity_properties = nodes[entity_node]
                entity_properties.setdefault("connected_chunks", [])
                entity_properties.setdefault("connected_articles", [])
                if str(row.get("chunk_id") or "") not in entity_properties["connected_chunks"]:
                    entity_properties["connected_chunks"].append(str(row.get("chunk_id") or ""))
                article_id = str(row.get("article_id") or "")
                if article_id and article_id not in entity_properties["connected_articles"]:
                    entity_properties["connected_articles"].append(article_id)
                add_link(chunk_node, entity_node, "MENTIONS", degree=int(row.get("degree") or 0))

        if eligible_ids and len(links) < edge_cap:
            similar_rows = session.run(
                "MATCH (c:Chunk)-[r:SEMANTIC_SIMILAR]-(n:Chunk) "
                "WHERE c.chunk_id IN $chunkIds AND r.similarity >= $threshold "
                "OPTIONAL MATCH (a:Article {article_id:n.article_id}) "
                "RETURN c.chunk_id AS chunk_id, n.chunk_id AS neighbor_id, "
                "n.article_id AS article_id, n.text AS text, "
                "a.pmid AS pmid, a.title AS title, a.pub_date AS pub_date, "
                "r.similarity AS similarity "
                "ORDER BY similarity DESC LIMIT $limit",
                {
                    "chunkIds": eligible_ids,
                    "threshold": float(similarity_threshold),
                    "limit": edge_cap,
                },
            )
            for row in similar_rows:
                source = "Chunk|" + str(row.get("chunk_id") or "")
                neighbor_id = str(row.get("neighbor_id") or "")
                if source not in nodes or not neighbor_id:
                    continue
                target = "Chunk|" + neighbor_id
                if not add_node(
                    target,
                    "Chunk",
                    neighbor_id,
                    chunk_id=neighbor_id,
                    article_id=str(row.get("article_id") or ""),
                    text=str(row.get("text") or ""),
                    similarity=float(row.get("similarity") or 0.0),
                    retrieved=False,
                ):
                    continue
                add_link(source, target, "SEMANTIC_SIMILAR", similarity=float(row.get("similarity") or 0.0))

        return {
            "nodes": list(nodes.values()),
            "links": list(links.values()),
            "node_count": len(nodes),
            "edge_count": len(links),
            "node_limit": node_cap,
            "edge_limit": edge_cap,
        }

