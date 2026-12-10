# GraphRAG Final Submission Checklist

**Validation date:** 2026-12-09  
**Project:** GraphRAG for Scientific Literature  
**Overall status:** **PARTIAL — complete fresh 200-question results, verified clean-room installation, secure rebuild, and testing are included; documented quality, provenance, reproducibility-condition, and scope limitations remain.**  
**Historical audit:** `GRAPHRAG_IMPLEMENTATION_AUDIT.md` + `audit_results.json` are marked `HISTORICAL_SUPERSEDED`; do not use them for current status.

## 1. Submission package

| Item | Result |
|---|---|
| Clean package directory | `submission/GraphRAG_submission_2026-12-09/` |
| Archive | `submission/GraphRAG_submission_2026-12-09.zip` |
| Sidecar checksum | `submission/GraphRAG_submission_2026-12-09.zip.sha256` |
| File count | See `SUBMISSION_MANIFEST.md`; verified after final rebuild |
| Source/build/test files | Included |
| Required reports | Included |
| 200-question benchmark inputs | Included |
| Fresh evaluation + independent verification | Included |
| Recovery + source-attribution + phase checks | Included |
| Real `.env` | **Excluded** |
| `.neo4j/` database and `auth.ini` | **Excluded** |
| `.venv/`, logs, `__pycache__/`, `.pytest_cache/`, checkpoints/caches | **Excluded** |
| `.github/` agent tooling | **Excluded** |
| Nested `submission/` archives | **Excluded** |

Build command:

```powershell
python scripts/build_submission_package.py
```

The builder performs an independent secret/path scan before zipping and writes `SUBMISSION_MANIFEST.md` with per-file sizes and SHA-256 hashes.

## 2. Security review

| Check | Result |
|---|---|
| Real Neo4j password in package files | Not found |
| Real Neo4j password in ZIP entries | Not found |
| `OPENAI_API_KEY` / `NCBI_API_KEY` literals | Not found |
| `.env` entries | None; `.env.example` placeholders only |
| `auth.ini` / credential hash | None |
| `.neo4j`, `.venv`, logs, caches | None |
| Database files | None |
| Final scan | Re-run after final rebuild |

The original workspace still contains real `.env` and `.neo4j/`. They were not deleted or altered to reset credentials. Share only the ZIP or clean package directory, never the whole working tree. If the original workspace itself was shared, rotate Neo4j and API credentials; this package cannot rotate credentials.

## 3. Evaluation protection

| Safeguard | Verified behavior |
|---|---|
| `--questions` required | Yes; missing argument rejected |
| `--output` required | Yes; no default output path |
| Empty/unusable question file | Rejected before writing; no output created |
| Existing output without `--force` | Rejected; sentinel file remained unchanged |
| Existing output with `--force` | Explicitly allowed, not used on preserved reports |
| Path containment | Inputs/outputs/checkpoints must remain inside project root |
| Null/partial core metrics | Rejected before writing |
| Empty generated answer | Marked failed, not silently saved as success |
| Write atomicity | Temporary file then `os.replace` |
| Checkpoint | Saved every N questions; question-set SHA-256 prevents stale reuse |
| `--resume` | Skips valid completed questions; retries failed/empty questions |
| `--checkpoint-every` | Positive integer; default 5 |
| `--checkpoint` | Optional explicit path; otherwise `<output>.checkpoint.json` |
| Successful completion | Checkpoint removed only after validated output is written |
| BERTScore failure | Raises; checkpoint retained; no null metrics written |
| Failed-question reporting | `failed_questions`, `failed_question_indices`, `error_message`, `generation_status` |
| Preserved history | Existing evaluation artifacts retained; new timestamped outputs used |

Preserved artifacts intentionally not overwritten:

- `reports/evaluation/evaluation_results.json`
- `reports/evaluation/graph_retrieval_comparison_200.json`
- `reports/comparisons/graph_expansion_comparison.json`
- `reports/comparisons/graph_expansion_comparison.csv`
- `reports/evaluation/evaluation_results_pubmedqa_200_20261209T210500Z.json` (incomplete recovery source, retained unchanged)

