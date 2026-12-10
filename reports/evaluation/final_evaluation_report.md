# GraphRAG Final Evaluation Report

**Verification date:** 2026-12-09  
**Project:** GraphRAG for Scientific Literature  
**Status:** Core ingestion, graph, generation, evaluation, and browser paths verified; retrieval quality and metric reproducibility still have documented gaps.

## Executive summary

The SciSpacy model was installed with its compatible spaCy version in the
project's ignored `.venv`. Real `en_core_sci_sm` inference extracted entities
from the original 5,000-record corpus and those mentions were written into
Neo4j. The 200-article PMID benchmark graph was retained. The final live graph
contains 5,200 articles and matches every article and chunk ID in both source
corpora.

Neo4j vector search, shared-entity expansion, undirected GDS PageRank with
temporary-projection cleanup, Ollama generation, query decomposition, source
rendering, and the interactive Streamlit graph were exercised. The 10-question
answer comparison completed and is saved as JSON and CSV. A fresh 200-question
live retrieval comparison is saved separately from the preserved historical
evaluation file.

Graph expansion slightly lowers Recall@5 and MRR while slightly increasing
Recall@10. Corrected PageRank reranking lowers Recall@5 and MRR substantially
without changing the top-10 set. This is an observed quality regression, not a
reason to tune scores toward a target. The original 5,000 records still have
generated SHA fingerprints instead of verified PMIDs and blank title/date
metadata. SciSpacy's small model also assigns only the generic `ENTITY` label.

## Corpus and Neo4j verification

The database originally reported 200 articles and 2,262 chunks because it held
exactly the separate PMID-matched PubMedQA benchmark. Its 2,262 chunk IDs
matched `pubmedqa_200_semantic_chunks.jsonl` completely; none of the 5,000
original source article IDs was present. The original corpus already had
45,824 semantic chunks on disk. The graph builder had not been run against
`pubmed_5000.json` and `semantic_chunks.jsonl`.

The graph build was then run additively against those original files. The
existing benchmark was preserved, and all 5,000 source articles and 45,824
source chunks were added. Neo4j Community 5.26.4, APOC 5.26.5, and GDS 2.13.4
were available. Final database checks found:

| Measure | Live result |
|---|---:|
| `Article` nodes | 5,200 |
| `Chunk` nodes | 48,086 |
| `Entity` nodes | 73,877 |
| `HAS_CHUNK` relationships | 48,086 |
| `MENTIONS` relationships | 294,874 |
| `SEMANTIC_SIMILAR` relationships | 324 |
| Total relationships | 343,284 |
| Chunks with embeddings | 48,086 / 48,086 |
| Embedding dimensions | 384 for every chunk |
| Vector index | `chunk_embedding_index`, ONLINE, cosine |

All expected article and chunk IDs from the 5,000-record corpus and the
200-article benchmark were present, with no unexpected database article/chunk
IDs. Every chunk has one `HAS_CHUNK` relationship. Similarity edges have no
self-links and their values exceed 0.85.

### Genuine entity extraction

The install is `spacy==3.7.5` plus the `en_core_sci_sm` 0.5.4 model, whose
metadata requires spaCy `>=3.7.4,<3.8.0`. It was installed in `.venv` rather
than changing the shared system interpreter. `EntityExtractor` calls the
loaded model and now uses its batched `nlp.pipe` path for chunks; it has no
hardcoded entity list or fallback.

Fresh inference produced:

| Corpus | Chunks | Extracted mention rows | Distinct normalized entities |
|---|---:|---:|---:|
| PMID benchmark | 2,262 | 15,389 | 6,147 |
| Original 5,000 records | 45,824 | 279,485 | 67,730 new graph entities |

The 5,000-record corpus has generated `SHA:` identifiers, no PMID fields, and
blank titles/publication dates. The exact-ID benchmark is separately sourced
from PubMed EFetch and its 200 question/article pairs are verified by numeric
PMID. Graph ingestion is complete for both local corpora; PubMed identifier
provenance for the 5,000-record source cannot be established from its stored
fields.

## Retrieval, traversal, scoring, and GDS reranking

