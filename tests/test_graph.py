"""Tests for the Neo4j manager using mocked driver sessions."""

from src.graph.neo4j_manager import Neo4jManager


class FakeResult:
    def __init__(self, value=1):
        self.value = value

    def __iter__(self):
        return iter([(self.value,)])


class FakeSession:
    def __init__(self):
        self.queries = []

    def run(self, query, params=None, **kwargs):
        self.queries.append((query, params))
        if "db.index.vector.queryNodes" in query:
            return []
        return FakeResult()


class FakeDriver:
    def __init__(self):
        self.database = None

    def session(self, database=None):
        self.database = database
        return FakeSession()


def make_manager():
    return Neo4jManager.__new__(Neo4jManager)


def test_neo4j_manager_creates_constraints_and_vector_index():
    manager = make_manager()
    manager.config = type("C", (), {"uri": "bolt://localhost:7687"})()
    session = FakeSession()
    manager.create_constraints(session)
    manager.create_vector_index(session, dimension=384)
    constraint_queries = [
        " ".join(q.split())
        for q, _ in session.queries
        if "CREATE CONSTRAINT" in q
    ]
    assert len(constraint_queries) == 3
    assert all(" IF NOT EXISTS FOR " in " " + query + " " for query in constraint_queries)
    vector_query = next(q for q, _ in session.queries if "CREATE VECTOR INDEX" in q)
    assert (
        "CREATE VECTOR INDEX chunk_embedding_index IF NOT EXISTS FOR"
        in " ".join(vector_query.split())
    )
    assert "`vector.dimensions`: 384" in vector_query
    assert "`vector.similarity_function`: 'cosine'" in vector_query


def test_neo4j_manager_opens_session_against_configured_database():
    manager = make_manager()
    manager.config = type("C", (), {"database": "literature"})()
    manager.driver = FakeDriver()

    manager.session()

    assert manager.driver.database == "literature"


def test_chunk_writes_create_article_relationship():
    manager = make_manager()
    session = FakeSession()

    manager.write_chunks(
        session,
        [
            {
                "article_id": "PMID:1",
                "chunk_id": "semantic::PMID:1::0",
                "text": "abstract evidence",
                "embedding": [0.1, 0.2],
            }
        ],
    )

    query = session.queries[0][0]
    assert "MERGE (a:Article {article_id: row.article_id})" in query
    assert "MERGE (a)-[:HAS_CHUNK]->(c)" in query


def test_article_writes_preserve_pubmed_identifier_with_idempotent_merge():
    manager = make_manager()
    session = FakeSession()
    manager.write_articles(
        session,
        [{"article_id": "PMID:42", "pmid": "42", "title": "Title", "pub_date": "2020"}],
    )
    query, params = session.queries[0]
    assert "UNWIND $rows AS row" in query
    assert "MERGE (a:Article {article_id: row.article_id})" in query
    assert "a.pmid = coalesce(row.pmid, a.pmid)" in query
    assert params["rows"][0]["pmid"] == "42"


def test_vector_search_passes_neighbor_count_before_query_vector():
    manager = make_manager()
    session = FakeSession()

    manager.query_similar_chunks(session, [0.1, 0.2], top_k=10)

    query, params = session.queries[0]
    assert ", $topK, $queryVector" in query
    assert params == {"queryVector": [0.1, 0.2], "topK": 10}


def test_graph_visualizer_writes_self_contained_html(tmp_path):
    import networkx as nx

    from src.visualization.graph_visualizer import GraphVisualizer

    graph = nx.DiGraph()
    graph.add_node("Article:1", type="Article", label="1")
    graph.add_node("Chunk:1", type="Chunk", label="chunk")
    graph.add_edge("Article:1", "Chunk:1", relationship="HAS_CHUNK")

    output = GraphVisualizer().visualize(graph, str(tmp_path / "graph.html"))

    assert (tmp_path / "graph.html").exists()
    assert "plotly.js" in (tmp_path / "graph.html").read_text(encoding="utf-8")


def test_graph_visualizer_limits_subgraph_to_retrieved_chunks():
    class ResultSession:
        def run(self, query, params):
            self.query = query
            self.params = params
            return [
                {
                    "article_id": "PMID:1",
                    "chunk_id": "retrieved-chunk",
                    "entity_name": "insulin resistance",
                    "entity_type": "ENTITY",
                    "neighbor_chunk_id": "related-chunk",
                }
            ]

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            return False

    class Manager:
        def __init__(self):
            self.session_instance = ResultSession()

        def session(self):
            return self.session_instance

    from src.visualization.graph_visualizer import GraphVisualizer

    manager = Manager()
    graph = GraphVisualizer().build_subgraph_graph(
        ["retrieved-chunk"], manager
    )

    assert manager.session_instance.params == {"chunkIds": ["retrieved-chunk"]}
    assert "WHERE c.chunk_id IN $chunkIds" in manager.session_instance.query
    assert "Article:PMID:1" in graph
    assert "Chunk:retrieved-chunk" in graph
    assert "Chunk:related-chunk" in graph
    assert "Chunk:not-retrieved" not in graph
