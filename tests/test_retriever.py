"""Tests for hybrid retrieval: vector similarity plus graph expansion."""

from src.rag.retriever import Retriever


class FakeEmbeddingManager:
    def encode_query(self, text):
        return [0.1, 0.2, 0.3]


class FakeSession:
    def run(self, query, params=None, **kwargs):
        return iter([])

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False


class FakeDriver:
    def session(self):
        return FakeSession()


class FakeNeo4jManager:
    def __init__(self):
        self.driver = FakeDriver()

    def session(self):
        return self.driver.session()

    def query_similar_chunks(self, session, vector, top_k):
        return [
            {
                "chunk_id": "semantic::PMID:1::0",
                "article_id": "PMID:1",
                "text": "obesity increases insulin resistance",
                "connected_entities": ["obesity"],
                "similarity": 0.9,
            }
        ]

    def is_available(self):
        return True


def make_retriever():
    return Retriever(
        embedding_model=FakeEmbeddingManager(),
        neo4j_manager=FakeNeo4jManager(),
        top_k=5,
        graph_expansion_enabled=True,
        graph_expansion_depth=2,
        similarity_threshold=0.85,
    )


def test_retriever_deduplicates_and_ranks():
    retriever = make_retriever()
    results = retriever.retrieve("obesity insulin resistance", top_k=5, expand_graph=True)
    assert len(results) <= 5
    assert results[0]["chunk_id"] == "semantic::PMID:1::0"
    assert results[0]["vector_similarity"] == 0.9
    assert results[0]["combined_score"] > 0.0
    assert results[0]["connected_entities"] == ["obesity"]


def test_graph_expansion_preserves_article_id():
    class ExpandSession(FakeSession):
        def run(self, query, params=None, **kwargs):
            return iter(
                [
                    {
                        "chunk_id": "semantic::PMID:2::0",
                        "article_id": "PMID:2",
                        "text": "Graph-connected evidence",
                        "embedding": [1.0, 0.0],
                        "connected_entities": ["insulin resistance"],
                    }
                ]
            )

    class ExpandManager(FakeNeo4jManager):
        def session(self):
            return ExpandSession()

        def query_similar_chunks(self, session, vector, top_k):
            return [
                {
                    "chunk_id": "semantic::PMID:1::0",
                    "article_id": "PMID:1",
                    "text": "Seed evidence",
                    "connected_entities": ["insulin resistance"],
                    "similarity": 0.1,
                }
            ]

    retriever = Retriever(
        embedding_model=FakeEmbeddingManager(),
        neo4j_manager=ExpandManager(),
        top_k=5,
        graph_expansion_enabled=True,
        graph_expansion_depth=1,
    )

    results = retriever.retrieve("question", top_k=5, expand_graph=True)

    expanded = next(row for row in results if row["chunk_id"] == "semantic::PMID:2::0")
    assert expanded["article_id"] == "PMID:2"


def test_graph_expansion_filters_high_frequency_entities():
    class RecordingSession:
        query = ""
        params = {}

        def run(self, query, params=None, **kwargs):
            self.query = query
            self.params = params or {}
            return iter([])

    session = RecordingSession()
    make_retriever()._run_expand_query(session, ["seed"], 1, [0.1, 0.2, 0.3])

    assert "COUNT { (e)<-[:MENTIONS]-(:Chunk) }" in session.query
    assert session.params["maxEntityChunkFrequency"] == 5