## 4. Generation reliability

| Change | Status |
|---|---|
| Ollama request timeout (`OLLAMA_TIMEOUT`, default 300 s) | Implemented; applied to raw Ollama requests and legacy client construction |
| Output cap (`OLLAMA_NUM_PREDICT`, default 512) | Implemented; `num_predict` passed in Ollama options |
| Thinking control (`OLLAMA_THINK`, default `false`) | Raw Ollama `/api/chat` `think` sent when explicitly true/false; legacy `think` attempted with fallback when rejected |
| `think=false` root-cause test | Raw call on original empty case returned complete answer; `thinking_length=0` |
| Per-question error isolation | Implemented |
| Progress logging | Question N/200, IDs, checkpoint saves, resumes |
| Retrieved contexts | Five `chunk_id`, `article_id`, `text`, vector/graph scores, connected entities per answer |
| Retrieved chunk IDs / source article IDs | `retrieved_chunk_ids`, `source_chunk_ids`, `source_article_ids`, `generator_sources` |
| References and hypotheses | `reference_answer`, `generated_answer`, original `reference`, `answer`, original PubMedQA `long_answer` |
| Generation model/config | `generation_model`, `generation_parameters`, `run_metadata`, temperature `0.2`, `num_predict=512`, timeout, `think`, prompt version |
| Prompt version | `graphrag-answer-v1`; prompt content was not changed during recovery |
| Per-question metrics | `rouge_l`, `bert_score`, `evaluation_metrics`, failed status/error |
| Aggregate metrics | `rouge_l_mean`, BERTScore P/R/F1, counts, failed indices |
| Full 200-answer result | **PASS:** 200/200 non-empty, 0 failed, 200 references, 200 contexts/source lists |

## 5. Fresh complete-200 evaluation

**Output:** `reports/evaluation/evaluation_results_pubmedqa_200_20261209T164230Z.json`  
**Verification:** `reports/evaluation/evaluation_verification_pubmedqa_200_20261209T164230Z_original_venv.json`  
**Recovery:** `reports/compliance/recovery_summary_200_20261209T164230Z.json`  
**Source attribution:** `reports/compliance/source_attribution_200_20261209T164230Z.json`

| Metric | Fresh result | Historical preserved result |
|---|---:|---:|
| Questions evaluated | **200** | 200 aggregate; historical per-question hypotheses absent |
| Failed questions | **0** | not reconstructable from historical aggregate |
| Empty generated answers | **0** | not reconstructable from historical aggregate |
| ROUGE-L | **0.21431141023007352** | `0.17764353642306172` |
| BERTScore Precision | **0.681690474897623** | `0.7154704332351685` |
| BERTScore Recall | **0.499751370549202** | `0.4626599848270416` |
| BERTScore F1 | **0.5726103310286998** | `0.5599375367164612` |

**Recovery, explicitly:** initial run had 156 valid non-empty answers + 44 empty answers; no failed records. Only the 44 were regenerated. The 156 valid originals were verified unchanged in `question`, `question_id`, `reference`, `answer`, `retrieved_contexts`, `source_article_ids`, `source_chunk_ids`; references for all 200 match original PubMedQA `long_answer`. Retrieval results were retained; recovered retrieval contexts/source IDs are actual pipeline outputs, not fabricated. Original run retrieved five contexts per question.

**Conditions:** model `qwen3:8b`; Ollama `0.40.21`; digest `500a1f067a9f`; Qwen3 8.2B Q4_K_M; server temperature was not used because evaluation passes `temperature=0.2`; `num_predict=512`; `think` requested `false`; timeout 300 s; `top_k=5`; `expand_graph=true`; graph depth 2; prompt `graphrag-answer-v1`. Original installed Ollama Python client `0.1.7` could not pass `think`. For preserved originals `actual_think_applied=false`; original logs show `think` was removed before calling `client.chat`. For recovered records `actual_think_applied=true`; raw Ollama `/api/chat` `think=false`. Final metric verification is uniform across all 200, but regeneration was not uniform all-200 `think=false`. No output was fabricated.

