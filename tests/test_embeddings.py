"""Tests for the embedding manager using a mocked Sentence Transformer."""

from config.settings import EmbeddingConfig
from src.embeddings.embedding_manager import EmbeddingManager


class FakeSentenceTransformer:
    def __init__(self, model_name: str) -> None:
        self.model_name = model_name

    def encode(self, texts, batch_size=32, normalize_embeddings=True, convert_to_numpy=True):
        vectors = []
        for text in texts:
            vectors.append([0.1, 0.2, 0.3, .4] if len(text) > 3 else [0.4, 0.3, 0.2, 0.1])
        return vectors


def test_embedding_manager_returns_vectors_of_configured_dimension(monkeypatch):
    monkeypatch.setattr("sentence_transformers.SentenceTransformer", FakeSentenceTransformer)
    manager = EmbeddingManager(EmbeddingConfig(model_name="fake-model", dimension=4, batch_size=8))
    vectors = manager.encode(["hello world", "another sentence"])
    assert len(vectors) == 2
    for vector in vectors:
        assert len(vector) == 4
        assert all(isinstance(x, float) for x in vector)


def test_embedding_manager_encode_query(monkeypatch):
    monkeypatch.setattr("sentence_transformers.SentenceTransformer", FakeSentenceTransformer)
    manager = EmbeddingManager(EmbeddingConfig(model_name="fake-model", dimension=4, batch_size=8))
    vector = manager.encode_query("hello")
    assert len(vector) == 4
