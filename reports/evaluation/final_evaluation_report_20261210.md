# GraphRAG Evaluation Report — 2026-12-10

## Run and data

The evaluation used 200 PubMedQA `pqa_labeled` questions joined to PubMed
articles by exact numeric PMID (question-file SHA-256:
`285e0789645ad56e3c7fdf9d998c096e2d9339004960f289a1eb276f59d6d182`). The
verified source corpus has 5,000 unique PubMed articles and contains all 200
benchmark PMIDs. The live additive Neo4j graph also retains its earlier data;
at evaluation time it contained 10,000 Article nodes, 100,089 Chunk nodes,
149,417 Entity nodes, 799,804 relationships, 100,089 384-dimensional chunk
embeddings, and an ONLINE cosine vector index.

All retrieval metrics use article-level relevance expressed as the set of
semantic chunks belonging to the question's PMID-matched article. Recall@k is
the fraction of that article's chunks found in the first k results; MRR uses
the first retrieved chunk from that set. This measure does not establish that
a chunk contains answer-bearing evidence and can yield high MRR when the first
chunk is not the most relevant passage.

## Chunking retrieval comparison

The three local retrieval strategies used the same MiniLM embedding model and
the same 200 questions. Each strategy searched its own verified corpus chunk
file.

| Strategy | Recall@5 | Recall@10 | MRR |
|---|---:|---:|---:|
| Fixed token | 0.7093 | 0.7724 | 0.9736 |
| Sentence boundary | 0.6744 | 0.7548 | 0.9830 |
| Semantic | 0.3281 | 0.4346 | 0.9708 |

Fixed token chunking has the highest recall in this setup. The ranking is an
observed benchmark result, not a target used to tune chunking. Local chunking
comparisons and Neo4j retrieval use different candidate pools and should not
be interpreted as a direct apples-to-apples score comparison.

## Live graph retrieval comparison

The separately recorded same-graph comparison uses the current 100,089-chunk
Neo4j vector index, `top_k=10`, the same gold chunk definition, and the same
200 questions for all three conditions.

| Retrieval condition | Recall@5 | Recall@10 | MRR |
|---|---:|---:|---:|
| Neo4j vector only | 0.1910 | 0.3150 | 0.7501 |
| Shared-entity expansion, depth 2 | 0.1983 | 0.3288 | 0.7693 |
| Graph expansion + GDS PageRank | 0.1800 | 0.3288 | 0.6074 |

Graph expansion improved Recall@5, Recall@10, and MRR in this run. PageRank
reranking retained the same top-10 candidate set but lowered Recall@5 and MRR;
the measured centrality blend is therefore not a relevance improvement here.
Temporary GDS projections were checked after the run and none remained.

## Uniform answer-generation run

All 200 answers in
`uniform_generation_pubmed_verified_20261210.json` were generated in one new
run with `qwen3:8b`, temperature `0.2`, `num_predict=512`, explicit boolean
`think=false` in the raw Ollama `/api/chat` payload, a 300-second request
timeout, prompt version `graphrag-answer-v1`, graph expansion to depth 2,
`top_k=5`, and the same generation/retrieval code for every question.
Checkpointing occurred after every question. The run completed with 200
non-empty answers and zero failed questions. The report retains each question,
reference, answer, retrieved passage text, source article/chunk IDs, scores,
generation settings, and per-question metrics.

| Generation metric | Mean |
|---|---:|
| ROUGE-L F1 | 0.1986594 |
| BERTScore precision | 0.7133515 |
| BERTScore recall | 0.4962782 |
| BERTScore F1 | 0.5824800 |

The independent recalculation in
`uniform_generation_pubmed_verified_20261210_verification.json` reproduced
ROUGE-L exactly and BERTScore within `2.98e-8` maximum per-question absolute
difference. All 200 records were valid; no metric discrepancies were found
beyond floating-point variation.

The citation audit found at least one PMID citation in 182 answers. In 178
answers, every detected PMID citation was among that answer's retrieved
sources. Four answers contain one or more unsupported PMID citations, and 18
answers contain no detected PMID citation. Those model-generated citation
errors are recorded in
`../compliance/source_attribution_uniform_20261210.json`; they are disclosed
and not presented as verified citations.

## Runtime and implementation limits

The run used Neo4j 5.26.4 Community, APOC 5.26.5, GDS 2.13.4, Ollama with
`qwen3:8b`, and the MiniLM 384-dimensional embedding model. `nomic-embed-text`
is installed locally, but its 768-dimensional vectors are not substituted into
the existing 384-dimensional graph index. Only BC5CDR's supported CHEMICAL and
DISEASE categories were added as typed entities; unsupported types remain
`ENTITY`. BERTScore uses `bert-base-uncased`; ROUGE-L uses `rouge-score`'s
`rougeL` F1 without stemming.