**Dataset:** `qiaojin/PubMedQA` `pqa_labeled`, 200 verified numeric-PMID/PubMedQA pairs; abstracts from NCBI EFetch; sample construction seed 42; `questions_sha256 = 285e0789645ad56e3c7fdf9d998c096e2d9339004960f289a1eb276f59d6d182`; `chunk_prefix=pubmedqa_200`; `pubmedqa_200_fixed/sentence/semantic_chunks.jsonl`; 100-token chunks.

**Evaluation versions:** Python 3.11.0; Sentence-Transformers 4.1.0; Torch 2.8.0+cpu; Transformers 4.57.6; BERTScore 0.3.13; ROUGE-Score 0.1.2; Neo4j driver 6.4.1; Ollama Python client 0.1.7; BERTScore `bert-base-uncased`; ROUGE-L `rougeL` F1 `use_stemmer=false`. Full version map `generation.run_metadata.library_versions`. Neo4j 5.26.4 Community; APOC 5.26.5; GDS 2.13.4; embedding `sentence-transformers/all-MiniLM-L6-v2`; 384-D; `nomic-embed-text` for Ollama embeddings in setup.

## 6. Independent metric verification

`scripts/verify_generation_metrics.py` reads saved per-question references and generated answers, recalculates per-question ROUGE-L, computes BERTScore independently, recalculates aggregate values, and reports discrepancies. It refuses incomplete records unless `--allow-partial` is explicitly used.

Results, checked in both original `.venv` and system environment:

- `questions_recomputed=200`
- `invalid_records=0`
- `failed_questions=0`
- aggregate `deltas` recorded in verification JSON
- `max_per_question_rouge_l_abs_diff=0.0`
- `max_per_question_bert_score_abs_diff.precision <= 5.960464477539063e-08`
- `max_per_question_bert_score_abs_diff.recall <= 5.960464477539063e-08`
- `max_per_question_bert_score_abs_diff.f1 <= 5.960464477539063e-08`
- aggregate BERTScore deltas `<=5.96e-8`; aggregate ROUGE-L delta `0`

Source attribution:

- retrieved source IDs match retrieved contexts **200/200**
- retrieved contexts present **200/200**; retrieved chunk IDs present **200/200**; source article IDs present **200/200**
- retrieved contexts have article IDs **200**; retrieved contexts have chunk IDs **200**
- matching PubMed source article retrieved **193/200**
- generated answer contains matching PMID **148/200**
- generated answer contains any retrieved source PMID **153/200**
- references match original dataset **200/200**

The last three are stricter citation checks and are not claimed as 200/200; retrieved/source-list attribution itself is intact.

## 7. Clean-machine installation test

**PASS** for dependency installation, `pip check`, compilation, 52 automated tests, package-relative data discovery, `.env.example` configuration loading, SciSpacy, CLI checks, and Streamlit startup in a **new Python 3.11.0 virtual environment** from the clean package. Original `.venv` was not modified.

- Separate environment: `C:\Users\Harsh\AppData\Local\Temp\opencode\graphrag-clean-venv`
- Clean source copy: `C:\Users\Harsh\AppData\Local\Temp\opencode\graphrag-clean-source`
- `python -m pip install -r requirements.txt`: succeeds after correction
- `python -m pip check`: `No broken requirements found.`
- `python -m compileall -q app.py config src scripts tests conftest.py`: passed
- `python -m pytest -q`: **52 passed**
- `streamlit run app.py`: `GET /_stcore/health` HTTP 200, body `ok`; test server stopped
- `app`, `spacy`, `sentence_transformers`, `bert_score`, `config`, `scripts.run_evaluation` imports: passed
- `spacy.load('en_core_sci_sm')`: passed; `en_core_sci_sm` 0.5.4; `spacy` 3.7.5 in clean test
- `en_core_sci_sm` / `en-core-sci-sm` distributed with `requirements.txt`
- `BASE_DIR` matches package root; `data/processed/pubmedqa_matched_by_pubid_200.json` has 200 records; benchmark chunks found
- `.env` used only inside temporary test copy, populated from `.env.example` placeholders; no real credentials

