"""Tests for the fixed, sentence-boundary and semantic chunkers."""

import pytest

from config.settings import ChunkingConfig
from src.ingestion.chunker import (
    FixedTokenChunker,
    SemanticChunker,
    SentenceBoundaryChunker,
    count_tokens,
)


def make_article(article_id="PMID:1", abstract="This study shows a positive association between obesity and insulin resistance in adults."):
    return {"article_id": article_id, "title": "Study title", "pub_date": "2020", "abstract": abstract}


def test_fixed_token_chunker_respects_limit():
    chunker = FixedTokenChunker(chunk_size=10)
    chunks = chunker.chunk(make_article())
    assert len(chunks) > 0
    for chunk in chunks:
        assert chunk["token_count"] <= 10
    assert chunks[0]["strategy"] == "fixed"


def test_fixed_token_chunker_unique_ids_and_text_not_lost():
    chunker = FixedTokenChunker(chunk_size=5)
    chunks = chunker.chunk(make_article(article_id="PMID:42"))
    ids = [c["chunk_id"] for c in chunks]
    assert len(ids) == len(set(ids))
    joined = " ".join(c["text"] for c in chunks)
    assert "obesity" in joined


def test_fixed_token_chunker_preserves_text_and_uses_token_limit():
    text = "Café, gene-expression: alpha βeta. " * 12
    chunks = FixedTokenChunker(chunk_size=8).chunk(make_article(abstract=text))

    assert "".join(chunk["text"] for chunk in chunks) == text
    assert all(chunk["token_count"] == count_tokens(chunk["text"]) <= 8 for chunk in chunks)


def test_sentence_boundary_chunker_respects_limit():
    chunker = SentenceBoundaryChunker(token_limit=100)
    chunks = chunker.chunk(make_article())
    for chunk in chunks:
        assert chunk["token_count"] <= 100
        assert chunk["strategy"] == "sentence"


def test_sentence_boundary_chunker_unique_ids():
    chunker = SentenceBoundaryChunker(token_limit=100)
    chunks = chunker.chunk(make_article(article_id="PMID:7"))
    ids = [c["chunk_id"] for c in chunks]
    assert len(ids) == len(set(ids))


def test_sentence_boundary_chunker_keeps_unique_ids_for_long_sentences():
    abstract = " ".join(["biomedical"] * 250) + ". Next sentence."
    chunks = SentenceBoundaryChunker(token_limit=10).chunk(make_article(abstract=abstract))

    ids = [chunk["chunk_id"] for chunk in chunks]
    assert len(ids) == len(set(ids))
    assert all(chunk["token_count"] <= 10 for chunk in chunks)
    assert all("biomedical" in chunk["text"] or "Next sentence." in chunk["text"] for chunk in chunks)


def test_sentence_boundary_chunker_counts_the_exact_long_sentence_piece():
    abstract = " ".join(["biomedical"] * 80) + "."
    chunks = SentenceBoundaryChunker(token_limit=2).chunk(make_article(abstract=abstract))

    assert "".join(chunk["text"] for chunk in chunks) == abstract
    assert all(
        chunk["token_count"] == count_tokens(chunk["text"]) <= 2
        for chunk in chunks
    )


def test_semantic_chunks_respect_limit_and_have_unique_ids():
    class SameEmbeddingModel:
        def encode(self, texts, normalize_embeddings=True):
            return [[1.0, 0.0] for _ in texts]

    article = make_article(abstract="First sentence has four words. Second sentence has four words. Third sentence has four words.")
    chunks = SemanticChunker(
        SameEmbeddingModel(), token_limit=6, similarity_threshold=0.85
    ).chunk(article)

    ids = [chunk["chunk_id"] for chunk in chunks]
    assert chunks
    assert len(ids) == len(set(ids))
    assert all(chunk["token_count"] <= 6 for chunk in chunks)


def test_semantic_cluster_ids_are_article_global_and_sentence_coverage_is_retained():
    class SameEmbeddingModel:
        def encode(self, texts, normalize_embeddings=True):
            return [[1.0, 0.0] for _ in texts]

    chunker = SemanticChunker(SameEmbeddingModel(), token_limit=100)
    first = chunker.chunk(
        make_article("PMID:100", "One sentence. Two sentence. Three sentence.")
    )
    second = chunker.chunk(
        make_article("PMID:101", "One sentence. Two sentence. Three sentence.")
    )

    assert first[0]["cluster_id"] != second[0]["cluster_id"]
    assert first[0]["local_cluster_id"] == second[0]["local_cluster_id"]
    assert first[0]["source_sentence_indices"] == [0, 1, 2]


def test_semantic_chunker_splits_an_oversized_single_sentence():
    class SameEmbeddingModel:
        def encode(self, texts, normalize_embeddings=True):
            return [[1.0, 0.0] for _ in texts]

    text = " ".join(["biomedical"] * 250) + "."
    chunks = SemanticChunker(SameEmbeddingModel(), token_limit=12).chunk(
        make_article(abstract=text)
    )

    assert len(chunks) > 1
    assert all(chunk["token_count"] <= 12 for chunk in chunks)


def test_semantic_chunker_requires_embedding_model():
    from src.ingestion.chunker import SemanticChunker

    with pytest.raises(Exception):
        SemanticChunker(embedding_model=None)
