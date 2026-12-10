# GraphRAG Product Polish Plan

## Existing architecture

- The application is a single wide Streamlit page in `app.py`; it calls the
  Python `RAGPipeline` directly. There are no separate HTTP backend routes.
- `RAGPipeline.answer_decomposed` returns subquestions, retrieved chunks,
  generated answer and source chunk IDs.
- `Neo4jManager` provides the live vector index and aggregate database stats.
- `GraphVisualizer` currently makes an actual Neo4j-derived but two-dimensional
  spring-layout Plotly graph. It does not return article metadata or node details.
- Ollama and OpenAI generation are provided by `LLMGenerator`; MiniLM is the
  current 384D embedding model and remains unchanged.
- Streamlit, Plotly and NetworkX are already dependencies. No frontend
  migration or backend reset is warranted.

## Implementation sequence

1. Add a restrained dark research-workspace visual system and working sidebar
   navigation for research, workspace, knowledge graph, evaluation, dataset,
   status and settings.
2. Keep the current pipeline and add safe session-level controls for top-k,
   graph expansion/depth, reranking, generation temperature/token limit and
   visualization bounds.
3. Add a read-only Neo4j query that constructs a bounded subgraph from the
   latest retrieved chunks, articles, entities and semantic-similarity edges.
   Return real metadata, relevance, degree and edge labels; never return the
   complete database.
4. Render the bounded query graph in WebGL with genuine XYZ positions and
   camera/selection/filter controls. Prefer a Three.js force-directed 3D graph
   when the browser can load the renderer; provide an interactive Plotly
   `Scatter3d` view when the renderer is unavailable.
5. Validate generated PMID citations against retrieved article IDs. Preserve
   the raw answer for audit, show only supported citations as verified chips,
   visibly flag unsupported citations, and display retrieved sources
   separately from citations used in the answer.
6. Add evidence/source cards, evaluation charts from saved reports, dataset
   browsing from bundled records, and service status based on live checks.
7. Add focused tests for citation integrity, bounded graph shaping and
   visualization fallback. Run the existing suite, then inspect the actual
   app and 3D graph in a browser, fix visual defects, update documentation and
   rebuild the final archive while preserving the previous ZIP.

## Data and integrity constraints

- Preserve the verified 5,000-source-article count separately from the live
  10,000 Article nodes in Neo4j.
- Keep all existing corpus, graph, embeddings, reports, benchmark answers and
  retrieval behavior intact.
- Use only evidence actually returned for the current research question.
- Limit graph payloads to at most 150 nodes and 300 edges by default.
- Preserve the verified generation metrics and known citation, entity-type,
  Nomic dimensionality and PageRank quality limitations.

## Visual verification checklist

- Review the landing dashboard at desktop and tablet-width viewports.
- Submit a real scientific query through the working app.
- Review answer, citations, source cards, decomposition and retrieval details.
- Confirm live Neo4j data appears in the bounded 3D graph.
- Rotate, zoom, filter, search and select a node; verify its metadata panel.
- Review evaluation, dataset, settings and system-status pages.
- Confirm the graph fallback and service-error states remain useful.
- Save and inspect screenshots of the rendered application.
