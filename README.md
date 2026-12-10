# GraphRAG for Scientific Literature

A Python application for retrieving evidence from scientific abstracts using
dense embeddings, a Neo4j knowledge graph, entity-based graph expansion, and
LLM-generated answers.

> **Verified local setup (2026-12-10):** the graph was incrementally extended
> with a newly acquired 5,000-record NCBI PubMed corpus, including all 200
> PubMedQA benchmark PMIDs. Current Neo4j counts after the update are 10,000
> Articles, 100,089 Chunks, 149,417 Entities, 799,804 relationships, and an
> online 384-dimensional cosine vector index. The old SHA-based corpus and
> its nodes remain preserved. See the dated completion audit for the current
> generation and UI verification state.
>
> **Submission package:** the clean package deliberately excludes `.env`,
> the local `.neo4j/` database, `.venv/`, logs, caches, and agent tooling. It
> includes `.env.example` with placeholders only. See
> [Reproducibility](#reproducibility) before running the project on another
> machine.

## Architecture

```mermaid
flowchart TD
    A[Scientific abstracts] --> B[Preprocessing]
    B --> C[Fixed / sentence / semantic chunks]
    C --> D[all-MiniLM-L6-v2 embeddings]
    D --> E[Neo4j graph and vector index]
    E --> F[Vector retrieval]
    F --> G[Entity graph expansion]
    G --> H[GDS graph reranking]
    H --> I[OpenAI or Ollama generation]
    I --> J[Streamlit research workspace]
    J --> K[Bounded Neo4j subgraph]
    K --> L[Three.js WebGL 3D graph]
    K[PubMedQA questions with pubid] --> L[Exact PMID matching]
    L --> M[Retrieval and answer evaluation]
```

## Dataset provenance and matching

The target Hugging Face repository `alexaapo/scientific_papers` returned HTTP
401 on a fresh request. The verified fallback uses official NCBI PubMed
E-utilities. The reproducible acquisition script searched
`hasabstract[filter] AND 2010:2025[dp]`, seeded selection with `42`, fetched
batched records, required valid numeric PMIDs and non-empty abstracts, and
included all 200 PubMedQA benchmark PMIDs. It wrote 5,000 unique records to
`data/raw/pubmed_5000_verified.json` and
`data/processed/pubmed_5000_verified.json`; all 5,000 had a title and
publication date in this retrieval. Per-record source and retrieval timestamp
are stored. The acquisition details are in
`reports/compliance/pubmed_5000_provenance.json`.

- The requested `alexaapo/scientific_papers` API endpoint returned HTTP 401
  (`Invalid username or password`) in the audited environment. Its availability
  and `pubmed` configuration therefore could not be verified anonymously.
- The public `armanc/scientific_papers` repository does expose a `pubmed`
  configuration, but its `article`, `abstract`, and `section_names` features
  contain no PubMed identifier.
- The existing 5,000-record local corpus came from the public
  `ronitHF/pubmed-10k` subset of the scientific-papers dataset. Its records
  contain article text but the persisted `SHA:` values are content
  fingerprints, not PubMed identifiers; titles and publication dates are empty
  in the local sample.
- That legacy corpus is retained unchanged for historical reproducibility; it
  is not used as the verified PubMed corpus.
- `qiaojin/PubMedQA`, configuration `pqa_labeled`, is public and exposes 1,000
  rows with `pubid`, `question`, `context`, `long_answer`, and `final_decision`.
- The legacy SHA based artifacts remain unchanged for historical context. The
  current benchmark at `data/processed/pubmedqa_matched_by_pubid_200.json`
  contains exactly 200 genuine PubMedQA records matched to numeric PubMed
  PMIDs, all included in the verified 5,000 article corpus.

Use the verified acquisition script for the real PubMed corpus. It refuses to
overwrite verified outputs:

```powershell
python scripts/acquire_pubmed_5000.py
```

For a benchmark with verified identifiers, use the separate PubMedQA corpus
preparation command. It fetches labeled questions from
`qiaojin/PubMedQA` (`pqa_labeled`) and abstracts from NCBI PubMed EFetch, joins
only on the returned numeric PMID, and writes separate files. It does not
replace the original 5,000-record corpus or legacy match file:

```powershell
python scripts/prepare_pubmedqa_corpus.py --sample-size 200 --seed 42
python scripts/run_chunking.py --input data/raw/pubmedqa_articles_200.json --output-prefix pubmedqa_200
```

The resulting `data/processed/pubmedqa_matched_by_pubid_200.json` contains
only verified PMID/question pairs; the script stops with an error instead of
writing a partial set when the requested count cannot be verified.

## Chunking and embeddings

`scripts/run_chunking.py` writes:

- `data/chunks/fixed_chunks.jsonl` — non-overlapping chunks capped at 100
  tokens from `sentence-transformers/all-MiniLM-L6-v2`'s WordPiece tokenizer;
  source text is preserved exactly.
- `data/chunks/sentence_chunks.jsonl` — sentence-boundary grouping capped at
  100 tokens. An overlong sentence is split only when it cannot fit whole.
- `data/chunks/semantic_chunks.jsonl` — sentence embeddings clustered with
  agglomerative cosine-distance clustering independently per article, then
  split to the same token cap.

The tokenizer is loaded from the cached MiniLM model when available. For an
offline clean install, pre-download `sentence-transformers/all-MiniLM-L6-v2`
before running chunking. Each chunk includes `article_id`, `chunk_id`, `text`, and `strategy`, plus token and clustering metadata.
The current `pubmed_verified` outputs are 19,298 fixed, 22,661 sentence, and
52,003 semantic chunks. Sentence-index coverage passed for all 5,000 articles
for sentence and semantic strategies. Full-corpus token-size/cluster statistics
and an explicitly stratified 800-point Plotly sample are saved under
`reports/comparisons/pubmed_verified_*`.

The embedding model is `sentence-transformers/all-MiniLM-L6-v2` (384
dimensions). It is cached locally when available; the graph builder re-embeds
chunks before insertion.

## Research workspace and 3D graph

Run the interactive application from the project root:

```powershell
streamlit run app.py
```

The workspace provides research, knowledge graph, evaluation, dataset,
runtime-status, and settings pages. A query returns answer, source, and
retrieval views; PMID references are checked against the retrieved passages.
The source collection and live Neo4j Article-node count are shown separately.

The graph tab uses the real retrieved chunk neighborhood from Neo4j. A
read-only query includes the matching articles, their chunks, connected
entities, and qualifying semantic-similarity neighbors. It caps the graph at
150 nodes and 300 relationships before sending it to the browser. The bundled
`3d-force-graph` 1.80.3 renderer uses Three.js/WebGL, initial 3D coordinates,
node/edge colors, filters, search, camera controls, fullscreen, and a node
details panel. The vendored library and its license are in
`src/visualization/vendor/`; it does not require a graph-renderer CDN.
Accessible graph record tables remain available below the visualization.

The Evaluation page reads saved benchmark artifacts and does not run an
evaluation. Saved generation metrics are ROUGE-L 0.1987 and BERTScore P/R/F1
0.7134 / 0.4963 / 0.5825. The live comparison records a small graph-expansion
gain and a PageRank drop in Recall@5 and MRR; PageRank is off by default.

The browser review attempt for this polish was blocked by local networking:
the Streamlit server announced its port, but both the embedded and installed
browser timed out, and an HTTP probe from the project shell could not connect.
The app was compiled and the test suite passed, but a rendered-browser QA pass
is not claimed. See
`reports/compliance/FINAL_UI_AND_PRODUCT_QUALITY_AUDIT.md` for the detailed
scope and limitation.

## Neo4j graph

The intended graph schema is:

```text
(:Article {article_id, pmid, title, pub_date})
(:Chunk {chunk_id, article_id, text, embedding})
(:Entity {name, normalized_name, type})
(:Article)-[:HAS_CHUNK]->(:Chunk)
(:Chunk)-[:MENTIONS]->(:Entity)
(:Chunk)-[:SEMANTIC_SIMILAR {similarity}]->(:Chunk)
```

`src/graph/neo4j_manager.py` creates uniqueness constraints and a 384-dimension
cosine vector index using Neo4j 5 syntax. Chunk writes also create `HAS_CHUNK`
relationships. The graph builder uses batched Cypher `UNWIND` writes. The prior
graph contained 5,200 articles, 48,086 chunks, 73,877 entities, and 343,284
relationships. The verified 5,000-article PubMed corpus was added
incrementally. Current totals are 10,000 Articles, 100,089 Chunks, 149,417
Entities, and 799,804 relationships. All chunks have a 384D embedding and the
vector index is `ONLINE`. Relationship counts are 100,089 `HAS_CHUNK`, 697,370
`MENTIONS`, and 2,345 `SEMANTIC_SIMILAR`; the stored similarities exceed 0.85.

The graph build is additive and uses `MERGE`; prior database data was retained
while the verified corpus was added. Entity mentions are
produced by actual `en_core_sci_sm` inference, not a hardcoded entity list.
That model emits generic `ENTITY` labels. The official BC5CDR model adds
evidence-based `DISEASE` and `CHEMICAL` types; the graph currently has 6,100
disease and 3,229 chemical entities. Unsupported concepts stay generic.
Download it with `python scripts/download_biomedical_ner.py`, then
run `python scripts/enrich_biomedical_entities.py --chunks data/chunks/pubmed_verified_semantic_chunks.jsonl`
to add its typed predictions incrementally. Graph expansion and PageRank
projection omit entities linked to more than five chunks to limit high-degree
hubs.

Configuration is read from `.env` (copy `.env.example` and fill in real values):

```dotenv
NEO4J_URI=bolt://localhost:7687
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=...
NEO4J_DATABASE=neo4j
```

Never commit `.env` or credentials.

## Retrieval, generation, and application

`Retriever.retrieve(query, top_k=5, expand_graph=True)` embeds a question,
searches the Neo4j vector index, and expands up to two hops through shared
`MENTIONS` entities. Results contain chunk/article IDs, text, vector similarity,
graph distance, connected entities, and a combined relevance score.

`GraphReranker` uses a temporary undirected GDS projection of retrieved chunks
and their mentioned entities, computes PageRank, blends max-normalized
centrality with retrieval relevance, and drops the projection. The projection
was corrected after a live test showed that the previous directed
Chunk-to-Entity projection assigned identical PageRank to every retrieved
chunk. The no-graph comparison bypasses GDS reranking, so its baseline is
vector-only. If a candidate set has no eligible mention edges after hub
filtering, the reranker skips PageRank and preserves retrieval-score ordering
instead of calling GDS with a nonexistent projection.

`LLMGenerator` supports OpenAI and local Ollama. OpenAI requires
`OPENAI_API_KEY`; Ollama requires a reachable local Ollama service and model.
Ollama requests use `OLLAMA_TIMEOUT` (default 300 s), `OLLAMA_NUM_PREDICT`
(default 512), and optional `OLLAMA_THINK`; if the installed Ollama client does
not support the `think` argument, the generator retries without it. Answers are
prompted to cite article IDs, disclose insufficient evidence, and avoid medical
advice. TGI is not currently implemented.

Run the app with:

```powershell
streamlit run app.py
```

The app loads model/provider resources only after a question is submitted. It
shows generated answers, sources, retrieved chunks, per-subquestion evidence,
system status, and a self-contained Plotly graph visualization.

## Evaluation

`scripts/run_evaluation.py` calculates Recall@5, Recall@10, and MRR using
chunk-level relevance: a retrieved chunk is relevant when its `chunk_id` is one
of the gold article's chunks. The comparison includes fixed, sentence, and
semantic chunking; graph-expanded semantic retrieval requires Neo4j. The
preserved 200-question report and a fresh live Neo4j comparison are documented
in the [final evaluation report](reports/evaluation/final_evaluation_report.md).

ROUGE-L and BERTScore helpers and a generation-evaluation path are implemented.
The runner generates answers only when verified matches, Neo4j, and the
configured LLM are available. It refuses to write a report when the question
file is empty or unusable, when a core retrieval or generation metric is
missing, or when BERTScore fails. This prevents accidental null-metric reports
and protects the preserved historical results.

Both `--questions` and `--output` are required. The runner refuses to overwrite
an existing output unless `--force` is passed. Long generation runs save a
checkpoint every `--checkpoint-every` questions (default 5) to
`<output>.checkpoint.json`; use `--resume` to continue after an interruption.
The checkpoint stores a hash of the selected questions, so a stale checkpoint
cannot be mixed with a different benchmark.

`scripts/run_pipeline.py` writes JSON and CSV for a 10-question retrieval and
answer comparison, including the retrieved source chunks and graph-added
chunks. It defaults to the exact-PMID 200-question benchmark:

```powershell
python scripts/run_pipeline.py --questions data/processed/pubmedqa_matched_by_pubid_200.json
```

The verified 10-question run wrote
`reports/comparisons/graph_expansion_comparison.json` and `.csv`. It requires
Neo4j/GDS and a configured LLM. All 10 no-graph answers and 9/10 graph answers
included an inline source PMID; both conditions retain source chunk lists for
all questions. Graph-only chunks entered the top five for 3/10 questions.
`notebooks/evaluation.ipynb` is a notebook entry point for the evaluation
module.

Run the curated benchmark without replacing the prior evaluation report:

```powershell
$env:LLM_PROVIDER = "ollama"
$env:OLLAMA_MODEL = "qwen3:8b"
python scripts/run_evaluation.py `
  --questions data/processed/pubmedqa_matched_by_pubid_200.json `
  --chunk-prefix pubmedqa_200 `
  --output reports/evaluation/evaluation_results_pubmedqa_200.json `
  --checkpoint reports/evaluation/evaluation_results_pubmedqa_200.json.checkpoint.json
```

If the run is interrupted, continue it with the same questions and checkpoint:

```powershell
python scripts/run_evaluation.py `
  --questions data/processed/pubmedqa_matched_by_pubid_200.json `
  --chunk-prefix pubmedqa_200 `
  --output reports/evaluation/evaluation_results_pubmedqa_200.json `
  --checkpoint reports/evaluation/evaluation_results_pubmedqa_200.json.checkpoint.json `
  --resume
```

`reports/evaluation/evaluation_results.json` is a preserved historical artifact.
Do not overwrite it with a short smoke run; choose a distinct `--output`.

The fresh 200-question graph comparison uses one live 100,089-chunk Neo4j
index and one question set for all three conditions. Recall@5/Recall@10/MRR is
**0.1910/0.3150/0.7501** for vector-only retrieval,
**0.1983/0.3288/0.7693** with depth-2 entity expansion, and
**0.1800/0.3288/0.6074** after PageRank reranking. Graph expansion helps these
metrics slightly; PageRank keeps the same top-10 candidate set but lowers
Recall@5 and MRR. The results and per-question outputs are saved in
[`current_graph_retrieval_comparison_200_20261210.json`](reports/evaluation/current_graph_retrieval_comparison_200_20261210.json).

A separate, new **uniform** Qwen3 run generated all 200 answers with the same
`qwen3:8b`, temperature `0.2`, `num_predict=512`, raw Ollama `think=false`,
prompt, top-five graph retrieval, and depth-two expansion settings. It produced
200 non-empty answers with zero failures. ROUGE-L is **0.1986594**; BERTScore
Precision/Recall/F1 is **0.7133515 / 0.4962782 / 0.5824800**. The independent
verification reproduced ROUGE-L exactly and BERTScore within `2.98e-8` per
question. See the [uniform results](reports/evaluation/uniform_generation_pubmed_verified_20261210.json),
[independent metric verification](reports/evaluation/uniform_generation_pubmed_verified_20261210_verification.json),
[citation-source audit](reports/compliance/source_attribution_uniform_20261210.json),
and [current evaluation report](reports/evaluation/final_evaluation_report_20261210.md).

The citation audit found 182 answers with at least one PMID citation; 178 had
only citations present in their retrieved sources. Eighteen answers had no
detected PMID citation, and four contained unsupported PMID citations. These
LLM citation errors are flagged in the audit and are not represented as valid.
The older mixed 156-preserved/44-recovered evaluation remains available as a
historical artifact, but it is not used as the uniform experiment.

## Setup and commands

### Fresh install (from GitHub)

```powershell
git clone https://github.com/Harsh280705/GraphRAG.git
cd GraphRAG
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env: set NEO4J_PASSWORD and confirm OLLAMA_MODEL / OLLAMA_BASE_URL
```

Excluded from Git (local-only / sensitive / large): `.env` credentials, `.venv/`, `.neo4j/` database, `logs/`, `models/` (download with `python scripts/download_biomedical_ner.py`), `data/.evaluation_cache/`, submission ZIPs, and the large raw dump `data/raw/pubmed_5000.json`. The verified corpus/chunks used by the app are included under `data/raw/pubmed_5000_verified.json`, `data/processed/`, and `data/chunks/`.

### Prerequisites

- Python 3.11+ (the audited environment used Python 3.11.0 on Windows).
- Neo4j 5.26.4 Community with APOC 5.26.5 and Graph Data Science 2.13.4.
  Enable the procedures in `neo4j.conf`:

  ```text
  dbms.security.procedures.unrestricted=apoc.*,gds.*
  dbms.security.procedures.allowlist=apoc.*,gds.*
  ```

  The submission package does not include the local `.neo4j/` database. Start
  a fresh Neo4j instance and rebuild the graph, or reuse an existing database
  that has the same schema and vector index.
- Ollama with `qwen3:8b` for generation. `nomic-embed-text` can be installed
  locally, but its 768D vectors are not wired into the existing 384D graph
  index; the app currently uses MiniLM for both indexing and queries:

  ```powershell
  ollama serve
  ollama pull qwen3:8b
  ollama pull nomic-embed-text
  ```

- OpenAI is optional. Set `LLM_PROVIDER=openai` and `OPENAI_API_KEY` only if you
  intentionally use that provider.

### Install

The requirements file pins spaCy below 3.8 and installs the compatible SciSpacy
model package directly. `py` is not required; this repository was audited with
`python` on `PATH`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -c "import spacy; spacy.load('en_core_sci_sm'); print('SciSpacy model OK')"
```

If PowerShell blocks activation, call the environment's interpreter directly,
for example `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
The original `.venv` had `include-system-site-packages = true`, which produced
`pip check` conflicts. Use a clean virtual environment for a reproducible
install.

A separate Python 3.11 clean environment was created without modifying the
original `.venv`. On the tested Windows machine, dependency installation,
`pip check`, `compileall`, the original 56 tests (58 including the UI polish regression tests), SciSpacy, configuration/data discovery,
CLI checks, and Streamlit startup passed. A dependency issue was corrected in `requirements.txt`: the
package is `bert-score`, whose current version line is `0.3.x`, so
`bert-score>=0.3.13` replaces the invalid `bert-score>=0.7`. External Neo4j
(with APOC/GDS), Ollama, `qwen3:8b`, `nomic-embed-text`, and any chosen
OpenAI credentials remain separately required.

Copy `.env.example` to `.env` and replace the placeholders. Never commit `.env`.

### Run project commands from the project root

```powershell
python scripts/acquire_pubmed_5000.py
python scripts/prepare_pubmedqa_corpus.py --sample-size 200 --seed 42
python scripts/run_chunking.py `
  --input data/processed/pubmed_5000_verified.json `
  --output-prefix pubmed_verified
python scripts/build_graph.py `
  --articles data/processed/pubmed_5000_verified.json `
  --chunks data/chunks/pubmed_verified_semantic_chunks.jsonl
python scripts/download_biomedical_ner.py
python scripts/enrich_biomedical_entities.py `
  --chunks data/chunks/pubmed_verified_semantic_chunks.jsonl
python scripts/run_evaluation.py --help
python scripts/compare_current_graph_retrieval.py --help
python -m pytest -q
streamlit run app.py
```

The acquisition script refuses to overwrite verified outputs. The final
submission already includes the verified dataset and chunk files; omit the
acquisition and chunk generation steps when you intend to use those bundled
inputs unchanged. Graph construction is additive and safe to rerun for the
same IDs, though it re-embeds chunks and adds no replacement or destructive
operations.

## Key learnings

- Provenance checks precede evaluation. The legacy SHA corpus is retained,
  while the verified NCBI corpus has 5,000 numeric PMIDs and supplies all 200
  exact PubMedQA matches.
- Sentence and semantic chunking now have full-corpus sentence-index coverage
  checks; semantic cluster IDs are globally unique, while cluster labels remain
  article-local groups rather than global biomedical classes.
- Graph expansion adds candidates, but on this benchmark it reduces Recall@5
  and MRR; GDS PageRank further harms key metrics and is not a justified
  quality improvement.
- Source outputs are complete, but generated answers do not always cite the
  matching PMID; measured citation rates are reported rather than inferred.
- Qwen3 thinking can consume the output allowance before answer content.
  The current uniform run uses the raw Ollama `/api/chat` request to send
  `think: false` explicitly because the installed client cannot forward it.
- Checkpointed evaluation and independent recalculation are essential. The
  fresh saved answers reproduce ROUGE-L/BERTScore; historical aggregate-only
  results cannot.
- Requirements and isolated clean-environment testing catch real packaging
  bugs; the original `.venv` was preserved and not used to hide dependency
  issues with a misleading `pip check`.

## Reproducibility

The clean submission package includes the source, tests, configuration,
notebooks, required reports, and the 200-question benchmark inputs. It does not
include the `.env` file, the neo4j database, the virtual environment, logs, or
caches.

Regenerate the benchmark inputs with the documented seeds:

```powershell
python scripts/prepare_pubmedqa_corpus.py --sample-size 200 --seed 42
python scripts/run_chunking.py `
  --input data/raw/pubmedqa_articles_200.json `
  --output-prefix pubmedqa_200
```

Rebuild the graph, then run the protected evaluation with an explicit output
path:

```powershell
python scripts/build_graph.py `
  --articles data/raw/pubmedqa_articles_200.json `
  --chunks data/chunks/pubmedqa_200_semantic_chunks.jsonl
python scripts/run_evaluation.py `
  --questions data/processed/pubmedqa_matched_by_pubid_200.json `
  --chunk-prefix pubmedqa_200 `
  --output reports/evaluation/evaluation_results_pubmedqa_200.json
```

Recorded results in this repository:

- Historical preserved generation metrics: ROUGE-L
  `0.17764353642306172`; BERTScore precision/recall/F1
  `0.7154704332351685 / 0.4626599848270416 / 0.5599375367164612`.
- Reproduced retrieval metrics: semantic Recall@5/10/MRR
  `0.3957801663206073 / 0.5643110606713546 / 0.9913392857142856`;
  sentence `0.7959841269841271 / 0.8731984126984128 / 0.9934999999999999`;
  fixed `0.8292380952380951 / 0.8774583333333337 / 0.9916666666666667`.
- Fresh 5,200-article graph comparison: Neo4j vector-only
  `0.31407883986928087 / 0.41695576196679135 / 0.9433333333333335`; graph
  expansion before GDS `0.31014660543704653 / 0.4240147654632949 / 0.94`;
  after GDS reranking
  `0.2596906129001719 / 0.4240147654632949 / 0.7451865079365078`.
- PageRank varying: 199/200 questions had at least two distinct PageRank
  scores among returned centrality entries. Question 176
  (`PMID:18619710`) had four centrality entries all equal to
  `0.961240468915`. This measures score variation, not whether output order
  changed.
- Fresh complete 200-answer evaluation (156 preserved + 44 recovered): ROUGE-L
  `0.21431141023007352`; BERTScore `0.681690474897623 /
  0.499751370549202 / 0.5726103310286998`; per-question references, generated
  answers, retrieved contexts, source IDs, model/generation settings, metrics,
  and failure status saved; independent metric verification passed.

The historical 200-answer generation run did not persist per-question
hypotheses, so its ROUGE-L/BERTScore values cannot be recomputed exactly
without rerunning generation. The separate fresh complete run does persist
them and can be rechecked with `scripts/verify_generation_metrics.py`.
Retrieval metrics and the fresh graph comparison were reproduced exactly. See
[fresh evaluation](reports/evaluation/evaluation_results_pubmedqa_200_20261209T164230Z.json),
[independent verification](reports/evaluation/evaluation_verification_pubmedqa_200_20261209T164230Z_original_venv.json),
[recovery summary](reports/compliance/recovery_summary_200_20261209T164230Z.json),
[final evaluation report](reports/evaluation/final_evaluation_report.md), and
[final submission checklist](reports/compliance/FINAL_SUBMISSION_CHECKLIST.md).

## Limitations and next steps

1. The original 5,000-record SHA corpus remains in the project and graph for
   historical comparison. The verified NCBI PubMed corpus now provides 5,000
   traceable PMIDs and includes all 200 benchmark articles.
2. `en_core_sci_sm` predictions remain generic `ENTITY`. The optional official
   BC5CDR model supplies actual `DISEASE` and `CHEMICAL` labels; genes, proteins,
   and other unsupported classes remain generic unless a compatible typed model
   is installed. Model version and enrichment counts are recorded in compliance
   reports.
3. The retrieval relevance rule treats every chunk in the source article as
   relevant. MRR can therefore be high even when the first chunk does not
   contain answer-bearing evidence; Recall@k measures the fraction of all gold
   article chunks retrieved.
4. Historical experiments show graph expansion and PageRank can reduce Recall@5
   and MRR. Those negative results are preserved rather than score-tuned.
5. The verified corpus and chunks are included in the current submission;
   Neo4j's database files are excluded. A clean installation must set up
   Neo4j/APOC/GDS and run the graph builder before graph retrieval works.
6. Ollama uses `qwen3:8b` for answers. MiniLM supplies the existing 384-dimensional
   vector index; `nomic-embed-text` is installed in Ollama but is not substituted
   into the 384-dimensional graph index. This keeps vector and query embeddings
   dimensionally consistent.
