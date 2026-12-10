"""Three scientific chunking strategies: fixed, sentence-boundary and semantic."""

from __future__ import annotations

import re
from typing import Any, Iterable

from config.settings import ChunkingConfig
from config.logging_config import logger


_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:[-][A-Za-z0-9]+)*")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
_TOKENIZER = None


def _encoding():
    """Load the embedding model's tokenizer, preferring an offline cache.

    Chunk limits should use the same tokenization family as the configured
    MiniLM model. `local_files_only` keeps chunking/tests deterministic and
    avoids a hidden network request for unrelated OpenAI tokenizer data.
    """
    global _TOKENIZER
    if _TOKENIZER is None:
        from transformers import AutoTokenizer

        model_name = "sentence-transformers/all-MiniLM-L6-v2"
        try:
            _TOKENIZER = AutoTokenizer.from_pretrained(
                model_name, local_files_only=True
            )
        except OSError:
            _TOKENIZER = AutoTokenizer.from_pretrained(model_name)
    return _TOKENIZER


def count_tokens(text: str) -> int:
    """Count tokens with the project's configured tokenizer."""
    if not text:
        return 0
    return len(_encoding().encode(str(text), add_special_tokens=False))


def _split_by_token_limit(text: str, token_limit: int) -> list[tuple[str, int]]:
    """Split text at valid tokenizer character boundaries without losing content."""
    if not text:
        return []
    encoding = _encoding()
    tokens = encoding.encode(text, add_special_tokens=False)
    if not tokens:
        return [(text, 0)]
    encoded = encoding(text, add_special_tokens=False, return_offsets_mapping=True)
    offsets = [span[0] for span in encoded["offset_mapping"]]
    if len(offsets) != len(tokens):
        raise ValueError("Tokenizer returned inconsistent token offsets")
    offsets.append(len(text))

    chunks = []
    start_token = 0
    start_char = 0
    while start_token < len(tokens):
        end_token = min(start_token + token_limit, len(tokens))
        if end_token < len(tokens):
            while (
                end_token > start_token
                and offsets[end_token - 1] == offsets[end_token]
            ):
                end_token -= 1
        if end_token == start_token:
            end_token = min(start_token + token_limit, len(tokens))
        end_char = offsets[end_token] if end_token < len(tokens) else len(text)
        while end_token > start_token + 1 and count_tokens(text[start_char:end_char]) > token_limit:
            end_token -= 1
            while (
                end_token > start_token + 1
                and offsets[end_token - 1] == offsets[end_token]
            ):
                end_token -= 1
            end_char = offsets[end_token] if end_token < len(tokens) else len(text)
        if end_char <= start_char:
            raise ValueError("Unable to split text at a valid token boundary")
        chunk_text = text[start_char:end_char]
        chunks.append((chunk_text, count_tokens(chunk_text)))
        start_token = end_token
        start_char = end_char
    return chunks


def _split_sentences(text: str) -> list:
    """Split text into sentence strings while preserving boundaries."""
    if not text:
        return []
    parts = _SENTENCE_SPLIT_RE.split(str(text))
    sentences = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        sentences.append(part)
    return sentences


def _sentences_to_text(sentences: Iterable[str]) -> str:
    return " ".join(s.strip() for s in sentences if s and s.strip())


class FixedTokenChunker:
    """Strategy A: fixed-size token chunks with no overlap."""

    def __init__(self, chunk_size: int = 100, overlap: int = 0) -> None:
        self.chunk_size = max(1, int(chunk_size))
        self.overlap = max(0, int(overlap))

    def chunk(self, article: dict) -> list[dict]:
        text = str(article.get("abstract") or "")
        chunks = []
        if not text:
            return chunks
        if self.overlap:
            raise ValueError("FixedTokenChunker supports non-overlapping chunks only")
        for index, (chunk_text, token_count) in enumerate(
            _split_by_token_limit(text, self.chunk_size)
        ):
            chunks.append(
                {
                    "article_id": str(article.get("article_id") or ""),
                    "chunk_id": "fixed::" + str(article.get("article_id") or "") + "::" + str(index),
                    "text": chunk_text,
                    "strategy": "fixed",
                    "sentence_count": 0,
                    "token_count": token_count,
                    "cluster_id": None,
                }
            )
        return chunks


