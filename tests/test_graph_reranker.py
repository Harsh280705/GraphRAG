from src.optimization.graph_reranker import GraphReranker


class FakeResult:
    def __init__(self, rows=()):
        self.rows = rows

    def __iter__(self):
        return iter(self.rows)


class FakeSession:
    def __init__(self, projection_rows=None):
        self.calls = []
        self.projection_rows = projection_rows

    def run(self, query, params=None):
        self.calls.append((query, params))
        if "gds.pageRank.stream" in query:
            return FakeResult(
                [
                    {"chunk_id": "low", "pagerank": 0.1},
                    {"chunk_id": "high", "pagerank": 0.2},
                ]
            )
        if "gds.graph.project" in query:
            rows = (
                [{"graphName": params["graphName"]}]
                if self.projection_rows is None
                else self.projection_rows
            )
            return FakeResult(rows)
        return FakeResult()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False


class FakeManager:
    def __init__(self, session):
        self.session_instance = session

    def session(self):
        return self.session_instance


def test_gds_projection_is_undirected_and_filters_hub_entities():
    session = FakeSession()

    scores = GraphReranker(FakeManager(session)).compute_centrality(
        session, ["low", "high"]
    )

    projection_query, projection_params = session.calls[0]
    assert "undirectedRelationshipTypes: ['*']" in projection_query
    assert "maxEntityChunkFrequency" in projection_query
    assert projection_params["maxEntityChunkFrequency"] == 5
    assert scores == {"low": 0.1, "high": 0.2}
    assert "gds.graph.drop" in session.calls[-1][0]


def test_empty_projection_skips_pagerank_and_graph_cleanup():
    session = FakeSession(projection_rows=[{"graphName": None}])

    scores = GraphReranker(FakeManager(session)).compute_centrality(
        session, ["without-eligible-mentions"]
    )

    assert scores == {}
    assert not any("gds.pageRank.stream" in query for query, _ in session.calls)
    assert not any("gds.graph.drop" in query for query, _ in session.calls)


def test_reranker_uses_centrality_to_break_relevance_order():
    reranker = GraphReranker(FakeManager(FakeSession()), alpha=0.7)
    reranker.compute_centrality = lambda session, node_ids: {
        "central": 1.0,
        "relevant": 0.0,
    }

    results = reranker.rerank(
        "question",
        [
            {"chunk_id": "relevant", "combined_score": 0.9},
            {"chunk_id": "central", "combined_score": 0.8},
        ],
        top_k=2,
    )

    assert [row["chunk_id"] for row in results] == ["central", "relevant"]