**Requirements correction:** invalid `bert-score>=0.7` changed to `bert-score>=0.3.13`. The actual package version line is `0.3.x`; BERTScore API version `0.3.13` satisfies evaluation code. The first failed installation and cause are preserved in validation notes, not hidden.

**External prerequisites not bundled:** Neo4j 5.26.4 (or compatible version with vector indexes; evaluation pins verified version), APOC 5.26.5, GDS 2.13.4, procedure allowlists, populated graph/vector index or rebuild, Ollama server, `qwen3:8b`, `nomic-embed-text`, internet access for first pip/model download, Windows/Python platform builds. OpenAI credentials only if `LLM_PROVIDER=openai`. Neo4j password/user/URI/database must be configured; `.env.example` contains placeholders. No Neo4j or Ollama services are claimed to be installed inside the Python virtual environment. A live Neo4j/Ollama evaluation was tested in the original workspace.

## 8. Automated tests and validation

| Command / check | Result |
|---|---|
| `python -m pytest -q` (original project root, system environment) | **52 passed** |
| `python -m pytest -q` (original `.venv`, final run) | **52 passed** |
| `python -m pytest -q` (separate clean package copy) | **52 passed** |
| `python -m pytest -q` (final rebuilt package copy) | **52 passed** in separate clean source copy; app/config/data checks + Streamlit HTTP 200 passed; `pip check` passed |
| `python -m compileall -q app.py config src scripts tests` | Passed |
| `python scripts/run_evaluation.py --help` | Required `--questions`, `--output`; `--force`, `--resume`, `--checkpoint`, `--checkpoint-every`, `--chunk-prefix` shown correctly |
| Empty-question protection | Rejected with no output file |
| Existing-output protection | Rejected; sentinel JSON unchanged |
| 2-question smoke evaluation | 2 generated answers, 0 failures, per-question records, checkpoint removed |
| Full evaluation | 200 generated answers, 0 failures, per-question records, checkpoint removed after verification |
| `pip check` clean test | Passed |
| Live Neo4j / APOC / GDS / Ollama / SciSpacy | Verified in original live workspace; not part of portable package runtime |

## 9. Reproduced metrics

| Metric family | Result |
|---|---|
| Preserved generation | ROUGE-L `0.17764353642306172`; BERTScore P/R/F1 `0.7154704332351685 / 0.4626599848270416 / 0.5599375367164612` |
| Fresh complete recovered generation | ROUGE-L `0.21431141023007352`; BERTScore `0.681690474897623 / 0.499751370549202 / 0.5726103310286998` |
| Semantic retrieval | `0.3957801663206073 / 0.5643110606713546 / 0.9913392857142856` |
| Sentence retrieval | `0.7959841269841271 / 0.8731984126984128 / 0.9934999999999999` |
| Fixed retrieval | `0.8292380952380951 / 0.8774583333333337 / 0.9916666666666667` |
| Fresh graph vector-only | `0.31407883986928087 / 0.41695576196679135 / 0.9433333333333335` |
| Fresh graph expansion before GDS | `0.31014660543704653 / 0.4240147654632949 / 0.94` |
| Fresh after GDS reranking | `0.2596906129001719 / 0.4240147654632949 / 0.7451865079365078` |
| Graph-only top-10 slots | 122 |
| PageRank varying | 199/200 questions had at least two distinct returned PageRank scores; question 176 (`PMID:18619710`) had four equal centrality scores `0.961240468915`. Separate `questions_with_varied_page_rank_in_results=200` counts variation after absent scores are treated as zero. |
| Entity counts | Benchmark 15,389 mention rows / 6,147 distinct; source 279,485 / 71,123 distinct; combined 73,877 |
| Gold chunks per question | Mean 11.31; median 11; range 5–18 |
| Graph totals | 5,200 articles; 48,086 chunks; 73,877 entities; 343,284 relationships; 384-D ONLINE cosine vector index |
| Historical vs fresh source corpora | Semantic historical 2,262-chunk run; fresh 5,200-article / 48,086-chunk run; not directly interchangeable |