Live vector retrieval returned results from the 48,086-chunk vector index.
Depth-2 shared-`MENTIONS` traversal returned graph candidates and deduplicated
the initial vector results. Across the 200-question live run, graph expansion
contributed 122 graph-only top-10 result slots in aggregate.

A live test found the former GDS projection was directed Chunk→Entity. The
retrieved chunk nodes all received PageRank `0.15`, making centrality
ineffective. It has been changed to an undirected, high-degree-filtered
projection. The corrected GDS call returned varying centrality among returned
chunks for 199 of 200 question runs; a ten-candidate check produced nine
distinct scores. The one exception, question 176 (`PMID:18619710`), had four
centrality entries all equal to `0.961240468915`. Here “varying” means at
least two returned PageRank scores differ, not that output order changed. The
preserved `questions_with_varied_page_rank_in_results=200` artifact key counts
variation after absent returned scores are treated as zero; it is a different
measure. The temporary graph catalog was empty after projection cleanup.

The fresh generation-evaluation run exposed another edge case: if retrieved
chunks have no eligible `MENTIONS` edges after hub filtering, Neo4j returns a
projection row with a null graph name. The reranker now skips PageRank and
cleanup unless the expected temporary graph was actually created, and keeps
retrieval scores as the ordering signal for that case. The regression test and
live checks for both empty and populated projections pass.

The 200-question comparison uses the same PMID question set and gold semantic
chunk IDs. Results are macro averages of per-question metrics:

| Live 5,200-article retrieval mode | Recall@5 | Recall@10 | MRR |
|---|---:|---:|---:|
| Neo4j vector only, no GDS reranking | 0.3141 | 0.4170 | 0.9433 |
| Graph expansion, before GDS reranking | 0.3101 | 0.4240 | 0.9400 |
| Graph expansion, after GDS PageRank reranking | 0.2597 | 0.4240 | 0.7452 |

Expansion alone reduces Recall@5 by 0.0039 and MRR by 0.0033 while increasing
Recall@10 by 0.0071. After PageRank, Recall@10 is unchanged because reranking
only reorders the same top-10 candidate set, but Recall@5 falls by a further
0.0505 and MRR by a further 0.1948. The reranker's current combination is
`0.7 * combined retrieval score + 0.3 * PageRank normalized by the maximum`.
These results show that centrality is not currently a reliable relevance
signal for this benchmark. The implementation is verified; its retrieval
quality is not satisfactory.

The preserved `evaluation_results.json` reports a separate earlier benchmark
run over the 2,262 benchmark chunks only. Its values remain unchanged:

| Earlier 2,262-chunk run | Recall@5 | Recall@10 | MRR |
|---|---:|---:|---:|
| Semantic, no graph | 0.3958 | 0.5643 | 0.9913 |
| Semantic with graph expansion | 0.3938 | 0.5613 | 0.9858 |
| Sentence chunks | 0.7960 | 0.8732 | 0.9935 |
| Fixed chunks | 0.8292 | 0.8775 | 0.9917 |

The earlier semantic results and the fresh 5,200-article Neo4j results are not
directly comparable: the earlier local baseline searched 2,262 chunks, while
the fresh vector index searches all 48,086 chunks. The old evaluation JSON
was intentionally preserved.

### Fresh complete 200-question evaluation (156 preserved + 44 recovered)

A new timestamped report was written, without replacing historical results:

- `reports/evaluation/evaluation_results_pubmedqa_200_20261209T164230Z.json`
- independent verification:
  `reports/evaluation/evaluation_verification_pubmedqa_200_20261209T164230Z_original_venv.json`
- independent verification using system environment:
  `reports/evaluation/evaluation_verification_pubmedqa_200_20261209T164230Z.json`
- recovery scan/summary:
  `reports/compliance/recovery_summary_200_20261209T164230Z.json`
- source attribution:
  `reports/compliance/source_attribution_200_20261209T164230Z.json`

