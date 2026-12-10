# Final Submission Checklist — 2026-12-10

## Dataset and reproducibility

- [x] **PASS** — 5,000 real PubMed records with numeric PMIDs, abstracts, titles and dates.
- [x] **PASS** — Deterministic seed, deduplication, batching, retry/rate limiting and provenance report.
- [x] **PASS** — All 200 PubMedQA questions matched to genuine PubMed PMIDs.
- [x] **PASS** — Original SHA corpus, Neo4j database, virtual environment and historical reports retained.

## Phase 1: semantic chunking

- [x] **PASS** — Fixed-token chunking, no overlap, unique IDs, article links.
- [x] **PASS** — Fixed chunk exact reconstruction verified across 5,000 abstracts.
- [x] **PASS** — Sentence-boundary chunking; long sentences split; coverage passes.
- [x] **PASS** — MiniLM sentence embeddings and article-local agglomerative semantic clustering.
- [x] **PASS** — All chunk strategies stay at or below 100 MiniLM tokens.
- [x] **PASS** — Semantic cluster IDs globally unique; all source sentence indices accounted for.
- [x] **PASS** — Full-corpus stats and correctly labeled sampled visualizations saved.

## Phase 2: knowledge graph

- [x] **PASS** — Live Neo4j 5.26.4, APOC 5.26.5, GDS 2.13.4 verified.
- [x] **PASS** — Article, chunk, entity nodes and required relationship types present.
- [x] **PASS** — Idempotent `MERGE`, constraints, batched `UNWIND`, retry/transaction code.
- [x] **PASS** — 100,089 embeddings are 384D; vector index is ONLINE at 100%.
- [x] **PASS** — Semantic similarity relationships have values over 0.85.
- [x] **PARTIAL** — Typed NER uses genuine BC5CDR Disease/Chemical predictions; other categories remain `ENTITY`.
- [x] **PARTIAL** — Nomic Embed Text is installed, but application indexing and query embedding use MiniLM to match the required 384D graph index.

## Phase 3: GraphRAG

- [x] **PASS** — Vector retrieval; graph expansion can be enabled or disabled.
- [x] **PASS** — Shared-entity expansion through depth 2, deduplication and combined scores.
- [x] **PASS** — Article IDs, chunk IDs, distances, passages and connected entities returned.
- [x] **PASS** — Ollama Qwen3 answer generation consumes retrieved contexts and rejects empty answers.
- [x] **PARTIAL** — Current citation audit found 182/200 answers with PMID citations; 178 had citations only from retrieved sources, 18 had none, and four included unsupported PMIDs.

## Phase 4: evaluation

- [x] **PASS** — Same 200 questions used for fixed, sentence and semantic retrieval.
- [x] **PASS** — Recall@5, Recall@10, MRR, ROUGE-L and BERTScore Precision/Recall/F1 saved.
- [x] **PASS** — Same-graph vector-only, graph expansion, and graph + PageRank comparison completed.
- [x] **PASS** — New uniform Qwen3 evaluation generated 200/200 answers, temperature 0.2, 512 tokens, explicit `think=false`, with per-question checkpoints.
- [x] **PASS** — References, evidence texts, source IDs, model settings and per-question metrics retained.
- [x] **PASS** — Independent metric verification: exact ROUGE-L, BERTScore delta below `3e-8`, zero invalid records.

## Phase 5: optimization and demo

- [x] **PASS** — Live query decomposition and per-subquestion evidence were shown in Streamlit.
- [x] **PASS** — GDS projection/PageRank executed and temporary projections were cleaned up.
- [x] **PARTIAL** — PageRank executes but decreases Recall@5 and MRR in the fresh comparison; no quality improvement is claimed.
- [x] **PASS** — Live Streamlit question-to-answer workflow, evidence, citations, configuration/status and interactive graph verified.
- [x] **PASS** — Premium multi-page product UI, bounded Neo4j graph query, vendored Three.js/WebGL renderer, answer citation validation and settings implemented.
- [x] **PASS** — Focused citation and graph-bound tests added; final suite now passes 58 tests.
- [ ] **BLOCKED** — Fresh visual browser QA for this UI update: embedded browser, installed Edge and project-shell HTTP probe timed out to the announced local Streamlit port. See `FINAL_UI_AND_PRODUCT_QUALITY_AUDIT.md`.
- [x] **PASS** — Separate Python 3.11 clean environment; `pip check`, imports, compilation, CLI and health endpoint verified.
- [x] **PASS** — Existing 56 tests plus new regression tests: 58 tests passed.
- [x] **PASS** — Final ZIP contains the required corpus, source, reports and manifest; excludes credentials, database, environments, logs, models, checkpoints and caches.
- [x] **PASS** — Extracted copy passes all 58 tests; archive SHA-256 sidecar matches the final ZIP.

## Observed results

- **Uniform generation:** ROUGE-L 0.1986594; BERTScore P/R/F1 0.7133515 / 0.4962782 / 0.5824800.
- **Graph comparison:** vector 0.1910 / 0.3150 / 0.7501; expansion 0.1983 / 0.3288 / 0.7693; PageRank 0.1800 / 0.3288 / 0.6074 (Recall@5 / Recall@10 / MRR).
- **Limitations:** Article-level chunk relevance can overstate answer-bearing retrieval; Nomic dimensions do not fit the existing index; model citations are not fully reliable.
