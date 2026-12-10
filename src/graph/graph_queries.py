"""Reusable Cypher query helpers for the knowledge graph."""

from __future__ import annotations


QUERY_ARTICLES_BY_DATE = """
MATCH (a:Article)
WHERE a.pub_date IS NOT NULL
RETURN a.article_id AS article_id, a.title AS title, a.pub_date AS pub_date
ORDER BY a.pub_date DESC
"""

QUERY_CHUNKS_BY_ARTICLE = """
MATCH (a:Article)-[:HAS_CHUNK]->(c:Chunk)
WHERE a.article_id = $article_id
RETURN c.chunk_id AS chunk_id, c.text AS text
ORDER BY c.chunk_id
"""

QUERY_CHUNK_ENTITIES = """
MATCH (c:Chunk)-[:MENTIONS]->(e:Entity)
WHERE c.chunk_id = $chunk_id
RETURN e.name AS entity_name, e.type AS entity_type
"""

QUERY_CHUNK_NEIGHBORS = """
MATCH (c:Chunk)-[:MENTIONS]->(e:Entity)<-[:MENTIONS]-(c2:Chunk)
WHERE c.chunk_id = $chunk_id
RETURN DISTINCT c2.chunk_id AS chunk_id, c2.text AS text
"""
