# Data and provenance

## Verified corpus (included in current submission)

- `raw/pubmed_5000_verified.json` and `processed/pubmed_5000_verified.json` contain the same 5,000 NCBI PubMed records with numeric PMID, traceable article ID, title, abstract, publication date, source, and retrieval timestamp.
- `processed/pubmedqa_matched_by_pubid_200.json` contains the 200 PubMedQA `pqa_labeled` questions matched by exact numeric PMID. All 200 source PMIDs appear in the verified corpus.
- `chunks/pubmed_verified_fixed_chunks.jsonl`: 19,298 chunks.
- `chunks/pubmed_verified_sentence_chunks.jsonl`: 22,661 chunks.
- `chunks/pubmed_verified_semantic_chunks.jsonl`: 52,003 chunks using article-qualified global cluster and chunk IDs.

The source query, seed (`42`), fetch count, timestamp, and metadata completeness are recorded in `reports/compliance/pubmed_5000_provenance.json`. NCBI ESearch used `hasabstract[filter] AND 2010:2025[dp]`; required benchmark PMIDs were included before seeded sampling of additional PMIDs. NCBI EFetch was used in batches with retries and rate limiting. `scripts/acquire_pubmed_5000.py` refuses to overwrite its outputs.

## Historical data retained

- `raw/pubmed_5000.json` is the legacy 5,000-record `ronitHF/pubmed-10k` sample. Its SHA fingerprints are not PubMed IDs. It remains for historical graph/retrieval comparisons and must not be presented as the verified corpus.
- `processed/pubmedqa_matched.json` is an invalid legacy text-overlap match; do not use it as ground truth.
- `processed/pubmedqa_matched_by_pubid.json` is an empty exact-ID match file against the old SHA corpus; it is historical only.
- `raw/pubmedqa_articles_200.json` and the `pubmedqa_200_*` chunk files are the original benchmark-specific records, retained without replacement.

The local Neo4j database is excluded from the clean package. Rebuild or restore it separately using the packaged verified corpus and instructions in the README.
