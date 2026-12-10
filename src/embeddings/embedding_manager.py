"""Sentence Transformer embedding management for the GraphRAG project."""

from __future__ import annotations

import os
import inspect
from typing import Any

from config.settings import EmbeddingConfig
from config.logging_config import logger


class EmbeddingManager:
    """Manages the Sentence Transformer embedding model and batch encoding."""

    def __init__(self, config: EmbeddingConfig) -> None:
        from sentence_transformers import SentenceTransformer

        self.config = config
        self.model_name = config.model_name
        offline = any(
            os.environ.get(name, "").strip().lower() in {"1", "true", "yes"}
            for name in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")
        )
        load_options = {}
        if offline:
            os.environ.setdefault("HF_HUB_OFFLINE", "1")
            os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
            parameters = inspect.signature(SentenceTransformer).parameters.values()
            accepts_local_only = any(
                parameter.name == "local_files_only"
                or parameter.kind is inspect.Parameter.VAR_KEYWORD
                for parameter in parameters
            )
            if accepts_local_only:
                load_options["local_files_only"] = True
        self.model = SentenceTransformer(self.model_name, **load_options)
        self.dimension = int(config.dimension)
        self.batch_size = int(config.batch_size)

    @classmethod
    def from_defaults(cls) -> "EmbeddingManager":
        from config.settings import settings

        return cls(settings.embedding)

    def encode(
        self, texts: list, normalize_embeddings: bool = True
    ) -> list:
        if not texts:
            return []
        vectors = self.model.encode(
            texts,
            batch_size=self.batch_size,
            normalize_embeddings=normalize_embeddings,
            convert_to_numpy=True,
        )
        return [list(float(x) for x in vector) for vector in vectors]

    def encode_query(self, text: str) -> list:
        vector = self.model.encode(
            [str(text)],
            batch_size=1,
            normalize_embeddings=True,
            convert_to_numpy=True,
        )
        return [float(x) for x in vector[0]]

    def get_dimension(self) -> int:
        return self.dimension