## 10. Five-phase assignment compliance

| Phase | Requirement / feature | Status | Verified evidence | Remaining limitation |
|---|---|---|---|---|
| **Phase 1 — Semantic Chunking** | Fixed 100-token, non-overlapping chunks, exact reconstruction, unique IDs | **PASS** | `FixedTokenChunker`; unit tests; generated fixed chunks; historical full checks | Source corpus content-fingerprint IDs; duplicate text across distinct records |
| Phase 1 | Sentence-boundary grouping capped at 100 tokens; long-sentence handling; unique IDs | **PASS** | `SentenceBoundaryChunker`; tests; generated sentence chunks | Duplicate text across records |
| Phase 1 | `all-MiniLM-L6-v2`, 384-D finite normalized sentence embeddings + AgglomerativeClustering | **PASS** | `SemanticChunker`; `EmbeddingManager`; runtime model; tests | Article-local clusters; cluster IDs local |
| Phase 1 | Handle every sentence; article-local clustering; preserve ordering + cluster metadata | **PASS/PARTIAL** | `sentence_count`, `cluster_id`, `strategy`, `token_count`, article links; per-article processing | No proof of complete sentence-level semantic coverage; cluster IDs not globally meaningful; status **PARTIAL** |
| Phase 1 | Required JSONL fields; verify article links, duplicates, empties, IDs, token counts | **PASS** | generated fixed/sentence/semantic outputs; benchmark checks; tests | Historical `duplicate_text_rows` are identical text values with distinct IDs, not duplicate chunk IDs |
| Phase 1 | Real-data t-SNE or UMAP, color-coded clusters | **PARTIAL** | `reports/comparisons/semantic_chunks_tsne.png`, real data | Only first 1,000 chunks; per-article cluster IDs reused; colors don’t imply global clusters |
| **Phase 2 — Neo4j Knowledge Graph** | Connect supported Neo4j; verify version, credentials, APOC, GDS | **PASS** | Neo4j Community 5.26.4; APOC 5.26.5; GDS 2.13.4; connection test; `.env` loaded; secrets not printed | Original `.venv` conflicts irrelevant; external services required in clean package |
| Phase 2 | Article, Chunk, Entity schema; property/uniqueness constraints | **PASS** | `article_id_constraint`; `chunk_id_constraint`; `entity_identity_constraint`; `Article`, `Chunk`, `Entity`; properties | Original title/date metadata blank; generic entity type |
| Phase 2 | `HAS_CHUNK`, `MENTIONS`, `SEMANTIC_SIMILAR` correctly created; no duplicates; no self-links | **PASS** | Counts `48086 / 294874 / 324`; `HAS_CHUNK` one per chunk; article + chunk complete; semantic checks `0` invalid | Similarity computation historically accumulates in memory; per-article quadratic comparisons |
| Phase 2 | Finite 384-D embeddings on correct Chunk nodes | **PASS** | 48,086 / 48,086; `size(embedding)=384`; `all-MiniLM-L6-v2`; no invalid count in project historical checks | Full finite-value check relied on historical verification; current check confirmed presence/dimension |
| Phase 2 | Actual SciSpacy `en_core_sci_sm` inference; normalized typed entities | **PASS/PARTIAL** | `spacy.load('en_core_sci_sm')`; `nlp.pipe`; real inference; `name`, `normalized_name`, `type`, `MENTIONS`; `en_core_sci_sm` 0.5.4; spaCy 3.7.5 | All actual `type=ENTITY`; no disease/gene/chemical subclasses; status **PARTIAL** for richer typed entities |
| Phase 2 | Cosine `SEMANTIC_SIMILAR` above `0.85`; no self-links/duplicates | **PASS** | min similarity `0.8500576049770816`; max `0.981031765470856`; `0.85 < similarity`; `0` self-links/duplicates; `MERGE` | Above-threshold floating precision minimum; not `>=` |
| Phase 2 | Batched Neo4j driver `UNWIND` writes; reliable transactions/error handling | **PARTIAL** | `UNWIND`, `MERGE`, `_write_batches`; live additive build; resource cleanup | Autocommit `session.run`; no explicit retry policy or live rollback test |
| Phase 2 | Online 384-D cosine vector index | **PASS** | `chunk_embedding_index`; `CREATE VECTOR INDEX`; `vector.dimensions=384`; `vector.similarity_function=COSINE`; state ONLINE 100%; `queryNodes` | Requires Neo4j version with vector-index support |
| Phase 2 | Real article/chunk/entity/relationship/embedding/index counts + status | **PASS** | Current counts listed above; current `SHOW INDEXES`; relationship breakdown; constraints; empty/duplicate checks | Legacy `get_statistics` helper doesn’t break down all types; separate read-only audit used |
| **Phase 3 — Graph-Enhanced Retrieval & Generation** | `retrieve(query, top_k=5, expand_graph=True)`; Neo4j vector-index lookup | **PASS** | `Retriever.retrieve`; `queryNodes`; live retrieval; 200-question evaluation | `top_k` truncation after graph expansion/reranking; graph candidate set `retrieval_limit=10` in evaluation |
| Phase 3 | Depth-2 shared `MENTIONS` expansion; deduplication; `expand_graph=False`; ranking | **PASS** | `expand_via_entities`; shared entities; merged `chunk_id`; `graph_distance`; `combined_score`; with/without test; 10-question comparison | `graph_distance` for retrieved chunks from expansion; source order varies; actual quality regression |
| Phase 3 | Combine vector + graph distance; rank useful results | **PASS/QUALITY PARTIAL** | `0.7` retrieval + `0.3` PageRank; vector score + graph component; fresh metrics | Observed graph-only and PageRank conditions are worse on Recall@5/MRR; implementation verified, quality not satisfactory |
| Phase 3 | Actual LLM answers from retrieved evidence; supported provider | **PASS** | Ollama `qwen3:8b`; raw `/api/chat`; prompt context; 200 answers; per-record output; recovered 44 with `think=false`; original 156 retained | Uniform all-200 `think=false` regeneration not performed; actual condition per record recorded |
| Phase 3 | Inject retrieved chunks; return article/chunk source references | **PASS** | `build_context_block`; `article_id`, `chunk_id`, `text`; `sources`; `retrieved_contexts`; `source_article_ids`; `retrieved_chunk_ids`; 200/200 source-list checks | Matching-PMID answer citation `148/200`; any-retrieved-source answer citation `153/200`; matching source retrieval `193/200`; source lists not citation inclusion |
| Phase 3 | Prompt correctness; insufficient evidence; no fabrication; no medical advice | **PASS** | `DEFAULT_INSTRUCTIONS`; `build_answer_prompt`; prompt version; evaluation outputs; no invented contexts/sources; no invented recovery answers | Model may still make content errors; output quality metrics not clinical correctness |
| Phase 3 | OpenAI or local Ollama configured provider | **PASS Ollama; OPENAI UNTESTED** | `LLMGenerator`; `.env.example`; provider/model/timeout; Ollama test | No real OpenAI key test; raw `think` option is Ollama-specific; legacy `think` falls back when rejected |
| Phase 3 | Actual 10-question retrieval + answer comparison with/without graph expansion | **PASS** | `reports/comparisons/graph_expansion_comparison.json/.csv`; 10/10 each; sources retained; `10/10 no-graph`, `9/10 graph` matching source PMID; `3/10` graph-only top-five; `3 additional` graph-only chunks | Small sample; generated answer source inclusion not universal; output order source IDs retained |
| **Phase 4 — Evaluation** | Approximately 200 correctly matched PubMedQA question/article pairs | **PASS** | 200 verified numeric-PMID matches; 200 references; `PMID:<pubid>`; source PubMedQA `long_answer`; no missing gold | Retrieval gold = all semantic chunks from matching source article, not only answer-bearing chunks |
| Phase 4 | Recall@5 correctly implemented + reported | **PASS** | `compute_recall_at_k(k=5)`; per-question + mean; explicit relevance; unit tests; 200 run | Broad article-level relevance; not clinical correctness |
| Phase 4 | Recall@10 correctly implemented + reported | **PASS** | `compute_recall_at_k(k=10)`; retrieval limit at least 10; per-question + mean; unit tests; 200 run | Broad article-level relevance |
| Phase 4 | MRR first relevant rank correctly implemented + reported | **PASS** | `compute_mrr`; top-10 list; first matching chunk ID; per-question + mean; unit tests; high-MRR explanation `11.31` gold chunks; 200 run | MRR high because article-level relevance, not first answer chunk |
| Phase 4 | Fixed vs sentence vs semantic vs graph-expanded under comparable conditions | **PASS** | `run_evaluation`; same questions/gold; `chunk_prefix=pubmedqa_200`; `top_k`; same `retrieval_limit=10`; `compute_strategy_metrics`; `compute_graph_expanded_metrics`; `graph_retrieval_comparison_200.json`; fresh tables | Different chunk counts per strategy; graph vs vector retrieval `graph_expansion` nuances; fresh evaluation output `semantic_with_graph_expansion` uses GDS on current 5,200 graph |
| Phase 4 | Generated-answer ROUGE-L + BERTScore vs PubMedQA `long_answer` | **PASS** | `compute_rouge_l`; BERTScore `bert-base-uncased`; `lang=en`; per-question + aggregate; fresh results; historical preserved | Historical aggregate cannot recompute; fresh recovery condition documented |
| Phase 4 | Executed report + methodology + result interpretation + failure analysis | **PASS** | `reports/evaluation/final_evaluation_report.md`; fresh report; historical recovery report; limitations; source attribution; failed counts; negative graph result | Historical notebook remains an entry point; notebook itself not executed in current verification |
| Phase 4 | Notebook entry point | **PASS/PARTIAL** | `notebooks/evaluation.ipynb`; protected CLI recommended | Original historical audit noted unexecuted notebook; current fresh evidence is in generated reports, not a newly executed notebook |
| Phase 4 | Safe evaluation runner + checkpoint + reproducibility + no overwrite | **PASS** | required args; `--force`; `--resume`; `--checkpoint`; `--checkpoint-every`; atomic write; validation; per-question saves; hash; independent verification | Historical outputs remain incomplete where originally saved; recovery output mixed `think` condition |
| **Phase 5 — Optimization + Interactive Demo** | LLM query decomposition into focused scientific subquestions | **PASS** | `QueryDecomposer`; `build_subquestion_prompt`; real Qwen3 run; **4** focused subquestions; original verified run | Subquestions can vary across runs because model output is nondeterministic |
| Phase 5 | Retrieve per subquestion; merge + deduplicate; final answer | **PASS** | `answer_decomposed`; `merged` by `chunk_id`; per-subquestion evidence; combined retrieval; retrieval scoring + GDS; real run; unit test | `answer_decomposed` uses `generator.generate`, not separate `build_final_answer_prompt`, in current implementation |
| Phase 5 | Neo4j GDS projection + PageRank/centrality reranking | **PASS** | `GraphReranker.compute_centrality`; `gds.graph.project`; `gds.pageRank.stream`; `gds.graph.drop`; `graph_centrality`; `final_score=0.7 retrieval +0.3 PageRank`; projection cleanup; empty-subgraph skip; real GDS | PageRank **harms** Recall@5/MRR on benchmark; not a reliable relevance improvement; scores vary but not universal ordering claim |
| Phase 5 | Functioning interactive scientific-question demo: answer, evidence, errors | **PASS** | `app.py`; `render_answer`; `render_retrieved`; `render_decomposition`; errors; live browser original; current clean app startup | Current recheck is startup + live original verification; no new browser screenshot in final package; live backends required |
| Phase 5 | Query-relevant retrieved knowledge subgraph; citations | **PASS/PARTIAL** | `build_subgraph_graph`; `render_graph`; NetworkX + Plotly; retrieved chunks/articles/entities; sources; original browser graph | Original historical note about broad article selection superseded by retrieved-ID filtering; no current browser retest in clean test |
| Phase 5 | Accurate README architecture, design, learnings, install, execution, results, limitations | **PASS** | Updated README; prerequisites; requirements correction; clean test; fresh evaluation; reproducibility; PageRank/source/citation nuances; key learnings | Source provenance and quality limitations remain; package does not bundle external services/database |
| Phase 5 | Package/security/clean reproducibility | **PASS** | Secret scan; exclusions; manifest; isolated install; rebuild after docs | Final rebuilt ZIP hash reported after final rebuild |