Dataset: `data/processed/pubmedqa_matched_by_pubid_200.json`, 200 verified
PMID/PubMedQA pairs, seed 42 benchmark construction; `questions_sha256 =
285e0789645ad56e3c7fdf9d998c096e2d9339004960f289a1eb276f59d6d182`.
Original dataset source `qiaojin/PubMedQA` `pqa_labeled`; abstracts from NCBI
PubMed EFetch; chunks `pubmedqa_200_*`, 100-token chunks; prompt version
`graphrag-answer-v1`. Model `qwen3:8b`; Ollama server `0.40.21`; model digest
`500a1f067a9f`; Qwen3 8.2B Q4_K_M; model `temperature=0.2`, `num_predict=512`;
`OLLAMA_TIMEOUT=300`; `OLLAMA_THINK` requested `false`. `top_k=5`,
`expand_graph=true`, graph depth 2; GDS scoring `0.7 retrieval + 0.3 PageRank`;
`retrieval_mode=graph_expanded`. Evaluation library versions are recorded in
`generation.run_metadata.library_versions`, including BERTScore `0.3.13`,
ROUGE-Score `0.1.2`, Sentence-Transformers `4.1.0`, Transformers `4.57.6`,
Torch `2.8.0+cpu`, Neo4j driver `6.4.1`, Ollama Python client `0.1.7` in the
original evaluation environment; Python 3.11.0; Neo4j 5.26.4; APOC 5.26.5;
GDS 2.13.4. The clean test separately used newer package versions. BERTScore
model `bert-base-uncased`; ROUGE-L uses `rouge_score` `rougeL` F1 with
`use_stemmer=false`. Failed-question records retain error messages; none were
present.

| Metric | Fresh result | Historical preserved result |
|---|---:|---:|
| ROUGE-L mean | **0.21431141023007352** | 0.17764353642306172 |
| BERTScore Precision | **0.681690474897623** | 0.7154704332351685 |
| BERTScore Recall | **0.499751370549202** | 0.4626599848270416 |
| BERTScore F1 | **0.5726103310286998** | 0.5599375367164612 |
| Questions evaluated | **200** | 200 |
| Failed questions | **0** | historical aggregate preserved; no per-question hypotheses |
| Empty generated answers | **0** | not available in historical aggregate |

Retrieval metrics in this complete output are the actual run metrics:
semantic `0.3957801663206073 / 0.5643110606713546 / 0.9913392857142856`;
sentence `0.7959841269841271 / 0.8731984126984128 / 0.9934999999999999`;
fixed `0.8292380952380951 / 0.8774583333333337 / 0.9916666666666667`;
Neo4j graph + GDS `0.2596906129001719 / 0.4240147654632949 /
0.7451865079365078`. The separate 5,200-article before/after-GDS comparison
remains in `graph_retrieval_comparison_200.json`.

**Recovery conditions.** The initial complete-200 run had 156 non-empty valid
answers and 44 empty answers; no failed records. The 156 valid originals were
preserved field-for-field, including question, reference, answer, retrieved
contexts, source IDs, and retrieved chunk IDs. Their `actual_think_applied` is
recorded as false because logs show the original Ollama 0.1.7 client could not
pass `think`; requested configuration alone is not claimed as actual applied
configuration. The original 44 were recovered individually, not by restarting
all 200. Recovered records used raw Ollama `/api/chat` `think=false`
(`actual_think_applied=true`). Root cause was Qwen3 thinking consuming
`num_predict` before answer content. We tested raw `think=false` on an original
empty case; it returned complete answer content with `thinking_length=0`.
Final output is therefore a complete recovered evaluation, not proof of a
uniform all-200 `think=false` regeneration. Aggregates are computed over all
200 actual saved answers.

**Independent verification.** `scripts/verify_generation_metrics.py` reloads
only saved per-question records. It recomputes per-question ROUGE-L and
BERTScore, aggregates, and discrepancies. Result: `questions_recomputed=200`,
`invalid_records=0`, `failed_questions=0`; aggregate ROUGE-L diff `0`;
BERTScore diffs `<=5.96e-8`; per-question ROUGE-L diff `0`; per-question
BERTScore diffs `<=5.96e-8`. Per-question output includes `reference_answer`
(`reference` retained), `generated_answer` (`answer` retained), original
PubMedQA `long_answer` references, retrieved contexts, `retrieved_chunk_ids`,
`source_chunk_ids`, `source_article_ids`, `generation_model`,
`generation_parameters`, `generation_status`, `error_message`, `rouge_l`,
`bert_score`, and `evaluation_metrics`.