class SentenceBoundaryChunker:
    """Strategy B: merge sentences until the token limit is reached."""

    def __init__(self, token_limit: int = 100) -> None:
        self.token_limit = max(1, int(token_limit))

    def chunk(self, article: dict) -> list[dict]:
        sentences = _split_sentences(str(article.get("abstract") or ""))
        return self.chunk_sentences(article, sentences)

    def chunk_sentences(
        self,
        article: dict,
        sentences: list[str],
        strategy: str = "sentence",
        cluster_id: str | int | None = None,
        chunk_index_offset: int = 0,
        local_cluster_id: int | None = None,
        sentence_indices: list[int] | None = None,
    ) -> list[dict]:
        chunks: list[dict] = []
        current: list[str] = []
        current_indices: list[int] = []
        source_indices = sentence_indices or list(range(len(sentences)))

        def flush() -> None:
            nonlocal current, current_indices
            if not current:
                return
            text = _sentences_to_text(current)
            chunks.append(
                {
                    "article_id": str(article.get("article_id") or ""),
                    "chunk_id": strategy + "::" + str(article.get("article_id") or "") + "::" + str(chunk_index_offset + len(chunks)),
                    "text": text,
                    "strategy": strategy,
                    "sentence_count": len(current),
                    "token_count": count_tokens(text),
                    "cluster_id": cluster_id,
                    "local_cluster_id": local_cluster_id,
                    "source_sentence_indices": list(current_indices),
                }
            )
            current = []
            current_indices = []

        for position, sentence in enumerate(sentences):
            source_index = source_indices[position]
            sentence = str(sentence).strip()
            if not sentence:
                continue
            if count_tokens(sentence) > self.token_limit:
                flush()
                pieces = _split_by_token_limit(sentence, self.token_limit)
                # Keep terminal punctuation with text rather than stranding it
                # in a punctuation-only chunk. Rebalance within the limit.
                if (
                    self.token_limit > 1
                    and len(pieces) > 1
                    and pieces[-1][0].strip() in {".", "!", "?"}
                ):
                    rebalanced = _split_by_token_limit(
                        pieces[-2][0], self.token_limit - 1
                    )
                    if len(rebalanced) > 1:
                        punctuation = pieces[-1][0]
                        final_text = rebalanced[-1][0] + punctuation
                        pieces = pieces[:-2] + rebalanced[:-1] + [
                            (final_text, count_tokens(final_text))
                        ]
                for piece, token_count in pieces:
                    chunks.append(
                        {
                            "article_id": str(article.get("article_id") or ""),
                            "chunk_id": strategy + "::" + str(article.get("article_id") or "") + "::" + str(chunk_index_offset + len(chunks)),
                            "text": piece,
                            "strategy": strategy,
                            "sentence_count": 0,
                            "token_count": token_count,
                            "cluster_id": cluster_id,
                            "local_cluster_id": local_cluster_id,
                            "source_sentence_indices": [source_index],
                        }
                    )
                continue
            candidate = _sentences_to_text(current + [sentence])
            if current and count_tokens(candidate) > self.token_limit:
                flush()
            current.append(sentence)
            current_indices.append(source_index)
        flush()
        return chunks


class SemanticChunker:
    """Strategy C: sentence embeddings clustered with agglomerative clustering."""

    def __init__(
        self,
        embedding_model,
        token_limit: int = 100,
        similarity_threshold: float = 0.85,
        min_cluster_size: int = 1,
        id_prefix: str = "semantic",
    ) -> None:
        if embedding_model is None:
            raise ValueError("SemanticChunker requires an embedding model")
        self.embedding_model = embedding_model
        self.token_limit = max(1, int(token_limit))
        self.similarity_threshold = float(similarity_threshold)
        self.min_cluster_size = max(1, int(min_cluster_size))
        self.id_prefix = str(id_prefix).strip(":") or "semantic"

    def _embed_sentences(self, sentences: list) -> list:
        if self.embedding_model is None:
            raise ValueError("SemanticChunker requires an embedding model")
        return self.embedding_model.encode(sentences, normalize_embeddings=True)

    def chunk(self, article: dict) -> list[dict]:
        sentences = _split_sentences(str(article.get("abstract") or ""))
        if not sentences:
            return []
        if len(sentences) < 2:
            return SentenceBoundaryChunker(self.token_limit).chunk_sentences(
                article,
                sentences,
                strategy=self.id_prefix,
                cluster_id=0,
            )
        embeddings = self._embed_sentences(sentences)
        from sklearn.cluster import AgglomerativeClustering

        clusterer = AgglomerativeClustering(
            n_clusters=None,
            distance_threshold=max(0.0, 1.0 - self.similarity_threshold),
            linkage="average",
            metric="cosine",
        )
        labels = clusterer.fit_predict(embeddings)
        grouped: dict = {}
        order: list = []
        for index, label in enumerate(labels):
            key = int(label)
            if key not in grouped:
                grouped[key] = []
                order.append(key)
            grouped[key].append((index, sentences[index]))
        chunks = []
        # Group only contiguous runs. Reordering whole clusters would scramble
        # the source abstract when a cluster label appears again later.
        runs = []
        for index, label in enumerate(labels):
            key = int(label)
            if not runs or runs[-1][0] != key:
                runs.append((key, []))
            runs[-1][1].append((index, sentences[index]))
        article_id = str(article.get("article_id") or "")
        for cluster_id, members in runs:
            # Keep every sentence, including singleton/noise clusters.
            chunks.extend(
                SentenceBoundaryChunker(self.token_limit).chunk_sentences(
                    article,
                    [sentence for _, sentence in members],
                    cluster_id=f"{self.id_prefix}::{article_id}::cluster::{cluster_id}",
                    chunk_index_offset=len(chunks),
                    local_cluster_id=int(cluster_id),
                    sentence_indices=[index for index, _ in members],
                    strategy=self.id_prefix,
                )
            )
        return chunks


def chunk_article(article: dict, strategy: str, config: ChunkingConfig) -> list:
    """Dispatch chunking strategy by name."""
    if strategy == "fixed":
        return FixedTokenChunker(chunk_size=config.fixed_token_chunk_size).chunk(article)
    if strategy == "sentence":
        return SentenceBoundaryChunker(token_limit=config.sentence_chunk_token_limit).chunk(article)
    if strategy == "semantic":
        raise ValueError("Semantic strategy requires an embedding model")
    raise ValueError("Unknown chunking strategy: " + str(strategy))