**Five-phase verdict:** no phase may be claimed fully complete if its checklist contains PARTIAL. Phases 3 and 4 have verified implementation plus documented quality/scope limitations. Phase 5 has verified operation with documented conditions. Phase 1 has chunking verification plus visualization/provenance partials. Phase 2 has verified graph integrity plus type/retry/provenance partials. **Overall PARTIAL, not FULLY COMPLETE.**

## 11. Remaining limitations

1. **Fresh recovery condition:** final 200 output has 156 preserved + 44 recovered answers. Recovered 44 used `think=false`; original 156 did not have `think` applied because Ollama client 0.1.7 could not forward it. No uniform all-200 `think=false` regeneration. Metric reproducibility from saved outputs passes; model-output reproducibility under one uniform setting remains untested.
2. **Historical reproducibility:** historical `evaluation_results.json` saved aggregate scores but not per-question hypotheses; exact historical BERTScore cannot be recomputed. Historical results remain unchanged.
3. **Evaluation scope:** output source lists are complete; matching-article retrieval `193/200`, matching-PMID answer citation `148/200`, any-retrieved-source answer citation `153/200`. Generated citation correctness is not equivalent to metric reproducibility.
4. **Quality:** graph expansion / GDS PageRank harm Recall@5/MRR on this benchmark; Recall@10 top-10 set unchanged but ordering can change; PageRank varying `199/200`, question 176 has four equal values. No score tuning claimed.
5. **Dataset provenance:** requested `alexaapo/scientific_papers` `pubmed` access not verified; original 5,000 uses `ronitHF/pubmed-10k`, SHA fingerprints, blank titles/dates, no PMID; separate 200-question PMID benchmark supplies evaluation; invalid `pubmedqa_matched.json` and empty `pubmedqa_matched_by_pubid.json` retained but not evaluation inputs.
6. **Chunking/schema:** SciSpacy `en_core_sci_sm` type field exists but all `type=ENTITY`, no biomedical subtype classification; no global cluster IDs; t-SNE sample/reused local cluster IDs; no richer schema migration.
7. **Neo4j reliability:** explicit transaction retry policy, live rollback, full all-pairs scalability, and finer count/status helpers not added; no DB included in package.
8. **App/reproducibility:** no real OpenAI test; generated outputs can vary across runs; external Neo4j/APOC/GDS/Ollama + models + internet for setup required; original `.venv` has conflicts; clean test passed separate environment; not every optional notebook/path is retested.
9. **Clean package scope:** source + tests + docs + verified benchmark + reports + `.env.example`; full original `.venv`, `.neo4j`, `.env`, logs, caches, database, original 5,000 corpus, optional generated artifacts not included.
10. **Assignment verdict:** **PARTIAL**, not FULLY COMPLETE, because remaining honest gaps above are not claimed verified.

## 12. Final verdict

**PARTIAL.** The project is functioning, tested, securely packaged, and now has a complete recovered 200-question evaluation with independently reproducible metrics. It is not marked FULLY COMPLETE because graph quality, provenance, source-attribution nuances, recovery conditions, historical reproducibility, and phase-level partials remain. No credential material, real `.env`, auth hashes, database files, original `.venv`, logs, caches, or nested submission archives are included.

**Final ZIP:** `submission/GraphRAG_submission_2026-12-09.zip`  
**SHA-256 sidecar:** `submission/GraphRAG_submission_2026-12-09.zip.sha256`  
**Checksum for final rebuilt package:** recorded in `.sha256`, `SUBMISSION_MANIFEST.md` (per-file), and the final report after rebuild. No inside-package circular hash claim.
