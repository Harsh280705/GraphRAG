# Final UI and Product Quality Audit — 2026-12-10

## Scope completed

- Replaced the single-page default Streamlit flow with a dark-first research workspace and working navigation for New Research, Research Workspace, Knowledge Graph, Evaluation Dashboard, Dataset Explorer, System Status, and Settings.
- Added a light appearance option, recent-session reopen controls, live Neo4j/Ollama indicators, and session-level provider/model, temperature, token, top-k, graph expansion/depth, reranking, similarity, and graph-bound controls.
- Added source cards with retrieved-versus-cited state, title/PMID/date, retrieval/vector scores, passage details, search and sort. New answer PMID references are checked against retrieved article IDs; unverified IDs are replaced in the display view and raw output is retained in validation metadata.
- Added a read-only, bounded Neo4j subgraph query with retrieved article/chunk metadata, disease/chemical/generic entity connections and semantic-similarity neighbors. The browser payload has caps of 150 nodes and 300 edges.
- Added the locally vendored `3d-force-graph` 1.80.3 WebGL/Three.js renderer with real subgraph values, 3D force layout, node detail panel, type and relationship filters, search, labels, legend, fit/reset, optional auto-rotate, fullscreen, and accessible data tables. Plotly 3D remains available as a fallback if WebGL cannot initialize.
- Added evaluation charts/tables from saved reports, the 200-question citation audit, chunking strategy results, source dataset inspection, graph counts, and runtime status. No evaluation or dataset regeneration was run for this UI change.

## Preserved evaluation and data

The application continues to use the existing MiniLM 384D model and existing vector index. Historical generation metrics remain ROUGE-L 0.1987 and BERTScore P/R/F1 0.7134 / 0.4963 / 0.5825. The 200-question citation audit remains 178 answers whose citations were within retrieved sources, 18 with no PMID citation, and 4 with unsupported PMIDs. PageRank remains off by default because the saved comparison shows lower Recall@5 and MRR than graph expansion without PageRank.

## Verification

- `python -m compileall -q app.py src`: passed.
- `python -m pytest -q`: 58 passed.
- 3D graph payload smoke check: bounded payload generation and local renderer bundle output verified.
- `streamlit run app.py --server.address 127.0.0.1 --server.port 8504`: Streamlit logged a successful startup.
- Live browser and local HTTP attempts to the announced port timed out from both the embedded browser and installed Edge; an HTTP probe in the project shell also could not connect. The rendered dashboard, real Neo4j graph and node panel therefore could not be visually inspected in this session. No screenshot or visual-pass claim is made.
- Fresh live Neo4j/Ollama connectivity was unavailable for an interactive query in the current session; the UI status page reports live state when the app can connect.

## Limits

The browser-host networking boundary prevents final rendered-browser verification here. Interactive graph behavior is implemented in the bundled WebGL component and exercised through Python payload tests, but actual browser/WebGL rendering against the current live Neo4j graph remains unverified in this run. The graph payload intentionally stays bounded and the app keeps source text visible when the graph is unavailable.