**Source attribution.** Retrieved source article IDs match retrieved contexts
for 200/200; retrieved chunk IDs are present for 200/200; source article IDs
are present for 200/200; retrieved contexts are present for 200/200; references
match original dataset for 200/200. The matching PubMed source article was in
retrieved contexts for 193/200; generated answer contained the matching PMID
for 148/200; generated answer contained any retrieved source PMID for 153/200.
Source attribution outputs are intact; these stricter citation checks are not
claimed as 200/200.

### Metric implementation audit

- **Recall@k:** set intersection of unique retrieved chunk IDs in the first
  `k` rows divided by unique gold chunk IDs for the exact-matched source
  article. Recall@5 and Recall@10 are averaged per question.
- **MRR:** reciprocal rank of the first retrieved chunk whose ID belongs to
  the source article's gold chunk set. The production graph evaluation passes
  the top 10 results, so MRR is bounded to that list.
- **Why MRR is much higher than recall:** the 200 gold articles have an average
  of **11.31 semantic chunks** each (median 11, range 5–18). MRR needs only the
  first result to be from the matching article; recall counts the fraction of
  all 5–18 chunks retrieved. A first-hit result can therefore yield MRR near 1
  and modest Recall@5/10. This relevance rule is reproducible but broad: a
  chunk from the right article is treated as relevant even when it may not
  contain the answer.
- **ROUGE-L/BERTScore:** generation evaluation compares each generated answer
  with PubMedQA `long_answer`; ROUGE-L F1 is averaged per answer. BERTScore
  uses `bert-base-uncased` and reports mean precision, recall, and F1 over the
  pairs. The preserved 200-answer run reports ROUGE-L **0.1776** and
  BERTScore P/R/F1 **0.7155/0.4627/0.5599**. The report stores aggregate scores
  but not each hypothesis, so the exact historical BERTScore cannot be
  independently recomputed from that JSON alone. An earlier stopped attempt
  did not emit an output file and did not alter preserved results. The
  separate fresh complete-200 recovered run above reports ROUGE-L **0.2143**
  and BERTScore P/R/F1 **0.6817/0.4998/0.5726**, saves every hypothesis and
  reference plus retrieved evidence, and passed independent recalculation.
  The evaluation runner requires explicit `--questions` and `--output`, refuses
  overwrites without `--force`, rejects null/partial core metrics, writes
  atomically, supports checkpointed `--resume`, and saves per-question errors.

The metric helper tests cover partial/perfect recall, first-relevant-rank MRR,
ROUGE-L, and BERTScore result shape. Retrieval and generation scores should
not be interpreted as clinical correctness or medical advice.

## Ten-question graph/no-graph comparison

The script was updated to default to the exact-PMID 200-question file instead
of the empty legacy match file. It ran the first 10 verified questions with
Ollama `qwen3:8b`, using vector-only retrieval for the no-graph condition and
graph expansion plus GDS reranking for the graph condition. The output files
are:

- `reports/comparisons/graph_expansion_comparison.json`
- `reports/comparisons/graph_expansion_comparison.csv`

Verification found 10 JSON rows and 10 CSV rows; each condition has five
retrieved chunks and a generated answer for all 10 questions. Both conditions
retain source article/chunk lists for all 10. The answer text included at
least one source article ID in 10/10 no-graph answers and 9/10 graph answers.
Graph-only chunks entered the top five for 3/10 questions (3 additional chunks
in total). This is a small comparison, not a statistically powered quality
test.

## Query decomposition, generation, and Streamlit

A real PubMedQA question was sent through `answer_decomposed`. Ollama returned
four focused subquestions; each subquestion retrieved five evidence chunks,
and the final answer returned five source records with article and chunk IDs.
The answer included its source PMID.

The Streamlit app was started and checked in a browser. A submitted scientific
question completed the same answer/decomposition flow. The UI rendered:

- a generated answer and five source article/chunk citations;
- retrieved passages and their vector/graph scores;
- four expandable subquestions with evidence rows;
- an interactive Plotly knowledge graph containing the retrieved article,
  retrieved chunks, linked entity nodes, and relationship legend;
- live Neo4j statistics and vector-index state.

The graph visualizer now filters by retrieved chunk IDs instead of including
every chunk from each retrieved article. The local Streamlit process was
stopped after the browser verification.

## Tests and artifacts

- `python -m pytest -q`: **52 passed**, exit code 0.
- `python -m compileall -q app.py config src scripts tests`: passed.
- Protected evaluation smoke run: 2 questions completed, 0 failures, per-question
  records present, checkpoint removed after success.
- Real integrations exercised: SciSpacy inference, Neo4j vector index and
  counts, depth-2 graph retrieval, GDS PageRank and projection cleanup, Ollama
  generation, 200-question live retrieval, 10-question answer comparison, and
  the browser question-to-graph workflow. Empty and populated GDS projections
  were also exercised against live Neo4j.
- Fresh live retrieval metrics:
  `reports/evaluation/graph_retrieval_comparison_200.json`.
- Preserved earlier 200-question metrics and generation scores:
  `reports/evaluation/evaluation_results.json`.
- Fresh full generation reevaluation was completed as a recovered complete-200
  artifact: 156 valid originals retained + 44 empty outputs regenerated; 200
  non-empty answers; independent metric verification passed; no full historical
  report was overwritten.
- Separate Python 3.11.0 clean-room installation passed; see
  `reports/compliance/clean_installation_20261209.json`. Requirement
  `bert-score>=0.7` was corrected to `bert-score>=0.3.13`. `pip check`,
  compilation, 52 tests, SciSpacy, configuration/data checks, CLI checks, and
  Streamlit HTTP 200 startup passed; original `.venv` was not modified.

## Assignment compliance checklist

| # | Requirement | Status | Evidence / remaining limitation |
|---|---|---|---|
| 1 | Install `en_core_sci_sm` and perform genuine scientific entity extraction | **PASS** | Compatible model installed; 45,824 chunks processed using batched model inference. Labels are generic `ENTITY`. |
| 2 | Determine whether 5,000 selected records were processed into Neo4j | **PASS** | They were not in the original 200-article graph; they are now all present alongside the retained 200-article benchmark. Original dataset IDs are SHA fingerprints. |
| 3 | Verify entity and required relationship counts | **PASS** | Live counts, 384D embeddings, vector index, complete IDs, no self-links, and >0.85 similarity threshold verified. |
| 4 | Explain graph expansion's performance against semantic retrieval | **PARTIAL** | Traversal, deduplication, score, and PageRank effects measured. Graph metrics remain worse on Recall@5/MRR; PageRank notably harms MRR. |
| 5 | Audit Recall@5/10, MRR, and BERTScore; explain high MRR | **PASS** | Implementations, relevance definition, and MRR explanation verified; fresh 200 per-question BERTScore/ROUGE-L independently recomputed. Historical aggregate BERTScore remains non-recomputable because historical hypotheses were not persisted. |
| 6 | Verify 10-question graph/no-graph comparison | **PASS** | 10 real question/answer pairs written to JSON and CSV, with source chunk lists. |
| 7 | Verify query decomposition and actual Neo4j GDS reranking | **PASS** | Real four-subquestion Ollama flow; live GDS PageRank scores vary, temporary projections are dropped, and empty eligible subgraphs safely skip PageRank. |
| 8 | Verify Streamlit workflow, citations, and interactive graph | **PASS** | Browser-submitted question rendered answer, sources, decomposed evidence, and interactive Plotly graph. |
| 9 | Update final evaluation report and README with actual results and limitations | **PASS** | This report and README record live counts, comparisons, score regressions, and dataset/model limitations. |

**Overall:** not declared fully complete. Item 4 remains partial because
observed graph expansion/PageRank quality is worse than vector-only on key
metrics. Historical BERTScore cannot be independently reproduced without its
historical hypotheses, but the separate fresh complete-200 report can. Other
documented dataset, provenance, source-attribution, reproducibility, and
clean-install scope limitations remain.
