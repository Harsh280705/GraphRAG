from src.rag.citations import validate_answer_citations
from src.visualization.graph3d import prepare_graph_payload


def test_citation_validation_keeps_retrieved_pmid_and_neutralizes_unsupported():
    result = validate_answer_citations(
        "Supported PMID:12345. Unsupported PMID:99999.",
        [{"article_id": "PMID:12345"}],
    )
    assert result["verified_pmids"] == ["12345"]
    assert result["unsupported_pmids"] == ["99999"]
    assert "PMID:12345" in result["display_answer"]
    assert "PMID:99999" not in result["display_answer"]
    assert result["citation_warning"] is True


def test_graph_payload_is_bounded_and_only_keeps_supported_relationships():
    nodes = [{"id": f"n{i}", "type": "Article", "retrieved": i < 3} for i in range(25)]
    links = [{"source": f"n{i}", "target": f"n{i+1}", "type": "HAS_CHUNK"} for i in range(24)]
    links += [{"source": "n0", "target": "n1", "type": "UNKNOWN"}]
    payload = prepare_graph_payload({"nodes": nodes, "links": links}, node_limit=10, edge_limit=5)
    assert len(payload["nodes"]) <= 10
    assert len(payload["links"]) <= 5
    assert all(link["type"] in {"HAS_CHUNK", "MENTIONS", "SEMANTIC_SIMILAR"} for link in payload["links"])
    assert all(all(key in node for key in ("x", "y", "z")) for node in payload["nodes"])
    assert prepare_graph_payload({"nodes": nodes, "links": links}, edge_limit=0)["links"] == []
